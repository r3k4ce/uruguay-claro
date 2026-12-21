"""On-demand official PDF summary helper for Uruguay Claro's Hub.

Enforces:
- Strict HTTPS allowlist of official Uruguayan public-sector hosts (SSRF protection).
- C.I. privacy masking (Ley 18.331) BEFORE returning literal text OR calling any LLM.
- Graceful literal-excerpt fallback when OPENROUTER_API_KEY is absent or fails.
- Bounded in-memory LRU cache (compatible with READONLY_DB=1).
"""

from __future__ import annotations

import json
import os
import re
import threading
import urllib.parse
import urllib.request
from collections import OrderedDict
from typing import Any

from env_loader import load_dotenv

load_dotenv()

from entity_ids import mask_ci

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "www.gub.uy",
        "gub.uy",
        "parlamento.gub.uy",
        "documentos.diputados.gub.uy",
        "www.comprasestatales.gub.uy",
        "comprasestatales.gub.uy",
        "www.tcr.gub.uy",
        "tcr.gub.uy",
        "www.impo.com.uy",
        "impo.com.uy",
    }
)

_CI_FORMATTED_RE = re.compile(r"(?<!\d)(\d\.\d{3}\.\d{3}-\d|\d{6,7}-\d)(?!\d)")
_CI_LABELED_RE = re.compile(
    r"((?:Documento|C\.?\s*I\.?|C[ée]dula(?:\s+de\s+Identidad)?)\s*[:.]?\s*)(\d{1}\.\d{3}\.\d{3}-\d|\d{7,8})(?!\d)",
    re.IGNORECASE,
)

_CACHE_LOCK = threading.Lock()
_CACHE: OrderedDict[tuple[str, bool], dict[str, Any]] = OrderedDict()
_CACHE_MAX = 64


def _clear_cache_for_tests() -> None:
    with _CACHE_LOCK:
        _CACHE.clear()


def is_allowed_official_pdf_url(url: str) -> bool:
    """Return True only for HTTPS URLs hosted on allowlisted official Uruguayan public portals."""
    s = str(url or "").strip()
    if not s:
        return False
    try:
        parsed = urllib.parse.urlparse(s)
    except Exception:
        return False
    if parsed.scheme.lower() != "https":
        return False
    host = (parsed.hostname or "").lower().rstrip(".")
    return host in _ALLOWED_HOSTS


def scrub_ci_from_text(text: str) -> str:
    """Mask Uruguayan C.I. patterns in extracted text without touching 12-digit RUTs."""
    s = str(text or "")
    if not s:
        return ""
    s = _CI_LABELED_RE.sub(lambda m: f"{m.group(1)}{mask_ci(m.group(2))}", s)
    s = _CI_FORMATTED_RE.sub(lambda m: mask_ci(m.group(1)), s)
    return s


def _call_openrouter_summary(scrubbed_text: str, title: str, context: str, api_key: str) -> tuple[str, str]:
    model = os.environ.get("OPENROUTER_MODEL", "").strip() or "deepseek/deepseek-v4.1-flash-1214"
    system_prompt = (
        "Sos un asistente cívico de Uruguay Claro. Resumí en español claro (uruguayo neutro) "
        "únicamente lo que surge literalmente del documento oficial provisto. "
        "Reglas estrictas: no inventes cifras, fechas, nombres ni vínculos; no completes datos "
        "que falten; usá viñetas cortas con datos verificables del texto y aclará explícitamente "
        "si el documento está incompleto o si algún dato relevante no figura."
    )
    user_parts = []
    if title:
        user_parts.append(f"Título / documento: {title}")
    if context:
        user_parts.append(f"Contexto: {context}")
    user_parts.append("Texto literal extraído (cédulas enmascaradas):\n" + scrubbed_text[:8500])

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
        data = json.loads(resp.read().decode("utf-8", "replace"))
    content = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    return content, model


