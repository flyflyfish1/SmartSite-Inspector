from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


BASE = Path(r"D:\bishe")
OUT_DIR = BASE / "output" / "doc" / "thesis_assets"
OUT_DIR.mkdir(parents=True, exist_ok=True)

W, H = 1800, 1100
BG = "#ffffff"
LINE = "#2f5d95"
FILL = "#eaf2fb"
ACCENT = "#4d88cf"
TEXT = "#1f1f1f"
LIGHT = "#f7fbff"


def load_font(size: int, bold: bool = False):
    candidates = [
        r"C:\Windows\Fonts\msyhbd.ttc" if bold else r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simsun.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


FONT_TITLE = load_font(42, bold=True)
FONT_SUB = load_font(28, bold=True)
FONT_TEXT = load_font(24)
FONT_SMALL = load_font(20)


def canvas(title: str, subtitle: str = ""):
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((25, 25, W - 25, H - 25), radius=24, outline=LINE, width=4, fill=BG)
    draw.text((70, 55), title, font=FONT_TITLE, fill=LINE)
    if subtitle:
        draw.text((72, 120), subtitle, font=FONT_SMALL, fill="#5a6b7d")
    return img, draw


def box(draw, xy, text, fill=FILL, outline=LINE, radius=18, font=FONT_TEXT):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=3)
    x1, y1, x2, y2 = xy
    lines = text.split("\n")
    line_h = font.size + 8
    total_h = len(lines) * line_h
    y = (y1 + y2 - total_h) / 2
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        draw.text(((x1 + x2 - tw) / 2, y), line, font=font, fill=TEXT)
        y += line_h


def arrow(draw, p1, p2, color=ACCENT, width=6):
    draw.line([p1, p2], fill=color, width=width)
    x1, y1 = p1
    x2, y2 = p2
    if abs(x2 - x1) >= abs(y2 - y1):
        if x2 >= x1:
            pts = [(x2, y2), (x2 - 20, y2 - 10), (x2 - 20, y2 + 10)]
        else:
            pts = [(x2, y2), (x2 + 20, y2 - 10), (x2 + 20, y2 + 10)]
    else:
        if y2 >= y1:
            pts = [(x2, y2), (x2 - 10, y2 - 20), (x2 + 10, y2 - 20)]
        else:
            pts = [(x2, y2), (x2 - 10, y2 + 20), (x2 + 10, y2 + 20)]
    draw.polygon(pts, fill=color)


def dashed_box(draw, xy, text):
    x1, y1, x2, y2 = xy
    step = 18
    for x in range(x1, x2, step):
        draw.line([(x, y1), (min(x + 10, x2), y1)], fill=LINE, width=2)
        draw.line([(x, y2), (min(x + 10, x2), y2)], fill=LINE, width=2)
    for y in range(y1, y2, step):
        draw.line([(x1, y), (x1, min(y + 10, y2))], fill=LINE, width=2)
        draw.line([(x2, y), (x2, min(y + 10, y2))], fill=LINE, width=2)
    box(draw, xy, text, fill=LIGHT, outline=BG, radius=16, font=FONT_TEXT)
    draw.rounded_rectangle(xy, radius=16, outline=LINE, width=2)


def save(img: Image.Image, name: str):
    path = OUT_DIR / name
    img.save(path)
    print(path)


def fig_system_flow():
    img, draw = canvas("图3-2 系统业务流程图", "从视频输入到告警留痕的完整处理链路")
    boxes = [
        (90, 360, 310, 470, "视频流/\n离线文件"),
        (390, 360, 650, 470, "视频解码与\n帧预处理"),
        (730, 240, 1010, 350, "YOLOv8安全防护\n检测"),
        (730, 430, 1010, 540, "烟火双模式\n检测"),
        (1090, 240, 1370, 350, "ByteTrack跟踪\n时序确认"),
        (1090, 430, 1370, 540, "电子围栏判断\n风险等级融合"),
        (1450, 300, 1700, 410, "告警记录存储\n邮件推送"),
        (1450, 470, 1700, 580, "前端可视化\n历史查询"),
    ]
    for item in boxes:
        box(draw, item[:4], item[4])
    arrow(draw, (310, 415), (390, 415))
    arrow(draw, (650, 390), (730, 295))
    arrow(draw, (650, 440), (730, 485))
    arrow(draw, (1010, 295), (1090, 295))
    arrow(draw, (1010, 485), (1090, 485))
    arrow(draw, (1230, 350), (1230, 430))
    arrow(draw, (1370, 350), (1450, 355))
    arrow(draw, (1370, 485), (1450, 525))
    arrow(draw, (1575, 410), (1575, 470))
    save(img, "fig3_2_system_flow.png")


