"""Turn one stored PDF into chunks: fetch, parse, extract metadata, chunk, save.

Safe to run again on the same document: chunks are replaced, not added, and
everything is saved in one commit at the end.
"""

import functools
import uuid
from dataclasses import dataclass

import anyio.to_thread

from rag.core.documents import DocumentNotFoundError
from rag.core.parsing import Parser
from rag.core.storage import BlobStore
from rag.core.uow import UnitOfWork
from rag.ingestion.chunking import Chunker
from rag.ingestion.metadata import extract_metadata


@dataclass(frozen=True, slots=True)
class IngestResult:
    document_id: uuid.UUID
    title: str | None
    page_count: int
    chunk_count: int


async def ingest_document(
    document_id: uuid.UUID,
    *,
    uow: UnitOfWork,
    blobs: BlobStore,
    parser: Parser,
    chunker: Chunker,
) -> IngestResult:
    document = await uow.documents.get_for_processing(document_id)
    if document is None:
        raise DocumentNotFoundError(document_id)

    data = await blobs.get(document.storage_key)
    # Parsing takes seconds of CPU: run it in a thread so the event loop stays free.
    parse = functools.partial(parser.parse, data, filename=document.filename)
    parsed = await anyio.to_thread.run_sync(parse)
    metadata = extract_metadata(parsed)
    drafts = chunker.chunk(parsed)

    await uow.documents.record_parse(document.id, metadata=metadata, page_count=parsed.page_count)
    await uow.chunks.replace_for_document(document, drafts)
    await uow.commit()
    return IngestResult(
        document_id=document.id,
        title=metadata.title,
        page_count=parsed.page_count,
        chunk_count=len(drafts),
    )
