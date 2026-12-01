"""to_parsed_document: Docling's output turned into ours, without running any models.

The DoclingDocument is built by hand, the way Docling would build it for a short paper.
"""

from docling_core.types.doc import (
    BoundingBox,
    ContentLayer,
    DocItemLabel,
    DoclingDocument,
    ProvenanceItem,
    Size,
    TableCell,
    TableData,
)

from rag.adapters.parsing.docling import to_parsed_document
from rag.core.parsing import Block, BlockKind, Section


def on(page: int) -> ProvenanceItem:
    return ProvenanceItem(page_no=page, bbox=BoundingBox(l=0, t=0, r=1, b=1), charspan=(0, 0))


def table_data(rows: list[list[str]]) -> TableData:
    cells = [
        TableCell(
            text=text,
            start_row_offset_idx=r,
            end_row_offset_idx=r + 1,
            start_col_offset_idx=c,
            end_col_offset_idx=c + 1,
            column_header=r == 0,
        )
        for r, row in enumerate(rows)
        for c, text in enumerate(row)
    ]
    return TableData(num_rows=len(rows), num_cols=len(rows[0]), table_cells=cells)


def short_paper() -> DoclingDocument:
    doc = DoclingDocument(name="paper")
    for page in (1, 2):
        doc.add_page(page_no=page, size=Size(width=612, height=792))
    doc.add_text(
        DocItemLabel.PAGE_HEADER,
        "arXiv:2401.01234v2 [cs.CL] 3 Jan 2024",
        prov=on(1),
        content_layer=ContentLayer.FURNITURE,
    )
    doc.add_heading("A Great Paper", prov=on(1))
    doc.add_text(DocItemLabel.TEXT, "Ada Lovelace", prov=on(1))
    doc.add_heading("Abstract", prov=on(1))
    doc.add_text(DocItemLabel.TEXT, "  We did things.  ", prov=on(1))
    doc.add_text(DocItemLabel.FORMULA, "", prov=on(1))  # no formula enrichment: empty
    doc.add_picture(prov=on(2))
    doc.add_heading("1 Results", prov=on(2))
    table = doc.add_table(data=table_data([["Model", "Score"], ["Ours", "91.3"]]), prov=on(2))
    caption = doc.add_text(DocItemLabel.CAPTION, "Table 1: Scores.", prov=on(2), parent=table)
    table.captions.append(caption.get_ref())
    doc.add_text(DocItemLabel.TEXT, "Ours wins.", prov=on(2))
    return doc


def test_headings_start_sections_and_blocks_keep_their_page() -> None:
    parsed = to_parsed_document(short_paper())

    assert parsed.page_count == 2
    assert parsed.sections == (
        Section(heading="A Great Paper", blocks=(Block(text="Ada Lovelace", page=1),)),
        Section(heading="Abstract", blocks=(Block(text="We did things.", page=1),)),
        Section(
            heading="1 Results",
            blocks=(
                Block(
                    text="Table 1: Scores.\n\n| Model | Score |\n|---|---|\n| Ours | 91.3 |",
                    page=2,
                    kind=BlockKind.TABLE,
                ),
                Block(text="Ours wins.", page=2),
            ),
        ),
    )


def test_first_heading_on_page_one_is_the_title() -> None:
    assert to_parsed_document(short_paper()).title == "A Great Paper"


def test_abstract_is_never_taken_as_the_title() -> None:
    doc = DoclingDocument(name="no-title")
    doc.add_page(page_no=1, size=Size(width=612, height=792))
    doc.add_heading("Abstract", prov=on(1))
    doc.add_text(DocItemLabel.TEXT, "We did things.", prov=on(1))

    assert to_parsed_document(doc).title is None


def test_page_headers_reach_metadata_but_not_sections() -> None:
    parsed = to_parsed_document(short_paper())

    assert "arXiv:2401.01234v2" in parsed.first_page_text
    assert all("arXiv" not in b.text for s in parsed.sections for b in s.blocks)


def test_padded_table_cells_are_compacted() -> None:
    doc = DoclingDocument(name="table")
    doc.add_page(page_no=1, size=Size(width=612, height=792))
    doc.add_heading("Results", prov=on(1))
    doc.add_table(data=table_data([["A long column header", "B"], ["1", "2"]]), prov=on(1))

    table = to_parsed_document(doc).sections[0].blocks[0].text
    assert "  " not in table
    assert "----" not in table
