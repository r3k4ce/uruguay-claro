"""Live official economic connectors (BCU SOAP FX rates, INE headline, MEF fiscal)."""

from __future__ import annotations

import concurrent.futures
import html
import re
import urllib.error
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import cast

from uruguay_claro_backend.connectors.http_client import TtlCache, fetch_text, post_text

BCU_ULTIMO_CIERRE_URL = "https://cotizaciones.bcu.gub.uy/wscotizaciones/servlet/awsultimocierre"
BCU_COTIZACIONES_URL = "https://cotizaciones.bcu.gub.uy/wscotizaciones/servlet/awsbcucotizaciones"
BCU_SOURCE_URL = "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx"
INE_HOME_URL = "https://www.gub.uy/instituto-nacional-estadistica/"
INE_IPC_URL = "https://www.gub.uy/instituto-nacional-estadistica/indice-precios-consumo"
MEF_FISCAL_URL = (
    "https://www.gub.uy/ministerio-economia-finanzas/tematica/resultados-del-sector-publico"
)

BCU_CODES: dict[str, int] = {
    "USD": 2225,
    "USD_INTERBANCARIO": 2222,
    "EUR": 1111,
    "BRL": 1000,
    "ARS": 500,
    "UI": 9800,
    "UR": 9900,
}

BCU_LABELS: dict[int, tuple[str, str]] = {
    2225: ("USD", "Dólar USA (billete)"),
    2222: ("USD_INT", "Dólar USA (interbancario)"),
    1111: ("EUR", "Euro"),
    1000: ("BRL", "Real brasileño"),
    500: ("ARS", "Peso argentino"),
    9800: ("UI", "Unidad Indexada (UI)"),
    9900: ("UR", "Unidad Reajustable (UR)"),
}

_DEFAULT_KEYS = ("USD", "EUR", "BRL", "ARS", "UI", "UR")
_ALIAS_MAP: dict[str, str] = {
    "usd": "USD",
    "dolar": "USD",
    "dólar": "USD",
    "dolares": "USD",
    "dólares": "USD",
    "dolar billete": "USD",
    "dls": "USD",
    "interbancario": "USD_INTERBANCARIO",
    "dolar fondo": "USD_INTERBANCARIO",
    "usd_interbancario": "USD_INTERBANCARIO",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "brl": "BRL",
    "real": "BRL",
    "reales": "BRL",
    "ars": "ARS",
    "peso argentino": "ARS",
    "pesos argentinos": "ARS",
    "ui": "UI",
    "u.i.": "UI",
    "unidad indexada": "UI",
    "unidades indexadas": "UI",
    "ur": "UR",
    "u.r.": "UR",
    "unidad reajustable": "UR",
    "unidades reajustables": "UR",
}

_LATEST_TTL = 1800.0
_HISTORICAL_TTL = 21600.0
_MACRO_TTL = 21600.0
_WEEKEND_FIRST_DAY = 5
_INE_KEYWORDS = (
    "índice",
    "indice",
    "tasa de",
    "desempleo",
    "empleo",
    "actividad",
    "pobreza",
    "inflaci",
)

_CIERRE_CACHE: TtlCache[str] = TtlCache(max_entries=4)
_RATES_CACHE: TtlCache[dict[str, object]] = TtlCache(max_entries=64)
_MACRO_CACHE: TtlCache[dict[str, object]] = TtlCache(max_entries=4)

