from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph


DOCX_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.docx")
BACKUP_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.backup-before-sample-format.docx")

CHINESE_NUM = {
    1: "一",
    2: "二",
    3: "三",
    4: "四",
    5: "五",
    6: "六",
    7: "七",
}

CHAPTER_RE = re.compile(r"^第([1-7一二三四五六七])章\s*(.+)$")
SECTION_RE = re.compile(r"^(\d+)\.(\d+)\s+(.+)$")
CAPTION_RE = re.compile(r"^([图表])(\d+)[-.](\d+)(\s+.+)$")
REF_RE = re.compile(r"([图表])(\d+)[-.](\d+)")


def set_east_asia_font(run, ascii_font="Times New Roman", east_font="宋体", size=None, bold=None):
    run.font.name = ascii_font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_font)
    if size is not None:
        run.font.size = size
    if bold is not None:
        run.bold = bold


def configure_styles(doc: Document) -> None:
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    normal.font.size = Pt(12)
    normal.paragraph_format.first_line_indent = Pt(24)
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.space_after = Pt(0)

    h1 = doc.styles["Heading 1"]
    h1.font.name = "Times New Roman"
    h1._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    h1.font.size = Pt(16)
    h1.font.bold = True
    h1.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    h1.paragraph_format.first_line_indent = None
    h1.paragraph_format.line_spacing = 1.5
    h1.paragraph_format.space_before = Pt(12)
    h1.paragraph_format.space_after = Pt(12)

    h2 = doc.styles["Heading 2"]
    h2.font.name = "Times New Roman"
    h2._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
    h2.font.size = Pt(14)
    h2.font.bold = True
    h2.paragraph_format.first_line_indent = None
    h2.paragraph_format.line_spacing = 1.5
    h2.paragraph_format.space_before = Pt(6)
    h2.paragraph_format.space_after = Pt(6)


def configure_sections(doc: Document) -> None:
    for section in doc.sections:
        section.top_margin = Cm(2.54)
        section.bottom_margin = Cm(2.54)
        section.left_margin = Cm(3.17)
        section.right_margin = Cm(3.17)
        section.header_distance = Cm(1.5)
        section.footer_distance = Cm(1.5)


def format_paragraph_text(paragraph: Paragraph) -> None:
    text = paragraph.text.strip()
    if not text:
        return

    if paragraph.style.name.startswith("Heading"):
        paragraph.paragraph_format.first_line_indent = None
        return

    if CAPTION_RE.match(text):
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.paragraph_format.first_line_indent = None
        paragraph.paragraph_format.line_spacing = 1.5
        paragraph.paragraph_format.space_before = Pt(3)
        paragraph.paragraph_format.space_after = Pt(6)
        for run in paragraph.runs:
            set_east_asia_font(run, size=Pt(10.5))
        return

    if text in {"目录", "参考文献", "致 谢", "致谢", "摘要", "Abstract"}:
        return

    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.first_line_indent = Pt(24)
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.paragraph_format.space_after = Pt(0)
    for run in paragraph.runs:
        set_east_asia_font(run, size=Pt(12))


def format_title_page(doc: Document) -> None:
    replacements = {
        1: "毕 业 设 计（论 文）",
        2: "题目：基于YOLOv8的车间安全智能监控系统设计与实现",
        8: "2026 年  5 月  31 日",
    }
    for index, value in replacements.items():
        if index < len(doc.paragraphs):
            doc.paragraphs[index].text = value

    for index in range(min(9, len(doc.paragraphs))):
        p = doc.paragraphs[index]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.first_line_indent = None
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_after = Pt(6)
        for run in p.runs:
            if index in {0, 1}:
                set_east_asia_font(run, east_font="黑体", size=Pt(22), bold=True)
            elif index == 2:
                set_east_asia_font(run, east_font="黑体", size=Pt(16), bold=True)
            else:
                set_east_asia_font(run, east_font="宋体", size=Pt(14), bold=False)


def find_heading(doc: Document, text: str) -> Paragraph | None:
    for paragraph in doc.paragraphs:
        if paragraph.text.strip() == text:
            return paragraph
    return None


def is_heading_at_or_above(paragraph: Paragraph, level: int) -> bool:
    if not paragraph.style.name.startswith("Heading"):
        return False
    try:
        current = int(paragraph.style.name.split()[-1])
    except ValueError:
        return False
    return current <= level


def block_elements_until_next_heading(doc: Document, start: Paragraph, level: int):
    elements = []
    collect = False
    for paragraph in doc.paragraphs:
        if paragraph._p is start._p:
            collect = True
        elif collect and is_heading_at_or_above(paragraph, level):
            break
        if collect:
            elements.append(paragraph._p)

    # Include tables anchored between the collected paragraphs.
    body_elements = list(doc._body._element)
    first = body_elements.index(elements[0])
    last = body_elements.index(elements[-1])
    return body_elements[first : last + 1]


