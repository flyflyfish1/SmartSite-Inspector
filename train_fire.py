"""
Fire and smoke detector training script.

This version prefers fine-tuning from the previous best checkpoint when it
exists, raises image resolution, and stores outputs in a clean run directory.
"""

import os
import shutil
from pathlib import Path

import torch
from ultralytics import YOLO


DATA_YAML = "D:/bishe/datasets/FASDD.v1i.yolov8/data.yaml"
PREV_BEST = "runs/detect/runs/detect/fire_smoke_model/weights/best.pt"
PRODUCTION_BEST = "models/fire_smoke.pt"
BASE_MODEL = os.getenv(
    "FIRE_BASE_MODEL",
    PRODUCTION_BEST if os.path.exists(PRODUCTION_BEST) else PREV_BEST if os.path.exists(PREV_BEST) else "yolov8n.pt",
)
EPOCHS = int(os.getenv("FIRE_EPOCHS", "80"))
BATCH = int(os.getenv("FIRE_BATCH", "4"))
IMG_SIZE = int(os.getenv("FIRE_IMG_SIZE", "640"))
FRACTION = float(os.getenv("FIRE_FRACTION", "1.0"))
DEVICE = "0" if torch.cuda.is_available() else "cpu"
PROJECT = "runs/detect"
NAME = os.getenv("FIRE_RUN_NAME", "fire_smoke_model_v2")
OUTPUT_PT = "models/fire_smoke.pt"


def main():
    print("=" * 60)
    print("  Fire/smoke detector fine-tuning")
    print(f"  dataset : {DATA_YAML}")
    print(f"  model   : {BASE_MODEL}")
    print(f"  device  : {'GPU (CUDA)' if DEVICE == '0' else 'CPU'}")
    print(f"  epochs  : {EPOCHS}")
    print(f"  imgsz   : {IMG_SIZE}")
    print(f"  fraction: {FRACTION}")
    print("=" * 60)

    model = YOLO(BASE_MODEL)

    results = model.train(
        data=DATA_YAML,
        epochs=EPOCHS,
        imgsz=IMG_SIZE,
        batch=BATCH,
        device=DEVICE,
        project=PROJECT,
        name=NAME,
        exist_ok=True,
        cos_lr=True,
        patience=20,
        fraction=FRACTION,
        fliplr=0.5,
        degrees=5.0,
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.4,
        mosaic=1.0,
        mixup=0.1,
        verbose=True,
    )

    best_pt = Path(PROJECT) / NAME / "weights" / "best.pt"
    if best_pt.exists():
        os.makedirs("models", exist_ok=True)
        shutil.copy(best_pt, OUTPUT_PT)
        print("\nTraining complete")
        print(f"mAP50   = {results.results_dict.get('metrics/mAP50(B)', 'N/A'):.4f}")
        print(f"best.pt -> {OUTPUT_PT}")
    else:
        print(f"best checkpoint not found: {best_pt}")


if __name__ == "__main__":
    main()
