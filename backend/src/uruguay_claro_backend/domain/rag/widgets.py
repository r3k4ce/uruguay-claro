"""Extract up to 4 citizen-friendly instant KPI cards from RAG tool outputs."""

from __future__ import annotations

from collections.abc import Callable
from typing import cast

from uruguay_claro_backend.domain.rag.step_formatter import fmt_num_es, fmt_uyu

_CardAdder = Callable[[str, str, str, str, str], None]


def _as_float(val: object) -> float | None:
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        try:
            return float(val)
        except ValueError:
            return None
    return None


def _as_dict(val: object) -> dict[str, object]:
    return cast("dict[str, object]", val) if isinstance(val, dict) else {}


def _extract_calculo(res: dict[str, object], add: _CardAdder) -> None:
    for key, label, sub, tone in (
        ("sueldo_liquido_uyu", "Sueldo líquido", "Estimado mensual", "accent"),
        ("irpf_uyu", "IRPF", "Descuento mensual", "neutral"),
        ("nuevo_alquiler_uyu", "Nuevo alquiler", "Con reajuste oficial", "accent"),
        ("multa_uyu", "Multa estimada", "Referencia SUCIVE", "warn"),
    ):
        num = _as_float(res.get(key))
        if num is not None:
            add(label, fmt_uyu(num), sub, tone, "calculadoras")
    if res.get("tarifa_recomendada"):
        rec = "Doble Horario" if res["tarifa_recomendada"] == "doble_horario" else "Simple"
        add("Tarifa UTE sugerida", rec, "Según consumo ingresado", "accent", "calculadoras")
    ahorro = _as_float(res.get("ahorro_mensual_uyu"))
    if ahorro:
        add(
            "Ahorro estimado",
            f"{fmt_uyu(ahorro)}/mes",
            "Al cambiar de plan",
            "good",
            "calculadoras",
        )
    if res.get("edad_minima_comun") is not None:
        retiro = f"Retiro aprox. {res.get('anio_estimado_retiro', '')}".strip()
        add(
            "Edad jubilatoria", f"{res['edad_minima_comun']} años", retiro, "accent", "calculadoras"
        )
    if res.get("fecha_vencimiento"):
        add(
            "Vencimiento hábil",
            str(res["fecha_vencimiento"]),
            "Sin fines de semana ni feriados",
            "accent",
            "calculadoras",
        )


def _extract_bcu(res: dict[str, object], add: _CardAdder) -> None:
    cots_raw = res.get("cotizaciones")
    if not isinstance(cots_raw, list):
        return
    meta = {
        "USD": ("Dólar BCU", 2, "accent"),
        "USD_BILLETE": ("Dólar BCU", 2, "accent"),
        "UI": ("Unidad Indexada", 4, "neutral"),
        "UR": ("Unidad Reajustable", 2, "neutral"),
    }
    for c_obj in cast("list[object]", cots_raw):
        c = _as_dict(c_obj)
        iso = str(c.get("iso") or "").upper()
        val = c.get("valor_uyu")
        if val is None or iso not in meta:
            continue
        label, dec, tone = meta[iso]
        sub = str(c.get("fecha") or res.get("fecha") or "BCU")
        add(label, f"$U {fmt_num_es(val, dec)}", sub, tone, "semana")


def _extract_parametros(res: dict[str, object], add: _CardAdder) -> None:
    bps = _as_dict(_as_dict(res.get("bps")).get("valores"))
    bpc = _as_float(bps.get("bpc"))
    smn = _as_float(bps.get("smn"))
    if bpc:
        add("BPC vigente", fmt_uyu(bpc), "Base de Prestaciones (BPS)", "accent", "calculadoras")
    if smn:
        add("Salario Mínimo", fmt_uyu(smn), "Referencia BPS", "neutral", "calculadoras")
    ursea = _as_dict(res.get("ursea")).get("combustibles")
    if isinstance(ursea, list):
        for comb_obj in cast("list[object]", ursea):
            comb = _as_dict(comb_obj)
            nom = str(comb.get("nombre") or comb.get("producto") or "")
            prec = comb.get("precio_litro") or comb.get("precio_uyu")
            if "super" in nom.lower() and prec:
                add(
                    "Nafta Súper 95",
                    f"$U {fmt_num_es(prec, 2)}/L",
                    "URSEA / ANCAP",
                    "neutral",
                    "servicios",
                )
                break


