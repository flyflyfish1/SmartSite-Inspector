# -*- coding: utf-8 -*-
from __future__ import annotations

import csv
import shutil
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import matplotlib.pyplot as plt
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from PIL import Image


BASE = Path(r"d:\bishe\output\doc")
DOCX = BASE / "thesis_final_ascii.docx"
CHINESE_DOCX = BASE / "毕业论文-修订完善版-杨鹏飞.docx"
FIG_SRC = BASE / "generated_figures"
FIG_OUT = BASE / "generated_figures_bw"


def set_run_font(run, size=10.5, bold=False) -> None:
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run.font.size = Pt(size)
    run.bold = bold


def set_para_text(paragraph, text: str, size=10.5) -> None:
    paragraph.text = text
    for run in paragraph.runs:
        set_run_font(run, size=size)


def table_set_borders(table) -> None:
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    borders = tbl_pr.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        tbl_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = "w:" + edge
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "8")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")


def clear_cell_shading(cell) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), "FFFFFF")


def normalize_table(table) -> None:
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    table_set_borders(table)
    for r, row in enumerate(table.rows):
        for cell in row.cells:
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            clear_cell_shading(cell)
            for p in cell.paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                for run in p.runs:
                    set_run_font(run, size=10, bold=(r == 0))


def set_table_rows(table, rows: list[list[str]]) -> None:
    # Delete all existing rows except the first, then rebuild to the requested size.
    tbl = table._tbl
    while len(table.rows) > 1:
        tbl.remove(table.rows[-1]._tr)
    while len(table.rows) < len(rows):
        table.add_row()
    for r, values in enumerate(rows):
        row = table.rows[r]
        while len(row.cells) < len(values):
            # Existing thesis tables already have enough columns; this is a safety guard.
            break
        for c, value in enumerate(values):
            row.cells[c].text = value
    normalize_table(table)


