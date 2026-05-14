from __future__ import annotations

import copy
import re
import shutil
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION_START
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


BASE = Path(r"D:\bishe")
DOC_DIR = BASE / "output" / "doc" / "thesis_final"
SRC = DOC_DIR / "thesis_final_printable_yangpengfei_engineering_diagrams.docx"
OUT_ASCII = DOC_DIR / "thesis_final_printable_yangpengfei_reference_format.docx"
OUT_CN = DOC_DIR / "毕业论文-最终打印版-杨鹏飞-按同学格式.docx"
OUT_FINAL = DOC_DIR / "毕业论文-最终打印版-杨鹏飞-含软件工程图.docx"

HEADER_TEXT = "青岛理工大学毕业设计（论文）"
TEXT_WIDTH_CM = 14.66
TOC_PAGE_NUMBERS = {
    "第1章 绪论": "1",
    "1.1 研究背景": "1",
    "1.2 研究意义": "1",
    "1.3 国内外研究现状": "2",
    "1.4 论文结构安排": "2",
    "第2章 相关技术综述": "4",
    "2.1 YOLOv8目标检测算法": "4",
    "2.2 CBAM注意力机制与P2小目标检测头": "4",
    "2.3 ByteTrack与时序平滑技术": "4",
    "2.4 FastAPI与前后端交互技术": "5",
    "2.5 MySQL持久化与邮件通知技术": "5",
    "第3章 系统需求分析与总体设计": "6",
    "3.1 业务需求分析": "6",
    "3.2 功能模块设计": "6",
    "3.3 系统总体架构": "7",
    "3.4 数据流程设计": "8",
    "3.5 数据库设计": "9",
    "3.6 软件工程建模与系统扩展设计": "10",
    "3.7 软件工程设计论证补充": "26",
    "第4章 关键模块设计与实现": "33",
    "4.1 实时监控与视频处理模块": "33",
    "4.2 安全帽、工服违规检测与时序确认": "33",
    "4.3 电子围栏模块设计与实现": "34",
    "4.4 烟火双模式检测模块": "35",
    "4.5 告警管理与邮件推送模块": "35",
    "4.6 离线检测与模型切换模块": "36",
    "第5章 实验与测试分析": "38",
    "5.1 实验环境与数据来源": "38",
    "5.2 模型训练参数设置": "38",
    "5.3 安全防护检测模型结果分析": "39",
    "5.4 烟火检测模型结果分析": "40",
    "5.5 系统功能测试分析": "41",
    "5.6 存在的问题与改进方向": "42",
    "第6章 总结与展望": "43",
    "6.1 全文总结": "43",
    "6.2 未来展望": "43",
    "参考文献": "44",
    "致谢": "45",
}


CHAPTER_MAP = {
    "第一章": "第1章",
    "第二章": "第2章",
    "第三章": "第3章",
    "第四章": "第4章",
    "第五章": "第5章",
    "第六章": "第6章",
    "第七章": "第7章",
    "第八章": "第8章",
}


def ensure_rpr(element):
    rpr = element.rPr
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        element.insert(0, rpr)
    return rpr


def set_run_font(run, east_asia="宋体", ascii_font="Times New Roman", size=12, bold=False):
    run.font.name = ascii_font
    run.font.size = Pt(size)
    run.bold = bold
    run.font.color.rgb = RGBColor(0, 0, 0)
    rpr = ensure_rpr(run._element)
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)


def set_style_font(style, east_asia="宋体", ascii_font="Times New Roman", size=12, bold=False):
    style.font.name = ascii_font
    style.font.size = Pt(size)
    style.font.bold = bold
    style.font.color.rgb = RGBColor(0, 0, 0)
    rpr = style._element.rPr
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        style._element.append(rpr)
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)


def clear_paragraph(paragraph):
    for child in list(paragraph._p):
        if child.tag != qn("w:pPr"):
            paragraph._p.remove(child)


