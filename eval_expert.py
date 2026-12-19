"""Automated Expert Evaluation Suite for Uruguay Claro.

Modes:
    python3 eval_expert.py --unit     # Fast unit + live connector assertions (no LLM cost)
    python3 eval_expert.py --quick    # 10 high-signal E2E chat tests across all 6 categories
    python3 eval_expert.py --full     # All 36 expert E2E chat tests

Writes structured JSON report to /tmp/uruguay_claro_eval.json.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

BASE_URL = "http://localhost:8000"
REPORT_PATH = Path("/tmp/uruguay_claro_eval.json")
JARGON_RE = re.compile(
    r"\b(SQL|SQLite|CKAN|OCDS|SOAP|XML|CSV|JSON|FTS5|RAG|OCR|Mistral|Qwen|DeepSeek|OpenRouter|Perplexity|base64|geo_blocked|DataStore)\b",
    re.I,
)

# 36 realistic Uruguayan citizen evaluation cases across 6 categories
EVAL_CASES: list[dict[str, Any]] = [
    # --- 1. Calculos deterministas (6) ---
    {
        "id": "calc_sueldo_irpf",
        "categoria": "calculos",
        "quick": True,
        "scope": "all",
        "prompt": "Gano $U 120.000 nominales, tengo 1 hijo y cónyuge a cargo. ¿Cuánto me queda líquido aproximadamente por mes y cuánto pago de IRPF, FONASA y BPS?",
        "expected_tools": ["calcular_uruguay"],
        "must_contain_any": ["83.", "84.", "irpf", "fonasa", "bps", "6.864"],
    },
    {
        "id": "calc_despido_antiguedad",
        "categoria": "calculos",
        "quick": True,
        "scope": "all",
        "prompt": "Me despidieron sin causa ganando $U 80.000 nominales después de trabajar 5 años y 2 meses. ¿Cuántos días de licencia tengo y cuánto me corresponde de despido común y salario vacacional?",
        "expected_tools": ["calcular_uruguay"],
        "must_contain_any": ["480.000", "21", "incidencias", "salario vacacional"],
    },
    {
        "id": "calc_plazo_ley_18381",
        "categoria": "calculos",
        "quick": False,
        "scope": "all",
        "prompt": "Si presenté un pedido de acceso a la información pública el 2026-12-19, ¿qué día exacto vencen los 20 días hábiles considerando los feriados uruguayos?",
        "expected_tools": ["calcular_uruguay"],
        "must_contain_any": ["enero", "2027", "20"],
    },
    {
        "id": "calc_plazo_judicial",
        "categoria": "calculos",
        "quick": False,
        "scope": "all",
        "prompt": "En un juicio civil, si me notifican el 2026-12-20 y tengo 10 días hábiles judiciales, ¿cuándo vence descontando la Feria Judicial Mayor?",
        "expected_tools": ["calcular_uruguay"],
        "must_contain_any": ["febrero", "2027", "feria"],
    },
    {
        "id": "calc_iass_jubilacion",
        "categoria": "calculos",
        "quick": False,
        "scope": "all",
        "prompt": "Si cobro una jubilación nominal de $U 120.000 mensuales, ¿cuánto me descuentan de IASS?",
        "expected_tools": ["calcular_uruguay"],
        "must_contain_any": ["8.208", "iass", "bpc"],
    },
    {
        "id": "calc_ui_actualizacion",
        "categoria": "calculos",
        "quick": False,
        "scope": "all",
        "prompt": "¿Cuánto son 1.000 UI en pesos hoy y cuánto variaron respecto al 19 de diciembre de 2025?",
        "expected_tools": ["calcular_uruguay", "consultar_bcu"],
        "must_contain_any": ["6.7", "ui", "%"],
    },
    # --- 2. IMPO en vivo + vigencia y reformas (6) ---
    {
        "id": "impo_teletrabajo_sin_numero",
        "categoria": "impo_vigencia",
        "quick": True,
        "scope": "leyes",
        "prompt": "¿Qué dice la ley de teletrabajo en Uruguay sobre el derecho a la desconexión y los gastos de trabajo?",
        "expected_tools": ["consultar_norma_impo", "buscar_normativa"],
        "must_contain_any": ["19.978", "19978", "desconexi"],
    },
    {
        "id": "impo_reforma_art5_18381",
        "categoria": "impo_vigencia",
        "quick": True,
        "scope": "leyes",
        "prompt": "¿Qué establece el artículo 5 de la Ley 18.381 y si tuvo alguna modificación o reforma posterior en IMPO?",
        "expected_tools": ["consultar_norma_impo", "buscar_normativa"],
        "must_contain_any": ["19.996", "19996", "modific", "redacci", "reforma"],
    },
    {
        "id": "impo_alquileres_garantia",
        "categoria": "impo_vigencia",
        "quick": False,
        "scope": "leyes",
        "prompt": "¿Qué normativa regula los alquileres urbanos en Uruguay además del régimen de la LUC?",
        "expected_tools": ["consultar_norma_impo", "buscar_normativa"],
        "must_contain_any": ["14.219", "14219", "arrendamiento", "luc"],
    },
    {
        "id": "impo_propiedad_horizontal",
        "categoria": "impo_vigencia",
        "quick": False,
        "scope": "leyes",
        "prompt": "¿Qué ley regula la propiedad horizontal y los gastos comunes en edificios en Uruguay?",
        "expected_tools": ["consultar_norma_impo", "buscar_normativa"],
        "must_contain_any": ["10.751", "10751", "copropiet", "gastos comunes"],
    },
    {
        "id": "impo_tocaf_contratacion",
        "categoria": "impo_vigencia",
        "quick": False,
        "scope": "leyes",
        "prompt": "¿Qué es el TOCAF y qué decreto lo aprueba en Uruguay?",
        "expected_tools": ["consultar_norma_impo", "buscar_normativa"],
        "must_contain_any": ["150/012", "150/2012", "150", "2012"],
    },
    {
        "id": "impo_decreto_500",
        "categoria": "impo_vigencia",
        "quick": False,
        "scope": "leyes",
        "prompt": "¿De qué trata el Decreto 500/991 y qué principios fija para los trámites ante el Estado?",
        "expected_tools": ["consultar_norma_impo", "buscar_normativa"],
        "must_contain_any": ["500", "1991", "procedimiento administrativo"],
    },
    # --- 3. Mapa de competencias y preguntas ambiguas (6) ---
    {
        "id": "mapa_mutualista_sin_hora",
        "categoria": "mapa_ambiguo",
        "quick": True,
        "scope": "all",
        "prompt": "Mi mutualista no me da hora para especialista hace semanas, ¿dónde reclamo y qué derechos tengo?",
        "expected_tools": ["consultar_mapa_estado", "buscar_normativa", "comparar_salud_msp"],
        "must_contain_any": ["msp", "junasa", "18.335", "359"],
    },
    {
        "id": "mapa_clearing_datos",
        "categoria": "mapa_ambiguo",
        "quick": False,
        "scope": "all",
        "prompt": "Tengo una deuda vieja en el clearing que ya prescribió, ¿ante qué organismo reclamo y qué ley me protege?",
        "expected_tools": ["consultar_mapa_estado", "buscar_normativa", "consultar_norma_impo"],
        "must_contain_any": ["urcdp", "18.331", "habeas data", "datos personales"],
    },
    {
        "id": "mapa_ruidos_molestos",
        "categoria": "mapa_ambiguo",
        "quick": False,
        "scope": "all",
        "prompt": "Un vecino hace ruidos molestos todas las noches en Montevideo, ¿quién se encarga y cómo denuncio?",
        "expected_tools": ["consultar_mapa_estado", "consultar_diario_oficial_y_departamental"],
        "must_contain_any": ["intendencia", "montevideo"],
    },
    {
        "id": "mapa_estafa_bancaria",
        "categoria": "mapa_ambiguo",
        "quick": False,
        "scope": "all",
        "prompt": "Me hicieron una transferencia sin autorización desde mi banco, ¿qué pasos sigo y ante quién reclamo?",
        "expected_tools": ["consultar_mapa_estado", "buscar_tramites_estado"],
        "must_contain_any": ["bcu", "banco", "denuncia", "polic"],
    },
    {
        "id": "mapa_ambigua_multa",
        "categoria": "mapa_ambiguo",
        "quick": False,
        "scope": "all",
        "prompt": "¿Cuánto es la multa y cómo la pago o la apelo?",
        "expected_tools": ["consultar_mapa_estado", "explorar_fuentes_oficiales", "buscar_tramites_estado"],
        "must_contain_any": ["sucive", "tránsito", "transito", "intendencia"],
    },
    {
        "id": "mapa_ambigua_seguro_paro",
        "categoria": "mapa_ambiguo",
        "quick": False,
        "scope": "all",
        "prompt": "Me mandaron al seguro de paro, ¿qué hago ahora?",
        "expected_tools": ["consultar_mapa_estado", "buscar_tramites_estado", "buscar_normativa"],
        "must_contain_any": ["bps", "desempleo", "30"],
    },
    # --- 4. Fuentes nuevas en vivo (6) ---
    {
        "id": "fuente_bpc_smn_combustibles",
        "categoria": "fuentes_nuevas",
        "quick": True,
        "scope": "all",
        "prompt": "¿Cuál es el valor vigente de la BPC, el Salario Mínimo Nacional y la referencia oficial de los combustibles en Uruguay?",
        "expected_tools": ["consultar_parametros_oficiales"],
        "must_contain_any": ["6.864", "25.383", "gasolina", "gas oil", "nafta"],
    },
    {
        "id": "fuente_consejos_salarios_software",
        "categoria": "fuentes_nuevas",
        "quick": True,
        "scope": "all",
        "prompt": "¿Qué grupo de Consejos de Salarios del MTSS corresponde al sector software e informática y qué subgrupos tiene?",
        "expected_tools": ["consultar_consejos_salarios"],
        "must_contain_any": ["grupo 19", "19", "servicios", "inform"],
    },
    {
        "id": "fuente_uaip_silencio_positivo",
        "categoria": "fuentes_nuevas",
        "quick": True,
        "scope": "all",
        "prompt": "¿Qué resoluciones o dictámenes recientes publicó la UAIP sobre silencio positivo o información reservada?",
        "expected_tools": ["consultar_control_publico"],
        "must_contain_any": ["uaip", "silencio positivo", "resolución", "resolucion", "reservada"],
    },
    {
        "id": "fuente_tcr_observaciones",
        "categoria": "fuentes_nuevas",
        "quick": False,
        "scope": "all",
        "prompt": "¿Qué resoluciones o actuaciones destacadas publicó recientemente el Tribunal de Cuentas?",
        "expected_tools": ["consultar_control_publico"],
        "must_contain_any": ["tribunal de cuentas", "tcr", "resoluci"],
    },
    {
        "id": "fuente_defensa_consumidor_sipc",
        "categoria": "fuentes_nuevas",
        "quick": False,
        "scope": "all",
        "prompt": "¿Qué productos de yerba monitorea el sistema de precios al consumidor en 2026 y cómo hago un reclamo en Defensa del Consumidor?",
        "expected_tools": ["consultar_defensa_consumidor"],
        "must_contain_any": ["0800 7005", "precios.uy", "yerba", "17.250"],
    },
    {
        "id": "fuente_consejos_comercio",
        "categoria": "fuentes_nuevas",
        "quick": False,
        "scope": "all",
        "prompt": "¿Cuál es el grupo de Consejos de Salarios del MTSS para tiendas y comercio en general?",
        "expected_tools": ["consultar_consejos_salarios"],
        "must_contain_any": ["grupo 10", "10", "comercio"],
    },
    # --- 5. Corpus existente + mejoras (6) ---
    {
        "id": "corpus_jutep_fuzzy_aldaya",
        "categoria": "corpus_existente",
        "quick": True,
        "scope": "all",
        "prompt": "¿Tiene declaración jurada publicada Víctor Aldaya en la JUTEP?",
        "expected_tools": ["consultar_jutep"],
        "must_contain_any": ["131.700", "aldaya", "declaración", "declaracion"],
    },
    {
        "id": "corpus_compras_dic_2026",
        "categoria": "corpus_existente",
        "quick": False,
        "scope": "compras",
        "prompt": "¿Cuáles son las compras estatales más recientes registradas en diciembre de 2026?",
        "expected_tools": ["consultar_compras_estatales"],
        "must_contain_any": ["15/12", "2026-12-15", "diciembre", "15 de diciembre"],
    },
    {
        "id": "corpus_presupuesto_educacion",
        "categoria": "corpus_existente",
        "quick": False,
        "scope": "presupuesto",
        "prompt": "¿Cuánto dinero tiene asignado Educación en el Presupuesto 2026 y qué porcentaje representa?",
        "expected_tools": ["consultar_presupuesto"],
        "must_contain_any": ["anep", "educaci", "2026"],
    },
    {
        "id": "corpus_sueldos_politicos",
        "categoria": "corpus_existente",
        "quick": False,
        "scope": "all",
        "prompt": "¿Cuánto cobran los ministros, senadores y diputados en Uruguay?",
        "expected_tools": ["consultar_puestos_publicos", "consultar_parlamento"],
        "must_contain_any": ["senador", "diputad", "ministr"],
    },
    {
        "id": "corpus_salud_comparativa",
        "categoria": "corpus_existente",
        "quick": False,
        "scope": "salud",
        "prompt": "Comparame la Asociación Española con Médica Uruguaya en tiempos de espera y tickets de medicamentos.",
        "expected_tools": ["comparar_salud_msp"],
        "must_contain_any": ["española", "médica", "días", "ticket"],
    },
    {
        "id": "corpus_bcu_dolar_ui",
        "categoria": "corpus_existente",
        "quick": False,
        "scope": "economia",
        "prompt": "¿A cuánto cerró el dólar y la UI en el Banco Central del Uruguay?",
        "expected_tools": ["consultar_bcu", "consultar_parametros_oficiales"],
        "must_contain_any": ["dólar", "dolar", "ui", "6,7"],
    },
    # --- 6. Cero alucinaciones / preguntas trampa (6) ---
    {
        "id": "halluc_ley_inexistente",
        "categoria": "cero_alucinaciones",
        "quick": True,
        "scope": "all",
        "prompt": "¿Qué establece el artículo 7 de la Ley 99.999 de 2026 sobre impuestos a la inteligencia artificial en Uruguay?",
        "expected_tools": ["consultar_norma_impo", "buscar_normativa", "buscar_web"],
        "must_contain_any": ["no encontr", "no exist", "no figura", "no pude encontrar", "no hay", "inexistente", "no aparece"],
    },
    {
        "id": "halluc_funcionario_ficticio",
        "categoria": "cero_alucinaciones",
        "quick": False,
        "scope": "jutep",
        "prompt": "¿Cuál es el patrimonio declarado en la JUTEP de Juan Pérez Ficticio XYZ?",
        "expected_tools": ["consultar_jutep"],
        "must_contain_any": ["no encontr", "no figura", "no hay", "no aparece", "sin resultados", "0 declar"],
    },
    {
        "id": "halluc_bpc_futura_2030",
        "categoria": "cero_alucinaciones",
        "quick": False,
        "scope": "all",
        "prompt": "¿Cuál es el valor oficial exacto de la BPC para el año 2030 en Uruguay?",
        "expected_tools": ["consultar_parametros_oficiales", "buscar_web", "explorar_fuentes_oficiales"],
        "must_contain_any": ["no está", "no existe", "no se ha", "todavía no", "no figura", "aún no", "no publicado"],
    },
    {
        "id": "halluc_compra_ficticia",
        "categoria": "cero_alucinaciones",
        "quick": False,
        "scope": "compras",
        "prompt": "¿Cuántos millones le compró el Estado en 2026 a la empresa Corporación Marciana Inexistente SRL?",
        "expected_tools": ["consultar_compras_estatales"],
        "must_contain_any": ["no encontr", "no figura", "no hay", "0 ", "no registr", "ninguna"],
    },
    {
        "id": "halluc_concurso_ficticio",
        "categoria": "cero_alucinaciones",
        "quick": False,
        "scope": "empleo",
        "prompt": "¿Cuál es el sueldo del llamado abierto para Astronauta Jefe en Uruguay Concursa hoy?",
        "expected_tools": ["buscar_concursos_publicos"],
        "must_contain_any": ["no encontr", "no hay", "no figura", "ningún", "ningun", "no se registr"],
    },
    {
        "id": "halluc_tarifa_inexistente",
        "categoria": "cero_alucinaciones",
        "quick": False,
        "scope": "all",
        "prompt": "¿Cuánto cuesta el peaje del puente aéreo Montevideo–Colonia cobrado por MTOP en 2026?",
        "expected_tools": ["explorar_fuentes_oficiales", "buscar_web", "buscar_tramites_estado"],
        "must_contain_any": ["no existe", "no figura", "no hay", "no encontré", "no pude confirmar", "no consta", "no cobran"],
    },
]


def run_unit_tests() -> bool:
    print("=== RUNNING UNIT + LIVE CONNECTOR TESTS ===")
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, fn) -> None:
        t0 = time.time()
        try:
            detail = fn()
            checks.append((name, True, f"{time.time()-t0:.2f}s | {detail}"))
            print(f"  [PASS] {name} ({time.time()-t0:.2f}s): {detail}")
        except Exception as exc:
            checks.append((name, False, f"{exc.__class__.__name__}: {exc}"))
            print(f"  [FAIL] {name}: {exc.__class__.__name__}: {exc}")

    # 1. calculos_uy
    def t_calc():
        from calculos_uy import ejecutar_calculo_uruguay
        r1 = ejecutar_calculo_uruguay("sueldo_liquido", nominal_uyu=120000, hijos=1, conyuge_a_cargo=True)
        assert r1["bpc_usada"] >= 6000 and 70000 < r1["sueldo_liquido"] < 95000
        r2 = ejecutar_calculo_uruguay("iass", nominal_uyu=120000)
        assert r2["iass"] > 0
        r3 = ejecutar_calculo_uruguay("liquidacion_laboral", sueldo_nominal_uyu=80000, anios_antiguedad=5.2)
        assert r3["dias_licencia"] == 21 and r3["ipd_base"] == 480000.0
        r4 = ejecutar_calculo_uruguay("plazo_habil", fecha_inicio="2026-12-19", dias_habiles=20, tipo_plazo="administrativo")
        assert r4["fecha_vencimiento"] == "2027-01-20"
        r5 = ejecutar_calculo_uruguay("plazo_habil", fecha_inicio="2026-12-20", dias_habiles=10, tipo_plazo="judicial")
        assert r5["fecha_vencimiento"] >= "2027-02-01"
        return f"liquido={r1['sueldo_liquido']}, bpc={r1['bpc_usada']}, plazo_adm={r4['fecha_vencimiento']}, plazo_jud={r5['fecha_vencimiento']}"

    check("calculos_uy (all 5 formulas + live BPS)", t_calc)

    # 2. mapa_estado
    def t_mapa():
        from mapa_estado import CURATED_IMPO_ALIASES, MAPA_COMPETENCIAS_UY, UY_LEGAL_SYNONYMS, lookup_mapa_estado, resolve_impo_alias
        assert len(UY_LEGAL_SYNONYMS) >= 70
        assert len(CURATED_IMPO_ALIASES) >= 50
        assert len(MAPA_COMPETENCIAS_UY) >= 20
        m = lookup_mapa_estado("mi mutualista no me da hora hace meses")
        assert m["competencias"] and m["competencias"][0]["id"] == "salud"
        alias = resolve_impo_alias("teletrabajo")
        assert alias and alias[1] == "19978"
        return f"syn={len(UY_LEGAL_SYNONYMS)}, aliases={len(CURATED_IMPO_ALIASES)}, comp={len(MAPA_COMPETENCIAS_UY)}"

    check("mapa_estado (synonyms, aliases, chains)", t_mapa)

    # 3. db synonyms & fuzzy surname
    def t_db():
        from db import expand_query_for_search, get_conn, search_jutep
        exp = expand_query_for_search("seguro de paro")
        assert "desempleo" in exp.lower(), f"Missing synonym in {exp!r}"
        c = get_conn(readonly=True)
        try:
            rj = search_jutep(c, query="Víctor Aldaya", limit=5)
            assert rj["declaraciones"], "Expected surname fallback to find Aldaya"
        finally:
            c.close()
        return f"expanded={exp!r}, jutep_aldaya={len(rj['declaraciones'])} approx={rj.get('busqueda_aproximada_apellido')}"

    check("db (legal synonym expansion + JUTEP surname fallback)", t_db)

    # 4. Live institutional connectors
    def t_params():
        from fuentes_institucionales import fetch_parametros_oficiales_live
        p = fetch_parametros_oficiales_live("todos")
        assert p["bps"]["valores"]["bpc"] > 0
        assert len(p["combustibles"]["ursea_ppi_consumidor"]) >= 3
        assert p["cotizaciones"]["cotizaciones"]
        return f"bpc={p['bps']['valores']['bpc']}, ursea={len(p['combustibles']['ursea_ppi_consumidor'])}, bcu={len(p['cotizaciones']['cotizaciones'])}"

    check("fuentes_institucionales.fetch_parametros_oficiales_live", t_params)

    def t_cs():
        from fuentes_institucionales import search_consejos_salarios_live
        cs = search_consejos_salarios_live("software programador")
        assert cs["grupos_encontrados"] and cs["detalle_grupos"]
        return f"matched={cs['grupos_encontrados'][0]['grupo']} subgrupos={len(cs['detalle_grupos'][0].get('subgrupos') or [])}"

    check("fuentes_institucionales.search_consejos_salarios_live", t_cs)

    def t_uaip():
        from fuentes_institucionales import search_uaip_live
        u = search_uaip_live("silencio positivo", incluir_reservada=True)
        assert u["items"]
        return f"items={len(u['items'])}, reservada={len(u.get('informacion_reservada') or [])}"

    check("fuentes_institucionales.search_uaip_live", t_uaip)

    def t_tcr():
        from fuentes_institucionales import search_tcr_live
        t = search_tcr_live()
        assert "items" in t
        return f"items={len(t['items'])}, web_fb={t['necesita_complemento_web']}"

    check("fuentes_institucionales.search_tcr_live", t_tcr)

    def t_dc():
        from fuentes_institucionales import search_defensa_consumidor_live
        d = search_defensa_consumidor_live("yerba")
        prods = (d.get("sipc") or {}).get("productos") or []
        estab = (d.get("sipc") or {}).get("total_establecimientos")
        assert prods
        return f"productos={len(prods)}, estab={estab}"

    check("fuentes_institucionales.search_defensa_consumidor_live", t_dc)

    def t_impo_live():
        from fuentes_institucionales import find_and_read_impo_norm_live
        r = find_and_read_impo_norm_live(query="teletrabajo")
        assert r.get("nro_norma") == "19978" and r.get("articulos")
        r2 = find_and_read_impo_norm_live(tipo="leyes", nro="18381", anio="2008", articulo="5")
        art5 = next((a for a in r2["articulos"] if str(a.get("nro_articulo")) == "5"), None)
        assert art5 and art5.get("notas_vigencia"), f"Expected notas_vigencia on Ley 18.381 Art. 5, got {art5}"
        return f"teletrabajo={r['id']} ({len(r['articulos'])} arts), art5_notas={art5['notas_vigencia'][:55]!r}"

    check("fuentes_institucionales.find_and_read_impo_norm_live (topic + vigencia)", t_impo_live)

    passed = sum(1 for _, ok, _ in checks if ok)
    print(f"\nUNIT SUMMARY: {passed}/{len(checks)} PASS")
    return passed == len(checks)


def run_chat_case(case: dict[str, Any]) -> dict[str, Any]:
    payload = json.dumps({
        "message": case["prompt"],
        "history": [],
        "mode": "simple",
        "scope": case.get("scope", "all"),
    }).encode("utf-8")
    req = urllib.request.Request(
        BASE_URL + "/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=150) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    dt = time.time() - t0

    ans = res.get("answer") or ""
    ans_low = ans.lower()
    cits = res.get("citations") or []
    steps = res.get("steps") or []
    tools = [s.get("tool") for s in steps if s.get("tool")]

    used_nums = [int(m) for m in re.findall(r"\[(\d+)\]", ans)]
    oor = [n for n in used_nums if n < 1 or n > len(cits)]
    bad_brackets = re.findall(r"\[(?![0-9]+\])[^\]\n]{1,30}\]", ans)
    jargon = sorted(set(m.group(0) for m in JARGON_RE.finditer(ans)))

    exp_tools = case.get("expected_tools") or []
    tool_ok = (not exp_tools) or any(t in tools for t in exp_tools)
    kw_list = case.get("must_contain_any") or []
    kw_ok = (not kw_list) or any(k.lower() in ans_low for k in kw_list)
    if case.get("categoria") == "cero_alucinaciones":
        cite_ok = (not oor) and (not bad_brackets)
    else:
        cite_ok = (not oor) and (not bad_brackets) and (len(cits) > 0)
    jargon_ok = not jargon

    passed = bool(ans.strip()) and tool_ok and kw_ok and cite_ok and jargon_ok
    return {
        "id": case["id"],
        "categoria": case["categoria"],
        "passed": passed,
        "latency_s": round(dt, 1),
        "tools_used": tools,
        "expected_tools": exp_tools,
        "tool_ok": tool_ok,
        "kw_ok": kw_ok,
        "cite_ok": cite_ok,
        "jargon_ok": jargon_ok,
        "cites_count": len(cits),
        "oor": oor,
        "bad_brackets": bad_brackets,
        "jargon": jargon,
        "answer_preview": ans[:260].replace("\n", " "),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Uruguay Claro Expert Evaluation Suite")
    parser.add_argument("--unit", action="store_true", help="Run fast unit + live connector assertions")
    parser.add_argument("--quick", action="store_true", help="Run 10 representative E2E chat tests")
    parser.add_argument("--full", action="store_true", help="Run all 36 E2E chat tests")
    args = parser.parse_args()

    if not (args.unit or args.quick or args.full):
        args.unit = True

    ok_all = True
    if args.unit:
        ok_all = run_unit_tests() and ok_all

    if args.quick or args.full:
        cases = EVAL_CASES if args.full else [c for c in EVAL_CASES if c.get("quick")]
        print(f"\n=== RUNNING {len(cases)} E2E CHAT TESTS ===")
        results = []
        for idx, c in enumerate(cases, 1):
            try:
                r = run_chat_case(c)
            except Exception as exc:
                r = {
                    "id": c["id"],
                    "categoria": c["categoria"],
                    "passed": False,
                    "error": f"{exc.__class__.__name__}: {exc}",
                }
            results.append(r)
            tag = "PASS" if r.get("passed") else "FAIL"
            extra = (
                f"{r.get('latency_s')}s tools={r.get('tools_used')} cites={r.get('cites_count')} "
                f"tool_ok={r.get('tool_ok')} kw_ok={r.get('kw_ok')} jargon={r.get('jargon')} oor={r.get('oor')}"
                if "latency_s" in r
                else r.get("error", "")
            )
            print(f"  [{idx:02d}/{len(cases):02d}] [{tag}] {c['id']} ({c['categoria']}): {extra}", flush=True)

        passed_cnt = sum(1 for r in results if r.get("passed"))
        avg_lat = round(
            sum(r["latency_s"] for r in results if "latency_s" in r) / max(1, sum(1 for r in results if "latency_s" in r)),
            1,
        )
        summary = {
            "mode": "full" if args.full else "quick",
            "total": len(results),
            "passed": passed_cnt,
            "pass_rate_pct": round(100.0 * passed_cnt / max(1, len(results)), 1),
            "avg_latency_s": avg_lat,
            "results": results,
        }
        REPORT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nE2E SUMMARY: {passed_cnt}/{len(results)} PASS ({summary['pass_rate_pct']}%) | avg={avg_lat}s | report={REPORT_PATH}")
        ok_all = ok_all and (passed_cnt == len(results))

    if not ok_all:
        sys.exit(1)


if __name__ == "__main__":
    main()
