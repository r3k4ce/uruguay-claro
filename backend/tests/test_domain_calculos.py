"""Tests for domain.calculos package and reconnected live BPS/UTE/SUCIVE connectors."""

from __future__ import annotations

import gzip
import io
import urllib.error
from datetime import date
from typing import cast
from unittest.mock import MagicMock, patch

import pytest

from uruguay_claro_backend.connectors import fuentes_servicios
from uruguay_claro_backend.connectors.institucionales import parametros
from uruguay_claro_backend.domain.calculos import bps_live as bps_mod
from uruguay_claro_backend.domain.calculos import (
    calc_actualizacion_monetaria,
    calc_edad_jubilatoria,
    calc_iass,
    calc_liquidacion_laboral,
    calc_multa_sucive,
    calc_plazo_habil,
    calc_reajuste_alquiler,
    calc_regimen_independiente,
    calc_sueldo_liquido,
    calc_tarifa_ute,
    ejecutar_calculo_uruguay,
    fetch_bps_valores_live,
    fetch_sucive_calendario_live,
    fetch_ute_tarifas_live,
)
from uruguay_claro_backend.domain.calculos import tarifas_vivienda as tv_mod


def _fake_http_resp(payload: bytes) -> MagicMock:
    resp = MagicMock()
    resp.read.return_value = payload
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


def test_fetch_bps_valores_live_parses_gzip_and_caches() -> None:
    bps_mod.clear_bps_cache()
    html_doc = """
    <html><body>
    Última modificación: 15/01/2026
    <table>
      <tr><td>Base de Prestaciones y Contribuciones (BPC)</td><td>$ 6.864,00</td></tr>
      <tr><td>Salario Mínimo Nacional</td><td>$ 25.383,00</td></tr>
      <tr><td>Base Ficta de Contribución (BFC)</td><td>$ 1.847,96</td></tr>
      <tr><td>Cuota Mutual - Construcción</td><td>$ 9.999,00</td></tr>
      <tr><td>Cuota Mutual</td><td>$ 1.880,00</td></tr>
      <tr><td>Unidad Indexada (UI)</td><td>$ 6,7500</td></tr>
      <tr><td>Unidad Reajustable (UR)</td><td>$ 1.960,00</td></tr>
    </table>
    </body></html>
    """.encode()
    gz = gzip.compress(html_doc)
    with patch("urllib.request.urlopen", return_value=_fake_http_resp(gz)):
        res = fetch_bps_valores_live(force_refresh=True)
        assert res["desde_vivo"] is True
        vals = cast("dict[str, float]", res["valores"])
        assert vals["bpc"] == 6864.0
        assert vals["cuota_mutual"] == 1880.0
        assert vals["ui_bps"] == 6.75
        assert res["fecha_actualizacion"] == "15/01/2026"
        cached = fetch_bps_valores_live(force_refresh=False)
        assert cached["desde_vivo"] is True

    bps_mod.clear_bps_cache()
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
        fb = fetch_bps_valores_live(force_refresh=True)
    assert fb["desde_vivo"] is False
    assert cast("dict[str, float]", fb["valores"])["bpc"] > 0


def test_fetch_bps_valores_live_latin1_and_parametros_reconnect() -> None:
    bps_mod.clear_bps_cache()
    raw = (
        "<html>Última modificación: 01/02/2026"
        "<table><tr><td>Base de Prestaciones y Contribuciones (BPC)</td><td>$ 7.000,00</td></tr>"
        "</table></html>"
    ).encode("latin-1")
    with patch("urllib.request.urlopen", return_value=_fake_http_resp(raw)):
        out = parametros.fetch_parametros_oficiales_live("bps")
    bps_block = cast("dict[str, object]", out["bps"])
    assert bps_block["desde_vivo"] is True
    assert cast("dict[str, float]", bps_block["valores"])["bpc"] == 7000.0


def test_calc_sueldo_liquido_brackets_and_fonasa_cases() -> None:
    fake_bps: dict[str, object] = {
        "valores": {"bpc": 6864.0, "tope_16713_c": 288836.0},
        "fecha_actualizacion": "2026-01",
        "desde_vivo": False,
        "url_fuente": "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478",
    }
    with patch(
        "uruguay_claro_backend.domain.calculos.laboral.fetch_bps_valores_live",
        return_value=fake_bps,
    ):
        low = calc_sueldo_liquido(15000.0)
        assert low["tasa_fonasa_pct"] == 3.0
        assert low["irpf"] == 0.0
        assert cast("float", low["sueldo_liquido"]) < 15000.0

        mid_fam = calc_sueldo_liquido(
            80000.0,
            hijos=1,
            conyuge_a_cargo=True,
            cuota_hipoteca_mensual_uyu=10000.0,
        )
        assert mid_fam["tasa_fonasa_pct"] == 8.0
        assert mid_fam["irpf_ficto_6_aplicado"] is True
        assert mid_fam["irpf_tasa_deduccion_pct"] == 14.0

        high = calc_sueldo_liquido(350000.0, hijos_discapacidad=1, conyuge_a_cargo=False)
        assert high["tasa_fonasa_pct"] == 6.0
        assert high["irpf_tasa_deduccion_pct"] == 8.0
        assert high["bps_jubilatorio"] == round(288836.0 * 0.15, 2)

        conyuge_only = calc_sueldo_liquido(50000.0, conyuge_a_cargo=True)
        assert conyuge_only["tasa_fonasa_pct"] == 6.5

        single = calc_sueldo_liquido(50000.0)
        assert single["tasa_fonasa_pct"] == 4.5


