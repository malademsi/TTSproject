# audiobook — Convertisseur PDF → livre audio (français)

Application **locale** qui transforme un PDF de livre français en **livre audio M4B avec chapitres**.
Tout est treatment local : aucune donnée ne quitte la machine, aucun coût récurrent.

> État d'avancement : **phase 1 terminée** (socle + extraction du texte).
> Voir `PLAN.md` pour le détail des phases.

## Fonctionnalités (par phase)

| Phase | Contenu | État |
|---|---|---|
| 1 | Socle du projet, extraction du texte (PyMuPDF), détection numérique/scanné, OCR (OCRmyPDF) | ✅ |
| 2 | Nettoyage (en-têtes, césures, paragraphes, notes) et détection des chapitres | ⏳ |
| 3 | Normalisation française (nombres, chiffres romains, abréviations, lexique) | ⏳ |
| 4 | Moteur TTS Piper (interface interchangeable) + segmentation | ⏳ |
| 5 | Assemblage, M4B avec chapitres, reprise incrémentale, pipeline complet | ⏳ |
| 6 | Interface Gradio | ⏳ |
| 7 | Performance, qualité, Dockerfile, documentation | ⏳ |

## Installation

### Prérequis système

| Outil | Usage | Installation |
|---|---|---|
| `ffmpeg` | assemblage audio, M4B | `sudo apt install ffmpeg` / `brew install ffmpeg` |
| `tesseract` + `fra` | OCR des PDF scannés | `sudo apt install tesseract-ocr tesseract-ocr-fra` |
| `ocrmypdf` | couche de texte des PDF scannés | `sudo apt install ocrmypdf` / `pip install ocrmypdf` |

Vérification : `python -m audiobook doctor` affiche ce qui manque.

### Projet

```bash
python3 -m venv .venv
make install          # installe le paquet + les outils de développement
make install-all      # + piper-tts (voix) + gradio (interface)
```

## Utilisation (phase 1)

```bash
# Extraire le texte d'un PDF (détection numérique/scanné + OCR si besoin)
python -m audiobook extract livre.pdf

# Résultat : data/books/<book_id>/extracted.json
#           { "pages": [ { "number": 1, "blocks": [ { "text", "bbox", "font_size", ... } ] } ] }

# Diagnostic des dépendances
python -m audiobook doctor
```

## Structure du projet

```
src/audiobook/
├── config.py          # chemins, voix par défaut, paramètres
├── models.py          # dataclasses : Page, Block, Book, Chapter, Segment
├── errors.py          # exceptions « utilisateur » (mot de passe, PDF corrompu, outil absent)
├── logging_utils.py   # configuration du logging
├── cli.py             # CLI (extract, doctor, ...)
└── extract/
    ├── detect.py      # PDF numérique ou scanné ?
    ├── pdf_text.py    # extraction PyMuPDF (blocs + polices)
    └── ocr.py         # appel OCRmyPDF
```

## Tests

```bash
make test        # pytest
make lint        # ruff
make typecheck   # mypy
```

Les PDF de test sont générés par `tests/fixtures/make_fixtures.py` :

* `numerique_simple.pdf` — numérique, mise en page simple
* `numerique_en_tetes.pdf` — numérique, avec en-têtes, pieds de page, numéros et notes
* `scanne.pdf` — image sans couche de texte (OCR)

## Décisions de conception

* `errors.py` : toutes les erreurs « utilisateur » (PDF protégé, PDF corrompu, outil système
  absent) dérivent de `AudiobookError` afin d'être affichées proprement par la CLI.
* `logging_utils.py` : configuration centralisée du `logging` (aucun `print` dans la logique).
* Module `pymupdf` (et non l'alias `fitz`, déprécié) pour l'extraction.
* Le PDF source n'est jamais modifié : l'OCR travaille sur une copie dans `data/books/<id>/`.
* Identifiant de livre : `slug(nom du fichier) + empreinte SHA1 du chemin`, stable et unique.
* Dossier de données configurable via la variable d'environnement `AUDIOBOOK_DATA_DIR`.

## Performances mesurées

* 320 pages extraites : **0,6 s**, **154 Mo** de mémoire maximale (Python + PyMuPDF inclus).
