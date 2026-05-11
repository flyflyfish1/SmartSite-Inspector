from pathlib import Path

import win32com.client


BASE = Path(r"D:\bishe")
TEMPLATE = BASE / "output" / "doc" / "templates" / "f06.docx"
OUT = BASE / "output" / "doc" / "final" / "6-开题报告-杨鹏飞.docx"

PROFILE = {
    "college": "信息管理学院",
    "class_name": "软件221",
    "student_id": "202201050554",
    "student_name": "杨鹏飞",
    "teacher_name": "毕素环",
    "teacher_title": "讲师",
    "topic": "基于YOLOv8的车间安全智能监控系统设计与实现",
}


def set_cover_line(doc, para_index: int, label: str, value: str, line_len: int = 28):
    para = doc.Paragraphs(para_index).Range
    suffix = " " * max(6, line_len - len(value))
    text = f"{label}{value}{suffix}\r"
    para.Text = text
    total = para.Characters.Count
    underline_start = len(label) + 1
    underline_len = max(1, total - underline_start)
    doc.Range(para.Start + underline_start - 1, para.Start + total - 1).Font.Underline = 1
    doc.Range(para.Start, para.Start + len(label)).Font.Underline = 0


def set_plain_paragraph(doc, para_index: int, text: str):
    para = doc.Paragraphs(para_index).Range
    para.Text = text + "\r"
    doc.Paragraphs(para_index).Alignment = 1


