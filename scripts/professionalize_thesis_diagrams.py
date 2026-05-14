from __future__ import annotations

import hashlib
import math
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageChops, ImageDraw, ImageFont


BASE = Path(r"D:\bishe")
OUT_DIR = BASE / "output" / "doc" / "thesis_final"
DIAGRAM_DIR = OUT_DIR / "engineering_diagrams"
PRO_DIR = OUT_DIR / "engineering_diagrams_professional"
TMP_DIR = BASE / "tmp" / "docs" / "diagram_professional"

DOCX_TARGETS = [
    OUT_DIR / "thesis_final_printable_yangpengfei_supervisor_revised.docx",
    OUT_DIR / "毕业论文-最终打印版-杨鹏飞-导师修改版.docx",
    OUT_DIR / "毕业论文-最终打印版-杨鹏飞-含软件工程图.docx",
    OUT_DIR / "毕业论文-最终打印版-杨鹏飞-按同学格式.docx",
]

W, H = 2200, 1350
FONT_PATH = r"C:\Windows\Fonts\simsun.ttc"
BLACK = (18, 18, 18)
GRAY = (236, 236, 236)
LIGHT = (248, 248, 248)
DIAGRAM_TEXT_SIZE = 50
DIAGRAM_MIN_TEXT_SIZE = 38


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size=size)


def canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), "white")
    return img, ImageDraw.Draw(img)


def tw(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont) -> int:
    box = draw.textbbox((0, 0), text, font=fnt)
    return box[2] - box[0]


def th(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont) -> int:
    box = draw.textbbox((0, 0), text, font=fnt)
    return box[3] - box[1]


def wrap(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, width: int) -> list[str]:
    lines: list[str] = []
    buf = ""
    for ch in str(text):
        trial = buf + ch
        if tw(draw, trial, fnt) <= width:
            buf = trial
        else:
            if buf:
                lines.append(buf)
            buf = ch
    if buf:
        lines.append(buf)
    return lines or [""]