def test_calc_iass_and_liquidacion_laboral() -> None:
    fake_bps: dict[str, object] = {
        "valores": {"bpc": 6864.0, "tope_16713_c": 288836.0},
        "fecha_actualizacion": "2026-01",
        "desde_vivo": False,
        "url_fuente": "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478",
    }
    with patch(
        "uruguay_claro_backend.domain.calculos.laboral.fetch_bps_valores_live",
        return_value=fake_bps,
    ):
        exempt = calc_iass(50000.0)
        assert exempt["iass"] == 0.0

        taxed = calc_iass(120000.0)
        assert cast("float", taxed["iass"]) > 0
        assert cast("float", taxed["liquido_estimado"]) < 120000.0

        base_liq = calc_liquidacion_laboral(60000.0, anios_antiguedad=6.2, meses_semestre=6)
        assert base_liq["dias_licencia"] == 21
        assert base_liq["mensualidades_ipd"] == 6
        assert base_liq["despido_especial"] is None

        emb = calc_liquidacion_laboral(
            50000.0, anios_antiguedad=2.0, meses_semestre=4, despido_especial="embarazo"
        )
        assert cast("dict[str, object]", emb["despido_especial"])["tipo"] == "embarazo"

        enf = calc_liquidacion_laboral(50000.0, anios_antiguedad=2.0, despido_especial="enfermedad")
        assert cast("dict[str, object]", enf["despido_especial"])["ley"] == "Ley 14.407 (Art. 23)"

        acc = calc_liquidacion_laboral(
            50000.0, anios_antiguedad=2.0, despido_especial="accidente_trabajo"
        )
        assert cast("dict[str, object]", acc["despido_especial"])["ley"] == "Ley 16.074 (Art. 69)"

        zero = calc_liquidacion_laboral(0.0, anios_antiguedad=0.0)
        assert zero["mensualidades_ipd"] == 0


def test_calc_plazo_habil_admin_judicial_and_invalid_date() -> None:
    admin = calc_plazo_habil("2026-04-30", dias_habiles=2, tipo_plazo="administrativo")
    # May 1 is Labor Day, May 2-3 weekend -> May 4, May 5
    assert admin["fecha_vencimiento"] == "2026-05-05"
    assert any(
        "Trabajadores" in d["motivo"]
        for d in cast("list[dict[str, str]]", admin["feriados_descontados"])
    )

    jud = calc_plazo_habil("2026-06-30", dias_habiles=2, tipo_plazo="judicial")
    # July 1-15 is Feria Judicial Menor -> resumes July 16, July 17
    assert jud["fecha_vencimiento"] == "2026-07-17"
    assert date.fromisoformat(str(jud["fecha_vencimiento"])).month == 7

    dmy = calc_plazo_habil("01/03/2026", dias_habiles=5, tipo_plazo="otro")
    assert dmy["tipo_plazo"] == "administrativo"

    with pytest.raises(ValueError, match="Formato de fecha"):
        calc_plazo_habil("31-99-bad", dias_habiles=3)


