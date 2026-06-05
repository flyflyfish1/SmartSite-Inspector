from __future__ import annotations

from pathlib import Path
from math import atan2, cos, sin, pi

from PIL import Image, ImageDraw, ImageFont


OUT_DIR = Path(r"D:\bishe\output\thesis_figures")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        r"C:\Windows\Fonts\simhei.ttf" if bold else r"C:\Windows\Fonts\simsun.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


F12 = font(24)
F13 = font(26)
F14 = font(28)
F16B = font(32, True)
F10 = font(20)


def text_size(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.ImageFont):
    box = draw.textbbox((0, 0), text, font=fnt)
    return box[2] - box[0], box[3] - box[1]


def draw_center_text(draw, box, text, fnt=F12, fill="black", line_gap=6):
    x1, y1, x2, y2 = box
    lines = text.split("\n")
    heights = [text_size(draw, line, fnt)[1] for line in lines]
    total_h = sum(heights) + line_gap * (len(lines) - 1)
    y = y1 + (y2 - y1 - total_h) / 2
    for line, h in zip(lines, heights):
        w, _ = text_size(draw, line, fnt)
        draw.text((x1 + (x2 - x1 - w) / 2, y), line, font=fnt, fill=fill)
        y += h + line_gap


def rounded_box(draw, box, text, fnt=F12, radius=10, width=3):
    draw.rounded_rectangle(box, radius=radius, outline="black", width=width, fill="white")
    draw_center_text(draw, box, text, fnt)


def rect_box(draw, box, text, fnt=F12, width=3):
    draw.rectangle(box, outline="black", width=width, fill="white")
    draw_center_text(draw, box, text, fnt)


def ellipse_box(draw, box, text, fnt=F12, width=3):
    draw.ellipse(box, outline="black", width=width, fill="white")
    draw_center_text(draw, box, text, fnt)


def arrow(draw, start, end, width=3):
    x1, y1 = start
    x2, y2 = end
    draw.line((x1, y1, x2, y2), fill="black", width=width)
    angle = atan2(y2 - y1, x2 - x1)
    size = 16
    p1 = (x2 - size * cos(angle - pi / 6), y2 - size * sin(angle - pi / 6))
    p2 = (x2 - size * cos(angle + pi / 6), y2 - size * sin(angle + pi / 6))
    draw.polygon([(x2, y2), p1, p2], fill="black")


def poly_arrow(draw, points, width=3):
    for p1, p2 in zip(points, points[1:]):
        draw.line((*p1, *p2), fill="black", width=width)
    x1, y1 = points[-2]
    x2, y2 = points[-1]
    angle = atan2(y2 - y1, x2 - x1)
    size = 16
    p1 = (x2 - size * cos(angle - pi / 6), y2 - size * sin(angle - pi / 6))
    p2 = (x2 - size * cos(angle + pi / 6), y2 - size * sin(angle + pi / 6))
    draw.polygon([(x2, y2), p1, p2], fill="black")


def actor(draw, cx, cy, label):
    draw.ellipse((cx - 18, cy - 70, cx + 18, cy - 34), outline="black", width=3)
    draw.line((cx, cy - 34, cx, cy + 25), fill="black", width=3)
    draw.line((cx - 42, cy - 8, cx + 42, cy - 8), fill="black", width=3)
    draw.line((cx, cy + 25, cx - 38, cy + 70), fill="black", width=3)
    draw.line((cx, cy + 25, cx + 38, cy + 70), fill="black", width=3)
    w, h = text_size(draw, label, F12)
    draw.text((cx - w / 2, cy + 82), label, font=F12, fill="black")


def canvas(w=1600, h=1000):
    return Image.new("RGB", (w, h), "white")


def save(img: Image.Image, name: str):
    path = OUT_DIR / name
    img.save(path, quality=95)
    print(path)


