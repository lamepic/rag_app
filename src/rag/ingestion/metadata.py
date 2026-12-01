"""Read bibliographic details off a parsed paper: title, DOI, arXiv id, year.

Only what's printed on the paper and can be matched reliably. Authors and venue
need a parser built for paper headers (GROBID, with the reference graph in M16);
guessing them from free text would store wrong data, which is worse than none.
"""

import re

from rag.core.documents import PaperMetadata
from rag.core.parsing import ParsedDocument

# New-style arXiv ids since April 2007: YYMM.NNNN or YYMM.NNNNN, optional version.
ARXIV_ID = re.compile(r"arXiv:\s*(\d{2})(\d{2})\.(\d{4,5})(?:v\d+)?", re.IGNORECASE)
# DOIs: "10.", a registrant code, "/", then anything up to whitespace.
DOI = re.compile(r"\b(10\.\d{4,9}/\S+)", re.IGNORECASE)
TRAILING_PUNCTUATION = ".,;:)]}'\""


def extract_metadata(document: ParsedDocument) -> PaperMetadata:
    text = document.first_page_text
    arxiv_id, year = _arxiv(text)
    return PaperMetadata(title=document.title, doi=_doi(text), arxiv_id=arxiv_id, year=year)


def _arxiv(text: str) -> tuple[str | None, int | None]:
    match = ARXIV_ID.search(text)
    if match is None:
        return None, None
    yy, mm, number = match.groups()
    # The id starts with the year and month it was first submitted: 1706 is June 2017.
    return f"{yy}{mm}.{number}", 2000 + int(yy)


def _doi(text: str) -> str | None:
    match = DOI.search(text)
    if match is None:
        return None
    # A DOI at the end of a sentence picks up the full stop; DOIs are case-insensitive,
    # so store them lower-case to make "same DOI" a plain string comparison.
    return match.group(1).rstrip(TRAILING_PUNCTUATION).lower()