_CIERRE_RE = re.compile(r"<Fecha>(\d{4}-\d{2}-\d{2})</Fecha>")
_DATO_RE = re.compile(r"<datoscotizaciones\.dato[^>]*>([\s\S]*?)</datoscotizaciones\.dato>")
_FIELD_RE = re.compile(r"<(\w+)>([^<]*)</\1>")
_ISO_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")
_DMY_DATE_RE = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})")
_SCRIPT_STYLE_RE = re.compile(
    r"<script[\s\S]*?</script>|<style[\s\S]*?</style>",
    flags=re.IGNORECASE,
)
_LI_RE = re.compile(r"<li[^>]*>([\s\S]{0,600}?)</li>")
_PDF_LINK_RE = re.compile(
    r'<a[^>]+href="([^"]+\.pdf[^"]*)"[^>]*>([\s\S]*?)</a>',
    flags=re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_FISCAL_RES_RE = re.compile(
    r"(En los doce meses cerrados a [^.]*?PIB[^.]*\.)",
    flags=re.IGNORECASE,
)
_FISCAL_ALT_RE = re.compile(
    r"([^.]{20,160}resultado[^.]{0,120}%\s*del\s*PIB[^.]*\.)",
    flags=re.IGNORECASE,
)


def _normalize_monedas(monedas: list[str] | str | None) -> list[str]:
    if not monedas:
        return list(_DEFAULT_KEYS)
    if isinstance(monedas, str):
        raw_list = [p.strip() for p in re.split(r"[,;/]+", monedas) if p.strip()]
    else:
        raw_list = [p.strip() for p in monedas if p.strip()]
    out: list[str] = []
    for item in raw_list:
        low = item.lower()
        if low in ("todas", "all", "todos"):
            return list(_DEFAULT_KEYS)
        mapped = _ALIAS_MAP.get(low) or (item.upper() if item.upper() in BCU_CODES else None)
        if mapped and mapped not in out:
            out.append(mapped)
    return out or list(_DEFAULT_KEYS)


def _bcu_soap(url: str, action: str, body_xml: str, timeout: float = 12.0) -> str:
    envelope = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"'
        ' xmlns:cot="Cotiza">'
        f"<soapenv:Header/><soapenv:Body>{body_xml}</soapenv:Body></soapenv:Envelope>"
    )
    return post_text(
        url,
        envelope,
        timeout=timeout,
        headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f"Cotizaaction/{action}",
        },
    )


def fetch_bcu_ultimo_cierre(*, force_refresh: bool = False) -> str:
    """Return latest BCU closing date (``YYYY-MM-DD``), cached 30 min."""
    if not force_refresh:
        cached = _CIERRE_CACHE.get("ultimo", _LATEST_TTL)
        if cached:
            return cached
    try:
        xml_txt = _bcu_soap(
            BCU_ULTIMO_CIERRE_URL,
            "AWSULTIMOCIERRE.Execute",
            "<cot:wsultimocierre.Execute/>",
        )
        m = _CIERRE_RE.search(xml_txt)
        if m:
            fecha = m.group(1)
            _CIERRE_CACHE.set("ultimo", fecha)
            return fecha
    except (urllib.error.URLError, TimeoutError, OSError):
        pass
    d = date.today()
    while d.weekday() >= _WEEKEND_FIRST_DAY:
        d -= timedelta(days=1)
    return d.isoformat()