def update_text_and_tables() -> None:
    doc = Document(str(DOCX))

    set_para_text(
        doc.paragraphs[23],
        "针对传统车间安全巡检依赖人工值守、实时性不足和误漏报较多的问题，本文设计并实现了一套基于YOLOv8的车间安全智能监控系统。系统以视频流为核心输入，融合安全帽与工服违规检测、电子围栏越界识别、烟火异常检测、邮件告警、历史记录查询、离线文件检测以及模型切换等功能，形成了从风险发现、规则判定、告警生成到事件留痕的完整业务闭环。论文的主要工作包括：第一，围绕车间安全监管场景构建集实时检测、电子围栏、告警处置和数据持久化于一体的软件系统；第二，在YOLOv8基础上引入P2小目标检测头与CBAM注意力机制，以增强远距离、小尺寸安全帽目标的特征表达能力；第三，针对烟火检测场景设计深度学习模型与HSV颜色分析相结合的双模式方案，提高模型权重缺失或复杂光照条件下的可用性；第四，结合ByteTrack跟踪、时序平滑和告警去重策略，将单帧检测结果转化为更稳定的业务事件。实验结果表明，安全防护检测模型在验证集上的mAP50-95为0.79085，烟火检测模型在验证集上的Precision为0.78499。需要强调的是，上述指标均来自特定验证集和实验设置，并不等同于真实车间全场景准确率。系统功能测试表明，系统能够较稳定地完成实时监控、违规识别、告警联动、历史查询、离线检测和模型切换任务，具有一定工程应用价值。同时，论文也对复杂光照、遮挡、小目标检测、多摄像头并发和实验日志完整性等限制进行了分析，为后续研究提供了改进方向。",
    )
    set_para_text(
        doc.paragraphs[27],
        "To address the limitations of traditional workshop safety inspection, including reliance on manual monitoring, insufficient timeliness, and unstable alerting results, this thesis designs and implements an intelligent workshop safety monitoring system based on YOLOv8. The system takes video streams as the main input and integrates helmet and workwear violation detection, electronic-fence intrusion judgment, fire and smoke detection, e-mail alerting, historical record query, offline file inspection, and model switching. The main contributions are as follows. First, a software system integrating real-time detection, electronic-fence management, alert handling, and data persistence is constructed for workshop safety supervision. Second, a P2 small-object detection head and the CBAM attention module are introduced to enhance feature representation for distant and small helmet targets. Third, a hybrid fire and smoke detection strategy combining deep-learning inference and HSV-based color analysis is designed to improve system availability when model weights are unavailable or the illumination condition is unstable. Fourth, ByteTrack, temporal smoothing, and alert de-duplication are used to convert frame-level detection outputs into more stable business events. Experimental results show that the safety-protection model obtains 0.79085 mAP50-95 on the validation set, and the fire-and-smoke model obtains 0.78499 precision on the validation set. These results are validation-set indicators under specific experimental settings rather than overall accuracy in real workshop scenarios. Functional tests indicate that the system can complete real-time monitoring, violation recognition, alert linkage, historical query, offline detection, and model switching in a relatively stable manner. The thesis also analyzes limitations such as complex illumination, occlusion, small-object detection, multi-camera concurrency, and incomplete experiment logs.",
    )

    set_para_text(doc.paragraphs[321], "在安全生产场景中，模型指标需要结合业务风险共同分析。本文不再使用单一“准确率”概念概括模型效果，而是分别选取安全防护检测任务中更严格反映定位质量的mAP50-95，以及烟火检测任务中反映误报控制能力的Precision作为代表性指标。")
    set_para_text(doc.paragraphs[323], "根据项目保留的results.csv文件，原始安全防护检测模型在第200轮训练结束后，验证集mAP50-95为0.79085。mAP50-95综合多个IoU阈值下的AP表现，相比单一mAP50更能反映目标定位质量，因此本文采用该指标说明安全防护检测模型的验证集表现。从训练曲线看，mAP50-95在后期趋于稳定，说明模型基本完成收敛。对于本系统而言，该结果可以支撑原型阶段的识别需求，但仍需要通过时序确认、告警去重和人工复核来应对真实场景中的遮挡、逆光、远距离小目标和设备差异。")
    set_para_text(doc.paragraphs[327], "安全防护检测模型的评价不能只看单个数值，还需要结合样本来源、类别差异、目标大小和实际测试画面进行解释。mAP50-95能够较严格地评价定位质量，但仍可能受到验证集规模与场景覆盖范围影响。")
    set_para_text(doc.paragraphs[328], "在系统应用中，漏检往往比少量误检更需要重视，因为漏检会导致真实风险未被发现。因此，结果分析应结合置信度分布、实际测试画面和业务阈值进行说明，从工程角度解释模型是否满足监控需求。")
    set_para_text(doc.paragraphs[329], "从结果解释角度看，安全防护检测模型的mAP50-95为0.79085，说明模型在当前验证集上具备一定定位和识别基础。但实验指标来自有限验证集，不能简单等同于真实车间全场景效果。真实环境中的逆光、遮挡、运动模糊和远距离小目标仍可能影响识别稳定性，因此系统又引入时序确认和告警去重机制，以提升实际使用中的可靠性。")

    set_para_text(doc.paragraphs[332], "烟火检测模型在50轮训练后，验证集Precision为0.78499。相较于安全防护检测任务，烟火检测更容易受到火焰形态变化、烟雾边界模糊、环境光照波动以及样本背景复杂度等因素影响，因此本文只选取Precision作为当前保留日志中较有代表性的量化说明。这一结果与视觉烟火检测研究中关于小目标、遮挡和复杂背景挑战的讨论基本一致[11,15]。尽管如此，该模型仍具有一定预警价值，能够在车间监控中承担早期风险提示任务。更重要的是，系统在工程实现中额外引入传统视觉兜底方案与连续帧确认机制，因此在真实部署场景中，其整体可用性并不完全依赖单一模型指标。")
    set_para_text(doc.paragraphs[336], "烟火检测模型的难点在于目标形态变化大、背景干扰多，并且小面积火焰或淡烟容易与光照、反光、粉尘混淆。实验分析时应将Precision与实际误报样例结合，而不是只给出一组脱离场景的整体指标。")
    set_para_text(doc.paragraphs[337], "对于高风险场景，系统可以通过调整阈值、增加时序确认或引入人工复核来平衡漏检和误检。本文说明这种策略，能够体现系统没有盲目依赖模型单帧输出，而是通过工程规则提升实际可用性。")
    set_para_text(doc.paragraphs[338], "烟火检测模型的Precision为0.78499，说明当前模型仍有继续优化空间。后续可以通过补充真实车间烟雾样本、增加弱光和反光场景数据增强、调整置信度阈值以及引入多帧确认来提升烟火检测模块的可用性。")

    # Evaluation metric table: keep only metrics actually used in the results.
    if len(doc.tables) >= 8:
        set_table_rows(
            doc.tables[5],
            [
                ["指标", "计算含义", "论文解释重点"],
                ["Precision", "预测为正样本的结果中真正为正样本的比例", "反映误报控制能力"],
                ["mAP50-95", "多个IoU阈值下AP均值", "更严格地反映目标定位质量"],
            ],
        )
        set_table_rows(
            doc.tables[6],
            [
                ["指标", "数值"],
                ["mAP50-95", "0.79085"],
            ],
        )
        set_table_rows(
            doc.tables[7],
            [
                ["指标", "数值"],
                ["Precision", "0.78499"],
            ],
        )
        for table in doc.tables:
            normalize_table(table)

    # Remove leftover long metric strings if any survived in ordinary paragraphs.
    leftovers = {
        "Precision 0.95653、Recall 0.93196、mAP50 0.97046和mAP50-95 0.79085": "mAP50-95 0.79085",
        "Precision 0.78499、Recall 0.65343、mAP50 0.75072和mAP50-95 0.48211": "Precision 0.78499",
        "Precision为0.95653，Recall为0.93196，mAP50为0.97046，mAP50-95为0.79085": "mAP50-95为0.79085",
        "Precision 0.78499、Recall 0.65343、mAP50 0.75072和mAP50-95 0.48211": "Precision 0.78499",
    }
    for para in doc.paragraphs:
        text = para.text
        for old, new in leftovers.items():
            text = text.replace(old, new)
        if text != para.text:
            set_para_text(para, text)

    doc.save(str(DOCX))


