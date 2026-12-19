"""Live and historical official economic data for Uruguay.

Integrates:
- Banco Central del Uruguay (BCU) official SOAP web services (free, no key):
  - awsultimocierre (latest closing date)
  - awsbcucotizaciones (USD, EUR, BRL, ARS, UI, UR — live & historical)
- Instituto Nacional de Estadística (INE) headline indicators (IPC, IMS, IMSN, ICCV)
- Ministerio de Economía y Finanzas (MEF) public sector fiscal result headline
"""

from __future__ import annotations

import concurrent.futures
import html
import re
import threading
import time
import urllib.request
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from typing import Any

USER_AGENT = "Mozilla/5.0 (compatible; UruguayClaro/6.0; +civic-open-data)"

BCU_ULTIMO_CIERRE_URL = "https://cotizaciones.bcu.gub.uy/wscotizaciones/servlet/awsultimocierre"
BCU_COTIZACIONES_URL = "https://cotizaciones.bcu.gub.uy/wscotizaciones/servlet/awsbcucotizaciones"
BCU_SOURCE_URL = "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx"

INE_HOME_URL = "https://www.gub.uy/instituto-nacional-estadistica/"
INE_IPC_URL = "https://www.gub.uy/instituto-nacional-estadistica/indice-precios-consumo"
MEF_FISCAL_URL = "https://www.gub.uy/ministerio-economia-finanzas/tematica/resultados-del-sector-publico"

