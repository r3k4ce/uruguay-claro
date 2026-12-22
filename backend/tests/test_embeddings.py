"""Tests for core.db.text_utils, remaining FTS builders, and core.embeddings."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path
from unittest import mock

import pytest

from uruguay_claro_backend.core.db import (
    clean_html,
    expand_query_for_search,
    expand_uy_filter_variants,
    extract_tokens,
    get_conn,
    index_single_norma_fts,
    init_db,
    normalize_nro_norma,
    parse_uy_num,
    rebuild_articulos_fts,
    rebuild_datasets_fts,
    rebuild_pedidos_fts,
    rebuild_tramites_fts,
    safe_fts_expr,
)
from uruguay_claro_backend.core.embeddings import (
    build_article_embed_text,
    build_dataset_embed_text,
    build_tramite_embed_text,
    embed_missing_articles,
    embed_missing_datasets,
    embed_missing_tramites,
    embed_query,
    embed_texts,
    invalidate_all_vector_indexes,
    pack_vector,
    search_dataset_vector,
    search_tramite_vector,
    search_vector,
    unpack_vector,
)


def test_text_utils_parsing_and_expansion() -> None:
    assert parse_uy_num("62.691.731") == 62_691_731.0
    assert parse_uy_num("1.234,56") == pytest.approx(1234.56)
    assert parse_uy_num("12,5") == pytest.approx(12.5)
    assert parse_uy_num("-") == 0.0
    assert parse_uy_num(None) == 0.0
    assert parse_uy_num("abc") == 0.0

    assert clean_html("<p>Hola<br/>mundo</p><li>item</li>") == "Hola\nmundo\n\n• item"
    assert clean_html(None) == ""

    variants = expand_uy_filter_variants("MSP")
    assert "msp" in variants
    assert "ministerio de salud publica" in variants
    assert expand_uy_filter_variants("") == []

    expanded = expand_query_for_search("cuánto gasta el MSP")
    assert "ministerio de salud publica" in expanded

    assert extract_tokens("la ley del MSP y salud") == ["msp", "salud"]
    assert extract_tokens("de la", drop_stopwords=False) == ["de", "la"]
    assert normalize_nro_norma("Ley 19.889") == "19889"
    assert normalize_nro_norma(None) is None
    assert safe_fts_expr("salud publica") == '"salud"* AND "publica"*'
    assert safe_fts_expr("a") == ""


def test_remaining_fts_builders(tmp_path: Path) -> None:
    db_path = tmp_path / "fts2.db"
    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO normas(id, tipo, slug, tipo_norma, nro_norma, anio_norma,
                               nombre_norma, url_oficial, url_json)
            VALUES ('ley-1', 'leyes', '1', 'Ley', '18331', 2008,
                    'Protección de Datos', 'https://impo.com.uy/1', 'https://impo.com.uy/1.json')
            """
        )
        conn.execute(
            """
            INSERT INTO articulos(norma_id, nro_articulo, sec_articulo, titulo_articulo,
                                  texto_articulo, url_articulo)
            VALUES ('ley-1', '1', '', 'Derecho', 'Protección de datos personales.',
                    'https://impo.com.uy/1#1')
            """
        )
        conn.execute(
            """
            INSERT INTO datasets_catalogo(id, name, title, organization, notes, url)
            VALUES ('ds-1', 'salud', 'Estadísticas de Salud', 'MSP', 'Datos abiertos',
                    'https://catalogodatos.gub.uy/1')
            """
        )
        conn.execute(
            """
            INSERT INTO tramites_estado(id, nombre, institucion, que_es)
            VALUES ('tr-1', 'Renovación de cédula', 'DNIC', 'Documento de identidad')
            """
        )
        conn.execute(
            """
            INSERT INTO parlamento_pedidos(organismo, autores, tema, estado)
            VALUES ('MSP', 'Perez', 'Vacunas disponibles', 'CONTESTADO')
            """
        )
        conn.commit()

        rebuild_articulos_fts(conn)
        index_single_norma_fts(conn, "ley-1")
        rebuild_datasets_fts(conn)
        rebuild_tramites_fts(conn)
        rebuild_pedidos_fts(conn)

        assert (
            conn.execute(
                "SELECT COUNT(*) FROM articulos_fts WHERE articulos_fts MATCH 'personales'"
            ).fetchone()[0]
            == 1
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM datasets_fts WHERE datasets_fts MATCH 'estadisticas'"
            ).fetchone()[0]
            == 1
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM tramites_fts WHERE tramites_fts MATCH 'cedula'"
            ).fetchone()[0]
            == 1
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) FROM parlamento_pedidos_fts "
                "WHERE parlamento_pedidos_fts MATCH 'vacunas'"
            ).fetchone()[0]
            == 1
        )
    finally:
        conn.close()


def test_vector_pack_unpack_and_embed_text_builders() -> None:
    blob = pack_vector([3.0, 4.0])
    vec = unpack_vector(blob)
    assert len(vec) == 2
    assert vec[0] == pytest.approx(0.6, abs=1e-5)
    assert vec[1] == pytest.approx(0.8, abs=1e-5)

    assert unpack_vector(pack_vector([0.0, 0.0])) == [0.0, 0.0]

    art_text, art_hash = build_article_embed_text(
        {
            "tipo_norma": "Ley",
            "nro_norma": "18331",
            "anio_norma": 2008,
            "nombre_norma": "Datos",
            "titulo_articulo": "Objeto",
            "texto_articulo": "Protección de datos.",
        }
    )
    assert "18331" in art_text
    assert len(art_hash) == 64

    ds_text, ds_hash = build_dataset_embed_text({"title": "Salud", "organization": "MSP"})
    assert "MSP" in ds_text
    assert len(ds_hash) == 64

    tr_text, tr_hash = build_tramite_embed_text({"nombre": "Carné", "institucion": "MSP"})
    assert "Carné" in tr_text
    assert len(tr_hash) == 64


