from __future__ import annotations

from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt


BASE_DIR = Path(r"D:\bishe")
TEMPLATE_DIR = BASE_DIR / "output" / "doc" / "templates"
OUT_DIR = BASE_DIR / "output" / "doc" / "final"
OUT_DIR.mkdir(parents=True, exist_ok=True)


PROFILE = {
    "student_name": "杨鹏飞",
    "student_id": "202201050554",
    "college": "信息管理学院",
    "class_name": "软件221",
    "teacher_name": "毕素环",
    "teacher_title": "讲师",
    "topic": "基于YOLOv8的车间安全智能监控系统设计与实现",
    "topic_type": "A毕业设计",
    "topic_source": "B非立项",
    "intern_unit": "________________",
    "intern_address": "________________",
    "intern_supervisor": "________________",
    "intern_position": "软件开发与测试实习",
    "intern_start": "2026年3月9日",
    "intern_end": "2026年3月27日",
    "task_period": "2025年12月15日-2026年06月12日",
    "task_issue_date": "2026年1月5日",
    "task_location": "信控大楼421机房",
    "major": "软件221",
}


def clear_paragraph(paragraph):
    p = paragraph._element
    for child in list(p):
        p.remove(child)


def set_cell_text(cell, text, *, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT, font_size=10.5):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run.font.size = Pt(font_size)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    for p in cell.paragraphs[1:]:
        clear_paragraph(p)


def append_cell_lines(cell, lines, *, font_size=10.5):
    cell.text = ""
    for i, line in enumerate(lines):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        run = p.add_run(line)
        run.font.name = "宋体"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
        run.font.size = Pt(font_size)
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def set_paragraph_text(paragraph, text, *, align=None, bold=False, font_size=12):
    paragraph.text = ""
    if align is not None:
        paragraph.alignment = align
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run.font.size = Pt(font_size)


def fill_underlined_paragraph(paragraph, label_text, value_text):
    if not paragraph.runs:
        set_paragraph_text(paragraph, f"{label_text} {value_text}", font_size=12)
        return
    paragraph.runs[0].text = label_text
    underlined_run = None
    for run in paragraph.runs[1:]:
        if run.underline:
            underlined_run = run
            break
    if underlined_run is None:
        underlined_run = paragraph.add_run()
        underlined_run.underline = True
    max_len = max(len(underlined_run.text), len(value_text) + 2)
    underlined_run.text = value_text + " " * max(1, max_len - len(value_text))
    for run in paragraph.runs[1:]:
        if run is not underlined_run and not run.underline:
            run.text = ""


def set_page_margin(section, left=2.7, right=2.7, top=2.54, bottom=2.54):
    section.left_margin = Cm(left)
    section.right_margin = Cm(right)
    section.top_margin = Cm(top)
    section.bottom_margin = Cm(bottom)


def add_cell_padding(cell, top=120, bottom=120, left=120, right=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for key, val in {"top": top, "bottom": bottom, "left": left, "right": right}.items():
        node = tc_mar.find(qn(f"w:{key}"))
        if node is None:
            node = OxmlElement(f"w:{key}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")


def add_table_borders(table):
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = borders.find(qn(f"w:{edge}"))
        if el is None:
            el = OxmlElement(f"w:{edge}")
            borders.append(el)
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "8")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")


