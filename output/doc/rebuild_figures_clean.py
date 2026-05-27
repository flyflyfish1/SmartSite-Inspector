# -*- coding: utf-8 -*-
from __future__ import annotations

import csv
import math
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import matplotlib.pyplot as plt
from docx import Document
from docx.oxml.ns import qn
from lxml import etree
from PIL import Image, ImageDraw, ImageFont


BASE = Path(r"d:\bishe\output\doc")
DOCX = BASE / "thesis_final_ascii.docx"
OUT_DOCX = BASE / "毕业论文-修订完善版-杨鹏飞-黑白线图版-v2.docx"
FIG_DIR = BASE / "generated_figures_clean_v2"
FONT_PATH = Path(r"C:\Windows\Fonts\simsun.ttc")

NS = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "wp": "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "pic": "http://schemas.openxmlformats.org/drawingml/2006/picture",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}

BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
W = 2200
FONT = ImageFont.truetype(str(FONT_PATH), 60)   #宋体，小四比例
FONT_SMALL = ImageFont.truetype(str(FONT_PATH), 52)


def new_canvas(h: int = 1000) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGB", (W, h), WHITE)
    return img, ImageDraw.Draw(img)


def tw(draw: ImageDraw.ImageDraw, text: str, font=FONT) -> int:
    if not text:
        return 0
    return int(draw.textbbox((0, 0), text, font=font)[2])


def wrap(draw: ImageDraw.ImageDraw, text: str, max_w: int, font=FONT) -> list[str]:
    lines: list[str] = []
    for part in text.split("\n"):
        cur = ""
        for ch in part:
            if tw(draw, cur + ch, font) <= max_w or not cur:
                cur += ch
            else:
                lines.append(cur)
                cur = ch
        lines.append(cur)
    return [x for x in lines if x]


def text_center(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], text: str, font=FONT) -> None:
    x, y, w, h = box
    lines = wrap(draw, text, max(20, w - 34), font)
    line_h = int(font.size * 1.05)
    total = len(lines) * line_h
    cy = y + (h - total) / 2
    for line in lines:
        draw.text((x + (w - tw(draw, line, font)) / 2, cy), line, font=font, fill=BLACK)
        cy += line_h


def box(draw: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, text: str, font=FONT, radius: int = 18) -> None:
    draw.rounded_rectangle([x, y, x + w, y + h], radius=radius, outline=BLACK, width=5, fill=WHITE)
    text_center(draw, (x, y, w, h), text, font)


def rect(draw: ImageDraw.ImageDraw, x: int, y: int, w: int, h: int, text: str, font=FONT) -> None:
    draw.rectangle([x, y, x + w, y + h], outline=BLACK, width=5, fill=WHITE)
    text_center(draw, (x, y, w, h), text, font)


def line(draw: ImageDraw.ImageDraw, p1: tuple[int, int], p2: tuple[int, int], width: int = 5) -> None:
    draw.line([p1, p2], fill=BLACK, width=width)


def arrow(draw: ImageDraw.ImageDraw, p1: tuple[int, int], p2: tuple[int, int], width: int = 5) -> None:
    draw.line([p1, p2], fill=BLACK, width=width)
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    l = 28
    pts = [
        p2,
        (p2[0] + l * math.cos(ang + math.pi * 0.82), p2[1] + l * math.sin(ang + math.pi * 0.82)),
        (p2[0] + l * math.cos(ang - math.pi * 0.82), p2[1] + l * math.sin(ang - math.pi * 0.82)),
    ]
    draw.polygon(pts, fill=BLACK)


def elbow_arrow(draw: ImageDraw.ImageDraw, points: list[tuple[int, int]], width: int = 5) -> None:
    for a, b in zip(points[:-2], points[1:-1]):
        draw.line([a, b], fill=BLACK, width=width)
    arrow(draw, points[-2], points[-1], width)