def read_csv_column(path: Path, column: str) -> tuple[list[float], list[float]]:
    epochs, values = [], []
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            epochs.append(float(row["epoch"]))
            values.append(float(row[column]))
    return epochs, values


def make_single_metric_plot(csv_path: Path, column: str, out_path: Path, ylabel: str, final_text: str) -> None:
    epochs, values = read_csv_column(csv_path, column)
    plt.rcParams["font.sans-serif"] = ["SimHei", "Noto Sans CJK SC", "Microsoft YaHei"]
    plt.rcParams["axes.unicode_minus"] = False
    fig, ax = plt.subplots(figsize=(12, 5.2), dpi=200)
    ax.plot(epochs, values, color="black", linewidth=2.0)
    ax.scatter([epochs[-1]], [values[-1]], color="black", s=28, zorder=3)
    ax.annotate(final_text, xy=(epochs[-1], values[-1]), xytext=(-120, 28), textcoords="offset points", arrowprops={"arrowstyle": "->", "color": "black"}, fontsize=11)
    ax.set_xlabel("Epoch")
    ax.set_ylabel(ylabel)
    ax.grid(True, color="0.85", linestyle="--", linewidth=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    fig.tight_layout()
    fig.savefig(out_path, facecolor="white")
    plt.close(fig)


def to_black_white_line_image(src: Path, dst: Path) -> None:
    img = Image.open(src).convert("RGB")
    # Force white background plus black/gray lines; remove any remaining colors.
    gray = img.convert("L")
    bw = gray.point(lambda p: 255 if p > 225 else 0, mode="1").convert("RGB")
    bw.save(dst, "PNG", optimize=True)


def update_images() -> dict[str, Path]:
    FIG_OUT.mkdir(parents=True, exist_ok=True)
    replacements: dict[str, Path] = {}
    for i in range(1, 17):
        src = FIG_SRC / f"image{i}.png"
        dst = FIG_OUT / f"image{i}.png"
        to_black_white_line_image(src, dst)
        replacements[f"word/media/image{i}.png"] = dst

    make_single_metric_plot(
        Path(r"d:\bishe\runs\detect\workshop_safety_model6\results.csv"),
        "metrics/mAP50-95(B)",
        FIG_OUT / "image17.png",
        "mAP50-95",
        "最终值 0.79085",
    )
    make_single_metric_plot(
        Path(r"d:\bishe\runs\detect\runs\detect\fire_smoke_model\results.csv"),
        "metrics/precision(B)",
        FIG_OUT / "image18.png",
        "Precision",
        "最终值 0.78499",
    )
    replacements["word/media/image17.png"] = FIG_OUT / "image17.png"
    replacements["word/media/image18.png"] = FIG_OUT / "image18.png"
    return replacements


def replace_docx_media(replacements: dict[str, Path]) -> None:
    tmp = BASE / "thesis_final_user_cleanup_tmp.docx"
    with ZipFile(DOCX, "r") as zin, ZipFile(tmp, "w", ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename in replacements:
                zout.writestr(item, replacements[item.filename].read_bytes())
            else:
                zout.writestr(item, zin.read(item.filename))
    shutil.copyfile(tmp, DOCX)
    shutil.copyfile(DOCX, CHINESE_DOCX)


def main() -> None:
    update_text_and_tables()
    replacements = update_images()
    replace_docx_media(replacements)
    print(CHINESE_DOCX)


if __name__ == "__main__":
    main()
