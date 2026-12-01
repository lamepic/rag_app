"""TiktokenTokenizer. The first run downloads the encoding (about 1.7 MB) and caches it."""

from rag.adapters.tokenizer import TiktokenTokenizer
from rag.core.parsing import Block, ParsedDocument, Section
from rag.ingestion.chunking import Chunker


def test_round_trip() -> None:
    tokenizer = TiktokenTokenizer()
    text = "Attention is all you need: 91.3 F1 on WSJ."
    tokens = tokenizer.encode(text)

    assert 0 < len(tokens) < len(text)  # a token is usually part of a word, not a letter
    assert tokenizer.decode(tokens) == text


def test_special_token_text_is_just_text() -> None:
    # A paper about LLMs can contain "<|endoftext|>"; tiktoken raises on it by default.
    assert TiktokenTokenizer().encode("<|endoftext|>")


def test_real_chunks_stay_under_the_limit() -> None:
    words = "The model attends to every position in the input sequence at once. "
    paragraphs = tuple(Block(text=words * (i + 5), page=1) for i in range(30))
    document = ParsedDocument(
        title=None,
        page_count=1,
        sections=(Section(heading="Method", blocks=paragraphs),),
        first_page_text="",
    )

    drafts = Chunker(TiktokenTokenizer(), max_tokens=128, overlap_tokens=16).chunk(document)

    assert len(drafts) > 10
    assert all(d.token_count <= 128 for d in drafts)