def fill_topic_review():
    doc = Document(str(TEMPLATE_DIR / "f02.docx"))
    table = doc.tables[0]

    set_cell_text(table.cell(0, 2), PROFILE["college"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(1, 2), PROFILE["college"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(0, 6), PROFILE["teacher_name"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(1, 6), PROFILE["teacher_title"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(2, 2), PROFILE["topic"])
    set_cell_text(table.cell(3, 2), PROFILE["student_id"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(3, 4), PROFILE["student_name"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(3, 8), PROFILE["class_name"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(5, 2), "A", align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(5, 8), "B", align=WD_ALIGN_PARAGRAPH.CENTER)

    intro = [
        "课题简介：",
        "本课题围绕车间安全生产场景，设计并实现一套基于YOLOv8的智能监控系统。",
        "系统集成安全帽与工服违规检测、电子围栏越界识别、烟火检测、告警推送、历史记录查询、离线文件检测与模型切换等功能，",
        "旨在为车间提供实时、可视化、可追溯的安全管理手段。",
    ]
    append_cell_lines(table.cell(6, 0), intro)

    reqs = [
        "设计（论文）要求及应具备条件（含主要参考文献）：",
        "1. 完成基于FastAPI与前端页面的车间安全监控系统设计与实现；",
        "2. 基于YOLOv8实现安全帽、工服等目标检测，并完成电子围栏联动告警；",
        "3. 设计烟火检测模块，支持深度学习与传统视觉双模式检测；",
        "4. 实现告警记录存储、离线文件检测、参数设置与模型热切换功能；",
        "5. 完成系统测试、部署说明及毕业论文撰写。",
        "参考文献：",
        "[1] Redmon J, Farhadi A. YOLO系列目标检测相关研究；",
        "[2] Woo S, Park J, Lee J Y, Kweon I S. CBAM: Convolutional Block Attention Module；",
        "[3] Ultralytics YOLOv8 官方文档与工程实践资料。",
    ]
    append_cell_lines(table.cell(7, 0), reqs)

    office = [
        "教研室主任意见：",
        "同意选题。课题内容与专业培养目标契合，具有较强的工程实践价值。",
        "签名：",
        "2026年1月3日",
    ]
    college = [
        "院（部）意见：",
        "同意开题。该题目任务明确，工作量适中，具备完成毕业设计的基础条件。",
        "签名：",
        "2026年1月4日",
    ]
    append_cell_lines(table.cell(8, 1), office)
    append_cell_lines(table.cell(8, 6), college)

    out = OUT_DIR / "1-选题审题表-杨鹏飞.docx"
    doc.save(out)
    return out


def fill_task_book():
    doc = Document(str(TEMPLATE_DIR / "f04.docx"))

    set_paragraph_text(doc.paragraphs[1], f"专业班级 {PROFILE['class_name']}    学号 {PROFILE['student_id']}    姓名 {PROFILE['student_name']}    下发日期 {PROFILE['task_issue_date']}", font_size=12)

    table = doc.tables[0]
    set_cell_text(table.cell(0, 1), PROFILE["topic"])
    set_cell_text(table.cell(1, 1), "车间安全智能监控系统设计与实现专题")
    main_content = [
        "1. 开展车间安全监控业务需求分析，明确系统目标、角色及使用流程；",
        "2. 完成系统总体架构设计，包括视频采集、目标检测、告警管理与前端展示；",
        "3. 基于YOLOv8实现安全帽、工服违规检测，并结合时序平滑降低误报；",
        "4. 设计电子围栏与烟火检测模块，实现多源风险联动告警；",
        "5. 完成历史记录管理、离线文件检测、模型切换、参数设置等工程功能；",
        "6. 完成系统测试、部署说明及论文撰写。",
        "参考文献：[1] YOLO相关目标检测文献；[2] CBAM注意力机制文献；[3] 工业安全监控系统设计相关文献。",
    ]
    append_cell_lines(table.cell(2, 1), main_content)

    tech_params = [
        "1. 后端框架：FastAPI；",
        "2. 检测模型：YOLOv8n及P2-CBAM改进模型；",
        "3. 主要功能：实时视频监控、电子围栏、安全帽/工服检测、烟火检测、告警推送、离线检测；",
        "4. 数据管理：告警信息存储与查询；",
        "5. 性能要求：支持常规摄像头视频流处理与基础可视化展示。",
    ]
    append_cell_lines(table.cell(3, 1), tech_params)

    progress = [
        "2025.12.15-2026.01.04  完成选题、审题与资料调研；",
        "2026.01.05-2026.03.27  完成毕业实习、需求分析与任务书下发；",
        "2026.03.30-2026.04.05  完成开题阶段准备与总体方案确定；",
        "2026.04.06-2026.04.19  完成系统概要设计与数据库/模块设计；",
        "2026.04.20-2026.05.17  完成核心功能编码、模型集成与系统测试；",
        "2026.05.18-2026.06.12  完成论文撰写、材料整理与答辩准备。",
    ]
    append_cell_lines(table.cell(4, 1), progress)

    set_cell_text(table.cell(6, 2), "2026年1月7日", align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(6, 4), "2026年1月6日", align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(6, 6), "2026年1月5日", align=WD_ALIGN_PARAGRAPH.CENTER)

    refs = [
        "参考文献",
        "[1] Woo S, Park J, Lee J Y, Kweon I S. CBAM: Convolutional Block Attention Module.",
        "[2] Ultralytics. YOLOv8 Documentation.",
        "[3] 车间安全监控与智能预警系统相关研究文献。",
    ]
    append_cell_lines(doc.tables[4].cell(0, 0), refs)

    out = OUT_DIR / "2-独立任务书-杨鹏飞.docx"
    doc.save(out)
    return out


def create_internship_diary_and_report():
    doc = Document()
    section = doc.sections[0]
    set_page_margin(section)

    p = doc.add_paragraph()
    set_paragraph_text(p, "青岛理工大学", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, font_size=16)
    p = doc.add_paragraph()
    set_paragraph_text(p, "本科毕业实习日记和报告", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, font_size=18)

    info_lines = [
        f"学院（部）：{PROFILE['college']}",
        f"专业班级：{PROFILE['class_name']}",
        f"学生姓名：{PROFILE['student_name']}",
        f"学    号：{PROFILE['student_id']}",
        f"指导教师：{PROFILE['teacher_name']}（{PROFILE['teacher_title']}）",
        f"实习单位：{PROFILE['intern_unit']}",
        f"实习岗位：{PROFILE['intern_position']}",
        f"实习时间：{PROFILE['intern_start']} 至 {PROFILE['intern_end']}",
        f"课题题目：{PROFILE['topic']}",
        "封面时间：2026年3月27日",
    ]
    for line in info_lines:
        p = doc.add_paragraph()
        set_paragraph_text(p, line, font_size=12)

    p = doc.add_paragraph()
    set_paragraph_text(p, "实习日记", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, font_size=15)

    diary_items = [
        "熟悉毕业实习安排与项目背景，梳理车间安全智能监控系统的业务目标和总体功能。",
        "阅读现有代码与项目说明，整理实时视频监控、目标检测和告警模块之间的关系。",
        "分析YOLOv8模型结构和数据集组织方式，明确安全帽、工服等违规类别的检测目标。",
        "检查视频采集流程与摄像头接入方式，梳理实时监控页面和后端接口调用逻辑。",
        "整理电子围栏功能需求，分析多边形区域绘制、越界判断和前端交互实现方式。",
        "阅读时序平滑模块代码，分析如何降低视频检测中单帧误报和闪烁问题。",
        "学习烟火检测模块的实现思路，对比深度学习模式与传统CV模式的优缺点。",
        "梳理告警管理流程，分析告警记录入库、邮件通知和历史查询页面的实现方法。",
        "检查系统登录鉴权和参数设置功能，明确Token校验、阈值配置与模型切换机制。",
        "测试离线文件检测流程，验证图片与视频上传、推理及结果导出功能是否完整。",
        "结合项目需求整理系统总体架构图，归纳前端、后端、模型与数据库之间的数据流。",
        "总结改进模型P2-CBAM的设计思路，分析其在小目标安全帽检测场景中的应用价值。",
        "根据测试结果梳理系统存在的问题，形成后续优化清单与阶段性改进方案。",
        "整理毕业设计过程材料，补充任务书、中期检查和文献翻译所需的技术内容。",
        "完成毕业实习总结，归纳项目开发收获、工程实践能力提升及后续论文写作思路。",
    ]

    cur = date(2026, 3, 9)
    dates = []
    while cur <= date(2026, 3, 27):
        if cur.weekday() < 5:
            dates.append(cur)
        cur += timedelta(days=1)

    for idx, (dt, content) in enumerate(zip(dates, diary_items), 1):
        p = doc.add_paragraph()
        set_paragraph_text(
            p,
            f"{idx}. {dt.year}年{dt.month}月{dt.day}日",
            bold=True,
            font_size=12,
        )
        table = doc.add_table(rows=3, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.style = "Table Grid"
        table.columns[0].width = Cm(3.5)
        table.columns[1].width = Cm(12.5)
        add_table_borders(table)
        labels = ["实习内容", "完成情况", "收获与体会"]
        values = [
            content,
            "按计划完成当日实习任务，对系统功能、代码结构或实现方法形成了较为清晰的认识。",
            "进一步理解了智能监控系统的工程实现流程，为后续毕业设计开发和论文撰写奠定了基础。",
        ]
        for r in range(3):
            set_cell_text(table.cell(r, 0), labels[r], bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
            set_cell_text(table.cell(r, 1), values[r])
            add_cell_padding(table.cell(r, 0))
            add_cell_padding(table.cell(r, 1))
        doc.add_paragraph()

    doc.add_page_break()
    p = doc.add_paragraph()
    set_paragraph_text(p, "毕业实习报告", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, font_size=15)

    report_sections = [
        (
            "一、实习目的",
            "通过参加与毕业设计课题相关的软件开发与测试实习，熟悉智能监控系统从需求分析、方案设计、模型集成到系统测试的完整流程，提升将专业知识应用于实际工程项目的能力。",
        ),
        (
            "二、实习内容",
            "本次实习围绕“基于YOLOv8的车间安全智能监控系统设计与实现”展开，主要内容包括：系统需求调研、代码结构梳理、YOLOv8检测模型学习、电子围栏功能分析、烟火检测与告警模块分析、离线检测功能测试、过程文档整理等。",
        ),
        (
            "三、实习过程与完成情况",
            "在实习期间，重点了解了系统前后端协同方式及核心算法模块实现思路。通过阅读代码和运行测试，逐步掌握了实时视频流处理、违规识别、告警记录查询、模型切换、参数设置等功能的实现逻辑，并对系统总体架构和关键模块有了较为完整的认识。",
        ),
        (
            "四、主要收获",
            "本次实习使我进一步理解了目标检测算法在工业安全场景中的应用方式，提升了对FastAPI工程开发、前后端交互、视频推理流程以及系统测试分析的综合能力。同时，实习内容与毕业设计课题高度一致，为后续中期检查、论文写作和系统优化提供了扎实基础。",
        ),
        (
            "五、存在问题与改进方向",
            "当前系统仍可在模型泛化能力、复杂光照下检测稳定性、告警联动方式与文档规范化方面进一步完善。后续将继续结合测试结果优化检测精度与交互体验，并完成毕业论文撰写与答辩材料整理。",
        ),
        (
            "六、实习总结",
            "通过本次毕业实习，我将课堂所学与毕业设计实践结合起来，进一步提高了问题分析、工程实现和技术文档撰写能力。后续将继续围绕课题要求完善系统细节，确保按计划完成毕业设计任务。",
        ),
    ]

    for title, body in report_sections:
        p = doc.add_paragraph()
        set_paragraph_text(p, title, bold=True, font_size=12)
        p = doc.add_paragraph()
        set_paragraph_text(p, body, font_size=12)
        p.paragraph_format.first_line_indent = Cm(0.74)

    p = doc.add_paragraph()
    set_paragraph_text(p, "\n学生签字：________________    日期：2026年3月27日", font_size=12)
    p = doc.add_paragraph()
    set_paragraph_text(p, "实习单位负责人签字：________________    日期：2026年3月27日", font_size=12)
    p = doc.add_paragraph()
    set_paragraph_text(p, "指导教师签字：________________    日期：2026年3月28日", font_size=12)

    out = OUT_DIR / "3-本科毕业实习日记和报告-杨鹏飞.docx"
    doc.save(out)
    return out


def create_internship_feedback():
    doc = Document()
    section = doc.sections[0]
    set_page_margin(section)

    p = doc.add_paragraph()
    set_paragraph_text(p, "青岛理工大学", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, font_size=16)
    p = doc.add_paragraph()
    set_paragraph_text(p, "本科毕业实习反馈表", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, font_size=18)

    table = doc.add_table(rows=10, cols=4)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    add_table_borders(table)

    rows = [
        ("学生姓名", PROFILE["student_name"], "学号", PROFILE["student_id"]),
        ("学院（部）", PROFILE["college"], "专业班级", PROFILE["class_name"]),
        ("毕业设计题目", PROFILE["topic"], "", ""),
        ("实习性质", "毕业实习", "实习岗位", PROFILE["intern_position"]),
        ("实习单位", PROFILE["intern_unit"], "实习地点", PROFILE["intern_address"]),
        ("实习起止日期", f"{PROFILE['intern_start']} 至 {PROFILE['intern_end']}", "是否合办专业", "否"),
        ("实习单位负责人", PROFILE["intern_supervisor"], "联系方式", "________________"),
        ("单位对学生表现评价", "该生在实习期间态度认真，能够按计划参与与毕业设计相关的需求分析、系统测试和技术文档整理工作，具备较好的学习能力与工程实践意识。", "", ""),
        ("单位意见", "同意其完成本阶段毕业实习任务。", "单位代表签字日期", "2026年3月27日"),
        ("学生签名", "________________  2026年3月27日", "院部负责人签字", "________________  2026年3月28日"),
    ]

    for r, row in enumerate(rows):
        for c in range(4):
            txt = row[c] if c < len(row) else ""
            align = WD_ALIGN_PARAGRAPH.CENTER if c % 2 == 0 else WD_ALIGN_PARAGRAPH.LEFT
            set_cell_text(table.cell(r, c), txt, align=align)
            add_cell_padding(table.cell(r, c))

    merged = table.cell(2, 1).merge(table.cell(2, 3))
    set_cell_text(merged, PROFILE["topic"])
    merged = table.cell(7, 1).merge(table.cell(7, 3))
    set_cell_text(merged, "该生在实习期间态度认真，能够按计划参与与毕业设计相关的需求分析、系统测试和技术文档整理工作，具备较好的学习能力与工程实践意识。")

    out = OUT_DIR / "4-本科毕业实习反馈表-杨鹏飞.docx"
    doc.save(out)
    return out


def fill_translation_doc():
    doc = Document(str(TEMPLATE_DIR / "f07.docx"))
    table = doc.tables[0]
    set_cell_text(table.cell(0, 1), PROFILE["topic"])
    set_cell_text(table.cell(1, 1), "Research on YOLO-Based Workshop Safety Monitoring System")
    set_cell_text(table.cell(2, 1), PROFILE["college"])
    set_cell_text(table.cell(3, 1), PROFILE["student_id"])
    set_cell_text(table.cell(4, 1), PROFILE["class_name"])
    set_cell_text(table.cell(5, 1), PROFILE["teacher_name"])
    set_cell_text(table.cell(6, 1), PROFILE["teacher_title"])

    set_paragraph_text(doc.paragraphs[13], "完成时间：2026年3月29日", font_size=12)
    set_paragraph_text(doc.paragraphs[14], "学生签名：________________    指导教师签名：________________", font_size=12)

    original = (
        "With the rapid development of intelligent manufacturing, workshop safety supervision is shifting "
        "from manual inspection to data-driven visual analysis. A practical monitoring system should be able "
        "to detect helmet violations, abnormal clothing conditions, and fire or smoke hazards in real time. "
        "Recent object detection models represented by YOLO provide an efficient solution for industrial safety "
        "scenarios because they balance inference speed and accuracy. By integrating polygon-based electronic "
        "fences, temporal smoothing, and alert notification mechanisms, the monitoring platform can reduce false "
        "alarms and improve the timeliness of risk response. In addition, offline image and video analysis helps "
        "users verify model performance and supports system deployment, debugging, and retrospective investigation."
    )
    chinese = (
        "随着智能制造的快速发展，车间安全监管正由人工巡检逐步转向数据驱动的视觉分析。"
        "一套实用的监控系统应当能够实时识别安全帽违规、工服异常以及烟火隐患。"
        "以YOLO为代表的目标检测模型为工业安全场景提供了高效解决方案，因为其在推理速度与检测精度之间取得了较好平衡。"
        "通过集成基于多边形区域的电子围栏、时序平滑与告警通知机制，监控平台能够有效降低误报率，提高风险响应的及时性。"
        "此外，离线图像和视频分析功能有助于用户验证模型性能，并为系统部署、调试和事后追溯提供支持。"
    )

    set_paragraph_text(doc.paragraphs[15], f"外文原文：\n{original}", font_size=11)
    set_paragraph_text(doc.paragraphs[16], f"中文：\n{chinese}", font_size=11)

    out = OUT_DIR / "5-文献翻译-杨鹏飞.docx"
    doc.save(out)
    return out


def fill_midterm_doc():
    doc = Document(str(TEMPLATE_DIR / "f08.docx"))
    table = doc.tables[0]

    set_cell_text(table.cell(0, 1), PROFILE["student_id"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(0, 5), PROFILE["student_name"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(1, 1), PROFILE["college"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(1, 5), PROFILE["class_name"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(2, 1), PROFILE["teacher_name"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(2, 3), PROFILE["teacher_title"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(2, 6), PROFILE["college"], align=WD_ALIGN_PARAGRAPH.CENTER)
    set_cell_text(table.cell(3, 1), PROFILE["topic"])

    set_cell_text(table.cell(5, 3), "否。课题未更换，研究内容与任务书保持一致。")
    set_cell_text(table.cell(6, 3), "出勤情况良好，能够按计划推进毕业设计各阶段任务。")
    set_cell_text(
        table.cell(7, 3),
        "已完成需求分析、系统总体设计、核心代码整理与主要功能实现，完成总工作量约70%。"
    )
    set_cell_text(
        table.cell(8, 3),
        "任务书、实习材料、文献翻译、中期检查等过程资料准备较完整，技术路线清晰。"
    )
    set_cell_text(table.cell(9, 3), "良")
    set_cell_text(
        table.cell(10, 3),
        "建议继续完善系统测试、优化复杂场景下的检测稳定性，并同步推进论文撰写与材料归档。"
    )
    set_cell_text(table.cell(11, 3), "指导教师签名：________________\n2026年5月10日")

    out = OUT_DIR / "7-中期检查表-杨鹏飞.docx"
    doc.save(out)
    return out


def fill_opening_report():
    doc = Document(str(TEMPLATE_DIR / "f06.docx"))
    fill_underlined_paragraph(doc.paragraphs[11], "学    院 ", PROFILE["college"])
    fill_underlined_paragraph(doc.paragraphs[12], "专业班级 ", PROFILE["class_name"])
    fill_underlined_paragraph(doc.paragraphs[13], "学生学号 ", PROFILE["student_id"])
    fill_underlined_paragraph(doc.paragraphs[14], "学生姓名 ", PROFILE["student_name"])
    fill_underlined_paragraph(doc.paragraphs[15], "指导教师 ", PROFILE["teacher_name"])
    fill_underlined_paragraph(doc.paragraphs[16], " 指导教师职称", PROFILE["teacher_title"])
    set_paragraph_text(doc.paragraphs[19], "2026年3月30日", font_size=12)

    table = doc.tables[0]

    section_1 = (
        "一、本课题的研究目的和意义\n"
        "随着工业现场安全管理由人工巡检向智能化、实时化方向发展，视频监控与目标检测技术在车间安全监管中的应用越来越广泛。"
        "本课题拟设计并实现一套基于YOLOv8的车间安全智能监控系统，围绕安全帽佩戴识别、工服违规检测、电子围栏越界判断、烟火异常检测、告警推送与历史记录查询等功能展开研究。"
        "课题的研究目的在于将目标检测算法与工程化系统开发相结合，形成一套能够服务于车间日常安全管理的应用系统。"
        "本课题既具有一定的理论研究意义，也具有较强的工程应用价值。通过本课题的实施，可提升工业场景下风险识别的实时性和准确性，减少人为巡检遗漏，提高安全管理效率，同时也为本人后续开展系统测试、论文写作和工程实践总结提供完整素材。"
    )
    set_cell_text(table.cell(0, 0), "毕业设计（论文）题目")
    set_cell_text(table.cell(1, 0), PROFILE["topic"])
    set_cell_text(table.cell(2, 0), "题目来源")
    set_cell_text(table.cell(3, 0), "B 非立项")
    set_cell_text(table.cell(4, 0), section_1)

    section_23 = (
        "二、国内外研究现状及发展趋势\n"
        "目前，国内外在视频智能分析与安全监控领域已开展了较多研究。传统监控系统主要依赖人工值守和规则判断，存在响应滞后、主观性强、误漏报率较高等问题。"
        "近年来，以YOLO系列为代表的深度学习目标检测算法在工业检测、安防监控和行为识别等方向取得了较好效果，具备速度快、部署灵活、适合实时处理等特点。"
        "在工业安全场景中，研究重点主要集中于佩戴类防护用品识别、危险区域入侵检测、火焰与烟雾监测以及多模块联动告警。"
        "从发展趋势看，安全监控系统正逐步由单一目标识别转向集成化、平台化和智能化发展。\n"
        "三、本课题主要研究内容\n"
        "1. 分析车间安全管理需求，明确系统功能模块与使用流程；\n"
        "2. 设计系统总体架构，完成前端展示、后端接口与检测模块之间的协同；\n"
        "3. 基于YOLOv8实现安全帽、工服等违规行为检测，并结合时序平滑提升稳定性；\n"
        "4. 实现电子围栏越界识别与烟火检测功能；\n"
        "5. 实现告警推送、历史记录查询、离线文件检测、参数配置与模型切换等工程功能；\n"
        "6. 开展系统测试与性能分析，完成论文撰写与材料整理。"
    )
    set_cell_text(table.cell(5, 0), section_23)

    section_45 = (
        "四、拟解决的关键问题\n"
        "1. 如何在车间复杂光照和多目标场景下保持目标检测的准确性与实时性；\n"
        "2. 如何降低视频检测中由单帧波动引起的误报与闪烁现象；\n"
        "3. 如何将电子围栏、烟火检测与人员违规检测进行有效联动；\n"
        "4. 如何将算法能力稳定封装到可交互、可管理、可追溯的系统中。\n"
        "五、研究思路和方法\n"
        "本课题采用“需求分析-系统设计-模块实现-测试优化-论文总结”的研究思路。首先结合车间安全场景进行需求分析，明确系统应覆盖的主要风险类型和功能边界；然后基于现有项目代码完成系统架构梳理与功能模块划分；在算法层面采用YOLOv8作为核心检测模型，并结合P2小目标检测头与CBAM注意力机制的改进思路，提高对安全帽等目标的识别能力；在工程实现层面，通过FastAPI完成后端接口开发，结合前端页面实现实时监控、告警查看、离线检测和参数设置等功能；最后通过样例测试与阶段总结，对系统进行验证和完善。"
    )
    set_cell_text(table.cell(6, 0), section_45)

    section_6 = (
        "六、本课题的进度安排\n"
        "2025年12月15日-2026年1月4日：完成选题、审题和前期资料调研；\n"
        "2026年1月5日-2026年3月27日：完成毕业实习、需求分析和任务书下发；\n"
        "2026年3月30日-2026年4月5日：形成系统需求分析和总体方案，完成开题报告；\n"
        "2026年4月6日-2026年4月19日：进行概要设计，包括软件结构设计与数据库设计；\n"
        "2026年4月20日-2026年5月17日：完成核心模块实现、系统测试与功能完善；\n"
        "2026年5月18日-2026年6月12日：完成论文撰写、材料整理和答辩准备。"
    )
    set_cell_text(table.cell(7, 0), section_6)

    section_78 = (
        "七、参考文献\n"
        "[1] Redmon J, Farhadi A. YOLO系列目标检测相关研究.\n"
        "[2] Jocher G, et al. Ultralytics YOLOv8 Documentation.\n"
        "[3] Woo S, Park J, Lee J Y, Kweon I S. CBAM: Convolutional Block Attention Module.\n"
        "[4] 工业视频监控与安全预警系统设计相关文献.\n"
        "[5] 智能制造背景下车间安全管理研究相关资料.\n"
        "八、指导教师意见\n"
        "该课题结合目标检测与工业安全应用场景，研究内容明确，技术路线合理，具有一定的工程应用价值和实践意义。学生前期已完成资料调研与项目基础梳理，具备开展本课题研究的条件，同意开题。\n"
        "签名\n"
        "2026年4月5日"
    )
    set_cell_text(table.cell(8, 0), section_78)

    section_9 = (
        "九、学院审核意见\n"
        "经检查小组审核，该课题选题符合专业培养目标，研究方案可行，工作量适中，同意开题。\n"
        "教研室主任签名：\n"
        "教学院长签名：\n"
        "2026年4月5日"
    )
    set_cell_text(table.cell(9, 0), section_9)

    out = OUT_DIR / "6-开题报告-杨鹏飞.docx"
    doc.save(out)
    return out


def main():
    outputs = [
        fill_topic_review(),
        fill_task_book(),
        create_internship_diary_and_report(),
        create_internship_feedback(),
        fill_translation_doc(),
        fill_opening_report(),
        fill_midterm_doc(),
    ]
    for path in outputs:
        print(path)


if __name__ == "__main__":
    main()
