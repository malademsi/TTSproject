"""Chiffres romains avec contexte (siècles, souverains).

Un chiffre romain n'est converti que si le contexte l'impose : un « I » ou un
« C » isolé reste tel quel, conformément au plan.
"""

from __future__ import annotations

import re

from num2words import num2words

#: Valeurs des lettres romaines.
_ROMAN_VALUES: dict[str, int] = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

#: Un chiffre romain « bien formé » (descendante, pas plus de 3 répétitions).
_VALID_ROMAN = re.compile(r"^M{0,4}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")

#: Noms de souverains : le chiffre romain qui suit est un numéro d'ordre.
_SOVEREIGN_NAMES = (
    "Louis",
    "Charles",
    "François",
    "Henri",
    "Philippe",
    "Jean",
    "Napoléon",
    "Léon",
    "Pie",
    "Paul",
    "Alexandre",
    "Louis-Philippe",
    "Élisabeth",
    "Anne",
    "Marie",
    "Catherine",
    "Jeanne",
    "Isabelle",
)

#: Un souverain + chiffre romain : ordinal pour I, cardinal ensuite.
_SOVEREIGN = re.compile(
    r"\b(" + "|".join(re.escape(name) for name in _SOVEREIGN_NAMES) + r")\s+([IVXLCDM]+)(?:er|re|e)?\b"
)

#: Un rang énuméré : cardinal (« article IV » -> « article quatre »).
_RANK = re.compile(
    r"\b(article|titre|chapitre|acte|livre|volume|partie|section|table)\s+([IVXLCDM]+)\b",
    re.IGNORECASE,
)

#: Un siècle : ordinal (« XIVe siècle » -> « quatorzième siècle »).
_CENTURY = re.compile(r"\b([IVXLCDM]+)(?:e|er|ème)\s+siècles?\b", re.IGNORECASE)


def roman_to_int(roman: str) -> int | None:
    """Convertit un chiffre romain en entier (None si invalide)."""
    candidate = roman.upper()
    if not _VALID_ROMAN.match(candidate):
        return None
    total = 0
    previous = 0
    for char in reversed(candidate):
        value = _ROMAN_VALUES.get(char, 0)
        total += value if value >= previous else -value
        previous = value
    return total


def cardinal_fr(value: int) -> str:
    """Convertit un entier en cardinal français."""
    if value == 0:
        return "zéro"
    return num2words(value, lang="fr")


def ordinal_fr(value: int, feminine: bool = False) -> str:
    """Convertit un entier en ordinal français."""
    if value == 1:
        return "première" if feminine else "premier"
    try:
        return str(num2words(value, lang="fr", to="ordinal"))
    except Exception:  # pragma: no cover - filet de sécurité
        base = cardinal_fr(value)
        return base.rstrip("e") + "ième" if base.endswith("e") else base + "ième"


def _sovereign_number(value: int) -> str:
    """Lecture d'un numéro de souverain : « quatorze », mais « premier » pour I."""
    if value == 1:
        return "premier"
    return cardinal_fr(value)


def normalize_romans(text: str) -> str:
    """Convertit les chiffres romains contextualisés."""
    if not text:
        return text

    def _century(match: re.Match[str]) -> str:
        value = roman_to_int(match.group(1))
        if value is None or not 1 <= value <= 30:
            return match.group(0)
        return f"{ordinal_fr(value)} siècle"

    text = _CENTURY.sub(_century, text)

    def _sovereign(match: re.Match[str]) -> str:
        value = roman_to_int(match.group(2))
        if value is None or not 1 <= value <= 40:
            return match.group(0)
        return f"{match.group(1)} {_sovereign_number(value)}"

    text = _SOVEREIGN.sub(_sovereign, text)

    def _rank(match: re.Match[str]) -> str:
        value = roman_to_int(match.group(2))
        if value is None or not 1 <= value <= 40:
            return match.group(0)
        return f"{match.group(1)} {cardinal_fr(value)}"

    text = _RANK.sub(_rank, text)
    return text
