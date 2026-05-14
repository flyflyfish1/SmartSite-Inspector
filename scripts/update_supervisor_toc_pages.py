from __future__ import annotations

import json
import re
import shutil
import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import apply_reference_thesis_format as fmt  # noqa: E402


BASE = Path(r"D:\bishe")
DOC_DIR = BASE / "output" / "doc" / "thesis_final"
DOCX = DOC_DIR / "thesis_final_printable_yangpengfei_supervisor_revised.docx"
PAGE_MAP = BASE / "tmp" / "docs" / "supervisor_render" / "heading_pages.json"
OUT_CN = DOC_DIR / "毕业论文-最终打印版-杨鹏飞-导师修改版.docx"
OUT_FINAL = DOC_DIR / "毕业论文-最终打印版-杨鹏飞-含软件工程图.docx"
OUT_FORMAT = DOC_DIR / "毕业论文-最终打印版-杨鹏飞-按同学格式.docx"


def toc_level(style_name: str) -> int:
    match = re.search(r"(\d+)", style_name)
    return int(match.group(1)) if match else 1


def reencode_png_media(docx_path: Path) -> None:
    tmp_path = docx_path.with_suffix(".reencoded.tmp.docx")
    with ZipFile(docx_path, "r") as zin, ZipFile(tmp_path, "w", ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename.startswith("word/media/") and info.filename.lower().endswith(".png"):
                image = Image.open(BytesIO(data)).convert("RGB")
                buffer = BytesIO()
                image.save(buffer, format="PNG", optimize=False, compress_level=6)
                data = buffer.getvalue()
            zout.writestr(info, data)
    tmp_path.replace(docx_path)


def main() -> None:
    pages = json.loads(PAGE_MAP.read_text(encoding="utf-8-sig"))
    page_map = {
        fmt.normalize_chapter_text(item["text"].strip()): str(item["page"])
        for item in pages
    }

    doc = Document(DOCX)
    updated = 0
    for paragraph in doc.paragraphs:
        style_name = paragraph.style.name if paragraph.style else ""
        if not style_name.lower().startswith("toc"):
            continue

        raw_title = paragraph.text.strip().split("\t", 1)[0].strip()
        title = fmt.normalize_chapter_text(raw_title)
        page = page_map.get(title)
        if page is None:
            continue

        fmt.clear_paragraph(paragraph)
        paragraph.add_run(f"{title}\t{page}")
        fmt.set_toc_format(paragraph, toc_level(style_name))
        updated += 1

    fmt.disable_fields_update_on_open(doc)
    doc.save(DOCX)
    reencode_png_media(DOCX)
    shutil.copy2(DOCX, OUT_CN)
    shutil.copy2(DOCX, OUT_FINAL)
    shutil.copy2(DOCX, OUT_FORMAT)
    print("updated_toc_entries", updated)
    print("docx", DOCX)


if __name__ == "__main__":
    main()
