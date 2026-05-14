from __future__ import annotations

import copy
import shutil
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt
from docx.table import Table
from docx.text.paragraph import Paragraph

sys.path.insert(0, str(Path(__file__).parent))
import apply_reference_thesis_format as fmt  # noqa: E402


BASE = Path(r"D:\bishe")
DOC_DIR = BASE / "output" / "doc" / "thesis_final"
SRC = DOC_DIR / "thesis_final_printable_yangpengfei_reference_format.docx"
OUT_ASCII = DOC_DIR / "thesis_final_printable_yangpengfei_supervisor_revised.docx"
OUT_CN = DOC_DIR / "毕业论文-最终打印版-杨鹏飞-导师修改版.docx"
OUT_FINAL = DOC_DIR / "毕业论文-最终打印版-杨鹏飞-含软件工程图.docx"
OUT_FORMAT = DOC_DIR / "毕业论文-最终打印版-杨鹏飞-按同学格式.docx"


CN_ABSTRACT = (
    "针对传统车间安全巡检依赖人工值守、实时性不足和误漏报较多的问题，本文设计并实现了一套基于YOLOv8的车间安全智能监控系统。"
    "系统以视频流为核心输入，融合安全帽与工服违规检测、电子围栏越界识别、烟火异常检测、邮件告警、历史记录查询、离线文件检测以及模型切换等功能，形成了从风险发现、规则判定、告警生成到事件留痕的完整业务闭环。"
    "论文的主要工作包括：第一，围绕车间安全监管场景构建了集实时检测、电子围栏、告警处置和数据持久化于一体的软件系统；第二，在YOLOv8基础上引入P2小目标检测头与CBAM注意力机制，以增强远距离、小尺寸安全帽目标的特征表达能力；第三，针对烟火检测场景设计了深度学习模型与HSV颜色分析相结合的双模式方案，提高模型权重缺失或光照复杂情况下的可用性；第四，结合ByteTrack跟踪、时序平滑和告警去重策略，将单帧检测结果转化为更稳定的业务事件。"
    "工程实现层面，后端基于FastAPI构建接口服务，前端采用HTML、CSS、JavaScript与ECharts完成监控展示与统计分析，并使用MySQL完成告警记录、设备配置和模型版本等数据持久化。"
    "实验结果表明，安全防护检测模型在验证集上取得0.95653的Precision、0.93196的Recall和0.97046的mAP50，烟火检测模型取得0.78499的Precision、0.65343的Recall和0.75072的mAP50。"
    "系统功能测试表明，系统能够较稳定地完成实时监控、违规识别、告警联动、历史查询、离线检测和模型切换任务，具有一定工程应用价值。"
    "同时，论文也对复杂光照、遮挡、小目标检测、多摄像头并发和实验日志完整性等限制进行了分析，为后续研究提供了改进方向。"
)

EN_ABSTRACT = (
    "To address the limitations of traditional workshop safety inspection, including heavy reliance on manual monitoring, insufficient timeliness, and unstable alerting results, this thesis designs and implements an intelligent workshop safety monitoring system based on YOLOv8. "
    "The system takes video streams as the core input and integrates helmet and workwear violation detection, electronic-fence intrusion judgment, fire and smoke detection, e-mail alerting, historical record query, offline file inspection, and model switching, forming a complete workflow from risk discovery and rule judgment to alert generation and event retention. "
    "The main contributions are as follows. First, a software system integrating real-time detection, electronic fence management, alert handling, and data persistence is constructed for workshop safety supervision. Second, a P2 small-object detection head and the CBAM attention module are introduced into the YOLOv8-based detector to enhance the representation of distant and small helmet targets. Third, a hybrid fire and smoke detection strategy combining a deep-learning detector with HSV-based color analysis is designed to improve system availability under missing model weights or complex illumination. Fourth, ByteTrack, temporal smoothing, and alert de-duplication are used to convert frame-level detection outputs into more stable business events. "
    "In implementation, FastAPI is used to build backend services, HTML, CSS, JavaScript, and ECharts are used for monitoring and visualization, and MySQL is used to persist alert records, device configurations, and model versions. "
    "Experimental results show that the safety-protection detection model achieves 0.95653 Precision, 0.93196 Recall, and 0.97046 mAP50 on the validation set, while the fire and smoke detection model achieves 0.78499 Precision, 0.65343 Recall, and 0.75072 mAP50. "
    "Functional tests indicate that the system can complete real-time monitoring, violation recognition, alert linkage, historical query, offline detection, and model switching in a relatively stable manner. The thesis also analyzes remaining limitations such as complex illumination, occlusion, small-object detection, multi-camera concurrency, and incomplete experiment logs, providing directions for future improvement."
)


