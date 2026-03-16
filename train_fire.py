"""
烟火检测模型训练脚本
═══════════════════════════════════════════════════════════
数据集  : FASDD (Fire And Smoke Detection Dataset)
         D:/bishe/datasets/FASDD.v1i.yolov8/
基础权重: YOLOv8n（标准版，适合检测类任务）
训练完成后自动将 best.pt 复制到 models/fire_smoke.pt
═══════════════════════════════════════════════════════════
"""
import os
import shutil
import torch
from ultralytics import YOLO

# ── 配置 ──────────────────────────────────────────────────
DATA_YAML  = "D:/bishe/datasets/FASDD.v1i.yolov8/data.yaml"
BASE_MODEL = "yolov8n.pt"          # 预训练权重，自动下载
EPOCHS     = 50                    # 烟火是大目标，50 轮即可收敛
BATCH      = 8                     # RTX 3050 4GB 显存建议值
IMG_SIZE   = 320                   # 烟火是大目标，320px 够用，速度快 4 倍
DEVICE     = "0" if torch.cuda.is_available() else "cpu"
NAME       = "fire_smoke_model"    # 结果保存目录名
OUTPUT_PT  = "models/fire_smoke.pt"  # 最终模型输出路径

def main():
    print("=" * 60)
    print("  烟火检测模型训练")
    print(f"  数据集: {DATA_YAML}")
    print(f"  设备  : {'GPU (CUDA)' if DEVICE == '0' else 'CPU'}")
    print(f"  轮数  : {EPOCHS}")
    print("=" * 60)

    # 1. 加载预训练模型
    model = YOLO(BASE_MODEL)

    # 2. 训练
    results = model.train(
        data=DATA_YAML,
        epochs=EPOCHS,
        imgsz=IMG_SIZE,
        batch=BATCH,
        device=DEVICE,
        project="runs",
        name=NAME,
        exist_ok=True,
        cos_lr=True,           # 余弦退火学习率
        patience=30,           # EarlyStopping 耐心值
        # 数据增强（烟火场景适用）
        fliplr=0.5,
        degrees=5.0,
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.4,
        mosaic=1.0,
        verbose=True,
    )

    # 3. 训练完成 → 复制 best.pt 到 models/fire_smoke.pt
    best_pt = f"runs/{NAME}/weights/best.pt"
    if os.path.exists(best_pt):
        os.makedirs("models", exist_ok=True)
        shutil.copy(best_pt, OUTPUT_PT)
        print(f"\n✅ 训练完成！")
        print(f"   mAP50    = {results.results_dict.get('metrics/mAP50(B)', 'N/A'):.4f}")
        print(f"   best.pt  → {OUTPUT_PT}")
        print("\n🚀 重启 app.py，火焰检测将自动切换为深度学习模式！")
    else:
        print(f"⚠️  未找到 {best_pt}，请检查训练日志")

if __name__ == "__main__":
    main()
