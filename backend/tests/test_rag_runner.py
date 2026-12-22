"""Tests for registry-based domain.rag.tool_executor and streaming runner."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import cast
from unittest.mock import patch

import pytest

from uruguay_claro_backend.core.db import get_conn, init_db
from uruguay_claro_backend.domain.rag import (
    ChatOptions,
    ToolContext,
    execute_tool,
    run_rag_chat,
    stream_rag_chat,
)


@pytest.fixture
def rag_db_path(tmp_path: Path) -> Path:
    db_path = tmp_path / "rag_exec.db"
    conn = get_conn(readonly=False, db_path=db_path)
    init_db(conn)
    conn.execute(
        """
        INSERT INTO normas (
            id, tipo, slug, tipo_norma, nro_norma, anio_norma, nombre_norma,
            url_oficial, url_json
        )
        VALUES (
            'leyes/18381-2008', 'leyes', 'leyes/18381-2008', 'Ley', '18381', 2008, 'Acceso',
            'https://www.impo.com.uy/bases/leyes/18381-2008',
            'https://www.impo.com.uy/bases/leyes/18381-2008?json=true'
        )
        """
    )
    conn.execute(
        """
        INSERT INTO compras_estatales (
            ocid, fecha, organismo, tipo_compra, proveedor, rut_proveedor, moneda, monto, titulo
        ) VALUES (
            'o1', '2026-04-01', 'MSP', 'Compra Directa', 'Alfa SA',
            '211337530015', 'UYU', 1000.0, 'Insumos'
        )
        """
    )
    conn.commit()
    conn.close()
    return db_path


def _make_ctx() -> ToolContext:
    return ToolContext(
        citations=[],
        seen_citations={},
        cit_lock=threading.Lock(),
        web_budget={"used": 0, "max": 2},
        ocr_budget={"used": 0, "max": 3},
    )


def test_execute_tool_registry_db_domain_live_and_unknown(rag_db_path: Path) -> None:
    ctx = _make_ctx()

    def _open_conn(*_a: object, **_kw: object) -> sqlite3.Connection:
        return get_conn(readonly=True, db_path=rag_db_path)

    with patch(
        "uruguay_claro_backend.domain.rag.tool_executor.get_conn",
        side_effect=_open_conn,
    ):
        # Unknown tool error
        unk = execute_tool("herramienta_inexistente", {}, ctx)
        assert "error" in unk

        # DB tool: compras C.I. privacy block
        blocked = execute_tool("consultar_compras_estatales", {"query": "4.123.456-7"}, ctx)
        assert blocked.get("blocked_privacy") is True

        # DB tool: compras valid query
        comp = execute_tool("consultar_compras_estatales", {"query": "Alfa"}, ctx)
        assert "total" in comp or "items" in comp or "compras" in comp

        # More DB tools
        assert execute_tool("buscar_normativa", {"query": "acceso", "limit": 3}, ctx)
        assert execute_tool("buscar_tramites_estado", {"query": "cedula", "limit": 3}, ctx)
        assert execute_tool("consultar_presupuesto", {"anio": 2026}, ctx)
        assert execute_tool("consultar_puestos_publicos", {}, ctx)
        assert execute_tool("comparar_salud_msp", {}, ctx)
        assert execute_tool("consultar_jutep", {"query": "test"}, ctx)
        assert execute_tool("consultar_parlamento", {"tipo": "diputados"}, ctx)
        assert execute_tool("consultar_parlamento", {"tipo": "remuneraciones"}, ctx)
        assert execute_tool("consultar_parlamento", {"tipo": "comisiones"}, ctx)
        assert execute_tool("consultar_parlamento", {"tipo": "pedidos_informes"}, ctx)
        assert execute_tool("consultar_parlamento", {"tipo": "diarios"}, ctx)
        assert execute_tool("explorar_fuentes_oficiales", {"query": "alquileres"}, ctx)

        # Domain tool: mapa_estado
        mapa = execute_tool("consultar_mapa_estado", {"query": "despido"}, ctx)
        assert "competencias" in mapa

        # Domain tool: calcular_uruguay
        calc = execute_tool(
            "calcular_uruguay", {"tipo": "edad_jubilatoria", "anio_nacimiento": 1990}, ctx
        )
        assert calc.get("edad_minima_comun") == 65

        # Domain tool: redactar_escrito_oficial
        esc = execute_tool(
            "redactar_escrito_oficial",
            {"tipo": "acceso_informacion", "organismo_o_empresa": "MSP"},
            ctx,
        )
        assert "texto_escrito" in esc

        # Live tool: web budget limit
        ctx_spent = _make_ctx()
        ctx_spent.web_budget["used"] = 2
        lim = execute_tool("buscar_web", {"query": "noticia"}, ctx_spent)
        assert "error" in lim

    # Mocked live connector handlers
    with (
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.fetch_bcu_rates",
            return_value={"url_fuente": "https://www.bcu.gub.uy/"},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.fetch_macro_indicators",
            return_value={"ine": {}},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.fetch_parametros_oficiales_live",
            return_value={"bps": {}},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.search_defensa_consumidor_live",
            return_value={"ok": True},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.search_uruguay_concursa_live",
            return_value={"llamados": []},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.search_bjn_live",
            return_value={"items": []},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.fetch_diario_oficial_live",
            return_value={"url_fuente": "https://www.impo.com.uy/diariooficial/"},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.search_consejos_salarios_live",
            return_value={"url_fuente": "https://www.gub.uy/"},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.search_uaip_live",
            return_value={"items": []},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.search_tcr_live",
            return_value={"items": []},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.fetch_arce_rss_live",
            return_value={"items": []},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.fetch_tarifas_publicas_live",
            return_value={"ute": {}},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.fetch_inumet_alertas_live",
            return_value={"activo": False},
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.read_official_document_live",
            return_value={"titulo": "Doc", "texto": "Hola"},
        ),
    ):
        assert execute_tool("consultar_bcu", {"monedas": ["USD"]}, ctx)
        assert execute_tool("consultar_indicadores_economia", {}, ctx)
        assert execute_tool("consultar_parametros_oficiales", {}, ctx)
        assert execute_tool("consultar_defensa_consumidor", {"query": "leche"}, ctx)
        assert execute_tool("buscar_concursos_publicos", {"query": "analista"}, ctx)
        assert execute_tool("buscar_jurisprudencia", {"query": "despido"}, ctx)
        assert execute_tool("consultar_diario_oficial_y_departamental", {}, ctx)
        assert execute_tool("consultar_consejos_salarios", {"query": "comercio", "grupo": 10}, ctx)
        assert execute_tool("consultar_control_publico", {"organismo": "MSP"}, ctx)
        assert execute_tool("consultar_proveedores_y_tarifas", {"modo": "tarifas"}, ctx)
        assert execute_tool("consultar_servicios_ciudadanos", {"servicio": "inumet"}, ctx)
        assert execute_tool(
            "leer_documento_oficial", {"url": "https://www.gub.uy/doc.pdf", "allow_ocr": True}, ctx
        )


def test_stream_rag_chat_missing_key_and_greeting() -> None:
    with patch.dict("os.environ", {"OPENROUTER_API_KEY": ""}, clear=False):
        events = list(stream_rag_chat("hola"))
    assert events == [
        {"type": "error", "detail": "El asistente no está disponible en este momento."}
    ]

    def _fake_greeting_stream(*_a: object, **_kw: object) -> Iterator[dict[str, object]]:
        yield {
            "model": "test-model",
            "choices": [{"delta": {"content": "¡Hola! Soy Uruguay Claro."}}],
        }

    with (
        patch.dict("os.environ", {"OPENROUTER_API_KEY": "fake-key"}, clear=False),
        patch(
            "uruguay_claro_backend.domain.rag.runner._openrouter_stream_request",
            side_effect=_fake_greeting_stream,
        ),
    ):
        res = run_rag_chat("hola")
    assert "¡Hola!" in str(res["answer"])
    assert res["tools_used"] == []


def test_stream_rag_chat_tool_round_citations_followups_and_cancel() -> None:
    call_idx = {"n": 0}

    def _fake_stream(*_a: object, **_kw: object) -> Iterator[dict[str, object]]:
        call_idx["n"] += 1
        if call_idx["n"] == 1:
            yield {
                "model": "test-model",
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": "call_1",
                                    "function": {
                                        "name": "calcular_uruguay",
                                        "arguments": json.dumps(
                                            {"tipo": "edad_jubilatoria", "anio_nacimiento": 1990}
                                        ),
                                    },
                                }
                            ]
                        }
                    }
                ],
            }
            return
        yield {
            "model": "test-model",
            "choices": [
                {
                    "delta": {
                        "content": (
                            "La edad mínima común es 65 años [1].\n"
                            "---PREGUNTAS---\n"
                            "- ¿Puedo jubilarme antes con 40 años de servicio?\n"
                        )
                    }
                }
            ],
        }

    with (
        patch.dict("os.environ", {"OPENROUTER_API_KEY": "fake-key"}, clear=False),
        patch(
            "uruguay_claro_backend.domain.rag.runner._openrouter_stream_request",
            side_effect=_fake_stream,
        ),
    ):
        events = list(stream_rag_chat("¿A qué edad me jubilo si nací en 1990?"))

    types = [e["type"] for e in events]
    assert "step_start" in types
    assert "step_done" in types
    assert "done" in types
    done = next(e for e in events if e["type"] == "done")
    assert "65 años" in str(done["answer"])
    assert cast("list[str]", done["followups"])

    # Cancellation flag exits early with no done event
    cancel = threading.Event()
    cancel.set()
    with patch.dict("os.environ", {"OPENROUTER_API_KEY": "fake-key"}, clear=False):
        cancelled = list(stream_rag_chat("pregunta", ChatOptions(cancel_event=cancel)))
    assert all(e["type"] != "done" for e in cancelled)


def test_stream_rag_chat_grounding_guard_and_dedup(rag_db_path: Path) -> None:
    call_idx = {"n": 0}

    def _open_conn(*_a: object, **_kw: object) -> sqlite3.Connection:
        return get_conn(readonly=True, db_path=rag_db_path)

    def _no_tool_then_prose(*_a: object, **_kw: object) -> Iterator[dict[str, object]]:
        call_idx["n"] += 1
        if call_idx["n"] == 1:
            yield {"model": "test-model", "choices": [{"delta": {"content": "sin tool"}}]}
            return
        yield {
            "model": "test-model",
            "choices": [{"delta": {"content": "Respuesta basada en leyes."}}],
        }

    with (
        patch.dict("os.environ", {"OPENROUTER_API_KEY": "fake-key"}, clear=False),
        patch(
            "uruguay_claro_backend.domain.rag.runner._openrouter_stream_request",
            side_effect=_no_tool_then_prose,
        ),
        patch(
            "uruguay_claro_backend.domain.rag.tool_executor.get_conn",
            side_effect=_open_conn,
        ),
    ):
        events = list(stream_rag_chat("¿Qué dice la ley de acceso?", ChatOptions(scope="leyes")))
    assert any(e["type"] == "step_start" for e in events)
    assert any(e["type"] == "done" for e in events)
