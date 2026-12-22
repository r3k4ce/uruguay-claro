"""Deterministic lookup and synonym expansion over Uruguay's state competency map."""

from __future__ import annotations

import re
import unicodedata
from typing import cast

from uruguay_claro_backend.domain.mapa_estado.catalog_competencias import MAPA_COMPETENCIAS_UY
from uruguay_claro_backend.domain.mapa_estado.catalog_mecanismos import MECANISMOS_POLITICOS_UY
from uruguay_claro_backend.domain.mapa_estado.catalog_synonyms import (
    CURATED_IMPO_ALIASES,
    IMPO_EXTRA_TRIGGERS,
    UY_LEGAL_SYNONYMS,
)

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_STOPWORDS: frozenset[str] = frozenset(
    {
        "de",
        "del",
        "la",
        "las",
        "el",
        "los",
        "en",
        "por",
        "para",
        "con",
        "sin",
        "una",
        "uno",
        "unos",
        "unas",
        "que",
        "como",
        "cual",
        "donde",
        "cuando",
        "sobre",
        "este",
        "esta",
        "estos",
        "estas",
        "ese",
        "esa",
        "esos",
        "esas",
        "mas",
        "muy",
        "mi",
        "mis",
        "tu",
        "su",
        "sus",
        "me",
        "te",
        "se",
        "nos",
        "les",
        "al",
        "o",
        "u",
        "y",
        "e",
        "si",
        "no",
        "es",
        "son",
        "hay",
        "ser",
        "soy",
        "puedo",
        "puede",
        "pueden",
        "tengo",
        "tiene",
        "tienen",
        "hago",
        "hace",
        "hacer",
        "uruguay",
        "uruguayo",
        "uruguaya",
        "quiero",
        "necesito",
        "saber",
    }
)