def _extract_incentivos(res: dict[str, object], add: _CardAdder) -> None:
    enf = str(res.get("enfoque") or "")
    if enf == "compras_discrecionalidad" and res.get("total_procedimientos_clasificados"):
        add(
            "Compra directa / exc.",
            f"{fmt_num_es(res.get('directa_y_excepcion_pct'), 1)}%",
            f"Sobre {fmt_num_es(res['total_procedimientos_clasificados'], 0)} compras",
            "warn",
            "control",
        )
        add(
            "Licitaciones",
            f"{fmt_num_es(res.get('licitaciones_pct'), 1)}%",
            "Procedimiento competitivo",
            "neutral",
            "control",
        )
        return
    if enf == "cargos_confianza":
        if res.get("total_ocupados_p_y_q"):
            add(
                "Cargos P / Q",
                fmt_num_es(res["total_ocupados_p_y_q"], 0),
                "Particular confianza",
                "warn",
                "parlamento",
            )
        costo = _as_float(res.get("importe_mensual_total_uyu"))
        if costo:
            add("Costo mensual", fmt_uyu(costo), "Escalafones P y Q", "neutral", "parlamento")
        return
    c = _as_dict(res.get("compras_discrecionalidad"))
    p = _as_dict(res.get("pedidos_sin_respuesta"))
    if c.get("directa_y_excepcion_pct"):
        add(
            "Compra directa / exc.",
            f"{fmt_num_es(c['directa_y_excepcion_pct'], 1)}%",
            "ARCE 2026",
            "warn",
            "control",
        )
    if p.get("tasa_no_respuesta_pct"):
        add(
            "Pedidos sin respuesta",
            f"{fmt_num_es(p['tasa_no_respuesta_pct'], 1)}%",
            "Parlamento",
            "warn",
            "parlamento",
        )


def _extract_compras(res: dict[str, object], add: _CardAdder) -> None:
    if res.get("fecha_mas_reciente"):
        add("ARCE actualizado", str(res["fecha_mas_reciente"]), "Última fecha", "neutral", "semana")
    tpm = res.get("totales_por_moneda")
    if isinstance(tpm, dict):
        for mon, tot_raw in list(cast("dict[str, object]", tpm).items())[:1]:
            tot = _as_float(tot_raw) or 0.0
            if tot > 0:
                val_s = fmt_uyu(tot) if mon.upper() == "UYU" else f"{mon} {fmt_num_es(tot, 0)}"
                add("Monto acumulado", val_s, f"En {mon}", "accent", "semana")


def _extract_presupuesto(res: dict[str, object], add: _CardAdder) -> None:
    items_raw = res.get("desglose") or res.get("items")
    if not isinstance(items_raw, list):
        return
    for it_obj in cast("list[object]", items_raw)[:2]:
        it = _as_dict(it_obj)
        lbl = str(it.get("categoria") or it.get("area") or it.get("institucion") or "").strip()
        val = _as_float(it.get("total_uyu") or it.get("monto")) or 0.0
        if lbl and val > 0:
            add(lbl[:26], fmt_uyu(val), "Presupuesto Nacional", "accent", "presupuesto")


def _extract_economia(res: dict[str, object], add: _CardAdder) -> None:
    infl = res.get("inflacion_interanual_pct") or _as_dict(res.get("ipc")).get("interanual_pct")
    desemp = res.get("desempleo_pct") or _as_dict(res.get("empleo")).get("desempleo_pct")
    if infl is not None:
        add("Inflación interanual", f"{fmt_num_es(infl, 2)}%", "INE", "neutral", "semana")
    if desemp is not None:
        add("Desempleo", f"{fmt_num_es(desemp, 1)}%", "INE", "neutral", "semana")


_EXTRACTORS: dict[str, Callable[[dict[str, object], _CardAdder], None]] = {
    "calcular_uruguay": _extract_calculo,
    "consultar_bcu": _extract_bcu,
    "consultar_parametros_oficiales": _extract_parametros,
    "analizar_incentivos_publicos": _extract_incentivos,
    "consultar_compras_estatales": _extract_compras,
    "consultar_presupuesto": _extract_presupuesto,
    "consultar_indicadores_economia": _extract_economia,
}


def extract_answer_widgets(
    tool_outputs: list[tuple[str, dict[str, object]]],
) -> list[dict[str, str]]:
    """Extract up to 4 citizen-friendly instant KPI cards from tool outputs."""
    cards: list[dict[str, str]] = []
    seen: set[str] = set()

    def _add(label: str, value: str, sub: str = "", tone: str = "neutral", view: str = "") -> None:
        lbl, val = label.strip(), value.strip()
        if not lbl or not val or lbl.lower() in seen or len(cards) >= 4:
            return
        seen.add(lbl.lower())
        cards.append(
            {"label": lbl, "value": val, "sub": sub.strip()[:48], "tone": tone, "view": view}
        )

    for fn_name, res in tool_outputs:
        if res.get("error"):
            continue
        extractor = _EXTRACTORS.get(fn_name)
        if extractor is not None:
            extractor(res, _add)
        if len(cards) >= 4:
            break
    return cards[:4]
