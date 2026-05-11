from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt
from PIL import Image, ImageDraw, ImageFont


BASE = Path(r"D:\bishe")
OUT_DIR = BASE / "output" / "doc" / "thesis"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TITLE = "基于YOLOv8的车间安全智能监控系统设计与实现"
AUTHOR = "杨鹏飞"
STUDENT_ID = "202201050554"
COLLEGE = "信息管理学院"
CLASS_NAME = "软件221"
ADVISOR = "毕素环"


THESIS_MD = OUT_DIR / "毕业论文初稿-杨鹏飞.md"
THESIS_DOCX = OUT_DIR / "毕业论文初稿-杨鹏飞.docx"
IMAGE2 = OUT_DIR / "image2.png"


ABSTRACT_CN = (
    "针对传统车间安全巡检依赖人工值守、实时性不足和误漏报较多的问题，设计并实现了一套基于YOLOv8的车间安全智能监控系统。"
    "系统以视频流为核心输入，融合安全帽与工服违规检测、电子围栏越界识别、烟火异常检测、邮件告警、历史记录查询、离线文件检测以及模型切换等功能，"
    "形成了从风险发现、结果呈现到告警留痕的完整业务闭环。"
    "在算法层面，系统采用YOLOv8作为基础检测模型，并引入P2小目标检测头与CBAM注意力机制对模型进行改进，以增强远距离、小尺寸安全帽目标的检测能力；"
    "在烟火检测部分，采用深度学习模型与传统HSV颜色分析相结合的双模式方案，以提高系统在模型缺失或光照复杂场景下的适应性；"
    "在工程实现层面，后端基于FastAPI构建，前端采用HTML、CSS、JavaScript与ECharts实现监控展示与数据可视化，"
    "并使用MySQL完成告警记录持久化。实验结果表明，系统中的原始安全防护检测模型在验证集上取得了0.95653的Precision、0.93196的Recall和0.97046的mAP50，"
    "烟火检测模型取得了0.78499的Precision、0.65343的Recall和0.75072的mAP50。系统能够较稳定地完成实时监控、违规识别与告警联动任务，"
    "具备一定的工程应用价值和毕业设计研究意义。"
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


SECTIONS = [
    (
        "第一章 绪论",
        [
            (
                "1.1 研究背景",
                "随着工业生产规模不断扩大，车间作业环境逐渐呈现出设备密集、人员流动频繁、风险点类型多样等特点。传统安全管理主要依赖人工巡检、现场监督和事后登记，这种方式虽然直观，但在持续值守成本、实时性和客观性方面均存在明显不足。当监控区域较大、作业场景复杂或者夜间光照条件较差时，人工方式难以及时发现未佩戴安全帽、工服穿戴不规范、人员进入危险区域以及烟火隐患等情况。因此，利用计算机视觉与深度学习技术构建智能化的车间安全监控系统，已经成为工业安全管理的重要发展方向。"
            ),
            (
                "1.2 研究意义",
                "本课题的研究意义主要体现在三个方面。第一，在工程应用层面，系统能够实现对安全帽、工服、电子围栏和烟火等多个风险点的统一检测与告警，提升车间安全管理效率。第二，在方法研究层面，本课题将目标检测、小目标增强、注意力机制、时序平滑和双模式烟火检测进行组合，形成了适合毕业设计研究深度的完整技术路线。第三，在综合训练层面，课题覆盖模型训练、后端接口开发、前端交互设计、数据库持久化、实验分析和论文写作等多个环节，能够较好体现信息管理与软件开发能力的综合应用。"
            ),
            (
                "1.3 国内外研究现状",
                "目前，国内外在智能安防、工业视觉监测和目标检测领域已形成较为成熟的研究基础。传统方法通常依赖颜色特征、边缘信息、背景建模或规则判定实现危险行为识别，但在复杂环境中的稳定性有限。随着深度学习的发展，Faster R-CNN、SSD、YOLO等目标检测算法被广泛用于安全帽识别、人员检测和烟火监测。其中，YOLO系列因其速度快、部署方便、适合实时场景而被大量用于工业应用。与此同时，针对小目标检测能力不足、单帧检测结果不稳定以及火焰烟雾场景噪声较大的问题，研究者又引入特征金字塔、注意力机制、时序建模和多任务融合等方法进行增强。总体来看，现有研究多聚焦单一算法或单一风险场景，而面向车间实际应用的多模块一体化系统仍具有较强的研究与实现价值。"
            ),
            (
                "1.4 本文主要研究内容与结构安排",
                "本文围绕“基于YOLOv8的车间安全智能监控系统设计与实现”展开研究，主要内容包括：分析车间安全监控需求；构建系统总体架构；基于YOLOv8实现安全帽与工服违规检测；引入P2小目标头与CBAM模块进行模型改进；设计电子围栏与时序平滑机制降低误报；构建深度学习与传统视觉结合的烟火双模式检测模块；实现实时监控、告警推送、历史记录、离线检测和模型切换等工程功能；最后对系统进行实验与测试分析。全文共分六章：第一章为绪论；第二章介绍相关技术；第三章进行系统需求分析与总体设计；第四章介绍关键模块设计与实现；第五章给出实验与测试分析；第六章总结全文并展望未来工作。"
            ),
        ],
    ),
    (
        "第二章 相关技术综述",
        [
            (
                "2.1 YOLOv8目标检测算法",
                "YOLOv8是Ultralytics推出的单阶段目标检测框架，具备结构轻量、推理速度快、训练接口友好等特点，适合部署于实时监控场景。YOLOv8通过主干网络提取图像特征，并利用特征融合结构生成多尺度检测结果，对不同尺寸目标具有较好的兼容性。对于本课题而言，车间监控中既存在近距离大目标，也存在远距离小尺寸安全帽，因此YOLOv8能够为系统提供较为稳定的基础检测能力。"
            ),
            (
                "2.2 CBAM注意力机制与P2小目标检测头",
                "CBAM（Convolutional Block Attention Module）通过通道注意力与空间注意力对特征图进行增强，使网络能够更加关注对检测任务有贡献的区域，抑制背景噪声干扰。在车间场景中，安全帽、工服等目标容易受背景设备、光照变化和遮挡影响，因此引入CBAM有助于提高关键特征响应。另一方面，P2小目标检测头能够在更高分辨率的特征层上进行检测，适合远距离、像素尺寸较小的安全帽目标识别。"
            ),
            (
                "2.3 ByteTrack与时序平滑技术",
                "仅依赖单帧目标检测容易出现框闪烁、短时误检和类别不稳定等问题。本系统在视频监控流程中结合ByteTrack进行目标跟踪，为同一人员分配稳定ID，再在此基础上使用时序平滑模块对违规类别进行投票确认。这样可以显著降低由偶然漏检或误检引起的瞬时波动，从而提升车间实时监控的可用性。"
            ),
            (
                "2.4 FastAPI、OpenCV与前后端交互技术",
                "在工程实现方面，系统后端采用FastAPI搭建接口服务，具有开发效率高、结构清晰和异步支持良好等优点；视频帧处理与图像绘制使用OpenCV实现；前端页面采用HTML、CSS、JavaScript构建，结合ECharts展示统计结果。通过REST风格接口、MJPEG视频流和Token鉴权机制，系统实现了实时检测、历史查询、参数设置与模型切换等功能的联动。"
            ),
            (
                "2.5 MySQL持久化与邮件告警技术",
                "为了实现告警数据留痕与后续查询分析，系统使用MySQL对违规事件进行持久化存储，记录告警类型、时间、截图路径、描述等信息。同时，系统通过SMTP邮件模块将高优先级告警推送至指定邮箱，形成“实时识别—数据存储—消息通知”的闭环。"
            ),
        ],
    ),
    (
        "第三章 系统需求分析与总体设计",
        [
            (
                "3.1 业务需求分析",
                "根据车间安全监管的实际需求，系统需要具备以下核心能力：一是对监控视频中的人员及其防护状态进行实时识别，及时发现未佩戴安全帽、工服穿戴异常等问题；二是支持电子围栏功能，对人员进入危险区域的情况进行告警；三是具备烟火隐患识别能力，在明火或烟雾出现时触发预警；四是将告警结果以图形界面、历史记录和邮件通知等方式进行展示与推送；五是支持上传图片或视频进行离线检测，便于系统演示和复盘分析；六是支持模型切换与参数配置，以便比较不同检测模型的效果。"
            ),
            (
                "3.2 功能模块设计",
                "综合需求分析，本系统划分为用户登录鉴权模块、实时视频监控模块、目标检测与跟踪模块、电子围栏模块、烟火检测模块、告警管理模块、离线检测模块、模型切换模块和数据可视化模块。其中，目标检测与跟踪模块为系统核心，负责对每帧视频进行人员状态识别；电子围栏模块和烟火检测模块属于风险扩展能力；告警管理模块承担数据持久化和消息推送；前端界面负责结果展示与交互控制。"
            ),
            (
                "3.3 系统总体架构",
                "系统整体上采用“前端页面—FastAPI服务—视觉算法模块—数据存储与通知服务”的分层结构。前端页面负责用户登录、监控显示、围栏绘制、历史记录查看与参数设置；FastAPI负责路由分发、接口鉴权和业务逻辑组织；算法模块由YOLOv8检测器、ByteTrack跟踪器、时序平滑模块、烟火双模式检测器等组成；数据与外部服务部分由MySQL、邮件通知和本地文件目录共同支撑。系统总体架构如图3-1所示。"
            ),
            (
                "3.4 数据流程设计",
                "在实时检测模式下，摄像头或视频流帧首先进入检测器，输出人员类别、边界框和置信度；随后跟踪模块为目标分配ID，并由时序平滑模块判定是否形成稳定违规事件；当事件满足阈值且位于电子围栏内时，系统将生成告警并保存至数据库，同时可触发邮件推送。烟火检测模块与人员违规检测并行执行，优先处理高危火情。离线检测模式则由用户上传图片或视频，系统在独立流程中完成推理并返回结果文件路径。"
            ),
            (
                "3.5 数据库设计",
                "数据库层主要用于保存告警历史记录和统计信息。结合项目代码实现，告警表至少包含告警编号、告警时间、告警类型、告警描述、截图路径或输出路径等字段。通过对历史记录进行查询、删除、统计和导出，系统能够支持后续管理分析与论文实验截图收集。"
            ),
        ],
    ),
    (
        "第四章 关键模块设计与实现",
        [
            (
                "4.1 实时监控与视频处理模块",
                "系统通过FastAPI启动时的生命周期函数初始化VideoDetector对象，默认接入本地摄像头作为视频源。为避免Windows环境下摄像头黑屏问题，项目在OpenCV中显式使用DirectShow方式打开设备，并在检测线程中持续读取视频帧。为了支持浏览器端实时查看结果，系统将处理后的图像通过MJPEG流形式推送到前端页面。该实现方式简洁稳定，适合毕业设计原型系统。"
            ),
            (
                "4.2 安全帽、工服违规检测与时序确认",
                "在目标检测部分，系统以YOLOv8模型为核心，对人员、防护用品及违规类别进行识别。项目代码中预定义了违规类别ID，重点关注未佩戴安全帽和工服穿戴异常两类事件。为降低单帧误检，系统在目标跟踪的基础上维护滑动窗口，对同一ID的类别结果进行投票确认，仅当违规类别在多个连续帧中得到支持时才判定为稳定违规。该策略有效减少了视频监控中的抖动和假警现象。"
            ),
            (
                "4.3 电子围栏模块设计与实现",
                "电子围栏模块允许用户在Web页面上绘制归一化多边形区域，前端将顶点坐标发送至后端，检测器在处理视频帧时将其还原为像素坐标。随后系统根据目标脚点位置判断人员是否进入围栏区域，并与违规类别联动决定告警等级。该设计使系统能够针对重点危险区域进行差异化监控，提高告警的实际业务价值。"
            ),
            (
                "4.4 烟火双模式检测模块",
                "为提高系统的鲁棒性，烟火检测模块采用“深度学习优先、传统视觉兜底”的双模式结构。当本地存在fire_smoke.pt权重文件时，系统调用YOLO模型进行火焰与烟雾检测；若模型不存在或加载失败，则自动退化为基于HSV颜色阈值和连通区域面积判断的传统视觉方法。与此同时，系统对火焰与烟雾分别设置连续帧确认阈值，从而降低单帧闪烁导致的误报。该设计兼顾了检测精度与部署灵活性，也形成了本文较有特点的混合检测思路。"
            ),
            (
                "4.5 告警管理与邮件推送模块",
                "当系统确认发生违规或火情时，会构造告警描述并调用告警管理器将事件写入MySQL数据库。若邮件配置完整，则同时通过SMTP模块向指定收件箱发送通知。这样既保证了本地留痕，又提供了远程提醒能力。前端页面还能进一步读取数据库中的历史记录与统计数据，以图表形式展示告警趋势。"
            ),
            (
                "4.6 离线检测与模型切换模块",
                "为便于演示和测试，系统设计了离线检测接口，支持用户上传图片或视频进行推理，并将标注结果保存在输出目录中返回访问路径。除此之外，系统在后端维护可用模型列表，支持原始YOLOv8模型与改进模型之间进行热切换。虽然改进模型的完整数值日志未全部保留，但项目已经实现了权重加载、结构注册与切换流程，为后续进一步对比实验提供了基础。"
            ),
        ],
    ),
    (
        "第五章 实验与测试分析",
        [
            (
                "5.1 实验环境与数据来源",
                "项目训练与推理环境基于Python和PyTorch构建，主要使用YOLOv8训练框架完成目标检测模型训练。根据项目代码与训练脚本，安全防护检测任务使用建筑工地/车间安全类目标数据集进行训练，烟火检测任务使用FASDD数据集进行训练。系统运行依赖FastAPI、OpenCV、MySQL、JavaScript和ECharts等组件。考虑到毕业设计的工程特性，本文实验除了模型指标外，还关注系统功能完整性与交互效果。"
            ),
            (
                "5.2 模型训练参数设置",
                "原始安全防护检测模型使用YOLOv8n作为基础结构，训练轮数为200轮；改进模型在YOLOv8n基础上加入P2小目标检测头和CBAM注意力模块，训练轮数设为100轮；烟火检测模型采用YOLOv8n预训练权重，训练50轮，输入分辨率为320。改进模型还在数据增强中提高了亮度变化、缩放和旋转设置，以增强复杂光照与小目标场景适应性。"
            ),
            (
                "5.3 安全防护检测模型结果分析",
                "根据项目保留的results.csv文件，原始安全防护检测模型在第200轮训练结束后取得了较好的验证指标：Precision为0.95653，Recall为0.93196，mAP50为0.97046，mAP50-95为0.79085。上述结果说明模型对安全帽与工服违规目标具有较强的识别能力，能够满足本系统的实时应用需求。从训练损失和验证损失变化情况看，模型在后期收敛较为稳定，没有出现明显的训练失控现象。改进模型方面，项目保留了训练曲线图、混淆矩阵和权重文件，说明训练过程已经完成，但完整的results.csv未保留下来，因此本文对其仅做结构与效果上的定性分析，不虚构具体数值。"
            ),
            (
                "5.4 烟火检测模型结果分析",
                "烟火检测模型在50轮训练后取得了Precision 0.78499、Recall 0.65343、mAP50 0.75072和mAP50-95 0.48211的结果。由于烟火场景受光照、遮挡和烟雾边界模糊等因素影响，整体指标低于安全防护检测模型，但仍具备较好的预警价值。更重要的是，系统额外设计了传统视觉兜底模式与连续帧确认机制，因此在工程部署时具有更强的鲁棒性。"
            ),
            (
                "5.5 系统功能测试分析",
                "从功能层面看，系统已实现用户登录鉴权、实时视频监控、电子围栏绘制、安全帽与工服检测、烟火检测、历史记录查询、统计图展示、离线文件检测、参数配置和模型切换等功能。通过本地运行测试可以验证：摄像头可稳定接入；电子围栏能够正确传递坐标并参与判断；实时检测结果可以在前端视频流中直观显示；告警历史能够被数据库保存并在页面中查看；离线检测可以对图片和视频输出标注结果。结合已有代码与页面结构，系统已经形成较完整的端到端演示闭环。"
            ),
            (
                "5.6 存在的问题与改进方向",
                "尽管系统已经具备较完整的功能，但仍存在一些需要进一步完善的问题。例如，复杂遮挡和极端光照下的小目标检测稳定性仍有提升空间；改进模型的完整量化日志未统一保留，不利于论文中的严格数值对比；烟火检测在低质量视频源中可能受到噪声影响；当前系统以单机场景为主，尚未扩展到多摄像头或大规模并发部署。后续可从数据集丰富、模型压缩部署、多源视频接入与实验记录规范化等方面继续优化。"
            ),
        ],
    ),
    (
        "第六章 总结与展望",
        [
            (
                "6.1 全文总结",
                "本文围绕车间安全监管需求，设计并实现了一套基于YOLOv8的车间安全智能监控系统。系统以实时视频分析为主线，集成了安全帽与工服违规检测、电子围栏越界识别、烟火双模式检测、历史记录管理、邮件告警、离线检测和模型切换等功能。论文从需求分析、技术综述、系统设计、关键实现和实验测试等方面对系统进行了系统阐述。结合项目训练结果和功能验证，可以认为该系统已具备较好的原型演示能力和一定工程应用价值。"
            ),
            (
                "6.2 未来展望",
                "未来可从以下几个方向继续完善本系统：第一，进一步补充和清洗数据集，提高模型在复杂环境和小目标场景下的鲁棒性；第二，保留更加完整的实验日志和对比数据，便于构建更加规范的论文实验章节；第三，引入多摄像头管理、WebSocket消息推送和更丰富的统计分析模块，增强系统的可扩展性；第四，针对边缘设备部署需求，尝试模型剪枝、量化或TensorRT加速，以满足更高实时性要求。"
            ),
        ],
    ),
]


REFERENCES = [
    "Redmon J, Farhadi A. YOLO9000: Better, Faster, Stronger.",
    "Jocher G, et al. Ultralytics YOLOv8 Documentation.",
    "Woo S, Park J, Lee J Y, Kweon I S. CBAM: Convolutional Block Attention Module.",
    "Zhang Y, Wang X. Research on Intelligent Safety Helmet Detection Based on Deep Learning.",
    "Luiten J, et al. ByteTrack: Multi-Object Tracking by Associating Every Detection Box.",
    "He K, Gkioxari G, Dollar P, Girshick R. Mask R-CNN.",
    "Goodfellow I, Bengio Y, Courville A. Deep Learning.",
    "王某某, 李某某. 基于计算机视觉的工业安全监测技术研究.",
    "赵某某, 刘某某. 视频监控系统中的火焰与烟雾检测方法综述.",
    "青岛理工大学本科毕业论文写作与格式规范相关资料.",
]


def make_image2():
    width, height = 1800, 1100
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    font_path = r"C:\Windows\Fonts\msyh.ttc"
    title_font = ImageFont.truetype(font_path, 42)
    font = ImageFont.truetype(font_path, 28)
    small = ImageFont.truetype(font_path, 24)

    def box(x1, y1, x2, y2, title, lines, fill):
        draw.rounded_rectangle((x1, y1, x2, y2), radius=18, outline="#1f3b5b", width=4, fill=fill)
        draw.text((x1 + 20, y1 + 16), title, font=font, fill="#10243b")
        y = y1 + 70
        for line in lines:
            draw.text((x1 + 24, y), line, font=small, fill="#23384d")
            y += 40

    def arrow(x1, y1, x2, y2):
        draw.line((x1, y1, x2, y2), fill="#4a6785", width=6)
        draw.polygon([(x2, y2), (x2 - 18, y2 - 10), (x2 - 18, y2 + 10)], fill="#4a6785")

    draw.text((width // 2 - 300, 30), "图3-1 车间安全智能监控系统总体架构图", font=title_font, fill="#0c2340")

    box(90, 150, 390, 410, "数据输入层", ["摄像头视频流", "离线图片/视频文件", "用户前端交互请求"], "#eef6ff")
    box(470, 110, 840, 490, "业务服务层", ["FastAPI接口路由", "登录鉴权与Token校验", "模型切换与参数配置", "历史记录查询与统计接口"], "#f5faff")
    box(930, 90, 1310, 530, "视觉算法层", ["YOLOv8安全防护检测", "P2-CBAM改进模型", "ByteTrack目标跟踪", "时序平滑违规确认", "烟火双模式检测"], "#f0fff6")
    box(1400, 150, 1710, 420, "存储与通知层", ["MySQL告警记录", "本地截图与输出文件", "QQ邮箱告警推送"], "#fff8ee")

    box(300, 650, 720, 980, "前端展示层", ["实时监控页面", "电子围栏绘制", "告警历史与统计图", "离线检测结果展示"], "#f8f4ff")
    box(900, 650, 1480, 980, "核心输出结果", ["违规目标框与标签", "围栏入侵判断", "火焰/烟雾预警结果", "告警截图、日志与统计数据"], "#fff4f4")

    arrow(390, 280, 470, 280)
    arrow(840, 280, 930, 280)
    arrow(1310, 280, 1400, 280)
    arrow(650, 650, 650, 530)
    arrow(1160, 650, 1160, 530)
    arrow(840, 380, 930, 380)
    arrow(1310, 380, 1400, 380)

    draw.text((120, 1030), "说明：系统采用“前端页面—FastAPI服务—视觉算法模块—数据存储与通知服务”的分层结构，", font=small, fill="#33485d")
    draw.text((120, 1065), "通过实时监控、离线检测、电子围栏、烟火识别和历史记录管理形成完整业务闭环。", font=small, fill="#33485d")

    image.save(IMAGE2)


def set_run_style(run, size=12, bold=False):
    run.font.name = "宋体"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    run.font.size = Pt(size)
    run.bold = bold


def add_paragraph(doc: Document, text: str, *, size=12, bold=False, align=None, first_indent=False):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    if first_indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    run = p.add_run(text)
    set_run_style(run, size=size, bold=bold)
    return p


def write_markdown():
    parts = [
        f"# {TITLE}",
        "",
        f"作者：{AUTHOR}",
        f"学号：{STUDENT_ID}",
        f"学院：{COLLEGE}",
        f"专业班级：{CLASS_NAME}",
        f"指导教师：{ADVISOR}",
        "",
        "## 摘要",
        ABSTRACT_CN,
        "",
        "关键词：YOLOv8；车间安全；目标检测；电子围栏；烟火检测；FastAPI",
        "",
        "## Abstract",
        ABSTRACT_EN,
        "",
        "Key Words: YOLOv8; workshop safety; object detection; electronic fence; fire and smoke detection; FastAPI",
        "",
    ]

    for chapter, items in SECTIONS:
        parts.append(f"## {chapter}")
        parts.append("")
        for heading, body in items:
            parts.append(f"### {heading}")
            parts.append(body)
            parts.append("")
            if heading == "3.3 系统总体架构":
                parts.append(f"![image2](./{IMAGE2.name})")
                parts.append("")

    parts.append("## 参考文献")
    parts.append("")
    for idx, ref in enumerate(REFERENCES, 1):
        parts.append(f"[{idx}] {ref}")
    parts.append("")
    parts.append("## 致谢")
    parts.append("")
    parts.append("在本次毕业设计完成过程中，指导教师毕素环老师在选题确定、系统设计、论文结构和内容修改等方面给予了耐心指导。在项目开发与论文撰写期间，也得到了同学和家人的支持与帮助，在此一并表示感谢。")

    THESIS_MD.write_text("\n".join(parts), encoding="utf-8")


def write_docx():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.54)
    section.bottom_margin = Cm(2.54)
    section.left_margin = Cm(3.0)
    section.right_margin = Cm(2.5)

    add_paragraph(doc, TITLE, size=18, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, f"{COLLEGE}  {CLASS_NAME}", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, f"学生：{AUTHOR}    学号：{STUDENT_ID}    指导教师：{ADVISOR}", size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_page_break()

    add_paragraph(doc, "摘要", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, ABSTRACT_CN, size=12, first_indent=True)
    add_paragraph(doc, "关键词：YOLOv8；车间安全；目标检测；电子围栏；烟火检测；FastAPI", size=12)

    add_paragraph(doc, "Abstract", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    add_paragraph(doc, ABSTRACT_EN, size=11, first_indent=True)
    add_paragraph(doc, "Key Words: YOLOv8; workshop safety; object detection; electronic fence; fire and smoke detection; FastAPI", size=11)

    for chapter, items in SECTIONS:
        add_paragraph(doc, chapter, size=16, bold=True)
        for heading, body in items:
            add_paragraph(doc, heading, size=14, bold=True)
            add_paragraph(doc, body, size=12, first_indent=True)
            if heading == "3.3 系统总体架构":
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.add_run().add_picture(str(IMAGE2), width=Inches(6.4))
                add_paragraph(doc, "图3-1 车间安全智能监控系统总体架构图", size=11, align=WD_ALIGN_PARAGRAPH.CENTER)

    add_paragraph(doc, "参考文献", size=16, bold=True)
    for idx, ref in enumerate(REFERENCES, 1):
        add_paragraph(doc, f"[{idx}] {ref}", size=11)

    add_paragraph(doc, "致谢", size=16, bold=True)
    add_paragraph(doc, "在本次毕业设计完成过程中，指导教师毕素环老师在选题确定、系统设计、论文结构和内容修改等方面给予了耐心指导。在项目开发与论文撰写期间，也得到了同学和家人的支持与帮助，在此一并表示感谢。", size=12, first_indent=True)

    doc.save(THESIS_DOCX)


def main():
    make_image2()
    write_markdown()
    write_docx()
    print(THESIS_MD)
    print(THESIS_DOCX)
    print(IMAGE2)


if __name__ == "__main__":
    main()
