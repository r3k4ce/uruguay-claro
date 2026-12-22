"""Spanish/Uruguayan text normalization, acronym expansion, HTML cleaning, and number parsing."""

from __future__ import annotations

import html
import re

SPANISH_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "al",
        "algo",
        "algunas",
        "algunos",
        "ante",
        "antes",
        "como",
        "con",
        "contra",
        "cual",
        "cuales",
        "cuando",
        "de",
        "del",
        "desde",
        "donde",
        "dos",
        "el",
        "ella",
        "ellas",
        "ellos",
        "en",
        "entre",
        "era",
        "es",
        "esa",
        "esas",
        "ese",
        "eso",
        "esos",
        "esta",
        "estaba",
        "estado",
        "estamos",
        "estan",
        "estas",
        "este",
        "esto",
        "estos",
        "fue",
        "fueron",
        "ha",
        "habia",
        "han",
        "hasta",
        "hay",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "mis",
        "mucho",
        "muy",
        "ni",
        "no",
        "nos",
        "o",
        "para",
        "pero",
        "por",
        "porque",
        "puede",
        "pueden",
        "que",
        "quien",
        "quienes",
        "se",
        "sea",
        "segun",
        "ser",
        "si",
        "sin",
        "sobre",
        "solo",
        "son",
        "su",
        "sus",
        "tambien",
        "te",
        "tiene",
        "tienen",
        "todo",
        "todos",
        "tu",
        "un",
        "una",
        "unas",
        "uno",
        "unos",
        "y",
        "ya",
        "cuanto",
        "cuanta",
        "cuantos",
        "cuantas",
        "dice",
        "dijo",
        "pasa",
        "hacer",
        "hace",
        "art",
        "articulo",
        "ley",
        "nro",
        "numero",
        "uruguay",
        "uruguaya",
        "uruguayo",
    }
)

UY_ACRONYMS: dict[str, str] = {
    "msp": "ministerio de salud publica",
    "mef": "ministerio de economia y finanzas",
    "mec": "ministerio de educacion y cultura",
    "mtss": "ministerio de trabajo y seguridad social",
    "mides": "ministerio de desarrollo social",
    "miem": "ministerio de industria energia y mineria",
    "mgap": "ministerio de ganaderia agricultura y pesca",
    "mtop": "ministerio de transporte y obras publicas",
    "mvot": "ministerio de vivienda y ordenamiento territorial",
    "mrree": "ministerio de relaciones exteriores",
    "mdn": "ministerio de defensa nacional",
    "mint": "ministerio del interior",
    "mintur": "ministerio de turismo",
    "asse": "administracion de los servicios de salud del estado",
    "anep": "administracion nacional de educacion publica",
    "bps": "banco de prevision social",
    "dgi": "direccion general impositiva",
    "ute": "usinas y trasmisiones electricas",
    "ose": "obras sanitarias del estado",
    "antel": "administracion nacional de telecomunicaciones",
    "ancap": "administracion nacional de combustibles alcohol y portland",
    "inau": "instituto del nino y adolescente del uruguay",
    "jutep": "junta de transparencia y etica publica",
    "uaip": "unidad de acceso a la informacion publica",
    "arce": "agencia reguladora de compras estatales",
    "rupe": "registro unico de proveedores del estado",
    "luc": "ley de urgente consideracion 19889",
    "opp": "oficina de planeamiento y presupuesto",
    "bcu": "banco central del uruguay",
    "brou": "banco de la republica oriental del uruguay",
    "bhu": "banco hipotecario del uruguay",
    "udelar": "universidad de la republica",
}

UY_COLLOQUIAL_ALIASES: dict[str, tuple[str, ...]] = {
    "policia": ("interior", "policial", "escalafon l"),
    "policial": ("interior", "policia"),
    "hospital": ("asse", "salud"),
    "hospitales": ("asse", "salud"),
    "escuela": ("anep", "educacion"),
    "escuelas": ("anep", "educacion"),
    "liceo": ("anep", "educacion"),
    "liceos": ("anep", "educacion"),
    "jubilacion": ("bps", "previsional", "20130"),
    "jubilaciones": ("bps", "previsional", "20130"),
    "msp": ("salud publica", "salud"),
    "mef": ("economia y finanzas",),
    "mtss": ("trabajo y seguridad social",),
    "mec": ("educacion y cultura",),
    "mdn": ("defensa nacional", "defensa"),
    "mint": ("interior",),
    "mides": ("desarrollo social",),
    "miem": ("industria",),
    "mgap": ("ganaderia",),
    "mtop": ("transporte y obras",),
    "mvot": ("vivienda",),
}

