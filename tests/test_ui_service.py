"""Tests de la logique de l'interface (sans Gradio)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from audiobook.config import PROJECT_ROOT, get_config
from audiobook.ui import service


def _import(simple_pdf: Path) -> str:
    return service.import_pdf(simple_pdf)


def test_safe_name() -> None:
    """Les noms de fichiers sont nettoyés."""
    assert service.safe_name("Mon livre (2024).pdf") == "Mon livre (2024).pdf"
    assert service.safe_name("a/b:c.pdf") == "a_b_c.pdf"


def test_import_creates_book_and_chapters(simple_pdf: Path) -> None:
    """L'import copie le PDF, extrait et nettoie."""
    book_id = _import(simple_pdf)
    config = get_config()
    assert (config.data_dir / "library").exists()
    rows = service.chapter_rows(book_id)
    assert len(rows) == 3
    assert rows[0][1] == "Chapitre I"
    assert (config.book_text_dir(book_id) / "chapitre_01.txt").exists()


def test_import_same_pdf_is_stable(simple_pdf: Path) -> None:
    """Réimporter le même fichier donne le même identifiant."""
    assert _import(simple_pdf) == _import(simple_pdf)


def test_chapter_texts_and_save(simple_pdf: Path) -> None:
    """Le texte corrigé est normalisé et relu."""
    book_id = _import(simple_pdf)
    raw, normalized = service.chapter_texts(book_id, 1)
    assert "jardin" in raw
    assert normalized

    updated = raw.replace("jardin", "verger", 1)
    result = service.save_chapter_text(book_id, 1, updated)
    assert "verger" in result

    raw_again, normalized_again = service.chapter_texts(book_id, 1)
    assert "verger" in raw_again
    assert "verger" in normalized_again

    stored = (get_config().book_text_dir(book_id) / "chapitre_01.txt").read_text(
        encoding="utf-8"
    )
    assert "verger" in stored


def test_saved_text_keeps_paragraphs_and_strips_dialogue_dash(simple_pdf: Path) -> None:
    """La normalisation à l'enregistrement respecte les paragraphes."""
    book_id = _import(simple_pdf)
    text = "Premier paragraphe.\n\n— Tu les as encore ramassés ?\n\nTroisième paragraphe."
    normalized = service.save_chapter_text(book_id, 1, text)
    assert normalized.count("\n\n") == 2
    assert "— Tu" not in normalized
    assert "Tu les as encore ramassés ?" in normalized
    _, stored = service.chapter_texts(book_id, 1)
    assert stored.count("\n\n") == 2


def test_exclude_chapter(simple_pdf: Path) -> None:
    """Exclure un chapitre le marque et supprime ses segments."""
    book_id = _import(simple_pdf)
    service.set_chapter_excluded(book_id, 2, True)
    rows = service.chapter_rows(book_id)
    assert any(row[0] == 2 and row[3] is True for row in rows)
    service.set_chapter_excluded(book_id, 2, False)
    rows = service.chapter_rows(book_id)
    assert all(not row[3] for row in rows)


def test_lexicon_roundtrip(tmp_path: Path) -> None:
    """Le lexique est enregistré puis relu."""
    config = get_config()
    config.lexicon_path.write_text("Molière: Moliere\n", encoding="utf-8")
    entries = service.lexicon_entries()
    assert ["Molière", "Moliere"] in entries

    count = service.save_lexicon_entries(
        [["Molière", "Moliere"], ["Nietzsche", "Nitsche"], ["", "vide"], ["seul", ""]]
    )
    assert count == 2
    entries = service.lexicon_entries()
    assert ["Nietzsche", "Nitsche"] in entries


def test_list_library(simple_pdf: Path) -> None:
    """La bibliothèque liste les livres importés."""
    book_id = _import(simple_pdf)
    library = service.list_library()
    assert any(item.book_id == book_id and item.chapters == 3 for item in library)


def test_voices_lists_alternatives() -> None:
    """Les voix proposées contiennent au moins la voix par défaut."""
    assert "fr_FR-siwis-medium" in service.voices()


def test_recap_and_failed_segments(simple_pdf: Path) -> None:
    """Le récapitulatif et la liste des échecs sont cohérents."""
    book_id = _import(simple_pdf)
    summary = service.recap(book_id)
    assert summary["segments"] == 0
    assert service.failed_segments(book_id) == []


def _install_voices() -> None:
    """Rend les voix du projet visibles dans le dossier de données isolé."""
    config = get_config()
    source = PROJECT_ROOT / "data" / "voices"
    if source.exists() and not config.voices_dir.exists():
        shutil.copytree(source, config.voices_dir)


@pytest.mark.skipif(
    not (PROJECT_ROOT / "data" / "voices" / "fr_FR-siwis-medium.onnx").exists(),
    reason="voix Piper non téléchargée",
)
def test_preview_audio(simple_pdf: Path) -> None:
    """Un aperçu audio est produit pour le premier paragraphe."""
    _install_voices()
    book_id = _import(simple_pdf)
    path = service.preview_audio(book_id, 1, "fr_FR-siwis-medium", 1.0)
    assert path.exists()
    assert path.stat().st_size > 1000


def test_preview_without_text_errors(simple_pdf: Path) -> None:
    """Un chapitre vide est signalé."""
    book_id = _import(simple_pdf)
    config = get_config()
    (config.book_text_dir(book_id) / "chapitre_01.txt").write_text("", encoding="utf-8")
    (config.book_text_dir(book_id) / "chapitre_01.norm.txt").write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        service.preview_audio(book_id, 1, "fr_FR-siwis-medium", 1.0)
