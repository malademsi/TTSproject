"""Génère les PDF de test de `tests/fixtures/`.

Contenu original (texte écrit pour le projet), trois cas :
  (a) `numerique_simple.pdf`     — numérique, mise en page simple
  (b) `numerique_en_tetes.pdf`   — numérique, avec en-têtes, pieds de page,
                                   numéro de page et note de bas de page
  (c) `scanne.pdf`               — image sans couche de texte (OCR)

Usage : `python tests/fixtures/make_fixtures.py`
"""

from __future__ import annotations

from pathlib import Path

import pymupdf

FIXTURES = Path(__file__).resolve().parent

#: Polices TrueType utilisées pour les fixtures (les polices de base 14 de
#: PyMuPDF ne gèrent pas les tirets cadratins, les points de suspension ni « œ »).
FONT_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/TTF/DejaVuSerif.ttf",
    "/Library/Fonts/DejaVuSerif.ttf",
    "/System/Library/Fonts/Supplemental/DejaVuSerif.ttf",
    "C:/Windows/Fonts/DejaVuSerif.ttf",
)

FONT_NAME = "dejavu"


def find_font() -> str | None:
    """Retourne le chemin d'une police TrueType lisible, ou None."""
    for candidate in FONT_CANDIDATES:
        path = Path(candidate)
        if path.exists():
            return str(path)
    return None


def _register_font(page: pymupdf.Page) -> str:
    """Enregistre la police TrueType sur la page (ou utilise helv)."""
    font_file = find_font()
    if font_file is None:
        return "helv"
    page.insert_font(fontname=FONT_NAME, fontfile=font_file)
    return FONT_NAME

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
MARGIN_LEFT = 60
MARGIN_RIGHT = 535
BODY_SIZE = 11
LEADING = 16
BODY_TOP = 90

CHAPITRE_1_LINES: list[str] = [
    "Chapitre I",
    "",
    "Il était une fois, dans un jardin oublié par les saisons, un petit",
    "garde qui avait la manie de ramasser les mots tombés des arbres.",
    "Chaque matin, il en faisait une nouvelle collection, qu'il classait",
    "avec un soin méticuleux dans une boîte de bois cerclée de fer.",
    "",
    "— Tu les as encore ramassés ? demanda la vieille femme du pont.",
    "— Ji, madame, répondit-il. Même ceux que personne ne veut.",
    "",
    "Elle s'approcha de la boîte, et son visage s'éclaira d'un sourire.",
    "« Le mot Considération, dit-elle, était dans la boîte de ta mère.",
    "On ne sait jamais ce que l'on perd en jetant trop vite. »",
    "",
    "Le petit garde rangea cette phrase dans sa boîte, à côté de la",
    "considération, et il comprit que certains mots se ramassent deux fois.",
]

CHAPITRE_2_LINES: list[str] = [
    "Chapitre II",
    "",
    "Le jardin changea au printemps. Les mots qui dormaient sous les",
    "pierres se réveillèrent, et l'ironie fut grande de voir le petit",
    "garde chercher son dictionnaire au milieu des pissenlits.",
    "",
    "Napoléon Ier avait dit un jour qu'un jardin est un livre qu'on lit",
    "avec les pieds. Louis XIV, lui, préférait les jardins de Versailles.",
    "",
    "« Je vais faire un dictionnaire », dit le petit garde. « Un vrai",
    "dictionnaire, avec les mots dans l'ordre qu'on les prononce. »",
    "",
    "Il fallut des années. Il y eut 3,5 kilomètres de mots, 12 chapitres",
    "et 1789 entrées. Le premier mot était « Considération ».",
    "Le deuxième était « Aujourd'hui ».",
]

CHAPITRE_3_LINES: list[str] = [
    "Chapitre III",
    "",
    "Le dictionnaire fut terminé à la fin de l'été. Il était gros comme",
    "une maison, et il pesait autant qu'une maison.",
    "",
    "— Tu vas le lire ? demanda la vieille femme.",
    "— Non, répondit-il. Il va se lire tout seul.",
    "",
    "Et depuis ce jour, dans le jardin oublié, les mots se ramassèrent",
    "tous seuls, sans personne pour les ranger.",
]

#: Lignes contenant une césure typographique (le mot doit être recollé).
HYPHEN_LINES: list[str] = [
    "Il lui expliqua la consi-",
    "dération qui lui restait dans la tête.",
]


def _draw_lines(
    document: pymupdf.Document,
    lines: list[str],
    *,
    start_y: float = BODY_TOP,
    size: int = BODY_SIZE,
    with_headers: bool = False,
    with_footnote: bool = False,
    page_number: int = 1,
) -> None:
    """Dessine une page : en-tête, corps, note de bas de page, pied de page."""
    page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    font = _register_font(page)

    if with_headers:
        page.insert_text(
            pymupdf.Point(MARGIN_LEFT, 50),
            "Le Jardin des Mots",
            fontname=font,
            fontsize=9,
            color=(0.2, 0.2, 0.2),
        )
        page.insert_text(
            pymupdf.Point(MARGIN_RIGHT - 120, 50),
            "Recueil de poèmes et de prose",
            fontname=font,
            fontsize=9,
            color=(0.2, 0.2, 0.2),
        )

    y = start_y
    for line in lines:
        if line:
            page.insert_text(
                pymupdf.Point(MARGIN_LEFT, y),
                line,
                fontname=font,
                fontsize=size,
                color=(0, 0, 0),
            )
        y += LEADING

    if with_footnote:
        page.draw_line(
            pymupdf.Point(MARGIN_LEFT, 740),
            pymupdf.Point(MARGIN_LEFT + 120, 740),
            color=(0.5, 0.5, 0.5),
            width=0.5,
        )
        page.insert_text(
            pymupdf.Point(MARGIN_LEFT, 755),
            "1 Le mot « dictionnare » figure dans les anciens dictionnaires.",
            fontname=font,
            fontsize=8,
            color=(0.3, 0.3, 0.3),
        )
        page.insert_text(
            pymupdf.Point(MARGIN_LEFT, 768),
            "2 Voir la note 1, page précédente.",
            fontname=font,
            fontsize=8,
            color=(0.3, 0.3, 0.3),
        )

    page.insert_text(
        pymupdf.Point(PAGE_WIDTH / 2 - 5, 800),
        str(page_number),
        fontname=font,
        fontsize=9,
        color=(0.2, 0.2, 0.2),
    )


