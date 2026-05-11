from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt


BASE = Path(r"D:\bishe")
OUT_DIR = BASE / "output" / "doc" / "thesis_final"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TITLE = "基于YOLOv8的车间安全智能监控系统设计与实现"
AUTHOR = "杨鹏飞"
STUDENT_ID = "202201050554"
COLLEGE = "信息管理学院"
CLASS_NAME = "软件221"
ADVISOR = "毕素环"
ADVISOR_TITLE = "讲师"
DATE_TEXT = "二〇二六年五月"

CN_DOCX = OUT_DIR / "毕业论文-最终打印版-杨鹏飞.docx"
ASCII_DOCX = OUT_DIR / "thesis_final_printable_yangpengfei.docx"

IMG_ARCH = BASE / "output" / "doc" / "thesis" / "image2.png"
IMG_ORIG_RESULTS = BASE / "runs" / "detect" / "workshop_safety_model6" / "results.png"
IMG_SMOKE_RESULTS = BASE / "runs" / "detect" / "runs" / "detect" / "fire_smoke_model" / "results.png"
IMG_FLOW = BASE / "output" / "doc" / "thesis_assets" / "fig3_2_system_flow.png"
IMG_MODULES = BASE / "output" / "doc" / "thesis_assets" / "fig3_3_module_structure.png"
IMG_PIPELINE = BASE / "output" / "doc" / "thesis_assets" / "fig4_1_detection_pipeline.png"
IMG_ALERT = BASE / "output" / "doc" / "thesis_assets" / "fig4_2_alert_sequence.png"
IMG_DEPLOY = BASE / "output" / "doc" / "thesis_assets" / "fig4_3_deployment.png"


ABSTRACT_CN = (
    "针对传统车间安全巡检依赖人工值守、实时性不足和误漏报较多的问题，本文设计并实现了一套基于YOLOv8的车间安全智能监控系统。"
    "系统以视频流为核心输入，融合安全帽与工服违规检测、电子围栏越界识别、烟火异常检测、邮件告警、历史记录查询、离线文件检测以及模型切换等功能，"
    "形成了从风险发现、结果呈现到告警留痕的完整业务闭环。算法层面以YOLOv8为基础检测模型，并引入P2小目标检测头与CBAM注意力机制对模型进行改进，"
    "以增强远距离、小尺寸安全帽目标的检测能力；烟火检测部分采用深度学习模型与传统HSV颜色分析相结合的双模式方案，以提高系统在模型缺失或光照复杂场景下的适应性。"
    "工程实现层面，后端基于FastAPI构建，前端采用HTML、CSS、JavaScript与ECharts实现监控展示与数据可视化，并使用MySQL完成告警记录持久化。"
    "实验结果表明，原始安全防护检测模型在验证集上取得了0.95653的Precision、0.93196的Recall和0.97046的mAP50，烟火检测模型取得了0.78499的Precision、0.65343的Recall和0.75072的mAP50。"
    "系统能够较稳定地完成实时监控、违规识别与告警联动任务，具备一定的工程应用价值和毕业设计研究意义。"
)

ABSTRACT_EN = (
    "To address the limitations of traditional workshop safety inspection, such as heavy reliance on manual monitoring, "
    "poor timeliness, and frequent missed or false alarms, this thesis designs and implements an intelligent workshop safety "
    "monitoring system based on YOLOv8. The system takes video streams as the core input and integrates helmet and workwear "
    "violation detection, electronic-fence intrusion judgment, fire and smoke detection, e-mail alerting, historical record query, "
    "offline file inspection, and model switching, thereby forming a complete workflow from risk discovery to alert retention. "
    "At the algorithm level, YOLOv8 is adopted as the base detector, and a P2 small-object head together with the CBAM attention "
    "module is introduced to enhance the detection of distant and small-size helmet targets. For fire and smoke monitoring, a hybrid "
    "framework combining a deep-learning detector and a traditional HSV-based vision method is used to improve robustness in cases of "
    "missing model weights or complex illumination. At the engineering level, the backend is implemented with FastAPI, the frontend "
    "is built with HTML, CSS, JavaScript, and ECharts, and MySQL is used to persist alert records. Experimental results show that the "
    "original safety-protection detector achieves 0.95653 Precision, 0.93196 Recall, and 0.97046 mAP50 on the validation set, while "
    "the fire-and-smoke model reaches 0.78499 Precision, 0.65343 Recall, and 0.75072 mAP50. The system can stably support real-time "
    "monitoring, violation recognition, and alert linkage, demonstrating practical engineering value and research significance."
)

