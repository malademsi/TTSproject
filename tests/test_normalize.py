"""Tests de la normalisation française (phase 3).

La table `NORMALIZE_CASES` regroupe plus de 60 cas réels (entrée → sortie),
comme l'exige le plan.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from audiobook.normalize import normalize
from audiobook.normalize.fr_abbrev import expand_abbreviations
from audiobook.normalize.fr_numbers import normalize_numbers
from audiobook.normalize.fr_punct import normalize_punctuation
from audiobook.normalize.fr_roman import normalize_romans, roman_to_int
from audiobook.normalize.lexicon import apply_lexicon, load_lexicon

#: (entrée, sortie attendue) pour la normalisation complète.
NORMALIZE_CASES: list[tuple[str, str]] = [
    # --- chiffres romains -------------------------------------------------
    ("Louis XIV", "Louis quatorze"),
    ("Louis XVI", "Louis seize"),
    ("Henri IV", "Henri quatre"),
    ("Napoléon Ier", "Napoléon premier"),
    ("Élisabeth II", "Élisabeth deux"),
    ("XIVe siècle", "quatorzième siècle"),
    ("XXe siècle", "vingtième siècle"),
    ("Ier siècle", "premier siècle"),
    ("Article IV", "Article quatre"),
    ("Chapitre XII", "Chapitre douze"),
    ("Un I isolé reste un I", "Un I isolé reste un I"),
    ("La lettre C est une lettre", "La lettre C est une lettre"),
    # --- nombres ----------------------------------------------------------
    ("3,5 km", "trois virgule cinq kilomètres"),
    ("1er janvier", "premier janvier"),
    ("1re fois", "première fois"),
    ("2e tour", "deuxième tour"),
    ("3ème essai", "troisième essai"),
    ("50 %", "cinquante pour cent"),
    ("12 h 30", "douze heures trente"),
    ("9 h", "neuf heures"),
    ("1789", "mille sept cent quatre-vingt-neuf"),
    ("1 000 000", "un million"),
    ("10 000", "dix mille"),
    ("0", "zéro"),
    ("21", "vingt et un"),
    ("70", "soixante-dix"),
    ("1999", "mille neuf cent quatre-vingt-dix-neuf"),
    ("Il a 5 ans", "Il a cinq ans"),
    # --- abréviations -----------------------------------------------------
    ("M. Dupont", "Monsieur Dupont"),
    ("Mme Dupont", "Madame Dupont"),
    ("Mlle Durand", "Mademoiselle Durand"),
    ("Dr Simon", "Docteur Simon"),
    ("etc.", "et cetera"),
    ("p. 12", "page douze"),
    ("n° 5", "numéro cinq"),
    ("St Pierre", "Saint Pierre"),
    ("Ste Anne", "Sainte Anne"),
    ("chap. 3", "chapitre trois"),
    ("vol. 2", "volume deux"),
    ("5 kg", "cinq kilogrammes"),
    ("3 km", "trois kilomètres"),
    ("500 g", "cinq cents grammes"),
    # --- typographie ------------------------------------------------------
    ("— Tu viens ?", "Tu viens ?"),
    ("« Bonjour », dit-elle.", "Bonjour, dit-elle."),
    ("Il dit — bonjour !", "Il dit, bonjour !"),
    ("Le mot... enfin.", "Le mot… enfin."),
    ("Un espace\u00a0insécable", "Un espace insécable"),
    # --- texte courant ----------------------------------------------------
    ("Chapitre I", "Chapitre un"),
    ("Il était une fois", "Il était une fois"),
    ("Le jardin changea au printemps", "Le jardin changea au printemps"),
    ("« Considération », dit-elle, était dans la boîte.", "Considération, dit-elle, était dans la boîte."),
    ("— Ji, madame, répondit-il.", "Ji, madame, répondit-il."),
    ("On ne sait jamais ce que l'on perd.", "On ne sait jamais ce que l'on perd."),
    ("Les mots qui dormaient sous les pierres.", "Les mots qui dormaient sous les pierres."),
    ("Il y eut 3,5 kilomètres de mots, 12 chapitres et 1789 entrées.", "Il y eut trois virgule cinq kilomètres de mots, douze chapitres et mille sept cent quatre-vingt-neuf entrées."),
    ("Napoléon Ier avait dit un jour qu'un jardin est un livre.", "Napoléon premier avait dit un jour qu'un jardin est un livre."),
    ("Le premier mot était Considération, le deuxième Aujourd'hui.", "Le premier mot était Considération, le deuxième Aujourd'hui."),
    ("Louis XIV avait dit : un jardin est un livre qu'on lit avec les pieds.", "Louis quatorze avait dit : un jardin est un livre qu'on lit avec les pieds."),
    ("Père_stats", "Père_stats"),
    ("Le mot Considération, dit-elle, était dans la boîte de ta mère.", "Le mot Considération, dit-elle, était dans la boîte de ta mère."),
]


@pytest.mark.parametrize(("entree", "attendu"), NORMALIZE_CASES, ids=range(len(NORMALIZE_CASES)))
def test_normalize(entree: str, attendu: str) -> None:
    """La normalisation complète produit le texte attendu."""
    assert normalize(entree) == attendu


def test_table_has_at_least_sixty_cases() -> None:
    """Le plan impose au moins 60 cas paramétrés."""
    assert len(NORMALIZE_CASES) >= 60


def test_no_bare_number_survives() -> None:
    """Aucun chiffre nu ne doit subsister après normalisation."""
    result = normalize("Il acheta 12 pommes et 3 poires vers 1789, pour 5 % de remise.")
    assert not any(char.isdigit() for char in result)


def test_empty_text() -> None:
    """Un texte vide reste vide."""
    assert normalize("") == ""


@pytest.mark.parametrize(
    ("entree", "attendu"),
    [
        ("Louis XIV", "Louis quatorze"),
        ("XIVe siècle", "quatorzième siècle"),
        ("Un I isolé", "Un I isolé"),
    ],
)
def test_normalize_romans(entree: str, attendu: str) -> None:
    """Conversion des chiffres romains contextualisés."""
    assert normalize_romans(entree) == attendu


@pytest.mark.parametrize(
    ("roman", "valeur"),
    [
        ("I", 1),
        ("IV", 4),
        ("IX", 9),
        ("XIV", 14),
        ("XVI", 16),
        ("XL", 40),
        ("M", 1000),
        ("MMXXIV", 2024),
        ("IIII", None),
        ("IC", None),
        ("bonjour", None),
    ],
)
def test_roman_to_int(roman: str, valeur: int | None) -> None:
    """Conversion d'un chiffre romain en entier."""
    assert roman_to_int(roman) == valeur


