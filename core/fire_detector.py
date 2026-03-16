"""
烟火检测模块 - 双模式混合检测
════════════════════════════════════════════════════════════
模式一（优先）: 深度学习推理 - 若存在预训练权重则使用
模式二（内置）: 经典 CV 色彩空间分析 - 始终可用，无需下载

学术价值: 论文可写"混合检测框架"，同时展示深度学习与传统视觉的结合
════════════════════════════════════════════════════════════
"""
import cv2
import numpy as np
from pathlib import Path

# ── 颜色常量 ──────────────────────────────────────────────
FIRE_COLOR  = (0, 0, 255)       # 红色 - 明火
SMOKE_COLOR = (160, 160, 160)   # 灰色 - 烟雾
WHITE       = (255, 255, 255)

# ── 严格火焰 HSV 阈值（避免肤色误判）──────────────────────
# 真正的火焰: 高饱和(>180)、高亮度(>200)、橙红色调(H=0~20)
# 肤色通常: S=60~150, V=90~200 → 被严格阈值排除
FIRE_HSV_LOWER1 = np.array([0,   180, 200], dtype=np.uint8)
FIRE_HSV_UPPER1 = np.array([20,  255, 255], dtype=np.uint8)
FIRE_HSV_LOWER2 = np.array([165, 180, 200], dtype=np.uint8)  # 深红
FIRE_HSV_UPPER2 = np.array([180, 255, 255], dtype=np.uint8)

# 最小连通面积（大幅提高，过滤小干扰区域）
FIRE_MIN_AREA  = 8000    # 约图像 1.5% 以上才触发
SMOKE_MIN_AREA = 20000   # 烟雾要求更大区域

# 时序稳定：需要连续 N 帧检测到才确认（防止单帧误报）
FIRE_CONFIRM_FRAMES  = 4   # 连续 4 帧有火才告警
SMOKE_CONFIRM_FRAMES = 6   # 烟雾要求更多帧



