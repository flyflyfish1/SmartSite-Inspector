from __future__ import annotations

import shutil
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

import sys

sys.path.insert(0, str(Path(__file__).parent))
import apply_reference_thesis_format as fmt  # noqa: E402


BASE = Path(r"D:\bishe")
DOC_DIR = BASE / "output" / "doc" / "thesis_final"
ASCII_DOCX = DOC_DIR / "thesis_final_printable_yangpengfei_supervisor_revised.docx"
TARGETS = [
    DOC_DIR / "毕业论文-最终打印版-杨鹏飞-导师修改版.docx",
    DOC_DIR / "毕业论文-最终打印版-杨鹏飞-含软件工程图.docx",
    DOC_DIR / "毕业论文-最终打印版-杨鹏飞-按同学格式.docx",
]


def border_element(name: str, value: str = "single", size: str = "8") -> OxmlElement:
    element = OxmlElement(f"w:{name}")
    element.set(qn("w:val"), value)
    if value != "nil":
        element.set(qn("w:sz"), size)
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")
    return element


def set_cell_borders(cell, borders: dict[str, tuple[str, str]]) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    old = tc_pr.find(qn("w:tcBorders"))
    if old is not None:
        tc_pr.remove(old)
    tc_borders = OxmlElement("w:tcBorders")
    for name in ("top", "left", "bottom", "right", "insideH", "insideV"):
        value, size = borders.get(name, ("nil", "0"))
        tc_borders.append(border_element(name, value, size))
    tc_pr.append(tc_borders)


def format_cell_text(cell, is_header: bool) -> None:
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for paragraph in cell.paragraphs:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.first_line_indent = Pt(0)
        paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        paragraph.paragraph_format.line_spacing = Pt(18)
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        fmt.set_paragraph_font(paragraph, "宋体", "Times New Roman", 10.5, False)
        for run in paragraph.runs:
            run.bold = False


def format_three_line_table(table) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    row_count = len(table.rows)
    if row_count == 0:
        return

    for r_idx, row in enumerate(table.rows):
        for cell in row.cells:
            borders: dict[str, tuple[str, str]] = {}
            if r_idx == 0:
                borders["top"] = ("single", "12")
                borders["bottom"] = ("single", "8")
            if r_idx == row_count - 1:
                borders["bottom"] = ("single", "12")
            set_cell_borders(cell, borders)
            format_cell_text(cell, is_header=(r_idx == 0))


def main() -> None:
    doc = Document(ASCII_DOCX)
    for table in doc.tables:
        format_three_line_table(table)
    fmt.disable_fields_update_on_open(doc)
    doc.save(ASCII_DOCX)
    for target in TARGETS:
        shutil.copy2(ASCII_DOCX, target)

    print("tables_formatted", len(doc.tables))
    print("docx", ASCII_DOCX)


if __name__ == "__main__":
    main()
