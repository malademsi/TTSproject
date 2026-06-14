"""Nettoyage typographique avant la synthèse vocale.

Les signes qui n'ont pas de signification parlée (guillemets français, tirets
cadratins d'incise, espaces insécables) sont neutralisés ; les pauses utiles
(points de suspension) sont conservées.
"""

from __future__ import annotations

import re

#: Espaces insécables et fine : à transformer en espace ordinaire.
_SPACES = ("\u00a0", "\u202f", "\u2009", "\u2007")

#: Tirets cadratins / demi-cadratins.
_DASHES = ("—", "–")

#: Guillemets français.
_GUILLEMETS = ("«", "»", "“", "”")

#: Points de suspension.
_ELLIPSIS = ("...", "…")

#: Espaces avant la ponctuation : supprimés (virgule, point-virgule) ou réduits
#: à une seule (deux-points, point d'exclamation, point d'interrogation).
_SPACE_BEFORE = re.compile(r"[ \t]+([,;])")
_SPACE_BEFORE_OTHER = re.compile(r"[ \t]+([:!?»])")

#: Espace insécable insérée dans un guillemet.
_GUILLEMET_SPACE = re.compile(r"«\s*|\s*»")

#: Tirets cadratins en début de phrase ou de paragraphe : à supprimer.
_DASH_START = re.compile(r"(?:^|(?<=[.!?…]\s)|(?<=«\s))—\s*")

#: Tirets en incise : à remplacer par une virgule.
_DASH_INSIDE = re.compile(r"\s+[—–]\s+")


def normalize_punctuation(text: str) -> str:
    """Neutralise la typographie sans perte de sens."""
    if not text:
        return text

    for space in _SPACES:
        text = text.replace(space, " ")

    for quote in _GUILLEMETS:
        text = text.replace(quote, "")

    text = _GUILLEMET_SPACE.sub("", text)
    text = _DASH_START.sub("", text)
    text = _DASH_INSIDE.sub(", ", text)
    text = _SPACE_BEFORE.sub(r"\1", text)
    text = _SPACE_BEFORE_OTHER.sub(r" \1", text)

    # points de suspension : une seule forme, avec une espace si nécessaire
    for ellipsis in _ELLIPSIS:
        if ellipsis == "...":
            text = text.replace("...", "…")
    text = re.sub(r"…\s*…+", "…", text)

    # espaces multiples
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()
