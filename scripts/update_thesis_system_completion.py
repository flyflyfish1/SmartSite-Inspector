from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph


DOCX_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.docx")


def set_paragraph_text(paragraph: Paragraph, text: str) -> None:
    if paragraph.runs:
        paragraph.runs[0].text = text
        for run in paragraph.runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(text)


def find_paragraph(doc: Document, startswith: str) -> Paragraph:
    for paragraph in doc.paragraphs:
        if paragraph.text.strip().startswith(startswith):
            return paragraph
    raise ValueError(f"paragraph not found: {startswith}")


def insert_after(paragraph: Paragraph, text: str) -> Paragraph:
    next_el = OxmlElement("w:p")
    paragraph._p.addnext(next_el)
    new_paragraph = Paragraph(next_el, paragraph._parent)
    new_paragraph.style = paragraph.style
    if paragraph.paragraph_format.first_line_indent is not None:
        new_paragraph.paragraph_format.first_line_indent = paragraph.paragraph_format.first_line_indent
    if paragraph.paragraph_format.line_spacing is not None:
        new_paragraph.paragraph_format.line_spacing = paragraph.paragraph_format.line_spacing
    new_paragraph.add_run(text)
    return new_paragraph


def ensure_paragraph_after(paragraph: Paragraph, marker: str, text: str) -> None:
    current = paragraph._p.getnext()
    if current is not None:
        maybe = Paragraph(current, paragraph._parent)
        if marker in maybe.text:
            set_paragraph_text(maybe, text)
            return
    insert_after(paragraph, text)


def table_has_cell(table, needle: str) -> bool:
    for row in table.rows:
        for cell in row.cells:
            if needle in cell.text:
                return True
    return False


def add_table_row_once(table, values: list[str]) -> None:
    if table_has_cell(table, values[0]):
        return
    row = table.add_row()
    for idx, value in enumerate(values):
        row.cells[idx].text = value