def move_research_work_before_structure(doc: Document) -> None:
    research = find_heading(doc, "1.5 主要研究内容与创新点")
    structure = find_heading(doc, "1.4 论文结构安排")
    if research is None or structure is None:
        return

    block = block_elements_until_next_heading(doc, research, 2)
    body = doc._body._element
    insert_at = list(body).index(structure._p)
    for element in block:
        body.remove(element)
    for offset, element in enumerate(block):
        body.insert(insert_at + offset, element)


def insert_paragraph_before(target: Paragraph, text: str, style: str = "Normal") -> Paragraph:
    new_p = OxmlElement("w:p")
    target._p.addprevious(new_p)
    paragraph = Paragraph(new_p, target._parent)
    paragraph.style = paragraph.part.document.styles[style]
    paragraph.add_run(text)
    return paragraph


def insert_chapter_split(doc: Document) -> None:
    target = find_heading(doc, "3.3 系统总体架构")
    if target is None:
        return
    if find_heading(doc, "第四章 系统总体设计") is not None:
        return

    summary = insert_paragraph_before(
        target,
        "本章从车间安全监管的业务场景出发，明确了系统需要覆盖的使用对象、功能边界和业务闭环。通过需求分析可以看出，系统不仅要完成视觉识别，还需要具备事件记录、责任追踪、AI分析和平台运维等能力，为后续总体设计提供了依据。",
    )
    summary.paragraph_format.first_line_indent = Pt(24)
    summary.paragraph_format.line_spacing = 1.5

    h = insert_paragraph_before(target, "3.3 本章小结", "Heading 2")
    h.paragraph_format.first_line_indent = None

    chapter = insert_paragraph_before(target, "第四章 系统总体设计", "Heading 1")
    chapter.paragraph_format.first_line_indent = None


def normalize_headings(doc: Document) -> None:
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text in {"摘  要", "摘要"}:
            paragraph.text = "摘要"
            paragraph.style = doc.styles["Heading 1"]
        elif text in {"ABSTRACT", "Abstract"}:
            paragraph.text = "Abstract"
            paragraph.style = doc.styles["Heading 1"]

    heading_map = {
        "第1章 绪论": "第一章 绪论",
        "第2章 相关技术综述": "第二章 相关技术基础",
        "第3章 系统需求分析与总体设计": "第三章 系统需求分析",
        "第4章 关键模块设计与实现": "第五章 系统关键模块实现",
        "第5章 实验与测试分析": "第六章 实验与测试",
        "第6章 总结与展望": "第七章 总结与展望",
        "参考文献": "参考文献",
        "致谢": "致 谢",
    }
    section_map = {
        "1.5 主要研究内容与创新点": "1.4 研究思路与主要工作",
        "1.4 论文结构安排": "1.5 论文组织结构",
        "3.3 系统总体架构": "4.1 系统架构设计",
        "3.4 数据流程设计": "4.2 数据流程设计",
        "3.5 数据库设计": "4.3 数据库设计",
        "3.6 软件工程建模与系统扩展设计": "4.4 软件工程建模与系统扩展设计",
        "3.7 软件工程设计论证补充": "4.5 软件工程设计论证补充",
        "4.1 实时监控与视频处理模块": "5.1 实时监控与视频处理模块",
        "4.2 安全帽、工服违规检测与时序确认": "5.2 安全帽、工服违规检测与时序确认",
        "4.3 电子围栏模块设计与实现": "5.3 电子围栏模块设计与实现",
        "4.4 烟火双模式检测模块": "5.4 烟火双模式检测模块",
        "4.5 告警管理与邮件推送模块": "5.5 告警管理与邮件推送模块",
        "4.6 离线检测与模型切换模块": "5.6 离线检测与模型切换模块",
        "5.1 实验环境与数据来源": "6.1 实验环境与数据来源",
        "5.2 模型训练参数设置": "6.2 模型训练参数设置",
        "5.3 安全防护检测模型结果分析": "6.3 安全防护检测模型结果分析",
        "5.4 烟火检测模型结果分析": "6.4 烟火检测模型结果分析",
        "5.5 系统功能测试分析": "6.5 系统功能测试分析",
        "5.6 存在的问题与改进方向": "6.6 存在的问题与改进方向",
        "6.1 全文总结": "7.1 工作总结",
        "6.2 未来展望": "7.2 不足与展望",
    }

    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text in heading_map:
            paragraph.text = heading_map[text]
            paragraph.style = doc.styles["Heading 1"]
        elif text in section_map:
            paragraph.text = section_map[text]
            paragraph.style = doc.styles["Heading 2"]


