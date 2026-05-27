# -*- coding: utf-8 -*-
from __future__ import annotations

import re
import shutil
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph


BASE = Path(r"d:\bishe\output\doc")
DOCX = BASE / "thesis_final_ascii.docx"
OUT_DOCX = BASE / "毕业论文-杨鹏飞-格式完善版.docx"

CAPTION_RE = re.compile(r"^(图|表)\s*(\d+)[-－](\d+)\s+(.+)$")
CHAPTER_RE = re.compile(r"^第\s*(\d+)\s*章")
HEADING_RE = re.compile(r"^(\d+(?:\.\d+)*)\s+")


def has_drawing(paragraph) -> bool:
    return bool(paragraph._element.xpath(".//w:drawing|.//w:pict"))


def remove_paragraph(paragraph) -> None:
    element = paragraph._element
    parent = element.getparent()
    if parent is not None:
        parent.remove(element)
    paragraph._p = paragraph._element = None


def set_run_font(run, size: float | None = 12.0) -> None:
    run.font.name = "Times New Roman"
    if size:
        run.font.size = Pt(size)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.rFonts
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), "Times New Roman")
    rfonts.set(qn("w:hAnsi"), "Times New Roman")
    rfonts.set(qn("w:eastAsia"), "宋体")
    rfonts.set(qn("w:cs"), "Times New Roman")


def paragraph_text(paragraph, text: str) -> None:
    paragraph.text = text
    for run in paragraph.runs:
        set_run_font(run)


def format_body_paragraph(paragraph, first_indent: bool = True) -> None:
    pf = paragraph.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.first_line_indent = Pt(24) if first_indent else Pt(0)
    for run in paragraph.runs:
        set_run_font(run)


def format_caption(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = paragraph.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
    pf.line_spacing = 1.5
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.first_line_indent = Pt(0)
    for run in paragraph.runs:
        set_run_font(run)


def insert_after(paragraph, text: str):
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    new_para = Paragraph(new_p, paragraph._parent)
    paragraph_text(new_para, text)
    format_body_paragraph(new_para, first_indent=True)
    return new_para


def is_heading_text(text: str) -> bool:
    stripped = text.strip()
    return bool(CHAPTER_RE.match(stripped) or HEADING_RE.match(stripped) or stripped in {"参考文献", "致谢"})


def is_caption_text(text: str) -> bool:
    return bool(CAPTION_RE.match(" ".join(text.split())))


def cleanup_meta_language(doc: Document) -> None:
    replacements = {
        "算法演示": "算法原型",
        "识别演示页面": "识别原型页面",
        "演示程序": "原型系统",
        "单机演示": "单机部署验证",
        "本地环境演示": "本地环境验证",
        "快速演示": "快速验证",
        "演示场景": "验证场景",
        "现场演示": "系统运行验证",
        "原型演示能力": "原型系统能力",
        "论文阐述时可以": "本文可",
        "论文阐述时": "本文分析中",
        "在论文呈现方面，": "在图文对应关系上，",
        "本文可以用该图支撑": "该图可支撑",
        "该图可以用于说明": "该图用于说明",
        "该图可以体现": "该图体现",
        "该图可以作为": "该图作为",
        "后续验收时，可以": "后续系统核验可",
        "教师快速理解": "读者理解",
        "端到端演示闭环": "端到端运行闭环",
        "可演示、数据可查询、过程可复盘": "可运行、数据可查询、过程可复盘",
    }
    for para in doc.paragraphs:
        text = para.text
        new_text = text
        for old, new in replacements.items():
            new_text = new_text.replace(old, new)
        if new_text != text:
            paragraph_text(para, new_text)


def update_citation_context(doc: Document) -> None:
    replacements = {
        "在安全帽和个人防护装备识别方面，已有研究证明深度学习方法能够在施工与工业场景中实现较高效率的自动检测。": (
            "在安全帽和个人防护装备识别方面，国内研究已经从一般施工现场逐步扩展到井下巷道、复杂光照和遮挡场景。"
            "杨瑞君等针对复杂施工场景改进YOLOv8，重点关注小目标与背景干扰下的安全帽检测稳定性[7]；"
            "王琦等面向井下人员安全帽佩戴检测对YOLOv8n进行改进，体现了煤矿监控场景对轻量化和实时性的需求[8]；"
            "侯公羽等、凌港等和张磊等分别围绕安全帽佩戴识别、井下安全帽检测和矿井人员防护装备监测展开研究，"
            "说明多尺度特征融合、注意力机制和轻量化设计是复杂工业场景中较常见的改进思路[9-11]。"
            "这些研究为本文引入P2检测头和注意力机制提供了方法借鉴。"
        ),
        "在烟火检测方面，传统颜色阈值和运动特征方法具有实现简单、计算量小的优势，但在反光、强光、烟雾边界模糊和复杂背景下容易产生误报。": (
            "在烟火检测方面，传统颜色阈值和运动特征方法具有实现简单、计算量小的优势，但在反光、强光、烟雾边界模糊和复杂背景下容易产生误报。"
            "曹康壮等和孙剑等围绕轻量级火灾检测与火焰烟雾检测开展了改进模型研究，说明火焰、烟雾目标在尺度变化、边界不清和复杂背景下仍然存在检测难点[12-13]。"
            "祝玉华等对深度学习烟雾与火灾检测算法进行了综述，指出数据集差异、早期烟雾弱特征和场景泛化能力是视觉火灾预警的重要影响因素[14]。"
            "盛连军等从空间域和频率域角度研究烟雾检测，进一步说明传统视觉特征与深度学习特征可以形成互补[15]。"
            "FASDD等火焰烟雾数据集也强调了多源、多场景样本对模型泛化能力的重要性[16]。"
            "因此，本文将深度学习模型与HSV颜色分析作为互补路径，而不是把单一模型输出直接等同于最终火情判断。"
        ),
        "烟火检测任务使用FASDD数据集完成基础训练，该数据集面向火焰和烟雾检测，强调多源异构场景对模型泛化能力的影响[11]。": (
            "烟火检测任务使用FASDD数据集完成基础训练，该数据集面向火焰和烟雾检测，强调多源异构场景对模型泛化能力的影响[16]。"
        ),
        "这一结果与视觉烟火检测研究中关于小目标、遮挡和复杂背景挑战的讨论基本一致[11,15]。": (
            "这一结果与视觉烟火检测研究中关于小目标、遮挡、弱烟雾特征和复杂背景挑战的讨论基本一致[12-16]。"
        ),
    }
    for para in doc.paragraphs:
        text = para.text.strip()
        for needle, replacement in replacements.items():
            if needle in text:
                paragraph_text(para, replacement)
                format_body_paragraph(para, first_indent=True)
                break


def renumber_captions(doc: Document) -> list[tuple[int, str, str, str, str]]:
    counters: dict[int, dict[str, int]] = {}
    chapter = 0
    changes: list[tuple[int, str, str, str, str]] = []
    for idx, para in enumerate(doc.paragraphs):
        text = " ".join(para.text.split())
        m_ch = CHAPTER_RE.match(text)
        if m_ch:
            chapter = int(m_ch.group(1))
            counters.setdefault(chapter, {"图": 0, "表": 0})
            continue
        m = CAPTION_RE.match(text)
        if not m or chapter == 0:
            continue
        kind, old_ch, old_no, title = m.groups()
        counters.setdefault(chapter, {"图": 0, "表": 0})
        counters[chapter][kind] += 1
        old_label = f"{kind}{old_ch}-{old_no}"
        new_label = f"{kind}{chapter}-{counters[chapter][kind]}"
        changes.append((idx, kind, old_label, new_label, title))
        paragraph_text(para, f"{new_label} {title}")
        format_caption(para)
    return changes


def replace_old_labels(doc: Document, changes: list[tuple[int, str, str, str, str]]) -> None:
    mapping = {old: new for _, _, old, new, _ in changes if old != new}
    if not mapping:
        return
    caption_indexes = {idx for idx, *_ in changes}
    for idx, para in enumerate(doc.paragraphs):
        if idx in caption_indexes:
            continue
        text = para.text
        new_text = text
        for old, new in sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True):
            new_text = new_text.replace(old, new)
        if new_text != text:
            paragraph_text(para, new_text)


