"""A parsed paper: its text split into sections and blocks, with page numbers.

This is the shape every parser produces and the chunker consumes. It knows nothing
about Docling (or any other parser), so the parser can be swapped without touching
the chunker.
"""

import enum
from dataclasses import dataclass
from typing import Protocol


class BlockKind(enum.StrEnum):
    TEXT = "text"  # paragraphs, list items, captions, footnotes
    TABLE = "table"  # a table as Markdown, one row per line


@dataclass(frozen=True, slots=True)
class Block:
    text: str
    page: int
    kind: BlockKind = BlockKind.TEXT


@dataclass(frozen=True, slots=True)
class Section:
    heading: str | None
    blocks: tuple[Block, ...]


@dataclass(frozen=True, slots=True)
class ParsedDocument:
    title: str | None
    page_count: int
    sections: tuple[Section, ...]
    first_page_text: str


class ParseError(Exception):
    """The file could not be parsed (corrupt, encrypted, not really a PDF)."""


class Parser(Protocol):
    def parse(self, data: bytes, *, filename: str) -> ParsedDocument:
        """Blocking and CPU-heavy: call it from a worker thread."""
