"""Tests for domain.rag components (schemas, live_tools, step_formatter, widgets, citations)."""

from __future__ import annotations

import io
import json
import sqlite3
import urllib.request
from collections.abc import Iterator
from email.message import Message
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.domain.rag.citations import (
    CitationItem,
    add_citation,
    is_conversational_followup,
    is_greeting_or_meta,
    sanitize_citations,
    split_followups,
)
from uruguay_claro_backend.domain.rag.live_tools import (
    fetch_impo_norma_live,
    query_ckan_resource_live,
    search_ckan_live,
    search_parlamento_leyes_promulgadas_live,
    search_parlamento_llamados_live,
    search_parlamento_pedidos_live,
    search_parlamento_proyectos_live,
    search_web_perplexity,
)
from uruguay_claro_backend.domain.rag.schemas import (
    FOLLOWUP_MARKER,
    SCOPE_TOOL_NAMES,
    TOOLS_SCHEMA,
    build_system_prompt,
    normalize_scope,
    tools_for_scope,
)
from uruguay_claro_backend.domain.rag.step_formatter import (
    describe_round_intent,
    describe_step,
    extract_step_findings,
    resolve_depth,
    step_category,
    summarize_tool_result,
)
from uruguay_claro_backend.domain.rag.widgets import extract_answer_widgets


class _FakeResp:
    def __init__(self, body: bytes, *, headers: dict[str, str] | None = None) -> None:
        self._buf = io.BytesIO(body)
        self.headers = Message()
        for k, v in (headers or {}).items():
            self.headers[k] = v

    def read(self, amt: int = -1) -> bytes:
        return self._buf.read(amt)

    def __enter__(self) -> _FakeResp:
        return self

    def __exit__(self, *_args: object) -> None:
        pass


