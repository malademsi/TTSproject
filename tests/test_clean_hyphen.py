"""Tests du recollage des césures."""

from __future__ import annotations

from audiobook.clean.hyphen import build_vocabulary, join_hyphenated_text


def test_syllable_break_is_joined() -> None:
    lines, joined = join_hyphenated_text(["Il lui expliqua la consi-", "dération du texte."])
    assert joined == 1
    assert lines == ["Il lui expliqua la considération du texte."]


def test_real_hyphen_is_kept() -> None:
    lines, joined = join_hyphenated_text(["Il attendait, peut-", "être patient."])
    assert joined == 1
    assert lines == ["Il attendait, peut-être patient."]


def test_real_hyphen_in_vocabulary_is_kept() -> None:
    lines, joined = join_hyphenated_text(
        ["Un grand-", "père_stats"],
        vocabulary={"grand-père"},
    )
    assert joined == 1
    assert lines == ["Un grand-père_stats"]


def test_hyphen_before_capital_is_kept() -> None:
    lines, joined = join_hyphenated_text(["Il rencontre Marie-", "Curie."])
    assert joined == 1
    assert lines == ["Il rencontre Marie-Curie."]


def test_apostrophe_is_not_a_hyphen() -> None:
    lines, joined = join_hyphenated_text(["C'est l'-", "heure du soir."])
    assert joined == 1
    assert lines == ["C'est l'heure du soir."]


def test_em_dash_is_not_a_hyphen() -> None:
    lines, joined = join_hyphenated_text(["Il dit —", "bonjour !"])
    assert joined == 0
    assert lines == ["Il dit —", "bonjour !"]


def test_line_without_hyphen_is_untouched() -> None:
    lines, joined = join_hyphenated_text(["Une ligne normale.", "Une autre ligne."])
    assert joined == 0
    assert lines == ["Une ligne normale.", "Une autre ligne."]


def test_hyphen_at_end_of_document_is_kept() -> None:
    lines, joined = join_hyphenated_text(["Le mot consi-"])
    assert joined == 0
    assert lines == ["Le mot consi-"]


def test_hyphen_followed_by_digit_is_not_joined() -> None:
    _lines, joined = join_hyphenated_text(["mot-", "12"])
    assert joined == 0


def test_vocabulary_needs_frequency() -> None:
    vocabulary = build_vocabulary(["considération", "considération", "mot"])
    assert "considération" in vocabulary
    assert "mot" not in vocabulary