def test_calc_actualizacion_monetaria_all_paths() -> None:
    same = calc_actualizacion_monetaria(1000.0, "pesos", "UYU")
    assert same["monto_convertido"] == 1000.0

    bad_orig = calc_actualizacion_monetaria(100.0, "XYZ", "UYU")
    assert "error" in bad_orig
    bad_dest = calc_actualizacion_monetaria(100.0, "UYU", "XYZ")
    assert "error" in bad_dest

    with patch(
        "uruguay_claro_backend.connectors.economia.fetch_macro_indicators",
        return_value={
            "actualizado_en": "2026-04",
            "ine": {
                "indicadores": [{"texto": "IPC interanual 4,5 %"}],
                "url_fuente": "https://www.gub.uy/instituto-nacional-estadistica/",
            },
        },
    ):
        ipc = calc_actualizacion_monetaria(5000.0, "IPC", "UYU")
        assert ipc["tipo"] == "ipc_referencia"
        assert len(cast("list[object]", ipc["indicadores_ipc"])) == 1

    with patch(
        "uruguay_claro_backend.connectors.economia.fetch_bcu_rates",
        return_value={
            "fecha_cierre": "2026-04-10",
            "fuente": "BCU",
            "url_fuente": "https://www.bcu.gub.uy/",
            "cotizaciones": [
                {"iso": "UI", "valor_uyu": 6.5},
                {"iso": "USD", "valor_uyu": 40.0},
            ],
            "variaciones": [
                {
                    "iso": "UI",
                    "valor_inicial_uyu": 6.0,
                    "valor_final_uyu": 6.5,
                    "variacion_pct": 8.33,
                },
                {
                    "iso": "USD",
                    "valor_inicial_uyu": 38.0,
                    "valor_final_uyu": 40.0,
                    "variacion_pct": 5.26,
                },
            ],
        },
    ):
        conv = calc_actualizacion_monetaria(
            1000.0,
            "UI",
            "USD",
            fecha_desde="2025-04-10",
        )
        assert conv["monto_uyu_equivalente"] == 6500.0
        assert conv["monto_convertido"] == 162.5
        hist = cast("dict[str, object]", conv["comparacion_historica"])
        assert "variacion_cruzada_pct" in hist

    with patch(
        "uruguay_claro_backend.connectors.economia.fetch_bcu_rates",
        return_value={"error": "sin datos", "url_fuente": "https://www.bcu.gub.uy/"},
    ):
        err = calc_actualizacion_monetaria(100.0, "UI", "UYU")
        assert "error" in err


def test_ute_sucive_tarifas_and_live_reconnect() -> None:
    tv_mod.clear_tarifas_cache()
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("down")):
        ute_fb = fetch_ute_tarifas_live(force_refresh=True)
        suc_fb = fetch_sucive_calendario_live(force_refresh=True)
    assert ute_fb["desde_vivo"] is False
    assert suc_fb["desde_vivo"] is False

    fake_sucive_html = (
        b"CALENDARIO DE VENCIMIENTOS 2026 "
        b"CUOTA 1 ENE. 20 CUOTA 2 MAR. 20 CUOTA 3 MAY. 20 CUOTA 4 JUL. 20"
    )
    with patch("urllib.request.urlopen", return_value=_fake_http_resp(fake_sucive_html)):
        suc_live = fetch_sucive_calendario_live(force_refresh=True)
    assert suc_live["desde_vivo"] is True
    assert len(cast("list[object]", suc_live["cuotas"])) == 4

    with patch(
        "uruguay_claro_backend.domain.calculos.tarifas_vivienda.fetch_ute_tarifas_live",
        return_value=ute_fb,
    ):
        cmp_low = calc_tarifa_ute(120.0, potencia_kw=3.7, pct_punta=50.0)
        assert cmp_low["tarifa_recomendada"] in ("simple", "doble_horario")
        cmp_dh = calc_tarifa_ute(600.0, potencia_kw=4.6, pct_punta=10.0)
        assert cmp_dh["tarifa_recomendada"] == "doble_horario"

    with (
        patch(
            "uruguay_claro_backend.domain.calculos.tarifas_vivienda.fetch_ute_tarifas_live",
            return_value=ute_fb,
        ),
        patch(
            "uruguay_claro_backend.domain.calculos.tarifas_vivienda.fetch_sucive_calendario_live",
            return_value=suc_live,
        ),
        patch(
            "uruguay_claro_backend.connectors.institucionales.parametros.fetch_parametros_oficiales_live",
            return_value={"combustibles": {"ursea_ppi_consumidor": []}},
        ),
    ):
        bundle = fuentes_servicios.fetch_tarifas_publicas_live()
    assert "ute" in bundle
    assert "sucive" in bundle
    assert "combustibles" in bundle


def test_parse_ute_pdf_rates_and_live_fetch() -> None:
    sample_text = (
        "Vigente desde el 01/01/2026\n"
        "TARIFA RESIDENCIAL SIMPLE\n"
        "1 kWh a 100 kWh 6,744\n"
        "101 kWh a 600 kWh 8,452\n"
        "601 kWh en adelante 10,539\n"
        "Cargo por potencia contratada 83,20\n"
        "Cargo Fijo mensual 324,90\n"
        "TARIFA RESIDENCIAL DOBLE HORARIO\n"
        "Lunes a Viernes 4,771 12,034 83,20 488,00\n"
        "Períodos horarios"
    )
    fake_page = MagicMock()
    fake_page.extract_text.return_value = sample_text
    fake_reader = MagicMock()
    fake_reader.pages = [fake_page]

    tv_mod.clear_tarifas_cache()
    html_page = b'<a href="/files/Pliego Tarifario 2026.pdf">Pliego</a>'
    with (
        patch(
            "urllib.request.urlopen",
            side_effect=[_fake_http_resp(html_page), _fake_http_resp(b"%PDF-1.4")],
        ),
        patch("pypdf.PdfReader", return_value=fake_reader),
    ):
        parsed = fetch_ute_tarifas_live(force_refresh=True)
    assert parsed["desde_vivo"] is True
    assert cast("dict[str, float]", parsed["simple"])["tramo1_precio"] == 6.744
    assert isinstance(io.BytesIO(b"x").read(), bytes)