def fig_module_structure():
    img, draw = canvas("图3-3 功能模块结构图", "系统按展示层、服务层、算法层和支撑层进行分层设计")
    dashed_box(draw, (110, 180, 1690, 320), "展示层")
    box(draw, (180, 205, 430, 290), "实时监控页面")
    box(draw, (500, 205, 750, 290), "历史记录页面")
    box(draw, (820, 205, 1070, 290), "统计分析页面")
    box(draw, (1140, 205, 1390, 290), "参数配置页面")

    dashed_box(draw, (110, 370, 1690, 530), "服务层")
    box(draw, (180, 400, 430, 490), "登录鉴权接口")
    box(draw, (500, 400, 750, 490), "视频流接口")
    box(draw, (820, 400, 1070, 490), "检测与告警接口")
    box(draw, (1140, 400, 1390, 490), "离线检测接口")

    dashed_box(draw, (110, 580, 1690, 770), "算法层")
    box(draw, (160, 625, 420, 715), "YOLOv8安全防护模型")
    box(draw, (470, 625, 730, 715), "ByteTrack跟踪")
    box(draw, (780, 625, 1040, 715), "电子围栏判断")
    box(draw, (1090, 625, 1350, 715), "烟火双模式检测")
    box(draw, (1400, 625, 1640, 715), "时序平滑确认")

    dashed_box(draw, (110, 830, 1690, 980), "支撑层")
    box(draw, (240, 860, 520, 950), "MySQL告警记录")
    box(draw, (650, 860, 930, 950), "本地截图/输出文件")
    box(draw, (1060, 860, 1340, 950), "SMTP邮件通知")

    for x in [305, 625, 945, 1265]:
        arrow(draw, (x, 320), (x, 370))
    for x in [305, 625, 945, 1265]:
        arrow(draw, (x, 530), (x, 580))
    arrow(draw, (290, 770), (380, 830))
    arrow(draw, (930, 770), (790, 830))
    arrow(draw, (1500, 770), (1200, 830))
    save(img, "fig3_3_module_structure.png")


def fig_detection_pipeline():
    img, draw = canvas("图4-1 违规检测处理流程图", "安全帽/工服违规事件从单帧检测到稳定告警的判定流程")
    items = [
        ((120, 430, 360, 530), "输入视频帧"),
        ((430, 430, 690, 530), "YOLOv8检测\n类别/边界框/置信度"),
        ((760, 430, 1020, 530), "ByteTrack关联\n目标ID"),
        ((1090, 430, 1350, 530), "时序窗口投票\n连续帧确认"),
        ((1420, 430, 1680, 530), "生成违规事件\n截图与描述"),
    ]
    for xy, text in items:
        box(draw, xy, text)
    arrow(draw, (360, 480), (430, 480))
    arrow(draw, (690, 480), (760, 480))
    arrow(draw, (1020, 480), (1090, 480))
    arrow(draw, (1350, 480), (1420, 480))
    box(draw, (760, 220, 1020, 320), "电子围栏区域\n空间约束", fill="#fff4e8", outline="#c98d32")
    box(draw, (1090, 220, 1350, 320), "阈值判定\n置信度过滤", fill="#fff4e8", outline="#c98d32")
    arrow(draw, (890, 320), (890, 430), color="#c98d32")
    arrow(draw, (1220, 320), (1220, 430), color="#c98d32")
    save(img, "fig4_1_detection_pipeline.png")


def fig_alert_flow():
    img, draw = canvas("图4-2 告警联动时序图", "检测模块、数据库与前端页面之间的联动关系")
    lanes = [220, 560, 900, 1240, 1580]
    names = ["摄像头", "检测服务", "告警管理器", "MySQL/邮件", "前端页面"]
    for x, name in zip(lanes, names):
        box(draw, (x - 90, 120, x + 90, 200), name, fill="#eef6ff")
        draw.line([(x, 210), (x, 930)], fill="#7a8aa0", width=3)
    steps = [
        (1, 220, 560, "推送视频帧"),
        (2, 560, 900, "识别违规并组装事件"),
        (3, 900, 1240, "写入记录/触发邮件"),
        (4, 1240, 900, "返回存储结果"),
        (5, 900, 1580, "推送最新告警"),
        (6, 1580, 560, "请求历史与统计数据"),
        (7, 560, 1580, "返回叠框画面和状态"),
    ]
    y = 280
    for idx, x1, x2, text in steps:
        draw.line([(x1, y), (x2, y)], fill=ACCENT, width=5)
        arrow(draw, (x1, y), (x2, y))
        draw.text((min(x1, x2) + 20, y - 35), f"{idx}. {text}", font=FONT_SMALL, fill=TEXT)
        y += 90
    save(img, "fig4_2_alert_sequence.png")


def fig_deployment():
    img, draw = canvas("图4-3 系统部署示意图", "开发环境下的前后端、模型文件与数据库部署关系")
    box(draw, (120, 310, 420, 470), "浏览器客户端\nHTML/CSS/JavaScript")
    box(draw, (520, 240, 900, 540), "FastAPI 应用服务\n路由鉴权\n视频流接口\n离线检测接口\n统计查询接口")
    box(draw, (1020, 170, 1380, 330), "YOLOv8 权重文件\nbest.pt / fire_smoke.pt")
    box(draw, (1020, 390, 1380, 550), "OpenCV / ByteTrack\n电子围栏 / 时序平滑")
    box(draw, (1480, 210, 1700, 370), "MySQL\n告警记录库")
    box(draw, (1480, 430, 1700, 590), "SMTP 邮件服务")
    box(draw, (1020, 680, 1380, 850), "本地输出目录\n截图 / 检测结果视频")

    arrow(draw, (420, 390), (520, 390))
    arrow(draw, (900, 280), (1020, 250))
    arrow(draw, (900, 470), (1020, 470))
    arrow(draw, (1380, 290), (1480, 290))
    arrow(draw, (1380, 470), (1480, 510))
    arrow(draw, (710, 540), (1130, 680))
    save(img, "fig4_3_deployment.png")


def main():
    fig_system_flow()
    fig_module_structure()
    fig_detection_pipeline()
    fig_alert_flow()
    fig_deployment()


if __name__ == "__main__":
    main()
