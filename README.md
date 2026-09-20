# audiobook — Convertisseur PDF → livre audio (français)

Application **locale** qui transforme un PDF de livre français en **livre audio M4B avec chapitres**.
Tout est traitement local : aucune donnée ne quitte la machine, aucun coût récurrent.

> État d'avancement : **phases 1 à 6 terminées** (socle, extraction, nettoyage/structure, normalisation française, TTS Piper, assemblage et M4B, interface Gradio).
> Voir `PLAN.md` pour le détail des phases.

## Fonctionnalités (par phase)

| Phase | Contenu | État |
|---|---|---|
| 1 | Socle du projet, extraction du texte (PyMuPDF), détection numérique/scanné, OCR (OCRmyPDF) | ✅ |
| 2 | Nettoyage (en-têtes, césures, paragraphes, notes) et détection des chapitres | ✅ |
| 3 | Normalisation française (nombres, chiffres romains, abréviations, lexique) | ✅ |
| 4 | Moteur TTS Piper (interface interchangeable) + segmentation | ✅ |
| 5 | Assemblage, M4B avec chapitres, reprise incrémentale, pipeline complet | ✅ |
| 6 | Interface Gradio | ✅ |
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

### Voix française (Piper)

```bash
# Télécharger la voix par défaut (fr_FR-siwis-medium)
python -m audiobook download-voice fr_FR-siwis-medium

# Tester la synthèse vocale
python -m audiobook tts-test "Bonjour, ceci est un test de synthèse vocale en français."
# -> data/tts_test.wav
```

Le téléchargement se fait une seule fois et peut être lent sur un réseau limité (~200–400 ko/s).
Les modèles sont mis en cache dans `data/voices/`.

Voix alternatives proposées : `fr_FR-siwis-medium`, `fr_FR-tom-medium`, `fr_FR-upmc-medium`.

## Interface graphique (phase 6)

```bash
python -m audiobook ui
# -> http://127.0.0.1:7860
```

Cinq onglets :

* **Importer** : dépôt du PDF, détection numérique/scanné, extraction et nettoyage immédiats ;
* **Relire** : texte nettoyé **modifiable** et texte normalisé côte à côte, exclusion d'un
  chapitre, édition du lexique de prononciation ;
* **Écouter** : choix de la voix et de la vitesse, aperçu du premier paragraphe ;
* **Produire** : lancement en arrière-plan, progression, temps restant estimé, segments en
  échec et bouton de reprise ;
* **Bibliothèque** : livres traités et téléchargement du M4B.

L'interface est **locale** : la télémétrie Gradio/Hugging Face est désactivée.

## Utilisation (phases 1 à 6)

```bash
# Extraire le texte d'un PDF (détection numérique/scanné + OCR si besoin)
python -m audiobook extract livre.pdf

# Nettoyer le texte : en-têtes, césures, paragraphes, notes, chapitres
python -m audiobook clean livre.pdf

# Résultat : data/books/<book_id>/text/chapitre_01.txt
#           data/books/<book_id>/book.json

# Normaliser un texte pour la TTS (nombres, chiffres romains, abréviations, lexique)
python -m audiobook normalize livre.txt
cat livre.txt | python -m audiobook normalize - -o livre.norm.txt

# Synthétiser un texte de test
python -m audiobook tts-test "Texte normalisé à lire." --voice fr_FR-siwis-medium

# Interface graphique (import, relecture, écoute, production, bibliothèque)
python -m audiobook ui

# Produire le livre audio complet (extraction -> M4B)
python -m audiobook build livre.pdf
# -> data/books/<book_id>/output/<book_id>.m4b

# Reprendre uniquement la synthèse (les segments déjà faits sont conservés)
python -m audiobook build livre.pdf --from-step tts

# Un MP3 par chapitre, ou les deux formats
python -m audiobook build livre.pdf --format mp3
python -m audiobook build livre.pdf --format both

# Diagnostic des dépendances
python -m audiobook doctor
```

Le texte nettoyé est écrit pour être **relu avant la synthèse vocale** (point de contrôle qualité).
Il sera ensuite normalisé (phase 3) puis découpé en segments et synthétisé par Piper (phase 4).