def chapter_number_from_heading(text: str) -> int | None:
    match = CHAPTER_RE.match(text)
    if not match:
        return None
    value = match.group(1)
    if value.isdigit():
        return int(value)
    for number, chinese in CHINESE_NUM.items():
        if value == chinese:
            return number
    return None


def renumber_captions_and_refs(doc: Document) -> None:
    caption_map = {}
    counters = defaultdict(lambda: {"图": 0, "表": 0})
    current_chapter = None

    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        chapter = chapter_number_from_heading(text)
        if chapter is not None:
            current_chapter = chapter
            continue

        match = CAPTION_RE.match(text)
        if not match or current_chapter is None:
            continue

        kind, old_chapter, old_seq, rest = match.groups()
        counters[current_chapter][kind] += 1
        new_token = f"{kind}{current_chapter}.{counters[current_chapter][kind]}"
        old_tokens = {f"{kind}{old_chapter}-{old_seq}", f"{kind}{old_chapter}.{old_seq}"}
        for old in old_tokens:
            caption_map.setdefault(old, new_token)
        paragraph.text = new_token + rest

    def replace_match(match: re.Match) -> str:
        return caption_map.get(match.group(0), match.group(0))

    for paragraph in doc.paragraphs:
        if CAPTION_RE.match(paragraph.text.strip()):
            continue
        for run in paragraph.runs:
            if REF_RE.search(run.text):
                run.text = REF_RE.sub(replace_match, run.text)


def insert_missing_summaries(doc: Document) -> None:
    additions = [
        (
            "第三章 系统需求分析",
            "第四章 系统总体设计",
            "3.3 本章小结",
            "本章从车间安全监管的业务场景出发，明确了系统需要覆盖的使用对象、功能边界和业务闭环。通过需求分析可以看出，系统不仅要完成视觉识别，还需要具备事件记录、责任追踪、AI分析和平台运维等能力，为后续总体设计提供了依据。",
        ),
        (
            "第五章 系统关键模块实现",
            "第六章 实验与测试",
            "5.7 本章小结",
            "本章围绕实时监控、违规识别、电子围栏、烟火检测、告警闭环、离线检测和AI辅助分析等模块说明了系统实现过程。各模块通过统一的数据接口和告警事件表进行衔接，使系统能够形成从采集识别到处置复盘的完整运行链路。",
        ),
        (
            "第六章 实验与测试",
            "第七章 总结与展望",
            "6.7 本章小结",
            "本章从模型训练结果和系统功能测试两个角度验证了系统可用性。测试结果表明，系统主要功能能够稳定完成视频接入、风险识别、告警入库、通知推送、事件处置和AI分析等操作，基本满足毕业设计演示和业务闭环验证需求。",
        ),
    ]

    existing = {p.text.strip() for p in doc.paragraphs}
    for _, before_heading, title, body in additions:
        if title in existing:
            continue
        target = find_heading(doc, before_heading)
        if target is None:
            continue
        body_p = insert_paragraph_before(target, body)
        body_p.paragraph_format.first_line_indent = Pt(24)
        body_p.paragraph_format.line_spacing = 1.5
        h = insert_paragraph_before(target, title, "Heading 2")
        h.paragraph_format.first_line_indent = None


def normalize_front_matter(doc: Document) -> None:
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text in {"原创性声明", "目录", "参考文献", "致 谢"}:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.first_line_indent = None
            for run in paragraph.runs:
                set_east_asia_font(run, east_font="黑体", size=Pt(16), bold=True)
        elif text.startswith("关键词："):
            paragraph.paragraph_format.first_line_indent = None
        elif text.startswith("Key Words:") or text.startswith("Key words:"):
            paragraph.paragraph_format.first_line_indent = None


def main() -> None:
    if not BACKUP_PATH.exists():
        shutil.copy2(DOCX_PATH, BACKUP_PATH)

    doc = Document(DOCX_PATH)

    configure_sections(doc)
    configure_styles(doc)
    format_title_page(doc)
    move_research_work_before_structure(doc)
    insert_chapter_split(doc)
    normalize_headings(doc)
    insert_missing_summaries(doc)
    renumber_captions_and_refs(doc)

    for paragraph in doc.paragraphs:
        format_paragraph_text(paragraph)
    normalize_front_matter(doc)

    doc.save(DOCX_PATH)
    print(f"Aligned thesis format with sample: {DOCX_PATH}")
    print(f"Backup: {BACKUP_PATH}")


if __name__ == "__main__":
    main()