def summarize_official_pdf(url: str, title: str = "", context: str = "") -> dict[str, Any]:
    """Read an official public PDF and return an AI summary or scrubbed literal excerpt fallback."""
    clean_url = str(url or "").strip()
    if not is_allowed_official_pdf_url(clean_url):
        raise ValueError(
            "URL no permitida: solo se admiten documentos HTTPS de portales oficiales uruguayos (gub.uy, parlamento.gub.uy, comprasestatales.gub.uy, tcr.gub.uy, impo.com.uy)."
        )

    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    has_key = bool(api_key)
    cache_key = (clean_url, has_key)
    with _CACHE_LOCK:
        cached = _CACHE.get(cache_key)
        if cached is not None:
            _CACHE.move_to_end(cache_key)
            return dict(cached)

    if "junta-transparencia-etica-publica" in clean_url.lower():
        from fuentes_estado import read_jutep_pdf_live

        raw_res = read_jutep_pdf_live(clean_url, allow_ocr=has_key)
    else:
        from documentos_oficiales import read_official_document_live

        raw_res = read_official_document_live(url=clean_url, allow_ocr=has_key, max_chars=9000)

    if raw_res.get("error"):
        raise RuntimeError(str(raw_res["error"]))

    paginas = int(raw_res.get("paginas") or 0)
    metodo = str(raw_res.get("metodo_lectura") or "")
    sin_texto = bool(raw_res.get("sin_texto_extraible"))
    raw_text = str(raw_res.get("texto") or "").strip()
    scrubbed = scrub_ci_from_text(raw_text)

    base: dict[str, Any] = {
        "url_pdf": clean_url,
        "titulo": str(title or "").strip(),
        "paginas": paginas,
        "metodo_lectura": metodo,
        "extracto_literal": scrubbed[:4500],
    }

    if sin_texto or len(scrubbed) < 25:
        out = {
            **base,
            "modo": "escaneado_sin_ia" if not has_key else "escaneado_sin_texto",
            "resumen": "",
            "modelo": "",
            "aviso": (
                "Este PDF oficial es una imagen escaneada sin texto digital extraíble. "
                + (
                    "Sin OPENROUTER_API_KEY configurada no se realiza OCR visual automático; podés abrir el PDF oficial directamente."
                    if not has_key
                    else "No se pudo extraer texto legible automáticamente; podés abrir el PDF oficial directamente."
                )
            ),
        }
        return out

    if not has_key:
        out = {
            **base,
            "modo": "extracto_sin_ia",
            "resumen": "",
            "modelo": "",
            "aviso": (
                "OPENROUTER_API_KEY no está configurada en este entorno, por lo que se muestra "
                "el extracto literal extraído localmente (con cédulas enmascaradas según Ley 18.331) "
                "sin síntesis de IA."
            ),
        }
        with _CACHE_LOCK:
            _CACHE[cache_key] = dict(out)
            _CACHE.move_to_end(cache_key)
            while len(_CACHE) > _CACHE_MAX:
                _CACHE.popitem(last=False)
        return out

    try:
        summary_text, model_used = _call_openrouter_summary(scrubbed, title=title, context=context, api_key=api_key)
        if not summary_text:
            raise RuntimeError("El modelo devolvió una respuesta vacía.")
        out = {
            **base,
            "modo": "ia",
            "resumen": scrub_ci_from_text(summary_text),
            "modelo": model_used,
            "aviso": "Resumen generado por IA únicamente a partir del texto literal extraído (cédulas enmascaradas). Verificá siempre el PDF oficial.",
        }
        with _CACHE_LOCK:
            _CACHE[cache_key] = dict(out)
            _CACHE.move_to_end(cache_key)
            while len(_CACHE) > _CACHE_MAX:
                _CACHE.popitem(last=False)
        return out
    except Exception as exc:
        return {
            **base,
            "modo": "extracto_sin_ia",
            "resumen": "",
            "modelo": "",
            "aviso": f"No se pudo generar el resumen con IA en este momento ({type(exc).__name__}). Se muestra el extracto literal extraído.",
        }
