"""
烟火检测模型下载脚本
从 HuggingFace 下载预训练的 YOLOv8 烟火检测权重

使用方法:
    python models/download_fire_model.py
"""
import os
import sys

print("=" * 55)
print("  🔥 烟火检测模型下载工具")
print("=" * 55)

# 确保 huggingface_hub 已安装
try:
    from huggingface_hub import hf_hub_download
except ImportError:
    print("正在安装 huggingface_hub ...")
    os.system("pip install huggingface_hub -q")
    from huggingface_hub import hf_hub_download

TARGET_PATH = os.path.join(os.path.dirname(__file__), "fire_smoke.pt")

# 尝试多个来源，按优先级下载
SOURCES = [
    {
        "name": "keremberke/yolov8n-fire-detection (HuggingFace)",
        "repo_id": "keremberke/yolov8n-fire-detection",
        "filename": "best.pt",
    },
    {
        "name": "arnabdhar/YOLOv8-Fire-and-Smoke (HuggingFace)",
        "repo_id": "arnabdhar/YOLOv8-Fire-and-Smoke",
        "filename": "best.pt",
    },
]

success = False
for src in SOURCES:
    try:
        print(f"\n正在尝试: {src['name']} ...")
        path = hf_hub_download(
            repo_id=src["repo_id"],
            filename=src["filename"],
            local_dir=os.path.dirname(TARGET_PATH) or ".",
            local_dir_use_symlinks=False,
        )
        # 重命名为 fire_smoke.pt
        if path != TARGET_PATH and os.path.exists(path):
            import shutil
            shutil.copy(path, TARGET_PATH)
        print(f"✅ 下载成功！保存至: {TARGET_PATH}")
        success = True
        break
    except Exception as e:
        print(f"❌ 失败: {e}")

if not success:
    print("\n" + "=" * 55)
    print("自动下载失败，请手动下载：")
    print("1. 访问 https://huggingface.co/keremberke/yolov8n-fire-detection")
    print("2. 下载 best.pt 文件")
    print(f"3. 将文件重命名为 fire_smoke.pt")
    print(f"4. 放到目录: {os.path.dirname(TARGET_PATH)}")
    print("=" * 55)
    sys.exit(1)

# 验证模型可以正常加载
print("\n正在验证模型...")
try:
    from ultralytics import YOLO
    model = YOLO(TARGET_PATH)
    print(f"✅ 模型验证通过！检测类别: {model.names}")
    print("\n现在重启 app.py 即可启用双模型烟火检测！")
except Exception as e:
    print(f"❌ 模型验证失败: {e}")
