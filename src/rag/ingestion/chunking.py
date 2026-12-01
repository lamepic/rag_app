"""Split a parsed paper into overlapping chunks that never cross a section boundary.

How it works, per section:
  1. Cut every block into pieces: sentences for text, rows for tables. A piece longer
     than max_tokens is sliced into max_tokens-sized parts.
  2. Pack pieces into a chunk until the next one would go over max_tokens.
  3. Start the next chunk with the last few pieces of the previous one (up to
     overlap_tokens), so a thought cut at a boundary is still whole in one chunk.

Chunks only ever break between pieces, so they never end mid-sentence, unless a single
sentence is longer than a whole chunk.
"""

import itertools
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from rag.core.chunks import ChunkDraft
from rag.core.parsing import BlockKind, ParsedDocument, Section
from rag.core.tokens import Tokenizer

# A sentence ends at . ! or ? followed by whitespace. "e.g. this" and "Fig. 3" split
# too early, which is harmless: an extra split only adds a place a chunk *may* break.
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
# The reference list is citations, not content: chunking it would make every search
# match bibliography entries. Kept out here; the reference graph (R5) parses it.
REFERENCE_HEADINGS = re.compile(r"^(\d+(\.\d+)*\.?\s+)?(references|bibliography)$", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class _Piece:
    text: str
    page: int
    block: int  # which block of the section it came from
    joiner: str  # how it joins the previous piece of the same block


class Chunker:
    def __init__(
        self, tokenizer: Tokenizer, *, max_tokens: int = 512, overlap_tokens: int = 64
    ) -> None:
        if max_tokens < 1:
            raise ValueError("max_tokens must be at least 1")
        if not 0 <= overlap_tokens < max_tokens:
            raise ValueError("overlap_tokens must be at least 0 and less than max_tokens")
        self._tokenizer = tokenizer
        self._max_tokens = max_tokens
        self._overlap_tokens = overlap_tokens

    def chunk(self, document: ParsedDocument) -> list[ChunkDraft]:
        drafts: list[ChunkDraft] = []
        for section in document.sections:
            if section.heading and REFERENCE_HEADINGS.match(section.heading.strip()):
                continue
            for window in self._pack(self._pieces(section)):
                content = _join(window)
                drafts.append(
                    ChunkDraft(
                        ordinal=len(drafts),
                        section=section.heading,
                        page_start=min(piece.page for piece in window),
                        page_end=max(piece.page for piece in window),
                        content=content,
                        token_count=self._count(content),
                    )
                )
        return drafts

    def _pieces(self, section: Section) -> Iterator[_Piece]:
        for index, block in enumerate(section.blocks):
            if block.kind is BlockKind.TABLE:
                parts, joiner = block.text.splitlines(), "\n"
            else:
                parts, joiner = SENTENCE_END.split(block.text), " "
            for part in parts:
                text = part.strip()
                if text:
                    yield from self._fit(text, page=block.page, block=index, joiner=joiner)

    def _fit(self, text: str, *, page: int, block: int, joiner: str) -> Iterator[_Piece]:
        """The text as one piece, or as max_tokens-sized slices if it's too long for a chunk."""
        tokens = self._tokenizer.encode(text)
        if len(tokens) <= self._max_tokens:
            yield _Piece(text, page, block, joiner)
            return
        for start in range(0, len(tokens), self._max_tokens):
            part = self._tokenizer.decode(tokens[start : start + self._max_tokens]).strip()
            if part:
                yield _Piece(part, page, block, joiner)

    def _pack(self, pieces: Iterable[_Piece]) -> Iterator[list[_Piece]]:
        window: list[_Piece] = []
        for piece in pieces:
            if window and self._count(_join([*window, piece])) > self._max_tokens:
                yield window
                window = self._overlap(window)
                if window and self._count(_join([*window, piece])) > self._max_tokens:
                    window = []  # the overlap plus this piece won't fit: start clean
            window.append(piece)
        if window:
            yield window

    def _overlap(self, window: list[_Piece]) -> list[_Piece]:
        """The last whole pieces of a chunk that fit in overlap_tokens."""
        tail: list[_Piece] = []
        for piece in reversed(window):
            if self._count(_join([piece, *tail])) > self._overlap_tokens:
                break
            tail.insert(0, piece)
        return tail

    def _count(self, text: str) -> int:
        return len(self._tokenizer.encode(text))


def _join(pieces: list[_Piece]) -> str:
    """Pieces of one block join with their joiner; different blocks with a blank line."""
    parts = [pieces[0].text]
    for previous, piece in itertools.pairwise(pieces):
        parts.append(piece.joiner if piece.block == previous.block else "\n\n")
        parts.append(piece.text)
    return "".join(parts)