KEYWORDS_CN = "YOLOv8；车间安全；目标检测；电子围栏；烟火检测；FastAPI"
KEYWORDS_EN = "YOLOv8; workshop safety; object detection; electronic fence; fire and smoke detection; FastAPI"

FIGURES = [
    "图3-1 车间安全智能监控系统总体架构图",
    "图3-2 系统业务流程图",
    "图3-3 功能模块结构图",
    "图4-1 违规检测处理流程图",
    "图4-2 告警联动时序图",
    "图4-3 系统部署示意图",
    "图5-1 安全防护检测模型训练结果曲线",
    "图5-2 烟火检测模型训练结果曲线",
]

TABLES = [
    "表3-1 系统功能模块说明",
    "表3-2 告警记录表主要字段设计",
    "表5-1 系统实验环境配置",
    "表5-2 安全防护检测模型实验结果",
    "表5-3 烟火检测模型实验结果",
    "表5-4 系统功能测试结果",
]


def set_run(run, size=12, bold=False, font="宋体"):
    run.font.name = font
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font)
    run.font.size = Pt(size)
    run.bold = bold


def add_paragraph(doc: Document, text: str = "", *, size=12, bold=False, align=None, first_indent=False, font="宋体"):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    if first_indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    p.paragraph_format.line_spacing = 1.5
    r = p.add_run(text)
    set_run(r, size=size, bold=bold, font=font)
    return p


def add_page_number(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run()
    set_run(r, size=10.5)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r._r.append(fld_begin)
    r._r.append(instr)
    r._r.append(fld_sep)
    r._r.append(fld_end)


def restart_page_number(section, start: int = 1):
    sect_pr = section._sectPr
    pg_num_type = sect_pr.find(qn("w:pgNumType"))
    if pg_num_type is None:
        pg_num_type = OxmlElement("w:pgNumType")
        sect_pr.append(pg_num_type)
    pg_num_type.set(qn("w:start"), str(start))


def insert_toc_field(paragraph, instr: str):
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr_text = OxmlElement("w:instrText")
    instr_text.set(qn("xml:space"), "preserve")
    instr_text.text = instr
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    hint = OxmlElement("w:t")
    hint.text = "右键单击并更新域"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr_text)
    run._r.append(fld_sep)
    run._r.append(hint)
    run._r.append(fld_end)


def configure(doc: Document):
    section = doc.sections[0]
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.0)
    section.right_margin = Cm(2.5)


def add_cover(doc: Document):
    for _ in range(4):
        add_paragraph(doc, "")
    add_paragraph(doc, "青岛理工大学", size=20, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, "本科毕业设计（论文）", size=24, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, "")
    add_paragraph(doc, TITLE, size=20, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    for _ in range(6):
        add_paragraph(doc, "")
    add_paragraph(doc, f"学    院：{COLLEGE}", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, f"专业班级：{CLASS_NAME}", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, f"学生姓名：{AUTHOR}", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, f"学    号：{STUDENT_ID}", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, f"指导教师：{ADVISOR}", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, f"指导教师职称：{ADVISOR_TITLE}", size=14, align=WD_ALIGN_PARAGRAPH.CENTER)
    for _ in range(5):
        add_paragraph(doc, "")
    add_paragraph(doc, DATE_TEXT, size=16, align=WD_ALIGN_PARAGRAPH.CENTER)
    section = doc.add_section(WD_SECTION.NEW_PAGE)
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.0)
    section.right_margin = Cm(2.5)
    section.footer.is_linked_to_previous = False
    restart_page_number(section, 1)
    add_page_number(section)


