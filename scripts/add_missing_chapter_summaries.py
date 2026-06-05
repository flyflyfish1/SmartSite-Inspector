from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Pt
from docx.text.paragraph import Paragraph


DOCX_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.docx")


def find_heading(doc: Document, text: str) -> Paragraph | None:
    for paragraph in doc.paragraphs:
        if paragraph.text.strip() == text:
            return paragraph
    return None


def insert_before(target: Paragraph, text: str, style: str) -> Paragraph:
    p = OxmlElement("w:p")
    target._p.addprevious(p)
    paragraph = Paragraph(p, target._parent)
    paragraph.style = paragraph.part.document.styles[style]
    paragraph.add_run(text)
    return paragraph


def format_body(paragraph: Paragraph) -> None:
    paragraph.paragraph_format.first_line_indent = Pt(24)
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.paragraph_format.space_after = Pt(0)


def main() -> None:
    doc = Document(DOCX_PATH)
    existing = {p.text.strip() for p in doc.paragraphs}

    items = [
        (
            "第三章 系统需求分析",
            "2.6 本章小结",
            "本章介绍了系统实现所依赖的主要技术基础，包括YOLOv8目标检测、注意力机制与小目标检测头、ByteTrack跟踪与时序平滑、FastAPI前后端交互、MySQL持久化以及邮件通知等内容。上述技术共同支撑系统完成从视觉识别、数据存储到告警推送的工程实现，为后续需求分析和系统设计提供了技术依据。",
        ),
        (
            "第五章 系统关键模块实现",
            "4.6 本章小结",
            "本章从系统总体架构、数据流程、数据库设计和软件工程建模等方面说明了系统设计方案。通过将视觉检测、规则判断、告警管理、AI分析和平台治理划分为相对独立又可协同运行的模块，系统能够在结构上支撑多源视频监控和告警闭环管理需求。",
        ),
    ]

    inserted = 0
    for before_heading, title, body in items:
        if title in existing:
            continue
        target = find_heading(doc, before_heading)
        if target is None:
            continue
        body_p = insert_before(target, body, "Normal")
        format_body(body_p)
        title_p = insert_before(target, title, "Heading 2")
        title_p.paragraph_format.first_line_indent = None
        inserted += 1

    doc.save(DOCX_PATH)
    print(f"Inserted {inserted} chapter summaries.")


if __name__ == "__main__":
    main()
