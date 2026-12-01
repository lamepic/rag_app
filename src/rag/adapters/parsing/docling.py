"""Parser backed by Docling: layout-aware PDF parsing that runs locally.

Docling looks at each page the way a reader does (a layout model finds headings,
paragraphs, tables, figures and their reading order, even across two columns) and
returns a DoclingDocument. to_parsed_document() turns that into our own
ParsedDocument, so nothing outside this module ever sees a Docling type.
"""

import io
import re

from docling.datamodel.base_models import ConversionStatus, DocumentStream, InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption
from docling_core.types.doc import (
    ContentLayer,
    DocItem,
    DocItemLabel,
    DoclingDocument,
    TableItem,
    TextItem,
)

from rag.core.parsing import Block, BlockKind, ParsedDocument, ParseError, Section

HEADING_LABELS = frozenset({DocItemLabel.TITLE, DocItemLabel.SECTION_HEADER})
NOT_A_TITLE = frozenset({"abstract", "introduction", "contents"})
# Docling pads table cells to line up in a monospace font. The padding is tokens we'd
# pay to embed and that carry no meaning: "|  91.3   |" and "| 91.3 |" read the same.
RUNS_OF_SPACES = re.compile(r" {2,}")
RUNS_OF_DASHES = re.compile(r"-{3,}")


class DoclingParser:
    def __init__(self) -> None:
        options = PdfPipelineOptions(
            do_ocr=False,  # papers are born-digital: the text is already in the PDF
            do_table_structure=True,  # rows and columns, not a jumble of cell text
        )
        # Building the converter loads the layout models: slow, so do it once and reuse.
        self._converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
        )

    def parse(self, data: bytes, *, filename: str) -> ParsedDocument:
        source = DocumentStream(name=filename, stream=io.BytesIO(data))
        try:
            result = self._converter.convert(source, raises_on_error=False)
        except Exception as exc:  # Docling raises several types; callers need just one
            raise ParseError(f"could not parse {filename!r}: {exc}") from exc
        if result.status not in (ConversionStatus.SUCCESS, ConversionStatus.PARTIAL_SUCCESS):
            raise ParseError(f"could not parse {filename!r}: {result.status}")
        return to_parsed_document(result.document)


def to_parsed_document(doc: DoclingDocument) -> ParsedDocument:
    """Walk the document in reading order, starting a new section at every heading."""
    sections: list[Section] = []
    heading: str | None = None
    blocks: list[Block] = []
    title: str | None = None
    table_captions: set[str] = set()  # already inside their table's Markdown

    for item, _level in doc.iterate_items():  # body only: no page headers or footers
        if not isinstance(item, DocItem) or not item.prov or item.self_ref in table_captions:
            continue
        page = item.prov[0].page_no

        if isinstance(item, TableItem):
            table_captions.update(ref.cref for ref in item.captions)
            text, kind = _compact_table(item.export_to_markdown(doc=doc)), BlockKind.TABLE
        elif isinstance(item, TextItem):  # paragraphs, headings, list items, captions...
            text, kind = item.text, BlockKind.TEXT
        else:  # pictures: nothing to read until multimodal ingestion (S2)
            continue

        text = text.strip()
        if not text:  # formulas come back empty unless formula enrichment is on
            continue

        if item.label in HEADING_LABELS:
            if blocks:
                sections.append(Section(heading=heading, blocks=tuple(blocks)))
            heading, blocks = text, []
            if title is None and _could_be_title(item.label, page, text):
                title = text
            continue

        blocks.append(Block(text=text, page=page, kind=kind))

    if blocks:
        sections.append(Section(heading=heading, blocks=tuple(blocks)))

    return ParsedDocument(
        title=title,
        page_count=len(doc.pages),
        sections=tuple(sections),
        first_page_text=_page_text(doc, page_no=1),
    )


def _could_be_title(label: DocItemLabel, page: int, text: str) -> bool:
    # Docling often labels a paper's title as an ordinary section header, so the first
    # heading on page 1 is the best guess, unless it's obviously a section name.
    if label is DocItemLabel.TITLE:
        return True
    return page == 1 and text.lower() not in NOT_A_TITLE


def _compact_table(markdown: str) -> str:
    return "\n".join(
        RUNS_OF_DASHES.sub("---", RUNS_OF_SPACES.sub(" ", line)) for line in markdown.splitlines()
    )


def _page_text(doc: DoclingDocument, *, page_no: int) -> str:
    items = doc.iterate_items(
        page_no=page_no, included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}
    )
    return "\n".join(item.text for item, _level in items if isinstance(item, TextItem))
