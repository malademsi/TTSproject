# audiobook — Convertisseur PDF → livre audio (français)

Application **locale** qui transforme un PDF de livre français en **livre audio M4B avec chapitres**.
Tout est traitement local : aucune donnée ne quitte la machine, aucun coût récurrent.

> État d'avancement : **phases 1 à 7 terminées** (socle, extraction, nettoyage/structure,
> normalisation française, TTS Piper, assemblage et M4B, interface Gradio, qualité et
> performances). La phase 8 (finitions et livraison) reste à faire.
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
| 7 | Rapport qualité, TTS parallèle, Dockerfile, documentation | ✅ |
| 8 | Finitions et livraison | ⏳ |

## Installation

### Prérequis système

| Outil | Usage | Installation |
|---|---|---|
| `ffmpeg` | assemblage audio, M4B | `sudo apt install ffmpeg` / `brew install ffmpeg` |
| `tesseract` + `fra` | OCR des PDF scannés | `sudo apt install tesseract-ocr tesseract-ocr-fra` |
| `ocrmypdf` | couche de texte des PDF scannés | `sudo apt install ocrmypdf` / `pip install ocrmypdf` |

Windows : `winget install ffmpeg Gyan.FFmpeg`, `winget install UB-Mannheim.TesseractOCR`
(télécharger aussi le modèle `fra`), puis `pip install ocrmypdf`.

Vérification : `python -m audiobook doctor` affiche ce qui manque (outils système, paquets
Python, voix Piper, langue française de Tesseract).

### Projet

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows : .venv\Scripts\activate
make install          # installe le paquet + les outils de développement
make install-all      # + piper-tts (voix) + gradio (interface)
# sans make :
pip install -e ".[tts,ui,dev]"
```

`make` n'est pas indispensable : les commandes équivalentes sont `pip install -e ".[tts,ui,dev]"`,
`pytest -q`, `ruff check src tests` et `mypy`.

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

## Utilisation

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

# Pages à ignorer (couverture, pages de garde, publicités) et notes de bas de page
python -m audiobook build livre.pdf --exclude-pages 1,2 --footnotes inline

# Sans couverture, avec 4 processus de synthèse
python -m audiobook build livre.pdf --no-cover --workers 4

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
│   ├── loader.py      # extraction complète (détection, OCR, pages, signets)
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
├── audio/
│   ├── assemble.py    # silences, assemblage chapitre par chapitre, loudnorm
│   └── m4b.py         # métadonnées, couverture, chapitres, M4B/MP3
├── tts/
│   ├── base.py        # interface TTSEngine (moteur interchangeable)
│   ├── piper_engine.py# moteur Piper (français local)
│   ├── parallel.py    # pool de processus pour la synthèse parallèle
│   └── segmenter.py   # découpage en segments (1–quelques phrases)
└── ui/
    ├── service.py     # logique testable (import, relecture, lexique, bibliothèque)
    ├── jobs.py        # travaux en arrière-plan + progression
    └── app.py         # interface Gradio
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

## Qualité et performances (phase 7)

### Rapport qualité

`clean` et `build` résument le nettoyage et signalent les problèmes :

* caractères en entrée/sortie, caractères retirés avec les en-têtes, pieds et notes ;
* pages sans texte, chapitres vides, chapitres très courts (< 300 caractères) ou très
  longs (> 150 000 caractères), pages exclues ignorées ;
* nombre de nombres convertis en lettres (normalisation) ;
* segments en échec, détaillés dans l'interface (bouton de reprise).

Le texte nettoyé reste modifiable dans l'onglet **Relire** : la normalisation est
recalculée paragraphe par paragraphe, ce qui préserve les dialogues (tiret cadratin).

### Synthèse parallèle

`--workers N` (ou `AUDIOBOOK_TTS_WORKERS`) répartit les segments sur plusieurs
processus Piper (contexte `spawn`, une voix chargée par processus). Par défaut :
`min(2, cœurs disponibles)`. Le pool n'est utilisé que pour de vrais lots (≥ 8 segments)
et uniquement avec Piper ; la reprise et les bases SQLite restent dans le processus
principal.

Mesures sur cette machine (8 cœurs, Piper 1.8, UNIX) : 48 segments (~14 000 caractères)
en **41,4 s** avec 1 processus, **37,3 s** avec 2 (~10 % plus rapide), 41,9 s avec 4.
Une synthèse Piper utilise déjà ~3 cœurs (ONNX Runtime) : au-delà de 2 processus, la
sursouscription annule le gain. Sur un processeur à plus faible parallélisme interne,
l'accélération est plus nette.

### Ajouter un moteur TTS

1. créer une classe héritant de `TTSEngine` (`tts/base.py`) et implémentant
   `synthesize`, `list_voices` et `name` ;
2. la passer au pipeline : `run(pdf, engine=MonMoteur())` (le CLI et l'interface
   utilisent Piper par défaut) ;
3. rien d'autre : segmentation, reprise, assemblage et M4B sont indépendants du moteur.

Le hash de reprise inclut `engine.name` et la voix : changer de moteur régénère
automatiquement les segments concernés.

## Docker

```bash
docker build -t audiobook .
docker run --rm -p 7860:7860 -v "$PWD/data:/data" audiobook
# -> http://127.0.0.1:7860
```

L'image embarque `ffmpeg`, Tesseract (+ `fra`), OCRmyPDF, Piper et Gradio. Le volume
`/data` conserve les livres, la base SQLite et la voix (téléchargée au premier démarrage
si absente). Utilisation en ligne de commande :

```bash
docker run --rm -v "$PWD/data:/data" -v "$PWD/livres:/livres" audiobook \
  python -m audiobook build /livres/livre.pdf
