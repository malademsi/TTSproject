"""Test de fumée de l'interface Gradio."""

from __future__ import annotations

import pytest

gradio = pytest.importorskip("gradio")


def test_build_app_smoke() -> None:
    """L'interface se construit sans erreur."""
    from audiobook.ui.app import build_app

    demo = build_app()
    assert isinstance(demo, gradio.Blocks)
    labels = [block.label for block in demo.blocks.values() if hasattr(block, "label")]
    assert "PDF source" in labels
    assert any(label == "Texte nettoyé (modifiable)" for label in labels)
