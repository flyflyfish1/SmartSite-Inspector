from __future__ import annotations

import shutil
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.shared import Pt
from docx.text.paragraph import Paragraph


DOCX_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.docx")
BACKUP_PATH = Path(r"C:\Users\86178\Desktop\毕业论文杨鹏飞.backup-before-20-references.docx")

REFERENCES = [
    "[1] 付苗苗, 邓淼磊, 张德贤. 深度神经网络图像目标检测算法综述[J]. 计算机系统应用, 2022, 31(7): 35-45.",
    "[2] 王振华, 李静, 张鑫月, 郑宗生, 卢鹏, 栾奎峰. 面向视频数据的深度学习目标识别算法综述[J]. 计算机工程, 2022, 48(4): 1-15.",
    "[3] 周雪, 梁超, 何均洋, 唐瀚林. 一体化多目标跟踪算法研究综述[J]. 电子科技大学学报, 2022, 51(5): 728-736.",
    "[4] 白培瑞, 王瑞, 刘庆一, 等. DS-YOLOv5: 一种实时的安全帽佩戴检测与识别模型[J]. 工程科学学报, 2023, 45(12): 2108-2117.",
    "[5] 方明, 孙腾腾, 邵桢. 基于改进YOLOv2的快速安全帽佩戴情况检测[J]. 光学精密工程, 2019, 27(5): 1196-1205.",
    "[6] 齐瑞洁, 袁玉英, 孙立云, 乔世超. 基于改进YOLOv8n的施工现场安全帽检测算法[J]. 电子测量技术, 2024, 47(13): 100-109.",
    "[7] 凌港, 赵杰, 莫定界, 张冬青. 基于改进YOLOv8s的矿井下安全帽佩戴检测[J]. 计算机系统应用, 2025, 34(2): 19-27.",
    "[8] 谢敏怡, 蒋作, 万学俊, 赵周洲, 潘文林. 基于改进YOLOv8的安全帽佩戴检测算法[J]. 软件导刊, 2026, 25(1): 172-183.",
    "[9] 杨瑞君, 李悦东, 叶璟. 基于改进YOLOv8的复杂场景下安全帽佩戴检测算法[J]. 电子测量技术, 2025, 48(17): 188-198.",
    "[10] 邓力, 周进, 刘全义. 基于改进YOLOv8的火焰与烟雾检测算法[J]. 清华大学学报(自然科学版), 2025, 65(4): 681-689.",
    "[11] 马庆禄, 鲁佳萍, 唐小垚, 段学锋. 改进YOLOv5s的公路隧道烟火检测方法[J]. 浙江大学学报(工学版), 2023, 57(4): 784-794.",
    "[12] 郭纪良, 刘莉, 何建. 基于改进YOLOv8的无人机航拍火灾检测算法[J]. 林业工程学报, 2025, 10(2): 111-122.",
    "[13] 冯艳玲, 韩毓莹, 余智美, 朱珉慧, 朱雨荷, 孙庆华. 基于改进YOLOv5s的森林烟火检测算法[J]. 计算机科学与应用, 2024, 14(4): 290-297.",
    "[14] 曲娜, 张晗, 时尚, 魏文龙. 复杂背景下基于改进YOLOv8n的隧道火灾检测算法[J]. 沈阳航空航天大学学报, 2025, 42(6): 71-77.",
    "[15] 孟令辰, 孟乔, 皇甫俊逸, 李鑫. 基于车载环境的交通目标跟踪[J]. 计算机系统应用, 2024, 33(3): 63-72.",
    "[16] Redmon J, Divvala S, Girshick R, Farhadi A. You only look once: unified, real-time object detection[C]//Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition. 2016: 779-788.",
    "[17] Bochkovskiy A, Wang C Y, Liao H Y M. YOLOv4: optimal speed and accuracy of object detection[EB/OL]. arXiv:2004.10934, 2020.",
    "[18] Woo S, Park J, Lee J Y, Kweon I S. CBAM: convolutional block attention module[C]//Proceedings of the European Conference on Computer Vision. 2018: 3-19.",
    "[19] Zhang Y, Sun P, Jiang Y, Yu D, Weng F, Yuan Z, et al. ByteTrack: multi-object tracking by associating every detection box[C]//Computer Vision-ECCV 2022. Cham: Springer, 2022: 1-21.",
    "[20] Terven J, Cordova-Esparza D M, Romero-Gonzalez J A. A comprehensive review of YOLO architectures in computer vision: from YOLOv1 to YOLOv8 and YOLO-NAS[J]. Machine Learning and Knowledge Extraction, 2023, 5(4): 1680-1716.",
]


def insert_before(target: Paragraph, text: str) -> Paragraph:
    node = OxmlElement("w:p")
    target._p.addprevious(node)
    paragraph = Paragraph(node, target._parent)
    paragraph.style = paragraph.part.document.styles["Normal"]
    paragraph.add_run(text)
    return paragraph


def format_reference(paragraph: Paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.first_line_indent = None
    paragraph.paragraph_format.left_indent = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.paragraph_format.space_after = Pt(0)
    for run in paragraph.runs:
        run.font.size = Pt(12)
        run.font.name = "Times New Roman"


def main() -> None:
    if not BACKUP_PATH.exists():
        shutil.copy2(DOCX_PATH, BACKUP_PATH)

    doc = Document(DOCX_PATH)
    ref_heading = None
    ack_heading = None
    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text == "参考文献":
            ref_heading = paragraph
        elif text in {"致谢", "致 谢"} and ref_heading is not None:
            ack_heading = paragraph
            break

    if ref_heading is None or ack_heading is None:
        raise RuntimeError("Could not locate reference or acknowledgement heading.")

    body = doc._body._element
    elements = list(body)
    start = elements.index(ref_heading._p) + 1
    end = elements.index(ack_heading._p)
    for element in elements[start:end]:
        body.remove(element)

    for item in REFERENCES:
        paragraph = insert_before(ack_heading, item)
        format_reference(paragraph)

    doc.save(DOCX_PATH)
    print(f"Replaced references with {len(REFERENCES)} entries.")
    print(f"Backup: {BACKUP_PATH}")


if __name__ == "__main__":
    main()
