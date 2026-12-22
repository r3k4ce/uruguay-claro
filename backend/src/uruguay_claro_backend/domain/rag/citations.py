"""Citation registration, sanitization, follow-up splitting, and greeting detection."""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass

from uruguay_claro_backend.domain.rag.schemas import FOLLOWUP_MARKER


@dataclass(frozen=True)
class CitationItem:
    """Metadata describing a single source citation."""

    title: str
    url: str
    tipo: str
    extra: dict[str, object] | None = None


_GREETING_RE = re.compile(
    r"^\s*(?:hola|buenas?(?:\s+(?:tardes|noches|d[ií]as))?|buen\s+d[ií]a|gracias|"
    r"muchas\s+gracias|chau|adi[oó]s|ok|dale|genial|perfecto|qu[eé]\s+pod[eé]s\s+hacer|"
    r"c[oó]mo\s+funcion[aá]s|ayuda|qui[eé]n\s+sos|qué\s+sos)\s*[!?.¡¿]*\s*$",
    re.IGNORECASE,
)

_FOLLOWUP_CONV_RE = re.compile(
    r"^(?:¿?\s*)(?:y |pero |entonces |o sea|a ver|che\b|par[aá]\b|decime|explicame|"
    r"dame un ejemplo|en mi caso|m[aá]s corto|m[aá]s simple|no entend[ií]|por qu[eé]|"
    r"y eso|y si|c[oó]mo ser[ií]a)",
    re.IGNORECASE,
)


def add_citation(
    citations: list[dict[str, object]],
    seen: dict[str, int],
    item: CitationItem,
) -> int:
    """Register a unique citation URL and return its 1-based index."""
    key = item.url.strip() or f"{item.tipo}:{item.title}"
    if key in seen:
        return seen[key]
    idx = len(citations) + 1
    seen[key] = idx
    entry: dict[str, object] = {
        "index": idx,
        "title": item.title.strip()[:160],
        "url": item.url.strip(),
        "tipo": item.tipo,
    }
    if item.extra:
        entry.update(item.extra)
    citations.append(entry)
    return idx


def split_followups(raw_text: str) -> tuple[str, list[str]]:
    """Split answer prose and up to 3 follow-up questions delimited by ``FOLLOWUP_MARKER``."""
    text = raw_text or ""
    if FOLLOWUP_MARKER not in text:
        return text.strip(), []
    answer_part, tail = text.split(FOLLOWUP_MARKER, 1)
    followups: list[str] = []
    for line in tail.splitlines():
        cleaned = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if len(cleaned) >= 8:
            followups.append(cleaned)
        if len(followups) >= 3:
            break
    return answer_part.strip(), followups


def _norm_url_key(url: str) -> tuple[str, str]:
    parsed = urllib.parse.urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    return (host, parsed.path.rstrip("/"))


def _is_url_allowed(
    url: str,
    allowed_exact: set[str],
    allowed_keys: set[tuple[str, str]],
    allowed_hosts: set[str],
) -> bool:
    u = url.strip().rstrip(".,;:!?)")
    if u in allowed_exact:
        return True
    key = _norm_url_key(u)
    if key in allowed_keys:
        return True
    return key[0] in allowed_hosts and key[1] == ""


def sanitize_citations(
    answer: str,
    max_cite_idx: int,
    allowed_urls: set[str] | None = None,
) -> str:
    """Normalize brackets, drop out-of-range citation indices, and strip disallowed URLs."""
    if not answer:
        return answer

    def _repl(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        if re.fullmatch(r"\d+", inner):
            n = int(inner)
            return f"[{n}]" if 1 <= n <= max_cite_idx else ""
        if re.fullmatch(r"\d+(?:\s*(?:,|;|/|y)\s*\d+)+", inner, re.IGNORECASE):
            nums = [int(x) for x in re.findall(r"\d+", inner)]
            return "".join(f"[{n}]" for n in nums if 1 <= n <= max_cite_idx)
        if re.search(
            r"art\.?|art[ií]culo|ley|decreto|inciso|ver|cita|fuente|nota", inner, re.IGNORECASE
        ):
            return f"({inner})"
        if re.search(r"\d", inner) and len(inner) <= 24:
            return f"({inner})"
        return match.group(0)

    sanitized = re.sub(r"\[([^\[\]\n]{1,60})\](?!\()", _repl, answer)

    if allowed_urls is not None:
        allowed_exact = {u.strip().rstrip(".,;:!?)") for u in allowed_urls if u}
        allowed_keys = {_norm_url_key(u) for u in allowed_exact}
        allowed_hosts = {k[0] for k in allowed_keys if k[0]}

        def _check_md_link(m: re.Match[str]) -> str:
            label, url = m.group(1), m.group(2)
            return (
                m.group(0)
                if _is_url_allowed(url, allowed_exact, allowed_keys, allowed_hosts)
                else label
            )

        sanitized = re.sub(r"\[([^\[\]\n]+)\]\((https?://[^)\s]+)\)", _check_md_link, sanitized)

        def _check_bare_url(m: re.Match[str]) -> str:
            url = m.group(1)
            return (
                m.group(0)
                if _is_url_allowed(url, allowed_exact, allowed_keys, allowed_hosts)
                else ""
            )

        sanitized = re.sub(r"(?<!\()(https?://[^\s<>)\]]+)", _check_bare_url, sanitized)

    sanitized = re.sub(r"[ \t]+([.,;:!?])", r"\1", sanitized)
    sanitized = re.sub(r"[ \t]{2,}", " ", sanitized)
    return sanitized.strip()


def is_greeting_or_meta(text: str) -> bool:
    """Return True for greetings, thanks, or short meta questions."""
    s = text.strip()
    if not s or _GREETING_RE.match(s):
        return True
    return len(s) < 9 and not re.search(r"\d", s) and "?" not in s


def is_conversational_followup(message: str, history: list[dict[str, object]] | None) -> bool:
    """Return True when the prompt looks like a short follow-up to an assistant reply."""
    if not history:
        return False
    has_assistant = any(
        t.get("role") == "assistant" and str(t.get("content") or "").strip() for t in history
    )
    msg = message.strip()
    if not has_assistant or not msg:
        return False
    return len(msg) <= 140 or bool(_FOLLOWUP_CONV_RE.match(msg))
