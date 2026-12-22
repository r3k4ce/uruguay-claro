"""Tests for core.entity_ids (RUT DGI validation, C.I. privacy, slugs, OCDS anomalies)."""

from __future__ import annotations

from uruguay_claro_backend.core.entity_ids import (
    classify_provider_id,
    detect_amount_anomaly,
    hash_ci,
    is_ci_query,
    is_valid_uy_rut,
    mask_ci,
    norm_text,
    slugify_uy,
)


def test_norm_text_and_slugify() -> None:
    assert norm_text(None) == ""
    assert norm_text("Administración de Salud Pública") == "administracion de salud publica"
    assert norm_text("  ÓSE — Agua! ") == "ose agua"
    assert slugify_uy("Ministerio de Salud Pública") == "ministerio-de-salud-publica"
    assert slugify_uy("ABBONDANZA MENDARO, FLORENCIA") == "abbondanza-mendaro-florencia"
    assert slugify_uy("!!!") == "entidad"
    assert len(slugify_uy("a " * 100, max_len=40)) <= 40


def test_is_valid_uy_rut() -> None:
    assert is_valid_uy_rut("211337530015") is True
    assert is_valid_uy_rut("210129120014") is True
    assert is_valid_uy_rut("130073350018") is True
    assert is_valid_uy_rut("211337530014") is False
    assert is_valid_uy_rut("21133753001") is False
    assert is_valid_uy_rut("2113375300150") is False
    assert is_valid_uy_rut("991337530015") is False
    assert is_valid_uy_rut("001337530015") is False
    assert is_valid_uy_rut("210000000010") is False
    assert is_valid_uy_rut("21133753001A") is False


def test_mask_and_hash_ci() -> None:
    masked = mask_ci("41624853")
    assert masked == "***2485-3"
    assert "41624853" not in masked
    assert mask_ci("C10670261") == "***7026-1"
    assert mask_ci("4.162.485-3") == "***2485-3"
    assert mask_ci("3177638") == "***7763-8"
    assert mask_ci("123") == "***"

    h1 = hash_ci("41624853")
    h2 = hash_ci("C41624853")
    h3 = hash_ci("4.162.485-3")
    assert h1 == h2 == h3
    assert len(h1) == 64
    assert "41624853" not in h1
    assert hash_ci("") == ""


def test_is_ci_query_boundaries() -> None:
    assert is_ci_query("41624853") is True
    assert is_ci_query("4.162.485-3") is True
    assert is_ci_query("4162485-3") is True
    assert is_ci_query("C10670261") is True
    assert is_ci_query("c25527049") is True
    assert is_ci_query("buscar 41624853") is True

    assert is_ci_query("") is False
    assert is_ci_query("211337530015") is False
    assert is_ci_query("210000010019") is False
    assert is_ci_query("19889") is False
    assert is_ci_query("2026") is False
    assert is_ci_query("ASSE") is False
    assert is_ci_query("Ley 18331") is False
    assert is_ci_query("ocds-yfs5dr-1315467") is False


def test_classify_provider_id_preserves_prefix_letters() -> None:
    r1 = classify_provider_id("RU/211337530015")
    assert r1["id_tipo"] == "RUT_UY"
    assert r1["rut_12"] == "211337530015"
    assert r1["id_clean"] == "211337530015"
    assert r1["id_masked"] == "211337530015"
    assert r1["ci_hash"] == ""

    r2 = classify_provider_id("UY-RUT-210129120014")
    assert r2["id_tipo"] == "RUT_UY"
    assert r2["rut_12"] == "210129120014"

    r_arce = classify_provider_id("R211337530015")
    assert r_arce["id_tipo"] == "RUT_UY"
    assert r_arce["rut_12"] == "211337530015"

    r3 = classify_provider_id("URU12345")
    assert r3["id_clean"] == "URU12345"
    assert r3["id_tipo"] == "OTRO"

    r4 = classify_provider_id("C10670261")
    assert r4["id_tipo"] == "CI_UY"
    assert r4["rut_12"] == ""
    assert r4["id_masked"] == "***7026-1"
    assert "10670261" not in r4["id_clean"]
    assert len(r4["ci_hash"]) == 64

    r_masked = classify_provider_id("***7026-1")
    assert r_masked["id_tipo"] == "CI_UY"
    assert r_masked["id_masked"] == "***7026-1"

    r_bare_ci = classify_provider_id("41624853")
    assert r_bare_ci["id_tipo"] == "CI_UY"
    assert r_bare_ci["id_masked"] == "***2485-3"

    r5 = classify_provider_id("XCHN91370220MA3TL8R74W")
    assert r5["id_tipo"] == "EXTRANJERO"
    assert r5["id_clean"] == "XCHN91370220MA3TL8R74W"

    assert classify_provider_id("T99479")["id_tipo"] == "OTRO"
    assert classify_provider_id("")["id_tipo"] == "SIN_ID"
    assert classify_provider_id("RUT:")["id_tipo"] == "SIN_ID"


def test_detect_amount_anomaly() -> None:
    flagged, reason = detect_amount_anomaly("Licitación Abreviada", "UYU", 12_265_830_000)
    assert flagged is True
    assert reason

    assert detect_amount_anomaly("Licitación Abreviada", "UYU", 12_000_000)[0] is False
    assert detect_amount_anomaly("Licitación Pública", "UYU", 200_000_000)[0] is False
    assert detect_amount_anomaly("Compra Directa", "UYU", 30_000_000)[0] is True
    assert detect_amount_anomaly("Licitación Pública", "UYU", 55_000_000_000)[0] is True

    assert detect_amount_anomaly("Compra Directa", "USD", 750_000)[0] is True
    assert detect_amount_anomaly("Licitación Abreviada", "USD", 15_000_000)[0] is True
    assert detect_amount_anomaly("Licitación Pública", "USD", 1_500_000_000)[0] is True
    assert detect_amount_anomaly("Licitación Pública", "USD", 100_000)[0] is False

    assert detect_amount_anomaly("Compra Directa", "UI", 5_000_000)[0] is True
    assert detect_amount_anomaly("Licitación Abreviada", "UYI", 80_000_000)[0] is True
    assert detect_amount_anomaly("Licitación Pública", "UI", 100_000)[0] is False

    flagged_ratio, reason_ratio = detect_amount_anomaly(
        "Licitación Pública", "UYU", 500_000_000, award_value=500_000_000, items_sum=1_000_000
    )
    assert flagged_ratio is True
    assert "Discrepancia" in reason_ratio

    assert detect_amount_anomaly("Licitación Pública", "UYU", 0)[0] is False
    assert detect_amount_anomaly("Licitación Pública", "EUR", 50_000)[0] is False
