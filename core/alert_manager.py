import datetime
import os

import cv2
import pymysql
from dotenv import load_dotenv

from .llm_utils import chat_text, is_llm_available
from .notifier import notifier

load_dotenv()

MAX_ALERT_FILES = 200


class AlertManager:
    def __init__(self, alerts_dir="alerts"):
        self.host = os.getenv("DB_HOST", "localhost")
        self.user = os.getenv("DB_USER", "root")
        self.password = os.getenv("DB_PASSWORD", "123456")
        self.db_name = os.getenv("DB_NAME", "workshop_safety_db")
        self.alerts_dir = alerts_dir

        os.makedirs(self.alerts_dir, exist_ok=True)
        self._init_db()

    def _get_conn(self, include_db=True):
        kwargs = {
            "host": self.host,
            "user": self.user,
            "password": self.password,
            "cursorclass": pymysql.cursors.DictCursor,
        }
        if include_db:
            kwargs["database"] = self.db_name
        return pymysql.connect(**kwargs)

    def _init_db(self):
        try:
            conn = self._get_conn(include_db=False)
            with conn.cursor() as cur:
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS {self.db_name} "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                )
            conn.commit()
            conn.close()

            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS alerts (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        timestamp DATETIME NOT NULL,
                        image_path VARCHAR(255) NOT NULL,
                        violation_type VARCHAR(64) NOT NULL DEFAULT 'unknown',
                        description TEXT
                    )
                    """
                )
                try:
                    cur.execute(
                        "ALTER TABLE alerts ADD COLUMN violation_type VARCHAR(64) "
                        "NOT NULL DEFAULT 'unknown' AFTER image_path;"
                    )
                    conn.commit()
                except pymysql.err.OperationalError:
                    pass
            conn.commit()
            conn.close()
            print(f"[DB] 已连接到 MySQL: {self.db_name}")
        except Exception as exc:
            print(f"[DB] 初始化失败: {exc}")

    def add_alert(self, frame, description="", violation_type="unknown"):
        now = datetime.datetime.now()
        timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S")
        filename = f"alert_{now.strftime('%Y%m%d_%H%M%S_%f')}.jpg"
        filepath = os.path.join(self.alerts_dir, filename)

        cv2.imwrite(filepath, frame)
        self._cleanup_old_files()

        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO alerts (timestamp, image_path, violation_type, description)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (timestamp_str, filepath, violation_type, description),
                )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] 写入告警失败: {exc}")

        if notifier.is_configured():
            subject, body = self._build_ai_alert_email(
                timestamp_str=timestamp_str,
                description=description,
                violation_type=violation_type,
            )
            notifier.send_alert(description, filepath, subject=subject, body=body)

        return filename

    def _violation_label(self, violation_type: str) -> str:
        mapping = {
            "no_helmet": "未佩戴安全帽",
            "no_vest": "未穿工作服",
            "fire": "明火预警",
            "smoke": "烟雾预警",
            "unknown": "未知预警",
        }
        return mapping.get(violation_type, violation_type or "未知预警")

    def _get_recent_type_stats(self, violation_type: str, hours: int = 24, limit: int = 3):
        stats = {"count": 0, "recent_items": []}
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM alerts
                    WHERE violation_type = %s
                      AND timestamp >= DATE_SUB(NOW(), INTERVAL %s HOUR)
                    """,
                    (violation_type, int(hours)),
                )
                count_row = cur.fetchone() or {}
                stats["count"] = int(count_row.get("total") or 0)

                cur.execute(
                    """
                    SELECT timestamp, description
                    FROM alerts
                    WHERE violation_type = %s
                    ORDER BY id DESC
                    LIMIT %s
                    """,
                    (violation_type, int(limit)),
                )
                rows = cur.fetchall() or []
            conn.close()

            stats["recent_items"] = [
                {
                    "timestamp": row["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
                    if hasattr(row.get("timestamp"), "strftime")
                    else str(row.get("timestamp")),
                    "description": row.get("description") or "",
                }
                for row in rows
            ]
        except Exception as exc:
            print(f"[DB] recent stats query failed: {exc}")
        return stats

    def _build_fallback_alert_email(self, timestamp_str: str, description: str, violation_type: str, stats: dict):
        label = self._violation_label(violation_type)
        subject = f"[车间安全 AI预警] {label}"
        recent_lines = [
            f"- {item['timestamp']} {item['description']}"
            for item in stats.get("recent_items", [])[:3]
        ]
        recent_text = "\n".join(recent_lines) if recent_lines else "无"
        body = (
            f"AI预警通知\n\n"
            f"事件时间：{timestamp_str}\n"
            f"事件类型：{label}\n"
            f"事件描述：{description}\n"
            f"近24小时同类告警次数：{stats.get('count', 0)}\n\n"
            f"建议处置：\n"
            f"1. 立即核查现场并确认人员状态。\n"
            f"2. 对相关人员进行当场纠正和登记。\n"
            f"3. 如短时间内重复发生，请加强该区域巡查。\n\n"
            f"最近同类事件：\n{recent_text}"
        )
        return subject, body

    def _build_ai_alert_email(self, timestamp_str: str, description: str, violation_type: str):
        stats = self._get_recent_type_stats(violation_type, hours=24, limit=3)
        fallback_subject, fallback_body = self._build_fallback_alert_email(
            timestamp_str, description, violation_type, stats
        )
        if not is_llm_available():
            return fallback_subject, fallback_body

        try:
            label = self._violation_label(violation_type)
            recent_text = "\n".join(
                f"- {item['timestamp']} {item['description']}"
                for item in stats.get("recent_items", [])
            ) or "无"
            ai_body = chat_text(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是车间安全值班助理。"
                            "请把预警信息整理成简洁中文邮件正文。"
                            "必须包含：事件判断、风险提示、近24小时同类次数、处置建议。"
                            "控制在220字以内，不要使用Markdown。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"事件时间：{timestamp_str}\n"
                            f"事件类型：{label}\n"
                            f"事件描述：{description}\n"
                            f"近24小时同类告警次数：{stats.get('count', 0)}\n"
                            f"最近同类事件：\n{recent_text}"
                        ),
                    },
                ],
                model=os.getenv("ALERT_EMAIL_MODEL", os.getenv("AGENT_MODEL", "gpt-4o-mini")),
                temperature=0.2,
            )
            return fallback_subject, (ai_body or fallback_body).strip()
        except Exception as exc:
            print(f"[AI] alert email generation failed: {exc}")
            return fallback_subject, fallback_body

    def _cleanup_old_files(self):
        try:
            files = sorted(
                [file_name for file_name in os.listdir(self.alerts_dir) if file_name.endswith(".jpg")],
                reverse=True,
            )
            for old_name in files[MAX_ALERT_FILES:]:
                try:
                    os.remove(os.path.join(self.alerts_dir, old_name))
                except OSError:
                    pass
        except Exception:
            pass

    def get_alerts(self, limit=50):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT %s", (int(limit),))
                rows = cur.fetchall() or []
            conn.close()
            for row in rows:
                if isinstance(row.get("timestamp"), datetime.datetime):
                    row["timestamp"] = row["timestamp"].strftime("%Y-%m-%d %H:%M:%S")
            return rows
        except Exception as exc:
            print(f"[DB] get_alerts failed: {exc}")
            return []

    def get_stats(self):
        stats = {
            "by_type": {"no_helmet": 0, "no_vest": 0, "fire": 0, "smoke": 0, "unknown": 0},
            "daily": [],
        }
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT violation_type, COUNT(*) AS cnt FROM alerts GROUP BY violation_type")
                for row in cur.fetchall() or []:
                    violation_type = row.get("violation_type") or "unknown"
                    if violation_type in stats["by_type"]:
                        stats["by_type"][violation_type] = row.get("cnt", 0)
                    else:
                        stats["by_type"]["unknown"] += row.get("cnt", 0)

                cur.execute(
                    """
                    SELECT DATE(timestamp) AS day, COUNT(*) AS count
                    FROM alerts
                    GROUP BY DATE(timestamp)
                    ORDER BY day DESC
                    LIMIT 7
                    """
                )
                daily_rows = cur.fetchall() or []
            conn.close()

            daily = []
            for row in daily_rows:
                day_value = row.get("day")
                daily.append(
                    {
                        "date": day_value.strftime("%Y-%m-%d") if hasattr(day_value, "strftime") else str(day_value),
                        "count": row.get("count", 0),
                    }
                )
            daily.reverse()
            stats["daily"] = daily
        except Exception as exc:
            print(f"[DB] get_stats failed: {exc}")
        return stats


alert_manager = AlertManager()