def ensure_caption_explanations(doc: Document, changes: list[tuple[int, str, str, str, str]]) -> None:
    # Work from bottom to top so inserted paragraphs do not invalidate earlier indexes.
    for idx, kind, _old, label, title in sorted(changes, reverse=True):
        paras = doc.paragraphs
        next_idx = None
        for j in range(idx + 1, len(paras)):
            t = paras[j].text.strip()
            if t:
                next_idx = j
                break
        lead = f"{label}所示，" if kind == "图" else f"{label}列出了"
        fallback = (
            f"{label}展示了{title}，用于说明本节相关设计内容。"
            if kind == "图"
            else f"{label}列出了{title}，用于支撑本节相关分析。"
        )
        if next_idx is None or is_heading_text(paras[next_idx].text) or is_caption_text(paras[next_idx].text):
            insert_after(paras[idx], fallback)
            continue
        text = paras[next_idx].text.strip()
        if label in text:
            continue
        if kind == "图" and text.startswith("该图"):
            new_text = label + text[2:]
        elif kind == "表" and text.startswith("该表"):
            new_text = label + text[2:]
        else:
            new_text = lead + text if kind == "图" else f"{label}列出了{title}，{text}"
        paragraph_text(paras[next_idx], new_text)
        format_body_paragraph(paras[next_idx], first_indent=True)


