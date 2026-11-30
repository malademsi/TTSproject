"""Normalisation française pour la synthèse vocale.

L'objectif est que le moteur TTS lise ce qui est écrit comme on le dirait à voix
haute. L'ordre d'application est documenté dans `normalize()` afin d'éviter les
interférences entre les règles.
"""

from __future__ import annotations

import re

from audiobook.normalize.fr_abbrev import expand_abbreviations
from audiobook.normalize.fr_numbers import normalize_numbers
from audiobook.normalize.fr_punct import normalize_punctuation
from audiobook.normalize.fr_roman import normalize_romans
from audiobook.normalize.lexicon import apply_lexicon, load_lexicon

#: Groupe de chiffres (pour compter les nombres convertis en toutes lettres).
_DIGITS = re.compile(r"\d+")


def count_number_tokens(text: str) -> int:
    """Compte les groupes de chiffres d'un texte."""
    return len(_DIGITS.findall(text))


def normalize(
    text: str,
    *,
    lexicon: dict[str, str] | None = None,
) -> str:
    """Normalise un texte pour la lecture à voix haute.

    Ordre d'application :
    1. chiffres romains (avec contexte siècle/souverain) ;
    2. nombres, ordinaux, dates, heures, pourcentages, décimaux ;
    3. abréviations courantes (M., Mme, etc., p., n°) et unités ;
    4. typographie (guillemets, tirets, espaces insécables) ;
    5. lexique utilisateur (dernier, pour surcharger au besoin).
    """
    if not text:
        return text
    text = normalize_romans(text)
    text = normalize_numbers(text)
    text = expand_abbreviations(text)
    text = normalize_punctuation(text)
    text = apply_lexicon(text, lexicon)
    return text


__all__ = [
    "apply_lexicon",
    "count_number_tokens",
    "expand_abbreviations",
    "load_lexicon",
    "normalize",
    "normalize_numbers",
    "normalize_punctuation",
    "normalize_romans",
]
