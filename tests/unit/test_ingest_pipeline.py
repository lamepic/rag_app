"""ingest_document: from a stored file to saved chunks and metadata."""

import io
import uuid

import pytest

from rag.core.documents import Document, DocumentNotFoundError
from rag.core.parsing import Block, ParsedDocument, ParseError, Section
from rag.ingestion.chunking import Chunker
from rag.ingestion.pipeline import ingest_document
from rag.ingestion.upload import upload_document
from tests.fakes import FakeParser, InMemoryBlobStore, InMemoryUnitOfWork, WordTokenizer

PDF = b"%PDF-1.7\n" + b"x" * 100
PARSED = ParsedDocument(
    title="A Great Paper",
    page_count=3,
    sections=(
        Section(heading="Abstract", blocks=(Block(text="We did things.", page=1),)),
        Section(heading="1 Results", blocks=(Block(text="Ours wins. By a lot.", page=2),)),
    ),
    first_page_text="arXiv:2401.01234v2 [cs.CL]",
)


@pytest.fixture
def uow() -> InMemoryUnitOfWork:
    return InMemoryUnitOfWork()


@pytest.fixture
def blobs() -> InMemoryBlobStore:
    return InMemoryBlobStore()


@pytest.fixture
def chunker() -> Chunker:
    return Chunker(WordTokenizer(), max_tokens=50, overlap_tokens=5)


@pytest.fixture
async def document(uow: InMemoryUnitOfWork, blobs: InMemoryBlobStore) -> Document:
    """A document uploaded the normal way, so the file really is in the blob store."""
    collection = await uow.collections.add(owner_id=uuid.uuid4(), name="thesis", description=None)
    return await upload_document(
        uow=uow,
        blobs=blobs,
        owner_id=collection.owner_id,
        collection_id=collection.id,
        filename="paper.pdf",
        file=io.BytesIO(PDF),
        max_bytes=10_000,
    )


async def test_saves_metadata_and_chunks_in_one_commit(
    uow: InMemoryUnitOfWork, blobs: InMemoryBlobStore, chunker: Chunker, document: Document
) -> None:
    parser = FakeParser(PARSED)
    commits_before = uow.commits

    result = await ingest_document(
        document.id, uow=uow, blobs=blobs, parser=parser, chunker=chunker
    )

    assert parser.calls == [(PDF, "paper.pdf")]  # parsed the stored bytes
    assert (result.title, result.page_count, result.chunk_count) == ("A Great Paper", 3, 2)
    saved = await uow.documents.get(document.id, owner_id=document.owner_id)
    assert saved is not None
    assert (saved.title, saved.arxiv_id, saved.year, saved.page_count) == (
        "A Great Paper",
        "2401.01234",
        2024,
        3,
    )
    chunks = await uow.chunks.list_for_document(document.id)
    assert [(c.section, c.page_start, c.content) for c in chunks] == [
        ("Abstract", 1, "We did things."),
        ("1 Results", 2, "Ours wins. By a lot."),
    ]
    assert all(c.owner_id == document.owner_id for c in chunks)  # copied for search
    assert uow.commits == commits_before + 1


async def test_running_twice_replaces_the_chunks(
    uow: InMemoryUnitOfWork, blobs: InMemoryBlobStore, chunker: Chunker, document: Document
) -> None:
    for _ in range(2):
        await ingest_document(
            document.id, uow=uow, blobs=blobs, parser=FakeParser(PARSED), chunker=chunker
        )

    assert len(await uow.chunks.list_for_document(document.id)) == 2


async def test_unknown_document_is_not_found(
    uow: InMemoryUnitOfWork, blobs: InMemoryBlobStore, chunker: Chunker
) -> None:
    with pytest.raises(DocumentNotFoundError):
        await ingest_document(
            uuid.uuid4(), uow=uow, blobs=blobs, parser=FakeParser(PARSED), chunker=chunker
        )


async def test_parse_failure_saves_nothing(
    uow: InMemoryUnitOfWork, blobs: InMemoryBlobStore, chunker: Chunker, document: Document
) -> None:
    commits_before = uow.commits

    with pytest.raises(ParseError):
        await ingest_document(
            document.id, uow=uow, blobs=blobs, parser=FakeParser(None), chunker=chunker
        )

    assert await uow.chunks.list_for_document(document.id) == []
    assert uow.commits == commits_before