def main() -> None:
    doc = Document(DOCX_PATH)

    set_paragraph_text(
        find_paragraph(doc, "针对传统车间安全巡检依赖人工值守"),
        "针对传统车间安全巡检依赖人工值守、实时性不足、告警难以闭环和责任追踪不清晰等问题，本文设计并实现了一套基于YOLOv8的车间安全智能监控系统。系统以多源视频为核心输入，融合安全帽与工服违规检测、电子围栏越界识别、烟火异常检测、重点区域闯入与异常行为识别、告警图片留存、事件审核、整改复核、AI辅助问答、趋势分析、报告生成、知识检索、设备管理、规则配置、模型切换和模型治理等功能，形成了从采集、识别、告警、AI分析、处置到复盘的完整业务链路。论文的主要工作包括：第一，围绕车间安全监管场景构建集实时检测、区域规则、责任归属、告警处置和数据持久化于一体的软件系统；第二，在YOLOv8基础上引入P2小目标检测头与CBAM注意力机制，以增强远距离、小尺寸安全帽目标的特征表达能力；第三，针对烟火检测场景设计深度学习模型与HSV颜色分析相结合的双模式方案，并对火灾、烟雾和重点区域闯入等高危事件提供包含时间、地点、设备、责任班组和处置建议的即时通知；第四，结合ByteTrack跟踪、时序平滑、告警去重、事件工单、整改建议、责任链和复核任务，将单帧检测结果转化为可追溯、可处置、可复盘的业务事件。实验结果表明，安全防护检测模型在验证集上的mAP50-95为0.79085，烟火检测模型在验证集上的Precision为0.78499。系统功能验收表明，平台能够稳定跑通采集、识别、告警、AI分析、处置和复盘的完整流程，端到端检查覆盖登录、自检、模型治理、离线识别、告警归档、事件审核、整改、复核、调度建议、AI问答、AI报告、多轮会话和知识检索等环节，具有较完整的工程应用价值。",
    )
    set_paragraph_text(
        find_paragraph(doc, "关键词："),
        "关键词：YOLOv8；车间安全；目标检测；告警闭环；责任追踪；AI辅助分析；FastAPI",
    )
    set_paragraph_text(
        find_paragraph(doc, "To address the limitations"),
        "To address the limitations of traditional workshop safety inspection, including reliance on manual monitoring, insufficient timeliness, incomplete alert closure, and unclear responsibility tracking, this thesis designs and implements an intelligent workshop safety monitoring system based on YOLOv8. The system takes multi-source video streams as the main input and integrates helmet and workwear violation detection, electronic-fence intrusion judgment, fire and smoke detection, key-area intrusion and abnormal behavior recognition, alert image archiving, incident review, corrective-action tracking, verification review, AI-assisted question answering, trend analysis, report generation, knowledge retrieval, device management, rule configuration, model switching, and model governance. It forms a complete business chain covering acquisition, recognition, alerting, AI analysis, disposal, and review. The system also maps high-risk incidents to responsible teams and owners by zone, and pushes urgent fire, smoke, and intrusion alerts with time, location, device, owner, and handling suggestions. Experiments show that the safety protection detection model achieves 0.79085 mAP50-95 on the validation set, and the fire-smoke detection model achieves 0.78499 Precision under the retained experiment logs. End-to-end verification demonstrates that the platform can stably support login, readiness checks, model governance, offline recognition, alert archiving, incident review, corrective action, verification review, dispatch recommendation, AI query, AI report, multi-turn conversation, and knowledge retrieval.",
    )
    set_paragraph_text(
        find_paragraph(doc, "Key Words:"),
        "Key Words: YOLOv8; workshop safety; object detection; alert closure; responsibility tracking; AI-assisted analysis; FastAPI",
    )

    set_paragraph_text(
        find_paragraph(doc, "结合车间安全监控场景，本文需要解决的核心问题"),
        "结合车间安全监控场景，本文需要解决的核心问题可以概括为四个方面：一是如何在复杂背景、远距离小目标和人员遮挡情况下提高安全防护目标识别能力；二是如何将视觉模型输出转化为稳定、可追溯的业务告警事件；三是如何把告警进一步关联到区域、班组、责任人和复核任务，使处置过程具备闭环管理意义；四是如何将模型训练、实时监控、告警管理、AI辅助分析、事件处置、模型治理和运行维护组织成一个可运行的软件工程系统。",
    )
    set_paragraph_text(
        find_paragraph(doc, "围绕上述问题，本文形成了"),
        "围绕上述问题，本文形成了“检测模型增强、规则策略约束、事件闭环管理、AI辅助分析、平台治理实现”的技术路线。模型层面以YOLOv8为基础，引入P2小目标检测头和CBAM注意力机制；规则层面结合ByteTrack跟踪、电子围栏、多帧确认和告警去重；业务层面将告警升级为事件工单，并配置整改建议、责任追踪、区域责任映射、复核任务和高危通知；平台层面提供设备管理、规则配置、模型切换、模型治理、系统自检、运行健康监控和端到端验收脚本，从而支撑系统稳定运行和论文演示。",
    )

    table0 = doc.tables[0]
    add_table_row_once(table0, ["AI辅助与报告生成", "告警问答、趋势分析、AI报告、多轮会话、知识检索", "第3章、第4章、第5章"])
    add_table_row_once(table0, ["责任归属与高危通知", "区域责任映射、班组负责人、火灾烟雾即时通知", "第3章、第4章、第5章"])

    set_paragraph_text(
        find_paragraph(doc, "综合来看，系统设计可从视觉识别、安全运营和工程治理三个层面进行归纳。"),
        "综合来看，系统设计可从视觉识别、安全运营、AI辅助和工程治理四个层面进行归纳。视觉识别层面关注目标检测、注意力增强、小目标检测、目标跟踪与时序平滑；安全运营层面关注告警入库、事件工单、整改复查、责任追踪、区域责任映射和高危通知；AI辅助层面关注告警问答、趋势分析、报告生成、知识检索和多轮会话；工程治理层面关注多摄像头接入、运维审计、模型版本、发布审批、回滚记录、系统自检和运行健康监控。四个层面共同支撑系统从风险识别、事件处置到复盘改进的完整闭环。",
    )
    set_paragraph_text(
        find_paragraph(doc, "在需求分析基础上，系统被划分为若干职责明确的功能模块"),
        "在需求分析基础上，系统被划分为若干职责明确的功能模块，包括用户登录鉴权模块、实时视频监控模块、目标检测与跟踪模块、电子围栏模块、烟火检测模块、告警管理模块、事件闭环模块、责任归属与通知模块、AI辅助分析模块、离线检测模块、设备与规则管理模块、模型切换与模型治理模块、运行健康监控模块和数据可视化模块。其中，实时视频监控模块负责采集摄像头画面并在前端实时显示；目标检测与跟踪模块负责对视频帧中的人员与风险目标进行识别、关联和时序确认；责任归属与通知模块负责将风险事件匹配到区域班组和负责人，并在火灾、烟雾、重点区域闯入等高危事件发生时向管理员推送时间、地点和处置建议；AI辅助分析模块负责告警问答、趋势分析、报告生成和知识检索；模型治理模块则用于维护模型版本、发布评审、回滚记录和运行健康状态。",
    )
    table2 = doc.tables[2]
    add_table_row_once(table2, ["事件闭环模块", "负责事件审核、整改建议、整改任务、复核任务和责任追踪"])
    add_table_row_once(table2, ["责任归属与通知模块", "负责区域责任映射、高危事件即时通知和责任人直达提醒"])
    add_table_row_once(table2, ["AI辅助分析模块", "负责告警问答、趋势分析、报告生成、知识检索和多轮会话"])
    add_table_row_once(table2, ["平台治理模块", "负责设备管理、规则配置、模型治理、系统自检和运行健康监控"])

    set_paragraph_text(
        find_paragraph(doc, "数据库部分主要围绕告警事件管理展开。"),
        "数据库部分围绕告警事件、事件工单、责任归属、模型治理和运维审计展开。结合项目实现，告警记录表需要存储事件编号、时间戳、告警类型、事件描述、关联截图或输出文件路径、来源设备、区域名称、风险等级、检测置信度和复核状态等字段；事件工单表进一步保存事件状态、责任班组、责任人、联系电话、整改建议、复核结果和更新时间；区域责任档案表用于维护区域、班组、负责人、企业微信用户和高危通知开关之间的映射关系。此类结构既能满足历史追溯与统计分析要求，也便于前端页面在筛选、闭环处置和责任追踪时快速展示结果。",
    )
    table3 = doc.tables[3]
    add_table_row_once(table3, ["source_device_code", "告警来源设备编号"])
    add_table_row_once(table3, ["zone_name", "告警发生区域或责任区域"])
    add_table_row_once(table3, ["severity", "风险等级，如medium、high、critical"])
    add_table_row_once(table3, ["review_status", "检测审核状态，用于人工复核和误报治理"])
    add_table_row_once(table3, ["responsible_team / owner_name", "事件关联的责任班组和责任人"])

    set_paragraph_text(
        find_paragraph(doc, "当检测模块确认发生违规或火情事件后"),
        "当检测模块确认发生违规、火情或重点区域闯入事件后，系统会立即构造告警描述，并收集事件类别、发生时间、截图路径、来源设备、区域名称、目标轨迹ID、置信度和风险等级等关键信息，随后通过告警管理器写入MySQL数据库。告警入库后，系统会自动生成或合并事件工单，并根据区域责任档案补充责任班组、责任人、联系电话和企业微信用户等信息，使告警从单纯的风险提示进一步转化为可派发、可跟踪和可复核的管理对象。",
    )
    notify_para = find_paragraph(doc, "邮件推送模块则承担高风险事件的外部通知职责。")
    set_paragraph_text(
        notify_para,
        "外部通知模块承担高风险事件的主动提醒职责。系统除支持SMTP邮件通知外，还扩展了企业微信机器人和企业微信应用消息配置；对于火灾、烟雾、重点区域闯入和critical等级事件，通知内容会包含时间、地点、设备编号、责任班组、责任人、联系电话、抓拍路径和处置建议，便于管理员第一时间判断风险位置并安排现场核查。为了避免重复推送，系统结合事件状态、通知时间和告警合并窗口进行控制，使通知既能及时到达，又不会因为连续帧检测造成信息轰炸。",
    )
    ensure_paragraph_after(
        notify_para,
        "区域责任映射",
        "区域责任映射是告警闭环中的关键补充。系统通过zone_responsibility_profiles表维护区域与班组、负责人、联系方式和直达通知开关之间的关系；当检测结果进入事件工单后，平台自动将责任信息展示在事件列表、闭环工作台和责任链中。这样一来，系统不仅能够说明“发生了什么风险”，还能够说明“风险发生在哪里、由哪个班组负责、谁需要第一时间处理”，从而增强告警的管理意义。",
    )

    set_paragraph_text(
        find_paragraph(doc, "从功能层面看，系统已经实现用户登录鉴权"),
        "从功能层面看，系统已经实现用户登录鉴权、实时视频监控、电子围栏绘制、安全帽与工服检测、烟火检测、重点区域闯入与异常行为识别、历史记录查询、统计图展示、离线文件检测、参数配置、模型切换、设备管理、规则配置、事件闭环、区域责任映射、高危通知、AI问答、AI报告和模型治理等功能。结合本地运行测试结果可以验证：摄像头或离线视频能够输出检测结果，告警能够写入数据库并保存截图，事件能够进入审核、整改、复核和调度流程，AI模块能够围绕告警数据进行问答和报告生成，平台维护页面能够展示自检、健康状态和模型治理信息。",
    )
    table8 = doc.tables[8]
    add_table_row_once(table8, ["事件审核与整改闭环", "通过，可完成审核、整改任务、复核任务和责任链查看"])
    add_table_row_once(table8, ["区域责任映射", "通过，可配置区域班组、责任人、电话和高危直达通知"])
    add_table_row_once(table8, ["AI问答与报告生成", "通过，可完成告警问答、趋势分析、报告生成和多轮会话"])
    add_table_row_once(table8, ["系统自检与模型治理", "通过，可查看运行健康、模型版本、发布评审和维护预演"])
    add_table_row_once(table8, ["端到端业务链路验收", "通过，19项检查全部成功，覆盖采集、识别、告警、AI分析、处置和复盘"])

    set_paragraph_text(
        find_paragraph(doc, "测试结果可以从功能正确性、异常处理和用户操作流畅性三个角度描述。"),
        "测试结果可以从功能正确性、异常处理、用户操作流畅性和业务闭环完整性四个角度描述。例如摄像头断开时是否提示，告警重复触发时是否合并，事件处置后状态是否同步更新，整改任务和复核任务是否能够生成，AI报告是否能够基于历史数据给出分析，高危事件是否能够带时间地点和责任人信息进行通知，这些都能体现系统工程质量。",
    )
    set_paragraph_text(
        find_paragraph(doc, "从测试充分性角度看，系统测试还应覆盖异常输入和边界场景。"),
        "从测试充分性角度看，系统测试还应覆盖异常输入和边界场景。例如摄像头被占用或断开时是否返回明确状态，离线检测上传非视频文件时是否给出提示，模型文件不存在时是否自动回退，重复告警是否会被合并，事件处置后前端状态是否同步刷新，AI远程模型不可用时是否能够切换到本地可用链路。项目补充的端到端验收脚本对登录、自检、模型治理、离线识别、告警归档、事件审核、整改、复核、调度建议、AI问答、AI报告、多轮会话和知识检索等19项检查进行了验证，结果全部通过，说明系统具备较稳定的演示与交付基础。",
    )

    set_paragraph_text(
        find_paragraph(doc, "虽然当前系统已经具备较完整的功能与一定的实验支撑"),
        "虽然当前系统已经具备较完整的功能与一定的实验支撑，但仍存在若干可继续提升之处。首先，复杂遮挡、逆光和远距离小目标场景下的稳定性仍有优化空间；其次，改进模型的完整量化日志未统一保留，不利于论文中进行严格的数值对比；再次，烟火检测在低质量视频源、强反光和小火点场景下仍需更多样本验证；最后，当前责任归属主要基于区域、班组和负责人配置，尚未实现对具体员工身份的强识别。若后续需要将违规行为直接匹配到员工本人，还需要进一步引入人脸识别、工牌OCR或门禁排班联动，并处理隐私合规、识别准确率和人员档案维护等问题。",
    )

    set_paragraph_text(
        find_paragraph(doc, "本文围绕车间安全监管需求，设计并实现了一套"),
        "本文围绕车间安全监管需求，设计并实现了一套基于YOLOv8的车间安全智能监控系统。系统以实时视频分析为主线，集成了安全帽与工服违规检测、电子围栏越界识别、烟火双模式检测、重点区域闯入与异常行为识别、历史记录管理、告警图片留存、事件审核、整改建议、责任追踪、复核任务、AI辅助分析、离线检测、模型切换和平台治理等功能。结合训练结果、功能测试和端到端验收结果，可以认为该系统已具备较好的原型演示能力和较完整的工程应用价值。",
    )
    set_paragraph_text(
        find_paragraph(doc, "综合来看，本文的完成工作可以概括为三个层次"),
        "综合来看，本文的完成工作可以概括为四个层次：算法层面完成了基于YOLOv8的安全防护与烟火检测模型训练和改进尝试；系统层面完成了多源视频接入、实时检测、电子围栏、告警记录、离线检测、模型切换和统计展示等核心功能；业务闭环层面完成了告警生成、图片留存、事件审核、整改建议、责任追踪、复核任务和高危通知；工程管理层面补充了AI辅助分析、设备管理、规则配置、模型治理、系统自检、运行健康监控和端到端验收脚本，使系统能够围绕采集、识别、告警、AI分析、处置和复盘形成连续业务链路。",
    )
    set_paragraph_text(
        find_paragraph(doc, "未来可进一步补充和清洗数据集"),
        "未来可进一步补充和清洗数据集，提高模型在复杂环境和小目标场景下的鲁棒性；保留更加完整的实验日志和对比数据，便于构建更加规范的论文实验章节；在身份归属方面，可以引入人脸识别、工牌OCR、门禁考勤和排班数据联动，使系统从区域责任追踪进一步扩展到员工级风险确认；在通知处置方面，可以加入移动端确认、消息回执、超时升级和应急预案联动；在平台能力方面，可以继续完善多摄像头统一调度、WebSocket消息推送、权限细化、风险趋势预测和自动化训练流水线，增强系统可扩展性。",
    )

    doc.save(DOCX_PATH)


if __name__ == "__main__":
    main()
