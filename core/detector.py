import cv2
import numpy as np
import threading
import time
from ultralytics import YOLO
from .alert_manager import alert_manager
from .temporal_smoother import TemporalSmoother
from .fire_detector import FireSmokeDetector

# 违规类别 ID
VIOLATION_CLASSES = [2, 6]   # 2=Non-Helmet, 6=bare-arms (Missing Vest)
SAFE_COLOR    = (0, 220, 0)   # 绿 - 合规目标
PERSON_COLOR  = (255, 100, 0) # 蓝 - 普通人员
WARN_COLOR    = (0, 165, 255) # 橙 - 区域外违规
ALERT_COLOR   = (0, 0, 255)   # 红 - 已确认违规


class VideoDetector:
    def __init__(self, source=0,
                 model_path="runs/detect/workshop_safety_model6/weights/best.pt",
                 window_size: int = 5,
                 min_votes: int = 3,
                 conf: float = 0.30):
        """
        Args:
            source:      视频源 (摄像头索引或文件路径)
            model_path:  YOLO 权重路径
            window_size: 时序平滑滑动窗口帧数 (默认 5 帧)
            min_votes:   确认违规所需最少帧数 (默认 3/5)
        """
        self.source = source
        self.conf   = conf          # 动态可调置信度阈值
        self.model  = YOLO(model_path)

        # Windows 下用 DirectShow 避免黑屏
        if isinstance(self.source, int) or str(self.source).isdigit():
            self.cap = cv2.VideoCapture(int(self.source), cv2.CAP_DSHOW)
            time.sleep(2)   # 摄像头预热
        else:
            self.cap = cv2.VideoCapture(self.source)

        if not getattr(self, 'cap', None) or not self.cap.isOpened():
            print(f"[ERROR] 无法打开视频源: {self.source}")

        self.polygon_normalized = []  # 归一化多边形坐标 [(x, y), ...]

        # ── 时序一致性优化 ──────────────────────────────────────────
        self.smoother = TemporalSmoother(
            window_size=window_size,
            min_votes=min_votes
        )
        self.alerted_tracks = set()   # 已触发告警的 ID

        # ── 烟火检测（并行第二模型）────────────────────────────────
        self.fire_detector = FireSmokeDetector(
            model_path="models/fire_smoke.pt",
            conf=0.45
        )
        self.fire_alerted = False     # 烟火告警冷却标志

        # ── 视频流广播机制 (线程安全) ────────────────────────────────
        self.latest_frame_buffer = None
        self.frame_condition = threading.Condition()
        self.running = True
        self.thread = threading.Thread(target=self._process_loop, daemon=True)
        self.thread.start()

    def set_polygon(self, points):
        """更新归一化坐标多边形 (0.0 ~ 1.0)"""
        self.polygon_normalized = [(float(p['x']), float(p['y'])) for p in points]

    def _process_loop(self):
        while self.running:
            try:
                # 重连逻辑
                if not getattr(self, 'cap', None) or not self.cap.isOpened():
                    if isinstance(self.source, int) or str(self.source).isdigit():
                        self.cap = cv2.VideoCapture(int(self.source), cv2.CAP_DSHOW)
                    else:
                        self.cap = cv2.VideoCapture(self.source)

                success, frame = self.cap.read()
                if not success or frame is None or frame.size == 0:
                    self._read_fail_count = getattr(self, '_read_fail_count', 0) + 1
                    backoff = min(0.5 * self._read_fail_count, 3.0)  # 最多等 3 秒
                    if self._read_fail_count % 10 == 1:
                        print(f"[WARN] 帧采集失败 (连续 {self._read_fail_count} 次)")
                    time.sleep(backoff)
                    if not (isinstance(self.source, int) or str(self.source).isdigit()):
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                self._read_fail_count = 0   # 读取成功后重置

                # YOLOv8 + ByteTrack 追踪推理（conf 可由设置接口动态调整）
                results = self.model.track(
                    frame, persist=True,
                    classes=[0, 1, 2, 3, 5, 6],
                    conf=self.conf,
                    tracker="bytetrack.yaml",
                    verbose=False
                )

                boxes = results[0].boxes
                h, w = frame.shape[:2]
                alert_triggered_in_frame = False
                active_ids_this_frame = set()

                # 将归一化多边形还原为像素坐标
                current_polygon = []
                if self.polygon_normalized:
                    current_polygon = [(int(p[0] * w), int(p[1] * h))
                                       for p in self.polygon_normalized]

                if boxes is not None and boxes.id is not None:
                    track_ids  = boxes.id.int().cpu().tolist()
                    xyxys      = boxes.xyxy.cpu().tolist()
                    class_ids  = boxes.cls.int().cpu().tolist()
                    confs      = boxes.conf.cpu().tolist()

                    for track_id, box, class_id, conf in zip(track_ids, xyxys, class_ids, confs):
                        x1, y1, x2, y2 = map(int, box)
                        foot = (int((x1 + x2) / 2), int(y2))
                        active_ids_this_frame.add(track_id)

                        # 判断是否在多边形内（无多边形则全帧）
                        in_poly = True
                        if len(current_polygon) >= 3:
                            poly_pts = np.array(current_polygon, np.int32)
                            in_poly = cv2.pointPolygonTest(poly_pts, foot, False) >= 0

                        # ── 时序平滑核心逻辑 ─────────────────────────────
                        if in_poly:
                            # 更新该 ID 的滑动窗口
                            self.smoother.update(track_id, class_id)

                            # 从窗口获取稳定类别（消除单帧跳变）
                            stable_class = self.smoother.get_stable_class(track_id)

                            # 判断违规：需连续窗口内 >= min_votes 帧确认
                            is_confirmed_violation = self.smoother.is_violation_confirmed(
                                track_id, VIOLATION_CLASSES
                            )
                        else:
                            # 离开区域 → 清空该目标的历史窗口
                            self.smoother.reset_track(track_id)
                            stable_class = class_id
                            is_confirmed_violation = False

                        # ── 颜色 & 标签决策 ──────────────────────────────
                        is_raw_violation = class_id in VIOLATION_CLASSES

                        if is_confirmed_violation and in_poly:
                            color = ALERT_COLOR          # 红 - 时序确认的违规
                            alert_triggered_in_frame = True

                            if track_id not in self.alerted_tracks:
                                vtype = "no_helmet" if class_id == 2 else "no_vest"
                                vname = "未佩戴安全帽" if class_id == 2 else "未穿工作服"
                                alert_manager.add_alert(
                                    frame,
                                    description=f"【安全违规】{vname}  目标ID: {track_id}",
                                    violation_type=vtype
                                )
                                self.alerted_tracks.add(track_id)

                        elif is_raw_violation and not in_poly:
                            color = WARN_COLOR            # 橙 - 区域外违规（不告警）
                        elif class_id == 3:
                            color = PERSON_COLOR          # 蓝 - 人员
                        else:
                            color = SAFE_COLOR            # 绿 - 合规

                        # 使用稳定类别名称显示（防止标签跳变）
                        stable_name = self.model.names.get(
                            stable_class if stable_class is not None else class_id,
                            "Unknown"
                        )

                        # 绘制检测框 & 标签
                        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                        label = f"ID:{track_id} {stable_name} {conf:.2f}"
                        cv2.putText(frame, label, (x1, max(y1 - 10, 0)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2)
                        cv2.circle(frame, foot, 5, color, -1)

                # 清理本帧不再出现的过期 Track ID
                self.smoother.cleanup_stale(active_ids_this_frame)

                # ── 烟火并行检测（最高优先级）─────────────────────────
                frame, fire_detected, fire_msg = self.fire_detector.detect(frame)
                if fire_detected and not self.fire_alerted:
                    vtype = "fire" if "火" in fire_msg else "smoke"
                    alert_manager.add_alert(frame, fire_msg, violation_type=vtype)
                    self.fire_alerted = True
                elif not fire_detected:
                    self.fire_alerted = False

                # 绘制多边形围栏
                if current_polygon:
                    poly_pts = np.array(current_polygon, np.int32).reshape((-1, 1, 2))
                    poly_color = ALERT_COLOR if alert_triggered_in_frame else (0, 80, 255)
                    overlay = frame.copy()
                    cv2.fillPoly(overlay, [poly_pts], poly_color)
                    cv2.addWeighted(overlay, 0.25, frame, 0.75, 0, frame)
                    cv2.polylines(frame, [poly_pts], True, poly_color, 2)

                    # 在角落显示时序参数（论文演示用）
                    cv2.putText(frame,
                        f"Temporal Window: {self.smoother.window_size}f | Votes: {self.smoother.min_votes}",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 2)

                # MJPEG 编码输出
                ret, buffer = cv2.imencode('.jpg', frame)
                frame_bytes = (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
                       
                with self.frame_condition:
                    self.latest_frame_buffer = frame_bytes
                    self.frame_condition.notify_all()

            except Exception as e:
                print(f"[ERROR] 视频处理循环遇到异常: {e}")
                time.sleep(1)

    def generate_frames(self):
        """线程安全的生成器：允许并发客户端获取最新的一帧，而不会多次读取摄像头"""
        while self.running:
            with self.frame_condition:
                self.frame_condition.wait(timeout=1.0)
                buffer = self.latest_frame_buffer
            if buffer:
                yield buffer

    def release(self):
        self.running = False
        if getattr(self, 'cap', None):
            self.cap.release()