def _norm(text: str) -> str:
    """Normalize text: lowercase, strip accents, collapse punctuation and spaces."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    lowered = ascii_only.lower()
    cleaned = _NON_ALNUM_RE.sub(" ", lowered)
    return _MULTI_SPACE_RE.sub(" ", cleaned).strip()


_SYNONYMS_SORTED: list[tuple[str, str, list[str]]] = sorted(
    ((k, _norm(k), v) for k, v in UY_LEGAL_SYNONYMS.items()),
    key=lambda item: len(item[1]),
    reverse=True,
)

_IMPO_ALIAS_INDEX: list[tuple[str, tuple[str, str, str, str]]] = sorted(
    [
        *[(_norm(k), v) for k, v in CURATED_IMPO_ALIASES.items()],
        *[
            (_norm(trigger), CURATED_IMPO_ALIASES[canon])
            for trigger, canon in IMPO_EXTRA_TRIGGERS.items()
            if canon in CURATED_IMPO_ALIASES
        ],
    ],
    key=lambda item: len(item[0]),
    reverse=True,
)


def _contains_phrase(norm_text: str, norm_phrase: str) -> bool:
    if not norm_text or not norm_phrase:
        return False
    return f" {norm_phrase} " in f" {norm_text} "


def _as_str_list(val: object) -> list[str]:
    if not isinstance(val, list):
        return []
    return [str(x) for x in cast("list[object]", val)]


def expand_legal_synonyms(query: str, max_additions: int = 4) -> list[str]:
    """Return up to ``max_additions`` equivalent Uruguayan legal/admin terms."""
    q_norm = _norm(query)
    if not q_norm or max_additions <= 0:
        return []
    additions: list[str] = []
    seen: set[str] = set()
    for _orig_key, key_norm, expansions in _SYNONYMS_SORTED:
        if not _contains_phrase(q_norm, key_norm):
            continue
        for term in expansions:
            t_norm = _norm(term)
            if not t_norm or t_norm in seen or _contains_phrase(q_norm, t_norm):
                continue
            seen.add(t_norm)
            additions.append(term)
            if len(additions) >= max_additions:
                return additions
    return additions


def resolve_impo_alias(query: str) -> tuple[str, str, str, str] | None:
    """Resolve a colloquial law name/topic to ``(tipo, nro, anio, titulo_corto)``."""
    q_norm = _norm(query)
    if not q_norm:
        return None
    for alias_norm, ref in _IMPO_ALIAS_INDEX:
        if _contains_phrase(q_norm, alias_norm):
            return ref
    return None


def _matched_synonyms_map(q_norm: str) -> dict[str, list[str]]:
    return {
        orig_key: list(expansions)
        for orig_key, key_norm, expansions in _SYNONYMS_SORTED
        if _contains_phrase(q_norm, key_norm)
    }


def _keyword_score(
    keywords: list[str],
    q_norm: str,
    expanded_norms: list[str],
    weights: tuple[int, int, int, int],
) -> int:
    exact_multi, exact_single, exp_multi, exp_single = weights
    score = 0
    for kw in keywords:
        kw_norm = _norm(kw)
        if not kw_norm:
            continue
        is_multi = " " in kw_norm
        if _contains_phrase(q_norm, kw_norm):
            score += exact_multi if is_multi else exact_single
        elif any(_contains_phrase(exp_norm, kw_norm) for exp_norm in expanded_norms):
            score += exp_multi if is_multi else exp_single
    return score


def _score_competencia(
    entry: dict[str, object],
    q_norm: str,
    q_tokens: set[str],
    expanded_norms: list[str],
) -> int:
    tema_norm = _norm(str(entry["tema"]))
    org_norm = _norm(str(entry["organismo_primario"]))
    org_rel_norm = _norm(" ".join(_as_str_list(entry.get("organismos_relacionados"))))
    leyes_norm = _norm(" ".join(_as_str_list(entry.get("leyes_clave"))))

    score = _keyword_score(
        _as_str_list(entry.get("keywords")),
        q_norm,
        expanded_norms,
        (12, 7, 5, 3),
    )
    if _contains_phrase(org_norm, q_norm) and len(q_norm) >= 3:
        score += 10
    for tok in q_tokens:
        if len(tok) < 3 or tok in _STOPWORDS:
            continue
        score += (
            4
            if _contains_phrase(org_norm, tok)
            else (2 if _contains_phrase(org_rel_norm, tok) else 0)
        )
        if _contains_phrase(tema_norm, tok):
            score += 2
        if _contains_phrase(leyes_norm, tok):
            score += 2
    for exp_norm in expanded_norms:
        if len(exp_norm) >= 4 and _contains_phrase(leyes_norm, exp_norm):
            score += 4
        if len(exp_norm) >= 3 and _contains_phrase(org_norm, exp_norm):
            score += 3
    return score


def _score_mecanismo(
    entry: dict[str, object],
    q_norm: str,
    q_tokens: set[str],
    expanded_norms: list[str],
) -> int:
    tema_norm = _norm(str(entry["tema"]))
    regla_norm = _norm(str(entry["regla_oficial"]))
    decide_norm = _norm(str(entry["quien_decide"]))
    score = _keyword_score(
        _as_str_list(entry.get("keywords")),
        q_norm,
        expanded_norms,
        (14, 8, 6, 3),
    )
    for tok in q_tokens:
        if len(tok) < 4 or tok in _STOPWORDS:
            continue
        if _contains_phrase(tema_norm, tok):
            score += 3
        elif _contains_phrase(decide_norm, tok):
            score += 2
        elif _contains_phrase(regla_norm, tok):
            score += 1
    return score


def lookup_mecanismo_politico(query: str, limit: int = 3) -> list[dict[str, object]]:
    """Score and return up to ``limit`` Uruguayan institutional mechanisms."""
    q_norm = _norm(query)
    if not q_norm or limit <= 0:
        return []
    syn_suggestions = expand_legal_synonyms(query, max_additions=6)
    expanded_norms = [_norm(t) for t in syn_suggestions]
    q_tokens = set(q_norm.split())
    scored = [
        (sc, -idx, entry)
        for idx, entry in enumerate(MECANISMOS_POLITICOS_UY)
        if (sc := _score_mecanismo(entry, q_norm, q_tokens, expanded_norms)) >= 5
    ]
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [dict(item[2]) for item in scored[:limit]]


def _collect_tools(
    top_entries: list[dict[str, object]],
    top_mecs: list[dict[str, object]],
    impo_ref: tuple[str, str, str, str] | None,
) -> list[str]:
    tools: list[str] = []
    seen: set[str] = set()
    for group in (top_entries, top_mecs):
        for item in group:
            for tool in _as_str_list(item.get("herramientas_sugeridas")):
                if tool not in seen:
                    seen.add(tool)
                    tools.append(tool)
    if impo_ref is not None and "consultar_norma_impo" not in seen:
        tools.append("consultar_norma_impo")
    return tools


def lookup_mapa_estado(query: str, limit: int = 3) -> dict[str, object]:
    """Route a citizen query to institutional chains, legal synonyms, and suggested tools."""
    q_norm = _norm(query)
    if not q_norm:
        return {
            "query": query,
            "competencias": [],
            "sinonimos_detectados": {},
            "sinonimos_sugeridos": [],
            "norma_impo_sugerida": None,
            "herramientas_sugeridas": [],
        }

    matched_syns = _matched_synonyms_map(q_norm)
    syn_suggestions = expand_legal_synonyms(query, max_additions=6)
    expanded_norms = [_norm(t) for t in syn_suggestions]
    q_tokens = set(q_norm.split())
    impo_ref = resolve_impo_alias(query)

    scored = [
        (sc, -idx, entry)
        for idx, entry in enumerate(MAPA_COMPETENCIAS_UY)
        if (sc := _score_competencia(entry, q_norm, q_tokens, expanded_norms)) > 0
    ]
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    top_entries = [item[2] for item in scored[: max(0, limit)]]
    top_mecs = lookup_mecanismo_politico(query, limit=limit)
    tools = _collect_tools(top_entries, top_mecs, impo_ref)

    return {
        "query": query,
        "competencias": [dict(e) for e in top_entries],
        "mecanismos_politicos": top_mecs,
        "sinonimos_detectados": matched_syns,
        "sinonimos_sugeridos": syn_suggestions,
        "norma_impo_sugerida": impo_ref,
        "herramientas_sugeridas": tools,
    }
