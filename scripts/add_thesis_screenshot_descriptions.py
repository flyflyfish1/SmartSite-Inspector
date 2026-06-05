from __future__ import annotations

import shutil
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.text.paragraph import Paragraph
from docx.shared import Pt


DOCX_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.docx")
BACKUP_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.backup-before-screenshot-descriptions.docx")

DESCRIPTIONS = {
    "图4-13 平台级安全监管总览界面": (
        "平台级安全监管总览界面用于集中展示系统当前运行态势。页面上方以指标卡形式显示在线设备、"
        "启用规则、处理中事件和24小时审计量，便于管理员快速判断系统是否处于正常运行状态；中部通过"
        "趋势图、类型分布图和健康检查列表展示告警变化、风险类型构成以及关键服务状态；下方进一步汇总"
        "高风险区域、高风险设备、事件状态和班组评分。演示时可以先进入该页面点击“刷新总览”，向评委"
        "说明系统已经将设备接入、规则识别、告警统计和健康监测统一到一个监管入口中。"
    ),
    "图4-14 摄像头与边缘设备台账界面": (
        "摄像头与边缘设备台账界面用于维护多源视频接入信息。管理员可以在左侧录入设备编号、设备名称、"
        "真实视频源地址、安装位置、所属区域、设备分组和风险分数，并通过“测试视频源”验证地址可用性，"
        "确认无误后点击“写入设备台账”完成设备登记。右侧设备列表展示设备所属区域、台账状态和运行状态，"
        "下方区域用于查看多路运行态势和当前预览画面。该页面对应业务链路中的“采集”环节，是后续风险识别"
        "和责任追踪的基础。"
    ),
    "图4-15 规则引擎与组合告警策略界面": (
        "规则引擎与组合告警策略界面用于配置不同场景下的安全识别规则。管理员可以设置规则编号、规则名称、"
        "识别类别、告警等级、摄像头范围、区域名称、持续秒数和优先级等参数，并在规则条件说明中描述触发"
        "条件。保存后，规则会进入右侧规则列表，系统在检测到安全帽、工服、烟雾、明火或区域闯入等风险时，"
        "按照规则等级、持续时间和命中区域自动生成告警。演示时可以新增一条规则，说明系统支持按区域、设备"
        "和风险类别灵活配置监管策略。"
    ),
    "图4-16 事件工单与处置闭环界面": (
        "事件工单与处置闭环界面用于完成告警生成后的审核和整改追踪。检测模块产生风险告警后，系统会自动"
        "生成事件编号、标题、类型、等级、设备、区域和审核状态，并保留现场截图作为证据。管理员可以在该"
        "页面修改事件状态、填写处理人、补充处理意见，完成认领、整改、关闭和复核等操作。该界面体现了系统"
        "从“发现风险”到“有人处理、有记录可查、有结果可复盘”的闭环管理能力。"
    ),
    "图4-17 离线文件检测界面": (
        "离线文件检测界面用于对历史图片或视频进行补充检测。页面上方展示上传大小、视频帧数、模型状态和"
        "待复核样本数量，左侧提供拖拽上传区域，支持JPG、PNG、MP4、AVI等常见格式；上传完成后，系统会调用"
        "当前模型进行检测，并输出带标注的检测结果文件。该功能适合在没有实时摄像头、需要复盘历史素材或课堂"
        "演示模型识别效果时使用。"
    ),
    "图4-18 AI分析与自动报告界面": (
        "AI分析与自动报告界面提供告警问答、趋势分析、知识检索和报告生成能力。左侧显示历史会话，管理员"
        "可以选择已有问题继续追问；中间区域用于输入自然语言问题，例如“最近7天哪类违规最多”或“本周最危险"
        "的区域是什么”；页面下方提供快捷分析按钮，右侧可以设置报告天数并生成自动报告，同时支持邮件和企业"
        "微信推送。该页面对应业务链路中的“AI分析”和“复盘”环节，能够把告警数据转化为管理建议。"
    ),
    "图4-19 系统参数与上线自检界面": (
        "系统参数与上线自检界面用于平台化运维管理。页面以检查项形式展示数据库连接、检测模型、告警证据"
        "目录、上传缓存目录、检测输出目录、前端静态目录、登录限流和大模型服务等状态，并在右侧列出上线前"
        "仍需处理的阻塞项或提醒项。管理员可以点击“刷新上线自检”重新执行检查，快速确认系统是否满足演示或"
        "部署条件。该页面体现了系统自检、模型治理、通知配置和运行健康监控等平台化管理能力。"
    ),
}


def insert_paragraph_before(target: Paragraph) -> Paragraph:
    new_p = OxmlElement("w:p")
    target._p.addprevious(new_p)
    return Paragraph(new_p, target._parent)


def format_body(paragraph: Paragraph) -> None:
    paragraph.style = paragraph.part.document.styles["Normal"]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.first_line_indent = Pt(24)
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)


def has_description_before(caption: Paragraph, lead: str) -> bool:
    previous = caption._p.getprevious()
    while previous is not None:
        paragraph = Paragraph(previous, caption._parent)
        text = paragraph.text.strip()
        if text:
            return lead in text
        previous = previous.getprevious()
    return False


def main() -> None:
    if not BACKUP_PATH.exists():
        shutil.copy2(DOCX_PATH, BACKUP_PATH)

    doc = Document(DOCX_PATH)
    inserted = 0

    for caption_text, description in DESCRIPTIONS.items():
        caption = next((p for p in doc.paragraphs if p.text.strip() == caption_text), None)
        if caption is None:
            raise RuntimeError(f"Could not find caption: {caption_text}")

        if has_description_before(caption, description[:18]):
            continue

        image_paragraph_element = caption._p.getprevious()
        if image_paragraph_element is None:
            raise RuntimeError(f"Could not find image paragraph before: {caption_text}")

        image_paragraph = Paragraph(image_paragraph_element, caption._parent)
        desc = insert_paragraph_before(image_paragraph)
        desc.add_run(description)
        format_body(desc)
        inserted += 1

    doc.save(DOCX_PATH)
    print(f"Inserted {inserted} screenshot descriptions.")
    print(f"Backup: {BACKUP_PATH}")


if __name__ == "__main__":
    main()
