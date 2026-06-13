# audiobook — Convertisseur PDF → livre audio (français)

Application **locale** qui transforme un PDF de livre français en **livre audio M4B avec chapitres**.
Tout est traitement local : aucune donnée ne quitte la machine, aucun coût récurrent.

> État d'avancement : **phases 1 à 3 terminées** (socle, extraction, nettoyage/structure, normalisation française).
> Voir `PLAN.md` pour le détail des phases.

## Fonctionnalités (par phase)

| Phase | Contenu | État |
|---|---|---|
| 1 | Socle du projet, extraction du texte (PyMuPDF), détection numérique/scanné, OCR (OCRmyPDF) | ✅ |
| 2 | Nettoyage (en-têtes, césures, paragraphes, notes) et détection des chapitres | ✅ |
| 3 | Normalisation française (nombres, chiffres romains, abréviations, lexique) | ✅ |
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

## Utilisation (phases 1 à 3)

```bash
# Extraire le texte d'un PDF (détection numérique/scanné + OCR si besoin)
python -m audiobook extract livre.pdf

# Résultat : data/books/<book_id>/extracted.json
#           { "pages": [ { "number": 1, "blocks": [ { "text", "bbox", "font_size", ... } ] } ] }

# Nettoyer le texte : en-têtes, césures, paragraphes, notes, chapitres
python -m audiobook clean livre.pdf
python -m audiobook clean livre.pdf --footnotes inline --exclude-pages 1,2,4-6

# Résultat : data/books/<book_id>/text/chapitre_01.txt   (un fichier par chapitre)
#           data/books/<book_id>/text/chapitre_02.txt
#           data/books/<book_id>/book.json               (structure + rapport de nettoyage)

# Normaliser un texte pour la TTS (nombres, chiffres romains, abréviations, lexique)
python -m audiobook normalize livre.txt
cat livre.txt | python -m audiobook normalize - -o livre.norm.txt

# Diagnostic des dépendances
python -m audiobook doctor
```

Le texte nettoyé est écrit pour être **relu avant la synthèse vocale** : c'est le point de
contrôle qualité de la chaîne (phase 3 normalise ensuite ce texte).

## Structure du projet

```
src/audiobook/
├── config.py          # chemins, voix par défaut, paramètres
├── models.py          # dataclasses : Page, Block, Book, Chapter, Segment
├── errors.py          # exceptions « utilisateur » (mot de passe, PDF corrompu, outil absent)
├── logging_utils.py   # configuration du logging
├── cli.py             # CLI (extract, clean, doctor, ...)
├── extract/
│   ├── detect.py      # PDF numérique ou scanné ?
│   ├── pdf_text.py    # extraction PyMuPDF (blocs + polices)
│   └── ocr.py         # appel OCRmyPDF
├── normalize/
│   ├── fr_roman.py    # chiffres romains (siècles, souverains)
│   ├── fr_numbers.py  # nombres, ordinaux, décimaux, heures, pourcentages
│   ├── fr_abbrev.py   # abréviations et unités
│   ├── fr_punct.py    # typographie (guillemets, tirets, espaces insécables)
│   └── lexicon.py     # lexique de prononciation (YAML)
└── clean/
    ├── common.py      # helpers partagés (géométrie, typographie, motifs de titres)
    ├── headers.py     # en-têtes, pieds de page, numéros de page
    ├── footnotes.py   # notes de bas de page (ignore / inline / fin_de_chapitre)
    ├── hyphen.py      # recollage des césures
    ├── paragraphs.py  # fusion des lignes en paragraphes
    ├── chapters.py    # chapitres (signets, motifs, police) et sections exclues
    ├── cleaner.py     # orchestration du pipeline de nettoyage
    └── writer.py      # écriture des chapitres et de book.json
```

## Nettoyage (phase 2)

Ordre des opérations (documenté, car il change le résultat) :

1. **notes de bas de page** — repérées avant les en-têtes, sinon une note répétée en bas de page
   serait confondue avec un pied de page ;
2. **en-têtes / pieds / numéros de page** — un bloc qui se répète à la même position verticale
   sur au moins 40 % des pages (3 pages minimum) est un en-tête ; un nombre isolé en pied de
   page est un numéro de page ;
3. **césures** — `consi-` / `dération` → `considération`, sauf si le trait d'union est
   « vrai » (`peut-être`, `grand-père`, `Marie-Curie`) ;
4. **paragraphes** — un nouvel interligne, un retrait, un tiret cadratin de dialogue ou un
   changement de page après une phrase terminée ouvrent un nouveau paragraphe ;