SUPERVISOR_REVISIONS = [
    "摘要需要突出研究对象、方法、系统实现、实验结果和局限性，避免只做功能罗列。",
    "绪论应明确研究问题和创新点，使读者能够快速判断论文的研究主线。",
    "国内外研究现状不能只描述已有工作，还要给出不足评述和本文切入点。",
    "技术路线需要从算法、规则、工程实现和数据闭环四个层面展开。",
    "需求分析应补充非功能性需求，包括实时性、稳定性、可扩展性和可追溯性。",
    "总体设计需要说明各模块职责边界，避免系统看起来只是页面堆叠。",
    "关键模块实现应说明算法输出如何转化为业务告警规则。",
    "实验章节应解释Precision、Recall、mAP等指标含义，并说明结果可信度。",
    "系统测试应增加异常场景和闭环流程说明，而不只写功能是否可用。",
    "结论与展望应实事求是地归纳贡献、局限和后续研究方向。"
]


def insert_after(paragraph: Paragraph, text: str = "", style=None) -> Paragraph:
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    p = Paragraph(new_p, paragraph._parent)
    if style is not None:
        p.style = style
    if text:
        p.add_run(text)
    return p


def insert_table_after(paragraph: Paragraph, rows: list[list[str]]) -> Table:
    doc = paragraph._parent
    table = doc.add_table(rows=len(rows), cols=len(rows[0]), width=Inches(6.0))
    paragraph._p.addnext(table._tbl)
    for r_idx, row in enumerate(rows):
        for c_idx, value in enumerate(row):
            table.cell(r_idx, c_idx).text = value
    return table


def paragraph_after_table(table: Table, text: str = "") -> Paragraph:
    new_p = OxmlElement("w:p")
    table._tbl.addnext(new_p)
    p = Paragraph(new_p, table._parent)
    if text:
        p.add_run(text)
    return p


def find_heading(doc: Document, text: str) -> Paragraph:
    for paragraph in doc.paragraphs:
        if paragraph.text.strip() == text:
            return paragraph
    raise ValueError(f"heading not found: {text}")


def section_end_anchor(doc: Document, heading_text: str) -> Paragraph:
    heading = find_heading(doc, heading_text)
    paragraphs = list(doc.paragraphs)
    start = next(
        idx for idx, paragraph in enumerate(paragraphs) if paragraph._p is heading._p
    )
    level = fmt.heading_level(heading)
    end = len(paragraphs)
    for idx in range(start + 1, len(paragraphs)):
        next_level = fmt.heading_level(paragraphs[idx])
        if next_level is not None and next_level <= level:
            end = idx
            break
    for paragraph in reversed(paragraphs[start + 1 : end]):
        if paragraph.text.strip():
            return paragraph
    return heading


def add_body_after(anchor: Paragraph, text: str) -> Paragraph:
    paragraph = insert_after(anchor, text)
    fmt.set_body_format(paragraph, first_indent=True)
    return paragraph


def add_heading2_after(anchor: Paragraph, text: str) -> Paragraph:
    paragraph = insert_after(anchor, text)
    paragraph.style = "Heading 2"
    fmt.set_heading2_format(paragraph)
    return paragraph


def add_caption_after(anchor: Paragraph, text: str) -> Paragraph:
    paragraph = insert_after(anchor, text)
    fmt.set_caption_format(paragraph)
    return paragraph