## Structure du projet

```
src/audiobook/
├── config.py          # chemins, voix par défaut, paramètres
├── models.py          # dataclasses : Page, Block, Book, Chapter, Segment
├── db.py              # base SQLite (livres, chapitres, segments) pour la reprise
├── pipeline.py        # enchaînement complet + progression + reprise
├── errors.py          # exceptions « utilisateur » (mot de passe, PDF corrompu, outil absent)
├── logging_utils.py   # configuration du logging
├── cli.py             # CLI (extract, clean, normalize, tts-test, doctor, ...)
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
├── clean/
│   ├── common.py      # helpers partagés (géométrie, typographie, motifs de titres)
│   ├── headers.py     # en-têtes, pieds de page, numéros de page
│   ├── footnotes.py   # notes de bas de page (ignore / inline / fin_de_chapitre)
│   ├── hyphen.py      # recollage des césures
│   ├── paragraphs.py  # fusion des lignes en paragraphes
│   ├── chapters.py    # chapitres (signets, motifs, police) et sections exclues
│   ├── cleaner.py     # orchestration du pipeline de nettoyage
│   └── writer.py      # écriture des chapitres et de book.json
└── tts/
    ├── base.py        # interface TTSEngine (moteur interchangeable)
    ├── piper_engine.py# moteur Piper (français local)
    └── segmenter.py   # découpage en segments (1–quelques phrases)
```

## Nettoyage (phase 2)

Ordre des opérations :

1. **notes de bas de page** — repérées avant les en-têtes ;
2. **en-têtes / pieds / numéros de page** — blocs répétés (≥40 % des pages, ≥3 pages) ou numéro isolé en pied de page ;
3. **césures** — `consi-` / `dération` → `considération`, sauf `peut-être`, `grand-père`, noms propres ;
4. **paragraphes** — nouvel interligne, retrait, tiret cadratin de dialogue ou changement de page après une phrase terminée ;
5. **chapitres** — priorité : signets du PDF → motifs textuels (`Chapitre 3`, `PARTIE II`, `Prologue`, `Épilogue`, chiffres romains) → grande police.

## Normalisation (phase 3)

Ordre d'application :

1. **chiffres romains** — contextuels : `XIVe siècle` → `quatorzième siècle`, `Louis XIV` → `Louis quatorze`, `Napoléon Ier` → `Napoléon premier`, `Article IV` → `Article quatre`. Un `I` ou `C` isolé reste intact.
2. **nombres** — cardinaux/ordinaux, décimaux (`3,5` → `trois virgule cinq`), pourcentages, heures, années, milliers.
3. **abréviations/unités** — `M.` → `Monsieur`, `Mme` → `Madame`, `etc.` → `et cetera`, `p. 12` → `page douze`, `5 kg` → `cinq kilogrammes`.
4. **typographie** — guillemets français et tirets cadratins neutralisés, espaces insécables converties.
5. **lexique** — `data/lexicon.yaml`, modifiable sans toucher au code, appliqué en dernier.

## Synthèse vocale (phase 4)

* **Interface interchangeable** : `tts/base.py` définit `TTSEngine` (`synthesize`, `list_voices`, `synthesize_with_retries`). Remplacer le moteur ne demande qu'un changement de configuration.
* **Piper** : voix française locale (`fr_FR-siwis-medium` par défaut), téléchargée dans `data/voices/`, aucun appel réseau à l'exécution.
* **Segmentation** : découpage en segments d'**une à quelques phrases**, 200–400 caractères maximum, **sans couper au milieu d'une phrase ni d'un dialogue**. Un segment qui échoue est réessayé 3 fois puis marqué `failed` sans interrompre le livre.
* **Test rapide** : `python -m audiobook tts-test "Texte de test"` produit un WAV valide.

## Production du livre audio (phase 5)

`python -m audiobook build livre.pdf` enchaîne : extraction → nettoyage → normalisation
→ synthèse → assemblage → M4B.

