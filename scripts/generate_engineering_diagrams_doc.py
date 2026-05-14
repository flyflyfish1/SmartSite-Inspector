from __future__ import annotations

import math
import shutil
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from docx.text.paragraph import Paragraph
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from PIL import Image, ImageDraw, ImageFont


BASE = Path(r"D:\bishe")
SRC = BASE / "output" / "doc" / "thesis_final" / "thesis_final_printable_yangpengfei.docx"
OUT_DIR = BASE / "output" / "doc" / "thesis_final"
DIAGRAM_DIR = OUT_DIR / "engineering_diagrams"
OUT_DOCX = OUT_DIR / "毕业论文-最终打印版-杨鹏飞-含软件工程图.docx"
OUT_ASCII = OUT_DIR / "thesis_final_printable_yangpengfei_engineering_diagrams.docx"

FONT_REG = r"C:\Windows\Fonts\simsun.ttc"
FONT_BOLD = FONT_REG
MIN_DIAGRAM_FONT_SIZE = 60
MIN_FIT_FONT_SIZE = 42

DOCX_MEDIA_REPLACEMENTS = {
    "image1.png": "02_architecture.png",
    "image2.png": "04_business_flow.png",
    "image3.png": "03_module_structure.png",
    "image4.png": "06_detection_pipeline.png",
    "image5.png": "07_alert_sequence.png",
    "image6.png": "09_deployment.png",
}

DOCX_MEDIA_TITLE_STRIP = {"image7.png", "image8.png"}

SECTION_ENRICHMENTS = {
    "1.1": [
        "从车间安全管理的实际需求看，传统人工巡检通常依赖管理人员定时查看现场或事后调取监控录像，存在实时性弱、覆盖范围有限、问题追溯成本高等不足。尤其在人员流动频繁、作业区域复杂、危险源分布不均的场景下，单纯依靠人工经验很难长期保持稳定的监督效果。",
        "因此，本文将研究背景落实到“视觉识别+规则约束+事件闭环”的综合应用场景中。系统不仅关注安全帽、工服、烟火等目标是否被识别出来，也关注识别结果如何转化为可查询、可处置、可复盘的业务数据，从而使课题具有更明确的工程落点。",
    ],
    "1.2": [
        "在理论层面，课题把目标检测、小目标增强、时序跟踪、电子围栏和告警策略结合起来，体现了计算机视觉算法在安全生产场景中的综合应用价值。相比只展示单帧识别结果的系统，本研究更强调识别结果在连续视频流中的稳定性和可解释性。",
        "在应用层面，系统能够为车间管理者提供实时监控、违规记录、风险统计和整改复查依据。通过将算法输出沉淀为结构化事件，管理人员可以从“发现问题”进一步过渡到“分析问题”和“改进管理”，这也是系统实用性的主要体现。",
    ],
    "1.3": [
        "国内外相关研究已经在通用目标检测、工业缺陷识别、烟火检测和人员安全行为分析等方向形成较多成果，但不少研究仍停留在模型精度对比或离线数据集验证阶段。对于毕业设计而言，仅有模型训练结果还不足以说明系统的完整工作量。",
        "本文在吸收现有视觉检测方法的基础上，更重视工程系统的落地链路，包括摄像头接入、检测任务调度、告警去抖、事件入库、模型版本管理和结果可视化。这样的设计可以弥补单一算法实验在业务闭环方面的不足，使研究内容更接近真实软件工程项目。",
    ],
    "1.4": [
        "论文结构按照“问题提出、技术基础、系统设计、模块实现、实验测试、总结展望”的顺序展开。前两章主要说明研究背景和关键技术，为后续系统设计提供依据；第三章从需求、架构、流程、数据库和软件工程建模等角度说明系统整体方案。",
        "第四章重点描述各核心模块的实现方式，第五章围绕模型训练结果和系统功能测试展开验证，第六章总结课题完成情况并提出后续改进方向。这样的安排能够让读者先理解系统为什么要做，再理解系统如何设计、如何实现以及如何验证。",
    ],
    "2.1": [
        "YOLOv8属于单阶段目标检测算法，具有推理速度快、部署流程相对简洁的特点，适合用于实时视频监控场景。系统选择该算法作为基础检测框架，主要考虑到其在准确率和运行效率之间具有较好的平衡。",
        "在本课题中，YOLOv8不仅用于识别安全帽、工服等人员防护目标，也承担烟火类危险目标的检测任务。通过统一检测框架，系统可以减少模型调用和结果解析的复杂度，便于后续扩展更多安全生产相关类别。",
    ],
    "2.2": [
        "CBAM注意力机制能够从通道和空间两个维度增强关键特征表达，使模型在复杂背景中更关注与目标相关的区域。对于安全帽、小面积火焰、远距离人员等目标，这种特征增强有助于改善漏检问题。",
        "P2小目标检测头则用于提升浅层细节特征的利用率，适合处理车间监控画面中目标尺寸较小、遮挡较多的情况。将注意力机制与小目标检测结构结合，可以从特征表达和检测尺度两个层面提高模型适配能力。",
    ],
    "2.3": [
        "ByteTrack通过关联高置信度和低置信度检测框来维持目标轨迹，在多人移动、短时遮挡和目标重现等场景下具有较好的稳定性。对于实时安全监控系统而言，跟踪结果能够减少单帧误检带来的频繁告警。",
        "时序平滑技术进一步对连续帧检测结果进行确认，避免系统因为偶然一帧识别异常就立即产生告警。本文将检测、跟踪和时序确认组合使用，使告警触发更符合实际管理需求，也提升了系统展示时的可信度。",
    ],
    "2.4": [
        "FastAPI具有接口定义清晰、异步能力较好、自动生成接口文档等特点，适合构建前后端分离的系统服务层。系统通过后端接口统一管理视频流、检测任务、告警记录、模型配置和用户操作。",
        "前后端交互不仅承担页面数据展示，还承担任务控制和状态反馈功能。例如摄像头启停、离线文件检测、告警处置、AI分析报告生成等操作都需要通过接口完成，这使系统具备较完整的软件应用形态。",
    ],
    "2.5": [
        "MySQL用于保存用户、摄像头、告警事件、模型版本、处置记录和审计日志等结构化数据，保证系统运行过程可以被追溯。相比只在内存中展示检测结果，数据库持久化能够显著增强系统的可用性和论文可讲性。",
        "邮件通知技术用于将高风险事件及时推送给相关人员，弥补管理者无法一直盯看监控页面的问题。通过把通知机制和告警等级、区域规则、事件状态结合，系统能够从被动展示扩展为主动提醒。",
    ],
    "3.1": [
        "从业务参与者角度看，系统主要服务于安全管理人员、系统管理员和现场班组。安全管理人员关注实时监控和违规处置，系统管理员关注设备、模型和用户权限维护，现场班组则需要根据告警结果进行整改和反馈。",
        "从业务闭环角度看，系统流程可概括为视频接入、目标检测、规则判断、告警生成、事件处置、整改复查和统计分析。各环节既相互独立又通过数据记录连接起来，使系统不只是一个识别程序，而是一个围绕安全管理构建的软件平台。",
    ],
    "3.2": [
        "功能模块划分时需要兼顾用户操作习惯和系统内部职责边界。前端侧以监控、告警、设备、模型、统计等页面组织功能，后端侧以接口服务、检测服务、任务调度、数据访问和通知服务支撑业务。",
        "这种划分有利于后续维护和扩展。例如新增一种违规类型时，通常只需要扩展模型类别、规则判断和告警展示，而不必重写整个系统；新增摄像头接入时，也可以通过设备配置和任务实例完成扩展。",
    ],
    "3.3": [
        "系统总体架构采用分层思想，将前端展示、业务服务、视觉算法、数据持久化和外部通知解耦。每一层只关注自身职责，通过接口或数据结构与相邻层交互，从而降低模块之间的耦合度。",
        "这种架构对于答辩讲解也更清晰：前端说明用户如何使用系统，后端说明业务如何流转，算法层说明识别能力来源，数据层说明事件如何沉淀，通知层说明高风险事件如何触达人员。各层共同体现系统的工程完整性。",
    ],
    "3.4": [
        "数据流程设计需要说明视频帧、检测框、规则结果、告警事件和处置记录之间的转换关系。原始视频数据经过抽帧和模型推理后形成检测结果，再结合电子围栏、时间阈值和告警等级生成业务事件。",
        "当事件进入数据库后，系统可以围绕事件继续完成查询、统计、复核和报告生成。这样一来，数据不再停留在一次性识别结果，而是贯穿系统运行全过程，为安全管理提供持续性的记录支撑。",
    ],
    "3.5": [
        "数据库设计围绕业务实体展开，核心表之间需要体现用户、摄像头、模型、告警、处置和审计的关联关系。通过主外键或逻辑关联，系统能够查询某个摄像头产生的历史告警，也能够追踪某个事件由谁处理、何时处理以及处理结果。",
        "在字段设计上，除基本信息外还需要保留状态、时间、等级、来源和备注等管理属性。这样既能满足页面展示，也能支持后续统计分析、风险热力计算和责任追溯，为系统扩展留下空间。",
    ],
    "4.1": [
        "实时监控模块是系统与现场环境连接最紧密的部分，需要同时考虑视频流读取、帧率控制、异常重连和页面预览效果。为了避免单路视频异常影响整体运行，摄像头任务应当具备独立状态和错误反馈。",
        "视频处理过程中，系统需要在实时性和计算成本之间取得平衡。通过抽帧、异步处理和结果缓存，可以减少重复推理压力，同时保证前端看到的画面和告警状态保持较高同步性。",
    ],
    "4.2": [
        "安全帽和工服违规检测并不是简单判断目标是否出现，还需要结合人员区域、置信度阈值和连续帧确认。这样可以减少由于遮挡、背光、姿态变化导致的偶发误判，使告警结果更适合实际管理。",
        "时序确认机制能够把模型输出转化为更稳定的业务事件。例如连续若干帧均满足违规条件时才触发告警，告警解除也需要满足一定稳定条件，这种策略体现了算法结果向工程规则转化的过程。",
    ],
    "4.3": [
        "电子围栏模块允许管理人员在监控画面上划定重点区域，并将检测目标的位置与区域规则进行匹配。通过区域化管理，系统可以区分普通监控区域和危险作业区域，使告警触发更加精细。",
        "围栏数据需要保存为可复用的结构化配置，包括摄像头编号、区域坐标、规则类型和启用状态。这样系统重启后仍能恢复原有区域规则，也方便不同摄像头采用不同的安全策略。",
    ],
    "4.4": [
        "烟火检测模块面向高风险异常事件，要求系统在准确识别的同时尽量缩短响应时间。由于烟雾和火焰在图像中容易受光照、反光、背景纹理影响，模型结果需要结合阈值和持续时间进行判断。",
        "在工程实现上，烟火告警可以设置更高的优先级，并与邮件推送、页面提示和事件记录联动。这样能够突出危险事件的紧急性，也使系统从普通监控工具提升为主动安全预警工具。",
    ],
    "4.5": [
        "告警管理模块负责把检测结果转化为可处理的业务记录，包括告警时间、摄像头来源、违规类型、截图证据、处理状态和备注信息。该模块是算法层与管理层之间的重要连接点。",
        "邮件推送模块则承担高风险事件的外部通知职责。为了避免重复推送，系统需要结合告警状态和时间窗口进行控制，使通知既能及时到达，又不会因为连续帧检测而造成信息轰炸。",
    ],
    "4.6": [
        "离线检测功能便于对历史视频或测试图片进行验证，适合在没有实时摄像头环境时展示系统能力。该模块可以帮助答辩时说明模型并不只依赖实时流，也能够对已有素材进行复盘分析。",
        "模型切换功能体现了系统的可维护性。通过保存模型版本、启用状态和适用场景，管理人员可以在不同检测任务之间切换模型，也可以在模型效果不稳定时快速回退到旧版本。",
    ],
    "5.1": [
        "实验环境需要同时说明硬件条件、软件框架和数据来源，因为这些因素都会影响模型训练速度、推理性能和实验结果。明确实验条件有助于读者判断结果的可复现性和适用范围。",
        "数据来源方面，除了公开数据集或自建样本外，还应说明数据清洗、类别划分和标注规范。对于安全生产类任务，样本质量往往比样本数量更影响最终效果，因此论文需要强调数据准备过程。",
    ],
    "5.2": [
        "训练参数设置直接影响模型收敛速度和检测精度，常见参数包括输入尺寸、批量大小、学习率、训练轮次和数据增强策略。参数选择需要结合硬件显存、数据规模和目标尺寸综合确定。",
        "为了保证实验结果具有说明力，训练过程应关注损失曲线、精度指标和验证集表现是否稳定。如果出现过拟合或小目标漏检现象，可以通过调整增强策略、检测头结构或置信度阈值进行优化。",
    ],
    "5.3": [
        "安全防护检测模型的评价不能只看总体精度，还需要分别关注安全帽、工服、人员等类别的识别效果。不同类别在样本数量、目标大小和外观差异上存在差别，单一平均指标可能掩盖具体问题。",
        "在系统应用中，漏检往往比少量误检更需要重视，因为漏检会导致风险没有被发现。因此结果分析应结合召回率、置信度分布和实际测试画面进行说明，从工程角度解释模型是否满足监控需求。",
    ],
    "5.4": [
        "烟火检测模型的难点在于目标形态变化大、背景干扰多，并且小面积火焰或淡烟容易与光照、反光、粉尘混淆。实验分析时需要分别讨论火焰和烟雾类别的表现，而不是只给出整体结果。",
        "对于高风险场景，系统可以通过降低阈值、增加时序确认或引入人工复核来平衡漏检和误检。论文中说明这种策略，能够体现系统没有盲目依赖模型单帧输出，而是通过工程规则提升实际可用性。",
    ],
    "5.5": [
        "系统功能测试应覆盖登录鉴权、实时监控、摄像头管理、离线检测、告警查询、事件处置、邮件通知和统计分析等核心流程。测试重点不是单个按钮能否点击，而是完整业务链路是否能够闭环运行。",
        "测试结果可以从功能正确性、异常处理和用户操作流畅性三个角度描述。例如摄像头断开时是否提示，告警重复触发时是否去重，事件处置后状态是否同步更新，这些都能体现系统工程质量。",
    ],
    "5.6": [
        "当前系统仍存在一些可以继续提升的方面，例如复杂光照下模型鲁棒性、多摄像头并发推理性能、移动端消息确认以及更细粒度的权限管理。这些问题并不否定系统价值，而是说明系统还有进一步工程化的空间。",
        "后续改进可以从数据集扩充、模型轻量化、推理服务队列化和运维监控完善等方向展开。通过在论文中明确不足与改进路径，可以使课题总结更加客观，也为答辩问答预留合理解释。",
    ],
    "6.1": [
        "本文围绕车间安全智能监控需求，完成了从视觉检测模型到Web管理系统的整体设计与实现。系统能够对安全帽、工服、烟火等目标进行识别，并将识别结果转化为告警事件和管理记录。",
        "从软件工程角度看，课题完成了需求分析、架构设计、数据库设计、核心模块实现、实验测试和工程图建模等工作。相比单一模型训练项目，本文系统更强调业务闭环和可维护性，具有较完整的毕业设计工作量。",
    ],
    "6.2": [
        "未来可以继续提升模型在复杂环境中的泛化能力，例如引入更多真实车间样本、优化小目标检测结构、增加半监督标注流程等。随着数据积累，系统可以逐步形成更适合本地场景的安全识别模型。",
        "在系统层面，可以进一步扩展多摄像头统一调度、移动端消息确认、角色权限细化和风险趋势预测等功能。通过持续完善算法能力和业务流程，系统有望从毕业设计原型发展为更接近企业应用的安全管理平台。",
    ],
}


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_REG, size)


