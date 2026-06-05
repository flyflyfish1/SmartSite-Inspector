from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph


DOCX_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.docx")

TABLE_TITLES = [
    "表1-1 主要研究内容与对应实现",
    "表3-3 非功能性需求与设计落实",
    "表3-1 系统功能模块说明",
    "表3-2 告警记录表主要字段设计",
    "表5-1 系统实验环境配置",
    "表5-5 检测模型评价指标说明",
    "表5-2 安全防护检测模型实验结果",
    "表5-3 烟火检测模型实验结果",
    "表5-4 系统功能测试结果",
]


def iter_block_items(doc: Document):
    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)


def insert_paragraph_before_table(table: Table, text: str) -> Paragraph:
    p = OxmlElement("w:p")
    table._tbl.addprevious(p)
    paragraph = Paragraph(p, table._parent)
    run = paragraph.add_run(text)
    run.bold = False
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return paragraph


def nearest_previous_paragraph(blocks: list, table_position: int) -> Paragraph | None:
    for item in reversed(blocks[:table_position]):
        if isinstance(item, Paragraph) and item.text.strip():
            return item
    return None


def ensure_table_titles(doc: Document) -> None:
    blocks = list(iter_block_items(doc))
    table_index = 0
    for position, item in enumerate(blocks):
        if not isinstance(item, Table):
            continue
        title = TABLE_TITLES[table_index]
        prev = nearest_previous_paragraph(blocks, position)
        if prev is not None and prev.text.strip().startswith("表"):
            if prev.text.strip() != title:
                prev.text = title
            prev.alignment = WD_ALIGN_PARAGRAPH.CENTER
        else:
            insert_paragraph_before_table(item, title)
        table_index += 1


def remove_duplicate_table_titles(doc: Document) -> None:
    seen: set[str] = set()
    for paragraph in list(doc.paragraphs):
        text = paragraph.text.strip()
        if not text.startswith("表"):
            continue
        if text in seen:
            paragraph._element.getparent().remove(paragraph._element)
        else:
            seen.add(text)


def set_cell_border(cell, **kwargs) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_borders = tc_pr.first_child_found_in("w:tcBorders")
    if tc_borders is None:
        tc_borders = OxmlElement("w:tcBorders")
        tc_pr.append(tc_borders)

    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        edge_data = kwargs.get(edge)
        tag = "w:{}".format(edge)
        element = tc_borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            tc_borders.append(element)
        if edge_data:
            for key, value in edge_data.items():
                element.set(qn(f"w:{key}"), str(value))
        else:
            element.set(qn("w:val"), "nil")


def format_three_line_table(table: Table) -> None:
    if not table.rows:
        return
    thin = {"val": "single", "sz": "8", "space": "0", "color": "000000"}
    thick = {"val": "single", "sz": "12", "space": "0", "color": "000000"}

    for row in table.rows:
        for cell in row.cells:
            set_cell_border(cell)

    for cell in table.rows[0].cells:
        set_cell_border(cell, top=thick, bottom=thin)

    for cell in table.rows[-1].cells:
        set_cell_border(cell, bottom=thick)

    table.alignment = WD_ALIGN_PARAGRAPH.CENTER


def main() -> None:
    doc = Document(DOCX_PATH)
    ensure_table_titles(doc)
    remove_duplicate_table_titles(doc)
    for table in doc.tables:
        format_three_line_table(table)
    doc.save(DOCX_PATH)


if __name__ == "__main__":
    main()
