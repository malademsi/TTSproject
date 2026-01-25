# PLAN.md — Convertisseur PDF → livre audio (français)

> Document destiné à l'agent de code. À lire en entier avant d'écrire du code. Travailler phase par phase, dans l'ordre, et ne passer à la suivante que lorsque les critères d'acceptation de la phase courante sont validés.

## 0. Objectif

Application locale qui transforme un **PDF de livre** (en français) en **livre audio M4B avec chapitres**, avec une étape de **relecture du texte nettoyé** avant la synthèse vocale.

### Décisions déjà prises (ne pas les remettre en cause)

- Langage : **Python 3.11+**
- Usage : **personnel, local**, sans coût récurrent
- Extraction : **PyMuPDF** ; repli **OCRmyPDF** (Tesseract `fra`) si le PDF n'a pas de couche de texte
- TTS par défaut : **Piper** (voix française locale), derrière une **interface de moteur interchangeable**
- Audio : **ffmpeg** (assemblage, M4B, chapitres)
- Interface MVP : **Gradio**
- État du projet : **SQLite** + fichiers sur disque

### Hors périmètre (pour l'instant)

Comptes utilisateurs, partage public de livres, application mobile, clonage de voix, voix multiples par personnage.

---

## 1. Structure du dépôt

```
audiobook/
├── pyproject.toml
├── README.md
├── PLAN.md
├── Makefile                  # make install / test / lint / run
├── src/audiobook/
│   ├── __init__.py
│   ├── config.py             # chemins, voix par défaut, paramètres
│   ├── models.py             # dataclasses : Book, Chapter, Segment
│   ├── db.py                 # SQLite : état des livres/chapitres/segments
│   ├── pipeline.py           # orchestration de bout en bout
│   ├── extract/
│   │   ├── detect.py         # PDF numérique ou scanné ?
│   │   ├── pdf_text.py       # extraction PyMuPDF (blocs + polices)
│   │   └── ocr.py            # appel OCRmyPDF
│   ├── clean/
│   │   ├── headers.py        # en-têtes / pieds de page / numéros
│   │   ├── hyphen.py         # recollage des mots coupés
│   │   ├── paragraphs.py     # fusion des lignes en paragraphes
│   │   ├── footnotes.py      # détection des notes de bas de page
│   │   └── chapters.py       # structure : signets, polices, motifs
│   ├── normalize/
│   │   ├── fr_numbers.py     # nombres, ordinaux, dates
│   │   ├── fr_roman.py       # chiffres romains
│   │   ├── fr_abbrev.py      # M., Mme, etc., p. ...
│   │   └── lexicon.py        # dictionnaire de prononciation (YAML)
│   ├── tts/
│   │   ├── base.py           # interface TTSEngine
│   │   ├── piper_engine.py
│   │   └── segmenter.py      # découpage en segments de taille adaptée
│   ├── audio/
│   │   ├── assemble.py       # concaténation, silences
│   │   └── m4b.py            # M4B + métadonnées de chapitres
│   └── ui/
│       └── app.py            # interface Gradio
├── data/                     # ignoré par git
│   ├── books/<book_id>/      # pdf, texte, segments audio, sortie
│   └── lexicon.yaml
└── tests/
    ├── fixtures/             # petits PDF de test (voir phase 1)
    └── test_*.py
```

---

## 2. Conventions pour l'agent

1. **Une phase = une branche/un commit logique.** Messages de commit clairs, en français ou en anglais, mais cohérents.
2. **Typage** complet (`mypy` ou `pyright` sans erreur), **ruff** pour le style.
3. **Tests** avec `pytest`. Chaque module de nettoyage et de normalisation a des tests unitaires avec des cas concrets du français.
4. **Pas de réseau** à l'exécution (tout est local), sauf installation des dépendances et téléchargement initial de la voix Piper.
5. **Idempotence** : relancer une étape ne doit pas refaire le travail déjà fait (voir la phase 5 sur les segments).
6. **Journalisation** avec `logging` (pas de `print`), niveaux cohérents.
7. **Ne jamais modifier le PDF source.**
8. Si une décision de conception n'est pas couverte ici, choisir l'option la plus simple, la documenter dans le README, et continuer.
9. À la fin de chaque phase : mettre à jour le README et cocher les critères d'acceptation ci-dessous.

