import datetime
import os
import threading
import time

from core.ai_assistant import generate_report
from core.notifier import notifier


class DailyReportScheduler:
    def __init__(self):
        self._stop_event = threading.Event()
        self._thread = None
        self._last_sent_date = None

    def _is_enabled(self) -> bool:
        return os.getenv("WECOM_REPORT_ENABLED", "0").strip().lower() in {"1", "true", "yes", "on"}

    def _report_time(self) -> str:
        value = os.getenv("WECOM_REPORT_TIME", "09:00").strip() or "09:00"
        return value

    def _report_days(self) -> int:
        raw = os.getenv("WECOM_REPORT_DAYS", "1").strip() or "1"
        try:
            days = int(raw)
        except ValueError:
            days = 1
        return max(1, min(days, 30))

    def _should_send_now(self, now: datetime.datetime) -> bool:
        target = self._report_time()
        current = now.strftime("%H:%M")
        if current != target:
            return False
        if self._last_sent_date == now.date():
            return False
        return True

    def _send_report(self) -> None:
        days = self._report_days()
        result = generate_report(date_range_days=days)
        if result.get("error"):
            print(f"[Daily report] generate failed: {result['error']}")
            return
        report_text = str(result.get("report") or "").strip()
        if not report_text:
            print("[Daily report] empty report")
            return
        title = f"车间安全 AI 日报：最近 {days} 天"
        notifier.send_wecom(title, report_text)
        self._last_sent_date = datetime.date.today()
        print(f"[Daily report] queued at {datetime.datetime.now():%Y-%m-%d %H:%M:%S}")

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                if self._is_enabled() and notifier.is_wecom_configured():
                    now = datetime.datetime.now()
                    if self._should_send_now(now):
                        self._send_report()
                self._stop_event.wait(20)
            except Exception as exc:
                print(f"[Daily report] loop failed: {exc}")
                self._stop_event.wait(20)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="daily-report-scheduler", daemon=True)
        self._thread.start()
        print("[Daily report] scheduler started")

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3)
        self._thread = None


daily_report_scheduler = DailyReportScheduler()
