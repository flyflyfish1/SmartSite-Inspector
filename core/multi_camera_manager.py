import os
import threading
import time
from typing import Any

from .detector import VideoDetector


class MultiCameraManager:
    def __init__(self, default_model_path: str):
        self.default_model_path = default_model_path
        self._lock = threading.RLock()
        self._detectors: dict[str, VideoDetector] = {}
        self._meta: dict[str, dict[str, Any]] = {}

    def _normalize_source(self, source: Any):
        if isinstance(source, str) and source.isdigit():
            return int(source)
        return source

    def start_device(
        self,
        device_code: str,
        source: Any,
        model_path: str | None = None,
        zone_name: str = "",
        restart: bool = False,
        conf: float | None = None,
    ) -> dict:
        model_file = model_path or self.default_model_path
        if not os.path.exists(model_file):
            raise FileNotFoundError(model_file)
        normalized_source = self._normalize_source(source)
        with self._lock:
            existing = self._detectors.get(device_code)
            if existing and not restart:
                return self.get_runtime_status(device_code) or {
                    "device_code": device_code,
                    "status": "running",
                }
            if existing:
                existing.release()
                self._detectors.pop(device_code, None)
            detector = VideoDetector(
                source=normalized_source,
                model_path=model_file,
                device_code=device_code,
                zone_name=zone_name,
                conf=float(conf) if conf is not None else 0.30,
            )
            self._detectors[device_code] = detector
            self._meta[device_code] = {
                "device_code": device_code,
                "source": str(source),
                "zone_name": zone_name,
                "model_path": model_file,
                "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            }
            return self.get_runtime_status(device_code) or {"device_code": device_code, "status": "running"}

    def stop_device(self, device_code: str) -> bool:
        with self._lock:
            detector = self._detectors.pop(device_code, None)
            if not detector:
                return False
            detector.release()
            meta = self._meta.setdefault(device_code, {"device_code": device_code})
            meta["stopped_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            return True

    def stop_all(self):
        with self._lock:
            device_codes = list(self._detectors.keys())
        for device_code in device_codes:
            self.stop_device(device_code)

    def get_detector(self, device_code: str) -> VideoDetector | None:
        with self._lock:
            return self._detectors.get(device_code)

    def set_polygon(self, device_code: str, points: list[dict[str, float]]) -> bool:
        detector = self.get_detector(device_code)
        if not detector:
            return False
        detector.set_polygon(points)
        return True

    def generate_stream(self, device_code: str):
        detector = self.get_detector(device_code)
        if not detector:
            raise KeyError(device_code)
        yield from detector.generate_frames()

    def get_runtime_status(self, device_code: str) -> dict | None:
        with self._lock:
            detector = self._detectors.get(device_code)
            meta = dict(self._meta.get(device_code, {}))
        if not detector:
            if not meta:
                return None
            meta["status"] = "stopped"
            meta["capture_open"] = False
            return meta
        meta["status"] = "running" if detector.running else "stopped"
        meta["capture_open"] = detector.is_capture_open()
        meta["source"] = str(meta.get("source", detector.source))
        return meta

    def list_runtime_statuses(self) -> list[dict]:
        with self._lock:
            device_codes = sorted(set(self._meta.keys()) | set(self._detectors.keys()))
        statuses = []
        for device_code in device_codes:
            status = self.get_runtime_status(device_code)
            if status:
                statuses.append(status)
        return statuses

    def update_model_path(self, model_path: str):
        if model_path:
            self.default_model_path = model_path
