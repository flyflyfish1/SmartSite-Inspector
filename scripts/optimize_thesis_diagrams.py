from __future__ import annotations

import hashlib
import math
import shutil
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageChops, ImageDraw, ImageFont


BASE = Path(r"D:\bishe")
OUT_DIR = BASE / "output" / "doc" / "thesis_final"
DIAGRAM_DIR = OUT_DIR / "engineering_diagrams"
OPT_DIR = OUT_DIR / "engineering_diagrams_optimized"
TMP_DIR = BASE / "tmp" / "docs" / "diagram_optimization"

DOCX_TARGETS = [
    OUT_DIR / "thesis_final_printable_yangpengfei_supervisor_revised.docx",
    OUT_DIR / "毕业论文-最终打印版-杨鹏飞-导师修改版.docx",
    OUT_DIR / "毕业论文-最终打印版-杨鹏飞-含软件工程图.docx",
    OUT_DIR / "毕业论文-最终打印版-杨鹏飞-按同学格式.docx",
]

W, H = 2200, 1350
FONT_PATH = r"C:\Windows\Fonts\simsun.ttc"
LINE = (18, 18, 18)
LIGHT = (248, 248, 248)


def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size=size)


def canvas() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, H), "white")
    return img, ImageDraw.Draw(img)


def text_width(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont) -> int:
    bbox = draw.textbbox((0, 0), text, font=fnt)
    return bbox[2] - bbox[0]


def text_height(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont) -> int:
    bbox = draw.textbbox((0, 0), text, font=fnt)
    return bbox[3] - bbox[1]


def wrap_line(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    lines: list[str] = []
    buf = ""
    for ch in text:
        trial = buf + ch
        if text_width(draw, trial, fnt) <= max_width:
            buf = trial
        else:
            if buf:
                lines.append(buf)
            buf = ch
    if buf:
        lines.append(buf)
    return lines or [""]


def fit_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    max_width: int,
    max_height: int,
    start_size: int = 56,
    min_size: int = 34,
) -> tuple[ImageFont.FreeTypeFont, list[str], int]:
    for size in range(start_size, min_size - 1, -2):
        fnt = font(size)
        lines: list[str] = []
        for part in str(text).split("\n"):
            lines.extend(wrap_line(draw, part, fnt, max_width))
        gap = max(6, size // 6)
        total_h = sum(text_height(draw, line, fnt) for line in lines) + gap * (len(lines) - 1)
        if total_h <= max_height:
            return fnt, lines, gap
    fnt = font(min_size)
    lines = []
    for part in str(text).split("\n"):
        lines.extend(wrap_line(draw, part, fnt, max_width))
    return fnt, lines, max(5, min_size // 6)


def center_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    text: str,
    size: int = 54,
    min_size: int = 34,
) -> None:
    x1, y1, x2, y2 = xy
    pad_x, pad_y = 24, 16
    fnt, lines, gap = fit_lines(draw, text, x2 - x1 - pad_x * 2, y2 - y1 - pad_y * 2, size, min_size)
    heights = [text_height(draw, line, fnt) for line in lines]
    total_h = sum(heights) + gap * (len(lines) - 1)
    y = y1 + (y2 - y1 - total_h) / 2
    for line, h in zip(lines, heights):
        tw = text_width(draw, line, fnt)
        draw.text((x1 + (x2 - x1 - tw) / 2, y), line, fill=LINE, font=fnt)
        y += h + gap


def rect(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    text: str,
    size: int = 54,
    min_size: int = 34,
    fill: tuple[int, int, int] = (255, 255, 255),
    width: int = 3,
) -> None:
    draw.rectangle(xy, outline=LINE, fill=fill, width=width)
    center_text(draw, xy, text, size=size, min_size=min_size)


def oval(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 50) -> None:
    draw.ellipse(xy, outline=LINE, fill="white", width=3)
    center_text(draw, xy, text, size=size, min_size=34)


def diamond(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 48) -> None:
    x1, y1, x2, y2 = xy
    pts = [
        ((x1 + x2) // 2, y1),
        (x2, (y1 + y2) // 2),
        ((x1 + x2) // 2, y2),
        (x1, (y1 + y2) // 2),
    ]
    draw.polygon(pts, outline=LINE, fill="white")
    draw.line(pts + [pts[0]], fill=LINE, width=3)
    center_text(draw, xy, text, size=size, min_size=32)


def arrow_head(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], width: int = 3) -> None:
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    length = 22
    spread = math.pi / 7
    p1 = (end[0] - length * math.cos(angle - spread), end[1] - length * math.sin(angle - spread))
    p2 = (end[0] - length * math.cos(angle + spread), end[1] - length * math.sin(angle + spread))
    draw.polygon([end, p1, p2], fill=LINE)


def arrow(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], width: int = 3) -> None:
    draw.line([start, end], fill=LINE, width=width)
    arrow_head(draw, start, end, width)


def poly_arrow(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]], width: int = 3) -> None:
    for a, b in zip(points, points[1:]):
        draw.line([a, b], fill=LINE, width=width)
    arrow_head(draw, points[-2], points[-1], width)


def connector(draw: ImageDraw.ImageDraw, start: tuple[int, int], end: tuple[int, int], width: int = 2) -> None:
    draw.line([start, end], fill=LINE, width=width)


def label(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], text: str, size: int = 42) -> None:
    center_text(draw, xy, text, size=size, min_size=30)


