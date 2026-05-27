# -*- coding: utf-8 -*-
from __future__ import annotations

import csv
import math
import shutil
import textwrap
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import matplotlib.pyplot as plt
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from PIL import Image, ImageDraw, ImageFont


BASE = Path(r"d:\bishe\output\doc")
SRC_DOCX = BASE / "thesis_work.docx"
TEXT_DOCX = BASE / "thesis_text_updated.docx"
FINAL_DOCX = BASE / "毕业论文-修订完善版-杨鹏飞.docx"
FIG_DIR = BASE / "generated_figures"

FONT_REG = Path(r"C:\Windows\Fonts\NotoSansSC-VF.ttf")
FONT_BOLD = Path(r"C:\Windows\Fonts\simhei.ttf")
FONT_SERIF = Path(r"C:\Windows\Fonts\simsunb.ttf")


def fnt(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold else FONT_REG
    if not path.exists():
        path = Path(r"C:\Windows\Fonts\simhei.ttf")
    return ImageFont.truetype(str(path), size=size)


FONT_TITLE = fnt(48, True)
FONT_H1 = fnt(35, True)
FONT_H2 = fnt(29, True)
FONT_BODY = fnt(25)
FONT_SMALL = fnt(22)
FONT_TINY = fnt(19)

PALETTE = {
    "ink": (42, 53, 71),
    "muted": (103, 116, 137),
    "line": (93, 109, 130),
    "blue": (217, 232, 252),
    "blue2": (185, 213, 248),
    "green": (217, 238, 226),
    "green2": (177, 218, 193),
    "orange": (255, 232, 202),
    "orange2": (246, 196, 127),
    "red": (253, 224, 224),
    "red2": (239, 160, 160),
    "purple": (232, 224, 248),
    "gray": (245, 247, 250),
    "gray2": (225, 230, 237),
    "yellow": (255, 244, 196),
}


def new_canvas(title: str, size: tuple[int, int] = (2200, 1350)) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, size[0], 92], fill=(247, 250, 253))
    draw.line([0, 92, size[0], 92], fill=(218, 226, 236), width=3)
    draw.text((88, 28), title, font=FONT_TITLE, fill=PALETTE["ink"])
    return img, draw


def wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines: list[str] = []
    current = ""
    for ch in text:
        trial = current + ch
        if draw_text_width(trial, font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = ch
    if current:
        lines.append(current)
    return lines


def draw_text_width(text: str, font: ImageFont.FreeTypeFont) -> float:
    return font.getlength(text)


def centered_text(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int] = PALETTE["ink"],
    line_gap: int = 8,
) -> None:
    x, y, w, h = box
    lines = []
    for part in text.split("\n"):
        lines.extend(wrap_text(part, font, max(20, w - 30)))
    line_h = font.size + line_gap
    total_h = line_h * len(lines) - line_gap
    cy = y + (h - total_h) / 2
    for line in lines:
        tx = x + (w - draw_text_width(line, font)) / 2
        draw.text((tx, cy), line, font=font, fill=fill)
        cy += line_h


def left_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    text: str,
    font: ImageFont.FreeTypeFont,
    width: int,
    fill: tuple[int, int, int] = PALETTE["ink"],
    line_gap: int = 8,
) -> None:
    x, y = xy
    for paragraph in text.split("\n"):
        for line in wrap_text(paragraph, font, width):
            draw.text((x, y), line, font=font, fill=fill)
            y += font.size + line_gap


def rounded_box(
    draw: ImageDraw.ImageDraw,
    xywh: tuple[int, int, int, int],
    text: str,
    fill: tuple[int, int, int],
    outline: tuple[int, int, int] = PALETTE["line"],
    font: ImageFont.FreeTypeFont = FONT_BODY,
    radius: int = 26,
    width: int = 3,
) -> None:
    x, y, w, h = xywh
    draw.rounded_rectangle([x + 8, y + 10, x + w + 8, y + h + 10], radius=radius, fill=(232, 236, 242))
    draw.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=fill, outline=outline, width=width)
    centered_text(draw, (x, y, w, h), text, font)


def plain_box(
    draw: ImageDraw.ImageDraw,
    xywh: tuple[int, int, int, int],
    text: str,
    fill: tuple[int, int, int] = (255, 255, 255),
    outline: tuple[int, int, int] = PALETTE["line"],
    font: ImageFont.FreeTypeFont = FONT_SMALL,
    width: int = 3,
) -> None:
    x, y, w, h = xywh
    draw.rectangle([x, y, x + w, y + h], fill=fill, outline=outline, width=width)
    centered_text(draw, (x, y, w, h), text, font)


