"""Chunks: the passages of a paper that get embedded and searched."""

import uuid
from dataclasses import dataclass
from typing import Protocol

from rag.core.documents import Document


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    """What the chunker produces, before it is stored."""

    ordinal: int
    section: str | None
    page_start: int
    page_end: int
    content: str
    token_count: int


@dataclass(frozen=True, slots=True)
class Chunk:
    id: uuid.UUID
    document_id: uuid.UUID
    collection_id: uuid.UUID
    owner_id: uuid.UUID
    ordinal: int
    section: str | None
    page_start: int
    page_end: int
    content: str
    token_count: int


class ChunkRepository(Protocol):
    async def replace_for_document(self, document: Document, drafts: list[ChunkDraft]) -> None:
        """Delete the document's chunks and store these instead (re-running is safe)."""
        ...

    async def list_for_document(self, document_id: uuid.UUID) -> list[Chunk]:
        """The document's chunks in reading order."""
        ...