---

## Phase 1 — Socle et extraction du texte

**Objectif :** PDF → texte brut par page, avec métadonnées de mise en page.

### Tâches

- [ ] Initialiser le projet (`pyproject.toml`, dépendances : `pymupdf`, `pytest`, `ruff`, `mypy`).
- [ ] `models.py` : `Page` (numéro, liste de blocs), `Block` (texte, bbox, taille de police, gras, numéro de ligne), `Book`, `Chapter`.
- [ ] `extract/detect.py` : échantillonner ~10 pages réparties dans le document ; si moins de X caractères en moyenne, considérer le PDF comme **scanné**.
- [ ] `extract/pdf_text.py` : extraire les blocs avec `page.get_text("dict")`, conserver position, taille et style. Trier selon l'ordre de lecture.
- [ ] `extract/ocr.py` : appeler `ocrmypdf -l fra --skip-text` en sous-processus, produire un PDF avec couche de texte dans `data/books/<id>/`, puis réutiliser `pdf_text.py`.
- [ ] CLI minimale : `python -m audiobook extract livre.pdf` qui écrit un JSON des pages/blocs.
- [ ] Créer 3 PDF de test dans `tests/fixtures/` : (a) numérique simple, (b) numérique avec en-têtes, pieds de page et notes, (c) image scannée (peut être généré à partir de (a) rasterisé).

### Critères d'acceptation

- Le PDF (a) donne le texte complet, dans le bon ordre.
- Le PDF (c) est détecté comme scanné et passe par l'OCR.
- Tests verts, aucun crash sur un PDF de 300+ pages (vérifier le temps et la mémoire).

---

## Phase 2 — Nettoyage et structure

**Objectif :** transformer les blocs bruts en **chapitres de paragraphes propres**.

### Tâches