def set_cell(table, row: int, col: int, text: str):
    # Word table indexes are 1-based. Cell text ends with \r\a automatically.
    table.Cell(row, col).Range.Text = text


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    word = win32com.client.DispatchEx("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    try:
        doc = word.Documents.Open(str(TEMPLATE))

        set_cover_line(doc, 12, "学    院 ", PROFILE["college"])
        set_cover_line(doc, 13, "专业班级 ", PROFILE["class_name"])
        set_cover_line(doc, 14, "学生学号 ", PROFILE["student_id"])
        set_cover_line(doc, 15, "学生姓名 ", PROFILE["student_name"])
        set_cover_line(doc, 16, "指导教师 ", PROFILE["teacher_name"])
        set_cover_line(doc, 17, " 指导教师职称 ", PROFILE["teacher_title"], line_len=25)
        set_plain_paragraph(doc, 20, "2026年3月30日")

        table = doc.Tables(1)
        set_cell(table, 2, 1, PROFILE["topic"])
        set_cell(table, 4, 1, "B 非立项")

        section_1 = (
            "一、本课题的研究目的和意义\r"
            "随着工业现场安全管理由人工巡检向智能化、实时化方向发展，视频监控与目标检测技术在车间安全监管中的应用越来越广泛。"
            "本课题拟设计并实现一套基于YOLOv8的车间安全智能监控系统，围绕安全帽佩戴识别、工服违规检测、电子围栏越界判断、烟火异常检测、告警推送与历史记录查询等功能展开研究。"
            "课题的研究目的在于将目标检测算法与工程化系统开发相结合，形成一套能够服务于车间日常安全管理的应用系统。"
            "本课题既具有一定的理论研究意义，也具有较强的工程应用价值。通过本课题的实施，可提升工业场景下风险识别的实时性和准确性，减少人为巡检遗漏，提高安全管理效率，同时也为后续毕业设计系统实现、论文写作和工程实践总结提供完整素材。"
        )
        section_23 = (
            "二、国内外研究现状及发展趋势\r"
            "目前，国内外在视频智能分析与安全监控领域已开展了较多研究。传统监控系统主要依赖人工值守和规则判断，存在响应滞后、主观性强、误漏报率较高等问题。"
            "近年来，以YOLO系列为代表的深度学习目标检测算法在工业检测、安防监控和行为识别等方向取得了较好效果，具备速度快、部署灵活、适合实时处理等特点。"
            "在工业安全场景中，研究重点主要集中于佩戴类防护用品识别、危险区域入侵检测、火焰与烟雾监测以及多模块联动告警。"
            "从发展趋势看，安全监控系统正逐步由单一目标识别转向集成化、平台化和智能化发展。\r"
            "三、本课题主要研究内容\r"
            "1. 分析车间安全管理需求，明确系统功能模块与使用流程；\r"
            "2. 设计系统总体架构，完成前端展示、后端接口与检测模块之间的协同；\r"
            "3. 基于YOLOv8实现安全帽、工服等违规行为检测，并结合时序平滑提升稳定性；\r"
            "4. 实现电子围栏越界识别与烟火检测功能，增强对高风险场景的监测能力；\r"
            "5. 实现告警推送、历史记录查询、离线文件检测、参数配置与模型切换等工程功能；\r"
            "6. 开展系统测试与性能分析，完成论文撰写与材料整理。"
        )
        section_45 = (
            "四、拟解决的关键问题\r"
            "1. 如何在车间复杂光照和多目标场景下保持目标检测的准确性与实时性；\r"
            "2. 如何降低视频检测中由单帧波动引起的误报与闪烁现象；\r"
            "3. 如何将电子围栏、烟火检测与人员违规检测进行有效联动；\r"
            "4. 如何将算法能力稳定封装到可交互、可管理、可追溯的系统中。\r"
            "五、研究思路和方法\r"
            "本课题采用“需求分析-系统设计-模块实现-测试优化-论文总结”的研究思路。首先结合车间安全场景进行需求分析，明确系统应覆盖的主要风险类型和功能边界；"
            "然后基于现有项目代码完成系统架构梳理与功能模块划分；"
            "在算法层面采用YOLOv8作为核心检测模型，并结合P2小目标检测头与CBAM注意力机制的改进思路，提高对安全帽等目标的识别能力；"
            "在工程实现层面，通过FastAPI完成后端接口开发，结合前端页面实现实时监控、告警查看、离线检测和参数设置等功能；"
            "最后通过样例测试与阶段总结，对系统进行验证和完善。"
        )
        section_6 = (
            "六、本课题的进度安排\r"
            "2025年12月15日-2026年1月4日：完成选题、审题和前期资料调研；\r"
            "2026年1月5日-2026年3月27日：完成毕业实习、需求分析和任务书下发；\r"
            "2026年3月30日-2026年4月5日：形成系统需求分析和总体方案，完成开题报告；\r"
            "2026年4月6日-2026年4月19日：进行概要设计，包括软件结构设计与数据库设计；\r"
            "2026年4月20日-2026年5月17日：完成核心模块实现、系统测试与功能完善；\r"
            "2026年5月18日-2026年6月12日：完成论文撰写、材料整理和答辩准备。"
        )
        section_78 = (
            "七、参考文献\r"
            "[1] Redmon J, Farhadi A. YOLO系列目标检测相关研究。\r"
            "[2] Jocher G, et al. Ultralytics YOLOv8 Documentation.\r"
            "[3] Woo S, Park J, Lee J Y, Kweon I S. CBAM: Convolutional Block Attention Module.\r"
            "[4] 工业视频监控与安全预警系统设计相关文献。\r"
            "[5] 智能制造背景下车间安全管理研究相关资料。\r"
            "八、指导教师意见\r"
            "该课题结合目标检测与工业安全应用场景，研究内容明确，技术路线合理，具有一定的工程应用价值和实践意义。学生前期已完成资料调研与项目基础梳理，具备开展本课题研究的条件，同意开题。\r"
            "签名\r"
            "2026年4月5日"
        )
        section_9 = (
            "九、学院审核意见\r"
            "经检查小组审核，该课题选题符合专业培养目标，研究方案可行，工作量适中，同意开题。\r"
            "教研室主任签名：\r"
            "教学院长签名：\r"
            "2026年4月5日"
        )

        set_cell(table, 5, 1, section_1)
        set_cell(table, 6, 1, section_23)
        set_cell(table, 7, 1, section_45)
        set_cell(table, 8, 1, section_6)
        set_cell(table, 9, 1, section_78)
        set_cell(table, 10, 1, section_9)

        doc.SaveAs2(str(OUT), FileFormat=16)
        doc.Close(False)
        print(OUT)
    finally:
        word.Quit()


if __name__ == "__main__":
    main()
