"""Lexique de prononciation / réécriture."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None

from audiobook.config import get_config

#: Cache des lexiques chargés (clé : chemin + date de modification).
_LEXICON_CACHE: dict[tuple[str, float], dict[str, str]] = {}


def load_lexicon(path: Path | None = None) -> dict[str, str]:
    """Charge le lexique depuis un fichier YAML.

    Le résultat est mis en cache (chemin + date de modification) : la
    normalisation est appelée sur chaque paragraphe, on ne relit pas le YAML
    à chaque fois.
    """
    path = path or get_config().lexicon_path
    mtime = path.stat().st_mtime if path.exists() else 0.0
    key = (str(path), mtime)
    cached = _LEXICON_CACHE.get(key)
    if cached is not None:
        return cached

    result: dict[str, str] = {}
    if path.exists() and yaml is not None:
        try:
            data: Any = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception:
            data = {}
        if isinstance(data, dict):
            for key_word, value in data.items():
                if value is None:
                    continue
                result[str(key_word)] = str(value)
    _LEXICON_CACHE[key] = result
    return result


def apply_lexicon(text: str, lexicon: dict[str, str] | None = None) -> str:
    """Applique le lexique mot à mot (remplacement exact, casse préservée si possible)."""
    if not text:
        return text
    lexicon = lexicon if lexicon is not None else load_lexicon()
    if not lexicon:
        return text

    for source, target in sorted(lexicon.items(), key=lambda item: len(item[0]), reverse=True):
        if not source:
            continue
        pattern = re.compile(r"\b" + re.escape(source) + r"\b", re.IGNORECASE)

        def _replace(match: re.Match[str], tgt: str = target) -> str:
            word = match.group(0)
            if word.isupper():
                return tgt.upper()
            if word[:1].isupper():
                return tgt[:1].upper() + tgt[1:]
            return tgt

        text = pattern.sub(_replace, text)
    return text
