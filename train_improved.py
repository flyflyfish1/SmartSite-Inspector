"""
改进版训练脚本 - YOLOv8n-P2-CBAM
改进点:
  1. P2 小目标检测头  - 专门检测远距离/小像素安全帽
  2. CBAM 注意力模块  - 聚焦关键特征，抑制昏暗背景噪声
  3. 昏暗场景增强     - hsv_v/clahe/erasing 数据增强策略
使用方法: python train_improved.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ── 1. 在导入 ultralytics 之前，注册 CBAM 到其模块命名空间 ──────────
from core.cbam import CBAM
import ultralytics.nn.modules as ult_modules
import ultralytics.nn.tasks as ult_tasks

# ultralytics parse_model 使用 globals()[m] 查找模块名
# 需要同时注入到 tasks 模块的全局命名空间
ult_modules.CBAM = CBAM
ult_tasks.CBAM = CBAM
print("[INFO] CBAM module registered to ultralytics ✅")

# ── 2. 正常导入 ultralytics ────────────────────────────────────────
from ultralytics import YOLO
import torch

# ── 3. 配置 ──────────────────────────────────────────────────────
MODEL_YAML  = "models/yolov8n-p2-cbam.yaml"
DATA_YAML   = "D:/bishe/datasets/Site Construction Safety.v1i.yolov8/data.yaml"  # ← 真实数据集
EPOCHS      = 100
IMG_SIZE    = 640
DEVICE      = "0" if torch.cuda.is_available() else "cpu"
PROJECT     = "runs/detect"
NAME        = "workshop_safety_v3_p2cbam"

def main():
    print("=" * 60)
    print("  YOLOv8n-P2-CBAM 改进模型训练")
    print(f"  设备: {'GPU (CUDA)' if DEVICE == '0' else 'CPU'}")
    print(f"  训练轮数: {EPOCHS}")
    print("=" * 60)

    # 从 YAML 加载模型（包括 P2 头 和 CBAM 模块）
    model = YOLO(MODEL_YAML)
    print(f"[INFO] 模型加载成功，参数量: {sum(p.numel() for p in model.model.parameters()):,}")

    # 开始训练
    results = model.train(
        data=DATA_YAML,
        epochs=EPOCHS,
        imgsz=IMG_SIZE,
        batch=8,
        device=DEVICE,
        project=PROJECT,
        name=NAME,
        exist_ok=True,

        # ── 昏暗/复杂场景数据增强 ──────────────────────────────
        # 亮度 & 色彩抖动（模拟工厂不同光照条件）
        hsv_h=0.015,          # 色相随机偏移
        hsv_s=0.7,            # 饱和度随机（模拟高/低饱和场景）
        hsv_v=0.5,            # ★ 亮度变化幅度大（昏暗场景核心增强）
        # 几何变换
        degrees=5.0,          # 小角度旋转（摄像头安装角度差异）
        translate=0.1,        # 平移
        scale=0.6,            # 缩放（模拟远近距离）
        fliplr=0.5,           # 水平翻转
        flipud=0.0,
        # 遮挡 & 复合增强
        mosaic=1.0,           # Mosaic（提升小目标识别）
        mixup=0.1,            # MixUp（提升泛化能力）
        copy_paste=0.1,       # Copy-Paste（增加小目标密度）
        erasing=0.4,          # ★ 随机擦除（模拟遮挡/灯柱遮挡安全帽）
        auto_augment='randaugment',  # 自动数据增强策略

        # ── 优化器 & 学习率 ────────────────────────────────────
        optimizer='AdamW',    # 比 SGD 在 fine-tune 时更稳定
        lr0=0.001,
        lrf=0.01,
        weight_decay=0.0005,
        warmup_epochs=3,
        cos_lr=True,          # 余弦退火学习率

        # ── 训练过程 ───────────────────────────────────────────
        patience=30,          # Early stopping
        save=True,
        save_period=20,
        plots=True,
        verbose=True,
    )

    print("\n" + "=" * 60)
    print("  训练完成！")
    metrics = results  # ultralytics results object
    print(f"  最佳权重保存于: runs/detect/{NAME}/weights/best.pt")
    print("=" * 60)
    print("\n  更新 detector.py 时，请将 model_path 指向:")
    print(f"  runs/detect/{NAME}/weights/best.pt")


if __name__ == "__main__":
    main()