def text_fit(
    draw: ImageDraw.ImageDraw,
    text: str,
    width: int,
    height: int,
    size: int = 48,
    min_size: int = 28,
) -> tuple[ImageFont.FreeTypeFont, list[str], int]:
    for s in range(size, min_size - 1, -2):
        f = font(s)
        lines: list[str] = []
        for part in str(text).split("\n"):
            lines.extend(wrap(draw, part, f, width))
        gap = max(5, s // 7)
        total = sum(th(draw, line, f) for line in lines) + gap * (len(lines) - 1)
        if total <= height:
            return f, lines, gap
    f = font(min_size)
    lines = []
    for part in str(text).split("\n"):
        lines.extend(wrap(draw, part, f, width))
    return f, lines, max(4, min_size // 7)


def center(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 48, min_size: int = 28) -> None:
    size = max(size, DIAGRAM_TEXT_SIZE)
    min_size = max(min_size, DIAGRAM_MIN_TEXT_SIZE)
    x1, y1, x2, y2 = xy
    f, lines, gap = text_fit(draw, text, x2 - x1 - 26, y2 - y1 - 16, size, min_size)
    heights = [th(draw, line, f) for line in lines]
    total = sum(heights) + gap * (len(lines) - 1)
    y = y1 + (y2 - y1 - total) / 2
    for line, h in zip(lines, heights):
        draw.text((x1 + (x2 - x1 - tw(draw, line, f)) / 2, y), line, fill=BLACK, font=f)
        y += h + gap


def rect(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 46, fill=(255, 255, 255), width: int = 3) -> None:
    draw.rectangle(xy, outline=BLACK, fill=fill, width=width)
    center(draw, xy, text, size)


def round_rect(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 46, fill=(255, 255, 255), radius: int = 28) -> None:
    draw.rounded_rectangle(xy, radius=radius, outline=BLACK, fill=fill, width=3)
    center(draw, xy, text, size)


def ellipse(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 46) -> None:
    draw.ellipse(xy, outline=BLACK, fill="white", width=3)
    center(draw, xy, text, size)


def circle(draw: ImageDraw.ImageDraw, cx: int, cy: int, r: int, text: str = "", size: int = 42, fill=(255, 255, 255)) -> None:
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=BLACK, fill=fill, width=3)
    if text:
        center(draw, (cx - r, cy - r, cx + r, cy + r), text, size)


def diamond(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 42) -> None:
    x1, y1, x2, y2 = xy
    pts = [((x1 + x2) // 2, y1), (x2, (y1 + y2) // 2), ((x1 + x2) // 2, y2), (x1, (y1 + y2) // 2)]
    draw.polygon(pts, outline=BLACK, fill="white")
    draw.line(pts + [pts[0]], fill=BLACK, width=3)
    center(draw, xy, text, size, 28)


def cylinder(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 40, fill=(255, 255, 255)) -> None:
    x1, y1, x2, y2 = xy
    eh = max(26, (x2 - x1) // 8)
    draw.rectangle((x1, y1 + eh // 2, x2, y2 - eh // 2), outline=BLACK, fill=fill, width=3)
    draw.ellipse((x1, y1, x2, y1 + eh), outline=BLACK, fill=fill, width=3)
    draw.arc((x1, y2 - eh, x2, y2), 0, 180, fill=BLACK, width=3)
    center(draw, (x1 + 10, y1 + eh, x2 - 10, y2 - 8), text, size, 28)


def package(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], title: str, items: list[str]) -> None:
    x1, y1, x2, y2 = xy
    tab_w = min(280, (x2 - x1) // 2)
    draw.rectangle((x1, y1 + 45, x2, y2), outline=BLACK, fill="white", width=3)
    draw.rectangle((x1, y1, x1 + tab_w, y1 + 45), outline=BLACK, fill=LIGHT, width=3)
    center(draw, (x1, y1, x1 + tab_w, y1 + 45), title, 34, 26)
    row_h = (y2 - y1 - 75) // max(1, len(items))
    yy = y1 + 65
    for item in items:
        rect(draw, (x1 + 35, yy, x2 - 35, yy + row_h - 12), item, 31)
        yy += row_h


def component_box(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 36) -> None:
    x1, y1, x2, y2 = xy
    draw.rectangle(xy, outline=BLACK, fill="white", width=3)
    draw.rectangle((x1 - 20, y1 + 20, x1 + 28, y1 + 48), outline=BLACK, fill="white", width=2)
    draw.rectangle((x1 - 20, y1 + 62, x1 + 28, y1 + 90), outline=BLACK, fill="white", width=2)
    center(draw, xy, text, size, 26)


def document(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 38) -> None:
    x1, y1, x2, y2 = xy
    fold = 42
    pts = [(x1, y1), (x2 - fold, y1), (x2, y1 + fold), (x2, y2), (x1, y2)]
    draw.polygon(pts, outline=BLACK, fill="white")
    draw.line((x2 - fold, y1, x2 - fold, y1 + fold, x2, y1 + fold), fill=BLACK, width=2)
    center(draw, xy, text, size, 26)


def actor(draw: ImageDraw.ImageDraw, cx: int, cy: int, text: str) -> None:
    draw.ellipse((cx - 32, cy - 118, cx + 32, cy - 54), outline=BLACK, width=3)
    draw.line((cx, cy - 54, cx, cy + 48), fill=BLACK, width=3)
    draw.line((cx - 66, cy - 10, cx + 66, cy - 10), fill=BLACK, width=3)
    draw.line((cx, cy + 48, cx - 54, cy + 125), fill=BLACK, width=3)
    draw.line((cx, cy + 48, cx + 54, cy + 125), fill=BLACK, width=3)
    center(draw, (cx - 125, cy + 136, cx + 125, cy + 202), text, 38, 28)


def arrow_head(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int]) -> None:
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    length = 22
    spread = math.pi / 7
    p1 = (end[0] - length * math.cos(angle - spread), end[1] - length * math.sin(angle - spread))
    p2 = (end[0] - length * math.cos(angle + spread), end[1] - length * math.sin(angle + spread))
    draw.polygon([end, p1, p2], fill=BLACK)


def arrow(draw: ImageDraw.ImageDraw, a: tuple[int, int], b: tuple[int, int], width: int = 3) -> None:
    draw.line([a, b], fill=BLACK, width=width)
    arrow_head(draw, a, b)


def poly_arrow(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]], width: int = 3) -> None:
    for a, b in zip(points, points[1:]):
        draw.line([a, b], fill=BLACK, width=width)
    arrow_head(draw, points[-2], points[-1])


def dashed(draw: ImageDraw.ImageDraw, a: tuple[int, int], b: tuple[int, int], dash: int = 22, width: int = 2) -> None:
    x1, y1 = a
    x2, y2 = b
    length = math.hypot(x2 - x1, y2 - y1)
    if length == 0:
        return
    steps = int(length // dash)
    for i in range(0, steps, 2):
        t1 = i / steps
        t2 = min((i + 1) / steps, 1)
        p1 = (x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1)
        p2 = (x1 + (x2 - x1) * t2, y1 + (y2 - y1) * t2)
        draw.line([p1, p2], fill=BLACK, width=width)


def fit_to_canvas(img: Image.Image, margin: int = 72) -> Image.Image:
    bg = Image.new("RGB", img.size, "white")
    bbox = ImageChops.difference(img, bg).getbbox()
    if bbox is None:
        return img
    x1, y1, x2, y2 = bbox
    x1 = max(0, x1 - margin)
    y1 = max(0, y1 - margin)
    x2 = min(W, x2 + margin)
    y2 = min(H, y2 + margin)
    crop = img.crop((x1, y1, x2, y2))
    scale = min((W - margin * 2) / crop.width, (H - margin * 2) / crop.height, 1.26)
    new_size = (int(crop.width * scale), int(crop.height * scale))
    crop = crop.resize(new_size, Image.Resampling.LANCZOS)
    out = Image.new("RGB", (W, H), "white")
    out.paste(crop, ((W - new_size[0]) // 2, (H - new_size[1]) // 2))
    return out


def save(img: Image.Image, name: str) -> Path:
    path = PRO_DIR / name
    img = fit_to_canvas(img)
    img.save(path, "PNG", optimize=False, compress_level=6)
    return path


def use_case() -> Path:
    img, d = canvas()
    d.rectangle((470, 110, 1730, 1195), outline=BLACK, width=3)
    center(d, (500, 125, 760, 175), "系统边界", 38)
    actors = [("安全管理员", 230, 355), ("车间班组", 230, 875), ("系统管理员", 1970, 355), ("外部通知服务", 1970, 875)]
    for name, x, y in actors:
        actor(d, x, y, name)
    left = [("实时监控", 300), ("电子围栏配置", 455), ("告警档案查询", 610), ("事件处置闭环", 785), ("AI分析报告", 960)]
    right = [("登录鉴权", 300), ("多路摄像头管理", 455), ("模型版本治理", 610), ("审计追踪", 785), ("外部通知联动", 960)]
    for text, y in left:
        ellipse(d, (650, y - 56, 1055, y + 56), text, 44)
    for text, y in right:
        ellipse(d, (1145, y - 56, 1550, y + 56), text, 44)
    for y in [300, 455, 610]:
        d.line((310, 330, 420, 330), fill=BLACK, width=2)
        poly_arrow(d, [(420, 330), (420, y), (650, y)], 2)
    for y in [785, 960]:
        d.line((310, 850, 420, 850), fill=BLACK, width=2)
        poly_arrow(d, [(420, 850), (420, y), (650, y)], 2)
    for y in [300, 455, 610, 785]:
        d.line((1550, y, 1780, y), fill=BLACK, width=2)
        d.line((1780, 330, 1780, 785), fill=BLACK, width=2)
    d.line((1780, 330, 1890, 330), fill=BLACK, width=2)
    poly_arrow(d, [(1550, 960), (1780, 960), (1780, 850), (1890, 850)], 2)
    dashed(d, (1055, 610), (1145, 610))
    dashed(d, (1055, 785), (1145, 785))
    return save(img, "01_use_case.png")


def architecture() -> Path:
    img, d = canvas()
    layers = [
        ("前端展示层", ["登录控制台", "实时监控", "设备中心", "事件处置", "统计分析"]),
        ("业务服务层", ["接口路由", "Token鉴权", "设备控制", "规则引擎", "审计维护"]),
        ("视觉算法层", ["YOLOv8推理", "目标跟踪", "时序平滑", "烟火检测", "电子围栏"]),
        ("安全运营层", ["告警聚合", "事件工单", "整改复查", "巡检任务", "应急预案"]),
        ("数据服务层", ["MySQL", "模型权重", "截图文件", "邮件通知", "企业微信"]),
    ]
    x1, x2 = 250, 1950
    y = 115
    for idx, (title, items) in enumerate(layers):
        fill = (255, 255, 255) if idx % 2 else LIGHT
        round_rect(d, (x1, y, x2, y + 150), "", fill=fill, radius=18)
        rect(d, (x1 + 35, y + 35, x1 + 285, y + 115), title, 40, fill=(255, 255, 255))
        sx = x1 + 360
        for item in items:
            round_rect(d, (sx, y + 42, sx + 230, y + 108), item, 31, radius=18)
            sx += 260
        if idx < len(layers) - 1:
            arrow(d, (1100, y + 150), (1100, y + 210), 2)
        y += 210
    return save(img, "02_architecture.png")


def module_structure() -> Path:
    img, d = canvas()
    package(d, (100, 145, 420, 585), "用户与权限", ["登录鉴权", "Token校验", "系统设置"])
    package(d, (470, 145, 790, 585), "视频接入", ["摄像头接入", "RTSP通道", "运行监测"])
    package(d, (840, 145, 1160, 585), "视觉识别", ["安全帽识别", "工服识别", "烟火识别"])
    package(d, (1210, 145, 1530, 585), "规则判定", ["电子围栏", "时序平滑", "复合规则"])
    package(d, (1580, 145, 1900, 585), "安全运营", ["告警事件", "整改复查", "巡检任务"])
    package(d, (745, 750, 1070, 1185), "模型治理", ["误报反馈", "回训批次", "发布回滚"])
    package(d, (1130, 750, 1455, 1185), "数据支撑", ["告警库", "设备规则库", "模型样本库"])
    arrows = [(420, 365, 470, 365), (790, 365, 840, 365), (1160, 365, 1210, 365), (1530, 365, 1580, 365)]
    for x1, y1, x2, y2 in arrows:
        arrow(d, (x1, y1), (x2, y2), 2)
    poly_arrow(d, [(1740, 585), (1740, 670), (910, 670), (910, 750)], 2)
    poly_arrow(d, [(1370, 585), (1370, 750)], 2)
    poly_arrow(d, [(1000, 585), (1000, 680), (1290, 680), (1290, 750)], 2)
    return save(img, "03_module_structure.png")


def business_flow() -> Path:
    img, d = canvas()
    lanes = [("识别链路", 145, 430), ("业务闭环", 500, 785), ("模型治理", 855, 1140)]
    for title, y1, y2 in lanes:
        d.rectangle((95, y1, 2055, y2), outline=BLACK, width=2)
        rect(d, (115, y1 + 35, 285, y1 + 120), title, 34, fill=LIGHT)
    circle(d, 375, 285, 38)
    steps = [("视频接入", 470, 230), ("目标检测", 720, 230), ("规则判定", 970, 230), ("告警生成", 1220, 230)]
    for text, x, y in steps:
        round_rect(d, (x, y, x + 190, y + 110), text, 36)
    for a, b in [((413, 285), (470, 285)), ((660, 285), (720, 285)), ((910, 285), (970, 285)), ((1160, 285), (1220, 285))]:
        arrow(d, a, b, 2)
    diamond(d, (1430, 205, 1660, 365), "是否\n高风险", 34)
    arrow(d, (1410, 285), (1430, 285), 2)
    round_rect(d, (1730, 230, 1930, 340), "邮件通知", 36)
    arrow(d, (1660, 285), (1730, 285), 2)
    round_rect(d, (470, 585, 660, 695), "告警入库", 36)
    round_rect(d, (735, 585, 925, 695), "事件工单", 36)
    round_rect(d, (1000, 585, 1190, 695), "整改复查", 36)
    round_rect(d, (1265, 585, 1455, 695), "统计分析", 36)
    poly_arrow(d, [(1320, 340), (1320, 465), (565, 465), (565, 585)], 2)
    for a, b in [((660, 640), (735, 640)), ((925, 640), (1000, 640)), ((1190, 640), (1265, 640))]:
        arrow(d, a, b, 2)
    round_rect(d, (470, 940, 660, 1050), "人工复核", 36)
    round_rect(d, (735, 940, 925, 1050), "误报反馈", 36)
    round_rect(d, (1000, 940, 1190, 1050), "样本采集", 36)
    round_rect(d, (1265, 940, 1455, 1050), "模型回训", 36)
    round_rect(d, (1530, 940, 1720, 1050), "发布审批", 36)
    for a, b in [((660, 995), (735, 995)), ((925, 995), (1000, 995)), ((1190, 995), (1265, 995)), ((1455, 995), (1530, 995))]:
        arrow(d, a, b, 2)
    poly_arrow(d, [(1545, 365), (1545, 810), (565, 810), (565, 940)], 2)
    return save(img, "04_business_flow.png")


def data_flow() -> Path:
    img, d = canvas()
    rect(d, (100, 210, 360, 320), "摄像头/\n视频文件", 42, fill=LIGHT)
    round_rect(d, (530, 190, 825, 340), "P1\n视频采集与预处理", 40)
    round_rect(d, (945, 190, 1240, 340), "P2\n视觉检测与跟踪", 40)
    round_rect(d, (1360, 190, 1655, 340), "P3\n规则判定与升级", 40)
    document(d, (1770, 190, 2060, 340), "告警事件\n类别/置信度/截图", 36)
    rect(d, (100, 640, 360, 750), "管理员", 42, fill=LIGHT)
    round_rect(d, (530, 620, 825, 770), "P4\n事件处置与复核", 40)
    rect(d, (100, 1030, 360, 1140), "误报反馈", 42, fill=LIGHT)
    round_rect(d, (945, 1005, 1240, 1165), "P5\n模型反馈治理", 40)
    cylinder(d, (1390, 535, 1660, 735), "D1\n告警与事件库", 36)
    cylinder(d, (1390, 845, 1660, 1045), "D2\n设备规则库", 36)
    cylinder(d, (1390, 1070, 1660, 1270), "D3\n模型与样本库", 36)
    for a, b in [((360, 265), (530, 265)), ((825, 265), (945, 265)), ((1240, 265), (1360, 265)), ((1655, 265), (1770, 265)), ((360, 695), (530, 695)), ((360, 1085), (945, 1085)), ((1240, 1085), (1390, 1170))]:
        arrow(d, a, b, 2)
    poly_arrow(d, [(1915, 340), (1915, 635), (1660, 635)], 2)
    arrow(d, (825, 695), (1390, 635), 2)
    poly_arrow(d, [(1500, 535), (1500, 420), (1508, 340)], 2)
    arrow(d, (1505, 340), (1505, 845), 2)
    return save(img, "05_data_flow.png")


def detection_pipeline() -> Path:
    img, d = canvas()
    items = [("视频帧", 120), ("尺寸适配\n帧预处理", 380), ("YOLOv8\n模型推理", 685), ("ByteTrack\n目标跟踪", 990), ("时序投票\n规则判定", 1295), ("告警输出", 1625)]
    y = 250
    for i, (text, x) in enumerate(items):
        round_rect(d, (x, y, x + 220, y + 100), text, 36)
        if i < len(items) - 1:
            arrow(d, (x + 220, y + 50), (items[i + 1][1], y + 50), 2)
    round_rect(d, (685, 540, 905, 640), "烟火HSV\n兜底识别", 34, fill=LIGHT)
    round_rect(d, (990, 540, 1210, 640), "电子围栏\n空间约束", 34, fill=LIGHT)
    round_rect(d, (1295, 540, 1515, 640), "置信度阈值\n过滤误检", 34, fill=LIGHT)
    for x in [795, 1100, 1405]:
        arrow(d, (x, 540), (x, 350), 2)
    diamond(d, (1615, 530, 1895, 725), "置信度\n分层", 34)
    poly_arrow(d, [(1755, 350), (1755, 530)], 2)
    document(d, (1370, 860, 1630, 980), "低置信度结果\n进入人工复核", 32)
    document(d, (1770, 860, 2030, 980), "高置信度结果\n自动生成事件", 32)
    poly_arrow(d, [(1680, 725), (1500, 725), (1500, 860)], 2)
    poly_arrow(d, [(1830, 725), (1900, 725), (1900, 860)], 2)
    return save(img, "06_detection_pipeline.png")


def alert_sequence() -> Path:
    img, d = canvas()
    lanes = [("摄像头", 180), ("检测线程", 560), ("告警管理器", 940), ("MySQL/通知", 1320), ("前端页面", 1700), ("管理员", 2000)]
    for name, x in lanes:
        rect(d, (x - 120, 100, x + 120, 180), name, 34, fill=LIGHT)
        d.line((x, 200, x, 1140), fill=BLACK, width=2)
    msgs = [(180, 560, "1 推送视频帧"), (560, 940, "2 提交稳定风险"), (940, 1320, "3 写入告警/通知"), (1320, 2000, "4 发送消息"), (940, 1700, "5 推送状态"), (2000, 1700, "6 认领处置"), (1700, 940, "7 更新状态"), (940, 1320, "8 归档记录")]
    y = 280
    for x1, x2, text in msgs:
        arrow(d, (x1, y), (x2, y), 2)
        center(d, (min(x1, x2) + 15, y - 58, max(x1, x2) - 15, y - 10), text, 29, 24)
        y += 105
    return save(img, "07_alert_sequence.png")


def er_diagram() -> Path:
    img, d = canvas()
    def entity(xy, name, attrs):
        x1, y1, x2, y2 = xy
        rect(d, (x1, y1, x2, y1 + 64), name, 30, fill=LIGHT)
        row_h = (y2 - y1 - 64) // len(attrs)
        for i, attr in enumerate(attrs):
            yy = y1 + 64 + i * row_h
            rect(d, (x1, yy, x2, yy + row_h), attr, 27)
    entity((90, 145, 405, 355), "设备表", ["设备编号", "视频源", "区域"])
    entity((510, 145, 825, 355), "规则表", ["区域编号", "规则类型", "阈值"])
    entity((930, 145, 1245, 355), "模型版本表", ["版本号", "评价指标", "发布状态"])
    entity((755, 500, 1085, 775), "告警表", ["设备编号", "规则编号", "截图路径", "置信度"])
    entity((755, 920, 1085, 1185), "事件工单表", ["告警编号", "负责人", "处理状态", "截止时间"])
    entity((180, 940, 545, 1165), "整改记录表", ["工单编号", "整改凭证", "完成时间"])
    entity((1305, 940, 1670, 1165), "复查记录表", ["工单编号", "复查结果", "复查人"])
    entity((1710, 500, 2050, 745), "巡检任务表", ["区域编号", "风险得分", "任务状态"])
    for a, b in [((405, 250), (755, 620)), ((825, 250), (870, 500)), ((1090, 355), (965, 500)), ((920, 775), (920, 920)), ((755, 1048), (545, 1048)), ((1085, 1048), (1305, 1048)), ((1085, 640), (1710, 640))]:
        arrow(d, a, b, 2)
    center(d, (430, 300, 555, 355), "1:N", 28)
    center(d, (930, 810, 1030, 865), "1:1", 28)
    return save(img, "09_er_diagram.png")


def deployment() -> Path:
    img, d = canvas()
    package(d, (115, 310, 470, 650), "浏览器终端", ["HTML/CSS/JS", "ECharts", "MJPEG预览"])
    package(d, (610, 210, 1010, 760), "应用服务器", ["FastAPI", "多摄像头管理器", "告警服务", "事件服务"])
    package(d, (1160, 140, 1540, 570), "算法运行环境", ["YOLOv8", "ByteTrack", "OpenCV", "FireSmoke模型"])
    cylinder(d, (1190, 760, 1520, 1040), "数据存储\nMySQL\n截图文件\n模型权重", 34)
    round_rect(d, (1735, 250, 2040, 470), "外部服务\nSMTP邮件\n企业微信\nAI接口", 34, fill=LIGHT)
    arrow(d, (470, 480), (610, 480), 2)
    arrow(d, (1010, 360), (1160, 330), 2)
    poly_arrow(d, [(1010, 620), (1090, 620), (1090, 900), (1190, 900)], 2)
    arrow(d, (1540, 355), (1735, 355), 2)
    poly_arrow(d, [(1520, 900), (1640, 900), (1640, 420), (1735, 420)], 2)
    return save(img, "09_deployment.png")


def multi_camera() -> Path:
    img, d = canvas()
    circle(d, 1100, 230, 105, "设备调度中心", 38, fill=LIGHT)
    sources = [("默认摄像头", 315, 440), ("本地视频", 710, 440), ("RTSP通道", 1100, 440), ("车间入口", 1490, 440), ("仓储区域", 1885, 440)]
    for name, x, y in sources:
        round_rect(d, (x - 130, y, x + 130, y + 82), name, 35)
        arrow(d, (1100, 335), (x, y), 2)
        rect(d, (x - 145, y + 165, x + 145, y + 275), "VideoDetector\n独立线程\n帧缓存", 30)
        arrow(d, (x, y + 82), (x, y + 165), 2)
    cylinder(d, (610, 940, 930, 1130), "AlertManager\n告警聚合入库", 34)
    round_rect(d, (1270, 960, 1590, 1110), "Runtime API\n状态与预览输出", 34, fill=LIGHT)
    d.line((315, 790, 1885, 790), fill=BLACK, width=3)
    arrow(d, (800, 790), (800, 940), 2)
    arrow(d, (1430, 790), (1430, 960), 2)
    return save(img, "11_multi_camera.png")


def model_governance() -> Path:
    img, d = canvas()
    center_node = (1030, 540, 1170, 680)
    circle(d, 1100, 610, 78, "模型版本库", 34, fill=LIGHT)
    nodes = [("检测结果", 1100, 180), ("人工复核", 1510, 330), ("误报反馈", 1640, 750), ("样本采集", 1290, 1010), ("模型回训", 890, 1010), ("质量评估", 560, 750), ("发布审批", 690, 330)]
    for text, x, y in nodes:
        round_rect(d, (x - 120, y - 45, x + 120, y + 45), text, 34)
    for i, (_, x1, y1) in enumerate(nodes):
        _, x2, y2 = nodes[(i + 1) % len(nodes)]
        poly_arrow(d, [(x1, y1 + 45 if y2 > y1 else y1 - 45), ((x1 + x2) // 2, (y1 + y2) // 2), (x2, y2 - 45 if y2 > y1 else y2 + 45)], 2)
    for _, x, y in nodes:
        dashed(d, (x, y), (1100, 610), 18, 1)
    return save(img, "11_model_governance.png")


def incident_state() -> Path:
    img, d = canvas()
    circle(d, 160, 430, 38)
    states = [("待复核", 300), ("新建事件", 560), ("已认领", 820), ("处理中", 1080), ("已整改", 1340), ("复查通过", 1600), ("关闭归档", 1860)]
    for text, x in states:
        round_rect(d, (x, 385, x + 190, 475), text, 34)
    arrow(d, (198, 430), (300, 430), 2)
    for i in range(len(states) - 1):
        arrow(d, (states[i][1] + 190, 430), (states[i + 1][1], 430), 2)
    circle(d, 2100, 430, 42)
    circle(d, 2100, 430, 30)
    arrow(d, (2050, 430), (2058, 430), 2)
    round_rect(d, (300, 760, 510, 850), "误报驳回", 34, fill=LIGHT)
    round_rect(d, (1080, 760, 1290, 850), "补充整改", 34, fill=LIGHT)
    round_rect(d, (1430, 760, 1640, 850), "复查不通过", 34, fill=LIGHT)
    poly_arrow(d, [(395, 475), (395, 760)], 2)
    poly_arrow(d, [(1535, 475), (1535, 760)], 2)
    arrow(d, (1430, 805), (1290, 805), 2)
    poly_arrow(d, [(1185, 760), (1185, 510), (1185, 475)], 2)
    return save(img, "13_incident_state.png")


def test_flow() -> Path:
    img, d = canvas()
    headers = ["需求条目", "测试用例", "执行数据", "缺陷记录", "复测确认", "测试报告"]
    rows = [
        ["多摄像头接入", "启动/停止/预览", "接口响应与运行态", "源不可用/超时", "更新状态", "接入结论"],
        ["违规检测", "视频帧推理", "置信度/截图", "漏报/误报", "样本反馈", "模型结论"],
        ["事件闭环", "告警到工单", "处置记录", "状态异常", "复查验收", "闭环率"],
        ["模型治理", "发布审批", "实验指标", "审批失败", "回滚验证", "治理记录"],
    ]
    x0, y0, cw, rh = 110, 170, 320, 145
    for c, head in enumerate(headers):
        rect(d, (x0 + c * cw, y0, x0 + (c + 1) * cw, y0 + rh), head, 36, fill=LIGHT)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            rect(d, (x0 + c * cw, y0 + (r + 1) * rh, x0 + (c + 1) * cw, y0 + (r + 2) * rh), text, 34)
    return save(img, "13_test_flow.png")


def component() -> Path:
    img, d = canvas()
    groups = [
        ("前端组件", ["页面路由", "视频预览", "设备控制", "图表渲染", "设置中心"], 130),
        ("API组件", ["鉴权接口", "设备接口", "告警接口", "事件接口", "模型接口"], 620),
        ("核心服务", ["VideoDetector", "MultiCameraManager", "AlertManager", "IncidentScheduler", "Notifier"], 1110),
        ("支撑服务", ["MySQL", "截图文件", "模型权重", "外部通知"], 1600),
    ]
    for title, items, x in groups:
        package(d, (x, 150, x + 350, 1040), title, items)
    arrow(d, (480, 600), (620, 600), 2)
    arrow(d, (970, 600), (1110, 600), 2)
    arrow(d, (1460, 600), (1600, 600), 2)
    return save(img, "14_component.png")


def maintenance() -> Path:
    img, d = canvas()
    circle(d, 180, 360, 38)
    round_rect(d, (300, 310, 500, 410), "维护请求", 34)
    round_rect(d, (620, 310, 820, 410), "dry-run预演", 34)
    diamond(d, (915, 260, 1135, 460), "风险\n等级", 34)
    round_rect(d, (1230, 170, 1460, 270), "低风险动作\n直接执行", 30)
    round_rect(d, (1230, 500, 1460, 600), "高风险动作\n显式确认", 30)
    round_rect(d, (1590, 310, 1810, 410), "审计留痕", 34)
    round_rect(d, (1910, 310, 2110, 410), "健康检查", 34)
    for a, b in [((218, 360), (300, 360)), ((500, 360), (620, 360)), ((820, 360), (915, 360)), ((1460, 220), (1590, 360)), ((1460, 550), (1590, 360)), ((1810, 360), (1910, 360))]:
        arrow(d, a, b, 2)
    poly_arrow(d, [(1135, 360), (1160, 360), (1160, 220), (1230, 220)], 2)
    poly_arrow(d, [(1135, 360), (1160, 360), (1160, 550), (1230, 550)], 2)
    document(d, (760, 760, 1060, 930), "maintenance_preview\nmaintenance_run", 28)
    document(d, (1210, 760, 1510, 930), "maintenance_blocked\n审计日志", 28)
    dashed(d, (720, 410), (910, 760))
    dashed(d, (1700, 410), (1360, 760))
    return save(img, "15_maintenance.png")


def risk_heatmap_logic() -> Path:
    img, d = canvas()
    inputs = [("轨迹点", 150), ("事件等级", 335), ("行为标签", 520)]
    for text, y in inputs:
        document(d, (130, y, 360, y + 92), text, 36)
        arrow(d, (360, y + 46), (620, 415), 2)
    round_rect(d, (620, 350, 910, 480), "网格化空间聚合", 38)
    arrow(d, (910, 415), (1080, 415), 2)
    round_rect(d, (1080, 350, 1370, 480), "风险加权评分", 38)
    grid_x, grid_y, cell = 1520, 250, 82
    for r in range(5):
        for c in range(5):
            shade = 255 - (r + c) * 13
            fill = (max(190, shade), max(190, shade), max(190, shade))
            d.rectangle((grid_x + c * cell, grid_y + r * cell, grid_x + (c + 1) * cell, grid_y + (r + 1) * cell), outline=BLACK, fill=fill, width=2)
    center(d, (1470, 700, 2000, 785), "热点区域提取 / 区域画像 / 巡检任务生成", 38)
    arrow(d, (1370, 415), (1520, 415), 2)
    poly_arrow(d, [(1725, 660), (1725, 700)], 2)
    return save(img, "16_risk_heatmap_logic.png")


BUILDERS = [
    ("01_use_case.png", use_case),
    ("02_architecture.png", architecture),
    ("03_module_structure.png", module_structure),
    ("04_business_flow.png", business_flow),
    ("05_data_flow.png", data_flow),
    ("06_detection_pipeline.png", detection_pipeline),
    ("07_alert_sequence.png", alert_sequence),
    ("09_er_diagram.png", er_diagram),
    ("09_deployment.png", deployment),
    ("11_multi_camera.png", multi_camera),
    ("11_model_governance.png", model_governance),
    ("13_incident_state.png", incident_state),
    ("13_test_flow.png", test_flow),
    ("14_component.png", component),
    ("15_maintenance.png", maintenance),
    ("16_risk_heatmap_logic.png", risk_heatmap_logic),
]


def media_hash_map() -> dict[str, str]:
    result = {}
    for p in DIAGRAM_DIR.glob("*.png"):
        result[hashlib.sha256(p.read_bytes()).hexdigest()] = p.name
    return result


def replace_docx(docx: Path, old_hash_to_name: dict[str, str]) -> int:
    tmp = docx.with_suffix(".professional.tmp.docx")
    count = 0
    with ZipFile(docx, "r") as zin, ZipFile(tmp, "w", ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("word/media/") and item.filename.lower().endswith(".png"):
                name = old_hash_to_name.get(hashlib.sha256(data).hexdigest())
                if name and (PRO_DIR / name).exists():
                    data = (PRO_DIR / name).read_bytes()
                    count += 1
            zout.writestr(item, data)
    tmp.replace(docx)
    return count


def contact_sheet(paths: list[Path]) -> Path:
    cols = 4
    twidth, theight = 450, 285
    rows = math.ceil(len(paths) / cols)
    sheet = Image.new("RGB", (cols * twidth, rows * (theight + 56)), "white")
    d = ImageDraw.Draw(sheet)
    f = font(28)
    for i, p in enumerate(paths):
        im = Image.open(p).convert("RGB")
        im.thumbnail((twidth - 20, theight - 20))
        x = (i % cols) * twidth + (twidth - im.width) // 2
        y = (i // cols) * (theight + 56) + 8
        sheet.paste(im, (x, y))
        name = p.name
        d.text(((i % cols) * twidth + (twidth - tw(d, name, f)) / 2, y + theight), name, fill=BLACK, font=f)
    out = TMP_DIR / "professional_diagrams_contact.png"
    sheet.save(out, "PNG")
    return out


def main() -> None:
    PRO_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    old_hashes = media_hash_map()
    for old in PRO_DIR.glob("*.png"):
        old.unlink()
    paths = [builder() for _, builder in BUILDERS]
    for p in paths:
        shutil.copy2(p, DIAGRAM_DIR / p.name)
    sheet = contact_sheet(paths)
    for docx in DOCX_TARGETS:
        if docx.exists():
            print(f"{docx.name}: replaced {replace_docx(docx, old_hashes)} images")
    print(f"professional_diagrams {len(paths)}")
    print(f"contact_sheet {sheet}")


if __name__ == "__main__":
    main()
