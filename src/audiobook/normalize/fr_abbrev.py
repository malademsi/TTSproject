"""Abréviations françaises et unités à développer pour la TTS."""

from __future__ import annotations

import re

#: Abréviations directes (développement le plus courant).
_ABBREV_MAP: dict[str, str] = {
    "Mmes": "Mesdames",
    "Mlle": "Mademoiselle",
    "Mlles": "Mesdemoiselles",
    "Mme": "Madame",
    "M.": "Monsieur",
    "MM.": "Messieurs",
    "Dr": "Docteur",
    "Me": "Maître",
    "Mgr": "Monseigneur",
    "Ste": "Sainte",
    "St": "Saint",
    "av.": "avenue",
    "bd": "boulevard",
    "env.": "environ",
    "ex.": "exemple",
    "id.": "idem",
    "max.": "maximum",
    "min.": "minimum",
    "m²": "mètres carrés",
    "m³": "mètres cubes",
    "kg": "kilogrammes",
    "mg": "milligrammes",
    "km": "kilomètres",
    "cm": "centimètres",
    "mm": "millimètres",
    "hl": "hectolitres",
    "°C": "degrés Celsius",
    "°F": "degrés Fahrenheit",
}

#: Les abréviations qui ne s'écrivent pas avec de point.
_PLAIN_ABBREV: tuple[str, ...] = (
    "Mmes",
    "Mlles",
    "Mlle",
    "Mme",
    "Dr",
    "Me",
    "Mgr",
    "Ste",
    "St",
)

#: Unités.expandies seulement après un nombre.
_NUMERIC_UNITS: dict[str, str] = {
    "km": "kilomètres",
    "cm": "centimètres",
    "mm": "millimètres",
    "kg": "kilogrammes",
    "mg": "milligrammes",
    "g": "grammes",
    "L": "litres",
    "cl": "centilitres",
    "ml": "millilitres",
    "h": "heures",
    "mn": "minutes",
    "s": "secondes",
}

#: Motifs « p. 12 », « vol. 3 », « chap. 2 », « n° 5 », « cf. page 3 ».
_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\betc\.?", re.IGNORECASE), "et cetera"),
    (re.compile(r"\bcf\.\s*", re.IGNORECASE), ""),
    (re.compile(r"\bp\.\s*(?=\d|[A-Za-zÀ-ÿ])", re.IGNORECASE), "page "),
    (re.compile(r"\bpp\.\s*(?=\d|[A-Za-zÀ-ÿ])", re.IGNORECASE), "pages "),
    (re.compile(r"\bvol\.\s*", re.IGNORECASE), "volume "),
    (re.compile(r"\bchap\.\s*", re.IGNORECASE), "chapitre "),
    (re.compile(r"\béd\.\s*", re.IGNORECASE), "édition "),
    (re.compile(r"\bN°\s*"), "Numéro "),
    (re.compile(r"\bn°\s*"), "numéro "),
    (re.compile(r"\bvs\.?\s*", re.IGNORECASE), "contre "),
    (re.compile(r"\bqqch\b", re.IGNORECASE), "quelque chose"),
    (re.compile(r"\bp\.\s*(?=[A-ZÉÈÀ])"), "page "),
)


def _build_abbrev_pattern() -> re.Pattern[str]:
    """Construit le motif des abréviations ponctuées."""
    keys = sorted(_ABBREV_MAP, key=len, reverse=True)
    parts = []
    for key in keys:
        if key in _PLAIN_ABBREV:
            continue
        parts.append(re.escape(key))
    return re.compile(r"(?<![\w])(" + "|".join(parts) + r")(?![\w])")


_ABBREV_PATTERN = _build_abbrev_pattern()


def _replace_plain_abbreviations(text: str) -> str:
    """Remplace les abréviations sans point (Mme, Dr, St...)."""

    def _replace(match: re.Match[str]) -> str:
        token = match.group(0)
        replacement = _ABBREV_MAP.get(token)
        if replacement is None:
            return token
        if token.isupper():
            return replacement.upper()
        if token[0].isupper():
            return replacement[0].upper() + replacement[1:]
        return replacement

    pattern = re.compile(
        r"(?<![\w])(" + "|".join(re.escape(key) for key in _PLAIN_ABBREV) + r")(?![\w])"
    )
    return pattern.sub(_replace, text)


#: Mots qui sont des nombres écrits en toutes lettres (pour developper les unités
#: qui suivent un nombre déjà converti en lettres).
NUMBER_WORDS: frozenset[str] = frozenset(
    {
        "zéro",
        "un",
        "une",
        "deux",
        "trois",
        "quatre",
        "cinq",
        "six",
        "sept",
        "huit",
        "neuf",
        "dix",
        "onze",
        "douze",
        "treize",
        "quatorze",
        "quinze",
        "seize",
        "vingt",
        "vingts",
        "trente",
        "quarante",
        "cinquante",
        "soixante",
        "soixante-dix",
        "quatre-vingt",
        "quatre-vingts",
        "cent",
        "cents",
        "mille",
        "millions",
        "milliards",
    }
)


def _replace_numeric_units(text: str) -> str:
    """Développe les unités placées après un nombre."""

    def _replace(match: re.Match[str]) -> str:
        previous = match.group(1)
        unit = match.group(2)
        if not (previous.isdigit() or previous.lower() in NUMBER_WORDS):
            return match.group(0)
        return f"{previous} {_NUMERIC_UNITS.get(unit, unit)}"

    pattern = re.compile(
        r"(\S+)\s+("
        + "|".join(re.escape(unit) for unit in sorted(_NUMERIC_UNITS, key=len, reverse=True))
        + r")\b"
    )
    return pattern.sub(_replace, text)


def expand_abbreviations(text: str) -> str:
    """Développe les abréviations et unités courantes."""
    if not text:
        return text

    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)

    text = _replace_numeric_units(text)

    def _replace(match: re.Match[str]) -> str:
        token = match.group(0)
        # la forme parlée est toujours la même : « M. » se lit « Monsieur »
        return _ABBREV_MAP.get(token, token)

    text = _ABBREV_PATTERN.sub(_replace, text)
    text = _replace_plain_abbreviations(text)
    return text