* **Reprise** : l'état est stocké dans `data/audiobook.sqlite3` (livres, chapitres,
  segments). Un segment dont le texte, le moteur et la voix n'ont pas changé et dont
  l'audio existe n'est pas régénéré. `--from-step tts` reprend à la synthèse.
* **Correction du texte** : le fichier `data/books/<id>/text/chapitre_XX.txt` est la
  source de vérité. Corriger un paragraphe puis relancer ne régénère que les segments
  concernés.
* **Silences** : 1,5 s en début de chapitre, 700 ms entre paragraphes, 250 ms entre
  phrases. Volume normalisé avec `loudnorm` (-18 LUFS).
* **M4B** : AAC mono 64 kbit/s, chapitres cliquables, titre, auteur et couverture
  (première page du PDF). `--format mp3` produit un MP3 par chapitre.
* **Échecs** : un segment qui échoue après 3 tentatives est marqué `failed`, le livre
  continue ; relancer `--from-step tts` ne reprend que les segments en échec.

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

## Décisions de conception

* `errors.py` : toutes les erreurs « utilisateur » (PDF protégé, PDF corrompu, outil système absent) dérivent de `AudiobookError`.
* `logging_utils.py` : configuration centralisée du `logging` (aucun `print` dans la logique).
* Module `pymupdf` (et non l'alias `fitz`, déprécié).
* Le PDF source n'est jamais modifié ; l'OCR travaille sur une copie dans `data/books/<id>/`.
* Identifiant de livre : `slug(nom du fichier) + empreinte SHA1 du chemin`, stable et unique.
* Dossier de données configurable via `AUDIOBOOK_DATA_DIR`.
* `clean/common.py` : helpers de géométrie/typographie factorisés pour éviter les imports croisés.
* `clean/cleaner.py` : orchestration du pipeline + `CleanReport` archivé dans `book.json`.
* `clean/writer.py` : écriture idempotente des chapitres (`data/books/<id>/text/chapitre_XX.txt` + `book.json`).
* Interligne estimé par le **mode** des écarts observés (plus robuste que la médiane).
* Un titre de chapitre par motif textuel (« Chapitre II ») est seul dans son paragraphe.
* `normalize/fr_punct.py` : module ajouté pour la typographie.
* Le lexique est mis en cache (chemin + date de modification).
* Chiffres romains et nombres convertis uniquement avec un contexte explicite.
* `tts/base.py` : interface abstraite pour un moteur interchangeable (Piper aujourd'hui, autre demain).
* `tts/segmenter.py` : découpage en phrases (sans coupure au milieu), taille max ~350 caractères.
* Un segment en échec est réessayé (jusqu'à 3 fois) sans interrompre le reste du livre.
* Voix téléchargée une fois dans `data/voices/` ; aucun appel réseau à l'exécution du TTS.
* SQLite (`db.py`) : une seule base locale, sans serveur, suffisante pour la reprise.
* Le hash d'un segment couvre texte + moteur + voix : changer de voix régénère tout.
* Les silences sont générés en WAV par le code (pas d'appel ffmpeg pour les créer).
* Le texte nettoyé (`chapitre_XX.txt`) reste la source de vérité ; le texte normalisé
  est écrit à côté (`chapitre_XX.norm.txt`) pour la relecture.
* L'interface ne contient aucune logique métier : `ui/service.py` est testable sans Gradio.
* Les productions longues tournent dans un thread séparé (`ui/jobs.py`) et sont suivies par
  un `gr.Timer` (progression, temps restant).
* Gradio reste une dépendance optionnelle (`.[ui]`) ; le CLI fonctionne sans lui.
* Télémétrie Gradio/Hugging Face désactivée par défaut (`GRADIO_ANALYTICS_ENABLED=False`).

## Performances mesurées

* 320 pages extraites : **0,6 s**, **154 Mo** de mémoire maximale (Python + PyMuPDF inclus).
* Synthèse test (fr_FR-siwis-medium) : ~3,6 s pour un court message en français.
* Livre de test complet (11 segments, 3 chapitres) : ~18 s la première fois, ~6 s en reprise.
