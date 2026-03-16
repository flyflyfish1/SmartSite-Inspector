"""
告警管理模块 - MySQL 持久化存储
改进：
  1. 从环境变量读取 DB 配置，不硬编码密码
  2. 新增 violation_type 结构化字段，统计仅靠该字段，不做字符串模糊匹配
  3. 定期清理过期文件（只保留最近 N 条截图）
"""
import datetime
import os
import cv2
import pymysql
from dotenv import load_dotenv
from .notifier import notifier

load_dotenv()

# 最多保留告警截图数量（超出后自动删除最旧的）
MAX_ALERT_FILES = 200

class AlertManager:
    def __init__(self, alerts_dir="alerts"):
        self.host     = os.getenv("DB_HOST", "localhost")
        self.user     = os.getenv("DB_USER", "root")
        self.password = os.getenv("DB_PASSWORD", "123456")
        self.db_name  = os.getenv("DB_NAME", "workshop_safety_db")
        self.alerts_dir = alerts_dir
        
        os.makedirs(self.alerts_dir, exist_ok=True)
        self._init_db()
        
    def _get_conn(self, include_db=True):
        try:
            kwargs = dict(
                host=self.host, user=self.user, password=self.password,
                cursorclass=pymysql.cursors.DictCursor
            )
            if include_db:
                kwargs["database"] = self.db_name
            return pymysql.connect(**kwargs)
        except pymysql.MySQLError as e:
            print(f"[DB] 连接失败: {e}")
            raise

    def _init_db(self):
        try:
            conn = self._get_conn(include_db=False)
            with conn.cursor() as cur:
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS {self.db_name}"
                    f" CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                )
            conn.commit(); conn.close()

            conn = self._get_conn()
            with conn.cursor() as cur:
                # violation_type 是结构化字段（no_helmet / no_vest / fire / smoke / unknown）
                cur.execute('''
                    CREATE TABLE IF NOT EXISTS alerts (
                        id             INT AUTO_INCREMENT PRIMARY KEY,
                        timestamp      DATETIME     NOT NULL,
                        image_path     VARCHAR(255) NOT NULL,
                        violation_type VARCHAR(64)  NOT NULL DEFAULT "unknown",
                        description    TEXT
                    )
                ''')
                # 为旧表补列（首次升级时）
                try:
                    cur.execute(
                        "ALTER TABLE alerts ADD COLUMN violation_type VARCHAR(64)"
                        " NOT NULL DEFAULT 'unknown' AFTER image_path;"
                    )
                    conn.commit()
                    print("[DB] 已为 alerts 表添加 violation_type 字段")
                except pymysql.err.OperationalError:
                    pass  # 列已存在，忽略
                # 为历史数据回填 violation_type（只处理 unknown）
                cur.execute("""
                    UPDATE alerts
                    SET violation_type='no_helmet'
                    WHERE violation_type='unknown' AND (
                        description LIKE '%%安全帽%%' OR description LIKE '%%helmet%%'
                    )
                """)
                cur.execute("""
                    UPDATE alerts
                    SET violation_type='no_vest'
                    WHERE violation_type='unknown' AND (
                        description LIKE '%%工作服%%' OR description LIKE '%%vest%%'
                    )
                """)
                cur.execute("""
                    UPDATE alerts
                    SET violation_type='fire'
                    WHERE violation_type='unknown' AND (
                        description LIKE '%%明火%%' OR description LIKE '%%fire%%' OR description LIKE '%%火情%%'
                    )
                """)
                cur.execute("""
                    UPDATE alerts
                    SET violation_type='smoke'
                    WHERE violation_type='unknown' AND (
                        description LIKE '%%烟%%' OR description LIKE '%%smoke%%'
                    )
                """)
            conn.commit(); conn.close()
            print(f"[DB] 已连接到 MySQL: {self.db_name}")
        except Exception as e:
            print(f"[DB] 初始化失败: {e}")
        
    def add_alert(self, frame, description="", violation_type="unknown"):
        now = datetime.datetime.now()
        timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S")
        filename = f"alert_{now.strftime('%Y%m%d_%H%M%S_%f')}.jpg"
        filepath = os.path.join(self.alerts_dir, filename)
        
        cv2.imwrite(filepath, frame)
        self._cleanup_old_files()
        
        if notifier.is_configured():
            notifier.send_alert(description, filepath)
        
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO alerts (timestamp, image_path, violation_type, description)"
                    " VALUES (%s, %s, %s, %s)",
                    (timestamp_str, filepath, violation_type, description)
                )
            conn.commit(); conn.close()
        except Exception as e:
            print(f"[DB] 写入告警失败: {e}")
        
        return filename

    def _cleanup_old_files(self):
        """保留最新的 MAX_ALERT_FILES 个截图，删除多余的旧文件"""
        try:
            files = sorted(
                [f for f in os.listdir(self.alerts_dir) if f.endswith('.jpg')],
                reverse=True
            )
            for old in files[MAX_ALERT_FILES:]:
                try:
                    os.remove(os.path.join(self.alerts_dir, old))
                except OSError:
                    pass
        except Exception:
            pass

    def get_alerts(self, limit=50):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM alerts ORDER BY id DESC LIMIT %s",
                    (int(limit),)
                )
                rows = cur.fetchall()
            conn.close()
            for r in rows:
                if isinstance(r.get('timestamp'), datetime.datetime):
                    r['timestamp'] = r['timestamp'].strftime("%Y-%m-%d %H:%M:%S")
            return rows
        except Exception as e:
            print(f"[DB] get_alerts 失败: {e}")
            return []

    def get_stats(self):
        stats = {
            "by_type": {"no_helmet": 0, "no_vest": 0, "fire": 0, "smoke": 0, "unknown": 0},
            "daily": []
        }
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                # 按 violation_type 精确统计（不做字符串模糊匹配）
                cur.execute(
                    "SELECT violation_type, COUNT(*) as cnt FROM alerts GROUP BY violation_type"
                )
                for row in cur.fetchall():
                    vt = row['violation_type'] or 'unknown'
                    if vt in stats['by_type']:
                        stats['by_type'][vt] = row['cnt']
                    else:
                        stats['by_type']['unknown'] += row['cnt']

                cur.execute('''
                    SELECT DATE(timestamp) as day, COUNT(*) as count
                    FROM alerts
                    GROUP BY DATE(timestamp)
                    ORDER BY day DESC
                    LIMIT 7
                ''')
                daily = []
                for r in cur.fetchall():
                    dv = r['day']
                    daily.append({
                        "date": dv.strftime("%Y-%m-%d") if hasattr(dv, 'strftime') else str(dv),
                        "count": r['count']
                    })
                daily.reverse()
                stats['daily'] = daily
            conn.close()
        except Exception as e:
            print(f"[DB] get_stats 失败: {e}")
        return stats

# Singleton
alert_manager = AlertManager()
