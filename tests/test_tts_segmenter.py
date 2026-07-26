"""Tests du découpage en segments de synthèse."""

from __future__ import annotations

from audiobook.tts.segmenter import (
    MAX_SEGMENT_CHARS,
    segment_paragraphs,
    segment_text,
    split_sentences,
)

CHAPITRE = """Chapitre I

Il était une fois, dans un jardin oublié par les saisons, un petit garde qui avait la manie de ramasser les mots tombés des arbres. Chaque matin, il en faisait une nouvelle collection, qu'il classait avec un soin méticuleux dans une boîte de bois cerclée de fer.

— Tu les as encore ramassés ? demanda la vieille femme du pont.

— Ji, madame, répondit-il. Même ceux que personne ne veut.

Elle s'approcha de la boîte, et son visage s'éclaira d'un sourire. « Le mot Considération, dit-elle, était dans la boîte de ta mère. On ne sait jamais ce que l'on perd en jetant trop vite. »

Le petit garde rangea cette phrase dans sa boîte, à côté de la considération, et il comprit que certains mots se ramassent deux fois.
"""


def test_split_sentences() -> None:
    """Un paragraphe est découpé en phrases."""
    assert split_sentences("Une phrase. Une autre ! Et une troisième ?") == [
        "Une phrase.",
        "Une autre !",
        "Et une troisième ?",
    ]


def test_split_sentences_keeps_ellipsis() -> None:
    """Les points de suspension marquent une fin de phrase."""
    assert split_sentences("Il hésita… puis partit. Enfin.") == ["Il hésita…", "puis partit.", "Enfin."]


def test_a_chapter_is_never_a_single_segment() -> None:
    """Un chapitre entier ne doit jamais être envoyé au moteur."""
    segments = segment_text(CHAPITRE)
    assert len(segments) > 1
    assert all(len(segment) <= MAX_SEGMENT_CHARS + 120 for segment in segments)


def test_segments_respect_the_maximum_size() -> None:
    """Aucun segment ne dépasse la taille maximale (marge pour le dialogue)."""
    segments = segment_text(CHAPITRE, max_chars=200)
    assert segments
    for segment in segments:
        assert len(segment) <= 200 or segment.lstrip().startswith("—")


def test_a_sentence_is_never_cut() -> None:
    """Une phrase trop longue est coupée entre les mots, jamais au milieu."""
    phrase = " ".join(f"mot{index}" for index in range(120))
    segments = segment_text(phrase, max_chars=100)
    assert len(segments) > 1
    for segment in segments:
        assert segment == segment.strip()
        assert not segment.startswith(" ")
    assert " ".join(segments).split() == phrase.split()


def test_a_dialogue_is_not_split() -> None:
    """Un tour de dialogue court reste entier."""
    dialogue = "— Tu les as encore ramassés ? demanda la vieille femme du pont."
    segments = segment_text(dialogue, max_chars=350)
    assert segments == [dialogue]


def test_a_long_dialogue_keeps_its_dash() -> None:
    """Un tour de dialogue trop long garde son tiret sur le premier fragment."""
    long_turn = "— " + " ".join(f"mot{index}" for index in range(100)) + "."
    segments = segment_text(long_turn, max_chars=120)
    assert len(segments) > 1
    assert segments[0].startswith("—")
    assert all(not segment.startswith("—") for segment in segments[1:])


def test_empty_text_gives_no_segment() -> None:
    """Un texte vide ne produit aucun segment."""
    assert segment_text("") == []
    assert segment_text("   \n\n  ") == []


def test_short_text_gives_one_segment() -> None:
    """Un texte court tient dans un seul segment."""
    assert segment_text("Bonjour.") == ["Bonjour."]


def test_segment_paragraphs() -> None:
    """Le découpage accepte une liste de paragraphes."""
    segments = segment_paragraphs(["Une phrase.", "Une autre phrase."])
    assert len(segments) == 1
    assert segments[0] == "Une phrase. Une autre phrase."


def test_segments_keep_the_order() -> None:
    """L'ordre des segments suit l'ordre du texte."""
    segments = segment_text(CHAPITRE)
    positions = [CHAPITRE.find(segment[:30]) for segment in segments]
    assert positions == sorted(positions)