BCU_CODES: dict[str, int] = {
    "USD": 2225,                # Dólar USA billete
    "USD_INTERBANCARIO": 2222,  # Dólar USA fondo / interbancario
    "EUR": 1111,                # Euro
    "BRL": 1000,                # Real brasileño
    "ARS": 500,                 # Peso argentino
    "UI": 9800,                 # Unidad Indexada
    "UR": 9900,                 # Unidad Reajustable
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

_DEFAULT_KEYS = ["USD", "EUR", "BRL", "ARS", "UI", "UR"]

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

_CIERRE_CACHE: dict[str, Any] = {"ts": 0.0, "fecha": ""}
_RATES_CACHE: OrderedDict[tuple[Any, ...], tuple[float, dict[str, Any]]] = OrderedDict()
_MACRO_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_CACHE_LOCK = threading.Lock()
_LATEST_TTL = 1800        # 30 min
_HISTORICAL_TTL = 21600   # 6 hours
_MACRO_TTL = 21600        # 6 hours
_RATES_CACHE_MAX = 64


def _normalize_monedas(monedas: list[str] | str | None) -> list[str]:
    if not monedas:
        return list(_DEFAULT_KEYS)
    if isinstance(monedas, str):
        raw_list = [p.strip() for p in re.split(r"[,;/]+", monedas) if p.strip()]
    else:
        raw_list = [str(p).strip() for p in monedas if str(p).strip()]
    out: list[str] = []
    for item in raw_list:
        low = item.lower().strip()
        if low in ("todas", "all", "todos"):
            return list(_DEFAULT_KEYS)
        mapped = _ALIAS_MAP.get(low)
        if not mapped:
            up = item.upper()
            if up in BCU_CODES:
                mapped = up
        if mapped and mapped not in out:
            out.append(mapped)
    return out or list(_DEFAULT_KEYS)


def _bcu_soap(url: str, action: str, body_xml: str, timeout: int = 12) -> str:
    env = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:cot="Cotiza">'
        "<soapenv:Header/>"
        f"<soapenv:Body>{body_xml}</soapenv:Body>"
        "</soapenv:Envelope>"
    )
    req = urllib.request.Request(
        url,
        data=env.encode("utf-8"),
        headers={
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": f"Cotizaaction/{action}",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def fetch_bcu_ultimo_cierre(force_refresh: bool = False) -> str:
    """Return latest BCU closing date (YYYY-MM-DD), cached 30 min."""
    now = time.time()
    with _CACHE_LOCK:
        if not force_refresh and _CIERRE_CACHE["fecha"] and (now - float(_CIERRE_CACHE["ts"])) < _LATEST_TTL:
            return _CIERRE_CACHE["fecha"]
    try:
        xml_txt = _bcu_soap(BCU_ULTIMO_CIERRE_URL, "AWSULTIMOCIERRE.Execute", "<cot:wsultimocierre.Execute/>")
        m = re.search(r"<Fecha>(\d{4}-\d{2}-\d{2})</Fecha>", xml_txt)
        if m:
            fecha = m.group(1)
            with _CACHE_LOCK:
                _CIERRE_CACHE["ts"] = now
                _CIERRE_CACHE["fecha"] = fecha
            return fecha
    except Exception:
        pass
    # Safe fallback: last weekday
    d = date.today()
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def _parse_iso_date(val: str | None) -> str | None:
    if not val:
        return None
    s = str(val).strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            return None
    m2 = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m2:
        try:
            return date(int(m2.group(3)), int(m2.group(2)), int(m2.group(1))).isoformat()
        except ValueError:
            return None
    return None


def _query_bcu_range(codes: list[int], fd: str, fh: str) -> list[dict[str, Any]]:
    items_xml = "".join(f"<cot:item>{c}</cot:item>" for c in codes)
    body = (
        "<cot:wsbcucotizaciones.Execute>"
        "<cot:Entrada>"
        f"<cot:Moneda>{items_xml}</cot:Moneda>"
        f"<cot:FechaDesde>{fd}</cot:FechaDesde>"
        f"<cot:FechaHasta>{fh}</cot:FechaHasta>"
        "<cot:Grupo>0</cot:Grupo>"
        "</cot:Entrada>"
        "</cot:wsbcucotizaciones.Execute>"
    )
    xml_txt = _bcu_soap(BCU_COTIZACIONES_URL, "AWSBCUCOTIZACIONES.Execute", body)
    records: list[dict[str, Any]] = []
    for blk in re.findall(r"<datoscotizaciones\.dato[^>]*>([\s\S]*?)</datoscotizaciones\.dato>", xml_txt):
        fields = dict(re.findall(r"<(\w+)>([^<]*)</\1>", blk))
        cod = int(fields.get("Moneda") or 0)
        if not cod:
            continue
        iso_key, label = BCU_LABELS.get(cod, (fields.get("CodigoISO") or str(cod), fields.get("Nombre") or str(cod)))
        try:
            tcc = float(fields.get("TCC") or 0.0)
        except ValueError:
            tcc = 0.0
        try:
            tcv = float(fields.get("TCV") or 0.0)
        except ValueError:
            tcv = 0.0
        try:
            arb = float(fields.get("ArbAct") or 0.0)
        except ValueError:
            arb = 0.0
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


def fetch_bcu_rates(
    monedas: list[str] | str | None = None,
    fecha_desde: str | None = None,
    fecha_hasta: str | None = None,
    monto: float | None = None,
    moneda_origen: str | None = None,
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Fetch official BCU exchange rates & indices (USD, EUR, BRL, ARS, UI, UR) with optional variation & conversion."""
    keys = _normalize_monedas(monedas)
    if moneda_origen:
        orig_keys = _normalize_monedas(moneda_origen)
        for ok in orig_keys:
            if ok not in keys:
                keys.append(ok)
    codes = [BCU_CODES[k] for k in keys if k in BCU_CODES]

    ultimo = fetch_bcu_ultimo_cierre(force_refresh=force_refresh)
    fd = _parse_iso_date(fecha_desde) or ultimo
    fh = _parse_iso_date(fecha_hasta) or fd if fecha_desde else ultimo
    if fd > fh:
        fd, fh = fh, fd
    # Keep single-day default when neither specified
    is_latest = (fd == ultimo and fh == ultimo)
    ttl = _LATEST_TTL if is_latest else _HISTORICAL_TTL
    cache_key = (tuple(codes), fd, fh)

    base_result: dict[str, Any] | None = None
    now = time.time()
    if not force_refresh:
        with _CACHE_LOCK:
            cached = _RATES_CACHE.get(cache_key)
            if cached and (now - cached[0]) < ttl:
                _RATES_CACHE.move_to_end(cache_key)
                base_result = cached[1]

    if base_result is None:
        try:
            records = _query_bcu_range(codes, fd, fh)
            # If single date fell on a weekend/holiday, widen back 7 days and take most recent business day
            if not records and fd == fh:
                d_obj = date.fromisoformat(fd)
                widened = _query_bcu_range(codes, (d_obj - timedelta(days=7)).isoformat(), fh)
                if widened:
                    latest_d = max(r["fecha"] for r in widened if r["fecha"])
                    records = [r for r in widened if r["fecha"] == latest_d]
        except Exception as exc:
            return {"error": f"No se pudo consultar el servicio oficial del BCU: {exc}", "url_fuente": BCU_SOURCE_URL}

        if not records:
            return {
                "error": f"El BCU no devolvió cotizaciones para el período {fd} a {fh}.",
                "url_fuente": BCU_SOURCE_URL,
            }

        # Group by currency code sorted by date
        by_code: dict[int, list[dict[str, Any]]] = {}
        for r in records:
            by_code.setdefault(r["codigo"], []).append(r)
        for lst in by_code.values():
            lst.sort(key=lambda x: x["fecha"])

        cotizaciones_actuales: list[dict[str, Any]] = []
        variaciones: list[dict[str, Any]] = []
        for cod in codes:
            series = by_code.get(cod) or []
            if not series:
                continue
            last = series[-1]
            cotizaciones_actuales.append(last)
            if len(series) >= 2 and fd != fh:
                first = series[0]
                v0 = first["valor_uyu"]
                v1 = last["valor_uyu"]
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

        fecha_cierre = max((r["fecha"] for r in cotizaciones_actuales if r.get("fecha")), default=ultimo)
        base_result = {
            "fuente": "Banco Central del Uruguay (BCU)",
            "fecha_cierre": fecha_cierre,
            "fecha_desde": fd,
            "fecha_hasta": fh,
            "cotizaciones": cotizaciones_actuales,
            "variaciones": variaciones,
            "url_fuente": BCU_SOURCE_URL,
        }
        with _CACHE_LOCK:
            _RATES_CACHE[cache_key] = (now, base_result)
            _RATES_CACHE.move_to_end(cache_key)
            while len(_RATES_CACHE) > _RATES_CACHE_MAX:
                _RATES_CACHE.popitem(last=False)

    out: dict[str, Any] = {
        "fuente": base_result["fuente"],
        "fecha_cierre": base_result["fecha_cierre"],
        "fecha_desde": base_result["fecha_desde"],
        "fecha_hasta": base_result["fecha_hasta"],
        "cotizaciones": [dict(c) for c in base_result["cotizaciones"]],
        "variaciones": [dict(v) for v in base_result["variaciones"]],
        "url_fuente": base_result["url_fuente"],
    }

    # Optional server-side exact conversion to $U
    if monto is not None and moneda_origen:
        orig_code = BCU_CODES.get(_normalize_monedas(moneda_origen)[0])
        match = next((c for c in out["cotizaciones"] if c["codigo"] == orig_code), None)
        if match:
            amt = float(monto)
            rate = float(match["valor_uyu"])
            out["conversion"] = {
                "monto_origen": amt,
                "moneda_origen": match["iso"],
                "nombre_moneda": match["nombre"],
                "cotizacion_uyu": rate,
                "fecha_cotizacion": match["fecha"],
                "resultado_uyu": round(amt * rate, 2),
            }

    return out


def _fetch_ine_indicators() -> dict[str, Any]:
    req = urllib.request.Request(INE_HOME_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=12) as resp:
        raw = resp.read().decode("utf-8", "replace")
    text = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", raw, flags=re.I)
    indicadores: list[dict[str, str]] = []
    seen: set[str] = set()
    for m in re.finditer(r"<li[^>]*>([\s\S]{0,600}?)</li>", text):
        cl = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1)))).strip()
        low = cl.lower()
        if (
            any(k in low for k in ("índice", "indice", "tasa de", "desempleo", "empleo", "actividad", "pobreza", "inflaci"))
            and re.search(r"\d", cl)
            and len(cl) < 220
            and cl not in seen
        ):
            seen.add(cl)
            url = INE_IPC_URL if "precios del consumo" in low or "ipc" in low else INE_HOME_URL
            indicadores.append({"texto": cl, "url": url})
            if len(indicadores) >= 10:
                break
    return {
        "organismo": "Instituto Nacional de Estadística (INE)",
        "indicadores": indicadores,
        "url_fuente": INE_HOME_URL,
    }


def _fetch_mef_fiscal() -> dict[str, Any]:
    req = urllib.request.Request(MEF_FISCAL_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=12) as resp:
        raw = resp.read().decode("utf-8", "replace")
    text = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", raw, flags=re.I)
    plain = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))).strip()

    resumen = ""
    m = re.search(r"(En los doce meses cerrados a [^.]*?PIB[^.]*\.)", plain, re.I)
    if not m:
        m = re.search(r"([^.]{20,160}resultado[^.]{0,120}%\s*del\s*PIB[^.]*\.)", plain, re.I)
    if m:
        resumen = m.group(1).strip()

    informes: list[dict[str, str]] = []
    seen_u: set[str] = set()
    for href, lbl in re.findall(r'<a[^>]+href="([^"]+\.pdf[^"]*)"[^>]*>([\s\S]*?)</a>', text, re.I):
        cl = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", lbl))).strip()
        if not cl or len(cl) < 6:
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


def fetch_macro_indicators(force_refresh: bool = False) -> dict[str, Any]:
    """Fetch combined live official economic snapshot: BCU rates + INE indicators + MEF fiscal balance."""
    now = time.time()
    with _CACHE_LOCK:
        if not force_refresh and _MACRO_CACHE["data"] and (now - float(_MACRO_CACHE["ts"])) < _MACRO_TTL:
            return _MACRO_CACHE["data"]

    def _safe(fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception as exc:
            return {"error": str(exc)}

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        f_bcu = ex.submit(_safe, fetch_bcu_rates, force_refresh=force_refresh)
        f_ine = ex.submit(_safe, _fetch_ine_indicators)
        f_mef = ex.submit(_safe, _fetch_mef_fiscal)
        bcu = f_bcu.result()
        ine = f_ine.result()
        mef = f_mef.result()

    payload = {
        "actualizado_en": datetime.now(timezone.utc).isoformat(),
        "bcu": bcu,
        "ine": ine,
        "mef": mef,
    }
    with _CACHE_LOCK:
        _MACRO_CACHE["ts"] = now
        _MACRO_CACHE["data"] = payload
    return payload