5. **chapitres** — priorité : signets du PDF → motifs textuels (`Chapitre 3`, `PARTIE II`,
   `Prologue`, `Épilogue`, chiffres romains) → grande police.

Les sections administratives (table des matières, index, bibliographie, mentions légales,
remerciements…) sont marquées `excluded` et ne seront pas narrées.

## Normalisation (phase 3)

Ordre d'application (documenté dans `normalize/normalize()`) :

1. **chiffres romains** — seulement si le contexte l'impose : `XIVe siècle` → `quatorzième siècle`,
   `Louis XIV` → `Louis quatorze`, `Napoléon Ier` → `Napoléon premier`, `Article IV` → `Article quatre`.
   Un `I` ou un `C` isolé reste tel quel.
2. **nombres** — cardinaux, ordinaux (`1er` → `premier`, `2e` → `deuxième`), décimaux
   (`3,5` → `trois virgule cinq`), pourcentages (`50 %` → `cinquante pour cent`), heures
   (`12 h 30` → `douze heures trente`), années (`1789` → `mille sept cent quatre-vingt-neuf`),
   milliers (`10 000` → `dix mille`).
3. **abréviations et unités** — `M.` → `Monsieur`, `Mme` → `Madame`, `etc.` → `et cetera`,
   `p. 12` → `page douze`, `n° 5` → `numéro cinq`, `St` → `Saint`, `5 kg` → `cinq kilogrammes`.
4. **typographie** — guillemets français et tirets cadratins neutralisés, espaces insécables
   converties, points de suspension conservés.
5. **lexique** — `data/lexicon.yaml`, appliqué en dernier, modifiable sans toucher au code :

   ```yaml
   Molière: Moliere
   Shakespeare: Shakespear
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
* `numerique_mise_en_page_2.pdf` — autre mise en page (retraits, signets, table des matières)
* `scanne.pdf` — image sans couche de texte (OCR)

> Les fixtures utilisent la police TrueType DejaVuSerif : les polices de base 14 de PyMuPDF
> (`helv`) mutilent les tirets cadratins, les points de suspension et « œ ».

## Décisions de conception

* `errors.py` : toutes les erreurs « utilisateur » (PDF protégé, PDF corrompu, outil système
  absent) dérivent de `AudiobookError` afin d'être affichées proprement par la CLI.
* `logging_utils.py` : configuration centralisée du `logging` (aucun `print` dans la logique).
* Module `pymupdf` (et non l'alias `fitz`, déprécié) pour l'extraction.
* Le PDF source n'est jamais modifié : l'OCR travaille sur une copie dans `data/books/<id>/`.
* Identifiant de livre : `slug(nom du fichier) + empreinte SHA1 du chemin`, stable et unique.
* Dossier de données configurable via la variable d'environnement `AUDIOBOOK_DATA_DIR`.
* `clean/common.py` : les helpers de géométrie et de typographie (motifs de titres, phrase
  terminée, tiret de dialogue) sont factorisés pour éviter les imports croisés entre
  `headers`, `footnotes`, `paragraphs` et `chapters`.
* `clean/cleaner.py` : l'orchestration (ordre des étapes) est isolée et retourne un rapport
  (`CleanReport`) chiffré, affiché par la CLI et archivé dans `book.json`.
* `clean/writer.py` : l'écriture sur disque est séparée du nettoyage ; elle est idempotente
  (les fichiers de chapitres obsolètes sont supprimés).
* Interligne estimé par le **mode** des écarts observés (et non la médiane) : quelques écarts
  atypiques (titre, saut de page) ne doivent pas fausser la détection des paragraphes.
* Un titre de chapitre reconnu par un motif textuel (« Chapitre II ») est seul dans son
  paragraphe, et le texte qui le suit ouvre un nouveau paragraphe.
* `normalize/fr_punct.py` : module ajouté pour la typographie (guillemets, tirets, espaces
  insécables), qui n'était pas prévu explicitement par le plan.
* Le lexique est mis en cache (chemin + date de modification) : la normalisation est appelée
  sur chaque paragraphe, le YAML n'est pas relu à chaque fois.
* Les nombres et les chiffres romains ne sont convertis qu'avec un contexte explicite, pour
  ne pas déformer les mots (le mot « I » ou « C » reste intact).

## Performances mesurées

* 320 pages extraites : **0,6 s**, **154 Mo** de mémoire maximale (Python + PyMuPDF inclus).