def wrap(draw, text, fnt, width):
    lines = []
    buf = ""
    for ch in text:
        test = buf + ch
        if draw.textbbox((0, 0), test, font=fnt)[2] <= width:
            buf = test
        else:
            if buf:
                lines.append(buf)
            buf = ch
    if buf:
        lines.append(buf)
    return lines


def centered(draw, box, text, size=32, bold=False, line_gap=8):
    x1, y1, x2, y2 = box
    fit_size = max(size, MIN_DIAGRAM_FONT_SIZE)
    max_w = x2 - x1 - 28
    max_h = y2 - y1 - 18
    while fit_size >= MIN_FIT_FONT_SIZE:
        fnt = font(fit_size, False)
        lines = []
        for part in str(text).split("\n"):
            lines.extend(wrap(draw, part, fnt, max_w))
        heights = [draw.textbbox((0, 0), line, font=fnt)[3] for line in lines]
        total_h = sum(heights) + line_gap * max(0, len(lines) - 1)
        if total_h <= max_h:
            break
        fit_size -= 2
    y = y1 + (y2 - y1 - total_h) / 2
    for line, h in zip(lines, heights):
        w = draw.textbbox((0, 0), line, font=fnt)[2]
        draw.text((x1 + (x2 - x1 - w) / 2, y), line, fill="black", font=fnt)
        y += h + line_gap


def box(draw, xy, text, size=30, bold=False, radius=0):
    draw.rounded_rectangle(xy, radius=radius, outline="black", width=3, fill="white")
    centered(draw, xy, text, size=size, bold=bold)


def ellipse(draw, xy, text, size=28):
    draw.ellipse(xy, outline="black", width=3, fill="white")
    centered(draw, xy, text, size=size)


def arrow(draw, start, end, width=3):
    draw.line([start, end], fill="black", width=width)
    arrow_head(draw, start, end, width)


def arrow_head(draw, start, end, width=3):
    angle = math.atan2(end[1] - start[1], end[0] - start[0])
    length = 18
    spread = math.pi / 7
    p1 = (end[0] - length * math.cos(angle - spread), end[1] - length * math.sin(angle - spread))
    p2 = (end[0] - length * math.cos(angle + spread), end[1] - length * math.sin(angle + spread))
    draw.polygon([end, p1, p2], fill="black")


def polyline_arrow(draw, points, width=3):
    for start, end in zip(points, points[1:]):
        draw.line([start, end], fill="black", width=width)
    arrow_head(draw, points[-2], points[-1], width)


def actor(draw, cx, cy, label):
    draw.ellipse((cx - 28, cy - 95, cx + 28, cy - 39), outline="black", width=3)
    draw.line((cx, cy - 39, cx, cy + 45), fill="black", width=3)
    draw.line((cx - 55, cy - 10, cx + 55, cy - 10), fill="black", width=3)
    draw.line((cx, cy + 45, cx - 45, cy + 105), fill="black", width=3)
    draw.line((cx, cy + 45, cx + 45, cy + 105), fill="black", width=3)
    centered(draw, (cx - 90, cy + 112, cx + 90, cy + 170), label, 28)


def canvas():
    return Image.new("RGB", (2200, 1350), "white")


def save(img, name):
    path = DIAGRAM_DIR / f"{name}.png"
    bw = img.convert("L").point(lambda p: 255 if p > 180 else 0, mode="1").convert("RGB")
    bw.save(path, "PNG")
    return path


def image_to_black_white_png_bytes(data: bytes) -> bytes:
    with Image.open(BytesIO(data)) as img:
        bw = img.convert("L").point(lambda p: 255 if p > 180 else 0, mode="1").convert("RGB")
        out = BytesIO()
        bw.save(out, "PNG")
        return out.getvalue()


def strip_chart_titles_and_to_black_white(data: bytes) -> bytes:
    with Image.open(BytesIO(data)) as img:
        clean = img.convert("RGB")
        draw = ImageDraw.Draw(clean)
        width, height = clean.size
        for y1, y2 in ((0, int(height * 0.06)), (int(height * 0.48), int(height * 0.545))):
            draw.rectangle((0, y1, width, y2), fill="white")
        out = BytesIO()
        bw = clean.convert("L").point(lambda p: 255 if p > 180 else 0, mode="1").convert("RGB")
        bw.save(out, "PNG")
        return out.getvalue()


def use_case():
    img = canvas()
    d = ImageDraw.Draw(img)
    d.rectangle((430, 100, 1770, 1220), outline="black", width=3)
    actor(d, 210, 320, "安全管理员")
    actor(d, 210, 850, "系统管理员")
    actor(d, 1990, 330, "车间班组")
    actor(d, 1990, 850, "外部通知服务")
    cases = [
        (580, 170, 950, 290, "登录鉴权"),
        (1070, 170, 1500, 290, "查看实时监控"),
        (580, 360, 950, 480, "绘制电子围栏"),
        (1070, 360, 1500, 480, "启动多路摄像头"),
        (580, 550, 950, 670, "查看告警档案"),
        (1070, 550, 1500, 670, "事件处置与复查"),
        (580, 740, 950, 860, "生成AI分析报告"),
        (1070, 740, 1500, 860, "模型版本治理"),
        (580, 930, 950, 1050, "离线文件检测"),
        (1070, 930, 1500, 1050, "维护审计与追踪"),
    ]
    for item in cases:
        ellipse(d, item[:4], item[4], 27)
    for x, y in [(580, 230), (580, 420), (580, 610), (580, 800), (580, 990)]:
        d.line((300, 430 if y < 700 else 960, x, y), fill="black", width=2)
    for x, y in [(1500, 420), (1500, 800), (1500, 990)]:
        d.line((1900, 960, x, y), fill="black", width=2)
    for x, y in [(1500, 610), (1500, 800)]:
        d.line((1900, 430, x, y), fill="black", width=2)
    d.line((1870, 960, 1500, 610), fill="black", width=2)
    return save(img, "01_use_case")


def architecture():
    img = canvas()
    d = ImageDraw.Draw(img)
    layers = [
        (170, 110, 2030, 275, "前端展示层", ["登录控制台", "实时监控", "设备中心", "事件处置", "AI分析"]),
        (170, 335, 2030, 500, "业务服务层", ["FastAPI路由", "Token鉴权", "设备运行控制", "规则引擎", "维护审计"]),
        (170, 560, 2030, 725, "视觉算法层", ["YOLOv8检测", "ByteTrack跟踪", "时序平滑", "烟火检测", "电子围栏"]),
        (170, 785, 2030, 950, "安全运营层", ["告警聚合", "事件工单", "整改复查", "巡检任务", "应急预案"]),
        (170, 1010, 2030, 1175, "数据与外部服务层", ["MySQL", "模型权重", "截图文件", "邮件通知", "企业微信"]),
    ]
    for x1, y1, x2, y2, title, items in layers:
        d.rectangle((x1, y1, x2, y2), outline="black", width=3)
        box(d, (x1 + 30, y1 + 35, x1 + 260, y2 - 35), title, 30, True)
        gap = 30
        w = (x2 - x1 - 330 - gap * 4) // 5
        sx = x1 + 300
        for i, item in enumerate(items):
            box(d, (sx + i * (w + gap), y1 + 42, sx + i * (w + gap) + w, y2 - 42), item, 26)
    for y in [305, 530, 755, 980]:
        arrow(d, (1100, y - 25), (1100, y + 25))
    return save(img, "02_architecture")


def module_structure():
    img = canvas()
    d = ImageDraw.Draw(img)
    box(d, (820, 70, 1380, 170), "车间安全智能监管系统", 32, True)
    modules = [
        ("用户与权限", ["登录鉴权", "Token校验", "系统设置"]),
        ("视频接入", ["单路预览", "多摄像头启动", "运行态监测"]),
        ("视觉识别", ["安全帽识别", "工服识别", "烟火识别"]),
        ("规则判定", ["电子围栏", "时序平滑", "复合规则"]),
        ("安全运营", ["告警事件", "整改复查", "培训卡"]),
        ("模型治理", ["误报反馈", "回训批次", "发布回滚"]),
    ]
    xs = [120, 460, 800, 1140, 1480, 1820]
    for x, (m, subs) in zip(xs, modules):
        arrow(d, (1100, 170), (x + 120, 310))
        box(d, (x, 310, x + 240, 400), m, 27, True)
        y = 460
        for sub in subs:
            box(d, (x - 20, y, x + 260, y + 78), sub, 25)
            arrow(d, (x + 120, y - 60), (x + 120, y))
            y += 110
    return save(img, "03_module_structure")


def business_flow():
    img = canvas()
    d = ImageDraw.Draw(img)
    steps = ["视频源", "帧解码", "目标检测", "跟踪关联", "时序确认", "规则联动", "告警入库", "事件工单", "整改复查", "统计分析"]
    x, y = 80, 230
    for i, step in enumerate(steps):
        box(d, (x, y, x + 175, y + 95), step, 25)
        if i < len(steps) - 1:
            arrow(d, (x + 175, y + 48), (x + 225, y + 48))
        x += 215
    branches = [
        (520, 500, "电子围栏\n区域约束"),
        (735, 500, "风险评分\n等级升级"),
        (950, 500, "复合事件\n火烟联动"),
        (1165, 500, "处置建议\n应急预案"),
        (1380, 500, "责任追踪\n班组评分"),
    ]
    for bx, by, text in branches:
        box(d, (bx, by, bx + 180, by + 120), text, 24)
        arrow(d, (bx + 90, by), (bx + 90, 330))
    bottom = ["人工复核", "误报反馈", "样本采集", "模型回训", "发布审批", "灰度回滚"]
    x = 470
    for i, step in enumerate(bottom):
        box(d, (x, 900, x + 185, 1000), step, 25)
        if i < len(bottom) - 1:
            arrow(d, (x + 185, 950), (x + 235, 950))
        x += 235
    arrow(d, (1170, 325), (1170, 900))
    return save(img, "04_business_flow")


def data_flow():
    img = canvas()
    d = ImageDraw.Draw(img)
    box(d, (80, 160, 310, 280), "摄像头/视频文件", 26)
    box(d, (80, 620, 310, 740), "管理员", 26)
    processes = [
        (520, 130, 820, 280, "P1\n视频采集与预处理"),
        (980, 130, 1280, 280, "P2\n视觉检测与跟踪"),
        (1440, 130, 1740, 280, "P3\n规则判定与风险升级"),
        (980, 600, 1280, 750, "P4\n事件处置与复核"),
        (1440, 600, 1740, 750, "P5\n模型反馈与治理"),
    ]
    for p in processes:
        ellipse(d, p[:4], p[4], 25)
    stores = [
        (520, 930, 820, 1040, "D1 告警与事件库"),
        (980, 930, 1280, 1040, "D2 设备规则库"),
        (1440, 930, 1740, 1040, "D3 模型与样本库"),
    ]
    for s in stores:
        box(d, s[:4], s[4], 25)
    arrow(d, (310, 220), (520, 205))
    arrow(d, (820, 205), (980, 205))
    arrow(d, (1280, 205), (1440, 205))
    arrow(d, (1590, 280), (1130, 600))
    arrow(d, (310, 680), (980, 675))
    arrow(d, (1280, 675), (1440, 675))
    arrow(d, (1130, 750), (670, 930))
    arrow(d, (1590, 750), (1590, 930))
    arrow(d, (1130, 930), (1130, 750))
    return save(img, "05_data_flow")


