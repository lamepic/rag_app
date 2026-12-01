"""Run ingestion for one document from the command line.

    uv run python -m rag.ingestion.cli <document-id>

Until the background worker exists (M4), this is how an uploaded paper gets parsed
and chunked. It builds the same adapters the app uses, runs the pipeline once and
prints what it produced.
"""

import argparse
import asyncio
import uuid

from rag.adapters.db.session import create_engine, create_sessionmaker
from rag.adapters.db.uow import SqlUnitOfWork
from rag.adapters.parsing.docling import DoclingParser
from rag.adapters.storage.s3 import S3BlobStore, create_s3_client
from rag.adapters.tokenizer import TiktokenTokenizer
from rag.config import get_settings
from rag.ingestion.chunking import Chunker
from rag.ingestion.pipeline import ingest_document


async def run(document_id: uuid.UUID, *, show: int) -> None:
    settings = get_settings()
    engine = create_engine(settings)
    sessionmaker = create_sessionmaker(engine)
    blobs = S3BlobStore(create_s3_client(settings), settings.storage_bucket)
    chunker = Chunker(
        TiktokenTokenizer(settings.tokenizer_encoding),
        max_tokens=settings.chunk_max_tokens,
        overlap_tokens=settings.chunk_overlap_tokens,
    )
    try:
        async with sessionmaker() as session:
            uow = SqlUnitOfWork(session)
            result = await ingest_document(
                document_id, uow=uow, blobs=blobs, parser=DoclingParser(), chunker=chunker
            )
            chunks = await uow.chunks.list_for_document(document_id)
    finally:
        await engine.dispose()

    print(f"title:  {result.title}")
    print(f"pages:  {result.page_count}")
    print(f"chunks: {result.chunk_count}")
    for chunk in chunks[:show]:
        pages = f"p{chunk.page_start}" + (
            f"-{chunk.page_end}" if chunk.page_end != chunk.page_start else ""
        )
        print(f"\n--- #{chunk.ordinal} {chunk.section!r} {pages}, {chunk.token_count} tokens")
        print(chunk.content[:300] + ("..." if len(chunk.content) > 300 else ""))


def main() -> None:
    parser = argparse.ArgumentParser(description="Parse and chunk one uploaded document.")
    parser.add_argument("document_id", type=uuid.UUID)
    parser.add_argument("--show", type=int, default=3, help="chunks to print (default 3)")
    args = parser.parse_args()
    asyncio.run(run(args.document_id, show=args.show))


if __name__ == "__main__":
    main()