class FireSmokeDetector:
    """
    烟火检测器 - 双模式混合架构

    优先使用深度学习模型（若 models/fire_smoke.pt 存在）;
    否则自动降级为经典 HSV 颜色分析，实现零依赖的烟火检测。
    """

    def __init__(self, model_path: str = "models/fire_smoke.pt", conf: float = 0.45):
        self.conf = conf
        self.ml_model = None
        self.mode = "cv"

        # 时序稳定计数器（连续帧数）
        self._fire_consec  = 0
        self._smoke_consec = 0

        if Path(model_path).exists():
            try:
                from ultralytics import YOLO
                self.ml_model = YOLO(model_path)
                self.mode = "ml"
                print(f"[FireDetector] ✅ 深度学习模式: {model_path}  classes={self.ml_model.names}")
            except Exception as e:
                print(f"[FireDetector] ⚠️  ML 模型加载失败，降级到经典 CV 模式: {e}")
        else:
            print("[FireDetector] ℹ️  未找到 models/fire_smoke.pt，使用经典 CV 色彩分析模式")

    # ─────────────────── 公共接口 ────────────────────────────
    def detect(self, frame: np.ndarray) -> tuple:
        """
        对单帧图像进行烟火检测，结果直接叠加到 frame 上。

        Returns:
            (annotated_frame, has_detection, alert_msg)
        """
        if self.mode == "ml" and self.ml_model is not None:
            return self._detect_ml(frame)
        else:
            return self._detect_cv(frame)

    # ─────────────────── 模式一: 深度学习 ───────────────────
    def _detect_ml(self, frame: np.ndarray) -> tuple:
        results = self.ml_model.predict(frame, conf=self.conf, verbose=False)[0]
        boxes = results.boxes
        has_fire = has_smoke = False

        if boxes is not None and len(boxes):
            for cls, conf, box in zip(
                boxes.cls.int().cpu().tolist(),
                boxes.conf.cpu().tolist(),
                boxes.xyxy.cpu().tolist()
            ):
                name = self.ml_model.names.get(cls, "").lower()
                x1, y1, x2, y2 = map(int, box)
                if "fire" in name or "flame" in name:
                    has_fire = True; color = FIRE_COLOR
                    label = f"FIRE {conf:.2f}"     # ASCII only
                else:
                    has_smoke = True; color = SMOKE_COLOR
                    label = f"SMOKE {conf:.2f}"    # ASCII only
                self._draw_box(frame, x1, y1, x2, y2, label, color)

        return self._finalize(frame, has_fire, has_smoke)

    # ─────────────────── 模式二: 经典 CV ────────────────────
    def _detect_cv(self, frame: np.ndarray) -> tuple:
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # 明火掩码：严格阈值(S>180, V>200)，排除肤色(S通常<160)
        fire_mask = cv2.bitwise_or(
            cv2.inRange(hsv, FIRE_HSV_LOWER1, FIRE_HSV_UPPER1),
            cv2.inRange(hsv, FIRE_HSV_LOWER2, FIRE_HSV_UPPER2)
        )
        fire_mask = cv2.morphologyEx(fire_mask, cv2.MORPH_OPEN,
                                     np.ones((5, 5), np.uint8), iterations=1)
        fire_mask = cv2.morphologyEx(fire_mask, cv2.MORPH_DILATE,
                                     np.ones((3, 3), np.uint8), iterations=2)

        # 判断是否有满足面积要求的轮廓
        raw_fire = self._has_contour(fire_mask, FIRE_MIN_AREA)

        # 时序稳定：只有连续 FIRE_CONFIRM_FRAMES 帧都检测到才确认
        if raw_fire:
            self._fire_consec += 1
        else:
            self._fire_consec = max(0, self._fire_consec - 1)  # 平滑衰退

        has_fire = self._fire_consec >= FIRE_CONFIRM_FRAMES

        # 只有确认时才绘制检测框
        if has_fire:
            self._draw_contours(frame, fire_mask, FIRE_MIN_AREA, FIRE_COLOR, "FIRE")

        # 右下角调试信息（ASCII）
        h, w = frame.shape[:2]
        cv2.putText(frame,
            f"Fire: {self._fire_consec}/{FIRE_CONFIRM_FRAMES} frames",
            (w - 220, h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 200, 255), 1)

        # 烟雾在室内误报率极高，当前版本暂不输出烟雾告警
        return self._finalize(frame, has_fire, False)

    # ─────────────────── 工具方法 ────────────────────────────
    def _has_contour(self, mask, min_area) -> bool:
        """判断掩码中是否存在足够大的连通区域（不绘制）"""
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        return any(cv2.contourArea(c) >= min_area for c in contours)

    def _draw_contours(self, frame, mask, min_area, color, label) -> bool:
        """在掩码轮廓上绘制检测框，label 必须为 ASCII（cv2.putText 限制）"""
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        detected = False
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < min_area:
                continue
            x, y, w, h = cv2.boundingRect(cnt)
            self._draw_box(frame, x, y, x + w, y + h,
                           f"{label} ({area:.0f}px)", color)
            detected = True
        return detected

    def _draw_box(self, frame, x1, y1, x2, y2, label, color):
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)
        cv2.rectangle(frame, (x1 - 2, y1 - 2), (x2 + 2, y2 + 2), WHITE, 1)
        size, _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.65, 2)
        cv2.rectangle(frame, (x1, y1 - size[1] - 10), (x1 + size[0] + 4, y1), color, -1)
        cv2.putText(frame, label, (x1 + 2, y1 - 5),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, WHITE, 2)

    def _finalize(self, frame, has_fire, has_smoke) -> tuple:
        alert_msg = ""
        if has_fire:
            alert_msg = "检测到明火！请立即疏散人员并启动消防预案！"
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 48), FIRE_COLOR, -1)
            cv2.putText(frame, "!!! FIRE DETECTED - EVACUATE IMMEDIATELY !!!",
                        (8, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.85, WHITE, 2)
        elif has_smoke:
            alert_msg = "检测到烟雾异常，请排查火情隐患！"
            cv2.rectangle(frame, (0, 0), (frame.shape[1], 48), (80, 80, 80), -1)
            cv2.putText(frame, "SMOKE DETECTED - Check fire hazard",
                        (8, 33), cv2.FONT_HERSHEY_SIMPLEX, 0.85, WHITE, 2)

        return frame, has_fire or has_smoke, alert_msg