@pytest.fixture
def ckan_db(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    conn = get_conn(readonly=False, db_path=tmp_path / "rag.db")
    init_db(conn)
    conn.execute(
        """
        INSERT INTO datasets_catalogo (
            id, name, title, organization, notes, metadata_modified,
            formats, groups, url, resources_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "ds-1",
            "compras-arce",
            "Compras Estatales",
            "ARCE",
            "Datos abiertos ARCE",
            "2026-04-01",
            "CSV",
            "transparencia",
            "https://catalogodatos.gub.uy/dataset/compras-arce",
            "[]",
        ),
    )
    conn.commit()
    yield conn
    conn.close()


def test_schemas_and_prompt() -> None:
    assert len(TOOLS_SCHEMA) >= 20
    assert "all" in SCOPE_TOOL_NAMES
    assert normalize_scope("LEYES") == "leyes"
    assert normalize_scope("desconocido") == "all"
    leyes_tools = tools_for_scope("leyes")
    assert leyes_tools
    assert len(leyes_tools) < len(TOOLS_SCHEMA)
    prompt = build_system_prompt("ciudadano", "leyes")
    assert "Uruguay" in prompt
    assert FOLLOWUP_MARKER in prompt


def test_step_formatter_and_widgets() -> None:
    assert step_category("buscar_normativa") == "leyes"
    assert step_category("unknown_tool") == "web"
    assert "prensa local" in describe_round_intent(1, ["buscar_web"], 0)
    title, detail = describe_step("buscar_normativa", {"query": "alquileres"})
    assert title
    assert "alquileres" in detail
    assert summarize_tool_result("buscar_normativa", {"total": 2, "items": [{}, {}]})
    assert summarize_tool_result("buscar_normativa", {"error": "falló"})
    findings = extract_step_findings(
        "buscar_normativa",
        {"items": [{"norma": "Ley 14.219", "articulo": "1"}]},
    )
    assert findings
    assert resolve_depth("hola", "rapido", "ciudadano") == "rapido"
    assert resolve_depth("analizá en profundidad " + "x" * 130, "auto", "detallado") == "fondo"

    cards = extract_answer_widgets(
        [
            ("calcular_uruguay", {"sueldo_liquido_uyu": 45000.0, "irpf_uyu": 1200.0}),
            (
                "consultar_bcu",
                {"cotizaciones": [{"iso": "USD", "valor_uyu": 40.5, "fecha": "2026-04-01"}]},
            ),
            ("consultar_parametros_oficiales", {"bps": {"valores": {"bpc": 6864.0}}}),
        ]
    )
    assert len(cards) == 4
    extra_cards = extract_answer_widgets(
        [
            (
                "analizar_incentivos_publicos",
                {
                    "enfoque": "compras_discrecionalidad",
                    "total_procedimientos_clasificados": 100,
                    "directa_y_excepcion_pct": 60.0,
                    "licitaciones_pct": 40.0,
                },
            ),
            (
                "consultar_compras_estatales",
                {"fecha_mas_reciente": "2026-04-01", "totales_por_moneda": {"UYU": 500000.0}},
            ),
        ]
    )
    assert len(extra_cards) == 4
    more_cards = extract_answer_widgets(
        [
            ("consultar_presupuesto", {"items": [{"categoria": "Salud", "total_uyu": 1e9}]}),
            (
                "consultar_indicadores_economia",
                {"inflacion_interanual_pct": 4.5, "desempleo_pct": 8.1},
            ),
        ]
    )
    assert len(more_cards) == 3
    cargos_cards = extract_answer_widgets(
        [
            (
                "analizar_incentivos_publicos",
                {
                    "enfoque": "cargos_confianza",
                    "total_ocupados_p_y_q": 200,
                    "importe_mensual_total_uyu": 50_000_000.0,
                },
            )
        ]
    )
    assert len(cargos_cards) == 2


def test_citations_followups_and_greeting() -> None:
    cits: list[dict[str, object]] = []
    seen: dict[str, int] = {}
    i1 = add_citation(
        cits,
        seen,
        CitationItem("Ley 18.381", "https://www.impo.com.uy/bases/leyes/18381-2008", "norma"),
    )
    i2 = add_citation(
        cits,
        seen,
        CitationItem("Ley 18.381 dup", "https://www.impo.com.uy/bases/leyes/18381-2008", "norma"),
    )
    assert i1 == i2 == 1
    assert len(cits) == 1

    raw = (
        f"Respuesta clara [1, 2] con [Art. 15].\n{FOLLOWUP_MARKER}\n"
        "- Pregunta uno larga?\n- Pregunta dos larga?"
    )
    body, followups = split_followups(raw)
    assert len(followups) == 2
    cleaned = sanitize_citations(
        body + " https://evil.example.com/fake [Link](https://evil.example.com/bad) "
        "[OK](https://www.impo.com.uy/bases/leyes/18381-2008)",
        max_cite_idx=1,
        allowed_urls={"https://www.impo.com.uy/bases/leyes/18381-2008"},
    )
    assert "[2]" not in cleaned
    assert "(Art. 15)" in cleaned
    assert "evil.example.com" not in cleaned
    assert "https://www.impo.com.uy/bases/leyes/18381-2008" in cleaned

    assert is_greeting_or_meta("hola") is True
    assert is_greeting_or_meta("¿Cuál es la tasa de IRPF para 80000?") is False
    assert (
        is_conversational_followup("y si tengo hijos?", [{"role": "assistant", "content": "ok"}])
        is True
    )
    assert is_conversational_followup("hola", None) is False


def test_live_tools_ssrf_and_mocked_http(
    ckan_db: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    ssrf = query_ckan_resource_live(url="https://evil.example.com/data.csv")
    assert "error" in ssrf

    empty_ckan = query_ckan_resource_live()
    assert "error" in empty_ckan

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 12.0) -> _FakeResp:
        _ = timeout
        url = req.full_url
        if "package_search" in url:
            return _FakeResp(
                json.dumps(
                    {
                        "result": {
                            "count": 1,
                            "results": [
                                {
                                    "id": "1",
                                    "name": "compras-arce",
                                    "title": "Compras Live",
                                    "organization": {"title": "ARCE"},
                                    "notes": "<p>Compras</p>",
                                    "metadata_modified": "2026-04-01T00:00:00",
                                    "resources": [
                                        {
                                            "id": "rid-1",
                                            "name": "CSV",
                                            "format": "CSV",
                                            "url": "https://catalogodatos.gub.uy/r.csv",
                                            "datastore_active": True,
                                        }
                                    ],
                                    "groups": [{"name": "transparencia"}],
                                }
                            ],
                        }
                    }
                ).encode()
            )
        if "datastore_search" in url:
            return _FakeResp(
                json.dumps(
                    {
                        "success": True,
                        "result": {
                            "total": 1,
                            "fields": [{"id": "nombre"}],
                            "records": [{"nombre": "Test SA"}],
                        },
                    }
                ).encode()
            )
        if "data.gub.uy" in url or url.endswith(".csv"):
            return _FakeResp(b"nombre,monto\nAlfa,100\nBeta,200\n")
        if url.endswith(".json"):
            return _FakeResp(json.dumps([{"nombre": "Gamma", "monto": 300}]).encode())
        if "impo.com.uy/bases/leyes/18381-2008?json=true" in url:
            return _FakeResp(
                json.dumps(
                    {
                        "tipoNorma": "Ley",
                        "nroNorma": "18381",
                        "anioNorma": "2008",
                        "nombreNorma": "Acceso info",
                        "articulos": [
                            {
                                "nroArticulo": "1",
                                "tituloArticulo": "Objeto",
                                "textoArticulo": "Transparencia pública",
                            },
                            {
                                "nroArticulo": "2",
                                "tituloArticulo": "Alcance",
                                "textoArticulo": "Todos los organismos",
                            },
                        ],
                    }
                ).encode("latin-1")
            )
        if "leyes-promulgadas" in url:
            html_page = (
                "<table><tr><th>F</th><th>N</th><th>O</th><th>L</th><th>T</th></tr>"
                "<tr><td>01/04/2026</td><td>20999</td><td>PE</td>"
                '<td><a href="https://www.impo.com.uy/bases/leyes/20999-2026">IMPO</a></td>'
                "<td>Ley de Transparencia Demo</td><td>12345</td></tr></table>"
            )
            return _FakeResp(html_page.encode())
        if "openrouter.ai" in url:
            return _FakeResp(
                json.dumps(
                    {
                        "choices": [
                            {
                                "message": {
                                    "annotations": [
                                        {
                                            "url_citation": {
                                                "url": "https://www.gub.uy/nota",
                                                "title": "Nota oficial",
                                                "content": "Contenido oficial",
                                            }
                                        }
                                    ]
                                }
                            }
                        ]
                    }
                ).encode()
            )
        art = (
            '<article><a href="/doc/1">PROYECTO DE LEY Ingreso: 01/04/2026 '
            "Asunto N° 555 Transparencia estatal Organismo: MSP Fecha: 01/04/2026 "
            "Iniciante: Dip. Uno Carpetas: 12 Última actuación: Comisión "
            "Cuerpo: Representantes</a></article>"
        )
        return _FakeResp(art.encode())

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    items, total, src = search_ckan_live(ckan_db, query="compras", limit=5)
    assert src == "en_vivo"
    assert total >= 1
    assert items

    ds = query_ckan_resource_live(resource_id="rid-1", q="Test", limit=5)
    assert ds["modo"] == "datastore"
    assert ds["es_total_filtrado"] is True

    csv_res = query_ckan_resource_live(
        url="https://catalogodatos.gub.uy/file.csv", q="Alfa", limit=5
    )
    assert csv_res["modo"] == "archivo_csv"
    assert cast("list[object]", csv_res["filas"])

    json_res = query_ckan_resource_live(
        url="https://catalogodatos.gub.uy/file.json", q="Gamma", limit=5
    )
    assert json_res["modo"] == "archivo_json"
    assert json_res["total_coincidencias_filtro"] == 1

    impo = fetch_impo_norma_live(tipo="leyes", nro="18381", anio=2008, articulo="1")
    assert impo["nro_norma"] == "18381"
    assert cast("list[dict[str, object]]", impo["articulos"])[0]["nro_articulo"] == "1"

    assert search_parlamento_proyectos_live("transparencia", limit=3)
    assert search_parlamento_leyes_promulgadas_live("transparencia", limit=3, max_pages=1)
    assert search_parlamento_pedidos_live("transparencia", limit=3)
    assert search_parlamento_llamados_live("transparencia", limit=3)

    with patch.dict("os.environ", {"OPENROUTER_API_KEY": ""}, clear=False):
        assert "error" in search_web_perplexity("transparencia")
    with patch.dict("os.environ", {"OPENROUTER_API_KEY": "test-key"}, clear=False):
        web = search_web_perplexity("transparencia", enfoque="oficial", max_results=3)
    assert cast("list[dict[str, object]]", web["resultados"])[0]["tipo"] == "web_oficial"