def actor(draw: ImageDraw.ImageDraw, cx: int, cy: int, text: str) -> None:
    draw.ellipse((cx - 36, cy - 120, cx + 36, cy - 48), outline=LINE, width=3)
    draw.line((cx, cy - 48, cx, cy + 58), fill=LINE, width=3)
    draw.line((cx - 72, cy - 5, cx + 72, cy - 5), fill=LINE, width=3)
    draw.line((cx, cy + 58, cx - 58, cy + 138), fill=LINE, width=3)
    draw.line((cx, cy + 58, cx + 58, cy + 138), fill=LINE, width=3)
    label(draw, (cx - 120, cy + 150, cx + 120, cy + 225), text, 44)


def save(img: Image.Image, name: str) -> Path:
    path = OPT_DIR / name
    img = fit_to_canvas(img)
    img.save(path, "PNG", optimize=False, compress_level=6)
    return path


def fit_to_canvas(img: Image.Image, margin: int = 64) -> Image.Image:
    bg = Image.new("RGB", img.size, "white")
    diff = ImageChops.difference(img, bg)
    bbox = diff.getbbox()
    if bbox is None:
        return img
    x1, y1, x2, y2 = bbox
    x1 = max(0, x1 - margin)
    y1 = max(0, y1 - margin)
    x2 = min(W, x2 + margin)
    y2 = min(H, y2 + margin)
    cropped = img.crop((x1, y1, x2, y2))
    scale = min((W - margin * 2) / cropped.width, (H - margin * 2) / cropped.height, 1.35)
    new_size = (int(cropped.width * scale), int(cropped.height * scale))
    resized = cropped.resize(new_size, Image.Resampling.LANCZOS)
    out = Image.new("RGB", (W, H), "white")
    out.paste(resized, ((W - new_size[0]) // 2, (H - new_size[1]) // 2))
    return out


def diagram_use_case() -> Path:
    img, d = canvas()
    d.rectangle((500, 110, 1700, 1215), outline=LINE, width=3)
    label(d, (535, 125, 825, 178), "系统边界", 42)
    role_boxes = {
        "安全管理员": (90, 275, 350, 365),
        "车间班组": (90, 805, 350, 895),
        "系统管理员": (1850, 275, 2110, 365),
        "外部通知服务": (1850, 805, 2110, 895),
    }
    for text, xy in role_boxes.items():
        rect(d, xy, text, 44, fill=LIGHT)
    left_cases = [
        ("实时监控", 245),
        ("电子围栏配置", 405),
        ("告警档案查询", 565),
        ("事件处置闭环", 805),
        ("AI分析报告", 965),
    ]
    right_cases = [
        ("登录鉴权", 245),
        ("多路摄像头管理", 405),
        ("模型版本治理", 565),
        ("审计追踪", 725),
        ("外部通知联动", 965),
    ]
    for text, y in left_cases:
        oval(d, (650, y - 58, 1050, y + 58), text, 50)
    for text, y in right_cases:
        oval(d, (1150, y - 58, 1550, y + 58), text, 50)

    def bus_from_left(actor_xy: tuple[int, int, int, int], ys: list[int]) -> None:
        rail_x = 455
        actor_mid = (actor_xy[1] + actor_xy[3]) // 2
        d.line((actor_xy[2], actor_mid, rail_x, actor_mid), fill=LINE, width=2)
        d.line((rail_x, min(min(ys), actor_mid), rail_x, max(max(ys), actor_mid)), fill=LINE, width=2)
        for y in ys:
            d.line((rail_x, y, 650, y), fill=LINE, width=2)

    def bus_from_right(actor_xy: tuple[int, int, int, int], ys: list[int]) -> None:
        rail_x = 1745
        actor_mid = (actor_xy[1] + actor_xy[3]) // 2
        d.line((rail_x, min(min(ys), actor_mid), rail_x, max(max(ys), actor_mid)), fill=LINE, width=2)
        for y in ys:
            d.line((1550, y, rail_x, y), fill=LINE, width=2)
        d.line((rail_x, actor_mid, actor_xy[0], actor_mid), fill=LINE, width=2)

    bus_from_left(role_boxes["安全管理员"], [245, 405, 565])
    bus_from_left(role_boxes["车间班组"], [805, 965])
    bus_from_right(role_boxes["系统管理员"], [245, 405, 565, 725])
    bus_from_right(role_boxes["外部通知服务"], [965])
    return save(img, "01_use_case.png")


def diagram_architecture() -> Path:
    img, d = canvas()
    layers = [
        ("前端展示层", ["登录控制台", "实时监控", "设备中心", "事件处置", "统计分析"]),
        ("业务服务层", ["FastAPI路由", "Token鉴权", "设备控制", "规则引擎", "审计维护"]),
        ("视觉算法层", ["YOLOv8推理", "ByteTrack跟踪", "时序平滑", "烟火检测", "电子围栏"]),
        ("安全运营层", ["告警聚合", "事件工单", "整改复查", "巡检任务", "应急预案"]),
        ("数据服务层", ["MySQL", "模型权重", "截图文件", "邮件通知", "企业微信"]),
    ]
    y = 100
    for title, items in layers:
        rect(d, (130, y, 420, y + 150), title, 56, fill=LIGHT)
        x = 500
        for item in items:
            rect(d, (x, y + 28, x + 280, y + 122), item, 46)
            x += 310
        if y < 1000:
            arrow(d, (1100, y + 150), (1100, y + 205))
        y += 220
    return save(img, "02_architecture.png")


def diagram_module_structure() -> Path:
    img, d = canvas()
    rect(d, (760, 70, 1440, 165), "车间安全智能监管系统", 58, fill=LIGHT)
    modules = [
        ("用户与权限", ["登录鉴权", "Token校验", "系统设置"]),
        ("视频接入", ["摄像头接入", "RTSP通道", "运行监测"]),
        ("视觉识别", ["安全帽识别", "工服识别", "烟火识别"]),
        ("规则判定", ["电子围栏", "时序平滑", "复合规则"]),
        ("安全运营", ["告警事件", "整改复查", "巡检任务"]),
        ("模型治理", ["误报反馈", "回训批次", "发布回滚"]),
    ]
    centers = [230, 580, 930, 1280, 1630, 1980]
    d.line((1100, 165, 1100, 245), fill=LINE, width=3)
    d.line((centers[0], 245, centers[-1], 245), fill=LINE, width=3)
    for cx, (title, subs) in zip(centers, modules):
        arrow(d, (cx, 245), (cx, 330))
        rect(d, (cx - 135, 330, cx + 135, 425), title, 48, fill=LIGHT)
        y = 495
        for sub in subs:
            arrow(d, (cx, y - 70), (cx, y))
            rect(d, (cx - 135, y, cx + 135, y + 82), sub, 42)
            y += 135
    return save(img, "03_module_structure.png")


def diagram_business_flow() -> Path:
    img, d = canvas()
    steps = ["视频源", "帧解码", "目标检测", "跟踪关联", "时序确认", "规则联动", "告警入库", "事件工单", "统计分析"]
    x0, gap, w, h = 80, 35, 205, 92
    y = 220
    for i, step in enumerate(steps):
        x = x0 + i * (w + gap)
        rect(d, (x, y, x + w, y + h), step, 42)
        if i < len(steps) - 1:
            arrow(d, (x + w, y + h // 2), (x + w + gap, y + h // 2))
    supports = [
        ("电子围栏\n区域约束", 560, 455),
        ("时序确认\n抑制抖动", 1040, 455),
        ("风险升级\n复合规则", 1280, 455),
    ]
    for text, x, sy in supports:
        rect(d, (x, sy, x + 250, sy + 100), text, 40, fill=LIGHT)
        arrow(d, (x + 125, sy), (x + 125, 312))
    feedback = ["人工复核", "误报反馈", "样本采集", "模型回训", "发布审批"]
    fx0, fy = 420, 840
    for i, step in enumerate(feedback):
        x = fx0 + i * 300
        rect(d, (x, fy, x + 220, fy + 92), step, 42)
        if i < len(feedback) - 1:
            arrow(d, (x + 220, fy + 46), (x + 300, fy + 46))
    poly_arrow(d, [(1660, 312), (1660, 710), (530, 710), (530, 840)])
    label(d, (760, 720, 1440, 805), "低置信度结果进入模型治理闭环", 46)
    return save(img, "04_business_flow.png")


def diagram_data_flow() -> Path:
    img, d = canvas()
    rect(d, (90, 190, 350, 300), "摄像头/\n视频文件", 46, fill=LIGHT)
    rect(d, (90, 640, 350, 750), "管理员", 46, fill=LIGHT)
    rect(d, (90, 995, 350, 1105), "误报反馈", 46, fill=LIGHT)

    p1 = (500, 175, 805, 315)
    p2 = (895, 175, 1200, 315)
    p3 = (1290, 175, 1595, 315)
    event = (1740, 175, 2050, 315)
    p4 = (500, 625, 805, 765)
    p5 = (895, 980, 1200, 1120)
    d1 = (1290, 625, 1595, 765)
    d2 = (1290, 430, 1595, 540)
    d3 = (1290, 980, 1595, 1120)

    for xy, text in [
        (p1, "P1\n视频采集与预处理"),
        (p2, "P2\n视觉检测与跟踪"),
        (p3, "P3\n规则判定与升级"),
        (p4, "P4\n事件处置与复核"),
        (p5, "P5\n模型反馈治理"),
    ]:
        oval(d, xy, text, 44)
    rect(d, event, "告警事件\n类别/置信度/截图", 40, fill=LIGHT)
    rect(d, d1, "D1 告警与事件库", 42)
    rect(d, d2, "D2 设备规则库", 42)
    rect(d, d3, "D3 模型与样本库", 42)

    arrow(d, (350, 245), (500, 245))
    arrow(d, (805, 245), (895, 245))
    arrow(d, (1200, 245), (1290, 245))
    arrow(d, (1595, 245), (1740, 245))
    arrow(d, (1442, 315), (1442, 430))
    arrow(d, (350, 695), (500, 695))
    arrow(d, (805, 695), (1290, 695))
    poly_arrow(d, [(1895, 315), (1895, 695), (1595, 695)])
    arrow(d, (350, 1050), (895, 1050))
    arrow(d, (1200, 1050), (1290, 1050))
    label(d, (1660, 880, 2050, 1035), "三类数据分库存储：\n规则配置、告警事件、模型样本", 40)
    return save(img, "05_data_flow.png")


def diagram_detection_pipeline() -> Path:
    img, d = canvas()
    steps = [
        ("视频帧", 90),
        ("尺寸适配\n帧预处理", 370),
        ("YOLOv8\n模型推理", 680),
        ("ByteTrack\n目标跟踪", 990),
        ("时序投票\n规则判定", 1300),
        ("告警输出", 1630),
    ]
    y, w, h = 245, 230, 100
    for i, (text, x) in enumerate(steps):
        rect(d, (x, y, x + w, y + h), text, 42)
        if i < len(steps) - 1:
            arrow(d, (x + w, y + h // 2), (steps[i + 1][1], y + h // 2))
    supports = [
        ("电子围栏\n空间约束", 990, 520),
        ("置信度阈值\n过滤误检", 1300, 520),
        ("烟火HSV\n兜底识别", 680, 520),
    ]
    for text, x, sy in supports:
        rect(d, (x, sy, x + 230, sy + 100), text, 40, fill=LIGHT)
        arrow(d, (x + 115, sy), (x + 115, y + h))
    diamond(d, (1620, 520, 1870, 660), "置信度分层", 42)
    arrow(d, (1745, 345), (1745, 520))
    rect(d, (1350, 830, 1635, 930), "低置信度结果\n进入人工复核", 38)
    rect(d, (1770, 830, 2055, 930), "高置信度结果\n自动生成事件", 38)
    poly_arrow(d, [(1680, 660), (1492, 660), (1492, 830)])
    poly_arrow(d, [(1810, 660), (1912, 660), (1912, 830)])
    return save(img, "06_detection_pipeline.png")


def diagram_alert_sequence() -> Path:
    img, d = canvas()
    lanes = [
        ("摄像头", 190),
        ("检测线程", 560),
        ("告警管理器", 930),
        ("MySQL/通知服务", 1300),
        ("前端页面", 1670),
        ("管理员", 1970),
    ]
    for name, x in lanes:
        rect(d, (x - 120, 110, x + 120, 190), name, 40, fill=LIGHT)
        d.line((x, 205, x, 1125), fill=(90, 90, 90), width=2)
    messages = [
        (190, 560, "1 持续推送视频帧"),
        (560, 930, "2 提交稳定风险结果"),
        (930, 1300, "3 写入告警并生成工单"),
        (1300, 1970, "4 触发高风险通知"),
        (930, 1670, "5 推送页面状态"),
        (1970, 1670, "6 认领与处置"),
        (1670, 930, "7 更新事件状态"),
        (930, 1300, "8 归档闭环记录"),
    ]
    y = 285
    for x1, x2, text in messages:
        arrow(d, (x1, y), (x2, y))
        label(d, (min(x1, x2) + 18, y - 62, max(x1, x2) - 18, y - 8), text, 34)
        y += 105
    return save(img, "07_alert_sequence.png")


def table_box(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], title: str, attrs: list[str]) -> None:
    x1, y1, x2, y2 = xy
    draw.rectangle(xy, outline=LINE, fill="white", width=3)
    header_h = 58
    draw.rectangle((x1, y1, x2, y1 + header_h), outline=LINE, fill=LIGHT, width=3)
    center_text(draw, (x1, y1, x2, y1 + header_h), title, 38, 30)
    row_h = (y2 - y1 - header_h) / max(1, len(attrs))
    for i, attr in enumerate(attrs):
        yy = int(y1 + header_h + i * row_h)
        if i:
            draw.line((x1, yy, x2, yy), fill=LINE, width=2)
        center_text(draw, (x1 + 8, yy, x2 - 8, int(yy + row_h)), attr, 32, 26)


def diagram_er() -> Path:
    img, d = canvas()
    table_box(d, (110, 145, 390, 350), "devices", ["id", "source", "area"])
    table_box(d, (545, 145, 825, 350), "rules", ["area_id", "rule_type", "threshold"])
    table_box(d, (980, 145, 1260, 350), "model_versions", ["version", "metrics", "status"])
    table_box(d, (700, 500, 1000, 740), "alerts", ["device_id", "rule_id", "snapshot", "confidence"])
    table_box(d, (700, 900, 1000, 1135), "incident_cases", ["alert_id", "owner", "state", "deadline"])
    table_box(d, (250, 920, 560, 1125), "corrective_actions", ["case_id", "evidence", "finished_at"])
    table_box(d, (1140, 920, 1450, 1125), "verification_reviews", ["case_id", "result", "reviewer"])
    table_box(d, (1585, 500, 1895, 735), "patrol_tasks", ["area_id", "risk_score", "state"])
    poly_arrow(d, [(390, 250), (700, 600)])
    poly_arrow(d, [(825, 250), (820, 500)])
    poly_arrow(d, [(1120, 350), (985, 500)])
    arrow(d, (850, 740), (850, 900))
    arrow(d, (700, 1015), (560, 1015))
    arrow(d, (1000, 1015), (1140, 1015))
    poly_arrow(d, [(1000, 620), (1585, 620)])
    label(d, (410, 390, 690, 455), "1:N", 34)
    label(d, (860, 790, 970, 850), "1:1", 34)
    return save(img, "09_er_diagram.png")


def diagram_deployment() -> Path:
    img, d = canvas()
    rect(d, (100, 330, 410, 500), "浏览器终端\nHTML/CSS/JS\nECharts\nMJPEG预览", 38, fill=LIGHT)
    rect(d, (555, 235, 950, 595), "应用服务器\nFastAPI\n多摄像头管理器\n告警与事件服务", 40)
    rect(d, (1120, 170, 1535, 420), "算法运行环境\nYOLOv8\nByteTrack\nOpenCV\nFireSmoke模型", 38)
    rect(d, (1120, 625, 1535, 850), "数据存储\nMySQL\n截图文件\n模型权重", 38)
    rect(d, (1690, 230, 2020, 430), "外部服务\nSMTP邮件\n企业微信\nAI接口", 38, fill=LIGHT)
    arrow(d, (410, 415), (555, 415))
    arrow(d, (950, 330), (1120, 290))
    arrow(d, (950, 500), (1120, 720))
    arrow(d, (1535, 325), (1690, 325))
    poly_arrow(d, [(1535, 735), (1640, 735), (1640, 360), (1690, 360)])
    label(d, (500, 635, 1040, 730), "HTTP接口、视频流和管理页面分离，便于后续扩展部署", 38)
    return save(img, "09_deployment.png")


def diagram_multi_camera() -> Path:
    img, d = canvas()
    rect(d, (760, 80, 1440, 170), "MultiCameraManager\n设备运行调度中心", 46, fill=LIGHT)
    sources = ["默认摄像头", "本地视频", "RTSP通道", "车间入口", "仓储区域"]
    centers = [300, 700, 1100, 1500, 1900]
    d.line((1100, 170, 1100, 260), fill=LINE, width=3)
    d.line((centers[0], 260, centers[-1], 260), fill=LINE, width=3)
    for cx, name in zip(centers, sources):
        arrow(d, (cx, 260), (cx, 335))
        rect(d, (cx - 135, 335, cx + 135, 425), name, 42)
        arrow(d, (cx, 425), (cx, 520))
        rect(d, (cx - 150, 520, cx + 150, 640), "VideoDetector\n独立线程\n帧缓存", 36)
        d.line((cx, 640, cx, 740), fill=LINE, width=3)
    d.line((centers[0], 740, centers[-1], 740), fill=LINE, width=3)
    rect(d, (620, 875, 960, 990), "AlertManager\n告警聚合入库", 40, fill=LIGHT)
    rect(d, (1240, 875, 1580, 990), "Runtime API\n状态与预览输出", 40, fill=LIGHT)
    arrow(d, (820, 740), (820, 875))
    arrow(d, (1410, 740), (1410, 875))
    return save(img, "11_multi_camera.png")


def diagram_model_governance() -> Path:
    img, d = canvas()
    steps = [
        ("检测结果", 150, 230),
        ("人工复核", 410, 230),
        ("误报反馈", 670, 230),
        ("回训批次", 930, 230),
        ("样本采集", 1190, 230),
        ("实验记录", 1450, 230),
        ("质量检查", 1710, 230),
        ("发布审批", 1710, 650),
        ("灰度/回滚", 1190, 650),
    ]
    for text, x, y in steps:
        rect(d, (x, y, x + 210, y + 95), text, 40)
    for i in range(6):
        arrow(d, (steps[i][1] + 210, 278), (steps[i + 1][1], 278))
    poly_arrow(d, [(1815, 325), (1815, 650)])
    arrow(d, (1710, 698), (1400, 698))
    arrow(d, (1190, 698), (880, 698))
    poly_arrow(d, [(880, 698), (880, 980), (255, 980), (255, 325)])
    rect(d, (465, 610, 760, 735), "阈值重设\n补充低光样本\n修正规则", 36, fill=LIGHT)
    rect(d, (1010, 470, 1305, 575), "模型版本存档\n指标记录\n回滚证据", 36, fill=LIGHT)
    arrow(d, (775, 325), (610, 610))
    arrow(d, (1555, 325), (1158, 470))
    return save(img, "11_model_governance.png")


def diagram_incident_state() -> Path:
    img, d = canvas()
    states = ["待复核", "新建事件", "已认领", "处理中", "已整改", "复查通过", "关闭归档"]
    x0, y, w, gap = 100, 310, 230, 65
    boxes = []
    for i, state in enumerate(states):
        x = x0 + i * (w + gap)
        rect(d, (x, y, x + w, y + 90), state, 40)
        boxes.append((x, y, x + w, y + 90))
        if i:
            arrow(d, (x - gap, y + 45), (x, y + 45))
    rect(d, (100, 660, 330, 750), "误报驳回", 40, fill=LIGHT)
    rect(d, (1010, 660, 1240, 750), "补充整改", 40, fill=LIGHT)
    rect(d, (1305, 660, 1535, 750), "复查不通过", 40, fill=LIGHT)
    poly_arrow(d, [(215, 400), (215, 660)])
    poly_arrow(d, [(1420, 400), (1420, 660)])
    arrow(d, (1305, 705), (1240, 705))
    poly_arrow(d, [(1125, 660), (1125, 445), (1125, 400)])
    label(d, (380, 790, 1760, 875), "事件状态必须按确认、认领、整改、复查、归档顺序流转，避免跳步和责任不清", 42)
    return save(img, "13_incident_state.png")


def diagram_test_flow() -> Path:
    img, d = canvas()
    headers = ["需求条目", "测试用例", "执行数据", "缺陷记录", "复测确认", "测试报告"]
    rows = [
        ["多摄像头接入", "启动/停止/预览", "接口响应与运行态", "源不可用/超时", "更新状态", "接入结论"],
        ["违规检测", "视频帧推理", "置信度/截图", "漏报/误报", "样本反馈", "模型结论"],
        ["事件闭环", "告警到工单", "处置记录", "状态异常", "复查验收", "闭环率"],
        ["模型治理", "发布审批", "实验指标", "审批失败", "回滚验证", "治理记录"],
    ]
    x0, y0, cw, rh = 115, 170, 315, 150
    for c, head in enumerate(headers):
        rect(d, (x0 + c * cw, y0, x0 + (c + 1) * cw, y0 + rh), head, 40, fill=LIGHT)
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            rect(d, (x0 + c * cw, y0 + (r + 1) * rh, x0 + (c + 1) * cw, y0 + (r + 2) * rh), text, 38)
    return save(img, "13_test_flow.png")


def diagram_component() -> Path:
    img, d = canvas()
    groups = [
        ("前端组件", ["页面路由", "视频预览", "设备控制", "图表渲染", "设置中心"], 140),
        ("API组件", ["鉴权接口", "设备接口", "告警接口", "事件接口", "模型接口"], 620),
        ("核心服务", ["VideoDetector", "MultiCameraManager", "AlertManager", "IncidentScheduler", "Notifier"], 1100),
        ("支撑服务", ["MySQL", "截图文件", "模型权重", "外部通知"], 1580),
    ]
    for title, items, x in groups:
        rect(d, (x, 120, x + 360, 1010), "", fill="white")
        rect(d, (x + 40, 160, x + 320, 245), title, 44, fill=LIGHT)
        y = 310
        for item in items:
            rect(d, (x + 60, y, x + 300, y + 82), item, 34)
            y += 118
    arrow(d, (500, 565), (620, 565))
    arrow(d, (980, 565), (1100, 565))
    arrow(d, (1460, 565), (1580, 565))
    return save(img, "14_component.png")


def diagram_maintenance() -> Path:
    img, d = canvas()
    steps = [
        ("维护请求", 80),
        ("dry-run预演", 350),
        ("风险识别", 620),
        ("确认标记", 890),
        ("执行动作", 1160),
        ("审计留痕", 1430),
        ("健康检查", 1700),
    ]
    y = 235
    for i, (text, x) in enumerate(steps):
        rect(d, (x, y, x + 220, y + 92), text, 40)
        if i < len(steps) - 1:
            arrow(d, (x + 220, y + 46), (steps[i + 1][1], y + 46))
    rect(d, (555, 560, 825, 665), "低风险动作\n种子数据/模板补齐", 36, fill=LIGHT)
    rect(d, (1010, 560, 1300, 665), "高风险动作\n历史事件同步", 36, fill=LIGHT)
    rect(d, (1335, 875, 1695, 1015), "审计日志\nmaintenance_run\nmaintenance_preview\nmaintenance_blocked", 32, fill=LIGHT)
    arrow(d, (730, 327), (690, 560))
    arrow(d, (730, 327), (1155, 560))
    poly_arrow(d, [(690, 665), (690, 800), (1515, 800), (1515, 875)])
    poly_arrow(d, [(1155, 665), (1155, 800), (1515, 800)])
    return save(img, "15_maintenance.png")


def diagram_risk_heatmap() -> Path:
    img, d = canvas()
    inputs = [("轨迹点", 190), ("事件等级", 410), ("行为标签", 630)]
    for text, y in inputs:
        rect(d, (150, y, 400, y + 95), text, 42, fill=LIGHT)
        arrow(d, (400, y + 48), (610, 455))
    rect(d, (610, 390, 900, 520), "网格化空间聚合", 42)
    rect(d, (1080, 390, 1370, 520), "风险加权评分", 42)
    arrow(d, (900, 455), (1080, 455))
    outputs = [("热点区域提取", 1560, 250), ("区域画像", 1560, 455), ("巡检任务生成", 1560, 660)]
    for text, x, y in outputs:
        rect(d, (x, y, x + 300, y + 95), text, 42, fill=LIGHT)
        poly_arrow(d, [(1370, 455), (1465, 455), (1465, y + 48), (x, y + 48)])
    label(d, (590, 760, 1420, 865), "风险分数由严重级别、样本数量、停留行为和区域频次共同决定", 42)
    return save(img, "16_risk_heatmap_logic.png")


DIAGRAM_BUILDERS = [
    diagram_use_case,
    diagram_architecture,
    diagram_module_structure,
    diagram_business_flow,
    diagram_data_flow,
    diagram_detection_pipeline,
    diagram_alert_sequence,
    diagram_er,
    diagram_deployment,
    diagram_multi_camera,
    diagram_model_governance,
    diagram_incident_state,
    diagram_test_flow,
    diagram_component,
    diagram_maintenance,
    diagram_risk_heatmap,
]


def build_old_hash_map() -> dict[str, str]:
    result = {}
    for path in DIAGRAM_DIR.glob("*.png"):
        result[hashlib.sha256(path.read_bytes()).hexdigest()] = path.name
    return result


def replace_docx_media(docx_path: Path, old_hash_to_name: dict[str, str]) -> int:
    tmp = docx_path.with_suffix(".diagram.tmp.docx")
    replaced = 0
    with ZipFile(docx_path, "r") as zin, ZipFile(tmp, "w", ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename.startswith("word/media/") and info.filename.lower().endswith(".png"):
                old_hash = hashlib.sha256(data).hexdigest()
                diagram_name = old_hash_to_name.get(old_hash)
                if diagram_name:
                    data = (OPT_DIR / diagram_name).read_bytes()
                    replaced += 1
            zout.writestr(info, data)
    tmp.replace(docx_path)
    return replaced


def make_contact_sheet(paths: list[Path]) -> Path:
    cols = 4
    thumb_w, thumb_h = 440, 270
    rows = math.ceil(len(paths) / cols)
    sheet = Image.new("RGB", (cols * thumb_w, rows * (thumb_h + 58)), "white")
    d = ImageDraw.Draw(sheet)
    fnt = font(28)
    for idx, path in enumerate(paths):
        image = Image.open(path).convert("RGB")
        image.thumbnail((thumb_w - 20, thumb_h - 20))
        x = (idx % cols) * thumb_w + (thumb_w - image.width) // 2
        y = (idx // cols) * (thumb_h + 58) + 10
        sheet.paste(image, (x, y))
        name = path.name
        tw = text_width(d, name, fnt)
        d.text(((idx % cols) * thumb_w + (thumb_w - tw) / 2, y + thumb_h), name, fill=LINE, font=fnt)
    out = TMP_DIR / "optimized_diagrams_contact.png"
    sheet.save(out, "PNG")
    return out


def main() -> None:
    OPT_DIR.mkdir(parents=True, exist_ok=True)
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    old_hash_to_name = build_old_hash_map()
    for old in OPT_DIR.glob("*.png"):
        old.unlink()

    paths = [builder() for builder in DIAGRAM_BUILDERS]
    for path in paths:
        shutil.copy2(path, DIAGRAM_DIR / path.name)

    contact = make_contact_sheet(paths)
    for docx in DOCX_TARGETS:
        if docx.exists():
            count = replace_docx_media(docx, old_hash_to_name)
            print(f"{docx.name}: replaced {count} images")
    print(f"optimized_diagrams {len(paths)}")
    print(f"contact_sheet {contact}")


if __name__ == "__main__":
    main()
