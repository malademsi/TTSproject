"""Nombres, ordinaux, décimaux, années, heures et pourcentages en français."""

from __future__ import annotations

import re

from num2words import num2words

#: Séparateur de milliers : « 1 000 », « 12 345 678 ».
_THOUSANDS = re.compile(r"\b(\d{1,3}(?: \d{3})+)\b")

#: Décimal avec virgule : « 3,5 » (ou point).
_DECIMAL = re.compile(r"\b(\d+)[,.](\d+)\b")

#: Pourcentage : « 50 % ».
_PERCENT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")

#: Heure : « 12 h 30 », « 12h30 », « 12:30 ».
_TIME = re.compile(r"\b([01]?\d|2[0-3])\s*[h:]\s*([0-5]\d)\b")

#: Ordinal : « 1er », « 1re », « 2e », « 3ème ».
_ORDINAL = re.compile(r"\b(\d+)(er|re|e|ème|èmes)\b", re.IGNORECASE)

#: Entier isolé.
_INTEGER = re.compile(r"\b(\d+)\b")


def cardinal_fr(value: int) -> str:
    """Convertit un entier en cardinal français."""
    if value == 0:
        return "zéro"
    return str(num2words(value, lang="fr"))


def ordinal_fr(value: int, feminine: bool = False) -> str:
    """Convertit un entier en ordinal français."""
    if value == 1:
        return "première" if feminine else "premier"
    try:
        return str(num2words(value, lang="fr", to="ordinal"))
    except Exception:  # pragma: no cover - filet de sécurité
        base = cardinal_fr(value)
        return base.rstrip("e") + "ième" if base.endswith("e") else base + "ième"


def normalize_numbers(text: str) -> str:
    """Normalise les nombres pour la lecture à voix haute."""
    if not text:
        return text

    def _thousands(match: re.Match[str]) -> str:
        return cardinal_fr(int(match.group(1).replace(" ", "")))

    text = _THOUSANDS.sub(_thousands, text)

    def _decimal(match: re.Match[str]) -> str:
        return f"{cardinal_fr(int(match.group(1)))} virgule {cardinal_fr(int(match.group(2)))}"

    text = _DECIMAL.sub(_decimal, text)

    def _percent(match: re.Match[str]) -> str:
        raw = match.group(1).replace(",", ".")
        if "." in raw:
            integer, _, decimal = raw.partition(".")
            return f"{cardinal_fr(int(integer))} virgule {cardinal_fr(int(decimal))} pour cent"
        return f"{cardinal_fr(int(raw))} pour cent"

    text = _PERCENT.sub(_percent, text)

    def _time(match: re.Match[str]) -> str:
        hours, minutes = int(match.group(1)), int(match.group(2))
        if minutes == 0:
            return f"{cardinal_fr(hours)} heure{'s' if hours > 1 else ''}"
        return f"{cardinal_fr(hours)} heure{'s' if hours > 1 else ''} {cardinal_fr(minutes)}"

    text = _TIME.sub(_time, text)

    def _ordinal(match: re.Match[str]) -> str:
        value = int(match.group(1))
        suffix = match.group(2).lower()
        return ordinal_fr(value, feminine=suffix == "re")

    text = _ORDINAL.sub(_ordinal, text)

    def _integer(match: re.Match[str]) -> str:
        return cardinal_fr(int(match.group(1)))

    text = _INTEGER.sub(_integer, text)
    return text