```

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `ffmpeg introuvable` | ffmpeg absent | installer ffmpeg, relancer `doctor` |
| `ocrmypdf` absent / OCR échoue | paquet ou langue `fra` manquants | `sudo apt install ocrmypdf tesseract-ocr-fra` |
| `Voix ... absente` | modèle non téléchargé | `python -m audiobook download-voice fr_FR-siwis-medium` |
| PDF protégé par mot de passe | chiffrement | retirer le mot de passe avant l'import |
| pages vides ou texte tronqué | PDF scanné sans OCR | vérifier le message « PDF détecté comme scanné » ; sinon `--exclude-pages` |
| chapitres mal découpés | titres non reconnus | corriger les fichiers `chapitre_XX.txt`, puis `--from-step normalize` |
| progression bloquée à 0 % | première synthèse (chargement du modèle) | patienter ~2 s par segment |
| interface inaccessible | port occupé | `python -m audiobook ui --port 7861` |

En cas de doute : `python -m audiobook doctor` (outils système, paquets Python, voix,
langue OCR).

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
* Le pool de synthèse utilise `spawn` (pas de fork) : SQLite et progression ne sont jamais
  partagés entre processus ; seuls la voix et le texte transitent.
* Deux processus par défaut : une synthèse Piper occupe déjà plusieurs cœurs, en ajouter
  davantage dégrade le débit.
* `ffmpeg` et `piper-tts` sont vérifiés **avant** la synthèse (échec immédiat, pas après
  40 minutes de calcul).
* Les erreurs utilisateur remontent en `AudiobookError` (dont `OcrError`) : code de sortie
  1 ou 2, message lisible, pas de trace Python.

## Performances mesurées

Environnement : Python 3.13, ffmpeg 7.1, Piper 1.8, 8 cœurs.

* **Extraction** : 300 pages en **0,9 s** ; **nettoyage** 0,2 s ; **normalisation**
  1,3 s pour 937 000 caractères ; mémoire maximale ~**157 Mo**.
* **Synthèse** : ~**340 caractères/s** par processus (48 segments en 41,4 s), soit
  ~**45–50 min** pour un livre de 300 pages (~937 000 caractères), hors assemblage.
* **Parallélisme** : 41,4 s → 37,3 s avec 2 processus (48 segments, ~10 %).
* **Assemblage + M4B** : quelques secondes par heure d'audio (AAC mono 64 kbit/s).
* **Livre de test** (11 segments, 3 chapitres) : ~18 s la première fois, ~6 s en reprise
  (0 segment régénéré) ; éditer un paragraphe ne régénère qu'un segment.
* **Voix** : un court message de test prend ~3,6 s (dont chargement du modèle).
