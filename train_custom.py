from ultralytics import YOLO

def train_custom_model():
    print("🚀 开始 YOLOv8 车间安全防护(头盔/工服)自定义模型训练程序...")
    
    # 使用自定义数据集配置文件
    yaml_config = "D:/liandan/Site Construction Safety.v1i.yolov8/data.yaml"

    try:
        # 1. 加载官方的预训练小模型，基于它继续学习（微调 Fine-tuning）
        print("加载官方 yolov8n.pt 模型权重...")
        model = YOLO("yolov8n.pt") 
        
        # 2. 启动训练
        print("开始向模型喂数据，这大概需要一整个晚上的时间，请保持电脑不休眠...")
        results = model.train(
            data=yaml_config,   # 指向配置文件的路径
            epochs=200,         # 最终的 200 轮地狱级特训
            imgsz=640,          # 图像缩放大小，640x640 是 YOLO 标准尺寸
            batch=8,            # 每次喂给显卡多少张图片（显存不够改成8或4）
            device="0",         # "0" 表示使用第一块 NVIDIA 独立显卡进行加速
            name="workshop_safety_model", # 训练好的权重文件保存到 run/detect/ 下的这个名字里后缀
            verbose=True
        )
        
        print("\n✅ 训练完成！")
        print(f"你的最优模型保存在: runs/detect/workshop_safety_model/weights/best.pt")
        print("你可以把 best.pt 拷贝到根目录，然后在 detector.py 里面替换掉了！")
        
    except Exception as e:
        print(f"❌ 训练过程中出现错误: {e}")
        print("如果你看到了 CUDA out of memory 或者设备错误，请把上面的 device 改为 'cpu' 试试。")

if __name__ == '__main__':
    train_custom_model()
