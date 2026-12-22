"""On-demand official PDF summarizer for Uruguay Claro's Hub.

Enforces HTTPS official host allowlisting, Ley 18.331 C.I. masking before return
or LLM calls, literal-excerpt fallback when ``OPENROUTER_API_KEY`` is absent or
fails, and a bounded in-memory LRU cache compatible with ``READONLY_DB=1``.
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.error
import urllib.request
from collections import OrderedDict
from collections.abc import Callable
from typing import cast

from uruguay_claro_backend.config import load_project_env
from uruguay_claro_backend.core.entity_ids import mask_ci
from uruguay_claro_backend.core.pdf_ocr import extract_pdf_text_via_ocr
from uruguay_claro_backend.core.pdf_reader import (
    PdfReadResult,
    fetch_official_pdf_bytes,
    is_allowed_official_url,
    read_official_pdf,
)

load_project_env()

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
PdfReaderFn = Callable[[str], PdfReadResult]

_CI_FORMATTED_RE = re.compile(r"(?<!\d)(\d\.\d{3}\.\d{3}-\d|\d{6,7}-\d)(?!\d)")
_CI_LABELED_RE = re.compile(
    r"((?:Documento|C\.?\s*I\.?|C[ée]dula(?:\s+de\s+Identidad)?)\s*[:.]?\s*)"
    r"(\d{1}\.\d{3}\.\d{3}-\d|\d{7,8})(?!\d)",
    re.IGNORECASE,
)

_CACHE_LOCK = threading.Lock()
_CACHE: OrderedDict[tuple[str, bool], dict[str, object]] = OrderedDict()
_CACHE_MAX = 64
_MIN_EXTRACT_CHARS = 25
_MAX_EXCERPT_CHARS = 4500
_MAX_LLM_CHARS = 8500
_DISALLOWED_URL_MSG = (
    "URL no permitida: solo se admiten documentos HTTPS de portales oficiales uruguayos "
    "(gub.uy, parlamento.gub.uy, comprasestatales.gub.uy, tcr.gub.uy, impo.com.uy)."
)


def clear_pdf_summary_cache() -> None:
    """Clear the bounded in-memory PDF summary LRU cache."""
    with _CACHE_LOCK:
        _CACHE.clear()


def is_allowed_official_pdf_url(url: str) -> bool:
    """Return True only for HTTPS URLs hosted on allowlisted official Uruguayan portals."""
    return is_allowed_official_url(url)


def scrub_ci_from_text(text: str) -> str:
    """Mask Uruguayan C.I. patterns in extracted text without touching 12-digit RUTs."""
    if not text:
        return ""
    scrubbed = _CI_LABELED_RE.sub(lambda m: f"{m.group(1)}{mask_ci(m.group(2))}", text)
    return _CI_FORMATTED_RE.sub(lambda m: mask_ci(m.group(1)), scrubbed)


def _store_cache(key: tuple[str, bool], value: dict[str, object]) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = dict(value)
        _CACHE.move_to_end(key)
        while len(_CACHE) > _CACHE_MAX:
            _CACHE.popitem(last=False)


def _read_cache(key: tuple[str, bool]) -> dict[str, object] | None:
    with _CACHE_LOCK:
        cached = _CACHE.get(key)
        if cached is None:
            return None
        _CACHE.move_to_end(key)
        return dict(cached)


def _extract_choice_content(data: object) -> str:
    if not isinstance(data, dict):
        return ""
    data_dict = cast("dict[str, object]", data)
    choices = data_dict.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = cast("object", choices[0])
    if not isinstance(first, dict):
        return ""
    first_dict = cast("dict[str, object]", first)
    message = first_dict.get("message")
    if not isinstance(message, dict):
        return ""
    msg_dict = cast("dict[str, object]", message)
    content = msg_dict.get("content")
    return content.strip() if isinstance(content, str) else ""


def _call_openrouter_summary(
    scrubbed_text: str, title: str, context: str, api_key: str
) -> tuple[str, str]:
    model = os.environ.get("OPENROUTER_MODEL", "").strip() or "deepseek/deepseek-v4.1-flash-1214"
    system_prompt = (
        "Sos un asistente cívico de Uruguay Claro. Resumí en español claro (uruguayo neutro) "
        "únicamente lo que surge literalmente del documento oficial provisto. "
        "Reglas estrictas: no inventes cifras, fechas, nombres ni vínculos; no completes datos "
        "que falten; usá viñetas cortas con datos verificables del texto y aclará explícitamente "
        "si el documento está incompleto o si algún dato relevante no figura."
    )
    user_parts: list[str] = []
    if title:
        user_parts.append(f"Título / documento: {title}")
    if context:
        user_parts.append(f"Contexto: {context}")
    user_parts.append(
        "Texto literal extraído (cédulas enmascaradas):\n" + scrubbed_text[:_MAX_LLM_CHARS]
    )

    payload = {
        "model": model,
        "temperature": 0.15,
        "max_tokens": 1200,
        "reasoning": {"enabled": False},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": "\n\n".join(user_parts)},
        ],
    }
    req = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://uruguay-claro.local",
            "X-Title": "Uruguay Claro Hub",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data: object = json.loads(resp.read().decode("utf-8", "replace"))
    return _extract_choice_content(data), model


def _build_scanned_response(base: dict[str, object], *, has_key: bool) -> dict[str, object]:
    suffix = (
        "Sin OPENROUTER_API_KEY configurada no se realiza OCR visual automático; "
        "podés abrir el PDF oficial directamente."
        if not has_key
        else "No se pudo extraer texto legible automáticamente; "
        "podés abrir el PDF oficial directamente."
    )
    return {
        **base,
        "modo": "escaneado_sin_ia" if not has_key else "escaneado_sin_texto",
        "resumen": "",
        "modelo": "",
        "aviso": f"Este PDF oficial es una imagen escaneada sin texto digital extraíble. {suffix}",
    }


def _try_ocr_fallback(url: str, title: str) -> tuple[str, str]:
    raw_bytes, dl_err = fetch_official_pdf_bytes(url, timeout=20.0, max_bytes=4_000_000)
    if dl_err or not raw_bytes:
        return "", ""
    ocr_res = extract_pdf_text_via_ocr(raw_bytes, filename=title or "documento.pdf")
    ocr_text = scrub_ci_from_text(ocr_res.get("texto", "").strip())
    if len(ocr_text) < _MIN_EXTRACT_CHARS:
        return "", ""
    return ocr_text, ocr_res.get("metodo_lectura", "ocr_visual")


def _extract_summary_text(
    clean_url: str,
    title: str,
    pdf_res: PdfReadResult,
    *,
    has_key: bool,
) -> tuple[str, str, bool]:
    scrubbed = scrub_ci_from_text(pdf_res["texto"].strip())
    metodo = pdf_res["metodo_lectura"]
    needs_ocr = pdf_res["sin_texto_extraible"] or len(scrubbed) < _MIN_EXTRACT_CHARS
    if needs_ocr and has_key:
        ocr_text, ocr_method = _try_ocr_fallback(clean_url, title)
        if ocr_text:
            return ocr_text, ocr_method, False
    return scrubbed, metodo, needs_ocr


def summarize_official_pdf(
    url: str,
    title: str = "",
    context: str = "",
    *,
    reader: PdfReaderFn | None = None,
) -> dict[str, object]:
    """Read an official PDF and return an AI summary or scrubbed literal excerpt fallback."""
    clean_url = url.strip()
    if not is_allowed_official_pdf_url(clean_url):
        raise ValueError(_DISALLOWED_URL_MSG)

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    has_key = bool(api_key)
    cache_key = (clean_url, has_key)
    cached = _read_cache(cache_key)
    if cached is not None:
        return cached

    pdf_res = (reader or read_official_pdf)(clean_url)
    if pdf_res["error"]:
        raise RuntimeError(pdf_res["error"])

    scrubbed, metodo, still_scanned = _extract_summary_text(
        clean_url,
        title,
        pdf_res,
        has_key=has_key,
    )
    base: dict[str, object] = {
        "url_pdf": clean_url,
        "titulo": title.strip(),
        "paginas": pdf_res["paginas"],
        "metodo_lectura": metodo,
        "extracto_literal": scrubbed[:_MAX_EXCERPT_CHARS],
    }

    if still_scanned:
        return _build_scanned_response(base, has_key=has_key)

    if not has_key:
        out: dict[str, object] = {
            **base,
            "modo": "extracto_sin_ia",
            "resumen": "",
            "modelo": "",
            "aviso": (
                "OPENROUTER_API_KEY no está configurada en este entorno, por lo que se muestra "
                "el extracto literal extraído localmente (con cédulas enmascaradas según Ley "
                "18.331) sin síntesis de IA."
            ),
        }
        _store_cache(cache_key, out)
        return out

    try:
        summary_text, model_used = _call_openrouter_summary(scrubbed, title, context, api_key)
        if not summary_text:
            raise RuntimeError("El modelo devolvió una respuesta vacía.")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, RuntimeError) as exc:
        return {
            **base,
            "modo": "extracto_sin_ia",
            "resumen": "",
            "modelo": "",
            "aviso": (
                f"No se pudo generar el resumen con IA en este momento ({type(exc).__name__}). "
                "Se muestra el extracto literal extraído."
            ),
        }

    out = {
        **base,
        "modo": "ia",
        "resumen": scrub_ci_from_text(summary_text),
        "modelo": model_used,
        "aviso": (
            "Resumen generado por IA únicamente a partir del texto literal extraído "
            "(cédulas enmascaradas). Verificá siempre el PDF oficial."
        ),
    }
    _store_cache(cache_key, out)
    return out
