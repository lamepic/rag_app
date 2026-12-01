"""extract_metadata: what can be read reliably off page 1."""

import pytest

from rag.core.documents import PaperMetadata
from rag.core.parsing import ParsedDocument
from rag.ingestion.metadata import extract_metadata


def first_page(text: str, title: str | None = "A Paper") -> ParsedDocument:
    return ParsedDocument(title=title, page_count=1, sections=(), first_page_text=text)


def test_arxiv_stamp_gives_id_and_year() -> None:
    metadata = extract_metadata(first_page("arXiv:1706.03762v7 [cs.CL] 2 Aug 2023"))

    # The id without its version; the year it was first submitted, not the stamp's date.
    assert metadata == PaperMetadata(title="A Paper", arxiv_id="1706.03762", year=2017)


def test_five_digit_arxiv_numbers() -> None:
    assert extract_metadata(first_page("arXiv: 2401.12345")).arxiv_id == "2401.12345"


@pytest.mark.parametrize(
    ("text", "doi"),
    [
        pytest.param(
            "https://doi.org/10.1145/3292500.3330701", "10.1145/3292500.3330701", id="url"
        ),
        pytest.param("DOI: 10.1038/S41586-021-03819-2.", "10.1038/s41586-021-03819-2", id="end"),
        pytest.param("(doi:10.1000/xyz123)", "10.1000/xyz123", id="brackets"),
    ],
)
def test_doi_is_found_and_normalised(text: str, doi: str) -> None:
    assert extract_metadata(first_page(text)).doi == doi


def test_nothing_found_is_none_not_a_guess() -> None:
    metadata = extract_metadata(first_page("Published in 2019. Call 1-800-555-0100.", title=None))

    assert metadata == PaperMetadata()
