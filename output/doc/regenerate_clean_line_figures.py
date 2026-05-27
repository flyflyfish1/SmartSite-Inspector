# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from PIL import Image


BASE = Path(r"d:\bishe\output\doc")
DOCX = BASE / "thesis_final_ascii.docx"
REVISION_SCRIPT = BASE / "revise_thesis.py"
FIG_DIR = BASE / "generated_figures_line"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def load_revision_module():
    spec = importlib.util.spec_from_file_location("revise_thesis", REVISION_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def patch_drawing_helpers(mod) -> None:
    black = (0, 0, 0)
    white = (255, 255, 255)
    mod.FIG_DIR = FIG_DIR
    for key in list(mod.PALETTE.keys()):
        mod.PALETTE[key] = black if key in {"ink", "muted", "line"} else white

    def new_canvas(_title: str, size=(2200, 1350)):
        img = Image.new("RGB", size, "white")
        return img, mod.ImageDraw.Draw(img)

    def rounded_box(draw, xywh, text, fill=white, outline=black, font=None, radius=18, width=3):
        x, y, w, h = xywh
        draw.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=white, outline=black, width=width)
        mod.centered_text(draw, (x, y, w, h), text, font or mod.FONT_BODY, fill=black)

    def plain_box(draw, xywh, text, fill=white, outline=black, font=None, width=3):
        x, y, w, h = xywh
        draw.rectangle([x, y, x + w, y + h], fill=white, outline=black, width=width)
        mod.centered_text(draw, (x, y, w, h), text, font or mod.FONT_SMALL, fill=black)

    def diamond(draw, cx, cy, w, h, text, fill=white):
        pts = [(cx, cy - h // 2), (cx + w // 2, cy), (cx, cy + h // 2), (cx - w // 2, cy)]
        draw.polygon(pts, fill=white, outline=black)
        draw.line(pts + [pts[0]], fill=black, width=3)
        mod.centered_text(draw, (cx - w // 2 + 18, cy - h // 2 + 12, w - 36, h - 24), text, mod.FONT_SMALL, fill=black)

    def cylinder(draw, xywh, text, fill=white):
        x, y, w, h = xywh
        draw.rectangle([x, y + 30, x + w, y + h - 30], fill=white, outline=black, width=3)
        draw.ellipse([x, y, x + w, y + 60], fill=white, outline=black, width=3)
        draw.arc([x, y + h - 60, x + w, y + h], 0, 180, fill=black, width=3)
        mod.centered_text(draw, (x + 20, y + 34, w - 40, h - 48), text, mod.FONT_SMALL, fill=black)

    def arrow(draw, p1, p2, color=black, width=4, dashed=False):
        mod.arrow(draw, p1, p2, black, width, dashed)

    mod.new_canvas = new_canvas
    mod.rounded_box = rounded_box
    mod.plain_box = plain_box
    mod.diamond = diamond
    mod.cylinder = cylinder
    mod.arrow = arrow


def generate_diagrams() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    mod = load_revision_module()
    original_arrow = mod.arrow
    patch_drawing_helpers(mod)
    # Avoid recursive call after monkey-patching arrow.
    def arrow(draw, p1, p2, color=(0, 0, 0), width=4, dashed=False):
        original_arrow(draw, p1, p2, (0, 0, 0), width, dashed)
    mod.arrow = arrow
    for fn in [
        mod.figure_1,
        mod.figure_2,
        mod.figure_3,
        mod.figure_4,
        mod.figure_5,
        mod.figure_6,
        mod.figure_7,
        mod.figure_8,
        mod.figure_9,
        mod.figure_10,
        mod.figure_11,
        mod.figure_12,
        mod.figure_13,
        mod.figure_14,
        mod.figure_15,
    ]:
        fn()
    generate_risk_grid(mod)


def generate_risk_grid(mod) -> None:
    img, draw = mod.new_canvas("")
    black = (0, 0, 0)
    labels = [("轨迹点", 150, 240), ("事件等级", 150, 445), ("行为标签", 150, 650), ("停留时间", 150, 855)]
    for text, x, y in labels:
        mod.rounded_box(draw, (x, y, 300, 86), text, font=mod.FONT_SMALL)
        mod.arrow(draw, (450, y + 43), (720, 590), width=4)
    mod.rounded_box(draw, (720, 500, 410, 170), "网格化空间聚合\n风险评分计算", font=mod.FONT_SMALL)
    mod.arrow(draw, (1130, 585), (1320, 585), width=4)
    mod.rounded_box(draw, (1320, 520, 310, 130), "风险等级映射", font=mod.FONT_SMALL)
    mod.arrow(draw, (1630, 585), (1760, 585), width=4)
    x0, y0, cell = 1760, 360, 62
    for r in range(7):
        for c in range(7):
            x, y = x0 + c * cell, y0 + r * cell
            draw.rectangle([x, y, x + cell, y + cell], outline=black, width=2)
            if 2 <= r <= 4 and 2 <= c <= 5:
                draw.line([x + 8, y + 8, x + cell - 8, y + cell - 8], fill=black, width=2)
                draw.line([x + cell - 8, y + 8, x + 8, y + cell - 8], fill=black, width=2)
    mod.centered_text(draw, (1695, 830, 560, 70), "区域风险网格", mod.FONT_H2, fill=black)
    img.save(FIG_DIR / "image16.png", "PNG", optimize=True)


def content_bbox(img: Image.Image) -> tuple[int, int, int, int]:
    gray = img.convert("L")
    mask = gray.point(lambda p: 0 if p > 245 else 255)
    bbox = mask.getbbox()
    if not bbox:
        return (0, 0, img.width, img.height)
    l, t, r, b = bbox
    pad = 35
    return (max(0, l - pad), max(0, t - pad), min(img.width, r + pad), min(img.height, b + pad))


def crop_fit(path: Path) -> None:
    img = Image.open(path).convert("RGB")
    crop = img.crop(content_bbox(img))
    max_w, max_h = 2100, 1180
    scale = min(max_w / crop.width, max_h / crop.height)
    resized = crop.resize((int(crop.width * scale), int(crop.height * scale)), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (2200, resized.height + 70), "white")
    canvas.paste(resized, ((2200 - resized.width) // 2, 35))
    canvas.save(path, "PNG", optimize=True)


def target_from_rel(target: str) -> str:
    if target.startswith("word/"):
        return target
    if target.startswith("../"):
        return "word/" + target[3:]
    return "word/" + target


def patch_docx_media() -> None:
    for i in range(1, 17):
        crop_fit(FIG_DIR / f"image{i}.png")
    # image17 and image18 are generated by apply_user_requested_cleanup.py and are already clean mono plots.
    shutil.copyfile(BASE / "generated_figures_bw" / "image17.png", FIG_DIR / "image17.png")
    shutil.copyfile(BASE / "generated_figures_bw" / "image18.png", FIG_DIR / "image18.png")
    replacements = {f"word/media/image{i}.png": FIG_DIR / f"image{i}.png" for i in range(1, 19)}
    tmp = BASE / "thesis_final_line_tmp.docx"
    with ZipFile(DOCX, "r") as zin:
        rels_xml = etree.fromstring(zin.read("word/_rels/document.xml.rels"))
        rel_map = {rel.get("Id"): target_from_rel(rel.get("Target")) for rel in rels_xml}
        doc_xml = etree.fromstring(zin.read("word/document.xml"))
        sizes = {}
        for media, path in replacements.items():
            with Image.open(path) as im:
                sizes[media] = im.size
        for drawing in doc_xml.xpath("//w:drawing", namespaces=NS):
            blips = drawing.xpath(".//a:blip/@r:embed", namespaces=NS)
            if not blips:
                continue
            media = rel_map.get(blips[0])
            if media not in sizes:
                continue
            width_px, height_px = sizes[media]
            extents = drawing.xpath(".//wp:extent", namespaces=NS)
            if not extents:
                continue
            cx = int(extents[0].get("cx"))
            cy = int(cx * height_px / width_px)
            extents[0].set("cy", str(cy))
            for a_ext in drawing.xpath(".//pic:spPr/a:xfrm/a:ext", namespaces=NS):
                a_ext.set("cx", str(cx))
                a_ext.set("cy", str(cy))
        with ZipFile(tmp, "w", ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == "word/document.xml":
                    zout.writestr(item, etree.tostring(doc_xml, xml_declaration=True, encoding="UTF-8", standalone=True))
                elif item.filename in replacements:
                    zout.writestr(item, replacements[item.filename].read_bytes())
                else:
                    zout.writestr(item, zin.read(item.filename))
    shutil.copyfile(tmp, DOCX)


def main() -> None:
    generate_diagrams()
    patch_docx_media()
    print(DOCX)


if __name__ == "__main__":
    main()