_ACCENT_MAP = str.maketrans("áéíóúüñÁÉÍÓÚÜÑ", "aeiouunAEIOUUN")
_TOKEN_RE = re.compile(r"[a-z0-9]{2,}")
_NON_DIGIT_RE = re.compile(r"[^0-9]")
_MAX_FTS_TOKENS = 8


def _strip_accents(text: str) -> str:
    return text.translate(_ACCENT_MAP)


def _norm_simple(text: str) -> str:
    return _strip_accents(text).lower().strip()


def expand_uy_filter_variants(text: str, max_variants: int = 4) -> list[str]:
    """Return normalized search variants expanding Uruguayan acronyms and aliases."""
    base = _norm_simple(text)
    if not base:
        return []
    variants: list[str] = [base]

    def _add(val: str) -> None:
        vn = _norm_simple(val)
        if vn and vn not in variants and len(variants) < max_variants:
            variants.append(vn)

    if base in UY_ACRONYMS:
        _add(UY_ACRONYMS[base])
    for alias in UY_COLLOQUIAL_ALIASES.get(base, ()):
        _add(alias)
    for tok in _TOKEN_RE.findall(base):
        if tok in UY_ACRONYMS:
            _add(UY_ACRONYMS[tok])
        for alias in UY_COLLOQUIAL_ALIASES.get(tok, ()):
            _add(alias)
    return variants


def expand_query_for_search(query: str) -> str:
    """Append expanded Uruguayan acronyms and aliases to a search string."""
    cleaned = query.strip()
    if not cleaned:
        return ""
    norm = _norm_simple(cleaned)
    additions: list[str] = []
    for tok in _TOKEN_RE.findall(norm):
        exp = UY_ACRONYMS.get(tok)
        if exp and exp not in norm and exp not in additions:
            additions.append(exp)
        for alias in UY_COLLOQUIAL_ALIASES.get(tok, ()):
            if alias not in norm and alias not in additions:
                additions.append(alias)
    if not additions:
        return cleaned
    return f"{cleaned} ({'; '.join(additions[:5])})"


def parse_uy_num(raw: object) -> float:
    """Parse Uruguayan-formatted numbers such as ``'62.691.731'`` or ``'12,34'``."""
    if raw is None:
        return 0.0
    s = str(raw).strip().replace(" ", "")
    if not s or s == "-":
        return 0.0
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    else:
        parts = s.split(".")
        if len(parts) > 1 and all(len(p) == 3 for p in parts[1:]):
            s = "".join(parts)
    try:
        return float(s)
    except ValueError:
        return 0.0


def clean_html(raw: str | None) -> str:
    """Convert HTML fragments to clean readable plain text."""
    if not raw:
        return ""
    s = re.sub(r"<br\s*/?>", "\n", raw, flags=re.IGNORECASE)
    s = re.sub(r"</p\s*>", "\n\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<p[^>]*>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"</li\s*>", "\n", s, flags=re.IGNORECASE)
    s = re.sub(r"<li[^>]*>", "• ", s, flags=re.IGNORECASE)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s).replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n[ \t]+", "\n", s)
    s = re.sub(r"[ \t]+\n", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def extract_tokens(query: str, *, drop_stopwords: bool = True) -> list[str]:
    """Tokenize Spanish search text into lowercase ASCII alphanumeric words."""
    raw_tokens = _TOKEN_RE.findall(_strip_accents(query).lower())
    if drop_stopwords:
        filtered = [t for t in raw_tokens if t not in SPANISH_STOPWORDS]
        return filtered if filtered else raw_tokens
    return raw_tokens


def normalize_nro_norma(nro: str | None) -> str | None:
    """Keep only digits of a norm number or return ``None``."""
    if not nro:
        return None
    return _NON_DIGIT_RE.sub("", nro) or None


def safe_fts_expr(query: str) -> str:
    """Build a safe prefix-AND FTS5 query expression from raw text."""
    tokens = [t for t in extract_tokens(query, drop_stopwords=True) if len(t) >= 2][
        :_MAX_FTS_TOKENS
    ]
    return " AND ".join(f'"{t}"*' for t in tokens)