def _parse_iso_date(val: str | None) -> str | None:
    if not val:
        return None
    s = val.strip()
    m = _ISO_DATE_RE.fullmatch(s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            return None
    m2 = _DMY_DATE_RE.fullmatch(s)
    if m2:
        try:
            return date(int(m2.group(3)), int(m2.group(2)), int(m2.group(1))).isoformat()
        except ValueError:
            return None
    return None


def _safe_float(raw: str | None) -> float:
    try:
        return float(raw or 0.0)
    except ValueError:
        return 0.0


def query_bcu_range(codes: list[int], fd: str, fh: str) -> list[dict[str, object]]:
    """Query BCU SOAP exchange rates for explicit currency codes and ISO date bounds."""
    return _query_bcu_range(codes, fd, fh)


def _query_bcu_range(codes: list[int], fd: str, fh: str) -> list[dict[str, object]]:
    items_xml = "".join(f"<cot:item>{c}</cot:item>" for c in codes)
    body = (
        "<cot:wsbcucotizaciones.Execute><cot:Entrada>"
        f"<cot:Moneda>{items_xml}</cot:Moneda>"
        f"<cot:FechaDesde>{fd}</cot:FechaDesde><cot:FechaHasta>{fh}</cot:FechaHasta>"
        "<cot:Grupo>0</cot:Grupo></cot:Entrada></cot:wsbcucotizaciones.Execute>"
    )
    xml_txt = _bcu_soap(BCU_COTIZACIONES_URL, "AWSBCUCOTIZACIONES.Execute", body)
    records: list[dict[str, object]] = []
    for blk in _DATO_RE.findall(xml_txt):
        fields = dict(_FIELD_RE.findall(blk))
        cod = int(_safe_float(fields.get("Moneda")))
        if not cod:
            continue
        iso_key, label = BCU_LABELS.get(
            cod,
            (fields.get("CodigoISO") or str(cod), fields.get("Nombre") or str(cod)),
        )
        tcc = _safe_float(fields.get("TCC"))
        tcv = _safe_float(fields.get("TCV"))
        arb = _safe_float(fields.get("ArbAct"))
        records.append(
            {
                "fecha": fields.get("Fecha") or "",
                "codigo": cod,
                "iso": iso_key,
                "nombre": label,
                "compra_uyu": round(tcc, 4),
                "venta_uyu": round(tcv, 4),
                "valor_uyu": round(tcv or tcc, 4),
                "arbitraje": round(arb, 4),
            }
        )
    return records


def _summarize_bcu_records(
    codes: list[int],
    records: list[dict[str, object]],
    fd: str,
    fh: str,
    ultimo: str,
) -> dict[str, object]:
    by_code: dict[int, list[dict[str, object]]] = {}
    for rec in records:
        by_code.setdefault(cast("int", rec["codigo"]), []).append(rec)
    for lst in by_code.values():
        lst.sort(key=lambda x: str(x["fecha"]))

    cotizaciones: list[dict[str, object]] = []
    variaciones: list[dict[str, object]] = []
    for cod in codes:
        series = by_code.get(cod) or []
        if not series:
            continue
        last = series[-1]
        cotizaciones.append(last)
        if len(series) >= 2 and fd != fh:
            first = series[0]
            v0 = cast("float", first["valor_uyu"])
            v1 = cast("float", last["valor_uyu"])
            pct = round(((v1 - v0) / v0) * 100.0, 2) if v0 else 0.0
            variaciones.append(
                {
                    "iso": last["iso"],
                    "nombre": last["nombre"],
                    "fecha_inicial": first["fecha"],
                    "valor_inicial_uyu": v0,
                    "fecha_final": last["fecha"],
                    "valor_final_uyu": v1,
                    "variacion_pct": pct,
                }
            )
    fecha_cierre = max((str(r["fecha"]) for r in cotizaciones if r.get("fecha")), default=ultimo)
    return {
        "fuente": "Banco Central del Uruguay (BCU)",
        "fecha_cierre": fecha_cierre,
        "fecha_desde": fd,
        "fecha_hasta": fh,
        "cotizaciones": cotizaciones,
        "variaciones": variaciones,
        "url_fuente": BCU_SOURCE_URL,
    }


def _apply_conversion(
    out: dict[str, object],
    monto: float | None,
    moneda_origen: str | None,
) -> None:
    if monto is None or not moneda_origen:
        return
    orig_code = BCU_CODES.get(_normalize_monedas(moneda_origen)[0])
    cots = cast("list[dict[str, object]]", out["cotizaciones"])
    match = next((c for c in cots if c["codigo"] == orig_code), None)
    if match is None:
        return
    rate = cast("float", match["valor_uyu"])
    out["conversion"] = {
        "monto_origen": float(monto),
        "moneda_origen": match["iso"],
        "nombre_moneda": match["nombre"],
        "cotizacion_uyu": rate,
        "fecha_cotizacion": match["fecha"],
        "resultado_uyu": round(float(monto) * rate, 2),
    }


@dataclass(frozen=True)
class BcuRatesRequest:
    """Parameters for ``fetch_bcu_rates``."""

    monedas: list[str] | str | None = None
    fecha_desde: str | None = None
    fecha_hasta: str | None = None
    monto: float | None = None
    moneda_origen: str | None = None
    force_refresh: bool = False


def fetch_bcu_rates(
    request: BcuRatesRequest | None = None,
    *,
    force_refresh: bool = False,
) -> dict[str, object]:
    """Fetch official BCU exchange rates & indices with optional variation and conversion."""
    req = request or BcuRatesRequest()
    do_refresh = force_refresh or req.force_refresh
    keys = _normalize_monedas(req.monedas)
    if req.moneda_origen:
        for ok in _normalize_monedas(req.moneda_origen):
            if ok not in keys:
                keys.append(ok)
    codes = [BCU_CODES[k] for k in keys if k in BCU_CODES]

    ultimo = fetch_bcu_ultimo_cierre(force_refresh=do_refresh)
    fd = _parse_iso_date(req.fecha_desde) or ultimo
    fh = (_parse_iso_date(req.fecha_hasta) or fd) if req.fecha_desde else ultimo
    if fd > fh:
        fd, fh = fh, fd
    ttl = _LATEST_TTL if (fd == ultimo and fh == ultimo) else _HISTORICAL_TTL
    cache_key = (tuple(codes), fd, fh)

    base = None if do_refresh else _RATES_CACHE.get(cache_key, ttl)
    if base is None:
        try:
            records = _query_bcu_range(codes, fd, fh)
            if not records and fd == fh:
                d_obj = date.fromisoformat(fd)
                widened = _query_bcu_range(codes, (d_obj - timedelta(days=7)).isoformat(), fh)
                if widened:
                    latest_d = max(str(r["fecha"]) for r in widened if r.get("fecha"))
                    records = [r for r in widened if r["fecha"] == latest_d]
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            return {
                "error": f"No se pudo consultar el servicio oficial del BCU: {exc}",
                "url_fuente": BCU_SOURCE_URL,
            }
        if not records:
            return {
                "error": f"El BCU no devolvió cotizaciones para el período {fd} a {fh}.",
                "url_fuente": BCU_SOURCE_URL,
            }
        base = _summarize_bcu_records(codes, records, fd, fh, ultimo)
        _RATES_CACHE.set(cache_key, base)

    out: dict[str, object] = {
        **base,
        "cotizaciones": [dict(c) for c in cast("list[dict[str, object]]", base["cotizaciones"])],
        "variaciones": [dict(v) for v in cast("list[dict[str, object]]", base["variaciones"])],
    }
    _apply_conversion(out, req.monto, req.moneda_origen)
    return out


def _fetch_ine_indicators() -> dict[str, object]:
    raw = fetch_text(INE_HOME_URL, timeout=12.0)
    text = _SCRIPT_STYLE_RE.sub(" ", raw)
    indicadores: list[dict[str, str]] = []
    seen: set[str] = set()
    for m in _LI_RE.finditer(text):
        cl = html.unescape(_WS_RE.sub(" ", _TAG_RE.sub(" ", m.group(1)))).strip()
        low = cl.lower()
        if (
            any(k in low for k in _INE_KEYWORDS)
            and any(ch.isdigit() for ch in cl)
            and len(cl) < 220
            and cl not in seen
        ):
            seen.add(cl)
            url = INE_IPC_URL if ("precios del consumo" in low or "ipc" in low) else INE_HOME_URL
            indicadores.append({"texto": cl, "url": url})
            if len(indicadores) >= 10:
                break
    return {
        "organismo": "Instituto Nacional de Estadística (INE)",
        "indicadores": indicadores,
        "url_fuente": INE_HOME_URL,
    }


def _fetch_mef_fiscal() -> dict[str, object]:
    raw = fetch_text(MEF_FISCAL_URL, timeout=12.0)
    text = _SCRIPT_STYLE_RE.sub(" ", raw)
    plain = html.unescape(_WS_RE.sub(" ", _TAG_RE.sub(" ", text))).strip()
    m = _FISCAL_RES_RE.search(plain) or _FISCAL_ALT_RE.search(plain)
    resumen = m.group(1).strip() if m else ""

    informes: list[dict[str, str]] = []
    seen_u: set[str] = set()
    for href, lbl in _PDF_LINK_RE.findall(text):
        cl = html.unescape(_WS_RE.sub(" ", _TAG_RE.sub(" ", lbl))).strip()
        if len(cl) < 6:
            continue
        full_u = href if href.startswith("http") else f"https://www.gub.uy{href}"
        if full_u in seen_u:
            continue
        seen_u.add(full_u)
        informes.append({"titulo": cl[:160], "url": full_u})
        if len(informes) >= 4:
            break
    return {
        "organismo": "Ministerio de Economía y Finanzas (MEF)",
        "resumen": resumen,
        "informes": informes,
        "url_fuente": MEF_FISCAL_URL,
    }


def _safe_bcu(force_refresh: bool) -> dict[str, object]:
    return fetch_bcu_rates(force_refresh=force_refresh)


def _safe_ine() -> dict[str, object]:
    try:
        return _fetch_ine_indicators()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": str(exc)}


def _safe_mef() -> dict[str, object]:
    try:
        return _fetch_mef_fiscal()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": str(exc)}


def fetch_macro_indicators(*, force_refresh: bool = False) -> dict[str, object]:
    """Fetch combined live official economic snapshot (BCU + INE + MEF)."""
    if not force_refresh:
        cached = _MACRO_CACHE.get("macro", _MACRO_TTL)
        if cached is not None:
            return cached

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        f_bcu = ex.submit(_safe_bcu, force_refresh)
        f_ine = ex.submit(_safe_ine)
        f_mef = ex.submit(_safe_mef)
        payload: dict[str, object] = {
            "actualizado_en": datetime.now(UTC).isoformat(),
            "bcu": f_bcu.result(),
            "ine": f_ine.result(),
            "mef": f_mef.result(),
        }
    _MACRO_CACHE.set("macro", payload)
    return payload