def test_alquiler_jubilacion_independiente_sucive_and_dispatcher() -> None:
    manual = calc_reajuste_alquiler(20000.0, regimen="ley_14219", porcentaje_variacion=5.0)
    assert manual["nuevo_alquiler_uyu"] == 21000.0

    with patch(
        "uruguay_claro_backend.connectors.economia.fetch_macro_indicators",
        return_value={"ine": {"indicadores": [{"texto": "IPC últimos 12 meses 4,8%"}]}},
    ):
        ipc_rent = calc_reajuste_alquiler(20000.0, regimen="luc_ipc")
        assert ipc_rent["variacion_aplicada_pct"] == 4.8

    with patch(
        "uruguay_claro_backend.connectors.economia.fetch_bcu_rates",
        return_value={
            "variaciones": [{"iso": "UR", "variacion_pct": 6.2}],
            "fecha_cierre": "2026-04-01",
        },
    ):
        ur_rent = calc_reajuste_alquiler(20000.0, regimen="ley_14219")
        assert ur_rent["variacion_aplicada_pct"] == 6.2

    assert "error" in calc_edad_jubilatoria(1800)
    for yr, exp_age in [(1970, 60), (1973, 61), (1974, 62), (1975, 63), (1976, 64), (1990, 65)]:
        j = calc_edad_jubilatoria(yr, anios_servicios=38.0, hijos_computados=2)
        assert j["edad_minima_comun"] == exp_age

    fake_bps: dict[str, object] = {
        "valores": {
            "bpc": 6864.0,
            "bfc": 1847.96,
            "cuota_mutual": 1880.0,
            "ui_bps": 6.7,
            "ur_bps": 1950.0,
            "tope_16713_c": 288836.0,
        },
        "fecha_actualizacion": "2026-01",
        "desde_vivo": False,
        "url_fuente": "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478",
    }
    with (
        patch(
            "uruguay_claro_backend.domain.calculos.tarifas_vivienda.fetch_bps_valores_live",
            return_value=fake_bps,
        ),
        patch(
            "uruguay_claro_backend.connectors.economia.fetch_bcu_rates",
            return_value={
                "cotizaciones": [
                    {"iso": "UI", "valor_uyu": 6.75},
                    {"iso": "UR", "valor_uyu": 1955.0},
                ]
            },
        ),
        patch(
            "uruguay_claro_backend.domain.calculos.tarifas_vivienda.fetch_sucive_calendario_live",
            return_value={"anio": "2026", "cuotas": [], "desde_vivo": False},
        ),
    ):
        ind = calc_regimen_independiente(
            60000.0, actividad="comercio_oficio", conyuge_a_cargo=True, hijos=1
        )
        assert ind["regimen_sugerido"] == "Monotributo"
        prof = calc_regimen_independiente(180000.0, actividad="profesional")
        assert prof["regimen_sugerido"] == "Unipersonal Servicios Personales"
        suc = calc_multa_sucive(unidades_ur=2.0, patente_anual_uyu=12000.0)
        assert suc["multa_uyu"] == 3910.0
        assert (
            cast("dict[str, float]", suc["patente"])["pago_contado_anual_20pct_off_uyu"] == 9600.0
        )

    # Dispatcher tests
    with patch(
        "uruguay_claro_backend.domain.calculos.laboral.fetch_bps_valores_live",
        return_value=fake_bps,
    ):
        d_iass = ejecutar_calculo_uruguay("iass", {"nominal_uyu": 50000.0})
        assert d_iass["tipo_calculo"] == "iass"
        d_liq = ejecutar_calculo_uruguay(
            "liquidacion_laboral", {"nominal_uyu": 40000.0, "anios_antiguedad": 1}
        )
        assert d_liq["tipo_calculo"] == "liquidacion_laboral"
    d_bad = ejecutar_calculo_uruguay("inexistente", {})
    assert "error" in d_bad
    d_args = ejecutar_calculo_uruguay("edad_jubilatoria", {"campo_malo": 1})
    assert "error" in d_args
    d_alias = ejecutar_calculo_uruguay("jubilacion", {"anio_nacimiento": 1990})
    assert d_alias["tipo_calculo"] == "edad_jubilatoria"