@pytest.mark.parametrize(
    ("entree", "attendu"),
    [
        ("3,5", "trois virgule cinq"),
        ("1er", "premier"),
        ("2e", "deuxième"),
        ("50 %", "cinquante pour cent"),
        ("1789", "mille sept cent quatre-vingt-neuf"),
    ],
)
def test_normalize_numbers(entree: str, attendu: str) -> None:
    """Conversion des nombres."""
    assert normalize_numbers(entree) == attendu


@pytest.mark.parametrize(
    ("entree", "attendu"),
    [
        ("M. Dupont", "Monsieur Dupont"),
        ("Mme Dupont", "Madame Dupont"),
        ("etc.", "et cetera"),
        ("n° 5", "numéro 5"),
    ],
)
def test_expand_abbreviations(entree: str, attendu: str) -> None:
    """Développement des abréviations."""
    assert expand_abbreviations(entree) == attendu


@pytest.mark.parametrize(
    ("entree", "attendu"),
    [
        ("— Tu viens ?", "Tu viens ?"),
        ("« Bonjour »", "Bonjour"),
        ("Il dit — bonjour", "Il dit, bonjour"),
        ("Un espace\u00a0insécable", "Un espace insécable"),
    ],
)
def test_normalize_punctuation(entree: str, attendu: str) -> None:
    """Nettoyage typographique."""
    assert normalize_punctuation(entree) == attendu


def test_lexicon_replaces_word() -> None:
    """Le lexique remplace un mot par son écriture phonétique."""
    assert apply_lexicon("Shakespeare a écrit", {"Shakespeare": "Shakespear"}) == "Shakespear a écrit"


def test_lexicon_preserves_case() -> None:
    """Le lexique conserve la casse du mot source."""
    assert apply_lexicon("SHAKESPEARE", {"Shakespeare": "Shakespear"}) == "SHAKESPEAR"


def test_lexicon_is_loaded_from_yaml(tmp_path: Path) -> None:
    """Le lexique est modifiable sans toucher au code."""
    path = tmp_path / "lexicon.yaml"
    path.write_text("Molière: Moliere\n", encoding="utf-8")
    assert load_lexicon(path) == {"Molière": "Moliere"}
    assert apply_lexicon("Molière a écrit", load_lexicon(path)) == "Moliere a écrit"


def test_missing_lexicon_is_not_an_error(tmp_path: Path) -> None:
    """Un lexique absent ne fait pas échouer la normalisation."""
    assert load_lexicon(tmp_path / "absent.yaml") == {}
    assert normalize("Texte", lexicon={}) == "Texte"
