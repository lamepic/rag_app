"""SqlChunkRepository and the parse-related document methods, against real Postgres."""

import uuid

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from rag.adapters.db import models
from rag.adapters.db.repositories import (
    SqlChunkRepository,
    SqlCollectionRepository,
    SqlDocumentRepository,
)
from rag.core.chunks import ChunkDraft
from rag.core.documents import Document, PaperMetadata


@pytest.fixture
async def document(db_session: AsyncSession) -> Document:
    collection = await SqlCollectionRepository(db_session).add(
        owner_id=uuid.uuid4(), name="thesis", description=None
    )
    document_id = uuid.uuid4()
    return await SqlDocumentRepository(db_session).add(
        id=document_id,
        collection_id=collection.id,
        owner_id=collection.owner_id,
        filename="paper.pdf",
        file_hash="a" * 64,
        size_bytes=1234,
        storage_key=f"{collection.owner_id}/{document_id}.pdf",
    )


def drafts(*contents: str) -> list[ChunkDraft]:
    return [
        ChunkDraft(
            ordinal=i,
            section="1 Intro",
            page_start=1,
            page_end=2,
            content=content,
            token_count=len(content.split()),
        )
        for i, content in enumerate(contents)
    ]


async def test_stored_chunks_come_back_in_order_with_owner_copied(
    db_session: AsyncSession, document: Document
) -> None:
    repo = SqlChunkRepository(db_session)
    await repo.replace_for_document(document, drafts("first chunk", "second chunk"))

    chunks = await repo.list_for_document(document.id)

    assert [c.content for c in chunks] == ["first chunk", "second chunk"]
    assert {(c.owner_id, c.collection_id) for c in chunks} == {
        (document.owner_id, document.collection_id)
    }


async def test_replacing_twice_leaves_one_set(db_session: AsyncSession, document: Document) -> None:
    repo = SqlChunkRepository(db_session)
    await repo.replace_for_document(document, drafts("old one", "old two", "old three"))
    await repo.replace_for_document(document, drafts("new one", "new two"))

    assert [c.content for c in await repo.list_for_document(document.id)] == ["new one", "new two"]


async def test_deleting_the_document_deletes_its_chunks(
    db_session: AsyncSession, document: Document
) -> None:
    repo = SqlChunkRepository(db_session)
    await repo.replace_for_document(document, drafts("a chunk"))

    await db_session.execute(delete(models.Document).where(models.Document.id == document.id))

    assert await repo.list_for_document(document.id) == []


async def test_record_parse_saves_the_metadata(
    db_session: AsyncSession, document: Document
) -> None:
    repo = SqlDocumentRepository(db_session)
    metadata = PaperMetadata(title="A Paper", doi=None, arxiv_id="1706.03762", year=2017)

    await repo.record_parse(document.id, metadata=metadata, page_count=15)
    db_session.expire_all()  # read back from the database, not the session's memory
    saved = await repo.get_for_processing(document.id)

    assert saved is not None
    assert (saved.title, saved.arxiv_id, saved.year, saved.page_count) == (
        "A Paper",
        "1706.03762",
        2017,
        15,
    )


async def test_get_for_processing_ignores_the_owner(
    db_session: AsyncSession, document: Document
) -> None:
    found = await SqlDocumentRepository(db_session).get_for_processing(document.id)
    assert found is not None and found.id == document.id