def fig_44_use_case():
    img = canvas(1600, 1000)
    d = ImageDraw.Draw(img)
    d.rectangle((350, 80, 1240, 900), outline="black", width=3)
    draw_center_text(d, (350, 88, 1240, 130), "车间安全智能监控系统", F16B)

    actors = [
        (150, 230, "安全管理员"),
        (150, 535, "系统管理员"),
        (150, 810, "现场责任人"),
        (1420, 315, "AI分析服务"),
        (1420, 690, "外部通知服务"),
    ]
    for x, y, label in actors:
        actor(d, x, y, label)

    use_cases = [
        (430, 170, 630, 240, "登录系统"),
        (730, 170, 980, 240, "查看实时监控"),
        (430, 310, 650, 380, "配置检测规则"),
        (745, 310, 980, 380, "处理告警事件"),
        (435, 450, 660, 520, "查看告警档案"),
        (745, 450, 1010, 520, "维护设备台账"),
        (430, 590, 670, 660, "生成AI报告"),
        (745, 590, 1010, 660, "执行系统自检"),
        (560, 735, 870, 805, "接收高危告警通知"),
    ]
    centers = {}
    for box in use_cases:
        x1, y1, x2, y2, label = box
        ellipse_box(d, (x1, y1, x2, y2), label)
        centers[label] = ((x1 + x2) // 2, (y1 + y2) // 2)

    lines = [
        ((215, 230), centers["登录系统"]),
        ((215, 230), centers["查看实时监控"]),
        ((215, 230), centers["处理告警事件"]),
        ((215, 230), centers["查看告警档案"]),
        ((215, 535), centers["配置检测规则"]),
        ((215, 535), centers["维护设备台账"]),
        ((215, 535), centers["执行系统自检"]),
        ((215, 810), centers["接收高危告警通知"]),
        ((1360, 315), centers["生成AI报告"]),
        ((1360, 690), centers["接收高危告警通知"]),
    ]
    for a, b in lines:
        d.line((*a, *b), fill="black", width=2)

    save(img, "fig4_4_system_use_case.png")


def fig_48_dfd():
    img = canvas(1700, 1050)
    d = ImageDraw.Draw(img)
    # External entities
    rect_box(d, (70, 155, 250, 245), "摄像头")
    rect_box(d, (70, 365, 250, 455), "离线文件")
    rect_box(d, (70, 705, 250, 795), "管理员")
    rect_box(d, (1420, 165, 1620, 255), "通知服务")
    rect_box(d, (1420, 660, 1620, 750), "AI分析服务")

    # Processes
    rounded_box(d, (390, 150, 620, 250), "视频采集\n与预处理")
    rounded_box(d, (740, 150, 990, 250), "目标检测\n与跟踪")
    rounded_box(d, (1080, 150, 1280, 250), "规则判断")
    rounded_box(d, (1080, 425, 1280, 525), "告警事件\n管理")
    rounded_box(d, (390, 690, 620, 790), "规则配置")
    rounded_box(d, (1110, 660, 1330, 760), "统计分析\n与报告")

    # Data stores
    rect_box(d, (390, 875, 620, 945), "规则库")
    rect_box(d, (900, 875, 1150, 945), "告警库 / 事件库")
    rect_box(d, (1280, 875, 1500, 945), "截图文件库")

    # Main flow
    arrow(d, (250, 200), (390, 200))
    poly_arrow(d, [(250, 410), (320, 410), (320, 230), (390, 230)])
    arrow(d, (620, 200), (740, 200))
    arrow(d, (990, 200), (1080, 200))
    arrow(d, (1180, 250), (1180, 425))
    arrow(d, (1280, 470), (1420, 210))
    arrow(d, (1180, 525), (1025, 875))
    arrow(d, (1230, 525), (1390, 875))
    arrow(d, (250, 750), (390, 740))
    arrow(d, (505, 790), (505, 875))
    poly_arrow(d, [(620, 910), (760, 910), (760, 275), (1080, 225)])
    arrow(d, (1150, 910), (1110, 710))
    arrow(d, (1330, 710), (1420, 705))
    arrow(d, (1025, 875), (1110, 735))

    labels = [
        (285, 165, "视频帧"),
        (270, 365, "历史素材"),
        (645, 165, "预处理帧"),
        (1015, 165, "检测结果"),
        (1195, 330, "告警候选"),
        (1310, 235, "高危通知"),
        (650, 880, "规则参数"),
        (1260, 820, "截图证据"),
        (1050, 650, "处置数据"),
    ]
    for x, y, text in labels:
        d.text((x, y), text, font=F10, fill="black")

    save(img, "fig4_8_data_flow.png")


def fig_410_sequence():
    img = canvas(1900, 1100)
    d = ImageDraw.Draw(img)
    objects = ["摄像头", "检测线程", "规则引擎", "告警管理", "数据库", "前端页面", "管理员", "通知服务"]
    xs = [120, 350, 590, 830, 1060, 1290, 1520, 1760]
    for x, name in zip(xs, objects):
        rect_box(d, (x - 80, 70, x + 80, 125), name, F12)
        d.line((x, 125, x, 1010), fill="black", width=2)

    steps = [
        (120, 350, 190, "1 视频帧"),
        (350, 590, 280, "2 检测结果"),
        (590, 830, 370, "3 告警候选"),
        (830, 1060, 460, "4 写入告警记录"),
        (1060, 830, 550, "5 返回事件编号"),
        (830, 1290, 640, "6 推送页面刷新"),
        (1290, 1520, 730, "7 展示待处理事件"),
        (1520, 1290, 820, "8 提交处理意见"),
        (830, 1760, 910, "9 高危事件通知"),
    ]
    for x1, x2, y, label in steps:
        arrow(d, (x1, y), (x2, y), 3)
        d.text(((x1 + x2) / 2 - 70, y - 34), label, font=F10, fill="black")

    # Activation bars
    for x, y1, y2 in [(350, 185, 315), (590, 275, 420), (830, 365, 930), (1060, 455, 575), (1290, 635, 835), (1520, 725, 845)]:
        d.rectangle((x - 8, y1, x + 8, y2), outline="black", fill="white", width=2)

    save(img, "fig4_10_alert_sequence.png")


def table_entity(draw, x, y, w, title, fields):
    row_h = 42
    h = row_h * (len(fields) + 1)
    draw.rectangle((x, y, x + w, y + h), outline="black", width=3, fill="white")
    draw.line((x, y + row_h, x + w, y + row_h), fill="black", width=3)
    draw_center_text(draw, (x, y, x + w, y + row_h), title, F12)
    for i, f in enumerate(fields):
        yy = y + row_h * (i + 1)
        if i > 0:
            draw.line((x, yy, x + w, yy), fill="black", width=1)
        draw_center_text(draw, (x, yy, x + w, yy + row_h), f, F10)
    return (x, y, x + w, y + h)


def fig_411_er():
    img = canvas(1800, 1080)
    d = ImageDraw.Draw(img)
    boxes = {}
    boxes["devices"] = table_entity(d, 70, 80, 250, "devices", ["id", "name", "source", "area", "status"])
    boxes["rules"] = table_entity(d, 70, 430, 250, "detection_rules", ["id", "device_id", "type", "level", "enabled"])
    boxes["alerts"] = table_entity(d, 500, 180, 260, "alerts", ["id", "device_id", "rule_id", "snapshot", "created_at"])
    boxes["cases"] = table_entity(d, 930, 180, 270, "incident_cases", ["id", "alert_id", "status", "owner", "review_state"])
    boxes["rect"] = table_entity(d, 1370, 80, 260, "rectifications", ["id", "case_id", "action", "result"])
    boxes["reviews"] = table_entity(d, 1370, 430, 260, "verification_reviews", ["id", "case_id", "reviewer", "closed_at"])
    boxes["models"] = table_entity(d, 500, 680, 260, "model_versions", ["id", "name", "weight_path", "status"])
    boxes["logs"] = table_entity(d, 930, 680, 270, "audit_logs", ["id", "model_id", "operator", "operation"])

    def mid_right(b): return (b[2], (b[1] + b[3]) // 2)
    def mid_left(b): return (b[0], (b[1] + b[3]) // 2)
    def mid_bottom(b): return ((b[0] + b[2]) // 2, b[3])
    def mid_top(b): return ((b[0] + b[2]) // 2, b[1])

    rels = [
        ("devices", "alerts", "1", "N", mid_right, mid_left),
        ("rules", "alerts", "1", "N", mid_right, mid_left),
        ("alerts", "cases", "1", "1", mid_right, mid_left),
        ("cases", "rect", "1", "N", mid_right, mid_left),
        ("cases", "reviews", "1", "N", mid_right, mid_left),
        ("models", "logs", "1", "N", mid_right, mid_left),
    ]
    for a, b, la, lb, fa, fb in rels:
        p1, p2 = fa(boxes[a]), fb(boxes[b])
        d.line((*p1, *p2), fill="black", width=3)
        d.text((p1[0] + 12, p1[1] - 32), la, font=F10, fill="black")
        d.text((p2[0] - 35, p2[1] - 32), lb, font=F10, fill="black")

    save(img, "fig4_11_database_er.png")


def fig_412_deployment():
    img = canvas(1900, 900)
    d = ImageDraw.Draw(img)
    boxes = [
        (70, 280, 320, 430, "浏览器端\nHTML/CSS/JS\nECharts"),
        (450, 280, 730, 430, "应用服务\nFastAPI\n鉴权/接口/任务调度"),
        (860, 280, 1140, 430, "算法环境\nYOLOv8\nByteTrack/OpenCV"),
        (1270, 280, 1530, 430, "数据存储\nMySQL\n截图/模型权重"),
        (1650, 280, 1825, 430, "外部服务\n邮件\n企业微信"),
    ]
    for box in boxes:
        rounded_box(d, box[:4], box[4], F12)
    for i in range(len(boxes) - 1):
        arrow(d, (boxes[i][2], 355), (boxes[i + 1][0], 355))
    labels = [
        (320, 310, "REST/MJPEG"),
        (700, 310, "检测任务"),
        (1085, 310, "结构化结果"),
        (1445, 310, "高危通知"),
    ]
    for x, y, label in labels:
        d.text((x, y), label, font=F10, fill="black")
    rect_box(d, (520, 620, 1350, 720), "运行环境：Windows / Python / PyTorch / Ultralytics / OpenCV")
    d.line((1000, 430, 1000, 620), fill="black", width=2)
    save(img, "fig4_12_deployment.png")


if __name__ == "__main__":
    fig_44_use_case()
    fig_48_dfd()
    fig_410_sequence()
    fig_411_er()
    fig_412_deployment()