def detection_pipeline():
    img = canvas()
    d = ImageDraw.Draw(img)
    top = ["视频帧", "尺寸适配", "YOLOv8推理", "ByteTrack", "轨迹缓存", "时序投票", "围栏判定", "告警输出"]
    x = 80
    for i, step in enumerate(top):
        box(d, (x, 180, x + 210, 300), step, 25)
        if i < len(top) - 1:
            arrow(d, (x + 210, 240), (x + 260, 240))
        x += 260
    box(d, (560, 520, 900, 650), "P2小目标检测头\n增强远距离安全帽识别", 25)
    box(d, (980, 520, 1320, 650), "CBAM注意力\n抑制背景干扰", 25)
    box(d, (1400, 520, 1740, 650), "烟火双模式\n深度学习+HSV兜底", 25)
    arrow(d, (730, 520), (730, 300))
    arrow(d, (1150, 520), (1150, 300))
    arrow(d, (1570, 520), (1750, 300))
    box(d, (420, 900, 850, 1030), "低置信度结果\n进入人工复核队列", 25)
    box(d, (1060, 900, 1490, 1030), "高置信度结果\n自动生成事件闭环", 25)
    arrow(d, (1890, 300), (1275, 900))
    arrow(d, (1890, 300), (635, 900))
    return save(img, "06_detection_pipeline")


def alert_sequence():
    img = canvas()
    d = ImageDraw.Draw(img)
    actors = ["摄像头", "检测线程", "告警管理器", "MySQL", "通知服务", "管理员"]
    xs = [180, 520, 860, 1200, 1540, 1880]
    for x, name in zip(xs, actors):
        box(d, (x - 110, 80, x + 110, 155), name, 25)
        d.line((x, 155, x, 1160), fill="black", width=2)
    messages = [
        (0, 1, 240, "推送视频帧"),
        (1, 2, 340, "提交违规结果"),
        (2, 3, 440, "写入告警记录"),
        (2, 3, 540, "生成事件工单"),
        (2, 4, 650, "触发通知"),
        (4, 5, 760, "发送消息"),
        (5, 2, 900, "认领/处置"),
        (2, 3, 1010, "更新闭环状态"),
    ]
    for a, b, y, text in messages:
        arrow(d, (xs[a], y), (xs[b], y))
        centered(d, (min(xs[a], xs[b]) + 10, y - 42, max(xs[a], xs[b]) - 10, y - 8), text, 22)
    return save(img, "07_alert_sequence")


