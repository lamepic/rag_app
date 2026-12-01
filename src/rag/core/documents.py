"""Documents: uploaded papers and where each one is in the ingestion pipeline."""

import enum
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class DocumentStatus(enum.StrEnum):
    QUEUED = "queued"  # stored, waiting for the worker (M4)
    PROCESSING = "processing"
    INDEXED = "indexed"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class PaperMetadata:
    """What we could read off the paper itself. Anything not found is None."""

    title: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    year: int | None = None


@dataclass(frozen=True, slots=True)
class Document:
    id: uuid.UUID
    collection_id: uuid.UUID
    owner_id: uuid.UUID
    filename: str
    file_hash: str  # SHA-256 of the bytes, hex
    size_bytes: int
    storage_key: str
    status: DocumentStatus
    created_at: datetime
    updated_at: datetime
    title: str | None = None
    doi: str | None = None
    arxiv_id: str | None = None
    year: int | None = None
    page_count: int | None = None


class DuplicateDocumentError(Exception):
    """The same file is already in this collection. Maps to 409."""

    def __init__(self, existing_id: uuid.UUID | None) -> None:
        super().__init__(f"duplicate of {existing_id}")
        self.existing_id = existing_id


class DocumentNotFoundError(Exception):
    """No document with this id. Maps to 404 in the API."""


class DocumentRepository(Protocol):
    async def add(
        self,
        *,
        id: uuid.UUID,
        collection_id: uuid.UUID,
        owner_id: uuid.UUID,
        filename: str,
        file_hash: str,
        size_bytes: int,
        storage_key: str,
    ) -> Document:
        """Create a queued document. Raises DuplicateDocumentError (existing_id unknown)."""
        ...

    async def get(self, document_id: uuid.UUID, *, owner_id: uuid.UUID) -> Document | None:
        """The document, or None if it doesn't exist or isn't this owner's."""
        ...

    async def get_by_hash(self, collection_id: uuid.UUID, file_hash: str) -> Document | None: ...

    async def list_for_collection(
        self, collection_id: uuid.UUID, *, owner_id: uuid.UUID
    ) -> list[Document]:
        """The collection's documents, newest first."""
        ...

    async def get_for_processing(self, document_id: uuid.UUID) -> Document | None:
        """The document whoever owns it. For background work only, never for a request."""
        ...

    async def record_parse(
        self, document_id: uuid.UUID, *, metadata: PaperMetadata, page_count: int
    ) -> None:
        """Save what parsing found out about the paper."""
        ...