def build_simple(path: Path) -> None:
    """(a) PDF numérique simple : couverture + 3 chapitres."""
    document = pymupdf.open()
    page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
    font = _register_font(page)
    page.insert_text(pymupdf.Point(MARGIN_LEFT, 300), "Le Jardin des Mots", fontname=font, fontsize=28)
    page.insert_text(
        pymupdf.Point(MARGIN_LEFT, 340),
        "Recueil de poèmes et de prose",
        fontname=font,
        fontsize=14,
    )
    page.insert_text(pymupdf.Point(MARGIN_LEFT, 400), "Un livre de test", fontname=font, fontsize=11)
    _draw_lines(document, CHAPITRE_1_LINES)
    _draw_lines(document, CHAPITRE_2_LINES)
    _draw_lines(document, CHAPITRE_3_LINES)
    document.save(path)
    document.close()


def build_with_headers(path: Path) -> None:
    """(b) PDF numérique avec en-têtes, pieds de page, numéros et notes."""
    document = pymupdf.open()
    _draw_lines(document, ["Le Jardin des Mots"], start_y=300, size=28)
    _draw_lines(document, ["Recueil de poèmes et de prose"], start_y=340, size=14)
    page_number = 3
    _draw_lines(
        document,
        CHAPITRE_1_LINES[:10],
        with_headers=True,
        with_footnote=True,
        page_number=page_number,
    )
    page_number += 1
    _draw_lines(
        document,
        CHAPITRE_1_LINES[10:],
        with_headers=True,
        with_footnote=True,
        page_number=page_number,
    )
    page_number += 1
    _draw_lines(
        document,
        CHAPITRE_2_LINES,
        with_headers=True,
        with_footnote=True,
        page_number=page_number,
    )
    page_number += 1
    _draw_lines(
        document,
        [*HYPHEN_LINES, "", "Il ne dit rien de plus."],
        with_headers=True,
        page_number=page_number,
    )
    document.save(path)
    document.close()


def build_second_layout(path: Path) -> None:
    """(d) Autre mise en page : paragraphes en retrait, titres en grand corps,
    table des matières et signets du PDF."""
    document = pymupdf.open()

    # page de couverture
    _draw_lines(document, ["Le Jardin des Mots"], start_y=300, size=28)
    _draw_lines(document, ["Second layout"], start_y=340, size=14)

    # table des matières (à exclure du livre audio)
    _draw_lines(
        document,
        ["Table des matières", "", "Chapitre I ........ 4", "Chapitre II ....... 5"],
        start_y=120,
        size=11,
    )

    # chapitres : titres en grand corps, paragraphes indentés, sans ligne vide
    for title, body in (
        ("Chapitre I", CHAPITRE_1_LINES[2:8]),
        ("Chapitre II", CHAPITRE_2_LINES[2:10]),
    ):
        page = document.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        font = _register_font(page)
        page.insert_text(pymupdf.Point(MARGIN_LEFT, 90), title, fontname=font, fontsize=16)
        y = 130.0
        for index, line in enumerate(body):
            if not line:
                y += LEADING
                continue
            left = MARGIN_LEFT + (15 if index == 0 else 0)
            page.insert_text(pymupdf.Point(left, y), line, fontname=font, fontsize=BODY_SIZE)
            y += LEADING

    document.set_toc(
        [
            [1, "Table des matières", 3],
            [1, "Chapitre I", 4],
            [1, "Chapitre II", 5],
        ]
    )
    document.save(path)
    document.close()


def build_scanned(source: Path, path: Path) -> None:
    """(c) Version scannée : pages rasterisées, sans couche de texte."""
    document = pymupdf.open(source)
    scanned = pymupdf.open()
    for index in range(document.page_count):
        page = document[index]
        pixmap = page.get_pixmap(dpi=150)
        image = pixmap.tobytes("jpeg", jpg_quality=80)
        new_page = scanned.new_page(width=page.rect.width, height=page.rect.height)
        new_page.insert_image(new_page.rect, stream=image)
    document.close()
    scanned.save(path, deflate=True)
    scanned.close()


def main() -> None:
    """Génère les fixtures."""
    FIXTURES.mkdir(parents=True, exist_ok=True)
    simple = FIXTURES / "numerique_simple.pdf"
    headers = FIXTURES / "numerique_en_tetes.pdf"
    second = FIXTURES / "numerique_mise_en_page_2.pdf"
    scanned = FIXTURES / "scanne.pdf"

    build_simple(simple)
    build_with_headers(headers)
    build_second_layout(second)
    build_scanned(simple, scanned)
    print(f"Fixtures générées dans {FIXTURES}")


if __name__ == "__main__":
    main()