def test_embed_texts_and_query_cache_mocked(monkeypatch: pytest.MonkeyPatch) -> None:
    invalidate_all_vector_indexes()
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        embed_texts(["hola"])
    assert embed_query("hola") is None
    assert embed_texts([]) == []

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")

    class _FakeResp:
        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def read(self) -> bytes:
            return json.dumps(
                {
                    "data": [
                        {"index": 1, "embedding": [0.0, 1.0]},
                        {"index": 0, "embedding": [1.0, 0.0]},
                    ]
                }
            ).encode("utf-8")

    with mock.patch("urllib.request.urlopen", return_value=_FakeResp()):
        vecs = embed_texts(["a", "b"])
    assert vecs[0][0] == pytest.approx(1.0)
    assert vecs[1][1] == pytest.approx(1.0)

    def _single_resp(req: urllib.request.Request, timeout: float = 15) -> _FakeResp:
        _ = (req, timeout)

        class _Single(_FakeResp):
            def read(self) -> bytes:
                return json.dumps({"data": [{"index": 0, "embedding": [1.0, 0.0]}]}).encode()

        return _Single()

    with mock.patch("urllib.request.urlopen", side_effect=_single_resp):
        q1 = embed_query("consulta")
        q2 = embed_query("consulta")
    assert q1 == q2
    assert q1 is not None


def test_embed_missing_search_and_db_swap_invalidation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "vec.db"
    monkeypatch.setenv("URUGUAY_CLARO_DB_PATH", str(db_path))
    invalidate_all_vector_indexes()

    conn = get_conn(readonly=False, db_path=db_path)
    try:
        init_db(conn)
        conn.execute(
            """
            INSERT INTO normas(id, tipo, slug, tipo_norma, nro_norma, anio_norma,
                               nombre_norma, url_oficial, url_json)
            VALUES ('ley-1', 'leyes', '1', 'Ley', '18331', 2008, 'Datos',
                    'https://impo.com.uy/1', 'https://impo.com.uy/1.json')
            """
        )
        conn.execute(
            """
            INSERT INTO articulos(
                norma_id, nro_articulo, sec_articulo, texto_articulo, url_articulo
            )
            VALUES ('ley-1', '1', '', 'Protección datos', 'https://impo.com.uy/1#1')
            """
        )
        conn.execute(
            """
            INSERT INTO datasets_catalogo(id, name, title, organization, url)
            VALUES ('ds-1', 'salud', 'Salud MSP', 'MSP', 'https://ckan.test/1')
            """
        )
        conn.execute(
            """
            INSERT INTO tramites_estado(id, nombre, institucion, que_es)
            VALUES ('tr-1', 'Pasaporte', 'DNIC', 'Viaje')
            """
        )
        conn.commit()

        def _fake_embed(
            texts: list[str],
            *,
            model: str = "baai/bge-m3",
            timeout: float = 45.0,
            retries: int = 3,
        ) -> list[list[float]]:
            _ = (model, timeout, retries)
            return [[1.0, 0.0] for _ in texts]

        with mock.patch(
            "uruguay_claro_backend.core.embeddings.embed_texts", side_effect=_fake_embed
        ):
            r_art = embed_missing_articles(conn, verbose=False)
            r_ds = embed_missing_datasets(conn, verbose=False)
            r_tr = embed_missing_tramites(conn, verbose=False)
            assert r_art["embedded"] == 1
            assert r_ds["embedded"] == 1
            assert r_tr["embedded"] == 1

            # Running again skips already-embedded rows
            assert embed_missing_articles(conn, verbose=False)["skipped"] == 1

        art_hits = search_vector(conn, [1.0, 0.0], top_k=5)
        ds_hits = search_dataset_vector(conn, [1.0, 0.0], top_k=5)
        tr_hits = search_tramite_vector(conn, [1.0, 0.0], top_k=5)
        assert len(art_hits) == 1
        assert art_hits[0][1] == pytest.approx(1.0)
        assert len(ds_hits) == 1
        assert ds_hits[0][0] == "ds-1"
        assert len(tr_hits) == 1
        assert tr_hits[0][0] == "tr-1"

        # Review Focus #4: swapping DB inode invalidates cached VectorIndex
        db_path2 = tmp_path / "vec2.db"
        conn2 = get_conn(readonly=False, db_path=db_path2)
        init_db(conn2)
        conn2.execute(
            """
            INSERT INTO datasets_catalogo(id, name, title, organization, url)
            VALUES ('ds-2', 'educ', 'Educación', 'ANEP', 'https://ckan.test/2')
            """
        )
        conn2.execute(
            """
            INSERT INTO dataset_embeddings(dataset_id, model, dims, text_hash, embedding)
            VALUES ('ds-2', 'baai/bge-m3', 2, 'h', ?)
            """,
            (pack_vector([1.0, 0.0]),),
        )
        conn2.commit()
        monkeypatch.setenv("URUGUAY_CLARO_DB_PATH", str(db_path2))
        swapped_hits = search_dataset_vector(conn2, [1.0, 0.0])
        assert len(swapped_hits) == 1
        assert swapped_hits[0][0] == "ds-2"
        conn2.close()
    finally:
        conn.close()