def set_reference_format(paragraph: Paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.first_line_indent = Pt(0)
    paragraph.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    paragraph.paragraph_format.line_spacing = Pt(20)
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    fmt.set_paragraph_font(paragraph, "宋体", "Times New Roman", 10.5, False)


def replace_front_matter(doc: Document):
    for idx, paragraph in enumerate(doc.paragraphs):
        text = paragraph.text.strip()
        if text == "摘  要":
            abstract = doc.paragraphs[idx + 1]
            fmt.clear_paragraph(abstract)
            abstract.add_run(CN_ABSTRACT)
            fmt.set_body_format(abstract, first_indent=True)
        elif text == "ABSTRACT":
            abstract = doc.paragraphs[idx + 1]
            fmt.clear_paragraph(abstract)
            abstract.add_run(EN_ABSTRACT)
            fmt.set_body_format(abstract, first_indent=True)


def insert_research_contributions(doc: Document):
    anchor = section_end_anchor(doc, "1.4 论文结构安排")
    heading = add_heading2_after(anchor, "1.5 主要研究内容与创新点")
    anchor = add_body_after(
        heading,
        "结合车间安全监控场景，本文需要解决的核心问题可以概括为三个方面：一是如何在复杂背景、远距离小目标和人员遮挡情况下提高安全防护目标识别能力；二是如何将视觉模型输出转化为稳定、可追溯的业务告警事件；三是如何将模型训练、实时监控、告警管理、事件处置和系统维护组织成一个可运行的软件工程系统。",
    )
    anchor = add_body_after(
        anchor,
        "围绕上述问题，本文形成了“检测模型增强、规则策略约束、事件闭环管理、工程化平台实现”的技术路线。模型层面以YOLOv8为基础，引入P2小目标检测头和CBAM注意力机制；规则层面结合ByteTrack跟踪、电子围栏、多帧确认和告警去重；业务层面将告警记录、截图证据、处置状态和复查信息写入数据库；系统层面通过FastAPI接口、前端可视化和MySQL持久化保证功能可演示、数据可查询、过程可复盘。",
    )
    caption = add_caption_after(anchor, "表1-1 主要研究内容与对应实现")
    table = insert_table_after(
        caption,
        [
            ["研究内容", "对应实现", "论文支撑位置"],
            ["小目标与复杂场景识别", "P2检测头、CBAM注意力、置信度阈值配置", "第2章、第5章"],
            ["连续视频告警稳定性", "ByteTrack跟踪、时序平滑、告警去重", "第3章、第4章"],
            ["安全管理业务闭环", "告警入库、事件处置、整改复查、历史查询", "第3章、第4章"],
            ["工程化系统实现", "FastAPI接口、前端监控、MySQL持久化、模型切换", "第4章、第5章"],
        ],
    )
    fmt.format_tables(doc)
    after = paragraph_after_table(table)
    fmt.set_body_format(after, first_indent=True)
    fmt.clear_paragraph(after)
    after.add_run("通过上述设计，本文的创新性不体现在单一算法指标的绝对领先，而体现在面向车间安全管理场景的综合集成：既有视觉模型改进，也有业务规则约束；既有实时监控展示，也有告警数据沉淀；既能完成离线检测验证，也能支撑多摄像头和模型版本治理等扩展需求。")
    fmt.set_body_format(after, first_indent=True)


def enrich_research_status(doc: Document):
    anchor = section_end_anchor(doc, "1.3 国内外研究现状")
    add_body_after(
        anchor,
        "从导师审阅角度看，国内外研究已经证明目标检测、跟踪算法和工业监控场景具有结合价值，但仍存在三个不足：其一，部分研究更关注单帧识别精度，缺少连续视频中的稳定告警策略；其二，部分系统只完成检测结果展示，缺少告警处置、整改复查和审计留痕；其三，算法实验与软件系统实现之间衔接不足，难以说明系统在真实管理流程中的使用价值。本文正是从这些不足出发，将模型改进、时序规则和业务闭环结合起来展开设计。",
    )


def enrich_requirements_and_design(doc: Document):
    anchor = section_end_anchor(doc, "3.1 业务需求分析")
    anchor = add_body_after(
        anchor,
        "除功能性需求外，系统还应满足若干非功能性需求。实时性方面，视频流处理需要尽量降低单帧推理和前端刷新之间的延迟；稳定性方面，摄像头断开、模型权重缺失和数据库异常应给出明确状态提示；可扩展性方面，摄像头、检测规则和模型版本应通过配置方式维护；可追溯性方面，告警截图、时间、来源、类别、处置人和状态变化应完整保存，便于后续复查。",
    )
    caption = add_caption_after(anchor, "表3-3 非功能性需求与设计落实")
    table = insert_table_after(
        caption,
        [
            ["非功能需求", "设计落实方式", "作用"],
            ["实时性", "抽帧处理、检测结果缓存、前端异步刷新", "保证监控画面与告警状态及时更新"],
            ["稳定性", "摄像头状态管理、异常提示、模型回退", "降低设备和模型异常对系统演示的影响"],
            ["可扩展性", "设备配置、规则配置、模型版本管理", "支持后续扩展多摄像头和新类别检测"],
            ["可追溯性", "告警记录、截图证据、处置状态、审计日志", "支撑问题复盘和责任追踪"],
        ],
    )
    fmt.format_tables(doc)
    anchor = paragraph_after_table(table)
    fmt.clear_paragraph(anchor)
    anchor.add_run("这些非功能性需求能够进一步说明系统不是单纯的算法演示，而是围绕车间安全业务流程构建的软件系统。答辩时可以从“能识别、能告警、能记录、能追溯、能扩展”五个关键词概括系统实用价值。")
    fmt.set_body_format(anchor, first_indent=True)

    anchor = section_end_anchor(doc, "3.2 功能模块设计")
    add_body_after(
        anchor,
        "在模块边界划分上，前端监控模块负责用户交互和状态展示，后端服务模块负责接口组织和业务规则执行，算法模块负责目标检测与结果输出，数据模块负责持久化与查询，通知模块负责高风险事件外部触达。这样的划分能够避免页面逻辑、推理逻辑和数据逻辑混杂在一起，也便于后续替换模型或扩展摄像头数量。",
    )


def enrich_implementation(doc: Document):
    anchor = section_end_anchor(doc, "4.1 实时监控与视频处理模块")
    add_body_after(
        anchor,
        "多摄像头接入时，系统不应简单地把所有视频流串行处理，而应为每一路摄像头维护独立的运行状态、最近帧缓存和错误信息。对于普通电脑环境，可以采用轮询或轻量线程方式保持预览；对于后续企业部署场景，则可以进一步引入推理队列和GPU资源调度策略，避免某一路高帧率视频占用全部计算资源。",
    )

    anchor = section_end_anchor(doc, "4.2 安全帽、工服违规检测与时序确认")
    add_body_after(
        anchor,
        "从模型结果到业务告警之间需要经过规则转换。系统首先读取检测框类别、置信度和坐标信息，再结合电子围栏区域和目标轨迹ID判断目标是否处于重点区域；随后通过连续帧计数确认违规状态是否稳定，只有当同一目标在设定时间窗口内持续满足条件时才生成告警。该策略能够减少单帧抖动、短暂遮挡和偶然误检带来的干扰。",
    )

    anchor = section_end_anchor(doc, "4.4 烟火双模式检测模块")
    add_body_after(
        anchor,
        "烟火检测部分的双模式设计可以作为系统实用性的重点说明。深度学习模型适合处理形态多变的烟雾和火焰目标，HSV颜色分析则在模型权重不可用或测试环境较简单时提供基础兜底能力。两种方式并不是互相替代，而是共同构成风险识别冗余：当模型置信度较高时优先使用模型结果，当模型不可用或需要快速演示时使用传统视觉规则辅助判断。",
    )


def enrich_experiments(doc: Document):
    anchor = section_end_anchor(doc, "5.2 模型训练参数设置")
    caption = add_caption_after(anchor, "表5-5 检测模型评价指标说明")
    table = insert_table_after(
        caption,
        [
            ["指标", "计算含义", "论文解释重点"],
            ["Precision", "预测为正样本的结果中真正为正样本的比例", "反映误报控制能力"],
            ["Recall", "真实正样本中被模型成功检出的比例", "反映漏检控制能力"],
            ["F1", "Precision与Recall的调和平均", "综合衡量误报和漏检"],
            ["mAP50", "IoU阈值为0.5时各类别AP均值", "常用于说明检测总体效果"],
            ["mAP50-95", "多个IoU阈值下AP均值", "更严格地反映定位质量"],
            ["FPS", "单位时间处理帧数", "反映实时监控可用性"],
        ],
    )
    fmt.format_tables(doc)
    anchor = paragraph_after_table(table)
    fmt.clear_paragraph(anchor)
    anchor.add_run("在安全生产场景中，Precision和Recall需要结合业务风险共同分析。若Precision较低，系统可能产生较多误报，影响管理人员信任；若Recall较低，系统可能漏掉真实风险，影响安全预警价值。因此，本文在分析模型结果时同时关注误报、漏检和系统告警策略，而不是只使用单一指标判断模型优劣。")
    fmt.set_body_format(anchor, first_indent=True)

    anchor = section_end_anchor(doc, "5.3 安全防护检测模型结果分析")
    add_body_after(
        anchor,
        "从结果解释角度看，安全防护检测模型的Precision和Recall均保持在较高水平，说明模型对安全帽、工服等目标具有较好的识别基础。但在答辩中仍应强调：实验指标来自验证集，不能简单等同于真实车间全场景效果。真实环境中的逆光、遮挡、运动模糊和远距离小目标仍可能影响识别稳定性，因此系统又引入时序确认和告警去重机制，以提升实际使用中的可靠性。",
    )

    anchor = section_end_anchor(doc, "5.4 烟火检测模型结果分析")
    add_body_after(
        anchor,
        "烟火检测模型的Recall相对安全防护检测模型偏低，说明烟雾和火焰目标在数据分布、形态变化和背景干扰方面更具挑战性。论文中主动说明这一点，比单纯强调模型能运行更符合科研写作要求。后续可以通过补充真实车间烟雾样本、增加弱光和反光场景数据增强、调整置信度阈值以及引入多帧确认来提升烟火检测模块的可用性。",
    )

    anchor = section_end_anchor(doc, "5.5 系统功能测试分析")
    add_body_after(
        anchor,
        "从测试充分性角度看，系统测试还应覆盖异常输入和边界场景。例如摄像头被占用或断开时是否返回明确状态，离线检测上传非视频文件时是否给出提示，模型文件不存在时是否自动回退，重复告警是否会被合并，事件处置后前端状态是否同步刷新。补充这些测试说明能够增强论文的工程可信度。",
    )


def enrich_limitations_and_conclusion(doc: Document):
    anchor = section_end_anchor(doc, "5.6 存在的问题与改进方向")
    add_body_after(
        anchor,
        "需要说明的是，本文系统目前更适合作为毕业设计原型和中小规模场景验证平台，尚未完成企业级压力测试。若进入真实生产环境，还需要进一步完善多用户并发访问、长时间视频流稳定性、日志归档、权限审计、告警确认闭环和数据备份机制。该部分不是论文缺陷的简单暴露，而是体现作者对系统工程边界的认识。",
    )

    anchor = section_end_anchor(doc, "6.1 全文总结")
    add_body_after(
        anchor,
        "综合来看，本文的完成工作可以概括为三个层次：算法层面完成了基于YOLOv8的安全防护与烟火检测模型训练和改进尝试；系统层面完成了摄像头接入、实时检测、电子围栏、告警记录、离线检测、模型切换和统计展示等核心功能；工程管理层面补充了用例图、架构图、流程图、数据流图、部署图、状态转换图和测试流程图，使系统具备较完整的软件工程表达。",
    )

    anchor = section_end_anchor(doc, "6.2 未来展望")
    add_body_after(
        anchor,
        "后续研究可进一步从“数据、模型、系统、管理”四个方向展开：数据方面建立更贴近真实车间的持续标注机制；模型方面开展轻量化、蒸馏和跨场景泛化实验；系统方面引入消息队列、WebSocket推送和多摄像头调度；管理方面完善风险等级、整改期限、责任人确认和复查评价规则，使系统更接近企业安全生产管理流程。",
    )


def replace_references(doc: Document):
    ref_heading = find_heading(doc, "参考文献")
    acknowledgement = find_heading(doc, "致谢")
    paragraphs = list(doc.paragraphs)
    start = next(
        idx for idx, paragraph in enumerate(paragraphs) if paragraph._p is ref_heading._p
    ) + 1
    end = next(
        idx
        for idx, paragraph in enumerate(paragraphs)
        if paragraph._p is acknowledgement._p
    )
    for paragraph in paragraphs[start:end]:
        paragraph._element.getparent().remove(paragraph._element)

    references = [
        "[1] Redmon J, Divvala S, Girshick R, Farhadi A. You Only Look Once: Unified, Real-Time Object Detection[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition. 2016: 779-788.",
        "[2] Jocher G, Chaurasia A, Qiu J. Ultralytics YOLOv8[EB/OL]. 2023. https://github.com/ultralytics/ultralytics.",
        "[3] Woo S, Park J, Lee J Y, Kweon I S. CBAM: Convolutional Block Attention Module[C]//European Conference on Computer Vision. 2018: 3-19.",
        "[4] Lin T Y, Dollár P, Girshick R, He K, Hariharan B, Belongie S. Feature Pyramid Networks for Object Detection[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition. 2017: 2117-2125.",
        "[5] Zhang Y, Sun P, Jiang Y, et al. ByteTrack: Multi-Object Tracking by Associating Every Detection Box[C]//European Conference on Computer Vision. 2022: 1-21.",
        "[6] Goodfellow I, Bengio Y, Courville A. Deep Learning[M]. Cambridge: MIT Press, 2016.",
        "[7] Szeliski R. Computer Vision: Algorithms and Applications[M]. 2nd ed. Cham: Springer, 2022.",
        "[8] Bradski G. The OpenCV Library[J]. Dr. Dobb's Journal of Software Tools, 2000.",
        "[9] Ramachandran P, Zoph B, Le Q V. Searching for Activation Functions[EB/OL]. arXiv:1710.05941, 2017.",
        "[10] 青岛理工大学. 本科毕业设计（论文）撰写规范与格式要求[Z]. 青岛: 青岛理工大学, 2024.",
    ]
    anchor = ref_heading
    for item in reversed(references):
        paragraph = insert_after(ref_heading, item)
        set_reference_format(paragraph)


def insert_toc_entry(doc: Document, after_title: str, new_title: str, page: str = "3"):
    for paragraph in doc.paragraphs:
        if (paragraph.style.name if paragraph.style else "").lower().startswith("toc"):
            title = paragraph.text.strip().split("\t", 1)[0]
            if title == after_title:
                new_p = insert_after(paragraph, f"{new_title}\t{page}", paragraph.style)
                fmt.set_toc_format(new_p, 2)
                return
    raise ValueError(f"toc anchor not found: {after_title}")


def main():
    shutil.copy2(SRC, OUT_ASCII)
    doc = Document(OUT_ASCII)
    replace_front_matter(doc)
    enrich_research_status(doc)
    insert_research_contributions(doc)
    enrich_requirements_and_design(doc)
    enrich_implementation(doc)
    enrich_experiments(doc)
    enrich_limitations_and_conclusion(doc)
    replace_references(doc)
    insert_toc_entry(doc, "1.4 论文结构安排", "1.5 主要研究内容与创新点", "3")

    fmt.configure_sections(doc)
    fmt.configure_styles(doc)
    fmt.format_paragraphs(doc)
    fmt.fit_inline_images(doc)
    fmt.format_tables(doc)
    fmt.disable_fields_update_on_open(doc)
    doc.save(OUT_ASCII)
    shutil.copy2(OUT_ASCII, OUT_CN)
    shutil.copy2(OUT_ASCII, OUT_FINAL)
    shutil.copy2(OUT_ASCII, OUT_FORMAT)

    final = Document(OUT_ASCII)
    print("output_ascii", OUT_ASCII)
    print("output_cn", OUT_CN)
    print("output_final", OUT_FINAL)
    print("supervisor_revision_count", len(SUPERVISOR_REVISIONS))
    print("paragraphs", len(final.paragraphs))
    print("tables", len(final.tables))
    print("inline_shapes", len(final.inline_shapes))
    print("chars", sum(len(p.text.replace(" ", "")) for p in final.paragraphs))


if __name__ == "__main__":
    main()