def add_page_field(paragraph, switch=""):
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    run._r.append(fld_begin)

    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" PAGE {switch}".rstrip()
    run._r.append(instr)

    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    run._r.append(fld_sep)

    text = OxmlElement("w:t")
    text.text = "1"
    run._r.append(text)

    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_end)
    set_run_font(run, east_asia="宋体", ascii_font="Times New Roman", size=9, bold=False)


def set_page_number_format(section, fmt="decimal", start=1):
    sect_pr = section._sectPr
    pg_num_type = sect_pr.find(qn("w:pgNumType"))
    if pg_num_type is None:
        pg_num_type = OxmlElement("w:pgNumType")
        sect_pr.append(pg_num_type)
    pg_num_type.set(qn("w:start"), str(start))
    pg_num_type.set(qn("w:fmt"), fmt)


def set_header_footer(section, page_switch=""):
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False

    header = section.header.paragraphs[0]
    clear_paragraph(header)
    header.alignment = WD_ALIGN_PARAGRAPH.CENTER
    header.paragraph_format.line_spacing = 1.0
    header.paragraph_format.space_before = Pt(0)
    header.paragraph_format.space_after = Pt(0)
    run = header.add_run(HEADER_TEXT)
    set_run_font(run, east_asia="宋体", ascii_font="Times New Roman", size=10.5, bold=False)

    ppr = header._p.get_or_add_pPr()
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        ppr.append(pbdr)
    bottom = pbdr.find(qn("w:bottom"))
    if bottom is None:
        bottom = OxmlElement("w:bottom")
        pbdr.append(bottom)
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), "auto")

    footer = section.footer.paragraphs[0]
    clear_paragraph(footer)
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.paragraph_format.line_spacing = 1.0
    footer.paragraph_format.space_before = Pt(0)
    footer.paragraph_format.space_after = Pt(0)
    add_page_field(footer, page_switch)


def clear_header_footer(section):
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False
    for paragraph in section.header.paragraphs:
        clear_paragraph(paragraph)
    for paragraph in section.footer.paragraphs:
        clear_paragraph(paragraph)


def heading_level(paragraph):
    style_name = paragraph.style.name if paragraph.style else ""
    m = re.match(r"Heading (\d+)", style_name)
    if m:
        return int(m.group(1))
    m = re.match(r"标题 (\d+)", style_name)
    if m:
        return int(m.group(1))
    return None


def normalize_chapter_text(text):
    for old, new in CHAPTER_MAP.items():
        if text.startswith(old):
            return text.replace(old, new, 1)
    return text


def set_paragraph_font(paragraph, east_asia="宋体", ascii_font="Times New Roman", size=12, bold=False):
    for run in paragraph.runs:
        set_run_font(run, east_asia=east_asia, ascii_font=ascii_font, size=size, bold=bold)


def set_body_format(paragraph, first_indent=True):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Pt(24) if first_indent else Pt(0)
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    fmt.line_spacing = Pt(23)
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    set_paragraph_font(paragraph, "宋体", "Times New Roman", 12, False)


def set_heading1_format(paragraph):
    text = normalize_chapter_text(paragraph.text.strip())
    if text != paragraph.text.strip():
        clear_paragraph(paragraph)
        paragraph.add_run(text)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Pt(0)
    fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
    fmt.space_before = Pt(18)
    fmt.space_after = Pt(30)
    fmt.page_break_before = True
    set_paragraph_font(paragraph, "黑体", "Times New Roman", 16, False)


