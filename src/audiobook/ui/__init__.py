"""Interface Gradio (import, relecture, aperçu, production, bibliothèque)."""

from __future__ import annotations

import os
from typing import Any

# L'application est locale : on coupe la télémétrie Gradio / Hugging Face
# avant le premier import de Gradio (l'utilisateur peut forcer avec =1).
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

__all__ = ["build_app", "launch", "main"]


def build_app(*args: Any, **kwargs: Any) -> Any:
    """Construit l'interface (import différé de Gradio)."""
    from audiobook.ui.app import build_app as _build_app

    return _build_app(*args, **kwargs)


def launch(*args: Any, **kwargs: Any) -> Any:
    """Lance l'interface (import différé de Gradio)."""
    from audiobook.ui.app import launch as _launch

    return _launch(*args, **kwargs)


def main() -> None:
    """Point d'entrée."""
    from audiobook.ui.app import main as _main

    _main()
