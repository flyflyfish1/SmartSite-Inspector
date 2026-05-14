import threading
import time
from collections import deque

import cv2
import numpy as np
from ultralytics import YOLO

from .alert_manager import alert_manager
from .fire_detector import FireSmokeDetector
from .temporal_smoother import TemporalSmoother


VIOLATION_CLASSES = [2, 6]
SAFE_COLOR = (0, 220, 0)
PERSON_COLOR = (255, 100, 0)
WARN_COLOR = (0, 165, 255)
ALERT_COLOR = (0, 0, 255)


class VideoDetector:
    def __init__(
        self,
        source=0,
        model_path="runs/detect/workshop_safety_model6/weights/best.pt",
        device_code: str = "CAM-01",
        zone_name: str = "",
        window_size: int = 5,
        min_votes: int = 3,
        conf: float = 0.30,
    ):
        self.source = source
        self.conf = conf
        self.device_code = device_code or "CAM-01"
        self.zone_name = zone_name or ""
        self.model = YOLO(model_path)

        if isinstance(self.source, int) or str(self.source).isdigit():
            self.cap = cv2.VideoCapture(int(self.source), cv2.CAP_DSHOW)
            time.sleep(2)
        else:
            self.cap = cv2.VideoCapture(self.source)

        if not getattr(self, "cap", None) or not self.cap.isOpened():
            print(f"[ERROR] unable to open video source: {self.source}")

        self.polygon_normalized = []
        self.smoother = TemporalSmoother(window_size=window_size, min_votes=min_votes)
        self.alerted_tracks = set()
        self.behavior_alerted = {}
        self.track_paths = {}
        self.track_first_seen = {}

        self.fire_detector = FireSmokeDetector(model_path="models/fire_smoke.pt", conf=0.45)
        self.fire_alerted = False

        self.latest_frame_buffer = None
        self.frame_condition = threading.Condition()
        self.running = True
        self.thread = threading.Thread(target=self._process_loop, daemon=True)
        self.thread.start()

    def set_polygon(self, points):
        self.polygon_normalized = [(float(p["x"]), float(p["y"])) for p in points]

    def _open_capture(self):
        if isinstance(self.source, int) or str(self.source).isdigit():
            return cv2.VideoCapture(int(self.source), cv2.CAP_DSHOW)
        return cv2.VideoCapture(self.source)

    def _update_track_trace(self, track_id: int, foot: tuple[int, int], frame_shape):
        h, w = frame_shape[:2]
        if track_id not in self.track_paths:
            self.track_paths[track_id] = deque(maxlen=30)
            self.track_first_seen[track_id] = time.time()
        self.track_paths[track_id].append(
            {
                "x": round(foot[0] / max(w, 1), 4),
                "y": round(foot[1] / max(h, 1), 4),
                "ts": round(time.time(), 3),
            }
        )

    def _snapshot_track_trace(self, track_id: int):
        points = list(self.track_paths.get(track_id, []))
        first_seen = self.track_first_seen.get(track_id)
        dwell_seconds = max(0.0, time.time() - first_seen) if first_seen else 0.0
        return points, dwell_seconds

    def _analyze_live_behavior(self, track_id: int):
        points, dwell_seconds = self._snapshot_track_trace(track_id)
        if len(points) < 2:
            return points, dwell_seconds, []

        path_length = 0.0
        for index in range(1, len(points)):
            dx = float(points[index]["x"]) - float(points[index - 1]["x"])
            dy = float(points[index]["y"]) - float(points[index - 1]["y"])
            path_length += (dx * dx + dy * dy) ** 0.5

        start = points[0]
        end = points[-1]
        dx = float(end["x"]) - float(start["x"])
        dy = float(end["y"]) - float(start["y"])
        displacement = (dx * dx + dy * dy) ** 0.5
        avg_y = sum(float(point.get("y", 0.0)) for point in points) / max(len(points), 1)

        behavior_types = []
        if dwell_seconds >= 10 and path_length <= 0.18:
            behavior_types.append("loitering")
        if len(points) >= 8 and path_length >= 0.35 and displacement <= 0.12:
            behavior_types.append("wandering")
        if len(points) >= 6 and displacement >= 0.20 and avg_y >= 0.68:
            behavior_types.append("deep_entry")
        return points, dwell_seconds, behavior_types

    def _behavior_meta(self, behavior_type: str):
        mapping = {
            "loitering": ("Restricted Zone", "Risk Zone Loitering", "Loitering in risk zone"),
            "wandering": ("Restricted Zone", "Risk Zone Wandering", "Repeated wandering in risk zone"),
            "deep_entry": ("Restricted Zone", "Deep Zone Entry", "Deep entry into risk zone"),
        }
        return mapping.get(behavior_type, ("Restricted Zone", "Behavior Observation", behavior_type))

    def _cleanup_track_state(self, active_ids):
        stale_ids = [track_id for track_id in list(self.track_paths.keys()) if track_id not in active_ids]
        for track_id in stale_ids:
            self.track_paths.pop(track_id, None)
            self.track_first_seen.pop(track_id, None)
            self.alerted_tracks.discard(track_id)
            self.behavior_alerted.pop(track_id, None)

    def _zone_for_class(self, class_id: int) -> str:
        return "Helmet Zone" if class_id == 2 else "Assembly Area"

    def _rule_for_class(self, class_id: int) -> str:
        return "Helmet Compliance" if class_id == 2 else "Vest Compliance"

    def _violation_type_for_class(self, class_id: int) -> str:
        return "no_helmet" if class_id == 2 else "no_vest"

    def _violation_name_for_class(self, class_id: int) -> str:
        return "Missing Helmet" if class_id == 2 else "Missing Work Vest"

    def _process_loop(self):
        while self.running:
            try:
                if not getattr(self, "cap", None) or not self.cap.isOpened():
                    self.cap = self._open_capture()

                success, frame = self.cap.read()
                if not success or frame is None or frame.size == 0:
                    self._read_fail_count = getattr(self, "_read_fail_count", 0) + 1
                    backoff = min(0.5 * self._read_fail_count, 3.0)
                    if self._read_fail_count % 10 == 1:
                        print(f"[WARN] frame read failed ({self._read_fail_count})")
                    time.sleep(backoff)
                    if not (isinstance(self.source, int) or str(self.source).isdigit()) and getattr(self, "cap", None):
                        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                self._read_fail_count = 0

                results = self.model.track(
                    frame,
                    persist=True,
                    classes=[0, 1, 2, 3, 5, 6],
                    conf=self.conf,
                    tracker="bytetrack.yaml",
                    verbose=False,
                )

                boxes = results[0].boxes
                h, w = frame.shape[:2]
                alert_triggered_in_frame = False
                active_ids_this_frame = set()
                current_polygon = []
                if self.polygon_normalized:
                    current_polygon = [(int(p[0] * w), int(p[1] * h)) for p in self.polygon_normalized]

                if boxes is not None and boxes.id is not None:
                    track_ids = boxes.id.int().cpu().tolist()
                    xyxys = boxes.xyxy.cpu().tolist()
                    class_ids = boxes.cls.int().cpu().tolist()
                    confs = boxes.conf.cpu().tolist()

                    for track_id, box, class_id, conf in zip(track_ids, xyxys, class_ids, confs):
                        x1, y1, x2, y2 = map(int, box)
                        foot = (int((x1 + x2) / 2), int(y2))
                        active_ids_this_frame.add(track_id)
                        self._update_track_trace(track_id, foot, frame.shape)

                        in_poly = True
                        if len(current_polygon) >= 3:
                            poly_pts = np.array(current_polygon, np.int32)
                            in_poly = cv2.pointPolygonTest(poly_pts, foot, False) >= 0

                        if in_poly:
                            self.smoother.update(track_id, class_id)
                            stable_class = self.smoother.get_stable_class(track_id)
                            is_confirmed_violation = self.smoother.is_violation_confirmed(track_id, VIOLATION_CLASSES)
                        else:
                            self.smoother.reset_track(track_id)
                            stable_class = class_id
                            is_confirmed_violation = False

                        is_raw_violation = class_id in VIOLATION_CLASSES
                        if is_confirmed_violation and in_poly:
                            color = ALERT_COLOR
                            alert_triggered_in_frame = True
                            if track_id not in self.alerted_tracks:
                                trace_points, dwell_seconds = self._snapshot_track_trace(track_id)
                                alert_manager.add_alert(
                                    frame,
                                    description=f"[Safety violation] {self._violation_name_for_class(class_id)} target:{track_id}",
                                    violation_type=self._violation_type_for_class(class_id),
                                    source_device_code=self.device_code,
                                    zone_name=self._zone_for_class(class_id),
                                    rule_name=self._rule_for_class(class_id),
                                    track_id=str(track_id),
                                    trajectory_points=trace_points,
                                    dwell_seconds=dwell_seconds,
                                    detection_confidence=float(conf or 0.0),
                                )
                                self.alerted_tracks.add(track_id)
                        elif in_poly and class_id == 3:
                            trace_points, dwell_seconds, behavior_types = self._analyze_live_behavior(track_id)
                            triggered = self.behavior_alerted.setdefault(track_id, set())
                            if behavior_types:
                                color = WARN_COLOR
                                for behavior_type in behavior_types:
                                    if behavior_type in triggered:
                                        continue
                                    zone_name, rule_name, description_label = self._behavior_meta(behavior_type)
                                    alert_manager.add_alert(
                                        frame,
                                        description=f"[Behavior alert] {description_label} target:{track_id}",
                                        violation_type=behavior_type,
                                        source_device_code=self.device_code,
                                        zone_name=zone_name,
                                        rule_name=rule_name,
                                        track_id=str(track_id),
                                        trajectory_points=trace_points,
                                        dwell_seconds=dwell_seconds,
                                        detection_confidence=max(float(conf or 0.0), 0.58),
                                    )
                                    triggered.add(behavior_type)
                        elif is_raw_violation and not in_poly:
                            color = WARN_COLOR
                        elif class_id == 3:
                            color = PERSON_COLOR
                        else:
                            color = SAFE_COLOR

                        stable_name = self.model.names.get(stable_class if stable_class is not None else class_id, "Unknown")
                        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                        label = f"ID:{track_id} {stable_name} {conf:.2f}"
                        cv2.putText(frame, label, (x1, max(y1 - 10, 0)), cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2)
                        cv2.circle(frame, foot, 5, color, -1)

                self.smoother.cleanup_stale(active_ids_this_frame)
                self._cleanup_track_state(active_ids_this_frame)

                frame, fire_detected, fire_msg = self.fire_detector.detect(frame)
                if fire_detected and not self.fire_alerted:
                    vtype = "fire" if "火" in fire_msg or "flame" in fire_msg.lower() else "smoke"
                    alert_manager.add_alert(
                        frame,
                        fire_msg,
                        violation_type=vtype,
                        source_device_code=self.device_code,
                        zone_name="Fire Zone" if vtype == "fire" else "Smoke Zone",
                        rule_name="Fire Hotspot" if vtype == "fire" else "Smoke Leakage",
                        detection_confidence=0.78,
                    )
                    self.fire_alerted = True
                elif not fire_detected:
                    self.fire_alerted = False

                if current_polygon:
                    poly_pts = np.array(current_polygon, np.int32).reshape((-1, 1, 2))
                    poly_color = ALERT_COLOR if alert_triggered_in_frame else (0, 80, 255)
                    overlay = frame.copy()
                    cv2.fillPoly(overlay, [poly_pts], poly_color)
                    cv2.addWeighted(overlay, 0.25, frame, 0.75, 0, frame)
                    cv2.polylines(frame, [poly_pts], True, poly_color, 2)
                    cv2.putText(
                        frame,
                        f"Temporal Window: {self.smoother.window_size}f | Votes: {self.smoother.min_votes}",
                        (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (0, 200, 255),
                        2,
                    )

                _ret, buffer = cv2.imencode(".jpg", frame)
                frame_bytes = (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + buffer.tobytes() + b"\r\n"
                )

                with self.frame_condition:
                    self.latest_frame_buffer = frame_bytes
                    self.frame_condition.notify_all()
            except Exception as exc:
                print(f"[ERROR] detector loop failed: {exc}")
                time.sleep(1)

    def generate_frames(self):
        while self.running:
            with self.frame_condition:
                self.frame_condition.wait(timeout=1.0)
                buffer = self.latest_frame_buffer
            if buffer:
                yield buffer

    def release(self):
        self.running = False
        if getattr(self, "cap", None):
            self.cap.release()

    def is_capture_open(self) -> bool:
        return bool(getattr(self, "cap", None) and self.cap.isOpened())