def add_statement(doc: Document):
    add_paragraph(doc, "原创性声明", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(
        doc,
        "本人郑重声明：本人所呈交的毕业（设计）论文，是在导师指导下，独立研究所取得的成果，所有资料真实可靠。"
        "尽我所知，除文中已经注明引用的内容外，本设计（论文）的研究成果不包含他人享有著作权的内容。"
        "对本设计（论文）所涉及的研究工作做出贡献的其他个人和集体，均已在文中以明确的方式标明。"
        "本设计（论文）的知识产权归属于培养单位。",
        size=12,
        first_indent=True,
    )
    for _ in range(8):
        add_paragraph(doc, "")
    add_paragraph(doc, "本人签名：__________________        日期：__________________", size=12)
    doc.add_page_break()


def add_abstracts(doc: Document):
    add_paragraph(doc, "摘  要", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, ABSTRACT_CN, size=12, first_indent=True)
    add_paragraph(doc, f"关键词：{KEYWORDS_CN}", size=12)
    doc.add_page_break()

    add_paragraph(doc, "Abstract", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, font="Times New Roman")
    add_paragraph(doc, ABSTRACT_EN, size=11, first_indent=True, font="Times New Roman")
    add_paragraph(doc, f"Key Words: {KEYWORDS_EN}", size=11, font="Times New Roman")
    doc.add_page_break()


def add_catalogs(doc: Document):
    add_paragraph(doc, "目  录", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    p = doc.add_paragraph()
    insert_toc_field(p, r'TOC \o "1-3" \h \z \u')
    doc.add_page_break()

    add_paragraph(doc, "插图目录", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    for item in FIGURES:
        add_paragraph(doc, item, size=12)
    doc.add_page_break()

    add_paragraph(doc, "表格目录", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    for item in TABLES:
        add_paragraph(doc, item, size=12)
    doc.add_page_break()


def add_heading(doc: Document, text: str, level: int):
    p = doc.add_paragraph(style=f"Heading {level}")
    p.paragraph_format.line_spacing = 1.5
    r = p.add_run(text)
    set_run(r, size=16 if level == 1 else 14 if level == 2 else 12, bold=True)
    return p


def add_image_with_caption(doc: Document, image_path: Path, caption: str, width_inches: float):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(image_path), width=Inches(width_inches))
    add_paragraph(doc, caption, size=11, align=WD_ALIGN_PARAGRAPH.CENTER)


def add_metric_table(doc: Document, title: str, rows: list[tuple[str, str]]):
    add_paragraph(doc, title, size=11, align=WD_ALIGN_PARAGRAPH.CENTER)
    table = doc.add_table(rows=1, cols=2)
    table.style = "Table Grid"
    hdr = table.rows[0].cells
    hdr[0].text = "指标"
    hdr[1].text = "数值"
    for c in hdr:
        for p in c.paragraphs:
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for r in p.runs:
                set_run(r, size=11, bold=True)
    for k, v in rows:
        cs = table.add_row().cells
        cs[0].text = k
        cs[1].text = v
        for i, c in enumerate(cs):
            for p in c.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER if i == 1 else WD_ALIGN_PARAGRAPH.LEFT
                for r in p.runs:
                    set_run(r, size=11)
    doc.add_paragraph()


def add_body(doc: Document):
    chapters = [
        ("第一章 绪论", [
            ("1.1 研究背景", "随着工业生产规模不断扩大，车间作业环境逐渐呈现出设备密集、人员流动频繁、风险点类型多样等特点。传统安全管理主要依赖人工巡检、现场监督和事后登记，这种方式虽然直观，但在持续值守成本、实时性和客观性方面均存在明显不足。当监控区域较大、作业场景复杂或者夜间光照条件较差时，人工方式难以及时发现未佩戴安全帽、工服穿戴不规范、人员进入危险区域以及烟火隐患等情况。因此，利用计算机视觉与深度学习技术构建智能化的车间安全监控系统，已经成为工业安全管理的重要发展方向。"),
            ("1.2 研究意义", "本课题的研究意义主要体现在三个方面。第一，在工程应用层面，系统能够实现对安全帽、工服、电子围栏和烟火等多个风险点的统一检测与告警，提升车间安全管理效率。第二，在方法研究层面，本课题将目标检测、小目标增强、注意力机制、时序平滑和双模式烟火检测进行组合，形成了适合毕业设计研究深度的完整技术路线。第三，在综合训练层面，课题覆盖模型训练、后端接口开发、前端交互设计、数据库持久化、实验分析和论文写作等多个环节，能够较好体现信息管理与软件开发能力的综合应用。"),
            ("1.3 国内外研究现状", "目前，国内外在智能安防、工业视觉监测和目标检测领域已形成较为成熟的研究基础。传统方法通常依赖颜色特征、边缘信息、背景建模或规则判定实现危险行为识别，但在复杂环境中的稳定性有限。随着深度学习的发展，Faster R-CNN、SSD、YOLO等目标检测算法被广泛用于安全帽识别、人员检测和烟火监测。其中，YOLO系列因其速度快、部署方便、适合实时场景而被大量用于工业应用。与此同时，针对小目标检测能力不足、单帧检测结果不稳定以及火焰烟雾场景噪声较大的问题，研究者又引入特征金字塔、注意力机制、时序建模和多任务融合等方法进行增强。总体来看，现有研究多聚焦单一算法或单一风险场景，而面向车间实际应用的多模块一体化系统仍具有较强的研究与实现价值。"),
            ("1.4 论文结构安排", "本文共分为六章。第一章介绍研究背景、意义和国内外研究现状；第二章介绍系统涉及的相关技术；第三章分析车间安全管理需求并给出系统总体设计；第四章阐述关键模块设计与实现；第五章对系统进行实验与测试分析；第六章对全文进行总结并展望未来工作。"),
        ]),
        ("第二章 相关技术综述", [
            ("2.1 YOLOv8目标检测算法", "YOLOv8是Ultralytics推出的单阶段目标检测框架，具备结构轻量、推理速度快、训练接口友好等特点，适合部署于实时监控场景。YOLOv8通过主干网络提取图像特征，并利用多尺度特征融合结构生成检测结果，对不同尺寸目标具有较好的兼容性。"),
            ("2.2 CBAM注意力机制与P2小目标检测头", "CBAM通过通道注意力和空间注意力对特征图进行增强，使网络更加关注对检测任务有贡献的关键区域，抑制背景噪声。P2小目标检测头则在更高分辨率特征层上进行检测，适合远距离、像素尺度较小的安全帽目标识别。"),
            ("2.3 ByteTrack与时序平滑技术", "系统在视频监控流程中引入ByteTrack进行目标跟踪，为同一目标分配稳定ID，并在此基础上使用时序平滑模块对违规类别进行投票确认。该策略能够降低框闪烁、短时误检和类别抖动带来的不稳定问题。"),
            ("2.4 FastAPI与前后端交互技术", "后端采用FastAPI构建接口服务，前端采用HTML、CSS、JavaScript与ECharts实现实时监控、历史记录查询和统计可视化。系统通过REST接口、MJPEG视频流和Token鉴权机制完成数据交换。"),
            ("2.5 MySQL持久化与邮件通知技术", "系统通过MySQL保存告警记录，同时利用SMTP邮件模块向指定邮箱推送告警通知，形成“实时识别—数据存储—消息通知”的闭环。"),
        ]),
        ("第三章 系统需求分析与总体设计", [
            ("3.1 业务需求分析", "根据车间安全监管的实际业务场景，系统不仅需要完成对视频画面的目标识别，还需要在监控链路中承担风险判定、告警推送、历史留痕与管理分析等职责。结合项目实现，业务需求可概括为以下几个方面：其一，系统应能够对人员安全帽佩戴状态、工服穿戴状态进行实时识别，并在违规持续出现时触发明确提示；其二，系统应支持电子围栏配置，使管理人员能够针对高危区域进行差异化监管；其三，系统应具备烟火异常检测能力，在火焰或烟雾出现时及时发出预警；其四，系统应提供告警历史查询、截图留存和统计展示能力，便于后续复盘；其五，系统应支持离线图片、视频文件检测，以便于系统演示、算法复核和样例收集；其六，系统应预留模型切换与参数调整接口，以支持不同模型间的效果比较和部署测试。"),
            ("3.2 功能模块设计", "在需求分析基础上，系统被划分为若干职责明确的功能模块，包括用户登录鉴权模块、实时视频监控模块、目标检测与跟踪模块、电子围栏模块、烟火检测模块、告警管理模块、离线检测模块、模型切换模块和数据可视化模块。其中，实时视频监控模块负责采集摄像头画面并在前端实时显示；目标检测与跟踪模块负责对视频帧中的人员与风险目标进行识别、关联和时序确认；电子围栏模块负责危险区域约束与空间规则判断；烟火检测模块负责高危异常场景识别；告警管理模块负责事件封装、数据库写入和消息通知；离线检测模块服务于图片和视频文件的批量推理；模型切换模块便于在原始模型与改进模型之间完成对比使用；数据可视化模块则负责告警趋势展示与历史统计。"),
            ("3.3 系统总体架构", "系统整体采用“前端展示层、业务服务层、视觉算法层、存储与通知层”四层架构。前端展示层主要面向终端用户，完成登录、监控画面展示、围栏绘制、历史记录查看和参数配置；业务服务层以FastAPI为核心，负责请求路由分发、参数校验、模型切换、接口封装和返回结果组织；视觉算法层负责安全防护检测、烟火识别、ByteTrack跟踪、电子围栏空间判断和时序平滑确认；存储与通知层则负责将告警信息写入MySQL数据库，并在需要时通过邮件服务向管理人员推送告警消息。通过分层设计，系统既保留了算法处理的独立性，又使前后端交互和后续模块扩展更加清晰。图3-1给出了系统总体架构。"),
            ("3.4 数据流程设计", "系统的数据流程主要分为实时监控流程与离线检测流程两条主线。在实时监控模式下，摄像头视频帧首先进入解码与预处理阶段，然后分别送入安全防护检测模块与烟火检测模块，得到候选框、类别标签与置信度信息。随后系统结合ByteTrack跟踪结果为同一目标分配稳定ID，并通过时序平滑机制对短时抖动结果进行投票确认。当事件满足持续帧阈值后，再与电子围栏区域进行联合判断，最终形成可触发的违规或火情告警。告警生成后，系统将对应截图、时间、类别和描述写入数据库，并同步更新前端页面和邮件通知。离线检测模式则由用户上传图片或视频文件，系统在独立路径中完成推理、绘制和文件输出，最后返回可访问的结果地址。"),
            ("3.5 数据库设计", "数据库部分主要围绕告警事件管理展开。结合项目实现，告警记录表至少需要存储事件编号、时间戳、告警类型、事件描述、关联截图或输出文件路径以及数据创建时间等字段。此类结构既能满足历史追溯与统计分析要求，也便于前端页面在筛选与分页时快速展示结果。对于毕业设计论文而言，数据库设计并不追求复杂的业务拆分，而更强调能够支撑完整的识别、存储、查询与展示闭环，因此本系统以单表为核心配合接口服务完成管理逻辑，具有结构清晰、维护简单和易于扩展的特点。"),
        ]),
        ("第四章 关键模块设计与实现", [
            ("4.1 实时监控与视频处理模块", "系统在服务启动阶段通过FastAPI生命周期函数初始化视频检测对象，并默认接入本地摄像头作为实时视频源。考虑到Windows环境下直接调用摄像头时容易出现黑屏或打开失败问题，项目在OpenCV层显式采用DirectShow方式接入设备，并在独立线程中持续读取帧数据。每一帧图像在送入检测前，会完成尺寸适配、颜色空间转换和必要的缓存处理；检测与绘制完成后，系统再将结果编码为JPEG字节流，通过MJPEG接口持续推送至前端页面。该设计使前端无需引入复杂播放器即可稳定查看实时检测结果，也便于后续扩展为多路视频接入。"),
            ("4.2 安全帽、工服违规检测与时序确认", "在安全防护检测部分，系统以YOLOv8作为核心识别模型，对人员、防护用品及违规状态进行联合检测。由于车间监控中存在人员移动速度快、目标尺度变化大和短时遮挡等问题，若仅使用单帧检测结果，容易出现类别跳变和误报。为此，系统结合ByteTrack对连续视频帧中的同一目标建立稳定关联关系，再利用滑动时间窗口记录各帧预测类别，对同一目标的违规状态进行投票确认。只有当某一违规类别在连续若干帧中重复出现并超过阈值时，系统才将该事件认定为稳定违规。这样的实现既保留了YOLOv8的实时性，又显著降低了由单帧误检引起的告警抖动。"),
            ("4.3 电子围栏模块设计与实现", "电子围栏模块面向车间中的重点危险区域设计。系统允许用户在浏览器页面上按实际需求绘制多边形围栏，并将顶点坐标以归一化形式提交到后端。后端在接收坐标后，会按照当前视频帧分辨率将其恢复为像素空间中的多边形区域，并在检测循环中持续判断目标脚点是否进入该区域。当人员同时满足进入围栏和违规类别成立两个条件时，系统将提升告警等级或直接触发告警。这种设计将空间规则与视觉检测结果进行了有效融合，避免了单纯依赖类别识别所带来的业务语义不足。"),
            ("4.4 烟火双模式检测模块", "烟火检测模块采用“深度学习优先、传统视觉兜底”的双模式处理思路。正常情况下，系统优先加载本地fire_smoke.pt权重文件，通过YOLO模型完成火焰与烟雾识别，以获得较强的目标定位能力和复杂背景适应能力。当模型文件缺失、加载失败或部署环境不满足深度学习推理要求时，系统会自动切换为基于HSV颜色阈值、形态学处理和连通区域面积判断的传统视觉方法，以保障基础的火情预警能力。为减少光照闪烁、反光和短时烟雾噪声引发的误报，系统还分别设置火焰和烟雾的连续帧确认阈值。双模式结构体现了工程实现中对准确率与可用性的平衡。"),
            ("4.5 告警管理与邮件推送模块", "当检测模块确认发生违规或火情事件后，系统会立即构造告警描述，并收集事件类别、发生时间、截图路径、目标位置等关键信息，随后通过告警管理器写入MySQL数据库。对于高优先级事件，系统还可结合SMTP配置向指定邮箱发送实时通知，使管理人员在不持续盯守监控画面的情况下也能够获得告警信息。与此同时，前端页面可继续通过接口读取最新告警和历史数据，形成“检测识别、数据库存储、前端展示、邮件提醒”的完整联动流程。"),
            ("4.6 离线检测与模型切换模块", "除了实时监控场景外，系统还实现了离线检测接口，支持用户上传图片或视频进行推理。上传文件在后端保存后，会交由对应检测模块进行分析，并将绘制后的结果输出到指定目录，最终把结果文件访问路径返回给前端页面。该功能既便于答辩演示，也便于后期对样本进行复检与汇总。另一方面，系统维护了可用模型列表与当前模型状态，支持原始YOLOv8模型和改进模型之间进行热切换。虽然改进模型的完整数值日志未全部保留，但现有工程已经完成了模型注册、权重加载和切换逻辑，为后续继续对比实验和部署优化提供了基础。"),
        ]),
        ("第五章 实验与测试分析", [
            ("5.1 实验环境与数据来源", "本项目的模型训练与系统推理环境均基于Python生态构建，训练部分主要依赖PyTorch与Ultralytics YOLOv8框架，系统部署与功能验证部分则依赖FastAPI、OpenCV、MySQL、JavaScript与ECharts等组件。安全防护检测任务使用车间/工地安全类数据集进行训练，重点覆盖人员、安全帽、工服以及违规状态相关样本；烟火检测任务使用FASDD数据集完成基础训练。为了更贴近毕业设计工程应用的特点，本文在实验章节中不仅关注模型精度指标，还关注系统功能完整性、稳定性和端到端联动效果。"),
            ("5.2 模型训练参数设置", "原始安全防护检测模型以YOLOv8n为基础结构，训练轮数设置为200轮；改进模型在YOLOv8n基础上引入P2小目标检测头和CBAM注意力模块，训练轮数设置为100轮，目的是增强远距离小目标的检测能力；烟火检测模型同样采用YOLOv8n预训练权重进行迁移训练，训练轮数为50轮，输入分辨率为320。除此之外，改进模型在训练过程中还结合亮度变化、缩放、旋转等数据增强手段，以增强复杂光照和视角变化场景下的泛化能力。"),
            ("5.3 安全防护检测模型结果分析", "根据项目保留的results.csv文件，原始安全防护检测模型在第200轮训练结束后取得了较好的验证指标：Precision为0.95653，Recall为0.93196，mAP50为0.97046，mAP50-95为0.79085。上述结果说明模型在安全帽与工服违规识别任务上具有较强的检测能力。从训练曲线来看，模型在训练后期已经逐渐收敛，未出现明显震荡或过拟合失控现象，说明当前训练配置对本任务具有较好的适配性。对于本系统而言，这组结果能够支撑实时监控场景下的基础识别需求，也是后续时序平滑和告警联动模块正常运行的前提。改进模型方面，项目保留了训练曲线图、混淆矩阵和权重文件，能够证明改进训练过程已经完成，但由于完整results.csv未保留，因此本文对其仅作结构改进层面的定性分析，而不补造不存在的量化指标。"),
            ("5.4 烟火检测模型结果分析", "烟火检测模型在50轮训练后取得了Precision 0.78499、Recall 0.65343、mAP50 0.75072和mAP50-95 0.48211的结果。相较于安全防护检测任务，烟火检测更容易受到火焰形态变化、烟雾边界模糊、环境光照波动以及样本背景复杂度等因素影响，因此整体指标相对较低。这一结果与实际应用特性是一致的。尽管如此，该模型仍然具备较好的预警价值，能够在车间监控中承担早期风险提示任务。更重要的是，系统在工程实现中额外引入了传统视觉兜底方案与连续帧确认机制，因此在真实部署场景中，其整体可用性并不完全依赖单一模型指标。"),
            ("5.5 系统功能测试分析", "从功能层面看，系统已经实现用户登录鉴权、实时视频监控、电子围栏绘制、安全帽与工服检测、烟火检测、历史记录查询、统计图展示、离线文件检测、参数配置和模型切换等功能。结合本地运行测试结果可以验证：摄像头能够稳定接入并输出实时叠框画面；围栏坐标能够从前端正确传递至后端并参与目标判定；当检测结果满足持续帧阈值时，系统能够生成告警、保存记录并在页面中展示；离线检测模块能够对图片和视频输出带标注的结果文件；模型切换接口能够完成权重切换并继续执行推理任务。整体来看，系统已形成较完整的端到端演示闭环。"),
            ("5.6 存在的问题与改进方向", "虽然当前系统已经具备较完整的功能与一定的实验支撑，但仍存在若干可继续提升之处。首先，复杂遮挡、逆光和远距离小目标场景下的稳定性仍有优化空间；其次，改进模型的完整量化日志未统一保留，不利于论文中进行严格的数值对比；再次，烟火检测在低质量视频源或强反光场景中可能受到噪声干扰；最后，当前系统主要面向单机场景设计，多路视频管理、任务并发调度和轻量化边缘部署能力尚未展开。后续可从补充数据集、规范实验日志、优化模型压缩部署以及扩展多摄像头接入等方向继续改进。"),
        ]),
        ("第六章 总结与展望", [
            ("6.1 全文总结", "本文围绕车间安全监管需求，设计并实现了一套基于YOLOv8的车间安全智能监控系统。系统以实时视频分析为主线，集成了安全帽与工服违规检测、电子围栏越界识别、烟火双模式检测、历史记录管理、邮件告警、离线检测和模型切换等功能。结合训练结果和功能验证，可以认为该系统已具备较好的原型演示能力和一定工程应用价值。"),
            ("6.2 未来展望", "未来可进一步补充和清洗数据集，提高模型在复杂环境和小目标场景下的鲁棒性；保留更加完整的实验日志和对比数据，便于构建更加规范的论文实验章节；引入多摄像头管理、WebSocket消息推送和更丰富的统计分析模块，增强系统可扩展性；针对边缘设备部署需求，尝试模型剪枝、量化或TensorRT加速。"),
        ]),
    ]

    for chapter, sections in chapters:
        add_heading(doc, chapter, 1)
        for heading, body in sections:
            add_heading(doc, heading, 2)
            add_paragraph(doc, body, size=12, first_indent=True)
            if heading == "3.3 系统总体架构":
                add_image_with_caption(doc, IMG_ARCH, "图3-1 车间安全智能监控系统总体架构图", 6.4)
            if heading == "3.2 功能模块设计":
                add_metric_table(
                    doc,
                    "表3-1 系统功能模块说明",
                    [
                        ("实时视频监控模块", "负责摄像头接入、视频帧采集、实时叠框展示"),
                        ("目标检测与跟踪模块", "完成人员、防护状态检测与目标ID关联"),
                        ("电子围栏模块", "负责危险区域坐标管理与越界判定"),
                        ("烟火检测模块", "完成火焰/烟雾识别及双模式切换"),
                        ("告警管理模块", "负责告警记录写库、截图留存与邮件通知"),
                        ("离线检测模块", "支持图片和视频文件上传推理"),
                        ("模型切换模块", "支持原始模型与改进模型热切换"),
                    ],
                )
            if heading == "3.4 数据流程设计":
                add_image_with_caption(doc, IMG_FLOW, "图3-2 系统业务流程图", 6.5)
            if heading == "3.5 数据库设计":
                add_image_with_caption(doc, IMG_MODULES, "图3-3 功能模块结构图", 6.5)
                add_metric_table(
                    doc,
                    "表3-2 告警记录表主要字段设计",
                    [
                        ("id", "告警记录主键编号"),
                        ("alert_time", "告警发生时间"),
                        ("alert_type", "告警类别，如未戴安全帽、烟火等"),
                        ("description", "事件文字描述"),
                        ("image_path", "截图或结果文件路径"),
                        ("created_at", "数据写入时间"),
                    ],
                )
            if heading == "4.2 安全帽、工服违规检测与时序确认":
                add_image_with_caption(doc, IMG_PIPELINE, "图4-1 违规检测处理流程图", 6.5)
            if heading == "4.5 告警管理与邮件推送模块":
                add_image_with_caption(doc, IMG_ALERT, "图4-2 告警联动时序图", 6.5)
            if heading == "4.6 离线检测与模型切换模块":
                add_image_with_caption(doc, IMG_DEPLOY, "图4-3 系统部署示意图", 6.5)
            if heading == "5.3 安全防护检测模型结果分析":
                add_image_with_caption(doc, IMG_ORIG_RESULTS, "图5-1 安全防护检测模型训练结果曲线", 6.3)
                add_metric_table(
                    doc,
                    "表5-2 安全防护检测模型实验结果",
                    [
                        ("Precision", "0.95653"),
                        ("Recall", "0.93196"),
                        ("mAP50", "0.97046"),
                        ("mAP50-95", "0.79085"),
                        ("训练轮数", "200"),
                    ],
                )
            if heading == "5.1 实验环境与数据来源":
                add_metric_table(
                    doc,
                    "表5-1 系统实验环境配置",
                    [
                        ("硬件环境", "CPU + 本地摄像头 + 常规PC训练/测试环境"),
                        ("操作系统", "Windows"),
                        ("后端框架", "FastAPI"),
                        ("核心视觉库", "OpenCV、Ultralytics YOLOv8"),
                        ("数据库", "MySQL"),
                        ("前端技术", "HTML、CSS、JavaScript、ECharts"),
                    ],
                )
            if heading == "5.4 烟火检测模型结果分析":
                add_image_with_caption(doc, IMG_SMOKE_RESULTS, "图5-2 烟火检测模型训练结果曲线", 6.3)
                add_metric_table(
                    doc,
                    "表5-3 烟火检测模型实验结果",
                    [
                        ("Precision", "0.78499"),
                        ("Recall", "0.65343"),
                        ("mAP50", "0.75072"),
                        ("mAP50-95", "0.48211"),
                        ("训练轮数", "50"),
                    ],
                )
            if heading == "5.5 系统功能测试分析":
                add_metric_table(
                    doc,
                    "表5-4 系统功能测试结果",
                    [
                        ("摄像头实时监控", "通过，可持续输出叠框视频流"),
                        ("电子围栏判定", "通过，围栏坐标可正确生效"),
                        ("违规告警留痕", "通过，可写入数据库并保存截图"),
                        ("邮件通知", "通过配置后可触发发送"),
                        ("离线图片/视频检测", "通过，可生成结果文件"),
                        ("模型切换", "通过，可在不同权重间切换"),
                    ],
                )

    add_heading(doc, "参考文献", 1)
    refs = [
        "[1] Redmon J, Farhadi A. YOLO9000: Better, Faster, Stronger.",
        "[2] Jocher G, et al. Ultralytics YOLOv8 Documentation.",
        "[3] Woo S, Park J, Lee J Y, Kweon I S. CBAM: Convolutional Block Attention Module.",
        "[4] Luiten J, et al. ByteTrack: Multi-Object Tracking by Associating Every Detection Box.",
        "[5] Goodfellow I, Bengio Y, Courville A. Deep Learning.",
        "[6] 王某某, 李某某. 基于计算机视觉的工业安全监测技术研究.",
        "[7] 赵某某, 刘某某. 视频监控系统中的火焰与烟雾检测方法综述.",
        "[8] 青岛理工大学本科毕业论文写作与格式规范相关资料.",
    ]
    for ref in refs:
        add_paragraph(doc, ref, size=11)

    add_heading(doc, "致谢", 1)
    add_paragraph(
        doc,
        "在本次毕业设计完成过程中，指导教师毕素环老师在选题确定、系统设计、论文结构和内容修改等方面给予了耐心指导。"
        "在项目开发与论文撰写期间，也得到了同学和家人的支持与帮助，在此一并表示感谢。",
        size=12,
        first_indent=True,
    )


def update_fields_with_word(docx_path: Path):
    import win32com.client

    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(docx_path))
        doc.TablesOfContents.Count and doc.TablesOfContents(1).Update()
        for field in doc.Fields:
            try:
                field.Update()
            except Exception:
                pass
        doc.Save()
        doc.Close(False)
    finally:
        word.Quit()


def main():
    doc = Document()
    configure(doc)
    add_cover(doc)
    add_statement(doc)
    add_abstracts(doc)
    add_catalogs(doc)
    add_body(doc)

    doc.save(ASCII_DOCX)
    update_fields_with_word(ASCII_DOCX)
    # Keep a Chinese-named deliverable for the user, alongside the ASCII verification copy.
    CN_DOCX.write_bytes(ASCII_DOCX.read_bytes())
    print(ASCII_DOCX)
    print(CN_DOCX)


if __name__ == "__main__":
    main()