def set_heading2_format(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Pt(0)
    fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
    fmt.space_before = Pt(18)
    fmt.space_after = Pt(12)
    set_paragraph_font(paragraph, "黑体", "Times New Roman", 14, False)


def set_heading3_format(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Pt(0)
    fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
    fmt.space_before = Pt(12)
    fmt.space_after = Pt(6)
    set_paragraph_font(paragraph, "黑体", "Times New Roman", 12, False)


def set_caption_format(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Pt(0)
    fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
    fmt.space_before = Pt(6)
    fmt.space_after = Pt(6)
    set_paragraph_font(paragraph, "宋体", "Times New Roman", 10.5, False)


def set_toc_format(paragraph, level):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Pt(0)
    fmt.left_indent = Pt(0 if level == 1 else 21 if level == 2 else 42)
    fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    fmt.line_spacing = Pt(23)
    fmt.space_before = Pt(0)
    fmt.space_after = Pt(0)
    fmt.tab_stops.clear_all()
    fmt.tab_stops.add_tab_stop(Cm(TEXT_WIDTH_CM), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
    set_paragraph_font(paragraph, "黑体" if level == 1 else "宋体", "Times New Roman", 12, False)


def apply_manual_toc_page_numbers(doc: Document):
    for paragraph in doc.paragraphs:
        style_name = paragraph.style.name if paragraph.style else ""
        if not style_name.lower().startswith("toc"):
            continue
        title = paragraph.text.strip().split("\t", 1)[0].strip()
        title = normalize_chapter_text(title)
        page = TOC_PAGE_NUMBERS.get(title)
        if page is None:
            continue
        m = re.search(r"(\d+)", style_name)
        level = int(m.group(1)) if m else 1
        clear_paragraph(paragraph)
        paragraph.add_run(f"{title}\t{page}")
        set_toc_format(paragraph, level)


def set_title_like(paragraph, text=None, east_asia="黑体", ascii_font="Times New Roman", size=16):
    if text is not None and paragraph.text.strip() != text:
        clear_paragraph(paragraph)
        paragraph.add_run(text)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fmt = paragraph.paragraph_format
    fmt.first_line_indent = Pt(0)
    fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
    fmt.space_before = Pt(24)
    fmt.space_after = Pt(36)
    set_paragraph_font(paragraph, east_asia, ascii_font, size, False)


def add_main_section_break(doc: Document):
    paragraphs = list(doc.paragraphs)
    first_chapter_idx = None
    for idx, paragraph in enumerate(paragraphs):
        text = paragraph.text.strip()
        if heading_level(paragraph) == 1 and (text.startswith("第一章") or text.startswith("第1章")):
            first_chapter_idx = idx
            break
    if first_chapter_idx is None or first_chapter_idx == 0:
        return False
    previous = paragraphs[first_chapter_idx - 1]
    ppr = previous._p.get_or_add_pPr()
    if ppr.sectPr is not None:
        return False
    body_sect_pr = doc._body._element.sectPr
    if body_sect_pr is None:
        return False
    ppr.append(copy.deepcopy(body_sect_pr))
    return True


def remove_generated_figure_table_catalogs(doc: Document):
    paragraphs = list(doc.paragraphs)
    start_idx = None
    end_idx = None
    for idx, paragraph in enumerate(paragraphs):
        if paragraph.text.strip() in {"插图目录", "表格目录"}:
            start_idx = idx
            break
    if start_idx is None:
        return 0
    for idx in range(start_idx + 1, len(paragraphs)):
        paragraph = paragraphs[idx]
        text = paragraph.text.strip()
        if heading_level(paragraph) == 1 and (text.startswith("第一章") or text.startswith("第1章")):
            end_idx = idx
            break
    if end_idx is None:
        return 0
    removed = 0
    for paragraph in paragraphs[start_idx:end_idx]:
        paragraph._element.getparent().remove(paragraph._element)
        removed += 1
    return removed


def compact_cover(doc: Document):
    paragraphs = list(doc.paragraphs)
    cover_break_idx = None
    for idx, paragraph in enumerate(paragraphs):
        if paragraph._p.pPr is not None and paragraph._p.pPr.sectPr is not None:
            cover_break_idx = idx
            break
    if cover_break_idx is None:
        return 0

    removed = 0
    for paragraph in list(doc.paragraphs[:cover_break_idx]):
        if not paragraph.text.strip():
            paragraph._element.getparent().remove(paragraph._element)
            removed += 1

    cover_paragraphs = []
    for paragraph in doc.paragraphs:
        cover_paragraphs.append(paragraph)
        if paragraph._p.pPr is not None and paragraph._p.pPr.sectPr is not None:
            break

    for paragraph in cover_paragraphs:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fmt = paragraph.paragraph_format
        fmt.first_line_indent = Pt(0)
        fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
        fmt.line_spacing = 1.0
        fmt.space_before = Pt(0)
        fmt.space_after = Pt(0)
        text = paragraph.text.strip()
        if text == "青岛理工大学":
            fmt.space_before = Pt(118)
            fmt.space_after = Pt(16)
            set_paragraph_font(paragraph, "黑体", "Times New Roman", 20, True)
        elif text == "本科毕业设计（论文）":
            fmt.space_after = Pt(58)
            set_paragraph_font(paragraph, "黑体", "Times New Roman", 24, True)
        elif "YOLOv8" in text and "车间安全" in text:
            fmt.space_after = Pt(145)
            set_paragraph_font(paragraph, "黑体", "Times New Roman", 20, True)
        elif text.startswith(("学", "专业", "学生", "指导")):
            fmt.space_after = Pt(14)
            set_paragraph_font(paragraph, "宋体", "Times New Roman", 14, False)
        elif text.startswith("二〇"):
            fmt.space_before = Pt(60)
            set_paragraph_font(paragraph, "宋体", "Times New Roman", 16, False)
    return removed


def configure_sections(doc: Document):
    for section in doc.sections:
        section.page_width = Cm(21)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.8)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(3.17)
        section.right_margin = Cm(3.17)
        section.header_distance = Cm(1.45)
        section.footer_distance = Cm(1.5)

    if len(doc.sections) >= 1:
        clear_header_footer(doc.sections[0])
    if len(doc.sections) >= 2:
        set_header_footer(doc.sections[1], "\\* ROMAN")
        set_page_number_format(doc.sections[1], "upperRoman", 1)
    if len(doc.sections) >= 3:
        set_header_footer(doc.sections[2], "")
        set_page_number_format(doc.sections[2], "decimal", 1)


def configure_styles(doc: Document):
    style_specs = {
        "Normal": ("宋体", "Times New Roman", 12, False),
        "Heading 1": ("黑体", "Times New Roman", 16, False),
        "Heading 2": ("黑体", "Times New Roman", 14, False),
        "Heading 3": ("黑体", "Times New Roman", 12, False),
        "toc 1": ("黑体", "Times New Roman", 12, False),
        "toc 2": ("宋体", "Times New Roman", 12, False),
        "toc 3": ("宋体", "Times New Roman", 12, False),
    }
    for name, spec in style_specs.items():
        try:
            set_style_font(doc.styles[name], *spec)
        except KeyError:
            continue


def format_paragraphs(doc: Document):
    first_chapter_seen = False
    toc_seen = False
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue

        if text in {"摘  要", "摘 要"}:
            set_title_like(paragraph, "摘  要", "黑体", "Times New Roman", 16)
            continue
        if text == "原创性声明":
            set_title_like(paragraph, "原创性声明", "黑体", "Times New Roman", 16)
            paragraph.paragraph_format.space_after = Pt(22)
            continue
        if text in {"Abstract", "ABSTRACT"}:
            set_title_like(paragraph, "ABSTRACT", "黑体", "Times New Roman", 16)
            continue
        if text in {"目  录", "目录"}:
            toc_seen = True
            set_title_like(paragraph, "目录", "黑体", "Times New Roman", 16)
            continue

        level = heading_level(paragraph)
        if level == 1:
            first_chapter_seen = True
            set_heading1_format(paragraph)
            continue
        if level == 2:
            set_heading2_format(paragraph)
            continue
        if level == 3:
            set_heading3_format(paragraph)
            continue

        style_name = paragraph.style.name if paragraph.style else ""
        if style_name.lower().startswith("toc"):
            toc_level = 1
            m = re.search(r"(\d+)", style_name)
            if m:
                toc_level = int(m.group(1))
            if paragraph.text.strip().startswith(tuple(CHAPTER_MAP)):
                paragraph.text = normalize_chapter_text(paragraph.text.strip())
            set_toc_format(paragraph, toc_level)
            continue

        if text.startswith(("图", "表")) and re.match(r"^[图表]\s*\d", text):
            set_caption_format(paragraph)
            continue

        if text.startswith(("关键词：", "关键字：", "Key Words", "Keywords")):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            paragraph.paragraph_format.first_line_indent = Pt(0)
            paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            paragraph.paragraph_format.line_spacing = Pt(23)
            set_paragraph_font(paragraph, "宋体", "Times New Roman", 12, False)
            if paragraph.runs:
                label = paragraph.runs[0].text
                if "：" in label:
                    set_run_font(paragraph.runs[0], "黑体", "Times New Roman", 12, False)
            continue

        # Preserve the visual cover, but normalize everything after it.
        if toc_seen or first_chapter_seen or text in {"原创性声明"} or paragraph._p.getparent().index(paragraph._p) > 26:
            set_body_format(paragraph, first_indent=True)


def fit_inline_images(doc: Document):
    max_width = Cm(14.6)
    for shape in doc.inline_shapes:
        if shape.width and shape.width > max_width:
            ratio = max_width / shape.width
            shape.width = max_width
            shape.height = int(shape.height * ratio)


def format_tables(doc: Document):
    for table in doc.tables:
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = True
        for row in table.rows:
            for cell in row.cells:
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                for paragraph in cell.paragraphs:
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    paragraph.paragraph_format.first_line_indent = Pt(0)
                    paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
                    paragraph.paragraph_format.space_before = Pt(0)
                    paragraph.paragraph_format.space_after = Pt(0)
                    set_paragraph_font(paragraph, "宋体", "Times New Roman", 10.5, False)


def mark_fields_update_on_open(doc: Document):
    settings = doc.settings.element
    update_fields = settings.find(qn("w:updateFields"))
    if update_fields is None:
        update_fields = OxmlElement("w:updateFields")
        settings.append(update_fields)
    update_fields.set(qn("w:val"), "true")


def disable_fields_update_on_open(doc: Document):
    settings = doc.settings.element
    update_fields = settings.find(qn("w:updateFields"))
    if update_fields is not None:
        settings.remove(update_fields)


def main():
    shutil.copy2(SRC, OUT_ASCII)
    doc = Document(OUT_ASCII)
    removed_cover_blanks = compact_cover(doc)
    removed_catalogs = remove_generated_figure_table_catalogs(doc)
    added_break = add_main_section_break(doc)
    if added_break or removed_catalogs or removed_cover_blanks:
        doc.save(OUT_ASCII)
        doc = Document(OUT_ASCII)

    configure_sections(doc)
    configure_styles(doc)
    format_paragraphs(doc)
    apply_manual_toc_page_numbers(doc)
    fit_inline_images(doc)
    format_tables(doc)
    disable_fields_update_on_open(doc)
    doc.save(OUT_ASCII)
    shutil.copy2(OUT_ASCII, OUT_CN)
    shutil.copy2(OUT_ASCII, OUT_FINAL)

    final = Document(OUT_ASCII)
    print("output_ascii", OUT_ASCII)
    print("output_cn", OUT_CN)
    print("output_final", OUT_FINAL)
    print("sections", len(final.sections))
    print("removed_cover_blank_paragraphs", removed_cover_blanks)
    print("removed_auxiliary_catalog_paragraphs", removed_catalogs)
    print("paragraphs", len(final.paragraphs))
    print("tables", len(final.tables))
    print("inline_shapes", len(final.inline_shapes))


if __name__ == "__main__":
    main()