- [ ] `clean/headers.py` : repérer les blocs qui se répètent sur beaucoup de pages (même zone verticale, texte identique ou ne différant que par un nombre) et les supprimer. Supprimer aussi les numéros de page isolés.
- [ ] `clean/hyphen.py` : recoller les césures (`consi-\ndération` → `considération`). Attention aux vrais traits d'union (`peut-être`, `aujourd'hui`, `grand-père`) : ne recoller que si la fin de ligne est une césure typographique, et vérifier avec une liste de mots ou la fréquence du mot recollé.
- [ ] `clean/paragraphs.py` : fusionner les lignes en paragraphes (une ligne finissant sans ponctuation forte suivie d'une minuscule = même phrase ; retrait ou espace vertical = nouveau paragraphe). Gérer les dialogues (tirets cadratins `—`, guillemets `« »`).
- [ ] `clean/footnotes.py` : détecter les notes (petite police, bas de page, appel numéroté). Option configurable : `ignorer` (par défaut), `fin_de_chapitre`, `inline`.
- [ ] `clean/chapters.py` : trouver les chapitres dans cet ordre de priorité :
  1. signets du PDF (`doc.get_toc()`),
  2. blocs en grande police,
  3. motifs textuels (`Chapitre \d+`, `^[IVXLC]+\.?$`, `PARTIE …`, `Prologue`, `Épilogue`).
- [ ] Marquer les pages à exclure par défaut : couverture, table des matières, index, mentions légales, remerciements, bibliographie (heuristique + liste modifiable par l'utilisateur).
- [ ] Sauvegarder le résultat : `data/books/<id>/text/chapitre_XX.txt` + `book.json` (structure).

### Critères d'acceptation

- Sur le PDF (b), aucun en-tête, pied de page ni numéro de page ne subsiste dans le texte.
- Aucune césure parasite ; `peut-être` et `grand-père` restent intacts.
- Les chapitres sont correctement détectés sur au moins 2 livres de test de mises en page différentes.
- Tests unitaires pour chaque module avec au moins 5 cas limites chacun.

---

## Phase 3 — Normalisation pour le français

**Objectif :** que le moteur TTS lise ce qui est écrit **comme on le dirait à voix haute**.

### Tâches

- [ ] `normalize/fr_roman.py` : convertir les chiffres romains avec contexte :
  - siècles : `XIVe siècle` → `quatorzième siècle`, `XXe` → `vingtième`
  - souverains : `Louis XIV` → `Louis quatorze`, `Napoléon Ier` → `Napoléon premier`
  - ne pas convertir un « I » ou un « C » isolé ambigu sans contexte
- [ ] `normalize/fr_numbers.py` : cardinaux, ordinaux (`1er`, `2e`, `3ème`), décimaux (`3,5` → `trois virgule cinq`), pourcentages, années (`1789` → `mille sept cent quatre-vingt-neuf`), heures, monnaies. Utiliser `num2words` (`lang='fr'`) comme base.
- [ ] `normalize/fr_abbrev.py` : `M.` → `monsieur`, `Mme` → `madame`, `Mlle`, `Dr`, `etc.` → `et cetera`, `p. 12` → `page douze`, `cf.`, `n°`, `St` / `Ste`, unités (`km`, `kg`, `%`).
- [ ] `normalize/lexicon.py` : charger `data/lexicon.yaml` (mot → écriture phonétique ou réécriture) pour les noms propres et mots étrangers. Appliquer en dernier.
- [ ] Gérer les caractères spéciaux : guillemets typographiques, points de suspension, tirets, espaces insécables.
- [ ] Un module `normalize/__init__.py` qui expose `normalize(text: str) -> str` appliquant les étapes dans un ordre documenté.

### Critères d'acceptation

- Table de tests paramétrée (`pytest.mark.parametrize`) d'au moins **60 cas** réels (entrée → sortie attendue).
- Aucun nombre ni chiffre romain « nu » ne subsiste dans les cas de test.
- Le lexique est modifiable sans toucher au code.

---

## Phase 4 — Moteur TTS

**Objectif :** transformer du texte normalisé en audio, avec une interface qui permettra d'ajouter d'autres moteurs.

### Tâches

- [ ] `tts/base.py` : classe abstraite

  ```python
  class TTSEngine(ABC):
      name: str
      sample_rate: int
      @abstractmethod
      def synthesize(self, text: str, voice: str | None = None) -> bytes: ...
      @abstractmethod
      def list_voices(self) -> list[str]: ...
  ```
- [ ] `tts/piper_engine.py` : implémentation avec `piper-tts`. Téléchargement et mise en cache de la voix par défaut (`fr_FR-siwis-medium`, avec `fr_FR-tom-medium` et `fr_FR-upmc-medium` en alternatives). Paramètres : vitesse (`length_scale`), pauses entre phrases.
- [ ] `tts/segmenter.py` : découper chaque chapitre en **segments** (une à quelques phrases, ~200–400 caractères max), sans couper au milieu d'une phrase ni d'un dialogue. Ne jamais envoyer un chapitre entier au moteur.
- [ ] Gestion des erreurs : un segment qui échoue est réessayé 2 fois, puis marqué `failed` sans interrompre le livre.
- [ ] CLI : `python -m audiobook tts-test "Texte de test"` produit un WAV pour valider la voix.

### Critères d'acceptation

- La phrase de test sort en audio compréhensible, sans accent anglais marqué.
- Les segments ont une taille homogène et finissent sur une fin de phrase.
- Le moteur est remplaçable en changeant une seule ligne de configuration.

---

## Phase 5 — Assemblage audio et M4B

**Objectif :** produire un livre audio lisible partout, avec chapitres, sans jamais tout régénérer pour rien.

### Tâches

- [ ] `db.py` : tables `books`, `chapters`, `segments` (statut : `pending` / `done` / `failed`, chemin du fichier audio, **hash du texte** et du moteur/voix).
- [ ] **Reprise** : au lancement, un segment dont le hash n'a pas changé et qui est `done` est ignoré. Si l'utilisateur corrige le texte d'un segment, seul celui-ci est régénéré.
- [ ] `audio/assemble.py` : concaténer les segments par chapitre avec de courts silences (par exemple 250 ms entre phrases, 700 ms entre paragraphes, 1,5 s en début de chapitre). Normaliser le volume (`loudnorm` de ffmpeg).
- [ ] `audio/m4b.py` : produire un fichier **M4B** (AAC, mono, 64 kbit/s suffit pour la voix) avec :
  - chapitres (fichier de métadonnées ffmetadata),
  - titre, auteur, couverture (première page du PDF, optionnelle).
- [ ] Option de sortie : un MP3 par chapitre.
- [ ] `pipeline.py` : fonction `run(book_id, from_step=None)` qui enchaîne extraction → nettoyage → normalisation → TTS → assemblage, avec rappel de progression (`callback(étape, pourcentage)`).

### Critères d'acceptation

- Un livre de test complet donne un `.m4b` avec chapitres cliquables, lu correctement dans VLC et dans une appli de livres audio.
- Interrompre le traitement puis le relancer **ne régénère pas** les segments déjà faits.
- Modifier un seul paragraphe ne régénère que son segment.

---

## Phase 6 — Interface Gradio

**Objectif :** une interface simple pour tout faire sans ligne de commande.

### Tâches

- [ ] Onglet **Importer** : upload du PDF, détection numérique/scanné, lancement de l'extraction.
- [ ] Onglet **Relire** : liste des chapitres, texte nettoyé **éditable** (avant et après normalisation côte à côte), possibilité d'exclure un chapitre ou une page, d'ajouter des entrées au lexique de prononciation.
- [ ] Onglet **Écouter** : choix de la voix et de la vitesse, **prévisualisation** d'un extrait (premier paragraphe d'un chapitre) avant de lancer le livre complet.
- [ ] Onglet **Produire** : lancement en tâche d'arrière-plan, barre de progression, estimation du temps, liste des segments en échec avec bouton « réessayer ».
- [ ] Onglet **Bibliothèque** : livres déjà traités, téléchargement du M4B.
- [ ] Les traitements longs ne doivent pas bloquer l'interface (thread ou processus séparé).

### Critères d'acceptation

- Parcours complet réalisable uniquement depuis l'interface.
- Corriger un mot dans « Relire » puis relancer ne régénère que le segment concerné.

---

## Phase 7 — Qualité, performance, finitions

### Tâches

- [ ] Paralléliser la synthèse (pool de processus, nombre configurable) et mesurer le gain.
- [ ] Rapport de qualité après nettoyage : nombre de caractères supprimés, de césures recollées, de nombres normalisés, avertissements (chapitres suspects, pages vides).
- [ ] Gestion d'erreurs utilisateur : PDF protégé par mot de passe, PDF corrompu, ffmpeg ou Tesseract absent (message clair avec la commande d'installation).
- [ ] `Dockerfile` (optionnel) avec ffmpeg, Tesseract `fra` et ocrmypdf préinstallés.
- [ ] README complet : installation (Linux, macOS, Windows), utilisation, dépannage, ajout d'un nouveau moteur TTS.

### Critères d'acceptation

- Un livre de ~300 pages est traité de bout en bout avec un temps documenté.
- Installation depuis zéro possible en suivant uniquement le README.

---

## Phase 8 — Évolutions possibles (ne pas implémenter sans demande)

- Moteurs cloud (Azure Neural TTS avec SSML, ElevenLabs) via `TTSEngine`
- Voix différentes pour narration et dialogues
- Lecteur web intégré avec reprise de lecture et vitesse variable
- Lecture ou non des notes de bas de page, avec voix distincte
- Export EPUB3 avec audio synchronisé

---

## Dépendances système à vérifier au démarrage

| Outil | Usage | Vérification |
|---|---|---|
| `ffmpeg` | assemblage, M4B | `ffmpeg -version` |
| `tesseract` + langue `fra` | OCR | `tesseract --list-langs` |
| `ocrmypdf` | OCR sur PDF | `ocrmypdf --version` |
| modèle Piper | voix | présence du fichier `.onnx` |

Le programme doit afficher un diagnostic clair (`python -m audiobook doctor`) listant ce qui manque.

---

## Définition de « terminé » pour le MVP (phases 1 à 5)

Une commande unique :

```
python -m audiobook build livre.pdf --voice fr_FR-siwis-medium
```

produit `data/books/<id>/livre.m4b` avec chapitres, à partir d'un PDF numérique, sans intervention manuelle, avec un texte propre et correctement prononcé pour les nombres, chiffres romains et abréviations courantes.
