"""Dataclasses du projet : Page, Block, Book, Chapter, Segment.

Chaque modèle sait se sérialiser en JSON (`to_dict`) pour être stocké sur
disque (`book.json`, `extracted.json`).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: Statuts possibles d'un segment de synthèse vocale.
STATUS_PENDING = "pending"
STATUS_DONE = "done"
STATUS_FAILED = "failed"


@dataclass(slots=True)
class Block:
    """Une ligne de texte extraite d'une page, avec sa mise en page."""

    text: str
    bbox: tuple[float, float, float, float]
    font_size: float = 0.0
    bold: bool = False
    italic: bool = False
    superscript: bool = False
    block_no: int = 0
    line_no: int = 0
    page_no: int = 0
    font_name: str = ""

    @property
    def top(self) -> float:
        """Ordonnée du haut du bloc."""
        return self.bbox[1]

    @property
    def bottom(self) -> float:
        """Ordonnée du bas du bloc."""
        return self.bbox[3]

    @property
    def left(self) -> float:
        """Abscisse de gauche du bloc."""
        return self.bbox[0]

    @property
    def width(self) -> float:
        """Largeur du bloc."""
        return self.bbox[2] - self.bbox[0]

    @property
    def is_blank(self) -> bool:
        """Vrai si le bloc ne contient que des espaces."""
        return not self.text.strip()

    def to_dict(self) -> dict[str, Any]:
        """Sérialise le bloc."""
        return {
            "text": self.text,
            "bbox": list(self.bbox),
            "font_size": round(self.font_size, 2),
            "bold": self.bold,
            "italic": self.italic,
            "superscript": self.superscript,
            "block_no": self.block_no,
            "line_no": self.line_no,
            "page_no": self.page_no,
            "font_name": self.font_name,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Block:
        """Reconstruit un bloc depuis sa forme JSON."""
        raw_bbox = data["bbox"]
        bbox = (float(raw_bbox[0]), float(raw_bbox[1]), float(raw_bbox[2]), float(raw_bbox[3]))
        return cls(
            text=str(data.get("text", "")),
            bbox=bbox,
            font_size=float(data.get("font_size", 0.0)),
            bold=bool(data.get("bold", False)),
            italic=bool(data.get("italic", False)),
            superscript=bool(data.get("superscript", False)),
            block_no=int(data.get("block_no", 0)),
            line_no=int(data.get("line_no", 0)),
            page_no=int(data.get("page_no", 0)),
            font_name=str(data.get("font_name", "")),
        )


@dataclass(slots=True)
class Page:
    """Une page du PDF et ses lignes de texte."""

    number: int
    width: float = 0.0
    height: float = 0.0
    blocks: list[Block] = field(default_factory=list)

    @property
    def text(self) -> str:
        """Texte de la page, ligne par ligne."""
        return "\n".join(block.text for block in self.blocks)

    @property
    def char_count(self) -> int:
        """Nombre de caractères non blancs de la page."""
        return sum(len(block.text.strip()) for block in self.blocks)

    def to_dict(self) -> dict[str, Any]:
        """Sérialise la page."""
        return {
            "number": self.number,
            "width": round(self.width, 2),
            "height": round(self.height, 2),
            "blocks": [block.to_dict() for block in self.blocks],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Page:
        """Reconstruit une page depuis sa forme JSON."""
        return cls(
            number=int(data["number"]),
            width=float(data.get("width", 0.0)),
            height=float(data.get("height", 0.0)),
            blocks=[Block.from_dict(block) for block in data.get("blocks", [])],
        )


@dataclass(slots=True)
class Chapter:
    """Un chapitre du livre."""

    number: int
    title: str = ""
    start_page: int = 0
    end_page: int = 0
    paragraphs: list[str] = field(default_factory=list)
    source: str = ""  # signets | police | motif
    excluded: bool = False
    excluded_reason: str = ""

    @property
    def text(self) -> str:
        """Texte du chapitre, paragraphes séparés par une ligne vide."""
        return "\n\n".join(paragraphs for paragraphs in self.paragraphs if paragraphs.strip())

    @property
    def char_count(self) -> int:
        """Nombre de caractères du chapitre."""
        return len(self.text)

    def to_dict(self) -> dict[str, Any]:
        """Sérialise le chapitre."""
        return {
            "number": self.number,
            "title": self.title,
            "start_page": self.start_page,
            "end_page": self.end_page,
            "paragraphs": list(self.paragraphs),
            "source": self.source,
            "excluded": self.excluded,
            "excluded_reason": self.excluded_reason,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chapter:
        """Reconstruit un chapitre depuis sa forme JSON."""
        return cls(
            number=int(data["number"]),
            title=str(data.get("title", "")),
            start_page=int(data.get("start_page", 0)),
            end_page=int(data.get("end_page", 0)),
            paragraphs=[str(item) for item in data.get("paragraphs", [])],
            source=str(data.get("source", "")),
            excluded=bool(data.get("excluded", False)),
            excluded_reason=str(data.get("excluded_reason", "")),
        )


@dataclass(slots=True)
class Segment:
    """Un fragment de texte à synthétiser (une à quelques phrases)."""

    index: int
    chapter_number: int
    text: str
    status: str = STATUS_PENDING
    audio_path: str = ""
    text_hash: str = ""
    error: str = ""
    attempts: int = 0
    starts_paragraph: bool = False
    duration: float = 0.0

    def compute_hash(self, engine: str, voice: str) -> str:
        """Calcule le hash du couple (texte, moteur, voix)."""
        payload = f"{engine}\x00{voice}\x00{self.text}".encode()
        return hashlib.sha256(payload).hexdigest()

    def to_dict(self) -> dict[str, Any]:
        """Sérialise le segment."""
        return {
            "index": self.index,
            "chapter_number": self.chapter_number,
            "text": self.text,
            "status": self.status,
            "audio_path": self.audio_path,
            "text_hash": self.text_hash,
            "error": self.error,
            "attempts": self.attempts,
            "starts_paragraph": self.starts_paragraph,
            "duration": self.duration,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Segment:
        """Reconstruit un segment depuis sa forme JSON."""
        return cls(
            index=int(data["index"]),
            chapter_number=int(data.get("chapter_number", 0)),
            text=str(data.get("text", "")),
            status=str(data.get("status", STATUS_PENDING)),
            audio_path=str(data.get("audio_path", "")),
            text_hash=str(data.get("text_hash", "")),
            error=str(data.get("error", "")),
            attempts=int(data.get("attempts", 0)),
            starts_paragraph=bool(data.get("starts_paragraph", False)),
            duration=float(data.get("duration", 0.0)),
        )


@dataclass(slots=True)
class TocEntry:
    """Une entrée de signet du PDF."""

    level: int
    title: str
    page: int

    def to_dict(self) -> dict[str, Any]:
        """Sérialise l'entrée."""
        return {"level": self.level, "title": self.title, "page": self.page}


@dataclass(slots=True)
class Book:
    """Un livre : PDF source, pages extraites, chapitres."""

    id: str
    title: str = ""
    author: str = ""
    source_pdf: str = ""
    pages: list[Page] = field(default_factory=list)
    chapters: list[Chapter] = field(default_factory=list)
    is_scanned: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def page_count(self) -> int:
        """Nombre de pages extraites."""
        return len(self.pages)

    @property
    def source_path(self) -> Path:
        """Chemin du PDF source."""
        return Path(self.source_pdf)

    def chapter_text(self, number: int) -> str:
        """Texte d'un chapitre par son numéro."""
        for chapter in self.chapters:
            if chapter.number == number:
                return chapter.text
        return ""

    def to_dict(self, include_pages: bool = False) -> dict[str, Any]:
        """Sérialise le livre."""
        data: dict[str, Any] = {
            "id": self.id,
            "title": self.title,
            "author": self.author,
            "source_pdf": self.source_pdf,
            "is_scanned": self.is_scanned,
            "metadata": self.metadata,
            "chapters": [chapter.to_dict() for chapter in self.chapters],
        }
        if include_pages:
            data["pages"] = [page.to_dict() for page in self.pages]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Book:
        """Reconstruit un livre depuis sa forme JSON."""
        return cls(
            id=str(data["id"]),
            title=str(data.get("title", "")),
            author=str(data.get("author", "")),
            source_pdf=str(data.get("source_pdf", "")),
            pages=[Page.from_dict(page) for page in data.get("pages", [])],
            chapters=[Chapter.from_dict(chapter) for chapter in data.get("chapters", [])],
            is_scanned=bool(data.get("is_scanned", False)),
            metadata=dict(data.get("metadata", {})),
        )
