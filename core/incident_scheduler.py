import threading

from core.alert_manager import alert_manager


class IncidentEscalationScheduler:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                alert_manager.run_overdue_incident_scan()
                alert_manager.run_accountability_scan()
                alert_manager.snapshot_team_scores()
                alert_manager.run_cross_camera_scan()
                self._stop_event.wait(30)
            except Exception as exc:
                print(f"[Incident scheduler] loop failed: {exc}")
                self._stop_event.wait(30)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="incident-escalation-scheduler",
            daemon=True,
        )
        self._thread.start()
        print("[Incident scheduler] started")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        self._thread = None


incident_escalation_scheduler = IncidentEscalationScheduler()