def diamond(draw: ImageDraw.ImageDraw, cx: int, cy: int, w: int, h: int, text: str, font=FONT) -> None:
    pts = [(cx, cy - h // 2), (cx + w // 2, cy), (cx, cy + h // 2), (cx - w // 2, cy)]
    draw.polygon(pts, fill=WHITE, outline=BLACK)
    draw.line(pts + [pts[0]], fill=BLACK, width=5)
    text_center(draw, (cx - w // 2 + 22, cy - h // 2 + 12, w - 44, h - 24), text, font)


def save(img: Image.Image, name: str) -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    img.save(FIG_DIR / name, "PNG", optimize=True)


def fig1() -> None:
    img, d = new_canvas(1000)
    rows = [
        ("展示交互层", ["指挥总览", "实时监控", "事件处置"]),
        ("接口服务层", ["FastAPI", "鉴权会话", "设备接口"]),
        ("算法处理层", ["YOLOv8", "ByteTrack", "电子围栏"]),
        ("数据通知层", ["MySQL", "截图文件", "邮件通知"]),
        ("治理维护层", ["模型版本", "审计日志", "误报反馈"]),
    ]
    y = 80
    for layer, items in rows:
        rect(d, 120, y, 360, 120, layer)
        x = 620
        for item in items:
            box(d, x, y + 16, 360, 88, item)
            x += 455
        y += 175
    save(img, "image1.png")


def fig2() -> None:
    img, d = new_canvas(760)
    steps = [
        ("登录\n选择视频源", 110),
        ("加载页面\n绘制围栏", 470),
        ("校验请求\n启动任务", 830),
        ("检测跟踪\n规则判定", 1190),
        ("告警入库\n页面通知", 1550),
    ]
    y = 160
    for text, x in steps:
        box(d, x, y, 280, 150, text)
    for (_, x1), (_, x2) in zip(steps[:-1], steps[1:]):
        arrow(d, (x1 + 280, y + 75), (x2, y + 75))
    box(d, 470, 460, 310, 125, "处置复查\n关闭事件")
    box(d, 1050, 460, 310, 125, "统计分析\n风险复盘")
    elbow_arrow(d, [(1690, 290), (1690, 395), (620, 395), (620, 460)])
    arrow(d, (780, 522), (1050, 522))
    save(img, "image2.png")


def fig3() -> None:
    img, d = new_canvas(1050)
    cols = [
        ("用户与权限", ["登录鉴权", "Token校验", "系统设置"]),
        ("视频接入", ["实时监控", "离线检测", "设备管理"]),
        ("智能检测", ["防护识别", "烟火识别", "模型切换"]),
        ("告警事件", ["告警记录", "事件处置", "整改复查"]),
        ("统计治理", ["统计分析", "审计日志", "模型反馈"]),
    ]
    x = 95
    for title, items in cols:
        rect(d, x, 90, 360, 120, title)
        y = 270
        for item in items:
            box(d, x + 28, y, 304, 95, item)
            y += 145
        x += 410
    save(img, "image3.png")


def fig4() -> None:
    img, d = new_canvas(1000)
    actors = ["安全管理员", "车间值班员", "系统维护员", "外部通知服务"]
    cases = [
        ["登录鉴权", "实时监控", "绘制围栏"],
        ["查看告警", "处置事件", "统计分析"],
        ["模型切换", "设备管理", "审计维护"],
        ["邮件通知", "状态回传", "消息提醒"],
    ]
    rect(d, 105, 85, 420, 110, "参与者")
    for j, h in enumerate(["用例一", "用例二", "用例三"]):
        rect(d, 525 + j * 520, 85, 520, 110, h)
    y = 195
    for i, actor in enumerate(actors):
        rect(d, 105, y, 420, 150, actor)
        for j in range(3):
            rect(d, 525 + j * 520, y, 520, 150, cases[i][j])
        y += 150
    save(img, "image4.png")


def fig5() -> None:
    img, d = new_canvas(820)
    box(d, 130, 190, 330, 120, "视频流\n离线文件")
    box(d, 640, 190, 380, 120, "视频采集\n预处理")
    box(d, 1210, 190, 380, 120, "检测跟踪\n规则判定")
    box(d, 1720, 190, 330, 120, "告警事件\n展示通知")
    for x1, x2 in [(460, 640), (1020, 1210), (1590, 1720)]:
        arrow(d, (x1, 250), (x2, 250))
    rect(d, 660, 500, 360, 125, "规则库")
    rect(d, 1230, 500, 360, 125, "告警库")
    rect(d, 150, 500, 360, 125, "管理员操作")
    arrow(d, (510, 562), (660, 562))
    arrow(d, (1410, 310), (1410, 500))
    save(img, "image5.png")


def fig6() -> None:
    img, d = new_canvas(760)
    xs = [110, 440, 770, 1100, 1430]
    texts = ["读取帧", "目标检测", "目标跟踪", "规则判定", "时序确认"]
    for x, t in zip(xs, texts):
        box(d, x, 140, 260, 115, t)
    for x1, x2 in zip(xs[:-1], xs[1:]):
        arrow(d, (x1 + 260, 198), (x2, 198))
    diamond(d, 1810, 198, 260, 145, "是否\n告警")
    arrow(d, (1690, 198), (1680, 198))
    box(d, 1580, 455, 300, 120, "入库截图\n事件生成")
    elbow_arrow(d, [(1810, 270), (1810, 390), (1730, 455)])
    save(img, "image6.png")


def fig7() -> None:
    img, d = new_canvas(850)
    names = ["摄像头", "检测线程", "告警管理", "数据库", "前端页面", "管理员"]
    xs = [160, 520, 880, 1240, 1600, 1960]
    for x, name in zip(xs, names):
        rect(d, x - 135, 85, 270, 95, name)
        line(d, (x, 180), (x, 760), 3)
    msgs = [
        (0, 1, 255, "视频帧"),
        (1, 2, 345, "告警候选"),
        (2, 3, 435, "写入记录"),
        (2, 4, 525, "刷新状态"),
        (4, 5, 615, "页面提示"),
        (5, 2, 705, "处置结果"),
    ]
    for a, b, y, text in msgs:
        arrow(d, (xs[a], y), (xs[b], y), 4)
        d.text(((xs[a] + xs[b]) / 2 - tw(d, text, FONT_SMALL) / 2, y - 62), text, font=FONT_SMALL, fill=BLACK)
    save(img, "image7.png")


def entity(draw: ImageDraw.ImageDraw, x: int, y: int, w: int, name: str, fields: list[str]) -> tuple[int, int, int, int]:
    h = 95 + 72 * len(fields)
    rect(draw, x, y, w, 95, name, FONT_SMALL)
    for i, f in enumerate(fields):
        rect(draw, x, y + 95 + i * 72, w, 72, f, FONT_SMALL)
    return (x, y, w, h)


def fig8() -> None:
    img, d = new_canvas(950)
    dev = entity(d, 80, 120, 390, "devices", ["id", "source", "area"])
    rules = entity(d, 80, 560, 390, "rules", ["id", "device_id", "type"])
    alerts = entity(d, 610, 120, 430, "alerts", ["id", "device_id", "rule_id"])
    events = entity(d, 1180, 120, 430, "events", ["id", "alert_id", "status"])
    rects = entity(d, 1720, 120, 440, "rectifications", ["id", "event_id", "result"])
    revs = entity(d, 1720, 560, 440, "reviews", ["id", "event_id", "closed_at"])
    mods = entity(d, 610, 560, 480, "model_versions", ["id", "name", "status"])
    logs = entity(d, 1180, 560, 480, "experiment_logs", ["id", "model_id", "metrics"])

    def rel(points: list[tuple[int, int]], labels: tuple[str, str] = ("1", "N")) -> None:
        for p1, p2 in zip(points[:-1], points[1:]):
            line(d, p1, p2, 4)
        d.text((points[0][0] + 18, points[0][1] - 42), labels[0], font=FONT_SMALL, fill=BLACK)
        d.text((points[-1][0] - 46, points[-1][1] - 42), labels[1], font=FONT_SMALL, fill=BLACK)

    rel([(470, 276), (610, 276)])
    rel([(470, 716), (540, 716), (540, 431), (610, 431)])
    rel([(1040, 276), (1180, 276)], ("1", "1"))
    rel([(1610, 276), (1720, 276)])
    rel([(1610, 431), (1665, 431), (1665, 716), (1720, 716)])
    rel([(1090, 716), (1180, 716)])
    save(img, "image8.png")


def fig9() -> None:
    img, d = new_canvas(760)
    steps = [
        ("浏览器端", "HTML/CSS/JS\nECharts"),
        ("应用服务", "FastAPI\n鉴权/接口"),
        ("算法环境", "YOLOv8\nOpenCV"),
        ("数据存储", "MySQL\n截图/权重"),
        ("外部服务", "SMTP邮件\n通知接口"),
    ]
    x = 120
    for title, body in steps:
        rect(d, x, 145, 330, 90, title)
        rect(d, x, 235, 330, 145, body, FONT_SMALL)
        x += 410
    for x in [450, 860, 1270, 1680]:
        arrow(d, (x, 262), (x + 80, 262))
    rect(d, 420, 520, 1360, 130, "运行环境：Windows / Python / PyTorch / Ultralytics / OpenCV", FONT_SMALL)
    save(img, "image9.png")


def fig10() -> None:
    img, d = new_canvas(800)
    cams = ["入口摄像头", "仓储摄像头", "焊接区摄像头", "离线视频源"]
    y = 90
    for cam in cams:
        box(d, 100, y, 430, 120, cam)
        arrow(d, (530, y + 60), (790, 365))
        y += 145
    box(d, 790, 280, 460, 170, "多摄像头管理器")
    outs = ["独立检测线程", "状态监测", "预览接口", "告警来源绑定"]
    y = 90
    for out in outs:
        box(d, 1540, y, 450, 120, out)
        arrow(d, (1250, 365), (1540, y + 60))
        y += 145
    save(img, "image10.png")


def fig11() -> None:
    img, d = new_canvas(820)
    steps = ["样本采集", "数据清洗", "训练验证", "发布审批", "灰度上线", "运行反馈"]
    x = 110
    for s in steps:
        box(d, x, 180, 280, 110, s)
        x += 330
    for x1 in [390, 720, 1050, 1380, 1710]:
        arrow(d, (x1, 235), (x1 + 50, 235))
    box(d, 780, 500, 430, 125, "模型版本库")
    elbow_arrow(d, [(1850, 290), (1850, 560), (1210, 560)])
    elbow_arrow(d, [(780, 560), (250, 560), (250, 290)])
    save(img, "image11.png")


def fig12() -> None:
    img, d = new_canvas(720)
    states = ["待确认", "已确认", "处理中", "已整改", "复查通过", "已关闭"]
    x = 120
    for s in states:
        box(d, x, 135, 260, 105, s)
        x += 330
    for x1 in [380, 710, 1040, 1370, 1700]:
        arrow(d, (x1, 188), (x1 + 70, 188))
    box(d, 530, 430, 300, 110, "误报驳回")
    box(d, 1220, 430, 330, 110, "整改不合格\n退回处理")
    elbow_arrow(d, [(580, 240), (580, 355), (680, 430)])
    elbow_arrow(d, [(1320, 240), (1320, 355), (1390, 430)])
    save(img, "image12.png")


def fig13() -> None:
    img, d = new_canvas(780)
    steps = ["测试计划", "用例设计", "执行测试", "缺陷修复", "结果归档"]
    x = 140
    for s in steps:
        box(d, x, 110, 300, 100, s)
        x += 390
    for x1 in [440, 830, 1220, 1610]:
        arrow(d, (x1, 160), (x1 + 90, 160))
    covers = ["接口测试", "页面测试", "算法链路", "业务闭环"]
    x = 250
    for c in covers:
        box(d, x, 460, 330, 105, c)
        x += 470
    save(img, "image13.png")


def fig14() -> None:
    img, d = new_canvas(940)
    headers = ["前端组件", "API组件", "核心服务", "数据/外部"]
    rows = [
        ["页面路由", "鉴权接口", "VideoDetector", "MySQL"],
        ["视频预览", "设备接口", "MultiCameraManager", "截图文件"],
        ["设备控制", "告警接口", "AlertManager", "模型权重"],
        ["图表渲染", "模型接口", "IncidentScheduler", "SMTP通知"],
    ]
    xs = [120, 610, 1100, 1590]
    for x, h in zip(xs, headers):
        rect(d, x, 85, 360, 95, h)
    y = 245
    for row in rows:
        for x, val in zip(xs, row):
            box(d, x, y, 360, 90, val, FONT_SMALL)
        for x in [480, 970, 1460]:
            arrow(d, (x, y + 45), (x + 130, y + 45), 4)
        y += 145
    save(img, "image14.png")


def fig15() -> None:
    img, d = new_canvas(760)
    box(d, 110, 170, 310, 110, "维护请求")
    box(d, 560, 170, 310, 110, "预演检查")
    diamond(d, 1080, 225, 260, 145, "高风险?")
    box(d, 1340, 100, 330, 110, "显式确认")
    box(d, 1340, 340, 330, 110, "普通执行")
    box(d, 1800, 220, 310, 110, "审计记录")
    arrow(d, (420, 225), (560, 225))
    arrow(d, (870, 225), (950, 225))
    arrow(d, (1210, 190), (1340, 155))
    arrow(d, (1210, 260), (1340, 395))
    arrow(d, (1670, 155), (1800, 260))
    arrow(d, (1670, 395), (1800, 280))
    save(img, "image15.png")


def fig16() -> None:
    img, d = new_canvas(760)
    inputs = ["轨迹点", "事件等级", "行为标签", "停留时间"]
    y = 95
    for t in inputs:
        box(d, 120, y, 300, 90, t)
        arrow(d, (420, y + 45), (700, 345))
        y += 135
    box(d, 700, 270, 440, 150, "空间网格\n风险评分")
    box(d, 1320, 290, 330, 110, "风险等级")
    arrow(d, (1140, 345), (1320, 345))
    x0, y0, cell = 1780, 190, 58
    for r in range(6):
        for c in range(6):
            d.rectangle([x0 + c * cell, y0 + r * cell, x0 + (c + 1) * cell, y0 + (r + 1) * cell], outline=BLACK, width=3)
            if 2 <= r <= 4 and 2 <= c <= 4:
                d.line([x0 + c * cell + 8, y0 + r * cell + 8, x0 + (c + 1) * cell - 8, y0 + (r + 1) * cell - 8], fill=BLACK, width=3)
                d.line([x0 + (c + 1) * cell - 8, y0 + r * cell + 8, x0 + c * cell + 8, y0 + (r + 1) * cell - 8], fill=BLACK, width=3)
    arrow(d, (1650, 345), (1780, 345))
    save(img, "image16.png")


def read_col(path: Path, col: str) -> tuple[list[float], list[float]]:
    xs, ys = [], []
    with path.open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            xs.append(float(row["epoch"]))
            ys.append(float(row[col]))
    return xs, ys


def metric_plot(path: Path, col: str, name: str, ylabel: str, note: str) -> None:
    xs, ys = read_col(path, col)
    plt.rcParams["font.sans-serif"] = ["SimSun", "SimHei"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(11, 4.5), dpi=200)
    ax.plot(xs, ys, color="black", linewidth=1.7)
    ax.scatter([xs[-1]], [ys[-1]], color="black", s=20)
    ax.annotate(note, xy=(xs[-1], ys[-1]), xytext=(-105, 22), textcoords="offset points", arrowprops={"arrowstyle": "->", "color": "black"}, fontsize=12)
    ax.set_xlabel("Epoch", fontsize=12)
    ax.set_ylabel(ylabel, fontsize=12)
    ax.tick_params(labelsize=12)
    ax.grid(True, color="0.84", linestyle="-", linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(FIG_DIR / name, facecolor="white")
    plt.close(fig)


def generate_all() -> None:
    for fn in [fig1, fig2, fig3, fig4, fig5, fig6, fig7, fig8, fig9, fig10, fig11, fig12, fig13, fig14, fig15, fig16]:
        fn()
    metric_plot(Path(r"d:\bishe\runs\detect\workshop_safety_model6\results.csv"), "metrics/mAP50-95(B)", "image17.png", "mAP50-95", "0.79085")
    metric_plot(Path(r"d:\bishe\runs\detect\runs\detect\fire_smoke_model\results.csv"), "metrics/precision(B)", "image18.png", "Precision", "0.78499")


def trim_empty_paragraph(paragraph) -> None:
    p = paragraph._element
    p.getparent().remove(p)
    paragraph._p = paragraph._element = None


def clean_text() -> None:
    doc = Document(str(DOCX))
    bad_terms = [
        "\u7b54\u8fa9",      # 答辩
        "\u8bb2\u89e3\u4e3b\u7ebf",  # 讲解主线
        "\u7cfb\u7edf\u6f14\u793a",  # 系统演示
        "\u80fd\u4e0d\u80fd\u8bc6\u522b",  # 能不能识别
        "\u8bc6\u522b\u540e\u600e\u4e48\u7ba1\u7406",  # 识别后怎么管理
        "\u540e\u7eed\u600e\u4e48\u7ef4\u62a4",  # 后续怎么维护
    ]
    replacement = "综合来看，系统设计可从视觉识别、安全运营和工程治理三个层面进行归纳。视觉识别层面关注目标检测、注意力增强、小目标检测、目标跟踪与时序平滑；安全运营层面关注告警入库、事件工单、整改复查、责任追踪和区域风险画像；工程治理层面关注多摄像头接入、运维审计、模型版本、发布审批和回滚记录。三个层面共同支撑系统从风险识别、事件处置到持续迭代的完整闭环。"
    for para in list(doc.paragraphs):
        text = para.text
        if text.startswith("???"):
            para.text = text.lstrip("?")
            for run in para.runs:
                run.font.name = "宋体"
                run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                run.font.size = None
            continue
        if any(term in text for term in bad_terms):
            if len(text.strip()) > 20:
                para.text = replacement
                for run in para.runs:
                    run.font.name = "宋体"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                    run.font.size = None
            else:
                trim_empty_paragraph(para)
    doc.save(str(DOCX))


def target_from_rel(target: str) -> str:
    if target.startswith("word/"):
        return target
    if target.startswith("../"):
        return "word/" + target[3:]
    return "word/" + target


def patch_docx() -> None:
    replacements = {f"word/media/image{i}.png": FIG_DIR / f"image{i}.png" for i in range(1, 19)}
    tmp = BASE / "thesis_clean_fig_tmp.docx"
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
    shutil.copyfile(DOCX, OUT_DOCX)


def fig2() -> None:
    img, d = new_canvas(820)
    steps = [
        ("登录并选择\n视频源", 70),
        ("加载页面\n绘制围栏", 500),
        ("校验请求\n启动任务", 930),
        ("检测跟踪\n规则判定", 1360),
        ("告警入库\n页面通知", 1790),
    ]
    y = 150
    w, h = 360, 150
    for text, x in steps:
        box(d, x, y, w, h, text)
    for (_, x1), (_, x2) in zip(steps[:-1], steps[1:]):
        arrow(d, (x1 + w, y + h // 2), (x2, y + h // 2))

    box(d, 930, 500, 360, 145, "处置复查\n关闭事件")
    box(d, 1360, 500, 360, 145, "统计分析\n风险复盘")
    elbow_arrow(d, [(1970, 300), (1970, 415), (1110, 415), (1110, 500)])
    arrow(d, (1290, 572), (1360, 572))
    save(img, "image2.png")


def fig12() -> None:
    img, d = new_canvas(720)
    states = [
        ("待确认", 75),
        ("已确认", 425),
        ("处理中", 775),
        ("已整改", 1125),
        ("复查通过", 1475),
        ("已关闭", 1825),
    ]
    y = 125
    w, h = 300, 110
    for text, x in states:
        box(d, x, y, w, h, text)
    for (_, x1), (_, x2) in zip(states[:-1], states[1:]):
        arrow(d, (x1 + w, y + h // 2), (x2, y + h // 2))

    box(d, 425, 410, 300, 115, "误报驳回")
    arrow(d, (575, y + h), (575, 410))

    box(d, 1135, 410, 420, 135, "整改不合格\n退回处理")
    arrow(d, (1275, y + h), (1275, 410))
    elbow_arrow(d, [(1135, 478), (940, 478), (940, y + h)])
    save(img, "image12.png")


def fig7() -> None:
    img, d = new_canvas(850)
    names = ["摄像头", "检测线程", "告警管理", "数据库", "前端页面", "管理员"]
    xs = [180, 545, 910, 1275, 1640, 2005]
    box_w = 300
    for x, name in zip(xs, names):
        rect(d, x - box_w // 2, 85, box_w, 95, name)
        line(d, (x, 180), (x, 760), 3)
    msgs = [
        (0, 1, 255, "视频帧"),
        (1, 2, 345, "告警候选"),
        (2, 3, 435, "写入记录"),
        (2, 4, 525, "刷新状态"),
        (4, 5, 615, "页面提示"),
        (5, 2, 705, "处置结果"),
    ]
    for a, b, y, text in msgs:
        arrow(d, (xs[a], y), (xs[b], y), 4)
        d.text(((xs[a] + xs[b]) / 2 - tw(d, text, FONT_SMALL) / 2, y - 62), text, font=FONT_SMALL, fill=BLACK)
    save(img, "image7.png")


def fig14() -> None:
    img, d = new_canvas(940)
    headers = ["前端组件", "API组件", "核心服务", "数据/外部"]
    rows = [
        ["页面路由", "鉴权接口", "视频检测器", "MySQL"],
        ["视频预览", "设备接口", "多摄像头管理", "截图文件"],
        ["设备控制", "告警接口", "告警管理器", "模型权重"],
        ["图表渲染", "模型接口", "事件调度器", "SMTP通知"],
    ]
    xs = [120, 610, 1100, 1590]
    w = 370
    for x, h in zip(xs, headers):
        rect(d, x, 85, w, 95, h)
    y = 245
    for row in rows:
        for x, val in zip(xs, row):
            box(d, x, y, w, 90, val, FONT_SMALL)
        for x in [490, 980, 1470]:
            arrow(d, (x, y + 45), (x + 120, y + 45), 4)
        y += 145
    save(img, "image14.png")


def main() -> None:
    clean_text()
    generate_all()
    patch_docx()
    print(OUT_DOCX)


if __name__ == "__main__":
    main()
