"""Point d'entrée `python -m audiobook`."""

from __future__ import annotations

from audiobook.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