def diamond(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    w: int,
    h: int,
    text: str,
    fill: tuple[int, int, int] = PALETTE["yellow"],
) -> None:
    pts = [(cx, cy - h // 2), (cx + w // 2, cy), (cx, cy + h // 2), (cx - w // 2, cy)]
    draw.polygon(pts, fill=fill, outline=PALETTE["line"])
    draw.line(pts + [pts[0]], fill=PALETTE["line"], width=3)
    centered_text(draw, (cx - w // 2 + 18, cy - h // 2 + 12, w - 36, h - 24), text, FONT_SMALL)


def arrow(
    draw: ImageDraw.ImageDraw,
    p1: tuple[int, int],
    p2: tuple[int, int],
    color: tuple[int, int, int] = PALETTE["line"],
    width: int = 5,
    dashed: bool = False,
) -> None:
    x1, y1 = p1
    x2, y2 = p2
    if dashed:
        steps = max(1, int(math.dist(p1, p2) // 26))
        for i in range(0, steps, 2):
            sx = x1 + (x2 - x1) * i / steps
            sy = y1 + (y2 - y1) * i / steps
            ex = x1 + (x2 - x1) * min(i + 1, steps) / steps
            ey = y1 + (y2 - y1) * min(i + 1, steps) / steps
            draw.line([sx, sy, ex, ey], fill=color, width=width)
    else:
        draw.line([p1, p2], fill=color, width=width)
    ang = math.atan2(y2 - y1, x2 - x1)
    length = 22
    a1 = ang + math.pi * 0.82
    a2 = ang - math.pi * 0.82
    pts = [(x2, y2), (x2 + length * math.cos(a1), y2 + length * math.sin(a1)), (x2 + length * math.cos(a2), y2 + length * math.sin(a2))]
    draw.polygon(pts, fill=color)


def cylinder(draw: ImageDraw.ImageDraw, xywh: tuple[int, int, int, int], text: str, fill: tuple[int, int, int]) -> None:
    x, y, w, h = xywh
    draw.rectangle([x, y + 30, x + w, y + h - 30], fill=fill, outline=PALETTE["line"], width=3)
    draw.ellipse([x, y, x + w, y + 60], fill=fill, outline=PALETTE["line"], width=3)
    draw.arc([x, y + h - 60, x + w, y + h], 0, 180, fill=PALETTE["line"], width=3)
    centered_text(draw, (x + 20, y + 34, w - 40, h - 48), text, FONT_SMALL)


def save(img: Image.Image, name: str) -> Path:
    path = FIG_DIR / name
    img.save(path, "PNG", optimize=True)
    return path


def figure_1() -> None:
    img, d = new_canvas("车间安全智能监控系统总体/分层架构")
    layers = [
        ("展示交互层", ["指挥总览", "实时监控", "事件处置", "统计分析"]),
        ("接口服务层", ["FastAPI", "鉴权与会话", "设备接口", "模型接口"]),
        ("算法推理层", ["YOLOv8 检测", "ByteTrack 跟踪", "电子围栏", "烟火双模式"]),
        ("数据通知层", ["MySQL", "截图文件", "邮件通知", "审计日志"]),
        ("运维治理层", ["健康检查", "模型版本", "灰度/回滚", "误报反馈"]),
    ]
    y = 150
    for idx, (name, modules) in enumerate(layers):
        fill = [PALETTE["blue"], PALETTE["green"], PALETTE["orange"], PALETTE["purple"], PALETTE["gray"]][idx]
        rounded_box(d, (95, y, 260, 142), name, fill, font=FONT_H2)
        x = 430
        for m in modules:
            rounded_box(d, (x, y + 28, 315, 88), m, (255, 255, 255), font=FONT_BODY, radius=20)
            x += 380
        if idx < len(layers) - 1:
            arrow(d, (1120, y + 142), (1120, y + 204), width=4)
        y += 205
    left_text(d, (1420, 1160), "说明：各层通过接口和数据契约解耦，\n算法结果不会直接等同于最终告警。", FONT_SMALL, 650, fill=PALETTE["muted"])
    save(img, "image1.png")


def figure_2() -> None:
    img, d = new_canvas("系统业务流程图（泳道视图）")
    lanes = ["管理员/用户", "前端页面", "后端服务", "算法模块", "数据与通知"]
    x0, y0, w, h = 100, 150, 400, 1010
    for i, lane in enumerate(lanes):
        x = x0 + i * w
        d.rectangle([x, y0, x + w, y0 + h], fill=(250, 252, 255) if i % 2 == 0 else (246, 249, 253), outline=(214, 222, 233), width=2)
        d.rectangle([x, y0, x + w, y0 + 68], fill=(230, 238, 249), outline=(214, 222, 233), width=2)
        centered_text(d, (x, y0, w, 68), lane, FONT_H2)
    steps = [
        (0, 250, "登录\n选择视频源"),
        (1, 250, "加载监控页\n绘制围栏"),
        (2, 250, "校验Token\n启动任务"),
        (3, 250, "读取帧\n目标检测"),
        (3, 430, "跟踪与\n时序确认"),
        (2, 610, "生成告警\n事件聚合"),
        (4, 610, "入库/截图\n邮件通知"),
        (1, 790, "刷新列表\n展示统计"),
        (0, 790, "处置/复查\n关闭事件"),
    ]
    centers = []
    for lane, y, txt in steps:
        x = x0 + lane * w + 65
        rounded_box(d, (x, y, 270, 110), txt, (255, 255, 255), font=FONT_SMALL, radius=20)
        centers.append((x + 270, y + 55))
    pts = [(x0 + lane * w + 335, y + 55) for lane, y, _ in steps]
    for a, b in zip(pts[:-1], pts[1:]):
        arrow(d, a, (b[0] - 270, b[1]), width=4)
    save(img, "image2.png")


def figure_3() -> None:
    img, d = new_canvas("系统功能模块结构图")
    rounded_box(d, (825, 165, 550, 125), "车间安全智能监控系统", PALETTE["blue2"], font=FONT_H1)
    groups = [
        ("监控接入", ["摄像头接入", "离线图片/视频", "多路预览"], (170, 385), PALETTE["blue"]),
        ("智能识别", ["安全帽/工服", "烟火检测", "模型切换"], (670, 385), PALETTE["green"]),
        ("规则判断", ["电子围栏", "时序平滑", "告警去重"], (1170, 385), PALETTE["orange"]),
        ("业务闭环", ["告警记录", "事件处置", "整改复查"], (1670, 385), PALETTE["purple"]),
        ("平台支撑", ["鉴权接口", "MySQL", "统计分析"], (420, 820), PALETTE["gray"]),
        ("运维治理", ["健康检查", "审计日志", "模型反馈"], (1280, 820), PALETTE["yellow"]),
    ]
    for title, items, (x, y), fill in groups:
        rounded_box(d, (x, y, 360, 88), title, fill, font=FONT_H2)
        for j, item in enumerate(items):
            rounded_box(d, (x, y + 120 + j * 86, 360, 64), item, (255, 255, 255), font=FONT_SMALL, radius=16)
        arrow(d, (1100, 290), (x + 180, y), width=4, dashed=True)
    save(img, "image3.png")


def figure_4() -> None:
    img, d = new_canvas("系统用例图")
    d.rounded_rectangle([500, 165, 1700, 1115], radius=36, fill=(251, 253, 255), outline=PALETTE["line"], width=4)
    centered_text(d, (850, 185, 500, 60), "系统边界：车间安全智能监控平台", FONT_H2)
    actors = [("安全管理员", 190, 380), ("车间值班员", 190, 760), ("系统维护员", 1840, 380), ("外部通知服务", 1840, 760)]
    for name, x, y in actors:
        d.ellipse([x - 30, y - 92, x + 30, y - 32], outline=PALETTE["ink"], width=4)
        d.line([x, y - 32, x, y + 70], fill=PALETTE["ink"], width=4)
        d.line([x - 70, y + 8, x + 70, y + 8], fill=PALETTE["ink"], width=4)
        d.line([x, y + 70, x - 60, y + 150], fill=PALETTE["ink"], width=4)
        d.line([x, y + 70, x + 60, y + 150], fill=PALETTE["ink"], width=4)
        centered_text(d, (x - 130, y + 170, 260, 58), name, FONT_SMALL)
    usecases = [
        ("登录鉴权", 650, 300), ("实时监控", 1010, 300), ("绘制电子围栏", 1370, 300),
        ("查看告警", 650, 560), ("处置事件", 1010, 560), ("统计分析", 1370, 560),
        ("模型切换", 650, 820), ("设备管理", 1010, 820), ("邮件通知", 1370, 820),
    ]
    for text, x, y in usecases:
        d.ellipse([x - 145, y - 62, x + 145, y + 62], fill=(255, 255, 255), outline=PALETTE["line"], width=3)
        centered_text(d, (x - 125, y - 42, 250, 84), text, FONT_SMALL)
    for x2, y2 in [(650, 300), (1010, 300), (1370, 300), (650, 560), (1010, 560), (1370, 560)]:
        d.line([(250, 520), (x2 - 145, y2)], fill=PALETTE["line"], width=3)
    for x2, y2 in [(650, 300), (1010, 300), (650, 560), (1010, 560)]:
        d.line([(250, 900), (x2 - 145, y2)], fill=PALETTE["line"], width=3)
    for x2, y2 in [(650, 820), (1010, 820), (1370, 560)]:
        d.line([(1840, 520), (x2 + 145, y2)], fill=PALETTE["line"], width=3)
    d.line([(1840, 900), (1515, 820)], fill=PALETTE["line"], width=3)
    save(img, "image4.png")


def figure_5() -> None:
    img, d = new_canvas("数据流图")
    rounded_box(d, (90, 260, 300, 110), "视频流/离线文件", PALETTE["blue"], font=FONT_BODY)
    rounded_box(d, (90, 610, 300, 110), "管理员操作", PALETTE["blue"], font=FONT_BODY)
    rounded_box(d, (520, 240, 340, 120), "1. 视频采集与\n帧预处理", PALETTE["green"], font=FONT_SMALL)
    rounded_box(d, (970, 240, 340, 120), "2. 模型推理与\n目标跟踪", PALETTE["green"], font=FONT_SMALL)
    diamond(d, 1520, 300, 285, 150, "是否满足\n规则阈值")
    rounded_box(d, (1710, 240, 350, 120), "3. 告警生成\n事件聚合", PALETTE["orange"], font=FONT_SMALL)
    rounded_box(d, (520, 610, 340, 120), "4. 规则配置\n围栏管理", PALETTE["purple"], font=FONT_SMALL)
    cylinder(d, (990, 585, 320, 160), "规则库\n设备台账", PALETTE["gray"])
    cylinder(d, (1510, 585, 320, 160), "告警库\n事件库", PALETTE["gray"])
    rounded_box(d, (1710, 850, 350, 120), "页面展示\n邮件通知", PALETTE["red"], font=FONT_SMALL)
    arrow(d, (390, 315), (520, 300))
    arrow(d, (860, 300), (970, 300))
    arrow(d, (1310, 300), (1378, 300))
    arrow(d, (1663, 300), (1710, 300))
    arrow(d, (1860, 360), (1670, 585))
    arrow(d, (1670, 745), (1850, 850))
    arrow(d, (390, 665), (520, 670))
    arrow(d, (860, 670), (990, 665))
    arrow(d, (1150, 585), (1150, 360), dashed=True)
    save(img, "image5.png")


def figure_6() -> None:
    img, d = new_canvas("违规检测处理流程图")
    items = [
        ("开始", 160, 210, PALETTE["gray"]),
        ("读取视频帧", 470, 210, PALETTE["blue"]),
        ("YOLOv8\n目标检测", 805, 210, PALETTE["green"]),
        ("ByteTrack\n目标关联", 1140, 210, PALETTE["green"]),
        ("围栏/类别\n规则判断", 1475, 210, PALETTE["orange"]),
    ]
    for text, x, y, fill in items:
        rounded_box(d, (x, y, 245, 100), text, fill, font=FONT_SMALL)
    for i in range(len(items) - 1):
        arrow(d, (items[i][1] + 245, 260), (items[i + 1][1], 260))
    diamond(d, 1780, 260, 280, 150, "连续帧\n达到阈值?")
    arrow(d, (1595 + 125, 260), (1640, 260))
    rounded_box(d, (1615, 505, 330, 100), "生成告警\n保存截图", PALETTE["red"], font=FONT_SMALL)
    arrow(d, (1780, 335), (1780, 505))
    rounded_box(d, (1185, 505, 300, 100), "告警去重\n事件聚合", PALETTE["purple"], font=FONT_SMALL)
    arrow(d, (1615, 555), (1485, 555))
    rounded_box(d, (760, 505, 300, 100), "人工复核\n处置记录", PALETTE["gray"], font=FONT_SMALL)
    arrow(d, (1185, 555), (1060, 555))
    rounded_box(d, (380, 505, 260, 100), "低置信度\n进入反馈池", PALETTE["yellow"], font=FONT_SMALL)
    arrow(d, (760, 555), (640, 555), dashed=True)
    arrow(d, (1780, 185), (1780, 120), dashed=True)
    left_text(d, (1640, 112), "否：继续采样，\n避免单帧误报", FONT_TINY, 360, fill=PALETTE["muted"])
    save(img, "image6.png")


def figure_7() -> None:
    img, d = new_canvas("告警联动时序图")
    names = ["摄像头", "检测线程", "告警管理器", "MySQL", "前端页面", "管理员"]
    xs = [180, 520, 860, 1200, 1540, 1880]
    for x, name in zip(xs, names):
        rounded_box(d, (x - 125, 150, 250, 72), name, PALETTE["blue"], font=FONT_SMALL)
        d.line([x, 222, x, 1110], fill=(170, 182, 198), width=3)
    messages = [
        (0, 1, 310, "1 采集视频帧"),
        (1, 2, 430, "2 触发告警候选"),
        (2, 3, 550, "3 写入告警与截图路径"),
        (2, 4, 670, "4 推送最新状态"),
        (4, 5, 790, "5 页面提示/确认"),
        (5, 2, 910, "6 处置意见回传"),
        (2, 3, 1030, "7 更新事件状态"),
    ]
    for a, b, y, text in messages:
        arrow(d, (xs[a], y), (xs[b], y), width=4)
        d.text((min(xs[a], xs[b]) + 20, y - 38), text, font=FONT_TINY, fill=PALETTE["ink"])
    save(img, "image7.png")


def figure_8() -> None:
    img, d = new_canvas("数据库实体关系图")
    tables = [
        ("devices\nid\nname\nsource\narea", 150, 200),
        ("rules\nid\ndevice_id\ntype\nthreshold", 150, 555),
        ("alerts\nid\ndevice_id\nrule_id\nimage_path", 650, 360),
        ("events\nid\nalert_id\nstatus\nowner", 1130, 360),
        ("rectifications\nid\nevent_id\naction\nresult", 1600, 215),
        ("reviews\nid\nevent_id\nreviewer\nclosed_at", 1600, 600),
        ("model_versions\nid\nname\nscene\nstatus", 650, 800),
        ("experiment_logs\nid\nmodel_id\nmetrics\ncreated_at", 1130, 800),
    ]
    centers = {}
    for name, x, y in tables:
        head, *fields = name.split("\n")
        plain_box(d, (x, y, 350, 72), head, fill=PALETTE["blue2"], font=FONT_H2)
        for i, field in enumerate(fields):
            plain_box(d, (x, y + 72 + i * 54, 350, 54), field, fill=(255, 255, 255), font=FONT_TINY, width=2)
        centers[head] = (x + 175, y + 72 + len(fields) * 27)
    def link(a: str, b: str, label: str) -> None:
        arrow(d, centers[a], centers[b], width=3)
        mx = (centers[a][0] + centers[b][0]) // 2
        my = (centers[a][1] + centers[b][1]) // 2
        d.rounded_rectangle([mx - 50, my - 24, mx + 50, my + 24], radius=12, fill="white", outline=PALETTE["gray2"])
        centered_text(d, (mx - 45, my - 20, 90, 40), label, FONT_TINY)
    link("devices", "rules", "1:N")
    link("devices", "alerts", "1:N")
    link("rules", "alerts", "1:N")
    link("alerts", "events", "1:1")
    link("events", "rectifications", "1:N")
    link("events", "reviews", "1:N")
    link("model_versions", "experiment_logs", "1:N")
    save(img, "image8.png")


def figure_9() -> None:
    img, d = new_canvas("系统部署示意图")
    blocks = [
        ("浏览器/管理端\nHTML/CSS/JS\nECharts", 115, 320, PALETTE["blue"]),
        ("应用服务\nFastAPI\n鉴权/接口/调度", 535, 320, PALETTE["green"]),
        ("算法环境\nYOLOv8\nByteTrack/OpenCV", 955, 320, PALETTE["orange"]),
        ("数据存储\nMySQL\n截图/模型文件", 1375, 320, PALETTE["purple"]),
        ("外部服务\nSMTP邮件\n企业通知接口", 1795, 320, PALETTE["red"]),
    ]
    for text, x, y, fill in blocks:
        rounded_box(d, (x, y, 300, 190), text, fill, font=FONT_SMALL)
    for i in range(len(blocks) - 1):
        arrow(d, (blocks[i][1] + 300, 415), (blocks[i + 1][1], 415), width=5)
    d.rounded_rectangle([450, 680, 1710, 1000], radius=32, fill=(249, 251, 254), outline=PALETTE["line"], width=3)
    centered_text(d, (470, 700, 1220, 60), "运行环境：Windows / Python / PyTorch / Ultralytics / OpenCV", FONT_H2)
    left_text(d, (520, 800), "部署说明：前端通过 REST/MJPEG 与后端交互；算法服务从本地权重加载模型；\n告警记录、事件状态和模型版本写入数据库，图片证据保存为文件路径。", FONT_BODY, 1120)
    save(img, "image9.png")


def figure_10() -> None:
    img, d = new_canvas("多摄像头运行管理图")
    for i, name in enumerate(["入口摄像头", "仓储摄像头", "焊接区摄像头", "临时视频源"]):
        rounded_box(d, (115, 205 + i * 210, 300, 105), name, PALETTE["blue"], font=FONT_SMALL)
        arrow(d, (415, 257 + i * 210), (690, 590), width=4)
    rounded_box(d, (690, 500, 390, 180), "MultiCameraManager\n设备台账 + 运行实例映射", PALETTE["green"], font=FONT_SMALL)
    branches = [
        ("独立检测线程", 1260, 230),
        ("帧缓存/预览接口", 1260, 450),
        ("状态监测", 1260, 670),
        ("告警来源绑定", 1260, 890),
    ]
    for text, x, y in branches:
        rounded_box(d, (x, y, 340, 115), text, PALETTE["orange"], font=FONT_SMALL)
        arrow(d, (1080, 590), (1260, y + 58), width=4)
    rounded_box(d, (1750, 450, 290, 170), "前端按设备\n切换预览与\n查看告警", PALETTE["purple"], font=FONT_SMALL)
    for _, x, y in branches:
        arrow(d, (x + 340, y + 58), (1750, 535), width=3, dashed=True)
    save(img, "image10.png")


def figure_11() -> None:
    img, d = new_canvas("模型治理闭环图")
    cx, cy, r = 1100, 660, 390
    stages = [
        "样本采集", "误报诊断", "数据清洗", "回训计划", "验证评估", "发布审批", "灰度上线", "监控反馈"
    ]
    pts = []
    for i, s in enumerate(stages):
        ang = -math.pi / 2 + i * 2 * math.pi / len(stages)
        x = int(cx + r * math.cos(ang))
        y = int(cy + r * math.sin(ang))
        pts.append((x, y))
        rounded_box(d, (x - 135, y - 48, 270, 96), s, [PALETTE["blue"], PALETTE["green"], PALETTE["orange"], PALETTE["purple"]][i % 4], font=FONT_SMALL)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        arrow(d, a, b, width=4)
    rounded_box(d, (880, 560, 440, 190), "模型版本库\n记录权重、指标、适用场景\n支持回滚与审计", PALETTE["gray"], font=FONT_SMALL)
    left_text(d, (140, 1080), "闭环目的：把低置信度、人工驳回和真实漏检样本纳入后续迭代，避免一次训练结果被永久化。", FONT_SMALL, 1900, fill=PALETTE["muted"])
    save(img, "image11.png")


def figure_12() -> None:
    img, d = new_canvas("事件状态转换图")
    states = [("待确认", 150), ("已确认", 470), ("处理中", 790), ("已整改", 1110), ("复查通过", 1430), ("已关闭", 1750)]
    y = 420
    for text, x in states:
        rounded_box(d, (x, y, 250, 110), text, PALETTE["blue"], font=FONT_SMALL)
    for (_, x1), (_, x2) in zip(states[:-1], states[1:]):
        arrow(d, (x1 + 250, y + 55), (x2, y + 55), width=4)
    rounded_box(d, (700, 720, 310, 105), "误报驳回", PALETTE["yellow"], font=FONT_SMALL)
    rounded_box(d, (1180, 720, 310, 105), "整改不合格\n退回处理", PALETTE["red"], font=FONT_SMALL)
    arrow(d, (595, y + 110), (855, 720), width=4)
    arrow(d, (1305, y + 110), (1335, 720), width=4)
    arrow(d, (1335, 720), (915, y + 110), width=4, dashed=True)
    left_text(d, (210, 960), "状态设计强调“识别结果”与“管理事件”的区分：只有经过确认和处置的风险才进入闭环统计。", FONT_BODY, 1780, fill=PALETTE["muted"])
    save(img, "image12.png")


def figure_13() -> None:
    img, d = new_canvas("系统测试流程图")
    steps = [
        ("测试计划", "明确接口、页面、算法链路与业务闭环覆盖范围"),
        ("用例设计", "按正常、异常、边界输入设计用例"),
        ("执行测试", "接口请求、页面操作、视频流与离线检测验证"),
        ("缺陷修复", "定位日志、复现问题、回归验证"),
        ("结果归档", "记录通过情况、遗留风险和改进方向"),
    ]
    x = 130
    for i, (title, desc) in enumerate(steps):
        rounded_box(d, (x, 290, 330, 115), title, [PALETTE["blue"], PALETTE["green"], PALETTE["orange"], PALETTE["purple"], PALETTE["gray"]][i], font=FONT_H2)
        plain_box(d, (x, 450, 330, 160), desc, fill=(255, 255, 255), font=FONT_TINY)
        if i < len(steps) - 1:
            arrow(d, (x + 330, 350), (x + 410, 350), width=5)
        x += 410
    categories = [("接口测试", "鉴权、设备、告警、模型"), ("页面测试", "监控、表格、统计图"), ("算法链路", "检测、跟踪、围栏、截图"), ("业务闭环", "确认、整改、复查、审计")]
    x = 270
    for title, desc in categories:
        rounded_box(d, (x, 820, 360, 100), title, PALETTE["yellow"], font=FONT_H2)
        centered_text(d, (x + 20, 940, 320, 90), desc, FONT_SMALL, fill=PALETTE["muted"])
        x += 450
    save(img, "image13.png")


def figure_14() -> None:
    img, d = new_canvas("组件关系图")
    cols = [
        ("前端组件", ["页面路由", "视频预览", "设备控制", "图表渲染"], 150),
        ("API组件", ["鉴权接口", "设备接口", "告警接口", "模型接口"], 600),
        ("核心服务", ["VideoDetector", "MultiCameraManager", "AlertManager", "IncidentScheduler"], 1050),
        ("数据/外部", ["MySQL", "截图文件", "模型权重", "SMTP通知"], 1500),
    ]
    for title, items, x in cols:
        rounded_box(d, (x, 190, 350, 82), title, PALETTE["blue2"], font=FONT_H2)
        for i, item in enumerate(items):
            rounded_box(d, (x, 320 + i * 120, 350, 78), item, (255, 255, 255), font=FONT_SMALL, radius=16)
    for x in [500, 950, 1400]:
        for y in [360, 480, 600, 720]:
            arrow(d, (x, y), (x + 90, y), width=3)
    left_text(d, (145, 1060), "组件边界：前端只通过接口访问业务能力；核心服务封装视频、模型和告警逻辑；数据层保存可追溯证据。", FONT_SMALL, 1800, fill=PALETTE["muted"])
    save(img, "image14.png")


def figure_15() -> None:
    img, d = new_canvas("运维维护流程图")
    rounded_box(d, (150, 260, 270, 95), "发起维护请求", PALETTE["blue"], font=FONT_SMALL)
    rounded_box(d, (540, 260, 270, 95), "dry-run预演", PALETTE["green"], font=FONT_SMALL)
    diamond(d, 1020, 308, 250, 140, "是否高风险")
    rounded_box(d, (1240, 175, 300, 95), "显式确认\nconfirm_high_risk", PALETTE["yellow"], font=FONT_SMALL)
    rounded_box(d, (1240, 420, 300, 95), "普通维护\n直接执行", PALETTE["gray"], font=FONT_SMALL)
    rounded_box(d, (1650, 300, 330, 105), "写入审计日志\n返回执行结果", PALETTE["purple"], font=FONT_SMALL)
    for p1, p2 in [((420, 308), (540, 308)), ((810, 308), (895, 308)), ((1145, 278), (1240, 223)), ((1145, 338), (1240, 468)), ((1540, 223), (1650, 335)), ((1540, 468), (1650, 365))]:
        arrow(d, p1, p2, width=4)
    rounded_box(d, (760, 760, 680, 130), "异常处理：失败不改变业务数据，保留日志、原因和回滚建议", PALETTE["red"], font=FONT_BODY)
    arrow(d, (1815, 405), (1100, 760), dashed=True, width=4)
    save(img, "image15.png")


def figure_16() -> None:
    img, d = new_canvas("区域风险热力计算图")
    inputs = [("轨迹点", 160, 250), ("事件等级", 160, 470), ("行为标签", 160, 690), ("停留时间", 160, 910)]
    for text, x, y in inputs:
        rounded_box(d, (x, y, 270, 90), text, PALETTE["blue"], font=FONT_SMALL)
        arrow(d, (430, y + 45), (710, 575), width=4)
    rounded_box(d, (710, 485, 390, 180), "网格化空间聚合\n风险评分 R = 频次 x 权重 x 持续时间", PALETTE["green"], font=FONT_SMALL)
    rounded_box(d, (1240, 500, 310, 150), "风险等级映射\n低/中/高", PALETTE["orange"], font=FONT_SMALL)
    arrow(d, (1100, 575), (1240, 575), width=5)
    grid_x, grid_y, cell = 1680, 360, 68
    colors = [(236, 246, 229), (255, 238, 186), (247, 194, 131), (232, 112, 100)]
    heat = [
        [0, 0, 1, 1, 0, 0],
        [0, 1, 2, 2, 1, 0],
        [1, 2, 3, 3, 2, 1],
        [0, 1, 2, 3, 3, 1],
        [0, 0, 1, 2, 2, 1],
        [0, 0, 0, 1, 1, 0],
    ]
    for r, row in enumerate(heat):
        for c, val in enumerate(row):
            d.rectangle([grid_x + c * cell, grid_y + r * cell, grid_x + (c + 1) * cell, grid_y + (r + 1) * cell], fill=colors[val], outline=(160, 170, 180), width=2)
    centered_text(d, (1595, 800, 600, 70), "区域风险热力图", FONT_H2)
    arrow(d, (1550, 575), (1680, 575), width=5)
    save(img, "image16.png")


def read_results_csv(path: Path) -> dict[str, list[float]]:
    data: dict[str, list[float]] = {}
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            for k, v in row.items():
                try:
                    data.setdefault(k.strip(), []).append(float(v))
                except Exception:
                    pass
    return data


def plot_training_curve(csv_path: Path, out_name: str, title: str, note: str) -> None:
    data = read_results_csv(csv_path)
    epochs = data.get("epoch", list(range(1, len(next(iter(data.values()))) + 1)))
    plt.rcParams["font.sans-serif"] = ["Noto Sans CJK SC", "SimHei", "Microsoft YaHei", "Arial Unicode MS"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, axes = plt.subplots(2, 4, figsize=(16, 8), dpi=150)
    series = [
        ("train/box_loss", "训练框损失"),
        ("train/cls_loss", "训练分类损失"),
        ("val/box_loss", "验证框损失"),
        ("val/cls_loss", "验证分类损失"),
        ("metrics/precision(B)", "Precision"),
        ("metrics/recall(B)", "Recall"),
        ("metrics/mAP50(B)", "mAP50"),
        ("metrics/mAP50-95(B)", "mAP50-95"),
    ]
    colors = ["#456990", "#456990", "#D96C06", "#D96C06", "#2A9D8F", "#2A9D8F", "#B45F06", "#7A5195"]
    for ax, (key, label), color in zip(axes.flat, series, colors):
        y = data.get(key, [])
        ax.plot(epochs[: len(y)], y, color=color, linewidth=2.2)
        ax.set_title(label, fontsize=12)
        ax.grid(True, alpha=0.25)
        if key.startswith("metrics"):
            ax.set_ylim(0, 1.02)
        ax.tick_params(labelsize=9)
    fig.suptitle(title, fontsize=18, fontweight="bold", y=0.98)
    fig.text(0.5, 0.02, note, ha="center", fontsize=11, color="#586174")
    fig.tight_layout(rect=[0.02, 0.05, 0.98, 0.94])
    fig.savefig(FIG_DIR / out_name, facecolor="white")
    plt.close(fig)


def generate_figures() -> dict[str, Path]:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    for fn in [figure_1, figure_2, figure_3, figure_4, figure_5, figure_6, figure_7, figure_8, figure_9, figure_10, figure_11, figure_12, figure_13, figure_14, figure_15, figure_16]:
        fn()
    plot_training_curve(
        Path(r"d:\bishe\runs\detect\workshop_safety_model6\results.csv"),
        "image17.png",
        "安全防护检测模型训练曲线",
        "指标来自保留的验证集 results.csv；mAP50=0.97046 表示 IoU=0.5 条件下的验证集均值AP，不等同于真实车间全场景准确率。",
    )
    plot_training_curve(
        Path(r"d:\bishe\runs\detect\runs\detect\fire_smoke_model\results.csv"),
        "image18.png",
        "烟火检测模型训练曲线",
        "烟火目标形态与背景干扰更复杂，验证集 Recall 和 mAP50-95 明显低于安全防护任务，论文按工程预警场景进行解释。",
    )
    return {f"word/media/image{i}.png": FIG_DIR / f"image{i}.png" for i in range(1, 19)}


def set_para(doc: Document, idx: int, text: str) -> None:
    para = doc.paragraphs[idx]
    para.text = text
    for run in para.runs:
        run.font.name = "宋体"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        run.font.size = Pt(10.5)


def insert_after(paragraph, text: str):
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    new_para = paragraph._parent.add_paragraph()
    new_para._p = new_p
    new_para.text = text
    for run in new_para.runs:
        run.font.name = "宋体"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        run.font.size = Pt(10.5)
    return new_para


def normalize_table_font(table) -> None:
    for row in table.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    run.font.name = "宋体"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = Pt(10)


def edit_document() -> None:
    doc = Document(str(SRC_DOCX))

    set_para(
        doc,
        23,
        "针对传统车间安全巡检依赖人工值守、实时性不足和误漏报较多的问题，本文设计并实现了一套基于YOLOv8的车间安全智能监控系统。系统以视频流为核心输入，融合安全帽与工服违规检测、电子围栏越界识别、烟火异常检测、邮件告警、历史记录查询、离线文件检测以及模型切换等功能，形成了从风险发现、规则判定、告警生成到事件留痕的完整业务闭环。论文的主要工作包括：第一，围绕车间安全监管场景构建集实时检测、电子围栏、告警处置和数据持久化于一体的软件系统；第二，在YOLOv8基础上引入P2小目标检测头与CBAM注意力机制，以增强远距离、小尺寸安全帽目标的特征表达能力；第三，针对烟火检测场景设计深度学习模型与HSV颜色分析相结合的双模式方案，提高模型权重缺失或复杂光照条件下的可用性；第四，结合ByteTrack跟踪、时序平滑和告警去重策略，将单帧检测结果转化为更稳定的业务事件。实验结果表明，安全防护检测模型在验证集上取得Precision 0.95653、Recall 0.93196、mAP50 0.97046和mAP50-95 0.79085；烟火检测模型取得Precision 0.78499、Recall 0.65343、mAP50 0.75072和mAP50-95 0.48211。需要强调的是，mAP50为特定验证集和IoU阈值下的检测指标，并不等同于真实车间全场景准确率。系统功能测试表明，系统能够较稳定地完成实时监控、违规识别、告警联动、历史查询、离线检测和模型切换任务，具有一定工程应用价值。同时，论文也对复杂光照、遮挡、小目标检测、多摄像头并发和实验日志完整性等限制进行了分析，为后续研究提供了改进方向。",
    )
    set_para(
        doc,
        27,
        "To address the limitations of traditional workshop safety inspection, including reliance on manual monitoring, insufficient timeliness, and unstable alerting results, this thesis designs and implements an intelligent workshop safety monitoring system based on YOLOv8. The system takes video streams as the main input and integrates helmet and workwear violation detection, electronic-fence intrusion judgment, fire and smoke detection, e-mail alerting, historical record query, offline file inspection, and model switching. The main contributions are as follows. First, a software system integrating real-time detection, electronic-fence management, alert handling, and data persistence is constructed for workshop safety supervision. Second, a P2 small-object detection head and the CBAM attention module are introduced to enhance feature representation for distant and small helmet targets. Third, a hybrid fire and smoke detection strategy combining deep-learning inference and HSV-based color analysis is designed to improve system availability when model weights are unavailable or the illumination condition is unstable. Fourth, ByteTrack, temporal smoothing, and alert de-duplication are used to convert frame-level detection outputs into more stable business events. Experimental results show that the safety-protection model achieves 0.95653 precision, 0.93196 recall, 0.97046 mAP50, and 0.79085 mAP50-95 on the validation set, while the fire-and-smoke model achieves 0.78499 precision, 0.65343 recall, 0.75072 mAP50, and 0.48211 mAP50-95. It should be noted that mAP50 is a validation-set detection metric under a specific IoU threshold rather than an overall accuracy in real workshop scenarios. Functional tests indicate that the system can complete real-time monitoring, violation recognition, alert linkage, historical query, offline detection, and model switching in a relatively stable manner. The thesis also analyzes limitations such as complex illumination, occlusion, small-object detection, multi-camera concurrency, and incomplete experiment logs.",
    )

    set_para(doc, 82, "目前，计算机视觉在安全生产监管、工业场景感知和目标检测方面已经形成较为系统的研究基础。早期目标检测方法依赖人工特征和滑动窗口，随后Faster R-CNN、SSD和YOLO等深度学习检测框架显著提升了检测精度与推理效率。其中，YOLO系列由于单阶段端到端推理、速度快、部署相对便捷，逐渐成为实时监控任务的重要选择[1-2]。在检测指标方面，COCO等基准推动了mAP、mAP50和mAP50-95等指标的规范使用，使模型评价不再只依赖单一“准确率”表述[6]。")
    set_para(doc, 83, "在安全帽和个人防护装备识别方面，已有研究证明深度学习方法能够在施工与工业场景中实现较高效率的自动检测。Hayat等构建了基于YOLO的安全帽检测系统，并指出实时性是该类应用的重要约束[12]；Wu等在安全帽佩戴检测中引入轻量化与注意力结构，以缓解复杂背景下的误检、漏检问题[13]；Song等进一步围绕YOLOv8安全帽检测讨论了小目标、多尺度和遮挡条件下的改进方向[14]。这些研究为本文引入P2检测头和注意力机制提供了方法借鉴。")
    set_para(doc, 84, "在烟火检测方面，传统颜色阈值和运动特征方法具有实现简单、计算量小的优势，但在反光、强光、烟雾边界模糊和复杂背景下容易产生误报。FASDD等大规模火焰烟雾数据集强调了多源、多场景样本对模型泛化能力的重要性[11]；近年来基于YOLOv8的轻量化烟火检测研究也表明，小目标、遮挡和实时性仍是火情早期预警中的主要挑战[15]。因此，本文将深度学习模型与HSV颜色分析作为互补路径，而不是把单一模型输出直接等同于最终火情判断。")
    set_para(doc, 85, "综合已有研究可以看出，目标检测算法、注意力机制、多尺度特征融合和跟踪策略已经为安全监管提供了较成熟的技术基础[3-5]。然而，许多研究更关注单帧检测指标或公开数据集对比，对业务告警、事件处置、数据留痕、模型切换和运维治理等工程环节讨论不足。本文的工作重点是在借鉴上述研究的基础上，将视觉识别、空间规则、时序确认和管理闭环整合为可运行的车间安全监控原型，使论文不只停留在模型训练层面。")

    set_para(doc, 97, "YOLOv8是Ultralytics维护的单阶段目标检测框架，具有训练接口友好、推理速度较快、部署流程相对简洁等特点，适合用于实时视频监控场景[2]。与传统两阶段检测方法相比，单阶段检测框架通常更容易满足实时监控对延迟和资源占用的要求。")
    set_para(doc, 98, "本文选用YOLOv8作为基础检测框架，主要考虑其在检测精度、推理效率和工程可用性之间具有较好的平衡。需要注意的是，模型在验证集上的mAP或Precision并不能直接代表真实场景中的绝对准确率，仍需结合数据来源、场景差异和系统告警策略进行解释[6]。")
    set_para(doc, 99, "在本课题中，YOLOv8既用于识别安全帽、工服、人员等安全防护目标，也用于火焰和烟雾等异常目标检测。通过统一检测框架，系统可以降低模型调用、结果解析和后续模块集成的复杂度，并为后续扩展更多安全风险类别提供基础。")
    set_para(doc, 101, "CBAM由通道注意力和空间注意力两部分组成，能够从特征维度和空间位置两个方面增强关键区域表达[3]。在安全帽这类小尺寸、易遮挡目标检测中，注意力机制有助于提升模型对有效目标区域的关注程度。")
    set_para(doc, 102, "P2小目标检测头用于利用浅层、较高分辨率的特征图，以补充深层特征对小目标细节表达不足的问题。该思路与特征金字塔网络强调多尺度特征融合的思想一致[4]，适合车间监控中远距离、小尺寸目标较多的场景。")
    set_para(doc, 103, "本文将P2检测头与CBAM结合，目的不是简单追求更高单项指标，而是提升模型在复杂背景、遮挡和远距离场景下的特征表达能力。由于改进模型的完整量化日志未统一保留，论文对该部分主要进行结构设计与定性分析，并在不足章节中如实说明。")
    set_para(doc, 105, "视频监控任务不能只依赖单帧检测结果。ByteTrack通过关联高置信度和低置信度检测框来维持目标轨迹，在多人移动、短时遮挡和目标重现等场景中具有较好的稳定性[5]。")
    set_para(doc, 106, "本文在检测结果之后引入ByteTrack跟踪、滑动窗口投票和连续帧确认机制，使系统只有在同一风险持续出现时才生成告警。这种处理方式能够降低偶发误检、画面闪烁和类别短时抖动对业务告警的影响。")
    set_para(doc, 107, "因此，系统的告警并不是模型单帧输出的直接复制，而是经过检测、跟踪、空间规则和时序确认后的业务判断结果。这一点有助于提高系统在实际车间监控中的可解释性与可用性。")

    set_para(doc, 311, "本项目的模型训练与系统推理环境均基于Python生态构建，训练部分主要依赖PyTorch与Ultralytics YOLOv8框架，系统部署与功能验证部分则依赖FastAPI、OpenCV、MySQL、JavaScript与ECharts等组件。安全防护检测任务使用车间/工地安全类数据集进行训练，重点覆盖人员、安全帽、工服以及违规状态相关样本；烟火检测任务使用FASDD数据集完成基础训练，该数据集面向火焰和烟雾检测，强调多源异构场景对模型泛化能力的影响[11]。为了更贴近毕业设计工程应用的特点，本文在实验章节中不仅关注模型精度指标，还关注系统功能完整性、稳定性和端到端联动效果。")
    set_para(doc, 317, "原始安全防护检测模型以YOLOv8n为基础结构，训练轮数设置为200轮；改进模型在YOLOv8n基础上引入P2小目标检测头和CBAM注意力模块，训练轮数设置为100轮，目的是增强远距离小目标的检测能力；烟火检测模型同样采用YOLOv8n预训练权重进行迁移训练，训练轮数为50轮，输入分辨率为320。除此之外，训练过程中结合亮度变化、缩放、旋转等数据增强手段，以增强复杂光照和视角变化场景下的泛化能力。由于改进模型的完整results.csv未统一保留，本文量化分析以保留日志完整的原始安全防护模型和烟火模型为主，对改进模型只作结构设计和工程可用性说明。")
    set_para(doc, 321, "在安全生产场景中，Precision和Recall需要结合业务风险共同分析。若Precision较低，系统可能产生较多误报，影响管理人员信任；若Recall较低，系统可能漏掉真实风险，影响安全预警价值。因此，本文在分析模型结果时同时关注误报、漏检和系统告警策略，而不是把mAP50或Precision简单表述为“准确率”。")
    set_para(doc, 323, "根据项目保留的results.csv文件，原始安全防护检测模型在第200轮训练结束后取得的验证集指标为：Precision 0.95653、Recall 0.93196、mAP50 0.97046、mAP50-95 0.79085。该结果说明模型在当前验证集和标注规则下具有较好的检测表现，尤其mAP50较高；但mAP50表示IoU阈值为0.5时各类别AP的均值，并不等同于真实车间全场景准确率达到97%。从训练曲线看，损失函数整体下降，验证指标后期趋于稳定，说明模型基本完成收敛。对于本系统而言，这组结果可以支撑原型阶段的实时识别需求，但仍需要通过时序确认、告警去重和人工复核来应对真实场景中的遮挡、逆光、远距离小目标和设备差异。")
    set_para(doc, 327, "安全防护检测模型的评价不能只看总体数值，还需要分别关注安全帽、工服、人员等类别的识别效果。不同类别在样本数量、目标大小和外观差异上存在差别，单一平均指标可能掩盖具体类别的漏检或误检问题。")
    set_para(doc, 328, "在系统应用中，漏检往往比少量误检更需要重视，因为漏检会导致真实风险未被发现。因此，结果分析应结合召回率、置信度分布、实际测试画面和业务阈值进行说明，从工程角度解释模型是否满足监控需求。")
    set_para(doc, 329, "从结果解释角度看，安全防护检测模型的Precision和Recall均保持在较高水平，说明模型对安全帽、工服等目标具有较好的识别基础。但实验指标来自有限验证集，不能简单等同于真实车间全场景效果。真实环境中的逆光、遮挡、运动模糊和远距离小目标仍可能影响识别稳定性，因此系统又引入时序确认和告警去重机制，以提升实际使用中的可靠性。")
    set_para(doc, 332, "烟火检测模型在50轮训练后取得了Precision 0.78499、Recall 0.65343、mAP50 0.75072和mAP50-95 0.48211的验证集结果。相较于安全防护检测任务，烟火检测更容易受到火焰形态变化、烟雾边界模糊、环境光照波动以及样本背景复杂度等因素影响，因此整体指标相对较低。这一结果与视觉烟火检测研究中关于小目标、遮挡和复杂背景挑战的讨论基本一致[11,15]。尽管如此，该模型仍具有一定预警价值，能够在车间监控中承担早期风险提示任务。更重要的是，系统在工程实现中额外引入传统视觉兜底方案与连续帧确认机制，因此在真实部署场景中，其整体可用性并不完全依赖单一模型指标。")
    set_para(doc, 336, "烟火检测模型的难点在于目标形态变化大、背景干扰多，并且小面积火焰或淡烟容易与光照、反光、粉尘混淆。实验分析时需要分别讨论火焰和烟雾类别的表现，而不是只给出整体平均结果。")
    set_para(doc, 337, "对于高风险场景，系统可以通过降低阈值、增加时序确认或引入人工复核来平衡漏检和误检。论文中说明这种策略，能够体现系统没有盲目依赖模型单帧输出，而是通过工程规则提升实际可用性。")
    set_para(doc, 338, "烟火检测模型的Recall相对安全防护检测模型偏低，说明烟雾和火焰目标在数据分布、形态变化和背景干扰方面更具挑战性。本文主动说明这一点，比单纯强调模型能够运行更符合客观实验分析要求。后续可以通过补充真实车间烟雾样本、增加弱光和反光场景数据增强、调整置信度阈值以及引入多帧确认来提升烟火检测模块的可用性。")

    replacements = {
        "答辩中": "系统评价中",
        "答辩时": "论文阐述时",
        "论文中可以把": "本文将",
        "论文中可以": "本文可以",
        "在论文中加入": "本文补充",
        "在论文中说明": "本文说明",
        "更符合科研写作要求": "更符合客观实验分析要求",
        "模型训练不好怎么办": "模型效果不稳定时如何处理",
        "训练不好": "模型效果不稳定",
        "准确率与可用性的平衡": "检测指标与工程可用性的平衡",
    }
    for para in doc.paragraphs:
        if para.text:
            text = para.text
            for old, new in replacements.items():
                text = text.replace(old, new)
            if text != para.text:
                para.text = text

    # Improve table labels that previously used generic "指标/数值" headers.
    if len(doc.tables) >= 9:
        doc.tables[2].cell(0, 0).text = "功能模块"
        doc.tables[2].cell(0, 1).text = "主要职责"
        doc.tables[3].cell(0, 0).text = "字段名称"
        doc.tables[3].cell(0, 1).text = "字段含义"
        doc.tables[6].cell(3, 0).text = "mAP50（验证集，IoU=0.5）"
        doc.tables[6].cell(4, 0).text = "mAP50-95（验证集）"
        doc.tables[7].cell(3, 0).text = "mAP50（验证集，IoU=0.5）"
        doc.tables[7].cell(4, 0).text = "mAP50-95（验证集）"
        doc.tables[8].cell(0, 0).text = "测试项"
        doc.tables[8].cell(0, 1).text = "测试结果"
        for table in doc.tables:
            normalize_table_font(table)

    references = [
        "[1] Redmon J, Divvala S, Girshick R, Farhadi A. You Only Look Once: Unified, Real-Time Object Detection[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition. 2016: 779-788.",
        "[2] Jocher G, Chaurasia A, Qiu J. Ultralytics YOLOv8[EB/OL]. 2023. https://github.com/ultralytics/ultralytics.",
        "[3] Woo S, Park J, Lee J Y, Kweon I S. CBAM: Convolutional Block Attention Module[C]//European Conference on Computer Vision. 2018: 3-19.",
        "[4] Lin T Y, Dollár P, Girshick R, He K, Hariharan B, Belongie S. Feature Pyramid Networks for Object Detection[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition. 2017: 2117-2125.",
        "[5] Zhang Y, Sun P, Jiang Y, et al. ByteTrack: Multi-Object Tracking by Associating Every Detection Box[C]//European Conference on Computer Vision. 2022: 1-21.",
        "[6] Lin T Y, Maire M, Belongie S, et al. Microsoft COCO: Common Objects in Context[C]//European Conference on Computer Vision. 2014: 740-755.",
        "[7] Goodfellow I, Bengio Y, Courville A. Deep Learning[M]. Cambridge: MIT Press, 2016.",
        "[8] Bradski G. The OpenCV Library[J]. Dr. Dobb's Journal of Software Tools, 2000.",
        "[9] Szeliski R. Computer Vision: Algorithms and Applications[M]. 2nd ed. Cham: Springer, 2022.",
        "[10] Ramachandran P, Zoph B, Le Q V. Searching for Activation Functions[EB/OL]. arXiv:1710.05941, 2017.",
        "[11] Wang M, Jiang L, Yue P, Yu D, Tuo T. FASDD: An Open-access 100,000-level Flame and Smoke Detection Dataset for Deep Learning in Fire Detection[EB/OL]. Earth System Science Data Discussions, 2022. DOI: 10.5194/essd-2022-394.",
        "[12] Hayat A, Morgado-Dias F. Deep Learning-Based Automatic Safety Helmet Detection System for Construction Safety[J]. Applied Sciences, 2022, 12(16): 8268.",
        "[13] Wu X, Qian S, Yang M. Detection of Safety Helmet-Wearing Based on the YOLO_CA Model[J]. Computers, Materials & Continua, 2023, 77(3): 3349-3366.",
        "[14] Song X, Zhang T, Yi W. An Improved YOLOv8 Safety Helmet Wearing Detection Network[J]. Scientific Reports, 2024, 14: 17550.",
        "[15] Wang H, Fu X, Yu Z, et al. DSS-YOLO: An Improved Lightweight Real-Time Fire Detection Model Based on YOLOv8[J]. Scientific Reports, 2025, 15: 8963.",
    ]
    # Replace the original nine reference paragraphs and insert the additional real references.
    for idx, ref in zip(range(364, 373), references[:9]):
        set_para(doc, idx, ref)
    anchor = doc.paragraphs[372]
    for ref in reversed(references[9:]):
        insert_after(anchor, ref)

    doc.save(str(TEXT_DOCX))


def replace_media(replacements: dict[str, Path]) -> None:
    temp = BASE / "thesis_with_figures.docx"
    with ZipFile(TEXT_DOCX, "r") as zin, ZipFile(temp, "w", ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename in replacements:
                zout.writestr(item, replacements[item.filename].read_bytes())
            else:
                zout.writestr(item, zin.read(item.filename))
    shutil.copyfile(temp, FINAL_DOCX)


def main() -> None:
    replacements = generate_figures()
    edit_document()
    replace_media(replacements)
    print(FINAL_DOCX)


if __name__ == "__main__":
    main()
