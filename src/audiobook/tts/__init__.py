"""Synthèse vocale locale (Piper) et découpage en segments."""

from __future__ import annotations

from audiobook.tts.base import TTSEngine
from audiobook.tts.piper_engine import PiperEngine, VoiceNotFoundError
from audiobook.tts.segmenter import (
    MAX_SEGMENT_CHARS,
    MIN_SEGMENT_CHARS,
    segment_chapter,
    segment_paragraphs,
    segment_text,
    split_sentences,
)

__all__ = [
    "MAX_SEGMENT_CHARS",
    "MIN_SEGMENT_CHARS",
    "PiperEngine",
    "TTSEngine",
    "VoiceNotFoundError",
    "segment_chapter",
    "segment_paragraphs",
    "segment_text",
    "split_sentences",
]
