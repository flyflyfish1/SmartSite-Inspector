# -*- coding: utf-8 -*-
from __future__ import annotations

import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from lxml import etree
from PIL import Image, ImageChops


BASE = Path(r"d:\bishe\output\doc")
FIG_DIR = BASE / "generated_figures"
SRC_DOCX = BASE / "thesis_final_ascii.docx"
OUT_DOCX = BASE / "thesis_final_ascii_resized.docx"

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def content_bbox(img: Image.Image) -> tuple[int, int, int, int]:
    # Drop the internal title bar drawn by the first revision; Word captions already label figures.
    work = img.crop((0, 105, img.width, img.height)).convert("RGB")
    bg = Image.new("RGB", work.size, "white")
    diff = ImageChops.difference(work, bg).convert("L")
    # Treat very light antialiasing/noise as background.
    mask = diff.point(lambda p: 255 if p > 12 else 0)
    bbox = mask.getbbox()
    if not bbox:
        return (0, 0, img.width, img.height)
    l, t, r, b = bbox
    pad = 45
    return (max(0, l - pad), max(105, t + 105 - pad), min(img.width, r + pad), min(img.height, b + 105 + pad))


def crop_and_fit(path: Path) -> None:
    img = Image.open(path).convert("RGB")
    bbox = content_bbox(img)
    crop = img.crop(bbox)
    max_w = 2100
    max_h = 1180
    scale = min(max_w / crop.width, max_h / crop.height)
    new_w = max(1, int(crop.width * scale))
    new_h = max(1, int(crop.height * scale))
    resized = crop.resize((new_w, new_h), Image.Resampling.LANCZOS)
    canvas_h = new_h + 90
    canvas = Image.new("RGB", (2200, canvas_h), "white")
    canvas.paste(resized, ((2200 - new_w) // 2, 45))
    canvas.save(path, "PNG", optimize=True)


def prepare_images() -> dict[str, Path]:
    replacements: dict[str, Path] = {}
    for i in range(1, 17):
        path = FIG_DIR / f"image{i}.png"
        crop_and_fit(path)
        replacements[f"word/media/image{i}.png"] = path
    # Keep training curves at their native 2:1 aspect and update extents accordingly.
    for i in (17, 18):
        replacements[f"word/media/image{i}.png"] = FIG_DIR / f"image{i}.png"
    return replacements


def target_from_rel(target: str) -> str:
    if target.startswith("word/"):
        return target
    if target.startswith("../"):
        return "word/" + target[3:]
    return "word/" + target


def patch_docx(replacements: dict[str, Path]) -> None:
    with ZipFile(SRC_DOCX, "r") as zin:
        rels_xml = etree.fromstring(zin.read("word/_rels/document.xml.rels"))
        rel_map = {rel.get("Id"): target_from_rel(rel.get("Target")) for rel in rels_xml}
        doc_xml = etree.fromstring(zin.read("word/document.xml"))

        image_sizes = {}
        for media, path in replacements.items():
            im = Image.open(path)
            image_sizes[media] = im.size

        for drawing in doc_xml.xpath("//w:drawing", namespaces=NS):
            blips = drawing.xpath(".//a:blip/@r:embed", namespaces=NS)
            if not blips:
                continue
            media = rel_map.get(blips[0])
            if media not in image_sizes:
                continue
            width_px, height_px = image_sizes[media]
            extents = drawing.xpath(".//wp:extent", namespaces=NS)
            if not extents:
                continue
            wp_extent = extents[0]
            cx = int(wp_extent.get("cx"))
            cy = int(cx * height_px / width_px)
            wp_extent.set("cy", str(cy))
            for a_ext in drawing.xpath(".//pic:spPr/a:xfrm/a:ext", namespaces=NS):
                a_ext.set("cx", str(cx))
                a_ext.set("cy", str(cy))

        with ZipFile(OUT_DOCX, "w", ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                if item.filename == "word/document.xml":
                    zout.writestr(item, etree.tostring(doc_xml, xml_declaration=True, encoding="UTF-8", standalone=True))
                elif item.filename in replacements:
                    zout.writestr(item, replacements[item.filename].read_bytes())
                else:
                    zout.writestr(item, zin.read(item.filename))


def main() -> None:
    replacements = prepare_images()
    patch_docx(replacements)
    shutil.copyfile(OUT_DOCX, SRC_DOCX)
    print(SRC_DOCX)


if __name__ == "__main__":
    main()
