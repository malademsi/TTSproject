"""Recollage des mots coupés par une césure typographique.

Distinguer une césure (« consi- / dération ») d'un vrai trait d'union
(« peut- / être ») n'est pas trivial. On combine trois signaux :

1. le mot collé (sans trait d'union) apparaît ailleurs dans le document ;
2. le mot avec trait d'union apparaît ailleurs dans le document ;
3. le fragment avant le trait d'union est un mot français courant
   (« grand- / père »), auquel cas le trait d'union est conservé.

À défaut de signal, la césure est recollée : c'est le cas le plus fréquent
et le plus grave à rater pour la synthèse vocale.
"""

from __future__ import annotations

import re
from collections import Counter

from audiobook.clean.common import Line

#: Fragment de mot qui, suivi d'un trait d'union, forme presque toujours un mot composé.
COMMON_FRENCH_WORDS: frozenset[str] = frozenset(
    {
        "aime", "aussi", "au", "aucun", "autre", "avant", "bas", "beau", "bien",
        "bon", "chaque", "chez", "ci", "comme", "comment", "dans", "de", "des",
        "deux", "devrait", "doit", "donc", "dont", "du", "elle", "en", "encore",
        "entre", "es", "est", "et", "été", "etre", "fait", "fois", "grand",
        "gros", "ha", "haut", "il", "ils", "je", "jeune", "jusque", "la", "là",
        "le", "les", "leur", "leurs", "lui", "ma", "mais", "mal", "me", "mes",
        "mien", "moi", "moins", "mon", "mot", "n'est", "ne", "ni", "nos",
        "notre", "nous", "nouveau", "on", "ont", "ou", "où", "par", "parce",
        "parfois", "pas", "pendant", "peu", "peut", "peux", "plus", "plusieurs",
        "pour", "pourquoi", "près", "quand", "que", "quel", "quelle", "qui",
        "quoi", "sa", "sans", "se", "selon", "ses", "si", "sinon", "son", "sont",
        "sous", "sur", "ta", "tandis", "tellement", "tes", "toi", "ton", "tous",
        "tout", "toute", "toutes", "très", "trop", "tu", "un", "une", "vers",
        "voici", "voilà", "vos", "votre", "vous", "y",
    }
)

#: Un mot commence par une lettre (éventuellement accentuée).
_WORD_START = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿœŒ]")
#: Un mot du dictionnaire est constitué de lettres uniquement.
_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿœŒ]+")
#: Dernier mot d'un fragment (avant le trait d'union).
_LAST_WORD = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿœŒ]+$")


def build_vocabulary(lines: list[str], min_frequency: int = 2) -> set[str]:
    """Construit le vocabulaire du document (mots vus au moins N fois)."""
    counts: Counter[str] = Counter()
    for line in lines:
        counts.update(match.group(0).lower() for match in _WORD.finditer(line))
    return {word for word, count in counts.items() if count >= min_frequency}


def _keep_hyphen(first: str, second: str, vocabulary: set[str]) -> bool:
    """Décide s'il faut conserver le trait d'union (vrai mot composé)."""
    fragment_match = _LAST_WORD.search(first)
    fragment = fragment_match.group(0).lower() if fragment_match else first.lower()
    second_lower = second.lower()

    # 0. un nom propre (« Marie- / Curie ») garde son trait d'union
    if second[:1].isupper():
        return True
    # 1. le mot collé est déjà présent ailleurs dans le document
    if f"{fragment}{second_lower}" in vocabulary:
        return False
    # 2. le mot avec trait d'union est déjà présent ailleurs
    if f"{fragment}-{second_lower}" in vocabulary:
        return True
    # 3. le fragment est un mot courant : il s'agit presque d'un mot composé
    return fragment in COMMON_FRENCH_WORDS


def join_hyphenated_text(
    lines: list[str],
    vocabulary: set[str] | None = None,
) -> tuple[list[str], int]:
    """Recolle les césures d'une liste de lignes. Retourne (lignes, nb_recollages)."""
    vocab = vocabulary if vocabulary is not None else build_vocabulary(lines)
    result: list[str] = []
    joined = 0
    index = 0
    while index < len(lines):
        current = lines[index].rstrip()
        following = lines[index + 1].strip() if index + 1 < len(lines) else ""
        if following and current.endswith("-") and not current.endswith(("—", "–", "―")):
            first = current[:-1].rstrip()
            second = following
            if first and _WORD_START.match(second):
                if first.endswith(("'", "’")):
                    result.append(first + second)
                elif _keep_hyphen(first, second, vocab):
                    result.append(first + "-" + second)
                else:
                    result.append(first + second)
                joined += 1
                index += 2
                continue
        result.append(current)
        index += 1
    return result, joined


def join_hyphenated(lines: list[Line]) -> int:
    """Recolle les césures en place. Retourne le nombre de recollages.

    Les lignes fusionnées sont marquées `consumed` : elles ne participate plus
    à la reconstruction des paragraphes.
    """
    vocabulary = build_vocabulary([line.text for line in lines])
    joined = 0
    index = 0
    while index < len(lines) - 1:
        current = lines[index]
        following = lines[index + 1]
        stripped = current.text.rstrip()
        if stripped.endswith("-") and not stripped.endswith(("—", "–", "―")):
            first = stripped[:-1].rstrip()
            second = following.text.strip()
            if first and _WORD_START.match(second):
                if first.endswith(("'", "’")):
                    current.text = first + second
                elif _keep_hyphen(first, second, vocabulary):
                    current.text = first + "-" + second
                else:
                    current.text = first + second
                following.consumed = True
                joined += 1
                index += 2
                continue
        index += 1
    return joined
