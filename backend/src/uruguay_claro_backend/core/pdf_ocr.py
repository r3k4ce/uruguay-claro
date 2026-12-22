"""Visual OCR fallback for scanned Uruguayan official PDFs via OpenRouter Mistral-OCR."""

from __future__ import annotations

import base64
import json
import os
import re
import urllib.error
import urllib.request
from typing import cast

_OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
_OCR_MODEL = "qwen/qwen3.5-9b"
_MIN_PDF_BYTES = 200
_MIN_OCR_CHARS = 40
_FILE_TAG_RE = re.compile(r"</?file\b[^>]*>", flags=re.IGNORECASE)
_TABLE_SEP_RE = re.compile(r":?-+:?")
_BLANK_LINES_RE = re.compile(r"\n{3,}")
_EMPTY_CELLS: frozenset[str] = frozenset({'"', "'", "''", '""', "\u2014", "-"})


def clean_ocr_markdown(text: str) -> str:
    """Strip ``<file>`` wrappers, empty Markdown table rows, and excess blank lines."""
    if not text:
        return ""
    stripped = _FILE_TAG_RE.sub("", text)
    cleaned_lines: list[str] = []
    for raw_ln in stripped.splitlines():
        ln = raw_ln.strip()
        if ln.startswith("|") and ln.endswith("|"):
            cells = [c.strip() for c in ln.strip("|").split("|")]
            non_empty = [c for c in cells if c and c not in _EMPTY_CELLS]
            if not non_empty:
                continue
            if all(_TABLE_SEP_RE.fullmatch(c) for c in cells if c):
                if cleaned_lines and cleaned_lines[-1].startswith("|"):
                    cleaned_lines.append(ln)
                continue
            cleaned_lines.append(ln)
        else:
            cleaned_lines.append(raw_ln.rstrip())
    return _BLANK_LINES_RE.sub("\n\n", "\n".join(cleaned_lines)).strip()


def _texts_from_annotation(ann_obj: object) -> list[str]:
    if not isinstance(ann_obj, dict):
        return []
    file_obj = cast("dict[str, object]", ann_obj).get("file")
    if not isinstance(file_obj, dict):
        return []
    items = cast("dict[str, object]", file_obj).get("content")
    if not isinstance(items, list):
        return []
    texts: list[str] = []
    for item_obj in cast("list[object]", items):
        if not isinstance(item_obj, dict):
            continue
        item = cast("dict[str, object]", item_obj)
        if item.get("type") == "text" and item.get("text"):
            texts.append(str(item["text"]))
    return texts


def _extract_annotation_texts(payload: object) -> list[str]:
    if not isinstance(payload, dict):
        return []
    choices_raw = cast("dict[str, object]", payload).get("choices")
    if not isinstance(choices_raw, list) or not choices_raw:
        return []
    first = cast("object", choices_raw[0])
    if not isinstance(first, dict):
        return []
    msg = cast("dict[str, object]", first).get("message")
    if not isinstance(msg, dict):
        return []
    anns = cast("dict[str, object]", msg).get("annotations")
    if not isinstance(anns, list):
        return []
    texts: list[str] = []
    for ann_obj in cast("list[object]", anns):
        texts.extend(_texts_from_annotation(ann_obj))
    return texts


def extract_pdf_text_via_ocr(
    pdf_bytes: bytes,
    *,
    filename: str = "documento.pdf",
    timeout: float = 45.0,
) -> dict[str, str]:
    """Extract Markdown text from scanned PDFs using OpenRouter Mistral-OCR."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return {"error": "No está configurada la lectura visual de documentos."}
    if len(pdf_bytes) < _MIN_PDF_BYTES:
        return {"error": "El archivo PDF está vacío o incompleto."}

    b64_pdf = base64.b64encode(pdf_bytes).decode("ascii")
    payload: dict[str, object] = {
        "model": _OCR_MODEL,
        "temperature": 0.0,
        "max_tokens": 16,
        "reasoning": {"enabled": False},
        "plugins": [{"id": "file-parser", "pdf": {"engine": "mistral-ocr"}}],
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "OK"},
                    {
                        "type": "file",
                        "file": {
                            "filename": filename[:80] or "documento.pdf",
                            "file_data": f"data:application/pdf;base64,{b64_pdf}",
                        },
                    },
                ],
            }
        ],
    }
    req = urllib.request.Request(
        _OPENROUTER_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://uruguay-claro.local",
            "X-Title": "Uruguay Claro",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return {"error": f"El servicio de lectura visual devolvió HTTP {exc.code}."}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"error": f"No se pudo completar la lectura visual del PDF: {exc}"}

    try:
        parsed = cast("object", json.loads(raw_body))
    except json.JSONDecodeError:
        return {"error": "El servicio de lectura visual devolvió JSON inválido."}

    texts = _extract_annotation_texts(parsed)
    if not texts:
        return {"error": "No se encontró texto legible en las páginas escaneadas."}
    cleaned = clean_ocr_markdown("\n\n--- Página siguiente ---\n\n".join(texts))
    if len(cleaned) < _MIN_OCR_CHARS:
        return {"error": "No se pudo extraer suficiente texto legible del documento escaneado."}
    return {"texto": cleaned, "metodo_lectura": "ocr_visual"}
