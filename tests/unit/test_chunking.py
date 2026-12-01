"""Chunker: sizes, boundaries and overlap.

WordTokenizer counts one token per word, so "Sentence 3 ends." is 3 tokens and the
expected chunks can be worked out by hand.
"""

import pytest

from rag.core.parsing import Block, BlockKind, ParsedDocument, Section
from rag.ingestion.chunking import Chunker
from tests.fakes import WordTokenizer


def sentence(i: int) -> str:
    return f"Sentence {i} ends."  # 3 tokens


def paragraph(*numbers: int) -> str:
    return " ".join(sentence(i) for i in numbers)


def section(heading: str | None, *texts: str, page: int = 1) -> Section:
    return Section(heading=heading, blocks=tuple(Block(text=t, page=page) for t in texts))


def document(*sections: Section) -> ParsedDocument:
    return ParsedDocument(title=None, page_count=10, sections=sections, first_page_text="")


def chunker(max_tokens: int = 10, overlap_tokens: int = 3) -> Chunker:
    return Chunker(WordTokenizer(), max_tokens=max_tokens, overlap_tokens=overlap_tokens)


# --- size -------------------------------------------------------------------------------


def test_short_section_is_one_chunk() -> None:
    drafts = chunker().chunk(document(section("Intro", paragraph(0, 1))))

    assert len(drafts) == 1
    assert drafts[0].content == "Sentence 0 ends. Sentence 1 ends."
    assert drafts[0].token_count == 6


def test_chunks_never_exceed_max_tokens() -> None:
    drafts = chunker(max_tokens=10).chunk(document(section("Intro", paragraph(*range(20)))))

    assert len(drafts) > 1
    assert all(d.token_count <= 10 for d in drafts)


def test_chunks_break_between_sentences() -> None:
    drafts = chunker(max_tokens=10, overlap_tokens=0).chunk(
        document(section("Intro", paragraph(*range(6))))
    )

    # 3 sentences (9 tokens) fit; a 4th would make 12.
    assert [d.content for d in drafts] == [paragraph(0, 1, 2), paragraph(3, 4, 5)]


def test_sentence_longer_than_a_chunk_is_sliced() -> None:
    long_sentence = " ".join(f"w{i}" for i in range(25)) + "."
    drafts = chunker(max_tokens=10, overlap_tokens=0).chunk(
        document(section("Intro", long_sentence))
    )

    assert [d.token_count for d in drafts] == [10, 10, 5]
    assert " ".join(d.content for d in drafts) == long_sentence  # nothing lost


# --- overlap ----------------------------------------------------------------------------


def test_next_chunk_repeats_the_last_sentence() -> None:
    drafts = chunker(max_tokens=10, overlap_tokens=3).chunk(
        document(section("Intro", paragraph(*range(6))))
    )

    assert drafts[0].content == paragraph(0, 1, 2)
    assert drafts[1].content.startswith(sentence(2))  # the 3-token overlap
    assert all(d.token_count <= 10 for d in drafts)


def test_overlap_only_takes_whole_sentences() -> None:
    # overlap_tokens=2 is less than one 3-token sentence, so nothing is repeated.
    drafts = chunker(max_tokens=10, overlap_tokens=2).chunk(
        document(section("Intro", paragraph(*range(6))))
    )

    assert [d.content for d in drafts] == [paragraph(0, 1, 2), paragraph(3, 4, 5)]


def test_zero_overlap_repeats_nothing() -> None:
    drafts = chunker(max_tokens=10, overlap_tokens=0).chunk(
        document(section("Intro", paragraph(*range(20))))
    )

    seen = [s for d in drafts for s in d.content.split(" Sentence")]
    assert len(seen) == len(set(seen)) == 20


# --- boundaries -------------------------------------------------------------------------


def test_chunks_never_cross_sections() -> None:
    drafts = chunker(max_tokens=100).chunk(
        document(section("1 Intro", paragraph(0, 1)), section("2 Method", paragraph(2, 3)))
    )

    assert [(d.section, d.content) for d in drafts] == [
        ("1 Intro", paragraph(0, 1)),
        ("2 Method", paragraph(2, 3)),  # no overlap carried over from "1 Intro"
    ]


def test_ordinals_run_through_the_whole_paper() -> None:
    drafts = chunker().chunk(
        document(section("1 Intro", paragraph(*range(6))), section("2 Method", paragraph(9)))
    )

    assert [d.ordinal for d in drafts] == list(range(len(drafts)))


@pytest.mark.parametrize("heading", ["References", "7 References", "REFERENCES", "Bibliography"])
def test_reference_list_is_not_chunked(heading: str) -> None:
    drafts = chunker().chunk(
        document(section("1 Intro", paragraph(0)), section(heading, "[1] A. Author. A paper."))
    )

    assert [d.section for d in drafts] == ["1 Intro"]


def test_a_section_about_references_is_still_chunked() -> None:
    drafts = chunker().chunk(document(section("Resolving references", paragraph(0))))
    assert len(drafts) == 1


def test_text_before_the_first_heading_has_no_section() -> None:
    drafts = chunker().chunk(document(section(None, paragraph(0))))
    assert drafts[0].section is None


def test_page_range_covers_every_block_in_the_chunk() -> None:
    blocks = (Block(text=sentence(0), page=2), Block(text=sentence(1), page=3))
    drafts = chunker().chunk(document(Section(heading="Intro", blocks=blocks)))

    assert (drafts[0].page_start, drafts[0].page_end) == (2, 3)


def test_blocks_are_separated_by_a_blank_line() -> None:
    drafts = chunker(max_tokens=100).chunk(
        document(section("Intro", paragraph(0, 1), paragraph(2)))
    )

    assert drafts[0].content == f"{paragraph(0, 1)}\n\n{sentence(2)}"


def test_tables_split_by_row_and_keep_their_lines() -> None:
    table = "| Model | Score |\n|---|---|\n| Ours | 91.3 |"
    blocks = (Block(text=table, page=1, kind=BlockKind.TABLE),)

    drafts = chunker(max_tokens=100).chunk(document(Section(heading="Results", blocks=blocks)))

    assert drafts[0].content == table


# --- edges ------------------------------------------------------------------------------


def test_empty_document_has_no_chunks() -> None:
    assert chunker().chunk(document()) == []


@pytest.mark.parametrize(
    ("max_tokens", "overlap_tokens"),
    [(0, 0), (10, 10), (10, 11), (10, -1)],
)
def test_invalid_sizes_are_rejected(max_tokens: int, overlap_tokens: int) -> None:
    with pytest.raises(ValueError):
        Chunker(WordTokenizer(), max_tokens=max_tokens, overlap_tokens=overlap_tokens)
