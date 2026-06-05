from __future__ import annotations

import shutil
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
from docx.shared import Inches, Pt


DOCX_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.docx")
BACKUP_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.backup-before-screenshots.docx")
SHOT_DIR = Path(r"D:\bishe\tmp\thesis_system_screenshots")

FIGURES = [
    ("overview.png", "图4-13 平台级安全监管总览界面"),
    ("devices.png", "图4-14 摄像头与边缘设备台账界面"),
    ("rules.png", "图4-15 规则引擎与组合告警策略界面"),
    ("incidents.png", "图4-16 事件工单与处置闭环界面"),
    ("detect.png", "图4-17 离线文件检测界面"),
    ("ai.png", "图4-18 AI分析与自动报告界面"),
    ("settings.png", "图4-19 系统参数与上线自检界面"),
]

INTRO = (
    "为直观展示系统主要功能的运行效果，本文选取平台总览、设备接入、"
    "规则配置、事件处置、离线检测、AI分析和系统自检等典型页面作为界面截图，"
    "如图4-13至图4-19所示。上述界面共同覆盖了系统从视频采集、规则识别、"
    "告警生成、事件闭环、AI分析到运行治理的主要业务链路。"
)


def insert_paragraph_before(target: Paragraph) -> Paragraph:
    new_p = OxmlElement("w:p")
    target._p.addprevious(new_p)
    return Paragraph(new_p, target._parent)


def format_body(paragraph: Paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.first_line_indent = Pt(24)
    paragraph.paragraph_format.line_spacing = 1.5


def format_caption(paragraph: Paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.first_line_indent = None
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(6)


def main() -> None:
    if not BACKUP_PATH.exists():
        shutil.copy2(DOCX_PATH, BACKUP_PATH)

    missing = [name for name, _ in FIGURES if not (SHOT_DIR / name).exists()]
    if missing:
        raise FileNotFoundError(f"Missing screenshots: {', '.join(missing)}")

    doc = Document(DOCX_PATH)

    if any("图4-13 平台级安全监管总览界面" in p.text for p in doc.paragraphs):
        print("Screenshots already inserted; no changes made.")
        return

    chapter5 = None
    for paragraph in doc.paragraphs:
        if (
            paragraph.text.strip().startswith("第5章")
            and paragraph.style.name.startswith("Heading")
        ):
            chapter5 = paragraph
            break

    if chapter5 is None:
        raise RuntimeError("Could not find Chapter 5 heading as insertion point.")

    intro = insert_paragraph_before(chapter5)
    intro.style = doc.styles["Normal"]
    intro.add_run(INTRO)
    format_body(intro)

    for image_name, caption_text in FIGURES:
        image_paragraph = insert_paragraph_before(chapter5)
        image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        image_paragraph.paragraph_format.space_before = Pt(6)
        image_paragraph.paragraph_format.space_after = Pt(0)
        image_paragraph.add_run().add_picture(str(SHOT_DIR / image_name), width=Inches(5.7))

        caption = insert_paragraph_before(chapter5)
        caption.style = doc.styles["Normal"]
        caption.add_run(caption_text)
        format_caption(caption)

    doc.save(DOCX_PATH)
    print(f"Inserted {len(FIGURES)} screenshots into {DOCX_PATH}")
    print(f"Backup: {BACKUP_PATH}")


if __name__ == "__main__":
    main()