def update_references(doc: Document) -> None:
    refs = {
        "[7]": "[7] 杨瑞君, 李悦东, 叶璟. 基于改进YOLOv8的复杂场景下安全帽佩戴检测算法[J]. 电子测量技术, 2025, 48(17): 188-198.",
        "[8]": "[8] 王琦, 夏鲁飞, 陈天明, 等. 基于改进YOLOv8n的井下人员安全帽佩戴检测方法[J]. 工矿自动化, 2024, 50(9): 124-129. DOI: 10.13272/j.issn.1671-251x.2024040054.",
        "[9]": "[9] 侯公羽, 刘建勋, 李林锋, 等. 基于改进YOLOv5的复杂场景下安全帽佩戴检测算法[J]. 工程科学学报, 2024, 46(4): 691-701. DOI: 10.13374/j.issn2095-9389.2022.12.07.002.",
        "[10]": "[10] 凌港, 黄舒, 王新衡. 基于改进YOLOv8s的矿井下安全帽佩戴检测[J]. 计算机系统应用, 2025, 34(2): 288-295. DOI: 10.15888/j.cnki.csa.009743.",
        "[11]": "[11] 张磊, 孙志鹏, 陶虹京, 等. 改进YOLOv8的矿井人员防护装备实时监测方法研究[J]. 煤炭科学技术, 2025, 53(S1): 354-365. DOI: 10.12438/cst.2024-0142.",
        "[12]": "[12] 曹康壮, 焦双健. 融合注意力机制的轻量级火灾检测模型[J]. 消防科学与技术, 2024, 43(3): 378-383. DOI: 10.3969/j.issn.1009-0029.2024.03.017.",
        "[13]": "[13] 孙剑, 张数数. 基于改进YOLOv5s的火焰烟雾检测方法[J]. 信阳师范大学学报(自然科学版), 2025, 38(2): 152-158. DOI: 10.3969/j.issn.2097-583X.2025.02.005.",
        "[14]": "[14] 祝玉华, 李彪, 赵瑞珍, 等. 基于深度学习的烟雾与火灾检测算法综述[J]. 计算机工程与应用, 2022, 58(23): 1-11.",
        "[15]": "[15] 盛连军, 汤致轩, 茅晓亮, 等. 基于空间域和频率域方法的烟雾检测[J]. 华东师范大学学报(自然科学版), 2023(5): 147-163. DOI: 10.3969/j.issn.1000-5641.2023.05.013.",
        "[16]": "[16] Wang M, Yue P, Jiang L, Yu D, Tuo T, Li J. An open flame and smoke detection dataset for deep learning in remote sensing based fire detection[J]. Geo-spatial Information Science, 2025, 28(2): 511-526. DOI: 10.1080/10095020.2024.2347922.",
    }
    found = set()
    for para in doc.paragraphs:
        text = para.text.strip()
        for prefix, replacement in refs.items():
            if text.startswith(prefix):
                paragraph_text(para, replacement)
                format_body_paragraph(para, first_indent=False)
                found.add(prefix)
                break
    if "[16]" not in found:
        for para in doc.paragraphs:
            if para.text.strip() == "致谢":
                insert_after_para = para._p.getprevious()
                new_p = OxmlElement("w:p")
                insert_after_para.addnext(new_p)
                new_para = Paragraph(new_p, para._parent)
                paragraph_text(new_para, refs["[16]"])
                format_body_paragraph(new_para, first_indent=False)
                break


def apply_formatting(doc: Document) -> None:
    for style_name in ["Normal", "Body Text"]:
        if style_name in doc.styles:
            style = doc.styles[style_name]
            style.font.name = "Times New Roman"
            style._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
            style.font.size = Pt(12)

    for para in list(doc.paragraphs):
        text = para.text.strip()
        if not text and not has_drawing(para):
            remove_paragraph(para)
            continue
        if has_drawing(para):
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            para.paragraph_format.first_line_indent = Pt(0)
            para.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
            para.paragraph_format.line_spacing = 1.5
            continue
        compact = " ".join(text.split())
        if is_caption_text(compact):
            format_caption(para)
        elif is_heading_text(compact) or para.style.name.startswith("Heading"):
            para.paragraph_format.first_line_indent = Pt(0)
            para.paragraph_format.space_before = Pt(0)
            para.paragraph_format.space_after = Pt(0)
            para.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
            para.paragraph_format.line_spacing = 1.5
            for run in para.runs:
                set_run_font(run)
        else:
            format_body_paragraph(para, first_indent=True)

    for table in doc.tables:
        table.style = "Table Grid"
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    para.paragraph_format.first_line_indent = Pt(0)
                    para.paragraph_format.line_spacing_rule = WD_LINE_SPACING.ONE_POINT_FIVE
                    para.paragraph_format.line_spacing = 1.5
                    para.paragraph_format.space_before = Pt(0)
                    para.paragraph_format.space_after = Pt(0)
                    for run in para.runs:
                        set_run_font(run)


def main() -> None:
    doc = Document(str(DOCX))
    cleanup_meta_language(doc)
    update_citation_context(doc)
    changes = renumber_captions(doc)
    replace_old_labels(doc, changes)
    ensure_caption_explanations(doc, changes)
    update_references(doc)
    apply_formatting(doc)
    doc.save(str(DOCX))
    shutil.copyfile(DOCX, OUT_DOCX)
    print(OUT_DOCX)


if __name__ == "__main__":
    main()