def er_diagram():
    img = canvas()
    d = ImageDraw.Draw(img)
    tables = [
        (80, 100, "devices", ["id", "device_code", "source", "zone_name", "status"]),
        (520, 100, "rules", ["id", "rule_code", "camera_scope", "zone_name"]),
        (960, 100, "alerts", ["id", "timestamp", "violation_type", "device_code"]),
        (1400, 100, "incident_cases", ["id", "incident_code", "alert_id", "status"]),
        (80, 620, "patrol_tasks", ["id", "task_code", "incident_id", "assignee"]),
        (520, 620, "corrective_actions", ["id", "action_code", "incident_id", "due_at"]),
        (960, 620, "verification_reviews", ["id", "review_code", "action_id", "result"]),
        (1400, 620, "model_versions", ["id", "model_key", "status", "metrics"]),
    ]
    coords = {}
    for x, y, name, fields in tables:
        box(d, (x, y, x + 330, y + 70), name, 28, True)
        d.rectangle((x, y + 70, x + 330, y + 300), outline="black", width=3)
        ty = y + 92
        for f in fields:
            d.text((x + 20, ty), f, fill="black", font=font(24))
            ty += 42
        coords[name] = (x, y, x + 330, y + 300)
    def mid_right(name):
        x1, y1, x2, y2 = coords[name]
        return (x2, (y1 + y2) // 2)
    def mid_left(name):
        x1, y1, x2, y2 = coords[name]
        return (x1, (y1 + y2) // 2)
    arrow(d, mid_right("devices"), mid_left("alerts"))
    arrow(d, mid_right("rules"), mid_left("alerts"))
    arrow(d, mid_right("alerts"), mid_left("incident_cases"))
    arrow(d, (1565, 400), (245, 620))
    arrow(d, (1565, 400), (685, 620))
    arrow(d, (850, 770), (960, 770))
    arrow(d, (1235, 620), (1565, 400))
    arrow(d, (1565, 920), (1565, 400))
    return save(img, "08_er_diagram")


def deployment():
    img = canvas()
    d = ImageDraw.Draw(img)
    nodes = [
        (90, 150, 480, 420, "浏览器终端", ["HTML/CSS/JS", "ECharts", "MJPEG预览"]),
        (640, 120, 1120, 460, "应用服务器", ["FastAPI", "多摄像头管理器", "告警与事件服务"]),
        (1280, 120, 1760, 460, "算法运行环境", ["YOLOv8", "ByteTrack", "OpenCV", "FireSmoke模型"]),
        (640, 760, 1120, 1080, "数据存储", ["MySQL", "截图文件", "模型权重"]),
        (1280, 760, 1760, 1080, "外部服务", ["SMTP邮件", "企业微信", "AI接口"]),
    ]
    for x1, y1, x2, y2, name, items in nodes:
        box(d, (x1, y1, x2, y2), name + "\n" + "\n".join(items), 26, name in ["应用服务器", "算法运行环境"])
    arrow(d, (480, 285), (640, 285))
    arrow(d, (1120, 285), (1280, 285))
    arrow(d, (880, 460), (880, 760))
    arrow(d, (1120, 920), (1280, 920))
    arrow(d, (1520, 760), (1520, 460))
    return save(img, "09_deployment")


def multi_camera():
    img = canvas()
    d = ImageDraw.Draw(img)
    box(d, (820, 80, 1380, 190), "MultiCameraManager", 30, True)
    cameras = [
        (100, 350, "CAM-01\n本地摄像头"),
        (520, 350, "CAM-02\nRTSP视频源"),
        (940, 350, "CAM-03\n边缘设备"),
        (1360, 350, "CAM-04\n仓储区域"),
        (1780, 350, "CAM-N\n扩展接入"),
    ]
    for x, y, text in cameras:
        box(d, (x, y, x + 300, y + 120), text, 25)
        arrow(d, (1100, 190), (x + 150, y))
        box(d, (x, y + 260, x + 300, y + 390), "独立检测线程\n帧缓存/告警输出", 24)
        arrow(d, (x + 150, y + 120), (x + 150, y + 260))
    box(d, (600, 980, 1000, 1120), "共享告警管理器", 27, True)
    box(d, (1210, 980, 1610, 1120), "统一运行态接口", 27, True)
    for x, _, _ in cameras:
        arrow(d, (x + 150, 740), (800, 980))
        arrow(d, (x + 150, 740), (1410, 980))
    return save(img, "10_multi_camera")


def model_governance():
    img = canvas()
    d = ImageDraw.Draw(img)
    steps = [
        "检测结果", "人工复核", "误报反馈", "回训批次", "训练计划", "样本采集", "实验记录", "质量检查", "发布审批", "灰度/回滚"
    ]
    x = 80
    y = 220
    for i, step in enumerate(steps):
        box(d, (x, y, x + 180, y + 100), step, 24)
        if i < len(steps) - 1:
            arrow(d, (x + 180, y + 50), (x + 230, y + 50))
        x += 225
    box(d, (560, 620, 980, 760), "阈值建议\n补充样本类别\n高误报场景", 25)
    box(d, (1180, 620, 1600, 760), "模型版本台账\n上线记录\n回滚记录", 25)
    arrow(d, (640, 320), (770, 620))
    arrow(d, (1490, 320), (1390, 620))
    arrow(d, (1600, 690), (1880, 320))
    return save(img, "11_model_governance")


def incident_state():
    img = canvas()
    d = ImageDraw.Draw(img)
    states = [
        (120, 260, "待复核"),
        (470, 260, "新建事件"),
        (820, 260, "已认领"),
        (1170, 260, "处理中"),
        (1520, 260, "已整改"),
        (1520, 760, "复查通过"),
        (1170, 760, "关闭归档"),
        (470, 760, "误报驳回"),
    ]
    for x, y, text in states:
        box(d, (x, y, x + 240, y + 105), text, 26)
    for i in range(4):
        arrow(d, (states[i][0] + 240, 312), (states[i + 1][0], 312))
    arrow(d, (1640, 365), (1640, 760))
    arrow(d, (1520, 812), (1410, 812))
    arrow(d, (1170, 812), (710, 812))
    arrow(d, (590, 760), (590, 365))
    centered(d, (515, 590, 665, 660), "人工通过", 24)
    centered(d, (350, 710, 620, 750), "人工驳回进入反馈池", 24)
    return save(img, "12_incident_state")


def test_flow():
    img = canvas()
    d = ImageDraw.Draw(img)
    rows = [
        ("需求条目", "测试用例", "执行数据", "缺陷记录", "复测确认", "测试报告"),
        ("多摄像头接入", "启动/停止/预览", "接口响应与运行态", "源不可用/超时", "更新状态", "接入结论"),
        ("违规检测", "视频帧推理", "置信度/截图", "漏报/误报", "样本反馈", "模型结论"),
        ("事件闭环", "告警到工单", "处置记录", "状态异常", "复查验收", "闭环率"),
        ("模型治理", "发布审批", "实验指标", "审批失败", "回滚验证", "治理记录"),
    ]
    x0, y0 = 100, 120
    col_w = 330
    row_h = 185
    for r, row in enumerate(rows):
        for c, text in enumerate(row):
            x = x0 + c * col_w
            y = y0 + r * row_h
            box(d, (x, y, x + col_w, y + row_h), text, 24, r == 0)
            if c < len(row) - 1 and r > 0:
                arrow(d, (x + col_w, y + row_h // 2), (x + col_w + 28, y + row_h // 2), 2)
    return save(img, "13_test_flow")


def component():
    img = canvas()
    d = ImageDraw.Draw(img)
    groups = [
        (90, 130, 590, 1080, "前端组件", ["页面路由", "视频预览", "设备控制", "图表渲染", "设置中心"]),
        (690, 130, 1190, 1080, "API组件", ["鉴权接口", "设备接口", "告警接口", "事件接口", "模型接口"]),
        (1290, 130, 1790, 1080, "核心服务", ["VideoDetector", "MultiCameraManager", "AlertManager", "IncidentScheduler", "Notifier"]),
    ]
    for x1, y1, x2, y2, title, items in groups:
        d.rectangle((x1, y1, x2, y2), outline="black", width=3)
        box(d, (x1 + 50, y1 + 40, x2 - 50, y1 + 120), title, 28, True)
        y = y1 + 190
        for item in items:
            box(d, (x1 + 70, y, x2 - 70, y + 90), item, 25)
            y += 140
    arrow(d, (590, 610), (690, 610))
    arrow(d, (1190, 610), (1290, 610))
    box(d, (1870, 380, 2110, 520), "MySQL", 28, True)
    box(d, (1870, 700, 2110, 840), "外部通知", 28, True)
    arrow(d, (1790, 450), (1870, 450))
    arrow(d, (1790, 760), (1870, 760))
    return save(img, "14_component")


def maintenance():
    img = canvas()
    d = ImageDraw.Draw(img)
    steps = [
        "维护请求", "dry-run预演", "风险识别", "确认标记", "执行动作", "审计留痕", "健康检查"
    ]
    x = 170
    for i, step in enumerate(steps):
        box(d, (x, 270, x + 230, 390), step, 26)
        if i < len(steps) - 1:
            arrow(d, (x + 230, 330), (x + 290, 330))
        x += 300
    box(d, (560, 690, 920, 830), "低风险动作\n种子数据/模板补齐", 25)
    box(d, (1120, 690, 1480, 830), "高风险动作\n历史事件同步", 25)
    box(d, (840, 1010, 1200, 1130), "maintenance_run\nmaintenance_preview\nmaintenance_blocked", 24)
    arrow(d, (690, 390), (740, 690))
    arrow(d, (990, 390), (1300, 690))
    arrow(d, (1300, 830), (1020, 1010))
    arrow(d, (740, 830), (1020, 1010))
    return save(img, "15_maintenance")


def risk_heatmap_logic():
    img = canvas()
    d = ImageDraw.Draw(img)
    box(d, (80, 170, 370, 290), "轨迹点", 26)
    box(d, (80, 470, 370, 590), "事件等级", 26)
    box(d, (80, 770, 370, 890), "行为标签", 26)
    box(d, (620, 330, 1020, 470), "网格化空间聚合", 28, True)
    box(d, (1220, 190, 1620, 330), "风险加权评分", 26)
    box(d, (1220, 510, 1620, 650), "热点区域提取", 26)
    box(d, (1220, 830, 1620, 970), "巡检任务生成", 26)
    box(d, (1810, 510, 2110, 650), "区域画像", 28, True)
    for y in [230, 530, 830]:
        arrow(d, (370, y), (620, 400))
    for y in [260, 580, 900]:
        arrow(d, (1020, 400), (1220, y))
    arrow(d, (1620, 580), (1810, 580))
    arrow(d, (1620, 900), (1810, 580))
    return save(img, "16_risk_heatmap_logic")


def use_case():
    img = canvas()
    d = ImageDraw.Draw(img)
    d.rectangle((430, 95, 1770, 1230), outline="black", width=3)

    actor(d, 210, 300, "安全管理员")
    actor(d, 210, 900, "系统管理员")
    actor(d, 1990, 360, "车间班组")
    actor(d, 1990, 900, "外部通知服务")

    cases = {
        "login": (570, 170, 960, 300, "登录鉴权"),
        "camera": (570, 360, 960, 490, "多路摄像头管理"),
        "fence": (570, 550, 960, 680, "电子围栏配置"),
        "model": (570, 740, 960, 870, "模型版本治理"),
        "audit": (570, 930, 960, 1060, "审计追踪"),
        "monitor": (1210, 170, 1600, 300, "实时监控"),
        "alert": (1210, 360, 1600, 490, "告警档案查询"),
        "case": (1210, 550, 1600, 680, "事件处置闭环"),
        "report": (1210, 740, 1600, 870, "AI分析报告"),
        "notice": (1210, 930, 1600, 1060, "外部通知联动"),
    }
    for item in cases.values():
        ellipse(d, item[:4], item[4], 36)

    associations = [
        [(320, 285), (430, 285), (430, 235), (570, 235)],
        [(320, 305), (410, 305), (410, 120), (1180, 120), (1180, 235), (1210, 235)],
        [(320, 325), (430, 325), (430, 425), (1210, 425)],
        [(320, 345), (450, 345), (450, 615), (570, 615)],
        [(320, 365), (470, 365), (470, 805), (1210, 805)],
        [(320, 890), (500, 890), (500, 425), (570, 425)],
        [(320, 915), (520, 915), (520, 805), (570, 805)],
        [(320, 940), (540, 940), (540, 995), (570, 995)],
        [(1880, 360), (1780, 360), (1780, 615), (1600, 615)],
        [(1880, 900), (1780, 900), (1780, 995), (1600, 995)],
    ]
    for points in associations:
        for start, end in zip(points, points[1:]):
            d.line([start, end], fill="black", width=2)
    return save(img, "01_use_case")


def er_diagram():
    img = canvas()
    d = ImageDraw.Draw(img)

    def entity(x, y, title, fields):
        w, h = 420, 170
        d.rectangle((x, y, x + w, y + h), outline="black", width=3, fill="white")
        d.line((x, y + 58, x + w, y + 58), fill="black", width=2)
        centered(d, (x + 8, y + 6, x + w - 8, y + 56), title, 34)
        centered(d, (x + 12, y + 66, x + w - 12, y + h - 8), "\n".join(fields), 28, line_gap=2)
        return (x, y, x + w, y + h)

    device = entity(100, 140, "devices", ["id / name", "source / area", "status"])
    rule = entity(600, 140, "rules", ["area_id", "rule_type", "threshold"])
    alert = entity(1100, 140, "alerts", ["device_id", "rule_id", "snapshot"])
    case = entity(1600, 140, "incident_cases", ["alert_id", "owner", "state"])
    camera = entity(100, 780, "camera_channels", ["device_id", "stream_url", "runtime_state"])
    model = entity(600, 780, "model_versions", ["version", "metrics", "publish_state"])
    action = entity(1100, 780, "corrective_actions", ["case_id", "content", "evidence"])
    review = entity(1600, 780, "verification_reviews", ["case_id", "result", "reviewer"])

    polyline_arrow(d, [(310, device[3]), (310, camera[1])])
    polyline_arrow(d, [(520, 865), (875, 865), (875, 225), (alert[0], 225)])
    arrow(d, (rule[2], 225), (alert[0], 225))
    polyline_arrow(d, [(810, rule[3]), (810, model[1])])
    arrow(d, (alert[2], 225), (case[0], 225))
    polyline_arrow(d, [(1810, case[3]), (1810, review[1])])
    polyline_arrow(d, [(1810, case[3]), (1810, 690), (1310, 690), (1310, action[1])])

    for xy, text in [
        ((340, 500, 430, 555), "1:N"),
        ((750, 905, 840, 960), "1:N"),
        ((1010, 175, 1090, 225), "1:N"),
        ((1515, 175, 1595, 225), "1:1"),
        ((1845, 500, 1935, 555), "1:N"),
        ((1450, 640, 1540, 695), "1:N"),
    ]:
        centered(d, xy, text, 30)
    return save(img, "09_er_diagram")


def multi_camera():
    img = canvas()
    d = ImageDraw.Draw(img)
    box(d, (825, 95, 1375, 215), "MultiCameraManager\n设备运行调度中心", 34)

    camera_boxes = []
    detector_boxes = []
    xs = [120, 540, 960, 1380, 1800]
    labels = ["默认摄像头", "本地视频", "RTSP通道", "车间入口", "仓储区域"]
    for x, label in zip(xs, labels):
        camera_boxes.append((x, 370, x + 280, 500))
        detector_boxes.append((x, 690, x + 280, 820))
        box(d, camera_boxes[-1], label, 32)
        box(d, detector_boxes[-1], "VideoDetector\n独立线程", 30)

    d.line((260, 300, 1940, 300), fill="black", width=3)
    polyline_arrow(d, [(1100, 215), (1100, 300)])
    for cam, det in zip(camera_boxes, detector_boxes):
        cx = (cam[0] + cam[2]) // 2
        polyline_arrow(d, [(cx, 300), (cx, cam[1])])
        polyline_arrow(d, [(cx, cam[3]), (cx, det[1])])

    d.line((260, 900, 1940, 900), fill="black", width=3)
    for det in detector_boxes:
        cx = (det[0] + det[2]) // 2
        polyline_arrow(d, [(cx, det[3]), (cx, 900)])

    alert_box = (430, 1040, 850, 1170)
    api_box = (1350, 1040, 1770, 1170)
    box(d, alert_box, "AlertManager\n告警聚合入库", 32)
    box(d, api_box, "Runtime API\n状态与预览输出", 32)
    polyline_arrow(d, [(760, 900), (760, alert_box[1])])
    polyline_arrow(d, [(1440, 900), (1440, api_box[1])])
    return save(img, "11_multi_camera")


def incident_state():
    img = canvas()
    d = ImageDraw.Draw(img)
    states = [
        (80, 260, 330, 370, "待复核"),
        (390, 260, 640, 370, "新建事件"),
        (700, 260, 950, 370, "已认领"),
        (1010, 260, 1260, 370, "处理中"),
        (1320, 260, 1570, 370, "已整改"),
        (1630, 260, 1880, 370, "复查通过"),
        (1910, 260, 2160, 370, "关闭归档"),
    ]
    for state in states:
        box(d, state[:4], state[4], 34)
    for left, right in zip(states, states[1:]):
        arrow(d, (left[2], 315), (right[0], 315))

    box(d, (80, 650, 330, 760), "误报驳回", 34)
    box(d, (390, 650, 640, 760), "样本反馈池", 34)
    box(d, (1320, 650, 1570, 760), "复查不通过", 34)
    box(d, (1010, 930, 1260, 1040), "补充整改", 34)

    polyline_arrow(d, [(205, 370), (205, 650)])
    arrow(d, (330, 705), (390, 705))
    polyline_arrow(d, [(1445, 370), (1445, 650)])
    polyline_arrow(d, [(1320, 705), (1140, 705), (1140, 930)])
    polyline_arrow(d, [(1140, 930), (1140, 820), (1135, 370)])
    return save(img, "13_incident_state")


def business_flow():
    img = canvas()
    d = ImageDraw.Draw(img)
    main = [
        (90, 220, 290, 340, "视频源"),
        (350, 220, 550, 340, "帧解码"),
        (610, 220, 810, 340, "目标检测"),
        (870, 220, 1070, 340, "跟踪关联"),
        (1130, 220, 1330, 340, "规则联动"),
        (1390, 220, 1590, 340, "告警入库"),
        (1650, 220, 1850, 340, "事件工单"),
        (1910, 220, 2110, 340, "统计分析"),
    ]
    for item in main:
        box(d, item[:4], item[4], 34)
    for left, right in zip(main, main[1:]):
        arrow(d, (left[2], 280), (right[0], 280))

    rule_items = [
        (740, 520, 1000, 640, "电子围栏\n区域约束"),
        (1070, 520, 1330, 640, "时序确认\n抑制波动"),
        (1400, 520, 1660, 640, "复合事件\n风险升级"),
    ]
    for item in rule_items:
        box(d, item[:4], item[4], 32)
    polyline_arrow(d, [(1230, 340), (1230, 450), (870, 450), (870, 520)])
    arrow(d, (1000, 580), (1070, 580))
    arrow(d, (1330, 580), (1400, 580))
    polyline_arrow(d, [(1530, 520), (1530, 420), (1490, 340)])

    feedback = [
        (480, 900, 720, 1020, "人工复核"),
        (790, 900, 1030, 1020, "误报反馈"),
        (1100, 900, 1340, 1020, "样本采集"),
        (1410, 900, 1650, 1020, "模型回训"),
        (1720, 900, 1960, 1020, "发布审批"),
    ]
    for item in feedback:
        box(d, item[:4], item[4], 32)
    for left, right in zip(feedback, feedback[1:]):
        arrow(d, (left[2], 960), (right[0], 960))
    polyline_arrow(d, [(1490, 340), (1490, 760), (600, 760), (600, 900)])
    return save(img, "04_business_flow")


def data_flow():
    img = canvas()
    d = ImageDraw.Draw(img)
    box(d, (90, 170, 330, 290), "摄像头\n离线文件", 34)
    box(d, (90, 690, 330, 810), "管理员", 34)

    processes = [
        (520, 150, 820, 300, "P1\n视频采集与预处理"),
        (960, 150, 1260, 300, "P2\n视觉检测与跟踪"),
        (1400, 150, 1700, 300, "P3\n规则判定与升级"),
        (960, 670, 1260, 820, "P4\n事件处置与复核"),
        (1400, 670, 1700, 820, "P5\n模型反馈与治理"),
    ]
    for p in processes:
        ellipse(d, p[:4], p[4], 32)

    stores = [
        (500, 1040, 820, 1150, "D1 告警与事件库"),
        (940, 1040, 1260, 1150, "D2 设备规则库"),
        (1380, 1040, 1700, 1150, "D3 模型与样本库"),
    ]
    for s in stores:
        box(d, s[:4], s[4], 31)

    arrow(d, (330, 230), (520, 225))
    arrow(d, (820, 225), (960, 225))
    arrow(d, (1260, 225), (1400, 225))
    polyline_arrow(d, [(1550, 300), (1550, 500), (1110, 500), (1110, 670)])
    arrow(d, (330, 750), (960, 750))
    arrow(d, (1260, 750), (1400, 750))
    polyline_arrow(d, [(1110, 820), (1110, 940), (660, 940), (660, 1040)])
    polyline_arrow(d, [(1550, 820), (1550, 1040)])
    polyline_arrow(d, [(1110, 1040), (1110, 820)])
    polyline_arrow(d, [(1550, 300), (1550, 430), (1100, 430), (1100, 1040)])
    return save(img, "05_data_flow")


def detection_pipeline():
    img = canvas()
    d = ImageDraw.Draw(img)
    steps = [
        (80, 190, 285, 310, "视频帧"),
        (340, 190, 545, 310, "尺寸适配"),
        (600, 190, 805, 310, "YOLOv8推理"),
        (860, 190, 1065, 310, "ByteTrack"),
        (1120, 190, 1325, 310, "轨迹缓存"),
        (1380, 190, 1585, 310, "时序投票"),
        (1640, 190, 1845, 310, "围栏判定"),
        (1900, 190, 2105, 310, "告警输出"),
    ]
    for item in steps:
        box(d, item[:4], item[4], 32)
    for left, right in zip(steps, steps[1:]):
        arrow(d, (left[2], 250), (right[0], 250))

    enhancements = [
        (510, 540, 850, 670, "小目标检测头\n远距离安全帽识别"),
        (930, 540, 1270, 670, "注意力增强\n抑制背景干扰"),
        (1350, 540, 1690, 670, "烟火双模检测\n深度学习+HSV兜底"),
    ]
    for item in enhancements:
        box(d, item[:4], item[4], 30)
    polyline_arrow(d, [(702, 540), (702, 310)])
    polyline_arrow(d, [(1100, 540), (1100, 310)])
    polyline_arrow(d, [(1520, 540), (1520, 310)])

    low = (500, 940, 900, 1070, "低置信度结果\n进入人工复核队列")
    high = (1210, 940, 1610, 1070, "高置信度结果\n自动生成事件闭环")
    box(d, low[:4], low[4], 30)
    box(d, high[:4], high[4], 30)
    d.line((2002, 430, 2002, 820), fill="black", width=3)
    polyline_arrow(d, [(2002, 310), (2002, 430)])
    polyline_arrow(d, [(2002, 820), (700, 820), (700, 940)])
    polyline_arrow(d, [(2002, 820), (1410, 820), (1410, 940)])
    return save(img, "06_detection_pipeline")


def maintenance():
    img = canvas()
    d = ImageDraw.Draw(img)
    steps = [
        (90, 250, 320, 370, "维护请求"),
        (390, 250, 620, 370, "dry-run预演"),
        (690, 250, 920, 370, "风险识别"),
        (990, 250, 1220, 370, "确认标记"),
        (1290, 250, 1520, 370, "执行动作"),
        (1590, 250, 1820, 370, "审计留痕"),
        (1890, 250, 2120, 370, "健康检查"),
    ]
    for item in steps:
        box(d, item[:4], item[4], 32)
    for left, right in zip(steps, steps[1:]):
        arrow(d, (left[2], 310), (right[0], 310))

    low = (540, 650, 900, 790, "低风险动作\n种子数据/模板补齐")
    high = (1120, 650, 1480, 790, "高风险动作\n历史事件同步")
    audit = (830, 1010, 1210, 1130, "maintenance_run\nmaintenance_preview\nmaintenance_blocked")
    box(d, low[:4], low[4], 30)
    box(d, high[:4], high[4], 30)
    box(d, audit[:4], audit[4], 28)
    polyline_arrow(d, [(805, 370), (805, 650)])
    polyline_arrow(d, [(1105, 370), (1105, 520), (1300, 520), (1300, 650)])
    polyline_arrow(d, [(720, 790), (720, 930), (1020, 930), (1020, 1010)])
    polyline_arrow(d, [(1300, 790), (1300, 930), (1020, 930), (1020, 1010)])
    return save(img, "15_maintenance")


def risk_heatmap_logic():
    img = canvas()
    d = ImageDraw.Draw(img)
    inputs = [
        (120, 170, 430, 290, "轨迹点"),
        (120, 450, 430, 570, "事件等级"),
        (120, 730, 430, 850, "行为标签"),
    ]
    for item in inputs:
        box(d, item[:4], item[4], 34)
    aggregate = (720, 360, 1120, 520, "网格化空间聚合")
    score = (1360, 180, 1720, 320, "风险加权评分")
    hotspot = (1360, 500, 1720, 640, "热点区域提取")
    task = (1360, 820, 1720, 960, "巡检任务生成")
    output = (1870, 500, 2120, 640, "区域画像")
    for item in [aggregate, score, hotspot, task, output]:
        box(d, item[:4], item[4], 32)

    d.line((520, 230, 520, 790), fill="black", width=3)
    for item in inputs:
        cy = (item[1] + item[3]) // 2
        polyline_arrow(d, [(item[2], cy), (520, cy)])
    polyline_arrow(d, [(520, 510), (720, 440)])

    d.line((1220, 250, 1220, 890), fill="black", width=3)
    polyline_arrow(d, [(1120, 440), (1220, 440)])
    for item in [score, hotspot, task]:
        cy = (item[1] + item[3]) // 2
        polyline_arrow(d, [(1220, cy), (item[0], cy)])
    arrow(d, (1720, 570), (1870, 570))
    polyline_arrow(d, [(1720, 890), (1800, 890), (1800, 570), (1870, 570)])
    return save(img, "16_risk_heatmap_logic")


def use_case():
    img = canvas()
    d = ImageDraw.Draw(img)
    d.rectangle((430, 95, 1770, 1230), outline="black", width=3)

    actor(d, 210, 500, "安全管理员")
    actor(d, 210, 940, "车间班组")
    actor(d, 1990, 500, "系统管理员")
    actor(d, 1990, 940, "外部通知服务")

    left_cases = [
        (570, 170, 960, 300, "实时监控"),
        (570, 360, 960, 490, "电子围栏配置"),
        (570, 550, 960, 680, "告警档案查询"),
        (570, 740, 960, 870, "事件处置闭环"),
        (570, 930, 960, 1060, "AI分析报告"),
    ]
    right_cases = [
        (1210, 170, 1600, 300, "登录鉴权"),
        (1210, 360, 1600, 490, "多路摄像头管理"),
        (1210, 550, 1600, 680, "模型版本治理"),
        (1210, 740, 1600, 870, "审计追踪"),
        (1210, 930, 1600, 1060, "外部通知联动"),
    ]
    for item in left_cases + right_cases:
        ellipse(d, item[:4], item[4], 36)

    d.line((390, 235, 390, 995), fill="black", width=2)
    d.line((1810, 235, 1810, 995), fill="black", width=2)
    d.line((320, 500, 390, 500), fill="black", width=2)
    d.line((320, 940, 390, 940), fill="black", width=2)
    d.line((1880, 500, 1810, 500), fill="black", width=2)
    d.line((1880, 940, 1810, 940), fill="black", width=2)

    for y in [235, 425, 615, 995]:
        d.line((390, y, 570, y), fill="black", width=2)
    d.line((390, 805, 570, 805), fill="black", width=2)
    for y in [235, 425, 615, 805]:
        d.line((1810, y, 1600, y), fill="black", width=2)
    d.line((1810, 995, 1600, 995), fill="black", width=2)
    return save(img, "01_use_case")


def data_flow():
    img = canvas()
    d = ImageDraw.Draw(img)
    box(d, (90, 170, 330, 290), "摄像头\n离线文件", 34)
    box(d, (90, 690, 330, 810), "管理员", 34)

    p1 = (520, 150, 820, 300, "P1\n视频采集与预处理")
    p2 = (960, 150, 1260, 300, "P2\n视觉检测与跟踪")
    p3 = (1400, 150, 1700, 300, "P3\n规则判定与升级")
    p4 = (960, 670, 1260, 820, "P4\n事件处置与复核")
    p5 = (1400, 670, 1700, 820, "P5\n模型反馈与治理")
    for p in [p1, p2, p3, p4, p5]:
        ellipse(d, p[:4], p[4], 32)

    d1 = (500, 1040, 820, 1150, "D1 告警与事件库")
    d2 = (940, 1040, 1260, 1150, "D2 设备规则库")
    d3 = (1380, 1040, 1700, 1150, "D3 模型与样本库")
    for s in [d1, d2, d3]:
        box(d, s[:4], s[4], 31)

    arrow(d, (330, 230), (520, 225))
    arrow(d, (820, 225), (960, 225))
    arrow(d, (1260, 225), (1400, 225))
    polyline_arrow(d, [(1550, 300), (1550, 500), (1110, 500), (1110, 670)])
    arrow(d, (330, 750), (960, 750))
    arrow(d, (1260, 750), (1400, 750))
    polyline_arrow(d, [(1060, 820), (1060, 930), (660, 930), (660, 1040)])
    polyline_arrow(d, [(1550, 820), (1550, 1040)])
    polyline_arrow(d, [(1700, 225), (1830, 225), (1830, 1095), (1700, 1095)])
    polyline_arrow(d, [(1310, 225), (1310, 1095), (1260, 1095)])
    return save(img, "05_data_flow")


def incident_state():
    img = canvas()
    d = ImageDraw.Draw(img)
    states = [
        (80, 260, 330, 370, "待复核"),
        (390, 260, 640, 370, "新建事件"),
        (700, 260, 950, 370, "已认领"),
        (1010, 260, 1260, 370, "处理中"),
        (1320, 260, 1570, 370, "已整改"),
        (1630, 260, 1880, 370, "复查通过"),
        (1910, 260, 2160, 370, "关闭归档"),
    ]
    for state in states:
        box(d, state[:4], state[4], 34)
    for left, right in zip(states, states[1:]):
        arrow(d, (left[2], 315), (right[0], 315))

    reject = (80, 650, 330, 760, "误报驳回")
    sample = (390, 650, 640, 760, "样本反馈池")
    retry = (1010, 650, 1260, 760, "补充整改")
    fail = (1320, 650, 1570, 760, "复查不通过")
    for item in [reject, sample, retry, fail]:
        box(d, item[:4], item[4], 34)

    polyline_arrow(d, [(205, 370), (205, 650)])
    arrow(d, (330, 705), (390, 705))
    polyline_arrow(d, [(1445, 370), (1445, 650)])
    arrow(d, (1320, 705), (1260, 705))
    polyline_arrow(d, [(1135, 650), (1135, 370)])
    return save(img, "13_incident_state")


def risk_heatmap_logic():
    img = canvas()
    d = ImageDraw.Draw(img)
    inputs = [
        (120, 170, 430, 290, "轨迹点"),
        (120, 450, 430, 570, "事件等级"),
        (120, 730, 430, 850, "行为标签"),
    ]
    for item in inputs:
        box(d, item[:4], item[4], 34)
    aggregate = (720, 360, 1120, 520, "网格化空间聚合")
    score = (1360, 180, 1720, 320, "风险加权评分")
    hotspot = (1360, 500, 1720, 640, "热点区域提取")
    task = (1360, 820, 1720, 960, "巡检任务生成")
    output = (1870, 500, 2120, 640, "区域画像")
    for item in [aggregate, score, hotspot, task, output]:
        box(d, item[:4], item[4], 32)

    d.line((520, 230, 520, 790), fill="black", width=3)
    for item in inputs:
        cy = (item[1] + item[3]) // 2
        polyline_arrow(d, [(item[2], cy), (520, cy)])
    polyline_arrow(d, [(520, 440), (720, 440)])

    d.line((1220, 250, 1220, 890), fill="black", width=3)
    polyline_arrow(d, [(1120, 440), (1220, 440)])
    for item in [score, hotspot, task]:
        cy = (item[1] + item[3]) // 2
        polyline_arrow(d, [(1220, cy), (item[0], cy)])
    arrow(d, (1720, 570), (1870, 570))
    polyline_arrow(d, [(1720, 890), (1800, 890), (1800, 570), (1870, 570)])
    return save(img, "16_risk_heatmap_logic")


def er_diagram():
    img = canvas()
    d = ImageDraw.Draw(img)

    def entity(x, y, title, fields):
        w, h = 360, 150
        d.rectangle((x, y, x + w, y + h), outline="black", width=3, fill="white")
        d.line((x, y + 54, x + w, y + 54), fill="black", width=2)
        centered(d, (x + 8, y + 6, x + w - 8, y + 52), title, 32)
        centered(d, (x + 10, y + 62, x + w - 10, y + h - 8), "\n".join(fields), 26, line_gap=2)
        return (x, y, x + w, y + h)

    device = entity(100, 150, "devices", ["id / name", "source / area"])
    channel = entity(560, 150, "camera_channels", ["device_id", "stream_url"])
    rule = entity(1020, 150, "rules", ["area_id", "rule_type"])
    model = entity(1480, 150, "model_versions", ["version", "metrics"])
    alert = entity(790, 520, "alerts", ["device_id / rule_id", "snapshot / confidence"])
    case = entity(790, 820, "incident_cases", ["alert_id", "owner / state"])
    action = entity(330, 1050, "corrective_actions", ["case_id", "evidence"])
    review = entity(1250, 1050, "verification_reviews", ["case_id", "result"])

    arrow(d, (device[2], 225), (channel[0], 225))
    arrow(d, (channel[2], 225), (rule[0], 225))
    arrow(d, (model[0], 225), (rule[2], 225))
    polyline_arrow(d, [(740, channel[3]), (740, 595), (alert[0], 595)])
    polyline_arrow(d, [(1200, rule[3]), (1200, 595), (alert[2], 595)])
    arrow(d, (970, alert[3]), (970, case[1]))
    polyline_arrow(d, [(970, case[3]), (970, 980), (510, 980), (510, action[1])])
    polyline_arrow(d, [(970, case[3]), (970, 980), (1430, 980), (1430, review[1])])

    for xy, text in [
        ((470, 240, 555, 290), "1:N"),
        ((930, 240, 1015, 290), "N:1"),
        ((1375, 240, 1460, 290), "N:1"),
        ((650, 455, 735, 505), "1:N"),
        ((1205, 455, 1290, 505), "1:N"),
        ((1015, 690, 1100, 740), "1:1"),
        ((690, 1000, 775, 1050), "1:N"),
        ((1175, 1000, 1260, 1050), "1:N"),
    ]:
        centered(d, xy, text, 28)
    return save(img, "09_er_diagram")


def er_diagram():
    img = canvas()
    d = ImageDraw.Draw(img)

    def entity(x, y, title, fields, w=430, h=165):
        d.rectangle((x, y, x + w, y + h), outline="black", width=3, fill="white")
        d.line((x, y + 58, x + w, y + 58), fill="black", width=2)
        centered(d, (x + 10, y + 6, x + w - 10, y + 56), title, 40)
        centered(d, (x + 14, y + 66, x + w - 14, y + h - 8), "\n".join(fields), 34, line_gap=2)
        return (x, y, x + w, y + h)

    device = entity(80, 150, "devices", ["id / name", "source / area"])
    channel = entity(580, 150, "camera_channels", ["device_id", "stream_url"])
    rule = entity(1080, 150, "rules", ["area_id", "rule_type"])
    model = entity(1580, 150, "model_versions", ["version", "metrics"])
    alert = entity(760, 520, "alerts", ["device_id / rule_id", "snapshot / confidence"], 680, 170)
    case = entity(760, 835, "incident_cases", ["alert_id", "owner / state"], 680, 170)
    action = entity(270, 1080, "corrective_actions", ["case_id", "evidence"], 620, 170)
    review = entity(1310, 1080, "verification_reviews", ["case_id", "result"], 620, 170)

    arrow(d, (device[2], 232), (channel[0], 232))
    arrow(d, (channel[2], 232), (rule[0], 232))
    arrow(d, (model[0], 232), (rule[2], 232))
    polyline_arrow(d, [(795, channel[3]), (795, 605), (alert[0], 605)])
    polyline_arrow(d, [(1295, rule[3]), (1295, 605), (alert[2], 605)])
    arrow(d, (1100, alert[3]), (1100, case[1]))
    polyline_arrow(d, [(1100, case[3]), (1100, 1030), (580, 1030), (580, action[1])])
    polyline_arrow(d, [(1100, case[3]), (1100, 1030), (1620, 1030), (1620, review[1])])

    label_font = font(34)
    for x, y, text in [
        (515, 246, "1:N"),
        (1015, 246, "N:1"),
        (1518, 246, "N:1"),
        (690, 470, "1:N"),
        (1460, 470, "1:N"),
        (1145, 710, "1:1"),
        (700, 1015, "1:N"),
        (1510, 1015, "1:N"),
    ]:
        d.text((x, y), text, fill="black", font=label_font)
    return save(img, "09_er_diagram")


DIAGRAMS = [
    ("图3-4 系统用例图", use_case, "用例图从参与者角度描述系统对外提供的能力边界。安全管理员主要围绕实时监控、电子围栏、告警查看、事件处置和AI分析开展日常工作；系统管理员更关注设备接入、模型治理、运行维护和审计追踪；车间班组作为事件闭环中的协同对象，承担认领、整改、复查和反馈职责；外部通知服务则负责将关键风险及时推送到邮件或企业微信等通道。通过该建模方式，可以看出系统并不是单纯的目标检测程序，而是把视觉识别、业务管理、模型迭代和运行维护放在统一平台中组织，体现了软件工程项目中角色职责划分和系统边界确定的基本思想。"),
    ("图3-5 系统分层架构图", architecture, "系统分层架构图展示了平台从用户交互到算法推理再到数据存储的整体组织方式。前端展示层负责页面呈现、交互控制和图表展示；业务服务层以FastAPI为核心，承担鉴权、路由、参数校验、设备运行控制和运维入口等职责；视觉算法层负责YOLOv8推理、ByteTrack跟踪、时序平滑、电子围栏和烟火检测；安全运营层将识别结果进一步转化为事件、整改、复查、巡检和预案任务；数据与外部服务层提供MySQL、文件存储、模型权重、邮件和企业微信能力。该结构降低了算法逻辑、业务逻辑和展示逻辑之间的耦合度。"),
    ("图3-6 功能模块结构图", module_structure, "功能模块结构图体现系统内部功能的分解关系。系统顶层可以划分为用户与权限、视频接入、视觉识别、规则判定、安全运营和模型治理六类模块。用户与权限模块保证平台访问安全；视频接入模块支持本地摄像头、RTSP视频源和多路运行管理；视觉识别模块完成安全帽、工服和烟火检测；规则判定模块负责电子围栏、时序平滑和复合规则；安全运营模块负责告警、工单、整改和复查；模型治理模块则将误报反馈、回训样本、实验记录和模型发布统一管理。该划分便于后续编码、测试和答辩讲解。"),
    ("图3-7 系统业务流程图", business_flow, "业务流程图描述了系统从视频输入到安全闭环的主流程。视频源进入系统后，首先经过帧解码和目标检测，然后通过跟踪关联与时序确认降低单帧误检带来的波动。规则联动模块综合围栏区域、告警类型、重复次数和复合事件条件进行风险升级，随后将告警写入数据库并生成事件工单。事件工单继续驱动整改、复查、责任追踪和统计分析。对于低置信度或人工驳回结果，系统会沉淀为误报反馈，并进入样本采集、模型回训和发布治理流程，使业务系统能够反向促进模型优化。"),
    ("图3-8 数据流图", data_flow, "数据流图从输入、处理和存储的角度说明系统的数据流转关系。摄像头和离线文件作为外部输入实体，向视频采集与预处理过程提供原始帧；视觉检测过程输出类别、置信度、目标位置和轨迹信息；规则判定过程根据设备、区域和规则配置形成告警事件；管理员通过前端参与事件处置、人工复核和模型治理。系统内部主要数据存储包括告警与事件库、设备规则库以及模型与样本库。该数据流有助于说明数据库设计并非孤立表结构，而是围绕识别、处置和优化三条主线展开。"),
    ("图4-4 违规检测处理流程图", detection_pipeline, "违规检测处理流程图展示了实时视频帧在算法链路中的处理步骤。系统先对视频帧进行尺寸适配和预处理，再调用YOLOv8模型获取候选框、类别和置信度。对于人员目标，系统通过ByteTrack维护稳定ID，并结合轨迹缓存记录目标在画面中的移动路径；对于安全帽和工服等类别，系统使用时序投票判断违规是否持续成立；对于重点区域，则通过电子围栏判断目标脚点是否进入危险区域。最终系统根据置信度分层处理，高置信度事件自动进入闭环，低置信度事件进入人工复核队列。"),
    ("图4-5 告警联动时序图", alert_sequence, "告警联动时序图刻画了实时风险发生时多个对象之间的调用顺序。摄像头持续向检测线程提供视频帧，检测线程将稳定识别出的风险结果提交给告警管理器；告警管理器负责写入告警记录、聚合重复事件并生成事件工单；当事件达到通知阈值时，通知服务向管理员推送消息；管理员在前端完成认领、处置和关闭后，系统再把状态变化写回数据库。该时序关系说明系统在运行时具备清晰的职责边界，避免检测线程直接承担过多业务处理逻辑。"),
    ("图3-9 数据库实体关系图", er_diagram, "实体关系图围绕设备、规则、告警、事件和模型治理数据进行抽象。devices表记录摄像头与边缘设备信息，rules表保存生效区域和规则条件，alerts表记录原始告警，incident_cases表在告警基础上形成可处置事件。patrol_tasks、corrective_actions和verification_reviews分别对应巡检、整改和复查环节，model_versions则记录模型版本及发布状态。通过这些实体之间的关联，系统可以从单条识别结果追溯到设备来源、规则来源、处置过程和模型版本，为后续统计分析与责任追踪提供数据基础。"),
    ("图4-6 系统部署示意图", deployment, "部署示意图说明系统在实际运行环境中的物理和逻辑分布。浏览器终端负责访问控制台和显示MJPEG视频流；应用服务器运行FastAPI服务、多摄像头管理器、告警服务和事件服务；算法运行环境加载YOLOv8、ByteTrack、OpenCV和烟火检测模型；数据存储节点保存MySQL数据、截图文件和模型权重；外部服务节点负责SMTP邮件、企业微信和AI接口调用。这样的部署方式能够支持从单机演示逐步扩展到多摄像头、多用户和多通知通道的实际应用场景。"),
    ("图4-7 多摄像头运行管理图", multi_camera, "多摄像头运行管理图反映了本系统在设备接入层的扩展设计。MultiCameraManager负责维护不同设备编号与VideoDetector实例之间的映射关系，每一路摄像头拥有独立的检测线程、帧缓存和视频流输出接口。设备表保存摄像头来源、区域和台账状态，运行态接口则实时返回每一路是否已启动、视频源是否打开以及预览地址。通过这种设计，系统可以同时支持默认摄像头、本地视频源、RTSP视频流和后续扩展设备，并避免所有摄像头共用一个全局检测对象造成的状态混乱。"),
    ("图4-8 模型治理闭环图", model_governance, "模型治理闭环图描述了系统如何处理视觉模型在真实场景中可能出现的误报和漏报。检测结果首先按照置信度进入自动流转或人工复核，人工驳回样本会沉淀到误报反馈池。系统基于反馈统计生成回训批次、训练计划和样本采集任务，随后记录实验指标、执行数据质量检查并进入发布审批。审批通过后，模型版本可以进行正式发布、灰度记录或回滚。该闭环使系统不再依赖一次性训练完成的模型，而是具备持续改进和风险控制能力。"),
    ("图4-9 事件状态转换图", incident_state, "事件状态转换图说明风险事件从产生到关闭的生命周期。低置信度告警首先进入待复核状态，人工确认后转为新建事件；新建事件由责任人认领后进入已认领和处理中状态，完成整改后进入复查阶段；复查通过后事件才可以关闭归档。若复核阶段判定为误报，系统会将其转入误报反馈池，为后续模型优化提供样本依据。通过状态机建模，可以避免事件处理过程中出现跳步、漏处理和责任不清等问题。"),
    ("图5-3 系统测试流程图", test_flow, "系统测试流程图从需求、用例、执行、缺陷、复测和报告六个环节展示测试组织方式。多摄像头接入需要验证启动、停止、预览和运行态返回；违规检测需要验证视频帧推理、置信度、截图和告警入库；事件闭环需要验证从告警到工单再到整改复查的完整链路；模型治理需要验证实验记录、数据质量检查和发布审批。该测试流程能够把功能需求和测试用例建立对应关系，提高测试覆盖的可解释性，也方便在论文中说明系统功能并非只停留在页面展示层。"),
    ("图4-10 组件关系图", component, "组件关系图展示前端、API和核心服务之间的依赖关系。前端组件包括页面路由、视频预览、设备控制、图表渲染和设置中心；API组件负责鉴权、设备、告警、事件和模型等接口；核心服务则由VideoDetector、MultiCameraManager、AlertManager、IncidentScheduler和Notifier等模块组成。核心服务再连接MySQL和外部通知通道。该图能够帮助说明项目代码结构与软件工程分层设计之间的对应关系，避免系统被误解为单个脚本式程序。"),
    ("图4-11 运维维护流程图", maintenance, "运维维护流程图体现系统对高风险维护动作的控制策略。维护请求首先进入dry-run预演阶段，系统会返回候选数据量和预计动作，而不是直接执行。对于普通种子数据和模板补齐等低风险动作，可以直接执行并记录审计；对于历史事件同步等可能影响大量数据的动作，系统要求显式确认标记。执行后，系统会写入maintenance_run、maintenance_preview或maintenance_blocked等审计日志，并通过健康检查接口返回数据库状态和关键表数量。"),
    ("图4-12 区域风险热力计算图", risk_heatmap_logic, "区域风险热力计算图展示了系统从轨迹数据到区域画像的分析过程。轨迹点提供空间位置，事件等级体现风险严重程度，行为标签反映人员停留、徘徊或深度进入等行为特征。系统先对这些数据进行网格化空间聚合，再按照严重级别、样本数量和行为类型计算风险分数，随后提取热点区域并生成巡检任务。该过程将单次告警进一步转化为面向区域管理的风险画像，使平台具备从事后处置走向趋势观察和主动巡检的能力。"),
]


FIGURE_EXTRA_PARAGRAPHS = [
    (
        "从答辩讲解角度看，该图可以作为系统边界说明的入口。讲解时可以先说明系统并不是单一识别脚本，而是由安全管理员、系统管理员、车间班组和外部通知服务共同参与的业务平台。",
        "从功能覆盖角度看，图中的每一个用例都可以在系统中找到对应模块或接口，例如实时监控对应视频流与检测服务，事件处置对应告警和工单闭环，模型版本治理对应模型台账和发布记录。这样可以把需求分析和后续实现章节建立对应关系。",
    ),
    (
        "该图的重点是说明系统为什么需要分层。前端展示层负责交互，业务服务层负责接口与权限，视觉算法层负责高频推理，安全运营层负责告警和处置，数据与外部服务层负责持久化和通知。",
        "这种分层方式能够降低模块之间的耦合度。答辩时可以强调，算法模型即使后续替换为其他权重或其他检测框架，也不会影响前端页面和事件管理流程，体现了系统可维护性和可扩展性。",
    ),
    (
        "功能模块结构图可以支撑论文中的功能需求说明。用户与权限、视频接入、视觉识别、规则判定、安全运营和模型治理六类模块覆盖了从登录、检测到处置和优化的完整链路。",
        "该图也能解释项目工作量的来源。除了目标检测本身，系统还包含多摄像头运行、告警聚合、事件工单、整改复查、模型反馈和审计追踪等工程功能，因此项目不是只完成了一个识别演示页面。",
    ),
    (
        "业务流程图适合用来说明系统的主业务闭环。视频输入经过解码、检测、跟踪、规则联动和告警入库后，进一步转化为可管理的事件工单，最终进入整改、复查和统计分析。",
        "该流程还体现了模型不稳定时的兜底机制。低置信度或人工驳回的结果不会直接丢弃，而是进入误报反馈、样本采集和模型回训链路，为后续模型优化提供数据来源。",
    ),
    (
        "数据流图强调数据在系统内部的流向。原始视频帧、检测结果、规则判定、事件处置和模型反馈并不是孤立存在，而是在多个处理过程和数据存储之间持续流转。",
        "在论文写作中，该图可以和数据库设计部分互相印证。告警与事件库、设备规则库、模型与样本库分别承载不同阶段的数据，使后续查询、统计、审计和回训都有明确的数据基础。",
    ),
    (
        "违规检测处理流程图突出算法链路的完整性。系统没有只调用一次 YOLOv8 推理，而是在推理后加入 ByteTrack、轨迹缓存、时序投票、围栏判定和置信度分层。",
        "该图可以回答模型训练效果不理想时系统是否还能使用的问题。即使单帧模型存在波动，系统仍然通过时间维度确认、人工复核和规则兜底降低误报对业务流程的影响。",
    ),
    (
        "告警联动时序图展示运行时对象之间的调用顺序。摄像头、检测线程、告警管理器、数据库、通知服务和管理员之间的交互关系，说明系统运行时职责划分清晰。",
        "该图的价值在于解释异步联动逻辑。检测线程只负责稳定输出风险结果，告警管理器再负责写库、聚合和工单生成，通知服务负责外部推送，从而避免算法线程承担过多业务逻辑。",
    ),
    (
        "实体关系图可以支撑数据库设计的合理性。设备、规则、告警、事件、整改、复查和模型版本之间形成可追溯的数据链，能够从单条告警回溯到视频源、规则来源和处置结果。",
        "该图也能体现系统的可扩展能力。后续如果增加新的检测类别、新的通知渠道或新的处置流程，只需要在现有实体关系上扩展字段或新增关联表，而不需要推翻整体数据结构。",
    ),
    (
        "部署示意图用于说明系统从开发环境到实际运行环境的组织方式。浏览器终端、应用服务器、算法运行环境、数据存储节点和外部服务节点分别承担不同职责。",
        "答辩时可以结合该图说明系统具备真实部署思路。即使当前以单机或本地环境演示，架构上仍然预留了多摄像头、多用户、数据库持久化和外部通知接入的扩展空间。",
    ),
    (
        "多摄像头运行管理图说明系统已经从单路视频检测扩展到多设备管理。每一路摄像头都有独立的视频源、检测线程和运行状态，避免多个设备共用一个全局检测对象导致状态混乱。",
        "该图还能解释为什么前端需要设备中心和运行态接口。设备中心维护静态台账，运行态接口返回启动状态、视频源状态和预览地址，两者结合后才能真正支撑多摄像头接入。",
    ),
    (
        "模型治理闭环图体现系统对识别模型不确定性的处理方式。低置信度、人工驳回、误报反馈、样本采集、实验记录、发布审批和灰度回滚共同构成模型持续改进流程。",
        "该图可以作为创新点讲解。系统没有把模型看成一次性训练完成的固定文件，而是把模型效果、样本质量和发布风险纳入业务平台管理，提高了视觉识别功能的工程可信度。",
    ),
    (
        "事件状态转换图说明系统对风险事件的生命周期管理。事件从待复核、新建、认领、处理中、已整改、复查通过到关闭归档，需要按照状态顺序流转。",
        "该图可以用于说明系统如何避免处置过程失控。误报会进入样本反馈池，复查不通过会回到补充整改，只有复查通过后才能归档，从流程上保证事件闭环的完整性。",
    ),
    (
        "系统测试流程图将需求、用例、执行、缺陷、复测和报告连接起来。它说明测试不是简单点击页面，而是围绕多摄像头、检测链路、事件闭环和模型治理建立验证关系。",
        "论文中可以用该图支撑测试章节。每类测试都对应一个设计目标，例如接口测试验证后端稳定性，页面测试验证交互一致性，算法链路测试验证识别结果，闭环测试验证业务可用性。",
    ),
    (
        "组件关系图从代码组织角度解释系统结构。前端组件、API 组件和核心服务之间存在明确依赖，核心服务再连接数据库和外部通知通道。",
        "该图可以帮助答辩老师理解代码不是散乱堆叠。页面路由、视频预览、设备控制、告警接口、事件接口和检测服务分别承担不同职责，便于维护、测试和后续扩展。",
    ),
    (
        "运维维护流程图说明系统考虑了运行维护风险。维护动作先经过 dry-run 预演，再进行风险识别和确认，执行后写入审计记录并触发健康检查。",
        "该图可以体现工程项目的严谨性。对于历史事件同步、数据补齐等可能影响大量数据的操作，系统不直接执行，而是要求显式确认并保留日志，降低误操作风险。",
    ),
    (
        "区域风险热力计算图展示系统从单点告警走向区域治理的思路。轨迹点、事件等级和行为标签经过空间聚合后，可以形成热点区域和巡检任务。",
        "该图可以作为实用性扩展说明。管理人员不仅能看到某一次告警，还能观察哪些区域长期风险较高，从而调整巡检频率、围栏规则和现场管理策略。",
    ),
]


SUPPLEMENT_PARAGRAPHS = [
    (
        "从软件工程论文写作角度看，系统建模图的作用不只是辅助说明界面功能，而是要把系统为什么这样设计、各模块如何协作、数据如何流动以及异常场景如何处理讲清楚。"
        "本系统早期形态主要围绕视频检测、告警保存和前端展示展开，后续逐步补充了多摄像头接入、事件工单、整改复查、模型反馈和运维维护等平台化能力。"
        "因此在论文论证中，需要把系统定位从单一目标检测应用提升为面向车间安全监管的综合业务系统。"
        "用例图用于界定参与者和业务边界，分层架构图用于说明前端、服务端、算法端和数据端的职责，数据流图和实体关系图用于支撑数据库设计，时序图和状态图用于解释运行过程中的动态行为。"
        "这些图之间并不是相互割裂的装饰性材料，而是共同构成需求分析、总体设计、详细设计、实现和测试章节之间的证据链。"
    ),
    (
        "在需求分析层面，系统面对的实际问题包含实时识别、风险提醒、处置追踪和历史追溯四类。"
        "实时识别要求系统能够稳定接入摄像头或视频文件，并对安全帽、工服、烟火和危险区域行为进行检测；风险提醒要求系统在识别结果达到触发条件后及时生成告警，而不是只在画面上显示检测框；处置追踪要求告警能够升级为事件，支持认领、整改、复查和关闭；历史追溯则要求截图、时间、设备、区域、规则和状态能够持久化保存。"
        "这些需求共同决定了系统必须采用分层结构和数据驱动方式，而不能把所有逻辑写在视频循环中。"
        "因此论文中的需求分析需要强调，视觉算法只是风险发现环节，真正体现工程完整性的部分在于后续的业务流转、数据沉淀和管理闭环。"
    ),
    (
        "在总体架构层面，系统将浏览器端、FastAPI服务端、视觉检测线程、数据库和外部通知服务进行分离。"
        "浏览器端负责展示实时监控、设备台账、事件列表、统计图表和设置项，避免在前端保存敏感业务状态；FastAPI服务端负责接口鉴权、请求分发、参数校验和业务编排，是系统的控制中心；视觉检测线程负责高频的视频帧读取和模型推理，与普通HTTP请求解耦，防止长时间推理阻塞业务接口；数据库负责保存长期数据，支撑统计分析和审计追踪；通知服务负责把高风险事件推送给管理人员。"
        "这种架构将高频计算、低频管理和长期存储拆开，能够更好地解释系统为什么具备扩展性，也便于后续接入更多摄像头或替换模型权重。"
    ),
    (
        "在详细设计层面，多摄像头接入是系统从演示程序走向平台化的重要标志。"
        "如果只使用一个全局检测对象，系统虽然可以显示默认摄像头画面，但无法真正表达不同设备的运行状态、视频源、所属区域和告警来源。"
        "多摄像头管理器的设计把设备编号与检测实例建立映射关系，每一路摄像头都拥有独立的视频源、检测线程、帧缓存和预览接口。"
        "设备表保存台账状态，运行态接口返回当前是否已启动、视频源是否打开和启动时间。"
        "这样设计以后，论文中就可以把设备管理分为静态台账和动态运行两部分：静态台账回答系统配置了哪些设备，动态运行回答哪些设备正在工作、哪些视频源不可用以及哪些设备可以预览。"
    ),
    (
        "在算法处理层面，系统没有把模型输出直接等同于最终告警，而是在模型推理之后加入了跟踪、时序平滑、电子围栏和置信度分层。"
        "目标检测模型负责给出候选类别和置信度，ByteTrack负责在连续帧中维持目标ID，时序平滑负责通过滑动窗口投票降低类别抖动，电子围栏负责把风险判断限定在具体区域，置信度分层负责决定事件是自动流转还是进入人工复核。"
        "这一处理链条符合工业视觉场景中对稳定性的要求，因为真实车间中存在遮挡、光照变化、目标尺度小和短时误检等问题。"
        "论文中可以把该设计作为系统实用性的核心论证：模型能力固然重要，但系统不会假设模型永远正确，而是通过工程规则降低误报对业务闭环的影响。"
    ),
    (
        "在事件管理层面，系统将原始告警和事件工单区分开来。"
        "原始告警更接近检测结果，记录时间、截图、设备、类别和描述；事件工单则面向管理处置，包含状态、严重等级、责任人、处置意见、整改动作、复查结果和关闭时间。"
        "这种区分可以避免每一次瞬时检测都变成需要人工处理的工单，也便于对短时间内同一区域、同类型风险进行聚合和升级。"
        "当火焰与烟雾同时出现，或者同一区域连续出现多次安全防护违规时，系统可以根据规则自动提升风险等级。"
        "这说明系统的价值不止在于发现问题，还在于帮助管理人员判断问题的紧急程度和处置优先级。"
    ),
    (
        "在数据库设计层面，表结构围绕设备、规则、告警、事件、整改、复查、模型和审计八类数据展开。"
        "设备表解决视频源和区域归属问题，规则表解决告警条件和适用范围问题，告警表保存检测结果，事件表保存业务闭环状态，整改表和复查表保存后续处置过程，模型版本表和实验记录表支撑模型治理，审计表则记录关键操作。"
        "这些数据之间存在清晰的主外键或逻辑关联：告警来源于设备和规则，事件来源于告警，整改和复查依附事件，模型版本与实验记录共同支撑发布审批。"
        "论文中通过实体关系图说明这些关系，可以使数据库设计从字段罗列提升为业务关系建模。"
    ),
    (
        "在模型治理层面，系统考虑了视觉识别模型训练效果可能不稳定的问题。"
        "实际应用中，模型可能受到数据集规模、摄像头角度、光照条件、遮挡情况和类别相似度影响，出现误报或漏报。"
        "因此系统设置人工复核队列，将低置信度事件交给管理员判断；被驳回的结果进入误报反馈池，进一步生成统计诊断、回训批次、训练计划和样本采集任务。"
        "当新模型完成训练后，还需要通过实验记录、数据质量检查和发布审批才能上线，并保留灰度发布与回滚记录。"
        "这一闭环体现了软件工程中持续迭代和风险控制思想，也能回答答辩中关于“模型训练不好怎么办”的问题。"
    ),
    (
        "在运维维护层面，系统加入了健康检查、维护预演、高风险确认和审计留痕。"
        "健康检查接口用于返回数据库连接状态、关键表数量和启动维护开关，便于快速判断平台是否正常运行；维护预演用于在执行历史同步等动作前先返回候选数据量，避免误操作直接影响大量记录；高风险确认要求调用方明确传入确认标记，防止一次请求造成不可预期的数据变化；审计留痕则记录操作者、动作类型、目标对象和详细参数。"
        "这些设计虽然不属于目标检测算法本身，却是工程系统可维护性的重要组成部分。"
        "在论文中加入该部分，可以体现系统不仅能演示功能，还具备基本的运行管理意识。"
    ),
    (
        "在测试设计层面，系统需要覆盖接口、页面、算法链路和业务闭环四类测试。"
        "接口测试关注登录鉴权、设备启停、告警查询、事件更新、模型切换和维护动作是否返回正确结果；页面测试关注按钮、表格、图表和视频预览是否能够与后端接口一致；算法链路测试关注检测结果、截图保存、置信度分层和时序平滑是否按预期工作；业务闭环测试关注告警是否能形成事件，事件是否能进入整改和复查，审计日志是否能记录关键操作。"
        "这些测试内容与系统功能模块一一对应，能够支撑论文第五章的测试分析，使测试部分不只是简单列出“通过”，而是说明每类测试验证了哪一项设计目标。"
    ),
    (
        "综合来看，本系统的软件工程价值主要体现在三个方面。"
        "第一，系统采用分层架构和模块化设计，把前端展示、接口服务、算法推理、数据存储和外部通知分离，便于理解和维护。"
        "第二，系统把视觉识别结果转化为告警、事件、整改、复查、评分和模型反馈，形成了从感知到管理的闭环。"
        "第三，系统在多摄像头接入、模型治理和运维审计方面预留了扩展能力，使项目不再局限于单路摄像头的演示场景。"
        "因此，在论文和答辩中可以将系统定位为“面向车间安全监管的智能视觉运营平台”，而不是简单的YOLO检测网页。"
        "这种定位更符合软件工程论文对需求分析、系统设计、实现验证和工程完整性的要求。"
    ),
    (
        "在接口设计方面，系统采用REST风格组织主要业务能力。"
        "登录接口负责生成访问令牌，后续平台类接口统一通过Authorization头进行鉴权；设备接口提供设备台账查询、新增、状态更新、运行启动、运行停止和独立视频流访问；告警接口负责历史告警和统计信息查询；事件接口负责事件列表、状态更新、处置意见、复查与责任链查询；模型接口负责模型版本同步、实验记录、发布审批、灰度记录和回滚；维护接口则提供健康检查、预演执行和审计查询。"
        "这种接口划分与前端页面基本一一对应，使前端不需要理解数据库结构，只需要按照业务动作调用接口。"
        "同时，接口层对参数范围、枚举状态和高风险动作进行限制，可以减少错误输入对系统运行造成的影响。"
    ),
    (
        "在前端交互方面，系统采用控制台式页面组织方式，而不是单纯的视频展示页面。"
        "指挥总览用于展示设备数量、告警趋势、事件状态和高风险区域，使用户进入系统后能够快速获得整体态势；实时监控页面负责显示默认摄像头和电子围栏交互；设备中心页面负责维护摄像头台账，并显示每路设备的运行态、画面打开状态和预览入口；事件处置页面用于处理从告警升级而来的工单；系统设置页面则提供模型切换、阈值配置、通知设置和审计查看。"
        "这种交互组织符合安全监管平台的使用习惯，能够支持用户在监控、处置、统计和维护之间快速切换。"
    ),
    (
        "在异常处理方面，系统对视频源不可用、模型文件缺失、数据库连接变慢和外部通知失败等情况进行了分层处理。"
        "视频源不可用时，多摄像头运行态会显示运行实例已启动但capture_open为false，便于区分“没有启动”和“源无法打开”；模型文件缺失时，模型切换接口会返回错误，避免系统切到不可用权重；数据库启动阶段设置了schema标记和启动维护开关，减少每次冷启动都执行全量迁移的风险；通知失败不会阻断告警入库和事件生成，而是通过日志输出供后续排查。"
        "这些异常处理策略使系统在演示和实际运行中都更容易定位问题，也体现了工程实现的稳健性。"
    ),
    (
        "在安全性设计方面，系统虽然属于毕业设计项目，但仍然保留了基本的访问控制和操作留痕。"
        "平台接口默认要求Bearer Token，避免未登录用户直接调用设备、事件和模型治理接口；视频流接口考虑到浏览器img标签难以携带自定义请求头，采用页面内受控访问方式，并把真正敏感的配置、维护和写入动作放在受鉴权接口之后；审计日志记录设备启动、模型切换、维护动作、事件状态更新等关键操作。"
        "对于高风险维护动作，系统要求先dry-run预演，再通过confirm_high_risk显式确认。"
        "这种设计能够在不引入复杂权限系统的情况下，满足毕业设计阶段对安全性和可追溯性的基本要求。"
    ),
    (
        "在可扩展性方面，系统的多摄像头管理、模型治理和事件闭环都采用了可增长的设计方式。"
        "新增摄像头时，只需要在设备台账中写入设备编号、视频源和区域信息，然后通过运行接口启动对应检测实例；新增检测模型时，可以在模型版本台账中维护权重路径和指标，并通过发布审批决定是否启用；新增事件处置流程时，可以在整改、复查、培训卡或预案模板基础上继续扩展字段和状态。"
        "这些扩展点说明系统不是把所有功能固定死在页面上，而是通过设备、规则、模型和事件数据驱动业务行为。"
        "论文中强调这一点，有助于说明系统具备继续迭代的工程基础。"
    ),
    (
        "在论文呈现方面，图文关系需要保持一致。"
        "用例图对应需求分析，架构图和模块图对应总体设计，数据流图和实体关系图对应数据设计，检测流程图和时序图对应关键模块实现，部署图、多摄像头运行图和维护流程图对应工程部署与运行管理，测试流程图对应实验与测试章节。"
        "这样安排以后，每一张图都能在正文中找到解释依据，正文中的关键设计也能通过图示获得支撑。"
        "相比只放训练曲线和界面截图，这种图文组织方式更接近软件工程论文的表达习惯，也更容易在答辩时形成清晰叙事：先讲需求，再讲架构，然后讲数据、算法、业务闭环、运行治理和测试验证。"
    ),
    (
        "在性能与资源使用方面，系统采用后台线程持续处理视频帧，前端通过MJPEG流获取最新画面，避免浏览器频繁请求单帧图片造成额外开销。"
        "多摄像头场景下，每一路视频源拥有独立检测实例，能够隔离某一路视频读取失败对其他设备的影响。"
        "对于真实部署而言，系统还可以根据硬件条件决定是否所有摄像头同时启用深度学习推理，或者只对高风险区域摄像头开启完整检测链路。"
        "在论文中说明这一点，可以体现系统对算力消耗、实时性和扩展规模之间关系的考虑。"
    ),
    (
        "在可维护性方面，系统把数据库初始化、启动维护、历史同步和高风险操作从普通业务请求中区分出来，并提供独立脚本与接口。"
        "日常启动时系统优先检查schema标记，避免每次启动都执行大量建表和迁移动作；需要补齐结构或历史数据时，可以通过初始化脚本或维护接口显式触发。"
        "这种做法降低了启动失败概率，也使后续排查更有边界。"
        "对于毕业设计项目而言，可维护性往往容易被忽略，但它能体现作者不仅关注功能是否实现，也关注系统长期运行时是否容易定位问题和恢复状态。"
    ),
    (
        "在答辩表达方面，可以围绕三条主线组织讲解。"
        "第一条是视觉识别主线，从YOLOv8、CBAM、P2小目标检测头、ByteTrack和时序平滑讲到违规检测结果；第二条是安全运营主线，从告警入库、事件工单、整改复查、责任追踪和区域风险画像讲到管理闭环；第三条是工程治理主线，从多摄像头接入、运维审计、模型版本、发布审批和回滚记录讲到平台可扩展性。"
        "这三条主线分别回答“系统能不能识别”“识别后怎么管理”“系统后续怎么维护和迭代”三个问题，使论文和系统演示具有更强的完整性。"
    ),
    (
        "当然，系统仍然存在可以继续完善的边界。"
        "例如，多摄像头接入已经具备运行管理和独立预览能力，但在大规模摄像头并发情况下仍需要进一步考虑GPU资源调度、推理队列和异常重连策略；模型治理已经覆盖误报反馈、训练计划和发布审批，但自动化训练流水线仍可进一步与实际标注工具和训练平台结合；事件闭环已经支持整改复查，但如果进入真实企业应用，还需要更细粒度的角色权限、部门组织结构和移动端消息确认。"
        "在论文中主动说明这些边界，可以体现系统设计的客观性，也为未来工作提供自然延伸方向。"
    ),
    (
        "因此，本文补充的软件工程建模图集并不是对原有内容的简单堆叠，而是对系统需求、结构、流程、数据、部署、治理和测试的系统化表达。"
        "这些图示和说明共同支撑了论文的工程完整性，使读者能够从不同角度理解系统的设计依据和实现路径。"
    ),
    (
        "后续验收时，可以按照图示关系逐项检查：先检查用例是否都有对应页面或接口，再检查接口是否能够驱动数据库状态变化，随后检查告警、事件、整改、复查和审计是否形成连续记录，最后检查模型版本和多摄像头运行状态是否能够被查询和回溯。"
        "这种按模型图反向验收的方式，有助于保证论文描述、系统实现和现场演示保持一致，也便于教师快速理解系统工作量和工程价值，体现完整。"
    ),
]


def generate_diagrams():
    DIAGRAM_DIR.mkdir(parents=True, exist_ok=True)
    for old_png in DIAGRAM_DIR.glob("*.png"):
        old_png.unlink()
    paths = []
    for _, fn, _ in DIAGRAMS:
        paths.append(fn())
    return paths


def set_run(run, size=12, bold=False, font_name="宋体"):
    run.font.name = font_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    run.font.size = Pt(size)
    run.bold = bold


def insert_after(paragraph: Paragraph, text="", style=None):
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    p = Paragraph(new_p, paragraph._parent)
    if style:
        p.style = style
    if text:
        r = p.add_run(text)
        set_run(r, size=12)
    return p


def add_text_after(anchor: Paragraph, text: str, first_indent=True):
    p = insert_after(anchor, "")
    p.paragraph_format.line_spacing = 1.5
    if first_indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    r = p.add_run(text)
    set_run(r, size=12)
    return p


def add_paragraphs_after(anchor: Paragraph, paragraphs):
    for paragraph in paragraphs:
        text = str(paragraph).strip()
        if text:
            anchor = add_text_after(anchor, text)
    return anchor


def heading_level(paragraph: Paragraph):
    style_name = paragraph.style.name if paragraph.style else ""
    if style_name.startswith("Heading "):
        value = style_name.replace("Heading ", "").strip()
        return int(value) if value.isdigit() else None
    if style_name.startswith("标题 "):
        value = style_name.replace("标题 ", "").strip()
        return int(value) if value.isdigit() else None
    return None


def content_paragraphs(paragraphs):
    items = []
    for paragraph in paragraphs:
        text = paragraph.text.strip()
        if not text or text.startswith(("图", "表")):
            continue
        if (paragraph.style.name if paragraph.style else "").lower().startswith("toc"):
            continue
        items.append(paragraph)
    return items


def enrich_existing_sections(doc: Document):
    paragraphs = list(doc.paragraphs)
    headings = [(idx, p, heading_level(p)) for idx, p in enumerate(paragraphs)]
    headings = [(idx, p, level) for idx, p, level in headings if level is not None]
    ranges = []
    for pos, (idx, paragraph, level) in enumerate(headings):
        text = paragraph.text.strip()
        prefix = next((key for key in SECTION_ENRICHMENTS if text.startswith(key)), None)
        if not prefix or level != 2:
            continue
        end = len(paragraphs)
        for next_idx, _, next_level in headings[pos + 1 :]:
            if next_level <= level:
                end = next_idx
                break
        section_paragraphs = paragraphs[idx + 1 : end]
        body_count = len(content_paragraphs(section_paragraphs))
        needed = max(0, 3 - body_count)
        if needed:
            anchor = next((p for p in reversed(section_paragraphs) if p.text.strip()), paragraph)
            ranges.append((anchor, SECTION_ENRICHMENTS[prefix][:needed]))

    for anchor, extras in reversed(ranges):
        add_paragraphs_after(anchor, extras)


def description_paragraphs(desc: str, extras=()):
    sentences = [part.strip() for part in str(desc).split("。") if part.strip()]
    paragraphs = []
    if len(sentences) >= 3:
        paragraphs.append("。".join(sentences[:2]) + "。")
        paragraphs.append("。".join(sentences[2:]) + "。")
    else:
        paragraphs.append(str(desc).strip())
    paragraphs.extend(extras)
    return paragraphs


def add_caption_after(anchor: Paragraph, caption: str):
    p = insert_after(anchor, "")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing = 1.0
    r = p.add_run(caption)
    set_run(r, size=12)
    return p


def add_picture_after(anchor: Paragraph, path: Path):
    p = insert_after(anchor, "")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing = 1.0
    p.add_run().add_picture(str(path), width=Cm(15.2))
    return p


def normalize_caption_runs(doc: Document):
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if not text.startswith("图"):
            continue
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in paragraph.runs:
            set_run(run, size=12, bold=False, font_name="宋体")


def insert_diagram_section(doc: Document, paths: list[Path]):
    target = None
    anchor = None
    previous = None
    for p in doc.paragraphs:
        style_name = p.style.name if p.style else ""
        if p.text.strip().startswith("第四章") and style_name in ("Heading 1", "标题 1"):
            target = p
            anchor = previous
            break
        previous = p
    if target is None:
        anchor = doc.paragraphs[-1]
    if anchor is None:
        anchor = doc.paragraphs[-1]
    heading = insert_after(anchor, "3.6 软件工程建模与系统扩展设计", "Heading 2")
    heading.paragraph_format.line_spacing = 1.5
    heading.runs[0].text = "3.6 软件工程建模与系统扩展设计"
    set_run(heading.runs[0], size=14, bold=True, font_name="黑体")
    anchor = heading

    intro_paragraphs = (
        "在软件工程类论文中，系统建模图不仅用于展示最终界面或运行结果，更重要的是说明需求边界、功能分解、数据流向、模块职责、部署方式以及运行维护机制。"
        "这些内容能够把系统从单一功能说明提升到工程设计论证，使读者理解系统为什么这样划分模块、为什么需要数据闭环以及为什么需要运行维护机制。",
        "本系统在目标检测基础上进一步加入多摄像头接入、告警聚合、事件工单、复查验收、模型治理和运维审计等能力，因此需要通过多种建模视角描述系统的工程结构。"
        "这些建模图分别对应需求分析、总体架构、详细设计、数据库设计、部署设计、运维设计和测试设计，能够形成较完整的软件工程证据链。",
        "以下图示均采用白底黑线形式绘制，图内不设置题名，题名统一放置在论文图注中。"
        "图中文字按宋体小四风格处理，不使用加粗效果，以满足论文中黑白打印、图文分离和版式统一的要求。",
    )
    anchor = add_paragraphs_after(anchor, intro_paragraphs)

    for (caption, _, desc), path, extras in zip(DIAGRAMS, paths, FIGURE_EXTRA_PARAGRAPHS):
        pic = add_picture_after(anchor, path)
        cap = add_caption_after(pic, caption)
        anchor = add_paragraphs_after(cap, description_paragraphs(desc, extras))

    heading2 = insert_after(anchor, "3.7 软件工程设计论证补充", "Heading 2")
    heading2.paragraph_format.line_spacing = 1.5
    heading2.runs[0].text = "3.7 软件工程设计论证补充"
    set_run(heading2.runs[0], size=14, bold=True, font_name="黑体")
    anchor = heading2
    for paragraph in SUPPLEMENT_PARAGRAPHS:
        anchor = add_text_after(anchor, paragraph)


def update_figure_catalog(doc: Document):
    last_fig = None
    for p in doc.paragraphs:
        if p.text.strip().startswith("图5-2"):
            last_fig = p
            break
    if not last_fig:
        return
    anchor = last_fig
    for caption, _, _ in DIAGRAMS:
        p = insert_after(anchor, caption)
        p.paragraph_format.line_spacing = 1.5
        anchor = p


def update_text_catalog_cache(doc: Document):
    anchor = None
    for p in doc.paragraphs:
        style_name = p.style.name if p.style else ""
        if style_name == "toc 2" and p.text.strip().startswith("3.5 数据库设计"):
            anchor = p
            break
    if anchor is None:
        return
    for text, page in [
        ("3.6 软件工程建模与系统扩展设计", "13"),
        ("3.7 软件工程设计论证补充", "14"),
    ]:
        p = insert_after(anchor, "", anchor.style)
        p.paragraph_format.line_spacing = 1.5
        r = p.add_run(f"{text}\t{page}")
        set_run(r, size=12, font_name="宋体")
        anchor = p


def mark_fields_update_on_open(doc: Document):
    settings = doc.settings.element
    update_fields = settings.find(qn("w:updateFields"))
    if update_fields is None:
        update_fields = OxmlElement("w:updateFields")
        settings.append(update_fields)
    update_fields.set(qn("w:val"), "true")


def count_chars(doc: Document):
    texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return sum(len(t.replace(" ", "")) for t in texts)


def normalize_docx_media(docx_path: Path):
    tmp_path = docx_path.with_name(f"{docx_path.stem}_media.tmp.docx")
    with ZipFile(docx_path, "r") as zin, ZipFile(tmp_path, "w", ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            lower_name = item.filename.lower()
            if lower_name.startswith("word/media/") and lower_name.endswith(".png"):
                media_name = Path(item.filename).name
                replacement_name = DOCX_MEDIA_REPLACEMENTS.get(media_name)
                if replacement_name:
                    data = (DIAGRAM_DIR / replacement_name).read_bytes()
                elif media_name in DOCX_MEDIA_TITLE_STRIP:
                    data = strip_chart_titles_and_to_black_white(data)
                else:
                    data = image_to_black_white_png_bytes(data)
            zout.writestr(item, data)
    shutil.move(str(tmp_path), str(docx_path))


def main():
    paths = generate_diagrams()
    shutil.copy2(SRC, OUT_ASCII)
    doc = Document(OUT_ASCII)
    update_figure_catalog(doc)
    update_text_catalog_cache(doc)
    enrich_existing_sections(doc)
    insert_diagram_section(doc, paths)
    normalize_caption_runs(doc)
    mark_fields_update_on_open(doc)
    doc.save(OUT_ASCII)
    normalize_docx_media(OUT_ASCII)
    shutil.copy2(OUT_ASCII, OUT_DOCX)
    final_doc = Document(OUT_ASCII)
    print("diagram_count", len(paths))
    print("output_ascii", OUT_ASCII)
    print("output_cn", OUT_DOCX)
    print("non_space_chars", count_chars(final_doc))
    print("inline_shapes", len(final_doc.inline_shapes))


if __name__ == "__main__":
    main()
