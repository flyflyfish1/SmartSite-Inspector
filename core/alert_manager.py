import datetime
import json
import os
from typing import Any

import cv2
import pymysql
from dotenv import load_dotenv

from .llm_utils import chat_text, is_llm_available
from .notifier import notifier

load_dotenv()

MAX_ALERT_FILES = 200
ALERT_MERGE_MINUTES = 10
COMPOSITE_WINDOW_MINUTES = 3
REPEAT_WINDOW_MINUTES = 15
OVERDUE_ACK_MINUTES = 15
OVERDUE_RESOLVE_MINUTES = 60
AUTO_APPROVE_CONFIDENCE = 0.82
REVIEW_REQUIRED_CONFIDENCE = 0.62


def _now() -> datetime.datetime:
    return datetime.datetime.now()


class AlertManager:
    def __init__(self, alerts_dir: str = "alerts"):
        self.host = os.getenv("DB_HOST", "localhost")
        self.user = os.getenv("DB_USER", "root")
        self.password = os.getenv("DB_PASSWORD", "123456")
        self.db_name = os.getenv("DB_NAME", "workshop_safety_db")
        self.alerts_dir = alerts_dir

        os.makedirs(self.alerts_dir, exist_ok=True)
        self.alerts_dir = os.path.abspath(self.alerts_dir)
        self.schema_marker_path = os.path.join(self.alerts_dir, ".schema_ready")
        if self._should_skip_startup_bootstrap():
            print(f"[DB] Startup schema bootstrap skipped for {self.db_name}")
        else:
            self._init_db()

    def _get_conn(self, include_db: bool = True):
        kwargs = {
            "host": self.host,
            "user": self.user,
            "password": self.password,
            "cursorclass": pymysql.cursors.DictCursor,
            "autocommit": False,
            "connect_timeout": int(os.getenv("DB_CONNECT_TIMEOUT", "10")),
            "read_timeout": int(os.getenv("DB_READ_TIMEOUT", "30")),
            "write_timeout": int(os.getenv("DB_WRITE_TIMEOUT", "30")),
        }
        if include_db:
            kwargs["database"] = self.db_name
        return pymysql.connect(**kwargs)

    def _exec_quiet(self, cur, sql: str, params=None):
        try:
            cur.execute(sql, params or ())
            return True
        except Exception:
            return False

    def _ensure_zone_responsibility_schema(self):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS zone_responsibility_profiles (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        zone_name VARCHAR(128) NOT NULL UNIQUE,
                        team_name VARCHAR(128) DEFAULT '',
                        owner_name VARCHAR(128) DEFAULT '',
                        deputy_owner VARCHAR(128) DEFAULT '',
                        owner_phone VARCHAR(64) DEFAULT '',
                        owner_wecom_userid VARCHAR(128) DEFAULT '',
                        escalation_contact VARCHAR(128) DEFAULT '',
                        notify_enabled TINYINT(1) NOT NULL DEFAULT 1,
                        urgent_notify_enabled TINYINT(1) NOT NULL DEFAULT 1,
                        notes TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN responsible_team VARCHAR(128) DEFAULT ''
                    AFTER owner_name
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN owner_phone VARCHAR(64) DEFAULT ''
                    AFTER responsible_team
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN owner_wecom_userid VARCHAR(128) DEFAULT ''
                    AFTER owner_phone
                    """,
                )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] ensure zone responsibility schema failed: {exc}")

    def _should_skip_startup_bootstrap(self) -> bool:
        if os.getenv("ENABLE_STARTUP_SCHEMA_INIT", "0") == "1":
            return False
        if os.path.exists(self.schema_marker_path):
            return True
        try:
            conn = self._get_conn()
            try:
                with conn.cursor() as cur:
                    required_tables = ("alerts", "incident_cases", "devices", "rules")
                    existing = 0
                    for table_name in required_tables:
                        cur.execute("SHOW TABLES LIKE %s", (table_name,))
                        if cur.fetchone():
                            existing += 1
                    if existing == len(required_tables):
                        with open(self.schema_marker_path, "w", encoding="utf-8") as marker:
                            marker.write(_now().strftime("%Y-%m-%d %H:%M:%S"))
                        return True
            finally:
                try:
                    conn.close()
                except Exception:
                    pass
        except Exception:
            return False
        return False

    def _init_db(self):
        conn = None
        try:
            conn = self._get_conn(include_db=False)
            with conn.cursor() as cur:
                cur.execute(
                    f"CREATE DATABASE IF NOT EXISTS {self.db_name} "
                    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
                )
            conn.commit()
            try:
                conn.close()
            except Exception:
                pass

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
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE alerts
                    ADD COLUMN source_device_code VARCHAR(64) DEFAULT 'CAM-01'
                    AFTER description
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE alerts
                    ADD COLUMN severity VARCHAR(32) DEFAULT 'medium'
                    AFTER source_device_code
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE alerts
                    ADD COLUMN zone_name VARCHAR(128) DEFAULT 'Main Workshop'
                    AFTER severity
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE alerts
                    ADD COLUMN rule_name VARCHAR(128) DEFAULT ''
                    AFTER zone_name
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE alerts
                    ADD COLUMN track_id VARCHAR(64) DEFAULT ''
                    AFTER rule_name
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE alerts
                    ADD COLUMN detection_confidence FLOAT NOT NULL DEFAULT 0
                    AFTER track_id
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE alerts
                    ADD COLUMN review_status VARCHAR(32) NOT NULL DEFAULT 'pending_review'
                    AFTER detection_confidence
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE alerts
                    ADD COLUMN review_note TEXT
                    AFTER review_status
                    """,
                )

                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS devices (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        device_code VARCHAR(64) NOT NULL UNIQUE,
                        name VARCHAR(128) NOT NULL,
                        source VARCHAR(255) NOT NULL DEFAULT '0',
                        location VARCHAR(128) DEFAULT '',
                        zone_name VARCHAR(128) DEFAULT '',
                        device_group VARCHAR(64) DEFAULT 'production',
                        status VARCHAR(32) NOT NULL DEFAULT 'online',
                        enabled TINYINT(1) NOT NULL DEFAULT 1,
                        risk_score INT NOT NULL DEFAULT 20,
                        notes TEXT,
                        last_heartbeat DATETIME NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS emergency_resources (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        resource_code VARCHAR(64) NOT NULL UNIQUE,
                        name VARCHAR(128) NOT NULL,
                        resource_type VARCHAR(64) NOT NULL DEFAULT 'team',
                        zone_name VARCHAR(128) DEFAULT '',
                        status VARCHAR(32) NOT NULL DEFAULT 'available',
                        skill_tags VARCHAR(255) DEFAULT '',
                        capacity_score INT NOT NULL DEFAULT 60,
                        owner_name VARCHAR(128) DEFAULT '',
                        contact_info VARCHAR(128) DEFAULT '',
                        notes TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS zone_responsibility_profiles (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        zone_name VARCHAR(128) NOT NULL UNIQUE,
                        team_name VARCHAR(128) DEFAULT '',
                        owner_name VARCHAR(128) DEFAULT '',
                        deputy_owner VARCHAR(128) DEFAULT '',
                        owner_phone VARCHAR(64) DEFAULT '',
                        owner_wecom_userid VARCHAR(128) DEFAULT '',
                        escalation_contact VARCHAR(128) DEFAULT '',
                        notify_enabled TINYINT(1) NOT NULL DEFAULT 1,
                        urgent_notify_enabled TINYINT(1) NOT NULL DEFAULT 1,
                        notes TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS rules (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        rule_code VARCHAR(64) NOT NULL UNIQUE,
                        name VARCHAR(128) NOT NULL,
                        category VARCHAR(64) NOT NULL DEFAULT 'ppe',
                        severity VARCHAR(32) NOT NULL DEFAULT 'medium',
                        condition_summary VARCHAR(255) NOT NULL,
                        camera_scope VARCHAR(128) NOT NULL DEFAULT 'all',
                        zone_name VARCHAR(128) DEFAULT '',
                        dwell_seconds INT NOT NULL DEFAULT 0,
                        priority INT NOT NULL DEFAULT 50,
                        enabled TINYINT(1) NOT NULL DEFAULT 1,
                        hit_count INT NOT NULL DEFAULT 0,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS incident_cases (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        alert_id INT NULL,
                        incident_code VARCHAR(64) NOT NULL UNIQUE,
                        title VARCHAR(255) NOT NULL,
                        violation_type VARCHAR(64) NOT NULL DEFAULT 'unknown',
                        severity VARCHAR(32) NOT NULL DEFAULT 'medium',
                        status VARCHAR(32) NOT NULL DEFAULT 'new',
                        source_device_code VARCHAR(64) DEFAULT 'CAM-01',
                        zone_name VARCHAR(128) DEFAULT 'Main Workshop',
                        rule_name VARCHAR(128) DEFAULT '',
                        owner_name VARCHAR(128) DEFAULT '',
                        description TEXT,
                        action_notes TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        acknowledged_at DATETIME NULL,
                        resolved_at DATETIME NULL,
                        FOREIGN KEY (alert_id) REFERENCES alerts(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN responsible_team VARCHAR(128) DEFAULT ''
                    AFTER owner_name
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN owner_phone VARCHAR(64) DEFAULT ''
                    AFTER responsible_team
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN owner_wecom_userid VARCHAR(128) DEFAULT ''
                    AFTER owner_phone
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN merged_alert_count INT NOT NULL DEFAULT 1
                    AFTER action_notes
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN escalation_level INT NOT NULL DEFAULT 0
                    AFTER merged_alert_count
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN risk_score INT NOT NULL DEFAULT 0
                    AFTER escalation_level
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN escalation_reason TEXT
                    AFTER risk_score
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN suggested_actions TEXT
                    AFTER escalation_reason
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN suggested_owner VARCHAR(128) DEFAULT ''
                    AFTER suggested_actions
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN agent_summary TEXT
                    AFTER suggested_owner
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN composite_event_type VARCHAR(64) DEFAULT ''
                    AFTER agent_summary
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN linked_types VARCHAR(255) DEFAULT ''
                    AFTER composite_event_type
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN last_seen_at DATETIME NULL
                    AFTER linked_types
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN last_notified_at DATETIME NULL
                    AFTER last_seen_at
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN reminder_count INT NOT NULL DEFAULT 0
                    AFTER last_notified_at
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN detection_confidence FLOAT NOT NULL DEFAULT 0
                    AFTER reminder_count
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN review_status VARCHAR(32) NOT NULL DEFAULT 'pending_review'
                    AFTER detection_confidence
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE incident_cases
                    ADD COLUMN review_note TEXT
                    AFTER review_status
                    """,
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS audit_logs (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        action_type VARCHAR(64) NOT NULL,
                        target_type VARCHAR(64) NOT NULL,
                        target_id VARCHAR(64) NOT NULL,
                        actor_name VARCHAR(128) NOT NULL DEFAULT 'system',
                        detail_text TEXT,
                        created_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS detection_feedback (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        alert_id INT NULL,
                        incident_id INT NULL,
                        violation_type VARCHAR(64) NOT NULL DEFAULT 'unknown',
                        detection_confidence FLOAT NOT NULL DEFAULT 0,
                        reviewer VARCHAR(128) DEFAULT '',
                        feedback_type VARCHAR(32) NOT NULL DEFAULT 'false_positive',
                        note_text TEXT,
                        created_at DATETIME NOT NULL,
                        FOREIGN KEY (alert_id) REFERENCES alerts(id)
                            ON DELETE SET NULL,
                        FOREIGN KEY (incident_id) REFERENCES incident_cases(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS retraining_batches (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        batch_code VARCHAR(64) NOT NULL UNIQUE,
                        batch_type VARCHAR(32) NOT NULL DEFAULT 'false_positive',
                        sample_count INT NOT NULL DEFAULT 0,
                        violation_distribution_json LONGTEXT,
                        sample_ids_json LONGTEXT,
                        note_text TEXT,
                        status VARCHAR(32) NOT NULL DEFAULT 'prepared',
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS training_plan_drafts (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        plan_code VARCHAR(64) NOT NULL UNIQUE,
                        source_batch_id INT NULL,
                        title VARCHAR(255) NOT NULL,
                        status VARCHAR(32) NOT NULL DEFAULT 'draft',
                        objective_text TEXT,
                        stages_json LONGTEXT,
                        metrics_json LONGTEXT,
                        note_text TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        FOREIGN KEY (source_batch_id) REFERENCES retraining_batches(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS sample_collection_tasks (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        task_code VARCHAR(64) NOT NULL UNIQUE,
                        source_plan_id INT NULL,
                        violation_type VARCHAR(64) NOT NULL DEFAULT 'unknown',
                        zone_name VARCHAR(128) DEFAULT '',
                        scene_focus VARCHAR(255) DEFAULT '',
                        target_samples INT NOT NULL DEFAULT 0,
                        collected_samples INT NOT NULL DEFAULT 0,
                        status VARCHAR(32) NOT NULL DEFAULT 'open',
                        priority VARCHAR(32) NOT NULL DEFAULT 'medium',
                        assignee VARCHAR(128) DEFAULT '',
                        checklist_text TEXT,
                        note_text TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        FOREIGN KEY (source_plan_id) REFERENCES training_plan_drafts(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS experiment_records (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        experiment_code VARCHAR(64) NOT NULL UNIQUE,
                        name VARCHAR(255) NOT NULL,
                        baseline_model VARCHAR(128) DEFAULT '',
                        candidate_model VARCHAR(128) DEFAULT '',
                        source_plan_id INT NULL,
                        dataset_scope VARCHAR(255) DEFAULT '',
                        metrics_json LONGTEXT,
                        conclusion_text TEXT,
                        status VARCHAR(32) NOT NULL DEFAULT 'draft',
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        FOREIGN KEY (source_plan_id) REFERENCES training_plan_drafts(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE experiment_records
                    ADD COLUMN source_plan_id INT NULL
                    AFTER candidate_model
                    """,
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS model_versions (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        version_code VARCHAR(64) NOT NULL UNIQUE,
                        model_key VARCHAR(64) NOT NULL UNIQUE,
                        name VARCHAR(255) NOT NULL,
                        model_path VARCHAR(255) DEFAULT '',
                        backbone_tag VARCHAR(128) DEFAULT '',
                        status VARCHAR(32) NOT NULL DEFAULT 'candidate',
                        metric_map50 FLOAT NOT NULL DEFAULT 0,
                        metric_precision FLOAT NOT NULL DEFAULT 0,
                        metric_recall FLOAT NOT NULL DEFAULT 0,
                        note_text TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS data_quality_checks (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        check_code VARCHAR(64) NOT NULL UNIQUE,
                        source_plan_id INT NULL,
                        scope_name VARCHAR(255) DEFAULT '',
                        status VARCHAR(32) NOT NULL DEFAULT 'draft',
                        total_samples INT NOT NULL DEFAULT 0,
                        labeled_samples INT NOT NULL DEFAULT 0,
                        hard_negative_samples INT NOT NULL DEFAULT 0,
                        coverage_score FLOAT NOT NULL DEFAULT 0,
                        checklist_json LONGTEXT,
                        summary_text TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        FOREIGN KEY (source_plan_id) REFERENCES training_plan_drafts(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS model_release_reviews (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        review_code VARCHAR(64) NOT NULL UNIQUE,
                        model_version_id INT NOT NULL,
                        experiment_record_id INT NULL,
                        data_quality_check_id INT NULL,
                        reviewer VARCHAR(128) DEFAULT '',
                        decision VARCHAR(32) NOT NULL DEFAULT 'pending',
                        checklist_json LONGTEXT,
                        summary_text TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        decided_at DATETIME NULL,
                        FOREIGN KEY (model_version_id) REFERENCES model_versions(id)
                            ON DELETE CASCADE,
                        FOREIGN KEY (experiment_record_id) REFERENCES experiment_records(id)
                            ON DELETE SET NULL,
                        FOREIGN KEY (data_quality_check_id) REFERENCES data_quality_checks(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE model_release_reviews
                    ADD COLUMN data_quality_check_id INT NULL
                    AFTER experiment_record_id
                    """,
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS model_rollout_events (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        rollout_code VARCHAR(64) NOT NULL UNIQUE,
                        model_version_id INT NULL,
                        previous_model_key VARCHAR(64) DEFAULT '',
                        target_model_key VARCHAR(64) NOT NULL,
                        rollout_type VARCHAR(32) NOT NULL DEFAULT 'full',
                        traffic_ratio INT NOT NULL DEFAULT 100,
                        status VARCHAR(32) NOT NULL DEFAULT 'scheduled',
                        operator_name VARCHAR(128) DEFAULT '',
                        note_text TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        executed_at DATETIME NULL,
                        FOREIGN KEY (model_version_id) REFERENCES model_versions(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS data_quality_checks (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        check_code VARCHAR(64) NOT NULL UNIQUE,
                        source_plan_id INT NULL,
                        scope_name VARCHAR(255) DEFAULT '',
                        status VARCHAR(32) NOT NULL DEFAULT 'draft',
                        total_samples INT NOT NULL DEFAULT 0,
                        labeled_samples INT NOT NULL DEFAULT 0,
                        hard_negative_samples INT NOT NULL DEFAULT 0,
                        coverage_score FLOAT NOT NULL DEFAULT 0,
                        checklist_json LONGTEXT,
                        summary_text TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        FOREIGN KEY (source_plan_id) REFERENCES training_plan_drafts(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS patrol_tasks (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        task_code VARCHAR(64) NOT NULL UNIQUE,
                        task_type VARCHAR(64) NOT NULL DEFAULT 'zone_patrol',
                        title VARCHAR(255) NOT NULL,
                        status VARCHAR(32) NOT NULL DEFAULT 'open',
                        priority VARCHAR(32) NOT NULL DEFAULT 'medium',
                        zone_name VARCHAR(128) DEFAULT '',
                        source_device_code VARCHAR(64) DEFAULT '',
                        related_incident_id INT NULL,
                        assignee VARCHAR(128) DEFAULT '',
                        checklist_text TEXT,
                        result_notes TEXT,
                        due_at DATETIME NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        completed_at DATETIME NULL,
                        FOREIGN KEY (related_incident_id) REFERENCES incident_cases(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS trajectory_records (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        alert_id INT NULL,
                        incident_id INT NULL,
                        track_id VARCHAR(64) DEFAULT '',
                        violation_type VARCHAR(64) NOT NULL DEFAULT 'unknown',
                        zone_name VARCHAR(128) DEFAULT '',
                        source_device_code VARCHAR(64) DEFAULT '',
                        dwell_seconds FLOAT NOT NULL DEFAULT 0,
                        path_points_json LONGTEXT,
                        start_time DATETIME NULL,
                        end_time DATETIME NULL,
                        created_at DATETIME NOT NULL,
                        FOREIGN KEY (alert_id) REFERENCES alerts(id)
                            ON DELETE SET NULL,
                        FOREIGN KEY (incident_id) REFERENCES incident_cases(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE trajectory_records
                    ADD COLUMN path_length FLOAT NOT NULL DEFAULT 0
                    AFTER dwell_seconds
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE trajectory_records
                    ADD COLUMN displacement FLOAT NOT NULL DEFAULT 0
                    AFTER path_length
                    """,
                )
                self._exec_quiet(
                    cur,
                    """
                    ALTER TABLE trajectory_records
                    ADD COLUMN behavior_tags VARCHAR(255) DEFAULT ''
                    AFTER displacement
                    """,
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS emergency_plan_templates (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        event_key VARCHAR(64) NOT NULL UNIQUE,
                        name VARCHAR(128) NOT NULL,
                        severity VARCHAR(32) NOT NULL DEFAULT 'medium',
                        stages_json LONGTEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS emergency_plan_runs (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        incident_id INT NOT NULL,
                        template_id INT NULL,
                        event_key VARCHAR(64) NOT NULL,
                        title VARCHAR(255) NOT NULL,
                        status VARCHAR(32) NOT NULL DEFAULT 'active',
                        current_stage_index INT NOT NULL DEFAULT 0,
                        stages_json LONGTEXT,
                        ack_required TINYINT(1) NOT NULL DEFAULT 1,
                        latest_ack_by VARCHAR(128) DEFAULT '',
                        latest_ack_note TEXT,
                        completed_at DATETIME NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        FOREIGN KEY (incident_id) REFERENCES incident_cases(id)
                            ON DELETE CASCADE,
                        FOREIGN KEY (template_id) REFERENCES emergency_plan_templates(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS training_cards (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        incident_id INT NOT NULL,
                        card_code VARCHAR(64) NOT NULL UNIQUE,
                        title VARCHAR(255) NOT NULL,
                        audience_role VARCHAR(128) DEFAULT '',
                        status VARCHAR(32) NOT NULL DEFAULT 'open',
                        summary_text TEXT,
                        key_points_json LONGTEXT,
                        quiz_json LONGTEXT,
                        followup_action TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        completed_at DATETIME NULL,
                        FOREIGN KEY (incident_id) REFERENCES incident_cases(id)
                            ON DELETE CASCADE
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS corrective_actions (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        incident_id INT NOT NULL,
                        action_code VARCHAR(64) NOT NULL UNIQUE,
                        title VARCHAR(255) NOT NULL,
                        status VARCHAR(32) NOT NULL DEFAULT 'open',
                        priority VARCHAR(32) NOT NULL DEFAULT 'medium',
                        assignee VARCHAR(128) DEFAULT '',
                        root_cause VARCHAR(255) DEFAULT '',
                        measures_text TEXT,
                        verification_note TEXT,
                        due_at DATETIME NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        completed_at DATETIME NULL,
                        FOREIGN KEY (incident_id) REFERENCES incident_cases(id)
                            ON DELETE CASCADE
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS verification_reviews (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        incident_id INT NOT NULL,
                        corrective_action_id INT NULL,
                        review_code VARCHAR(64) NOT NULL UNIQUE,
                        reviewer VARCHAR(128) DEFAULT '',
                        result VARCHAR(32) NOT NULL DEFAULT 'pending',
                        score INT NOT NULL DEFAULT 0,
                        evidence_note TEXT,
                        next_action TEXT,
                        reviewed_at DATETIME NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        FOREIGN KEY (incident_id) REFERENCES incident_cases(id)
                            ON DELETE CASCADE,
                        FOREIGN KEY (corrective_action_id) REFERENCES corrective_actions(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS accountability_escalations (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        escalation_code VARCHAR(64) NOT NULL UNIQUE,
                        escalation_type VARCHAR(64) NOT NULL,
                        related_incident_id INT NULL,
                        related_action_id INT NULL,
                        related_review_id INT NULL,
                        team_name VARCHAR(128) DEFAULT '',
                        owner_name VARCHAR(128) DEFAULT '',
                        severity VARCHAR(32) NOT NULL DEFAULT 'medium',
                        status VARCHAR(32) NOT NULL DEFAULT 'open',
                        reason_text TEXT,
                        action_required TEXT,
                        due_at DATETIME NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        closed_at DATETIME NULL,
                        FOREIGN KEY (related_incident_id) REFERENCES incident_cases(id)
                            ON DELETE SET NULL,
                        FOREIGN KEY (related_action_id) REFERENCES corrective_actions(id)
                            ON DELETE SET NULL,
                        FOREIGN KEY (related_review_id) REFERENCES verification_reviews(id)
                            ON DELETE SET NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS team_score_snapshots (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        team_name VARCHAR(128) NOT NULL,
                        score INT NOT NULL DEFAULT 0,
                        level VARCHAR(32) NOT NULL DEFAULT 'watch',
                        incidents_7d INT NOT NULL DEFAULT 0,
                        critical_7d INT NOT NULL DEFAULT 0,
                        closure_rate FLOAT NOT NULL DEFAULT 0,
                        overdue_total INT NOT NULL DEFAULT 0,
                        avg_response_minutes FLOAT NOT NULL DEFAULT 0,
                        snapshot_date DATE NOT NULL,
                        created_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS cross_camera_clusters (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        cluster_code VARCHAR(64) NOT NULL UNIQUE,
                        cluster_key VARCHAR(255) NOT NULL UNIQUE,
                        zone_name VARCHAR(128) DEFAULT '',
                        severity VARCHAR(32) NOT NULL DEFAULT 'medium',
                        status VARCHAR(32) NOT NULL DEFAULT 'open',
                        incident_count INT NOT NULL DEFAULT 0,
                        device_count INT NOT NULL DEFAULT 0,
                        devices_json LONGTEXT,
                        incident_ids_json LONGTEXT,
                        reason_text TEXT,
                        bucket_started_at DATETIME NOT NULL,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dispatch_recommendations (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        recommendation_code VARCHAR(64) NOT NULL UNIQUE,
                        incident_id INT NOT NULL,
                        primary_resource_id INT NULL,
                        backup_resource_id INT NULL,
                        priority VARCHAR(32) NOT NULL DEFAULT 'medium',
                        dispatch_score FLOAT NOT NULL DEFAULT 0,
                        status VARCHAR(32) NOT NULL DEFAULT 'open',
                        rationale_text TEXT,
                        created_at DATETIME NOT NULL,
                        updated_at DATETIME NOT NULL,
                        FOREIGN KEY (incident_id) REFERENCES incident_cases(id)
                            ON DELETE CASCADE,
                        FOREIGN KEY (primary_resource_id) REFERENCES emergency_resources(id)
                            ON DELETE SET NULL,
                        FOREIGN KEY (backup_resource_id) REFERENCES emergency_resources(id)
                            ON DELETE SET NULL
                    )
                    """
                )
        except Exception as exc:
            print(f"[DB] Init warning: {exc}")
        finally:
            if conn is not None:
                try:
                    conn.commit()
                except Exception:
                    pass
                try:
                    conn.close()
                except Exception:
                    pass

        if os.getenv("ENABLE_STARTUP_SEED", "0") == "1":
            self._seed_platform_data()
            self._seed_emergency_templates()
        if os.getenv("ENABLE_STARTUP_INCIDENT_SYNC", "0") == "1":
            self._sync_incidents_from_alerts()
        try:
            with open(self.schema_marker_path, "w", encoding="utf-8") as marker:
                marker.write(_now().strftime("%Y-%m-%d %H:%M:%S"))
        except Exception:
            pass
        print(f"[DB] Connected to MySQL: {self.db_name}")

    def _seed_platform_data(self):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS total FROM devices")
                device_total = int((cur.fetchone() or {}).get("total") or 0)
                cur.execute("SELECT COUNT(*) AS total FROM emergency_resources")
                resource_total = int((cur.fetchone() or {}).get("total") or 0)
                cur.execute("SELECT COUNT(*) AS total FROM rules")
                rule_total = int((cur.fetchone() or {}).get("total") or 0)
                cur.execute("SELECT COUNT(*) AS total FROM zone_responsibility_profiles")
                zone_profile_total = int((cur.fetchone() or {}).get("total") or 0)

                now = _now()
                if device_total == 0:
                    print("[DB] Skip demo device seeding; waiting for real video sources")

                if resource_total == 0:
                    resources = [
                        ("TEAM-01", "Rapid Response Team A", "team", "Fire Zone", "available", "fire,smoke,evacuation", 92, "Shift Lead A", "ext-301", "Primary hot-work emergency team"),
                        ("TEAM-02", "PPE Patrol Team", "team", "Helmet Zone", "available", "ppe,inspection,training", 78, "Shift Lead B", "ext-302", "Focused on PPE compliance and patrol"),
                        ("TEAM-03", "Maintenance Support", "team", "Smoke Zone", "busy", "device,network,repair", 74, "Maintenance Chief", "ext-401", "Handles device recovery and environment checks"),
                        ("KIT-01", "Fire Equipment Kit", "equipment", "Fire Zone", "available", "fire,extinguisher,isolation", 88, "Safety Store", "store-01", "Portable emergency equipment set"),
                    ]
                    cur.executemany(
                        """
                        INSERT INTO emergency_resources (
                            resource_code, name, resource_type, zone_name, status, skill_tags, capacity_score,
                            owner_name, contact_info, notes, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        [
                            (
                                code,
                                name,
                                resource_type,
                                zone_name,
                                status,
                                skill_tags,
                                capacity,
                                owner_name,
                                contact_info,
                                notes,
                                now,
                                now,
                            )
                            for code, name, resource_type, zone_name, status, skill_tags, capacity, owner_name, contact_info, notes in resources
                        ],
                    )

                if rule_total == 0:
                    rules = [
                        ("RULE-001", "Helmet Compliance", "ppe", "high", "No helmet inside helmet zone for 3s", "CAM-01,CAM-03", "Helmet Zone", 3, 95, 1, 18),
                        ("RULE-002", "Vest Compliance", "ppe", "medium", "No vest detected near production line", "CAM-01", "Assembly Area", 2, 80, 1, 11),
                        ("RULE-003", "Fire Hotspot", "fire", "critical", "Open flame detected in welding area", "CAM-02", "Fire Zone", 1, 100, 1, 6),
                        ("RULE-004", "Smoke Leakage", "smoke", "high", "Smoke plume detected in storage area", "CAM-04", "Smoke Zone", 2, 88, 0, 4),
                    ]
                    cur.executemany(
                        """
                        INSERT INTO rules (
                            rule_code, name, category, severity, condition_summary,
                            camera_scope, zone_name, dwell_seconds, priority, enabled,
                            hit_count, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        [
                            (
                                rule_code,
                                name,
                                category,
                                severity,
                                summary,
                                scope,
                                zone_name,
                                dwell_seconds,
                                priority,
                                enabled,
                                hit_count,
                                now,
                                now,
                            )
                            for (
                                rule_code,
                                name,
                                category,
                                severity,
                                summary,
                                scope,
                                zone_name,
                                dwell_seconds,
                                priority,
                                enabled,
                                hit_count,
                            ) in rules
                        ],
                    )

                if zone_profile_total == 0:
                    zone_profiles = [
                        ("Helmet Zone", "PPE 一班", "张强", "李敏", "13800001001", "ppe_lead_a", "安全主管王工", 1, 1, "负责安全帽与劳保规范整改"),
                        ("Assembly Area", "装配二班", "赵磊", "陈晨", "13800001002", "assembly_lead_b", "生产主管刘工", 1, 1, "负责工服与装配区域作业规范"),
                        ("Fire Zone", "热作业应急组", "周伟", "高婷", "13800001003", "fire_shift_lead", "厂级应急指挥", 1, 1, "火灾、烟火和焊接作业第一责任组"),
                        ("Smoke Zone", "仓储巡检组", "吴杰", "何芳", "13800001004", "warehouse_patrol", "值班经理陈工", 1, 1, "负责烟雾、通风与仓储环境异常"),
                        ("Restricted Zone", "重点区域值守组", "孙航", "唐颖", "13800001005", "restricted_guard", "安保主管李工", 1, 1, "负责重点区域闯入和异常停留"),
                    ]
                    cur.executemany(
                        """
                        INSERT INTO zone_responsibility_profiles (
                            zone_name, team_name, owner_name, deputy_owner, owner_phone,
                            owner_wecom_userid, escalation_contact, notify_enabled, urgent_notify_enabled,
                            notes, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        [
                            (
                                zone_name,
                                team_name,
                                owner_name,
                                deputy_owner,
                                owner_phone,
                                owner_wecom_userid,
                                escalation_contact,
                                notify_enabled,
                                urgent_notify_enabled,
                                notes,
                                now,
                                now,
                            )
                            for (
                                zone_name,
                                team_name,
                                owner_name,
                                deputy_owner,
                                owner_phone,
                                owner_wecom_userid,
                                escalation_contact,
                                notify_enabled,
                                urgent_notify_enabled,
                                notes,
                            ) in zone_profiles
                        ],
                    )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] Seed platform data failed: {exc}")

    def purge_demo_devices(self):
        demo_devices = [
            ("CAM-01", "Assembly Line A", "0", "Primary live camera"),
            ("CAM-02", "Welding Bay", "rtsp://demo/cam02", "High temperature workstation"),
            ("CAM-03", "Material Gate", "rtsp://demo/cam03", "Entry validation camera"),
            ("CAM-04", "Warehouse Corner", "rtsp://demo/cam04", "Pending maintenance"),
        ]
        try:
            conn = self._get_conn()
            removed = 0
            with conn.cursor() as cur:
                for device_code, name, source, notes in demo_devices:
                    cur.execute(
                        """
                        DELETE FROM devices
                        WHERE device_code = %s
                          AND name = %s
                          AND source = %s
                          AND notes = %s
                        """,
                        (device_code, name, source, notes),
                    )
                    removed += int(cur.rowcount or 0)
            conn.commit()
            conn.close()
            if removed:
                print(f"[DB] Purged {removed} seeded demo devices")
            return removed
        except Exception as exc:
            print(f"[DB] purge_demo_devices failed: {exc}")
            return 0

    def _seed_emergency_templates(self):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS total FROM emergency_plan_templates")
                total = int((cur.fetchone() or {}).get("total") or 0)
                if total > 0:
                    conn.close()
                    return
                now = _now()
                templates = [
                    (
                        "fire_smoke_composite",
                        "Fire and Smoke Emergency Plan",
                        "critical",
                        """[
                            {"name":"现场停工与隔离","checklist":["停止相关作业","隔离危险区域","疏散周边人员"]},
                            {"name":"火情确认与初期处置","checklist":["确认火源与烟源位置","启动消防器材初期处置","记录现场状态"]},
                            {"name":"主管升级与回执","checklist":["通知值班主管","上报安全负责人","形成处置回执"]}
                        ]""",
                    ),
                    (
                        "fire",
                        "Fire Incident Plan",
                        "critical",
                        """[
                            {"name":"初期火情确认","checklist":["确认火点","评估是否可控","暂停周边作业"]},
                            {"name":"应急响应","checklist":["启动灭火流程","通知主管","保留视频证据"]},
                            {"name":"复盘关闭","checklist":["确认现场安全","登记原因","形成闭环记录"]}
                        ]""",
                    ),
                    (
                        "smoke",
                        "Smoke Incident Plan",
                        "high",
                        """[
                            {"name":"烟源核查","checklist":["核查烟源位置","确认是否伴随明火","检查通风状态"]},
                            {"name":"现场处置","checklist":["通知现场负责人","控制风险源","记录图片与视频"]},
                            {"name":"整改验证","checklist":["复查区域空气状态","确认风险解除","归档整改"]}
                        ]""",
                    ),
                    (
                        "ppe_compound",
                        "Compound PPE Violation Plan",
                        "high",
                        """[
                            {"name":"现场纠偏","checklist":["要求立即规范穿戴","核实责任班组","记录违规信息"]},
                            {"name":"班组复核","checklist":["复查区域劳保执行情况","抽查同组人员","补充培训"]},
                            {"name":"整改跟踪","checklist":["登记整改结果","确认重复风险是否消除","更新考核记录"]}
                        ]""",
                    ),
                    (
                        "no_helmet",
                        "Helmet Violation Plan",
                        "high",
                        """[
                            {"name":"立即纠偏","checklist":["要求佩戴安全帽","确认作业人员身份","记录时间地点"]},
                            {"name":"现场复核","checklist":["检查同区域其他人员","复核区域准入管理","确认是否重复发生"]},
                            {"name":"闭环归档","checklist":["更新整改结果","留存抓拍证据","归档事件"]}
                        ]""",
                    ),
                    (
                        "no_vest",
                        "Vest Violation Plan",
                        "medium",
                        """[
                            {"name":"现场提醒","checklist":["要求规范着装","记录违规原因","确认作业类型"]},
                            {"name":"区域巡查","checklist":["检查同区域劳保执行","补充宣导","确认无连续违规"]},
                            {"name":"结果登记","checklist":["登记整改情况","归档处理结果","保留现场证据"]}
                        ]""",
                    ),
                ]
                cur.executemany(
                    """
                    INSERT INTO emergency_plan_templates (
                        event_key, name, severity, stages_json, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    [(event_key, name, severity, stages_json, now, now) for event_key, name, severity, stages_json in templates],
                )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] Seed emergency templates failed: {exc}")

    def _violation_label(self, violation_type: str) -> str:
        mapping = {
            "no_helmet": "No helmet",
            "no_vest": "No work vest",
            "fire": "Open flame",
            "smoke": "Smoke detected",
            "loitering": "Loitering in risk zone",
            "wandering": "Repeated wandering in risk zone",
            "deep_entry": "Deep entry into risk zone",
            "unknown": "Unknown alert",
        }
        return mapping.get(violation_type, violation_type or "Unknown alert")

    def _severity_for_violation(self, violation_type: str) -> str:
        mapping = {
            "no_helmet": "high",
            "no_vest": "medium",
            "fire": "critical",
            "smoke": "high",
            "loitering": "medium",
            "wandering": "high",
            "deep_entry": "high",
        }
        return mapping.get(violation_type, "medium")

    def _rule_name_for_violation(self, violation_type: str) -> str:
        mapping = {
            "no_helmet": "Helmet Compliance",
            "no_vest": "Vest Compliance",
            "fire": "Fire Hotspot",
            "smoke": "Smoke Leakage",
            "loitering": "Risk Zone Loitering",
            "wandering": "Risk Zone Wandering",
            "deep_entry": "Deep Zone Entry",
        }
        return mapping.get(violation_type, "General Safety Rule")

    def _zone_for_violation(self, violation_type: str) -> str:
        mapping = {
            "no_helmet": "Helmet Zone",
            "no_vest": "Assembly Area",
            "fire": "Fire Zone",
            "smoke": "Smoke Zone",
            "loitering": "Restricted Zone",
            "wandering": "Restricted Zone",
            "deep_entry": "Restricted Zone",
        }
        return mapping.get(violation_type, "Main Workshop")

    def _review_status_for_detection(self, violation_type: str, detection_confidence: float) -> str:
        confidence = max(0.0, min(float(detection_confidence or 0.0), 1.0))
        if violation_type in {"fire", "smoke"}:
            return "auto_approved" if confidence >= 0.72 else "pending_review"
        if confidence >= AUTO_APPROVE_CONFIDENCE:
            return "auto_approved"
        if confidence >= REVIEW_REQUIRED_CONFIDENCE:
            return "pending_review"
        return "pending_review"

    def _is_review_approved(self, review_status: str) -> bool:
        return str(review_status or "").strip().lower() in {"approved", "auto_approved"}

    def _severity_rank(self, severity: str) -> int:
        mapping = {"low": 1, "medium": 2, "high": 3, "critical": 4}
        return mapping.get((severity or "medium").strip().lower(), 2)

    def _max_severity(self, left: str, right: str) -> str:
        return left if self._severity_rank(left) >= self._severity_rank(right) else right

    def _composite_rule_for_types(self, linked_types: list[str]) -> dict:
        type_set = {item for item in linked_types if item}
        if {"fire", "smoke"}.issubset(type_set):
            return {
                "rule_name": "Fire and Smoke Composite",
                "severity": "critical",
                "composite_event_type": "fire_smoke_composite",
                "title": "Fire and smoke composite incident",
                "reason": "Open flame and smoke were both detected in the same zone within a short time window.",
            }
        if {"no_helmet", "no_vest"}.issubset(type_set):
            return {
                "rule_name": "PPE Compound Violation",
                "severity": "high",
                "composite_event_type": "ppe_compound",
                "title": "Compound PPE violation incident",
                "reason": "Multiple PPE violations were detected for the same zone in a short time window.",
            }
        return {
            "rule_name": "",
            "severity": "",
            "composite_event_type": "",
            "title": "",
            "reason": "",
        }

    def _parse_linked_types(self, raw_value: str | None) -> list[str]:
        if not raw_value:
            return []
        return [item.strip() for item in str(raw_value).split(",") if item.strip()]

    def _normalize_zone_responsibility_row(self, row: dict | None) -> dict:
        payload = row or {}
        return {
            "zone_name": payload.get("zone_name") or "Main Workshop",
            "team_name": payload.get("team_name") or "",
            "owner_name": payload.get("owner_name") or "",
            "deputy_owner": payload.get("deputy_owner") or "",
            "owner_phone": payload.get("owner_phone") or "",
            "owner_wecom_userid": payload.get("owner_wecom_userid") or "",
            "escalation_contact": payload.get("escalation_contact") or "",
            "notify_enabled": bool(int(payload.get("notify_enabled") or 0)) if isinstance(payload.get("notify_enabled"), (int, bool)) else str(payload.get("notify_enabled") or "1").lower() in {"1", "true", "yes", "on"},
            "urgent_notify_enabled": bool(int(payload.get("urgent_notify_enabled") or 0)) if isinstance(payload.get("urgent_notify_enabled"), (int, bool)) else str(payload.get("urgent_notify_enabled") or "1").lower() in {"1", "true", "yes", "on"},
            "notes": payload.get("notes") or "",
            "created_at": self._normalize_dt(payload.get("created_at")),
            "updated_at": self._normalize_dt(payload.get("updated_at")),
        }

    def _get_zone_responsibility_profile_from_cursor(self, cur, zone_name: str) -> dict:
        cur.execute(
            """
            SELECT *
            FROM zone_responsibility_profiles
            WHERE zone_name = %s
            LIMIT 1
            """,
            (zone_name or "Main Workshop",),
        )
        return self._normalize_zone_responsibility_row(cur.fetchone() or {"zone_name": zone_name or "Main Workshop"})

    def get_zone_responsibility_profiles(self):
        rows = []
        try:
            self._ensure_zone_responsibility_schema()
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT *
                    FROM zone_responsibility_profiles
                    ORDER BY zone_name ASC
                    """
                )
                profile_rows = cur.fetchall() or []
                rows_by_zone = {
                    (row.get("zone_name") or "Main Workshop"): self._normalize_zone_responsibility_row(row)
                    for row in profile_rows
                }
                zone_names = set(rows_by_zone.keys())
                for sql in (
                    "SELECT DISTINCT zone_name FROM devices WHERE zone_name <> ''",
                    "SELECT DISTINCT zone_name FROM rules WHERE zone_name <> ''",
                    "SELECT DISTINCT zone_name FROM incident_cases WHERE zone_name <> ''",
                    "SELECT DISTINCT zone_name FROM alerts WHERE zone_name <> ''",
                ):
                    cur.execute(sql)
                    for row in cur.fetchall() or []:
                        zone_name = row.get("zone_name") or ""
                        if zone_name:
                            zone_names.add(zone_name)
            conn.close()
            rows = [
                rows_by_zone.get(zone_name, self._normalize_zone_responsibility_row({"zone_name": zone_name}))
                for zone_name in sorted(zone_names)
            ]
        except Exception as exc:
            print(f"[DB] get_zone_responsibility_profiles failed: {exc}")
        return [self._normalize_zone_responsibility_row(row) for row in rows]

    def upsert_zone_responsibility_profile(self, payload: dict):
        zone_name = str(payload.get("zone_name") or "").strip()
        if not zone_name:
            raise ValueError("zone_name is required")
        self._ensure_zone_responsibility_schema()
        now = _now()
        normalized = {
            "zone_name": zone_name,
            "team_name": str(payload.get("team_name") or "").strip(),
            "owner_name": str(payload.get("owner_name") or "").strip(),
            "deputy_owner": str(payload.get("deputy_owner") or "").strip(),
            "owner_phone": str(payload.get("owner_phone") or "").strip(),
            "owner_wecom_userid": str(payload.get("owner_wecom_userid") or "").strip(),
            "escalation_contact": str(payload.get("escalation_contact") or "").strip(),
            "notify_enabled": 1 if bool(payload.get("notify_enabled", True)) else 0,
            "urgent_notify_enabled": 1 if bool(payload.get("urgent_notify_enabled", True)) else 0,
            "notes": str(payload.get("notes") or "").strip(),
        }
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO zone_responsibility_profiles (
                        zone_name, team_name, owner_name, deputy_owner, owner_phone,
                        owner_wecom_userid, escalation_contact, notify_enabled, urgent_notify_enabled,
                        notes, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                        team_name = VALUES(team_name),
                        owner_name = VALUES(owner_name),
                        deputy_owner = VALUES(deputy_owner),
                        owner_phone = VALUES(owner_phone),
                        owner_wecom_userid = VALUES(owner_wecom_userid),
                        escalation_contact = VALUES(escalation_contact),
                        notify_enabled = VALUES(notify_enabled),
                        urgent_notify_enabled = VALUES(urgent_notify_enabled),
                        notes = VALUES(notes),
                        updated_at = VALUES(updated_at)
                    """,
                    (
                        normalized["zone_name"],
                        normalized["team_name"],
                        normalized["owner_name"],
                        normalized["deputy_owner"],
                        normalized["owner_phone"],
                        normalized["owner_wecom_userid"],
                        normalized["escalation_contact"],
                        normalized["notify_enabled"],
                        normalized["urgent_notify_enabled"],
                        normalized["notes"],
                        now,
                        now,
                    ),
                )
            conn.commit()
            conn.close()
            self.add_audit_log("zone_responsibility_upserted", "zone_profile", zone_name, detail_text=json.dumps(normalized, ensure_ascii=False))
            return self._normalize_zone_responsibility_row({**normalized, "created_at": now, "updated_at": now})
        except Exception as exc:
            raise RuntimeError(f"zone responsibility upsert failed: {exc}") from exc

    def _build_incident_suggestions(
        self,
        violation_type: str,
        severity: str,
        zone_name: str,
        source_device_code: str,
        composite_event_type: str = "",
        repeat_count: int = 1,
        escalation_reason: str = "",
        responsibility_profile: dict | None = None,
        use_llm: bool = True,
    ) -> dict:
        owner_map = {
            "critical": "值班主管",
            "high": "区域班组长",
            "medium": "现场安全员",
            "low": "巡检员",
        }
        label = self._violation_label(violation_type)
        profile = self._normalize_zone_responsibility_row(responsibility_profile)
        owner = profile.get("owner_name") or owner_map.get(severity, "现场安全员")
        team_name = profile.get("team_name") or zone_name
        bullet_lines = [
            f"1. 立即核查 {zone_name} 区域现场情况，并确认 {source_device_code} 对应画面。",
            f"2. 通知 {team_name} 责任班组与 {owner} 到场，完成拍照留档、人员确认和首次处置记录。",
            "3. 结合现场作业状态判断是否需要暂停作业、隔离区域或组织复查。",
        ]
        if repeat_count >= 3:
            bullet_lines.append("4. 该事件近期重复出现，建议发起专项整改并复盘班组培训。")
        if composite_event_type == "fire_smoke_composite":
            bullet_lines = [
                "1. 立即通知现场停止相关作业并疏散周边人员。",
                "2. 优先确认火源、烟源位置，启动消防应急处置流程。",
                "3. 通知值班主管和安全负责人到场复核，记录现场证据。",
            ]
            owner = "值班主管"
        elif composite_event_type == "ppe_compound":
            bullet_lines.append("4. 这是组合型劳保违规，建议同步检查安全帽、工服和区域准入执行情况。")

        summary = (
            f"事件类型: {label}；等级: {severity}；区域: {zone_name}；"
            f"责任班组: {team_name or '-'}；责任人: {owner or '-'}；近窗重复次数: {repeat_count}。"
        )
        if escalation_reason:
            summary += f" 升级原因: {escalation_reason}"

        fallback = {
            "suggested_owner": owner,
            "suggested_actions": "\n".join(bullet_lines),
            "agent_summary": summary,
        }
        if not use_llm or not is_llm_available():
            return fallback

        try:
            response = chat_text(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是工业安全处置助手。请输出中文处置建议，包含建议责任角色、"
                            "三到四条可执行步骤，以及一句简短事件摘要。格式固定为："
                            "责任角色:...\n处置步骤:\n1....\n2....\n3....\n事件摘要:..."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"违规类型:{label}\n等级:{severity}\n区域:{zone_name}\n"
                            f"设备:{source_device_code}\n复合事件:{composite_event_type or '无'}\n"
                            f"重复次数:{repeat_count}\n升级原因:{escalation_reason or '无'}"
                        ),
                    },
                ],
                model=os.getenv("INCIDENT_AGENT_MODEL", os.getenv("AGENT_MODEL", "gpt-4o-mini")),
                temperature=0.2,
            )
            owner_line = next((line for line in response.splitlines() if line.startswith("责任角色:")), "")
            summary_line = next((line for line in response.splitlines() if line.startswith("事件摘要:")), "")
            suggested_owner = owner_line.split(":", 1)[1].strip() if ":" in owner_line else owner
            suggested_actions = response.strip()
            agent_summary = summary_line.split(":", 1)[1].strip() if ":" in summary_line else summary
            return {
                "suggested_owner": suggested_owner or owner,
                "suggested_actions": suggested_actions or fallback["suggested_actions"],
                "agent_summary": agent_summary or summary,
            }
        except Exception as exc:
            print(f"[AI] incident suggestion generation failed: {exc}")
            return fallback

    def _compute_risk_score(
        self,
        severity: str,
        repeat_count: int,
        composite_event_type: str = "",
        escalation_level: int = 0,
    ) -> int:
        base = {"low": 20, "medium": 45, "high": 70, "critical": 90}.get(severity, 45)
        score = base + min(max(repeat_count - 1, 0) * 8, 24) + min(escalation_level * 6, 18)
        if composite_event_type == "fire_smoke_composite":
            score += 18
        elif composite_event_type == "ppe_compound":
            score += 10
        return max(0, min(int(score), 100))

    def _incident_event_key(self, violation_type: str, composite_event_type: str = "") -> str:
        return composite_event_type or violation_type or "unknown"

    def _json_loads_list(self, raw: Any) -> list:
        if not raw:
            return []
        if isinstance(raw, list):
            return raw
        try:
            return json.loads(raw)
        except Exception:
            return []

    def _analyze_trajectory_behavior(self, trajectory_points: list[dict] | None, dwell_seconds: float = 0.0) -> dict:
        points = trajectory_points or []
        if len(points) < 2:
            return {
                "path_length": 0.0,
                "displacement": 0.0,
                "behavior_tags": ["stationary"] if points else [],
            }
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
        behavior_tags = []
        if dwell_seconds >= 5:
            behavior_tags.append("loitering")
        if path_length >= 0.35 and displacement <= 0.12:
            behavior_tags.append("wandering")
        if displacement >= 0.25:
            behavior_tags.append("deep_entry")
        if path_length >= 0.6:
            behavior_tags.append("wide_movement")
        if not behavior_tags:
            behavior_tags.append("direct_pass")
        return {
            "path_length": round(path_length, 4),
            "displacement": round(displacement, 4),
            "behavior_tags": behavior_tags,
        }

    def _build_training_card_content(
        self,
        incident: dict,
        trajectory_summary: dict | None = None,
        use_llm: bool = True,
    ) -> dict:
        violation_type = incident.get("violation_type") or "unknown"
        severity = incident.get("severity") or "medium"
        zone_name = incident.get("zone_name") or "Main Workshop"
        label = self._violation_label(violation_type)
        behavior_tags = trajectory_summary.get("behavior_tags", []) if trajectory_summary else []
        audience_role = "班组作业人员" if violation_type in {"no_helmet", "no_vest"} else "区域值守人员"
        fallback = {
            "title": f"{label} 事件复训卡",
            "audience_role": audience_role,
            "summary_text": f"{zone_name} 区域发生 {label} 事件，等级为 {severity}，需要完成针对性复训与整改闭环。",
            "key_points": [
                f"复盘 {label} 的直接原因与管理漏洞。",
                "强调现场作业前检查、区域巡查与责任确认。",
                "将本次事件纳入班组安全例会复训。",
            ],
            "quiz": [
                {"question": f"{label} 事件发生后第一步应做什么？", "answer": "立即纠偏并确认现场风险是否已解除。"},
                {"question": "为什么要形成复训闭环？", "answer": "为了避免同类事件重复发生，并验证整改效果。"},
            ],
            "followup_action": "安排班组复训签到、抽查复盘和一周内复查。",
        }
        if behavior_tags:
            fallback["key_points"].append("结合匿名轨迹分析，重点说明人员停留、徘徊或深度进入高风险区的风险。")
        if not use_llm or not is_llm_available():
            return fallback
        try:
            response = chat_text(
                [
                    {
                        "role": "system",
                        "content": (
                            "你是工业安全培训助手。请围绕给定事故生成一张中文复训卡，"
                            "包括标题、培训对象、摘要、三条关键要点、两道问答题、跟进行动。"
                            "输出 JSON，字段为 title,audience_role,summary_text,key_points,quiz,followup_action。"
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "violation_type": label,
                                "severity": severity,
                                "zone_name": zone_name,
                                "behavior_tags": behavior_tags,
                                "incident_code": incident.get("incident_code"),
                                "description": incident.get("description"),
                            },
                            ensure_ascii=False,
                        ),
                    },
                ],
                model=os.getenv("TRAINING_CARD_MODEL", os.getenv("AGENT_MODEL", "gpt-4o-mini")),
                temperature=0.2,
            )
            start = response.find("{")
            end = response.rfind("}")
            if start >= 0 and end > start:
                data = json.loads(response[start : end + 1])
                return {
                    "title": data.get("title") or fallback["title"],
                    "audience_role": data.get("audience_role") or audience_role,
                    "summary_text": data.get("summary_text") or fallback["summary_text"],
                    "key_points": data.get("key_points") or fallback["key_points"],
                    "quiz": data.get("quiz") or fallback["quiz"],
                    "followup_action": data.get("followup_action") or fallback["followup_action"],
                }
        except Exception as exc:
            print(f"[AI] training card generation failed: {exc}")
            return fallback

    def _build_corrective_action_content(self, incident: dict, use_llm: bool = True) -> dict:
        violation_type = incident.get("violation_type") or "unknown"
        severity = incident.get("severity") or "medium"
        zone_name = incident.get("zone_name") or "Main Workshop"
        merged_alert_count = int(incident.get("merged_alert_count") or 1)
        label = self._violation_label(violation_type)
        fallback = {
            "title": f"{label} corrective action",
            "priority": "critical" if severity == "critical" else ("high" if severity == "high" else "medium"),
            "assignee": incident.get("suggested_owner") or incident.get("owner_name") or "Safety Supervisor",
            "root_cause": f"{zone_name} repeated {label.lower()} risk exposure",
            "measures_text": "\n".join(
                [
                    "1. Verify the现场 condition and keep photo evidence.",
                    "2. Rectify the direct cause and confirm the responsible team.",
                    "3. Re-check the same zone and similar workstations within one shift.",
                    "4. Record the closure result and retain verification evidence.",
                ]
            ),
            "due_hours": 4 if severity == "critical" else (12 if severity == "high" else 24),
        }
        if merged_alert_count >= 3:
            fallback["root_cause"] = f"{zone_name} repeated {label.lower()} with weak on-site control"
            fallback["measures_text"] += "\n5. Launch a focused rectification review for repeat incidents."

        if not use_llm or not is_llm_available():
            return fallback

        try:
            response = chat_text(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are an industrial safety corrective-action planner. "
                            "Return strict JSON with keys title,priority,assignee,root_cause,measures_text,due_hours."
                        ),
                    },
                    {
                        "role": "user",
                        "content": json.dumps(
                            {
                                "incident_code": incident.get("incident_code"),
                                "violation_type": label,
                                "severity": severity,
                                "zone_name": zone_name,
                                "repeat_count": merged_alert_count,
                                "description": incident.get("description"),
                                "escalation_reason": incident.get("escalation_reason"),
                            },
                            ensure_ascii=False,
                        ),
                    },
                ],
                model=os.getenv("CORRECTIVE_ACTION_MODEL", os.getenv("AGENT_MODEL", "gpt-4o-mini")),
                temperature=0.2,
            )
            start = response.find("{")
            end = response.rfind("}")
            if start >= 0 and end > start:
                payload = json.loads(response[start : end + 1])
                return {
                    "title": str(payload.get("title") or fallback["title"]),
                    "priority": str(payload.get("priority") or fallback["priority"]).lower(),
                    "assignee": str(payload.get("assignee") or fallback["assignee"]),
                    "root_cause": str(payload.get("root_cause") or fallback["root_cause"]),
                    "measures_text": str(payload.get("measures_text") or fallback["measures_text"]),
                    "due_hours": int(payload.get("due_hours") or fallback["due_hours"]),
                }
        except Exception as exc:
            print(f"[AI] corrective action generation failed: {exc}")
        return fallback

    def _normalize_dt(self, value: Any):
        if hasattr(value, "strftime"):
            return value.strftime("%Y-%m-%d %H:%M:%S")
        return value

    def add_audit_log(
        self,
        action_type: str,
        target_type: str,
        target_id: str,
        actor_name: str = "system",
        detail_text: str = "",
    ):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO audit_logs (
                        action_type, target_type, target_id, actor_name, detail_text, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (action_type, target_type, str(target_id), actor_name, detail_text, _now()),
                )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] audit log write failed: {exc}")

    def _create_incident_for_alert(
        self,
        cur,
        alert_id: int,
        description: str,
        violation_type: str,
        source_device_code: str = "CAM-01",
        severity: str | None = None,
        zone_name: str | None = None,
        rule_name: str | None = None,
        track_id: str = "",
        detection_confidence: float = 0.0,
        review_status: str = "pending_review",
        alert_created_at: Any = None,
    ):
        severity = severity or self._severity_for_violation(violation_type)
        zone_name = zone_name or self._zone_for_violation(violation_type)
        rule_name = rule_name or self._rule_name_for_violation(violation_type)
        responsibility_profile = self._get_zone_responsibility_profile_from_cursor(cur, zone_name)
        responsibility_owner = responsibility_profile.get("owner_name") or ""
        responsibility_team = responsibility_profile.get("team_name") or ""
        owner_phone = responsibility_profile.get("owner_phone") or ""
        owner_wecom_userid = responsibility_profile.get("owner_wecom_userid") or ""
        cur.execute("SELECT COUNT(*) AS total FROM incident_cases WHERE alert_id = %s", (alert_id,))
        total = int((cur.fetchone() or {}).get("total") or 0)
        if total > 0:
            return None

        now = _now()
        anchor_time = alert_created_at if hasattr(alert_created_at, "strftime") else now
        cur.execute(
            """
            SELECT *
            FROM incident_cases
            WHERE source_device_code = %s
              AND zone_name = %s
              AND status NOT IN ('resolved', 'closed')
              AND last_seen_at >= DATE_SUB(%s, INTERVAL %s MINUTE)
              AND created_at <= DATE_ADD(%s, INTERVAL %s MINUTE)
            ORDER BY last_seen_at DESC, id DESC
            LIMIT 1
            """,
            (
                source_device_code,
                zone_name,
                anchor_time,
                ALERT_MERGE_MINUTES,
                anchor_time,
                ALERT_MERGE_MINUTES,
            ),
        )
        existing = cur.fetchone() or None
        if existing:
            existing_types = self._parse_linked_types(existing.get("linked_types"))
            linked_types = sorted(set(existing_types + [violation_type]))
            merged_count = int(existing.get("merged_alert_count") or 1) + 1
            escalation_level = int(existing.get("escalation_level") or 0)
            next_severity = self._max_severity(existing.get("severity") or severity, severity)
            next_review_status = existing.get("review_status") or review_status
            if self._is_review_approved(existing.get("review_status") or "") and not self._is_review_approved(review_status):
                next_review_status = existing.get("review_status") or review_status
            elif self._is_review_approved(review_status):
                next_review_status = review_status
            reason_parts = []

            if merged_count >= 3:
                next_severity = self._max_severity(next_severity, "high")
                escalation_level = max(escalation_level, 1)
                reason_parts.append("同区域短时间重复触发")

            composite_rule = self._composite_rule_for_types(linked_types)
            if composite_rule.get("severity"):
                next_severity = self._max_severity(next_severity, composite_rule["severity"])
                escalation_level = max(escalation_level, 2 if composite_rule["severity"] == "critical" else 1)
                reason_parts.append(composite_rule["reason"])

            escalation_reason = "；".join([item for item in reason_parts if item])
            suggestions = self._build_incident_suggestions(
                violation_type=violation_type,
                severity=next_severity,
                zone_name=zone_name,
                source_device_code=source_device_code,
                composite_event_type=composite_rule.get("composite_event_type", ""),
                repeat_count=merged_count,
                escalation_reason=escalation_reason,
                responsibility_profile=responsibility_profile,
            )
            risk_score = self._compute_risk_score(
                severity=next_severity,
                repeat_count=merged_count,
                composite_event_type=composite_rule.get("composite_event_type", ""),
                escalation_level=escalation_level,
            )
            title = composite_rule.get("title") or existing.get("title") or f"{self._violation_label(violation_type)} incident"
            cur.execute(
                """
                UPDATE incident_cases
                SET alert_id = %s,
                    title = %s,
                    violation_type = %s,
                    severity = %s,
                    description = %s,
                    merged_alert_count = %s,
                    escalation_level = %s,
                    risk_score = %s,
                    owner_name = %s,
                    responsible_team = %s,
                    owner_phone = %s,
                    owner_wecom_userid = %s,
                    escalation_reason = %s,
                    suggested_actions = %s,
                    suggested_owner = %s,
                    agent_summary = %s,
                    composite_event_type = %s,
                    linked_types = %s,
                    last_seen_at = %s,
                    updated_at = %s,
                    zone_name = %s,
                    rule_name = %s,
                    detection_confidence = %s,
                    review_status = %s
                WHERE id = %s
                """,
                (
                    alert_id,
                    title,
                    violation_type,
                    next_severity,
                    description or existing.get("description") or title,
                    merged_count,
                    escalation_level,
                    risk_score,
                    existing.get("owner_name") or responsibility_owner or suggestions["suggested_owner"],
                    responsibility_team,
                    owner_phone,
                    owner_wecom_userid,
                    escalation_reason,
                    suggestions["suggested_actions"],
                    suggestions["suggested_owner"],
                    suggestions["agent_summary"],
                    composite_rule.get("composite_event_type", ""),
                    ",".join(linked_types),
                    now,
                    now,
                    zone_name,
                    composite_rule.get("rule_name") or rule_name or existing.get("rule_name") or "",
                    max(float(existing.get("detection_confidence") or 0.0), float(detection_confidence or 0.0)),
                    next_review_status,
                    int(existing["id"]),
                ),
            )
            return {
                "incident_id": int(existing["id"]),
            "incident_code": existing.get("incident_code") or "",
            "created": False,
            "severity": next_severity,
            "repeat_count": merged_count,
            "composite_event_type": composite_rule.get("composite_event_type", ""),
            "escalation_reason": escalation_reason,
            "review_status": next_review_status,
            "owner_name": existing.get("owner_name") or responsibility_owner or suggestions["suggested_owner"],
            "responsibility_team": responsibility_team,
            "owner_phone": owner_phone,
            "owner_wecom_userid": owner_wecom_userid,
        }

        incident_code = self._generate_incident_code(cur, alert_id, anchor_time)
        title = f"{self._violation_label(violation_type)} incident"
        suggestions = self._build_incident_suggestions(
            violation_type=violation_type,
            severity=severity,
            zone_name=zone_name,
            source_device_code=source_device_code,
            repeat_count=1,
            responsibility_profile=responsibility_profile,
        )
        risk_score = self._compute_risk_score(severity=severity, repeat_count=1)
        cur.execute(
            """
            INSERT INTO incident_cases (
                alert_id, incident_code, title, violation_type, severity, status,
                source_device_code, zone_name, rule_name, owner_name, responsible_team, owner_phone, owner_wecom_userid, description,
                action_notes, merged_alert_count, escalation_level, risk_score,
                escalation_reason, suggested_actions, suggested_owner, agent_summary,
                composite_event_type, linked_types, last_seen_at, created_at, updated_at,
                detection_confidence, review_status, review_note
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                alert_id,
                incident_code,
                title,
                violation_type,
                severity,
                "new" if self._is_review_approved(review_status) else "pending_review",
                source_device_code,
                zone_name,
                rule_name,
                responsibility_owner or suggestions["suggested_owner"],
                responsibility_team,
                owner_phone,
                owner_wecom_userid,
                description or title,
                "Auto-created from detection alert stream",
                1,
                0,
                risk_score,
                "",
                suggestions["suggested_actions"],
                suggestions["suggested_owner"],
                suggestions["agent_summary"],
                "",
                violation_type,
                anchor_time,
                anchor_time,
                now,
                float(detection_confidence or 0.0),
                review_status,
                "" if self._is_review_approved(review_status) else "Awaiting human review for detection confidence validation",
            ),
        )
        incident_id = int(cur.lastrowid)

        cur.execute(
            """
            UPDATE rules
            SET hit_count = hit_count + 1, updated_at = %s
            WHERE name = %s
            """,
            (now, rule_name),
        )
        return {
            "incident_id": incident_id,
            "incident_code": incident_code,
            "created": True,
            "severity": severity,
            "repeat_count": 1,
            "composite_event_type": "",
            "escalation_reason": "",
            "review_status": review_status,
            "owner_name": responsibility_owner or suggestions["suggested_owner"],
            "responsibility_team": responsibility_team,
            "owner_phone": owner_phone,
            "owner_wecom_userid": owner_wecom_userid,
        }

    def _generate_incident_code(self, cur, alert_id: int, anchor_time: Any) -> str:
        base_time = anchor_time if hasattr(anchor_time, "strftime") else _now()
        prefix = f"INC-{base_time.strftime('%Y%m%d')}-{int(alert_id):04d}"
        candidate = prefix
        suffix = 1
        while True:
            cur.execute(
                "SELECT id FROM incident_cases WHERE incident_code = %s LIMIT 1",
                (candidate,),
            )
            if not cur.fetchone():
                return candidate
            candidate = f"{prefix}-{suffix:02d}"
            suffix += 1

    def _sync_incidents_from_alerts(self):
        try:
            lookback_days = max(1, int(os.getenv("INCIDENT_SYNC_LOOKBACK_DAYS", "30")))
            batch_size = max(50, int(os.getenv("INCIDENT_SYNC_BATCH_SIZE", "200")))
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT *
                    FROM (
                        SELECT a.id, a.description, a.violation_type,
                               COALESCE(a.source_device_code, 'CAM-01') AS source_device_code,
                               COALESCE(a.severity, 'medium') AS severity,
                               COALESCE(a.zone_name, 'Main Workshop') AS zone_name,
                               COALESCE(a.rule_name, '') AS rule_name,
                               COALESCE(a.track_id, '') AS track_id,
                               COALESCE(a.detection_confidence, 0) AS detection_confidence,
                               COALESCE(a.review_status, 'pending_review') AS review_status,
                               a.timestamp AS alert_timestamp
                        FROM alerts a
                        WHERE a.timestamp >= DATE_SUB(NOW(), INTERVAL %s DAY)
                          AND NOT EXISTS (
                              SELECT 1 FROM incident_cases ic WHERE ic.alert_id = a.id
                          )
                        ORDER BY a.id DESC
                        LIMIT %s
                    ) recent_unlinked
                    ORDER BY id ASC
                    """
                    ,
                    (lookback_days, batch_size),
                )
                rows = cur.fetchall() or []
                for row in rows:
                    self._create_incident_for_alert(
                        cur,
                        alert_id=int(row["id"]),
                        description=row.get("description") or "",
                        violation_type=row.get("violation_type") or "unknown",
                        source_device_code=row.get("source_device_code") or "CAM-01",
                        severity=row.get("severity") or "medium",
                        zone_name=row.get("zone_name") or "Main Workshop",
                        rule_name=row.get("rule_name") or "",
                        track_id=row.get("track_id") or "",
                        detection_confidence=float(row.get("detection_confidence") or 0.0),
                        review_status=row.get("review_status") or "pending_review",
                        alert_created_at=row.get("alert_timestamp"),
                    )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] incident sync failed: {exc}")

    def _notify_incident_escalation(self, incident: dict, title_prefix: str = "风险升级") -> None:
        if not notifier.is_wecom_configured() and not notifier.is_email_configured():
            return
        title = f"[{title_prefix}] {incident.get('incident_code', '')}".strip()
        body = (
            f"事件编号: {incident.get('incident_code', '-')}\n"
            f"事件标题: {incident.get('title', '-')}\n"
            f"设备: {incident.get('source_device_code', '-')}\n"
            f"区域: {incident.get('zone_name', '-')}\n"
            f"责任班组: {incident.get('responsible_team', '-')}\n"
            f"等级: {incident.get('severity', '-')}\n"
            f"升级原因: {incident.get('escalation_reason', '-')}\n"
            f"责任人: {incident.get('owner_name') or incident.get('suggested_owner', '-')}\n"
            f"联系电话: {incident.get('owner_phone', '-')}\n\n"
            f"建议处置:\n{incident.get('suggested_actions', '-')}"
        )
        notifier.send_wecom(title, body)
        touser = str(incident.get("owner_wecom_userid") or "").strip()
        if touser:
            notifier.send_wecom_to_user(title, body, touser)
        if notifier.is_email_configured():
            notifier.send_text(title, body)

    def _is_urgent_violation(self, violation_type: str, severity: str) -> bool:
        return (violation_type or "").lower() in {"fire", "smoke", "deep_entry"} or (severity or "").lower() == "critical"

    def _build_urgent_incident_notification(self, incident: dict, timestamp_str: str, image_path: str) -> tuple[str, str]:
        label = self._violation_label(incident.get("violation_type") or "unknown")
        title = f"[紧急告警] {label} {incident.get('zone_name') or '-'}"
        body = (
            f"时间: {timestamp_str}\n"
            f"事件编号: {incident.get('incident_code') or '-'}\n"
            f"类型: {label}\n"
            f"地点: {incident.get('zone_name') or '-'}\n"
            f"设备: {incident.get('source_device_code') or '-'}\n"
            f"等级: {incident.get('severity') or '-'}\n"
            f"责任班组: {incident.get('responsible_team') or '-'}\n"
            f"责任人: {incident.get('owner_name') or incident.get('suggested_owner') or '-'}\n"
            f"联系电话: {incident.get('owner_phone') or '-'}\n"
            f"处置建议: {incident.get('suggested_actions') or '请立即安排现场核查与应急处置。'}\n"
            f"抓拍路径: {image_path or '-'}"
        )
        return title, body

    def _notify_urgent_incident(self, incident: dict, timestamp_str: str, image_path: str) -> None:
        if not self._is_urgent_violation(incident.get("violation_type") or "", incident.get("severity") or ""):
            return
        title, body = self._build_urgent_incident_notification(incident, timestamp_str, image_path)
        if notifier.is_email_configured():
            notifier.send_email(title, body, image_path=image_path)
        if notifier.is_wecom_configured():
            notifier.send_wecom(title, body)
            touser = str(incident.get("owner_wecom_userid") or "").strip()
            if touser:
                notifier.send_wecom_to_user(title, body, touser)

    def _store_trajectory_record(
        self,
        alert_id: int | None,
        incident_id: int | None,
        track_id: str,
        violation_type: str,
        zone_name: str,
        source_device_code: str,
        trajectory_points: list[dict] | None,
        dwell_seconds: float = 0.0,
        start_time: datetime.datetime | None = None,
        end_time: datetime.datetime | None = None,
    ) -> None:
        if not trajectory_points:
            return
        behavior = self._analyze_trajectory_behavior(trajectory_points, dwell_seconds=dwell_seconds)
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO trajectory_records (
                        alert_id, incident_id, track_id, violation_type, zone_name, source_device_code,
                        dwell_seconds, path_length, displacement, behavior_tags,
                        path_points_json, start_time, end_time, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        alert_id,
                        incident_id,
                        track_id,
                        violation_type,
                        zone_name,
                        source_device_code,
                        float(dwell_seconds or 0.0),
                        float(behavior["path_length"]),
                        float(behavior["displacement"]),
                        ",".join(behavior["behavior_tags"]),
                        json.dumps(trajectory_points, ensure_ascii=False),
                        start_time,
                        end_time,
                        _now(),
                    ),
                )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] store trajectory record failed: {exc}")

    def _sync_emergency_plan_for_incident(self, incident_id: int) -> dict | None:
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                incident = cur.fetchone() or None
                if not incident:
                    conn.close()
                    return None
                event_key = self._incident_event_key(
                    incident.get("violation_type") or "unknown",
                    incident.get("composite_event_type") or "",
                )
                cur.execute(
                    "SELECT * FROM emergency_plan_templates WHERE event_key = %s LIMIT 1",
                    (event_key,),
                )
                template = cur.fetchone() or None
                if not template:
                    cur.execute(
                        "SELECT * FROM emergency_plan_templates WHERE event_key = %s LIMIT 1",
                        (incident.get("violation_type") or "unknown",),
                    )
                    template = cur.fetchone() or None
                if not template:
                    conn.close()
                    return None
                stages = self._json_loads_list(template.get("stages_json"))
                cur.execute("SELECT * FROM emergency_plan_runs WHERE incident_id = %s LIMIT 1", (int(incident_id),))
                existing = cur.fetchone() or None
                now = _now()
                title = f"{template.get('name')} - {incident.get('incident_code')}"
                if existing:
                    cur.execute(
                        """
                        UPDATE emergency_plan_runs
                        SET template_id = %s,
                            event_key = %s,
                            title = %s,
                            stages_json = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (
                            int(template["id"]),
                            event_key,
                            title,
                            json.dumps(stages, ensure_ascii=False),
                            now,
                            int(existing["id"]),
                        ),
                    )
                    run_id = int(existing["id"])
                else:
                    cur.execute(
                        """
                        INSERT INTO emergency_plan_runs (
                            incident_id, template_id, event_key, title, status, current_stage_index,
                            stages_json, ack_required, latest_ack_by, latest_ack_note, completed_at, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            int(incident_id),
                            int(template["id"]),
                            event_key,
                            title,
                            "active",
                            0,
                            json.dumps(stages, ensure_ascii=False),
                            1,
                            "",
                            "",
                            None,
                            now,
                            now,
                        ),
                    )
                    run_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            return {"run_id": run_id, "event_key": event_key, "title": title}
        except Exception as exc:
            print(f"[DB] sync emergency plan failed: {exc}")
            return None

    def ensure_training_card_for_incident(self, incident_id: int, use_llm: bool = True) -> dict | None:
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                incident = cur.fetchone() or None
                if not incident:
                    conn.close()
                    return None
                cur.execute("SELECT * FROM training_cards WHERE incident_id = %s LIMIT 1", (int(incident_id),))
                existing = cur.fetchone() or None
                cur.execute(
                    """
                    SELECT *
                    FROM trajectory_records
                    WHERE incident_id = %s
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (int(incident_id),),
                )
                trajectory = cur.fetchone() or {}
                trajectory_summary = {
                    "behavior_tags": [item for item in str(trajectory.get("behavior_tags") or "").split(",") if item],
                    "path_length": float(trajectory.get("path_length") or 0),
                    "displacement": float(trajectory.get("displacement") or 0),
                }
                card = self._build_training_card_content(incident, trajectory_summary=trajectory_summary, use_llm=use_llm)
                now = _now()
                if existing:
                    cur.execute(
                        """
                        UPDATE training_cards
                        SET title = %s,
                            audience_role = %s,
                            summary_text = %s,
                            key_points_json = %s,
                            quiz_json = %s,
                            followup_action = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (
                            card["title"],
                            card["audience_role"],
                            card["summary_text"],
                            json.dumps(card["key_points"], ensure_ascii=False),
                            json.dumps(card["quiz"], ensure_ascii=False),
                            card["followup_action"],
                            now,
                            int(existing["id"]),
                        ),
                    )
                    card_id = int(existing["id"])
                    card_code = existing.get("card_code") or ""
                else:
                    card_code = f"CARD-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
                    cur.execute(
                        """
                        INSERT INTO training_cards (
                            incident_id, card_code, title, audience_role, status, summary_text,
                            key_points_json, quiz_json, followup_action, created_at, updated_at, completed_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            int(incident_id),
                            card_code,
                            card["title"],
                            card["audience_role"],
                            "open",
                            card["summary_text"],
                            json.dumps(card["key_points"], ensure_ascii=False),
                            json.dumps(card["quiz"], ensure_ascii=False),
                            card["followup_action"],
                            now,
                            now,
                            None,
                        ),
                    )
                    card_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("training_card_synced", "training_card", str(card_id), detail_text=card_code)
            return {"id": card_id, "card_code": card_code, "title": card["title"]}
        except Exception as exc:
            print(f"[DB] ensure_training_card_for_incident failed: {exc}")
            return None

    def ensure_corrective_action_for_incident(self, incident_id: int, use_llm: bool = True) -> dict | None:
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                incident = cur.fetchone() or None
                if not incident:
                    conn.close()
                    return None
                cur.execute("SELECT * FROM corrective_actions WHERE incident_id = %s LIMIT 1", (int(incident_id),))
                existing = cur.fetchone() or None
                action = self._build_corrective_action_content(incident, use_llm=use_llm)
                now = _now()
                due_at = now + datetime.timedelta(hours=max(int(action.get("due_hours") or 24), 1))
                if existing:
                    cur.execute(
                        """
                        UPDATE corrective_actions
                        SET title = %s,
                            priority = %s,
                            assignee = %s,
                            root_cause = %s,
                            measures_text = %s,
                            due_at = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (
                            action["title"],
                            action["priority"],
                            action["assignee"],
                            action["root_cause"],
                            action["measures_text"],
                            due_at,
                            now,
                            int(existing["id"]),
                        ),
                    )
                    action_id = int(existing["id"])
                    action_code = existing.get("action_code") or ""
                else:
                    action_code = f"RECT-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
                    cur.execute(
                        """
                        INSERT INTO corrective_actions (
                            incident_id, action_code, title, status, priority, assignee,
                            root_cause, measures_text, verification_note, due_at,
                            created_at, updated_at, completed_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            int(incident_id),
                            action_code,
                            action["title"],
                            "open",
                            action["priority"],
                            action["assignee"],
                            action["root_cause"],
                            action["measures_text"],
                            "",
                            due_at,
                            now,
                            now,
                            None,
                        ),
                    )
                    action_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("corrective_action_synced", "corrective_action", str(action_id), detail_text=action_code)
            return {"id": action_id, "action_code": action_code, "title": action["title"]}
        except Exception as exc:
            print(f"[DB] ensure_corrective_action_for_incident failed: {exc}")
            return None

    def ensure_verification_review_for_incident(self, incident_id: int) -> dict | None:
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                incident = cur.fetchone() or None
                if not incident:
                    conn.close()
                    return None
                cur.execute(
                    """
                    SELECT * FROM corrective_actions
                    WHERE incident_id = %s
                    ORDER BY updated_at DESC, id DESC
                    LIMIT 1
                    """,
                    (int(incident_id),),
                )
                action = cur.fetchone() or None
                cur.execute(
                    """
                    SELECT * FROM verification_reviews
                    WHERE incident_id = %s
                    ORDER BY updated_at DESC, id DESC
                    LIMIT 1
                    """,
                    (int(incident_id),),
                )
                existing = cur.fetchone() or None
                now = _now()
                suggested_owner = incident.get("suggested_owner") or "Safety Supervisor"
                evidence_note = f"Review closure evidence for {incident.get('incident_code') or incident_id} in {incident.get('zone_name') or 'Main Workshop'}."
                next_action = "Confirm onsite status, compare before/after evidence, and approve or reject closure."
                if existing:
                    cur.execute(
                        """
                        UPDATE verification_reviews
                        SET corrective_action_id = %s,
                            reviewer = %s,
                            evidence_note = %s,
                            next_action = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (
                            int(action["id"]) if action else None,
                            suggested_owner,
                            evidence_note,
                            next_action,
                            now,
                            int(existing["id"]),
                        ),
                    )
                    review_id = int(existing["id"])
                    review_code = existing.get("review_code") or ""
                else:
                    review_code = f"VRF-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
                    cur.execute(
                        """
                        INSERT INTO verification_reviews (
                            incident_id, corrective_action_id, review_code, reviewer, result, score,
                            evidence_note, next_action, reviewed_at, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            int(incident_id),
                            int(action["id"]) if action else None,
                            review_code,
                            suggested_owner,
                            "pending",
                            0,
                            evidence_note,
                            next_action,
                            None,
                            now,
                            now,
                        ),
                    )
                    review_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("verification_review_synced", "verification_review", str(review_id), detail_text=review_code)
            return {"id": review_id, "review_code": review_code}
        except Exception as exc:
            print(f"[DB] ensure_verification_review_for_incident failed: {exc}")
            return None

    def refresh_incident_suggestion(self, incident_id: int) -> dict | None:
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                row = cur.fetchone() or None
                if not row:
                    conn.close()
                    return None
                repeat_count = int(row.get("merged_alert_count") or 1)
                responsibility_profile = self._get_zone_responsibility_profile_from_cursor(cur, row.get("zone_name") or "Main Workshop")
                suggestions = self._build_incident_suggestions(
                    violation_type=row.get("violation_type") or "unknown",
                    severity=row.get("severity") or "medium",
                    zone_name=row.get("zone_name") or "Main Workshop",
                    source_device_code=row.get("source_device_code") or "CAM-01",
                    composite_event_type=row.get("composite_event_type") or "",
                    repeat_count=repeat_count,
                    escalation_reason=row.get("escalation_reason") or "",
                    responsibility_profile=responsibility_profile,
                )
                cur.execute(
                    """
                    UPDATE incident_cases
                    SET suggested_actions = %s,
                        suggested_owner = %s,
                        owner_name = CASE WHEN owner_name IS NULL OR owner_name = '' THEN %s ELSE owner_name END,
                        responsible_team = %s,
                        owner_phone = %s,
                        owner_wecom_userid = %s,
                        agent_summary = %s,
                        updated_at = %s
                    WHERE id = %s
                    """,
                    (
                        suggestions["suggested_actions"],
                        suggestions["suggested_owner"],
                        responsibility_profile.get("owner_name") or suggestions["suggested_owner"],
                        responsibility_profile.get("team_name") or "",
                        responsibility_profile.get("owner_phone") or "",
                        responsibility_profile.get("owner_wecom_userid") or "",
                        suggestions["agent_summary"],
                        _now(),
                        int(incident_id),
                    ),
                )
            conn.commit()
            conn.close()
            self.add_audit_log("incident_suggestion_refreshed", "incident", str(incident_id), detail_text="auto")
            return suggestions
        except Exception as exc:
            print(f"[DB] refresh_incident_suggestion failed: {exc}")
            return None

    def run_overdue_incident_scan(self) -> dict:
        result = {"ack_overdue": 0, "resolve_overdue": 0, "updated_ids": []}
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                now = _now()
                cur.execute(
                    """
                    SELECT *
                    FROM incident_cases
                    WHERE status = 'new'
                      AND created_at <= DATE_SUB(%s, INTERVAL %s MINUTE)
                      AND (last_notified_at IS NULL OR last_notified_at <= DATE_SUB(%s, INTERVAL %s MINUTE))
                    ORDER BY created_at ASC
                    LIMIT 20
                    """,
                    (now, OVERDUE_ACK_MINUTES, now, OVERDUE_ACK_MINUTES),
                )
                ack_rows = cur.fetchall() or []
                for row in ack_rows:
                    responsibility_profile = self._get_zone_responsibility_profile_from_cursor(cur, row.get("zone_name") or "Main Workshop")
                    new_level = max(int(row.get("escalation_level") or 0), 1)
                    new_severity = self._max_severity(row.get("severity") or "medium", "high")
                    reason = row.get("escalation_reason") or ""
                    extra_reason = f"超过 {OVERDUE_ACK_MINUTES} 分钟未认领"
                    if extra_reason not in reason:
                        reason = f"{reason}；{extra_reason}".strip("；")
                    suggestions = self._build_incident_suggestions(
                        violation_type=row.get("violation_type") or "unknown",
                        severity=new_severity,
                        zone_name=row.get("zone_name") or "Main Workshop",
                        source_device_code=row.get("source_device_code") or "CAM-01",
                        composite_event_type=row.get("composite_event_type") or "",
                        repeat_count=int(row.get("merged_alert_count") or 1),
                        escalation_reason=reason,
                        responsibility_profile=responsibility_profile,
                        use_llm=False,
                    )
                    risk_score = self._compute_risk_score(
                        severity=new_severity,
                        repeat_count=int(row.get("merged_alert_count") or 1),
                        composite_event_type=row.get("composite_event_type") or "",
                        escalation_level=new_level,
                    )
                    cur.execute(
                        """
                        UPDATE incident_cases
                        SET severity = %s,
                            escalation_level = %s,
                            escalation_reason = %s,
                            suggested_actions = %s,
                            suggested_owner = %s,
                            agent_summary = %s,
                            risk_score = %s,
                            reminder_count = reminder_count + 1,
                            last_notified_at = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (
                            new_severity,
                            new_level,
                            reason,
                            suggestions["suggested_actions"],
                            suggestions["suggested_owner"],
                            suggestions["agent_summary"],
                            risk_score,
                            now,
                            now,
                            int(row["id"]),
                        ),
                    )
                    updated_row = {**row, **suggestions, "severity": new_severity, "escalation_reason": reason}
                    self._notify_incident_escalation(updated_row, title_prefix="超时未认领")
                    result["ack_overdue"] += 1
                    result["updated_ids"].append(int(row["id"]))

                cur.execute(
                    """
                    SELECT *
                    FROM incident_cases
                    WHERE status = 'acknowledged'
                      AND acknowledged_at IS NOT NULL
                      AND acknowledged_at <= DATE_SUB(%s, INTERVAL %s MINUTE)
                      AND resolved_at IS NULL
                      AND (last_notified_at IS NULL OR last_notified_at <= DATE_SUB(%s, INTERVAL %s MINUTE))
                    ORDER BY acknowledged_at ASC
                    LIMIT 20
                    """,
                    (now, OVERDUE_RESOLVE_MINUTES, now, OVERDUE_RESOLVE_MINUTES),
                )
                resolve_rows = cur.fetchall() or []
                for row in resolve_rows:
                    responsibility_profile = self._get_zone_responsibility_profile_from_cursor(cur, row.get("zone_name") or "Main Workshop")
                    new_level = max(int(row.get("escalation_level") or 0), 2)
                    new_severity = self._max_severity(row.get("severity") or "high", "critical")
                    reason = row.get("escalation_reason") or ""
                    extra_reason = f"认领后超过 {OVERDUE_RESOLVE_MINUTES} 分钟未关闭"
                    if extra_reason not in reason:
                        reason = f"{reason}；{extra_reason}".strip("；")
                    suggestions = self._build_incident_suggestions(
                        violation_type=row.get("violation_type") or "unknown",
                        severity=new_severity,
                        zone_name=row.get("zone_name") or "Main Workshop",
                        source_device_code=row.get("source_device_code") or "CAM-01",
                        composite_event_type=row.get("composite_event_type") or "",
                        repeat_count=int(row.get("merged_alert_count") or 1),
                        escalation_reason=reason,
                        responsibility_profile=responsibility_profile,
                        use_llm=False,
                    )
                    risk_score = self._compute_risk_score(
                        severity=new_severity,
                        repeat_count=int(row.get("merged_alert_count") or 1),
                        composite_event_type=row.get("composite_event_type") or "",
                        escalation_level=new_level,
                    )
                    cur.execute(
                        """
                        UPDATE incident_cases
                        SET severity = %s,
                            escalation_level = %s,
                            escalation_reason = %s,
                            suggested_actions = %s,
                            suggested_owner = %s,
                            agent_summary = %s,
                            risk_score = %s,
                            reminder_count = reminder_count + 1,
                            last_notified_at = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (
                            new_severity,
                            new_level,
                            reason,
                            suggestions["suggested_actions"],
                            suggestions["suggested_owner"],
                            suggestions["agent_summary"],
                            risk_score,
                            now,
                            now,
                            int(row["id"]),
                        ),
                    )
                    updated_row = {**row, **suggestions, "severity": new_severity, "escalation_reason": reason}
                    self._notify_incident_escalation(updated_row, title_prefix="处置超时")
                    result["resolve_overdue"] += 1
                    result["updated_ids"].append(int(row["id"]))
            conn.commit()
            conn.close()
            if result["updated_ids"]:
                self.add_audit_log(
                    "incident_overdue_scan",
                    "incident",
                    ",".join(str(item) for item in result["updated_ids"]),
                    detail_text=str(result),
                )
        except Exception as exc:
            print(f"[DB] run_overdue_incident_scan failed: {exc}")
        return result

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
                    "timestamp": self._normalize_dt(row.get("timestamp")),
                    "description": row.get("description") or "",
                }
                for row in rows
            ]
        except Exception as exc:
            print(f"[DB] recent stats query failed: {exc}")
        return stats

    def _build_fallback_alert_email(
        self,
        timestamp_str: str,
        description: str,
        violation_type: str,
        stats: dict,
    ):
        label = self._violation_label(violation_type)
        subject = f"[Workshop Safety Alert] {label}"
        recent_lines = [
            f"- {item['timestamp']} {item['description']}"
            for item in stats.get("recent_items", [])[:3]
        ]
        recent_text = "\n".join(recent_lines) if recent_lines else "No similar events."
        body = (
            "AI alert notification\n\n"
            f"Time: {timestamp_str}\n"
            f"Type: {label}\n"
            f"Description: {description}\n"
            f"Same type within 24h: {stats.get('count', 0)}\n\n"
            "Recommended actions:\n"
            "1. Verify the现场 situation and identify the worker.\n"
            "2. Record the violation and perform immediate correction.\n"
            "3. Increase patrol if repeated events occur in the same area.\n\n"
            f"Recent similar events:\n{recent_text}"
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
            ) or "No similar events."
            ai_body = chat_text(
                [
                    {
                        "role": "system",
                        "content": (
                            "You are a workshop safety assistant. "
                            "Write a concise Chinese email body that includes event judgment, "
                            "risk notice, recent same-type count, and next-step advice."
                        ),
                    },
                    {
                        "role": "user",
                        "content": (
                            f"Time: {timestamp_str}\n"
                            f"Type: {label}\n"
                            f"Description: {description}\n"
                            f"Same type within 24h: {stats.get('count', 0)}\n"
                            f"Recent similar events:\n{recent_text}"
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

    def add_alert(
        self,
        frame,
        description: str = "",
        violation_type: str = "unknown",
        source_device_code: str = "CAM-01",
        zone_name: str | None = None,
        rule_name: str | None = None,
        track_id: str = "",
        trajectory_points: list[dict] | None = None,
        dwell_seconds: float = 0.0,
        start_time: datetime.datetime | None = None,
        end_time: datetime.datetime | None = None,
        detection_confidence: float = 0.0,
    ):
        self._ensure_zone_responsibility_schema()
        now = _now()
        timestamp_str = now.strftime("%Y-%m-%d %H:%M:%S")
        filename = f"alert_{now.strftime('%Y%m%d_%H%M%S_%f')}.jpg"
        filepath = os.path.join(self.alerts_dir, filename)
        severity = self._severity_for_violation(violation_type)
        zone_name = zone_name or self._zone_for_violation(violation_type)
        rule_name = rule_name or self._rule_name_for_violation(violation_type)
        review_status = self._review_status_for_detection(violation_type, detection_confidence)

        cv2.imwrite(filepath, frame)
        self._cleanup_old_files()

        inserted_alert_id = None
        incident_result = None
        incident_notification_payload = None
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO alerts (
                        timestamp, image_path, violation_type, description,
                        source_device_code, severity, zone_name, rule_name, track_id,
                        detection_confidence, review_status, review_note
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        timestamp_str,
                        filepath,
                        violation_type,
                        description,
                        source_device_code,
                        severity,
                        zone_name,
                        rule_name,
                        track_id,
                        float(detection_confidence or 0.0),
                        review_status,
                        "" if self._is_review_approved(review_status) else "Awaiting human review for detection confidence validation",
                    ),
                )
                inserted_alert_id = int(cur.lastrowid)
                incident_result = self._create_incident_for_alert(
                    cur,
                    alert_id=inserted_alert_id,
                    description=description,
                    violation_type=violation_type,
                    source_device_code=source_device_code,
                    severity=severity,
                    zone_name=zone_name,
                    rule_name=rule_name,
                    track_id=track_id,
                    detection_confidence=float(detection_confidence or 0.0),
                    review_status=review_status,
                )
                if incident_result:
                    cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_result.get("incident_id") or 0),))
                    incident_notification_payload = cur.fetchone() or incident_result
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] alert write failed: {exc}")

        self.add_audit_log(
            action_type="alert_created",
            target_type="alert",
            target_id=str(inserted_alert_id or "unknown"),
            detail_text=f"{violation_type}: {description}",
        )

        approved_incident = bool(
            incident_result
            and self._is_review_approved((incident_result.get("review_status") if incident_result else review_status) or review_status)
        )
        if incident_notification_payload and approved_incident:
            self._notify_urgent_incident(incident_notification_payload, timestamp_str, filepath)

        if incident_result and self._is_review_approved(incident_result.get("review_status") or review_status) and (
            incident_result.get("composite_event_type")
            or incident_result.get("repeat_count", 1) >= 3
            or incident_result.get("severity") == "critical"
        ):
            self.add_audit_log(
                action_type="incident_escalated",
                target_type="incident",
                target_id=str(incident_result.get("incident_id") or "unknown"),
                detail_text=str(incident_result),
            )
            escalation_payload = {
                "incident_code": incident_result.get("incident_code") or "",
                "title": self._violation_label(violation_type),
                "source_device_code": source_device_code,
                "zone_name": zone_name,
                "severity": incident_result.get("severity") or severity,
                "escalation_reason": incident_result.get("escalation_reason") or "",
                "suggested_owner": "",
                "suggested_actions": "",
            }
            suggestions = self.refresh_incident_suggestion(int(incident_result.get("incident_id") or 0)) if incident_result.get("incident_id") else None
            if suggestions:
                escalation_payload.update(suggestions)
            if incident_notification_payload:
                escalation_payload.update(
                    {
                        "responsible_team": incident_notification_payload.get("responsible_team") or "",
                        "owner_name": incident_notification_payload.get("owner_name") or "",
                        "owner_phone": incident_notification_payload.get("owner_phone") or "",
                        "owner_wecom_userid": incident_notification_payload.get("owner_wecom_userid") or "",
                    }
                )
            self._notify_incident_escalation(escalation_payload)

        incident_id = int(incident_result.get("incident_id") or 0) if incident_result else None
        self._store_trajectory_record(
            alert_id=inserted_alert_id,
            incident_id=incident_id,
            track_id=track_id,
            violation_type=violation_type,
            zone_name=zone_name,
            source_device_code=source_device_code,
            trajectory_points=trajectory_points,
            dwell_seconds=dwell_seconds,
            start_time=start_time,
            end_time=end_time,
        )
        if incident_id and self._is_review_approved(incident_result.get("review_status") if incident_result else review_status) and (
            violation_type in {"fire", "smoke"}
            or (incident_result and incident_result.get("composite_event_type"))
            or (incident_result and incident_result.get("severity") == "critical")
        ):
            self._sync_emergency_plan_for_incident(incident_id)
        if incident_id and self._is_review_approved(incident_result.get("review_status") if incident_result else review_status) and (
            (incident_result and incident_result.get("severity") in {"high", "critical"})
            or violation_type in {"fire", "smoke", "no_helmet", "no_vest"}
        ):
            self.ensure_training_card_for_incident(incident_id, use_llm=False)
        if incident_id and self._is_review_approved(incident_result.get("review_status") if incident_result else review_status) and (
            (incident_result and incident_result.get("severity") in {"high", "critical"})
            or (incident_result and incident_result.get("repeat_count", 1) >= 3)
            or violation_type in {"wandering", "deep_entry", "fire", "smoke"}
        ):
            self.ensure_corrective_action_for_incident(incident_id, use_llm=False)

        if notifier.is_configured():
            subject, body = self._build_ai_alert_email(
                timestamp_str=timestamp_str,
                description=description,
                violation_type=violation_type,
            )
            notifier.send_alert(description, filepath, subject=subject, body=body)

        return filename

    def get_alerts(self, limit: int = 50):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT %s", (int(limit),))
                rows = cur.fetchall() or []
            conn.close()
            for row in rows:
                row["timestamp"] = self._normalize_dt(row.get("timestamp"))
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
                daily.append(
                    {
                        "date": row["day"].strftime("%Y-%m-%d") if hasattr(row.get("day"), "strftime") else str(row.get("day")),
                        "count": row.get("count", 0),
                    }
                )
            daily.reverse()
            stats["daily"] = daily
        except Exception as exc:
            print(f"[DB] get_stats failed: {exc}")
        return stats

    def get_health_summary(self):
        result = {
            "database": "ok",
            "camera": "online",
            "ai_service": "standby",
            "mail_service": "configured" if notifier.is_email_configured() else "unconfigured",
            "wecom_service": "configured" if notifier.is_wecom_configured() else "unconfigured",
            "redis": "configured" if os.getenv("REDIS_URL") else "missing",
            "updated_at": _now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS ok")
                cur.fetchone()
            conn.close()
        except Exception:
            result["database"] = "down"
        return result

    def get_devices(self):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM devices ORDER BY risk_score DESC, id ASC")
                rows = cur.fetchall() or []
            conn.close()
            for row in rows:
                row["last_heartbeat"] = self._normalize_dt(row.get("last_heartbeat"))
                row["created_at"] = self._normalize_dt(row.get("created_at"))
                row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            return rows
        except Exception as exc:
            print(f"[DB] get_devices failed: {exc}")
            return []

    def get_device_by_id(self, device_id: int):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM devices WHERE id = %s LIMIT 1", (int(device_id),))
                row = cur.fetchone() or None
            conn.close()
            if row:
                row["last_heartbeat"] = self._normalize_dt(row.get("last_heartbeat"))
                row["created_at"] = self._normalize_dt(row.get("created_at"))
                row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            return row
        except Exception as exc:
            print(f"[DB] get_device_by_id failed: {exc}")
            return None

    def get_device_by_code(self, device_code: str):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM devices WHERE device_code = %s LIMIT 1", (str(device_code),))
                row = cur.fetchone() or None
            conn.close()
            if row:
                row["last_heartbeat"] = self._normalize_dt(row.get("last_heartbeat"))
                row["created_at"] = self._normalize_dt(row.get("created_at"))
                row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            return row
        except Exception as exc:
            print(f"[DB] get_device_by_code failed: {exc}")
            return None

    def mark_device_heartbeat(self, device_id: int, status: str = "online"):
        try:
            now = _now()
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE devices
                    SET status = %s, last_heartbeat = %s, updated_at = %s
                    WHERE id = %s
                    """,
                    (status, now, now, int(device_id)),
                )
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            return updated
        except Exception as exc:
            print(f"[DB] mark_device_heartbeat failed: {exc}")
            return False

    def create_device(self, payload: dict):
        now = _now()
        device_code = (payload.get("device_code") or f"CAM-{int(now.timestamp())}").strip()
        source = str(payload.get("source") or "").strip()
        if not source:
            raise RuntimeError("device source is required")
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO devices (
                        device_code, name, source, location, zone_name, device_group,
                        status, enabled, risk_score, notes, last_heartbeat, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        device_code,
                        payload.get("name") or device_code,
                        source,
                        payload.get("location") or "",
                        payload.get("zone_name") or "",
                        payload.get("device_group") or "production",
                        payload.get("status") or "offline",
                        1 if payload.get("enabled", True) else 0,
                        int(payload.get("risk_score") or 20),
                        payload.get("notes") or "",
                        now if (payload.get("status") or "offline") == "online" else None,
                        now,
                        now,
                    ),
                )
                device_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("device_created", "device", str(device_id), detail_text=device_code)
            return {"id": device_id, "device_code": device_code}
        except Exception as exc:
            raise RuntimeError(f"create_device failed: {exc}") from exc

    def update_device(self, device_id: int, payload: dict):
        fields = []
        values = []
        allowed = {
            "name",
            "source",
            "location",
            "zone_name",
            "device_group",
            "status",
            "enabled",
            "risk_score",
            "notes",
        }
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        if "status" in payload and payload.get("status") == "online":
            fields.append("last_heartbeat = %s")
            values.append(_now())
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(device_id))
        if not fields:
            return False

        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE devices SET {', '.join(fields)} WHERE id = %s",
                    tuple(values),
                )
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("device_updated", "device", str(device_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_device failed: {exc}")
            return False

    def get_rules(self):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM rules ORDER BY priority DESC, id ASC")
                rows = cur.fetchall() or []
            conn.close()
            for row in rows:
                row["created_at"] = self._normalize_dt(row.get("created_at"))
                row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            return rows
        except Exception as exc:
            print(f"[DB] get_rules failed: {exc}")
            return []

    def create_rule(self, payload: dict):
        now = _now()
        rule_code = (payload.get("rule_code") or f"RULE-{int(now.timestamp())}").strip()
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO rules (
                        rule_code, name, category, severity, condition_summary,
                        camera_scope, zone_name, dwell_seconds, priority, enabled,
                        hit_count, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        rule_code,
                        payload.get("name") or rule_code,
                        payload.get("category") or "ppe",
                        payload.get("severity") or "medium",
                        payload.get("condition_summary") or "Custom rule",
                        payload.get("camera_scope") or "all",
                        payload.get("zone_name") or "",
                        int(payload.get("dwell_seconds") or 0),
                        int(payload.get("priority") or 50),
                        1 if payload.get("enabled", True) else 0,
                        int(payload.get("hit_count") or 0),
                        now,
                        now,
                    ),
                )
                rule_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("rule_created", "rule", str(rule_id), detail_text=rule_code)
            return {"id": rule_id, "rule_code": rule_code}
        except Exception as exc:
            raise RuntimeError(f"create_rule failed: {exc}") from exc

    def update_rule(self, rule_id: int, payload: dict):
        fields = []
        values = []
        allowed = {
            "name",
            "category",
            "severity",
            "condition_summary",
            "camera_scope",
            "zone_name",
            "dwell_seconds",
            "priority",
            "enabled",
            "hit_count",
        }
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(rule_id))
        if not fields:
            return False

        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    f"UPDATE rules SET {', '.join(fields)} WHERE id = %s",
                    tuple(values),
                )
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("rule_updated", "rule", str(rule_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_rule failed: {exc}")
            return False

    def get_incidents(self, limit: int = 100, status: str | None = None):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT ic.*, a.image_path
                    FROM incident_cases ic
                    LEFT JOIN alerts a ON a.id = ic.alert_id
                """
                params = []
                if status:
                    sql += " WHERE ic.status = %s"
                    params.append(status)
                sql += " ORDER BY ic.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
            for row in rows:
                row["created_at"] = self._normalize_dt(row.get("created_at"))
                row["updated_at"] = self._normalize_dt(row.get("updated_at"))
                row["acknowledged_at"] = self._normalize_dt(row.get("acknowledged_at"))
                row["resolved_at"] = self._normalize_dt(row.get("resolved_at"))
                row["last_seen_at"] = self._normalize_dt(row.get("last_seen_at"))
                row["last_notified_at"] = self._normalize_dt(row.get("last_notified_at"))
            return rows
        except Exception as exc:
            print(f"[DB] get_incidents failed: {exc}")
            return []

    def get_detection_review_queue(self, limit: int = 100):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ic.*, a.image_path
                    FROM incident_cases ic
                    LEFT JOIN alerts a ON a.id = ic.alert_id
                    WHERE ic.review_status = 'pending_review'
                    ORDER BY ic.updated_at DESC
                    LIMIT %s
                    """,
                    (int(limit),),
                )
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_detection_review_queue failed: {exc}")
        for row in rows:
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            row["acknowledged_at"] = self._normalize_dt(row.get("acknowledged_at"))
            row["resolved_at"] = self._normalize_dt(row.get("resolved_at"))
            row["last_seen_at"] = self._normalize_dt(row.get("last_seen_at"))
        return rows

    def review_incident_detection(self, incident_id: int, approved: bool, reviewer: str = "", note: str = ""):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                incident = cur.fetchone() or None
                if not incident:
                    conn.close()
                    return None
                alert_id = int(incident.get("alert_id") or 0) if incident.get("alert_id") else None
                review_status = "approved" if approved else "rejected"
                incident_status = "new" if approved else "rejected"
                review_note = f"{reviewer or 'reviewer'}: {note}".strip(": ")
                cur.execute(
                    """
                    UPDATE incident_cases
                    SET review_status = %s,
                        review_note = %s,
                        status = %s,
                        updated_at = %s
                    WHERE id = %s
                    """,
                    (review_status, review_note, incident_status, _now(), int(incident_id)),
                )
                if alert_id:
                    cur.execute(
                        """
                        UPDATE alerts
                        SET review_status = %s,
                            review_note = %s
                        WHERE id = %s
                        """,
                        (review_status, review_note, int(alert_id)),
                    )
                if not approved:
                    cur.execute(
                        """
                        INSERT INTO detection_feedback (
                            alert_id, incident_id, violation_type, detection_confidence, reviewer,
                            feedback_type, note_text, created_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            alert_id,
                            int(incident_id),
                            incident.get("violation_type") or "unknown",
                            float(incident.get("detection_confidence") or 0.0),
                            reviewer or "reviewer",
                            "false_positive",
                            note,
                            _now(),
                        ),
                    )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] review_incident_detection failed: {exc}")
            return None

        if approved:
            self.refresh_incident_suggestion(int(incident_id))
            severity = str(incident.get("severity") or "medium").lower()
            violation_type = str(incident.get("violation_type") or "unknown").lower()
            if violation_type in {"fire", "smoke"} or incident.get("composite_event_type") or severity == "critical":
                self._sync_emergency_plan_for_incident(int(incident_id))
            if severity in {"high", "critical"} or violation_type in {"fire", "smoke", "no_helmet", "no_vest"}:
                self.ensure_training_card_for_incident(int(incident_id), use_llm=False)
            if severity in {"high", "critical"} or int(incident.get("merged_alert_count") or 1) >= 3 or violation_type in {"wandering", "deep_entry", "fire", "smoke"}:
                self.ensure_corrective_action_for_incident(int(incident_id), use_llm=False)
            self.recommend_dispatch_for_incident(int(incident_id))
        self.add_audit_log(
            "incident_detection_reviewed",
            "incident",
            str(incident_id),
            actor_name=reviewer or "reviewer",
            detail_text=f"{'approved' if approved else 'rejected'} | {note}",
        )
        return {
            "incident_id": int(incident_id),
            "review_status": "approved" if approved else "rejected",
            "status": "new" if approved else "rejected",
        }

    def get_detection_feedback(self, limit: int = 100, feedback_type: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT df.*, a.image_path, ic.incident_code, ic.zone_name
                    FROM detection_feedback df
                    LEFT JOIN alerts a ON a.id = df.alert_id
                    LEFT JOIN incident_cases ic ON ic.id = df.incident_id
                """
                params = []
                if feedback_type:
                    sql += " WHERE df.feedback_type = %s"
                    params.append(feedback_type)
                sql += " ORDER BY df.created_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_detection_feedback failed: {exc}")
        for row in rows:
            row["created_at"] = self._normalize_dt(row.get("created_at"))
        return rows

    def get_detection_feedback_stats(self):
        stats = {
            "total_feedback": 0,
            "false_positive_total": 0,
            "by_type": [],
            "by_confidence_band": [],
            "review_queue_total": 0,
        }
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS total FROM detection_feedback")
                stats["total_feedback"] = int((cur.fetchone() or {}).get("total") or 0)
                cur.execute("SELECT COUNT(*) AS total FROM detection_feedback WHERE feedback_type = 'false_positive'")
                stats["false_positive_total"] = int((cur.fetchone() or {}).get("total") or 0)
                cur.execute(
                    """
                    SELECT violation_type, COUNT(*) AS total, ROUND(AVG(detection_confidence), 3) AS avg_confidence
                    FROM detection_feedback
                    GROUP BY violation_type
                    ORDER BY total DESC
                    """
                )
                stats["by_type"] = [
                    {
                        "violation_type": row.get("violation_type") or "unknown",
                        "total": int(row.get("total") or 0),
                        "avg_confidence": float(row.get("avg_confidence") or 0.0),
                    }
                    for row in (cur.fetchall() or [])
                ]
                cur.execute(
                    """
                    SELECT
                        SUM(CASE WHEN detection_confidence < 0.5 THEN 1 ELSE 0 END) AS below_50,
                        SUM(CASE WHEN detection_confidence >= 0.5 AND detection_confidence < 0.7 THEN 1 ELSE 0 END) AS between_50_70,
                        SUM(CASE WHEN detection_confidence >= 0.7 AND detection_confidence < 0.85 THEN 1 ELSE 0 END) AS between_70_85,
                        SUM(CASE WHEN detection_confidence >= 0.85 THEN 1 ELSE 0 END) AS above_85
                    FROM detection_feedback
                    """
                )
                band_row = cur.fetchone() or {}
                stats["by_confidence_band"] = [
                    {"band": "<0.50", "total": int(band_row.get("below_50") or 0)},
                    {"band": "0.50-0.70", "total": int(band_row.get("between_50_70") or 0)},
                    {"band": "0.70-0.85", "total": int(band_row.get("between_70_85") or 0)},
                    {"band": ">=0.85", "total": int(band_row.get("above_85") or 0)},
                ]
                cur.execute("SELECT COUNT(*) AS total FROM incident_cases WHERE review_status = 'pending_review'")
                stats["review_queue_total"] = int((cur.fetchone() or {}).get("total") or 0)
            conn.close()
        except Exception as exc:
            print(f"[DB] get_detection_feedback_stats failed: {exc}")
        return stats

    def create_retraining_batch(self, batch_type: str = "false_positive", limit: int = 50, note_text: str = ""):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT df.id, df.violation_type, df.alert_id, df.incident_id, df.detection_confidence
                    FROM detection_feedback df
                    WHERE df.feedback_type = %s
                    ORDER BY df.created_at DESC
                    LIMIT %s
                """
                cur.execute(sql, (batch_type, int(limit)))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] create_retraining_batch failed to load samples: {exc}")
            return None
        if not rows:
            return None

        sample_ids = [int(row["id"]) for row in rows]
        distribution = {}
        for row in rows:
            key = row.get("violation_type") or "unknown"
            distribution[key] = distribution.get(key, 0) + 1
        now = _now()
        batch_code = f"RTB-{now.strftime('%Y%m%d%H%M%S')}-{len(sample_ids):03d}"
        payload_note = note_text or f"{batch_type} feedback batch prepared for model retraining review."
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO retraining_batches (
                        batch_code, batch_type, sample_count, violation_distribution_json,
                        sample_ids_json, note_text, status, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        batch_code,
                        batch_type,
                        len(sample_ids),
                        json.dumps(distribution, ensure_ascii=False),
                        json.dumps(sample_ids, ensure_ascii=False),
                        payload_note,
                        "prepared",
                        now,
                        now,
                    ),
                )
                batch_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("retraining_batch_created", "retraining_batch", str(batch_id), detail_text=batch_code)
            return {
                "id": batch_id,
                "batch_code": batch_code,
                "batch_type": batch_type,
                "sample_count": len(sample_ids),
                "distribution": distribution,
            }
        except Exception as exc:
            print(f"[DB] create_retraining_batch failed to save batch: {exc}")
            return None

    def get_retraining_batches(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM retraining_batches"
                params = []
                if status:
                    sql += " WHERE status = %s"
                    params.append(status)
                sql += " ORDER BY updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_retraining_batches failed: {exc}")
        for row in rows:
            try:
                row["violation_distribution"] = json.loads(row.get("violation_distribution_json") or "{}")
            except Exception:
                row["violation_distribution"] = {}
            row["sample_ids"] = self._json_loads_list(row.get("sample_ids_json"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def get_model_optimization_report(self):
        report = {
            "generated_at": _now().strftime("%Y-%m-%d %H:%M:%S"),
            "top_false_positive_types": [],
            "sample_augmentation_targets": [],
            "threshold_recommendations": [],
            "pipeline_recommendations": [],
            "next_training_focus": [],
        }

        try:
            feedback_stats = self.get_detection_feedback_stats()
            feedback_rows = self.get_detection_feedback(limit=300, feedback_type="false_positive")
            incident_rows = self.get_incidents(limit=300)
        except Exception as exc:
            print(f"[DB] get_model_optimization_report preload failed: {exc}")
            return report

        by_type = feedback_stats.get("by_type", [])
        review_queue_total = int(feedback_stats.get("review_queue_total") or 0)
        conf_bands = {item.get("band"): int(item.get("total") or 0) for item in feedback_stats.get("by_confidence_band", [])}

        report["top_false_positive_types"] = [
            {
                "violation_type": row.get("violation_type") or "unknown",
                "false_positive_total": int(row.get("total") or 0),
                "avg_confidence": float(row.get("avg_confidence") or 0.0),
            }
            for row in by_type[:5]
        ]

        for row in by_type[:5]:
            violation_type = row.get("violation_type") or "unknown"
            total = int(row.get("total") or 0)
            avg_conf = float(row.get("avg_confidence") or 0.0)
            action = "expand hard-negative mining"
            if avg_conf >= 0.82:
                action = "increase boundary examples and tighten classification threshold"
            elif avg_conf >= 0.65:
                action = "add ambiguous scene samples and tune review threshold"
            report["sample_augmentation_targets"].append(
                {
                    "violation_type": violation_type,
                    "priority": "high" if total >= 8 else ("medium" if total >= 4 else "watch"),
                    "suggested_samples": max(20, total * 8),
                    "focus": action,
                }
            )

        if conf_bands.get(">=0.85", 0) >= 3:
            report["threshold_recommendations"].append(
                {
                    "scope": "high_confidence_false_positives",
                    "recommendation": "Raise auto-approve threshold or require secondary rule validation for top false-positive classes.",
                    "evidence": f"{conf_bands.get('>=0.85', 0)} rejected samples were above 0.85 confidence.",
                }
            )
        if conf_bands.get("0.50-0.70", 0) + conf_bands.get("0.70-0.85", 0) >= 5:
            report["threshold_recommendations"].append(
                {
                    "scope": "mid_confidence_band",
                    "recommendation": "Keep these classes in human review and consider class-specific review thresholds.",
                    "evidence": f"{conf_bands.get('0.50-0.70', 0) + conf_bands.get('0.70-0.85', 0)} rejected samples fell into the mid-confidence band.",
                }
            )
        if not report["threshold_recommendations"]:
            report["threshold_recommendations"].append(
                {
                    "scope": "global_threshold",
                    "recommendation": "Current review thresholds look acceptable; prioritize data enrichment over aggressive threshold changes.",
                    "evidence": "No dominant confidence-band failure pattern detected.",
                }
            )

        pending_review_by_type = {}
        for row in incident_rows:
            if str(row.get("review_status") or "") != "pending_review":
                continue
            key = row.get("violation_type") or "unknown"
            pending_review_by_type[key] = pending_review_by_type.get(key, 0) + 1

        if review_queue_total >= 8:
            report["pipeline_recommendations"].append(
                {
                    "category": "review_load",
                    "recommendation": "Review queue is building up; add class-specific auto-approval or assign more human reviewers during hot hours.",
                    "evidence": f"Pending review queue currently contains {review_queue_total} incidents.",
                }
            )
        if pending_review_by_type:
            top_pending = sorted(pending_review_by_type.items(), key=lambda item: item[1], reverse=True)[:3]
            report["pipeline_recommendations"].append(
                {
                    "category": "class_specific_review",
                    "recommendation": "Prioritize reviewer guidance and threshold tuning for classes with the most pending items.",
                    "evidence": ", ".join([f"{name}:{count}" for name, count in top_pending]),
                }
            )

        false_positive_zone_counter = {}
        note_keywords = {"reflection": 0, "occlusion": 0, "lighting": 0, "blur": 0}
        for row in feedback_rows:
            zone_name = row.get("zone_name") or "Main Workshop"
            false_positive_zone_counter[zone_name] = false_positive_zone_counter.get(zone_name, 0) + 1
            note = str(row.get("note_text") or "").lower()
            if "reflect" in note:
                note_keywords["reflection"] += 1
            if "occlu" in note or "遮挡" in note:
                note_keywords["occlusion"] += 1
            if "light" in note or "光" in note:
                note_keywords["lighting"] += 1
            if "blur" in note or "模糊" in note:
                note_keywords["blur"] += 1

        if false_positive_zone_counter:
            top_zone, top_zone_total = sorted(false_positive_zone_counter.items(), key=lambda item: item[1], reverse=True)[0]
            report["pipeline_recommendations"].append(
                {
                    "category": "scene_bias",
                    "recommendation": "Collect additional hard negatives and scene-balanced samples from the top false-positive zone.",
                    "evidence": f"{top_zone} produced {top_zone_total} false-positive feedback records.",
                }
            )

        ranked_keywords = [item for item in sorted(note_keywords.items(), key=lambda item: item[1], reverse=True) if item[1] > 0]
        if ranked_keywords:
            dominant_keyword, dominant_count = ranked_keywords[0]
            keyword_to_focus = {
                "reflection": "Add reflective-surface negatives and tune preprocessing for glare-heavy scenes.",
                "occlusion": "Add partial-occlusion positives/negatives and consider temporal confirmation strengthening.",
                "lighting": "Add day/night and backlight-balanced samples; review exposure-sensitive thresholds.",
                "blur": "Add motion-blur samples and consider minimum persistence before alert creation.",
            }
            report["pipeline_recommendations"].append(
                {
                    "category": "error_pattern",
                    "recommendation": keyword_to_focus.get(dominant_keyword, "Add targeted hard negatives for dominant scene artifacts."),
                    "evidence": f"{dominant_keyword} appeared in {dominant_count} reviewer notes.",
                }
            )

        for row in report["sample_augmentation_targets"][:3]:
            report["next_training_focus"].append(
                {
                    "violation_type": row["violation_type"],
                    "target_samples": row["suggested_samples"],
                    "priority": row["priority"],
                    "plan": f"Add {row['suggested_samples']} targeted samples for {row['violation_type']} and re-evaluate class threshold after retraining.",
                }
            )

        if not report["next_training_focus"]:
            report["next_training_focus"].append(
                {
                    "violation_type": "global",
                    "target_samples": 0,
                    "priority": "watch",
                    "plan": "Continue collecting review feedback until a stable error pattern emerges.",
                }
            )
        return report

    def create_training_plan_draft(self, source_batch_id: int | None = None):
        report = self.get_model_optimization_report()
        batch = None
        if source_batch_id is not None:
            for row in self.get_retraining_batches(limit=200):
                if int(row.get("id") or 0) == int(source_batch_id):
                    batch = row
                    break
        if batch is None:
            batches = self.get_retraining_batches(limit=1)
            batch = batches[0] if batches else None

        focus_items = report.get("next_training_focus", [])[:3]
        augmentation_targets = report.get("sample_augmentation_targets", [])[:3]
        top_false_positive = report.get("top_false_positive_types", [])[:3]

        stage_1_targets = [
            {
                "violation_type": item.get("violation_type") or "unknown",
                "target_samples": int(item.get("target_samples") or item.get("suggested_samples") or 0),
                "priority": item.get("priority") or "watch",
            }
            for item in (focus_items or augmentation_targets)
        ]
        if not stage_1_targets:
            stage_1_targets = [{"violation_type": "global", "target_samples": 30, "priority": "watch"}]

        threshold_notes = [item.get("recommendation") for item in report.get("threshold_recommendations", []) if item.get("recommendation")]
        pipeline_notes = [item.get("recommendation") for item in report.get("pipeline_recommendations", []) if item.get("recommendation")]

        stages = [
            {
                "stage": "data_preparation",
                "goal": "Collect targeted hard negatives and ambiguous samples for dominant false-positive classes.",
                "targets": stage_1_targets,
            },
            {
                "stage": "threshold_tuning",
                "goal": "Adjust review and auto-approve thresholds for classes with concentrated false positives.",
                "actions": threshold_notes[:3] or ["Review current thresholds after adding new data."],
            },
            {
                "stage": "validation",
                "goal": "Run class-wise validation focusing on false-positive reduction without harming recall.",
                "checks": [
                    "Compare false-positive rate before and after retraining.",
                    "Re-check high-risk classes under difficult lighting and occlusion scenes.",
                    "Verify review-queue volume decreases after threshold updates.",
                ],
            },
        ]
        metrics = {
            "target_false_positive_reduction": ">=20%",
            "target_review_queue_reduction": ">=15%",
            "target_high_confidence_false_positive_reduction": ">=30%",
            "focus_classes": [item.get("violation_type") or "unknown" for item in top_false_positive] or ["global"],
        }
        objective_text = (
            "Reduce false positives in dominant classes while preserving operational recall, "
            "and lower manual review pressure through targeted data enrichment and threshold tuning."
        )
        note_text = ""
        if batch:
            note_text = f"Source batch: {batch.get('batch_code') or ''}; sample_count: {int(batch.get('sample_count') or 0)}."
        now = _now()
        plan_code = f"TPL-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
        title = "Detection Model Improvement Plan"
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO training_plan_drafts (
                        plan_code, source_batch_id, title, status, objective_text, stages_json,
                        metrics_json, note_text, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        plan_code,
                        int(batch["id"]) if batch and batch.get("id") else None,
                        title,
                        "draft",
                        objective_text,
                        json.dumps(stages, ensure_ascii=False),
                        json.dumps(metrics, ensure_ascii=False),
                        note_text,
                        now,
                        now,
                    ),
                )
                plan_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("training_plan_draft_created", "training_plan_draft", str(plan_id), detail_text=plan_code)
            return {
                "id": plan_id,
                "plan_code": plan_code,
                "title": title,
                "source_batch_id": int(batch["id"]) if batch and batch.get("id") else None,
                "objective_text": objective_text,
                "stages": stages,
                "metrics": metrics,
                "note_text": note_text,
            }
        except Exception as exc:
            print(f"[DB] create_training_plan_draft failed: {exc}")
            return None

    def get_training_plan_drafts(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT tpd.*, rb.batch_code
                    FROM training_plan_drafts tpd
                    LEFT JOIN retraining_batches rb ON rb.id = tpd.source_batch_id
                """
                params = []
                if status:
                    sql += " WHERE tpd.status = %s"
                    params.append(status)
                sql += " ORDER BY tpd.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_training_plan_drafts failed: {exc}")
        for row in rows:
            row["stages"] = self._json_loads_list(row.get("stages_json"))
            try:
                row["metrics"] = json.loads(row.get("metrics_json") or "{}")
            except Exception:
                row["metrics"] = {}
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def create_sample_collection_tasks(self, source_plan_id: int | None = None):
        plan = None
        plans = self.get_training_plan_drafts(limit=200)
        if source_plan_id is not None:
            for row in plans:
                if int(row.get("id") or 0) == int(source_plan_id):
                    plan = row
                    break
        if plan is None and plans:
            plan = plans[0]
        if not plan:
            return {"created": 0, "tasks": []}

        stages = plan.get("stages") or []
        data_stage = next((stage for stage in stages if stage.get("stage") == "data_preparation"), {}) or {}
        targets = data_stage.get("targets") or []
        if not targets:
            return {"created": 0, "tasks": []}

        zone_profiles = self.get_zone_profiles()
        top_zones = [row.get("zone_name") or "Main Workshop" for row in zone_profiles[:3]] or ["Main Workshop"]
        created = []
        now = _now()
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                for index, target in enumerate(targets, start=1):
                    violation_type = str(target.get("violation_type") or "unknown")
                    zone_name = top_zones[min(index - 1, len(top_zones) - 1)]
                    scene_focus = {
                        "no_helmet": "backlight, side view, crowd overlap",
                        "no_vest": "partial body, low contrast, production line motion",
                        "wandering": "long stay, repeated path, edge occlusion",
                        "deep_entry": "far depth, narrow aisle, strong perspective",
                    }.get(violation_type, "hard negatives, difficult lighting, occlusion")
                    task_code = f"SMP-{now.strftime('%Y%m%d%H%M%S')}-{index:03d}"
                    cur.execute(
                        """
                        SELECT id FROM sample_collection_tasks
                        WHERE source_plan_id <=> %s AND violation_type = %s AND zone_name = %s AND status IN ('open', 'in_progress')
                        LIMIT 1
                        """,
                        (int(plan["id"]) if plan.get("id") else None, violation_type, zone_name),
                    )
                    if cur.fetchone():
                        continue
                    checklist = (
                        f"1. Collect {int(target.get('target_samples') or 0)} samples for {violation_type}.\n"
                        f"2. Cover scene focus: {scene_focus}.\n"
                        f"3. Include at least one hard-negative sequence from {zone_name}.\n"
                        "4. Mark whether samples are positive, ambiguous, or false-positive hard negatives."
                    )
                    cur.execute(
                        """
                        INSERT INTO sample_collection_tasks (
                            task_code, source_plan_id, violation_type, zone_name, scene_focus, target_samples,
                            collected_samples, status, priority, assignee, checklist_text, note_text, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            task_code,
                            int(plan["id"]) if plan.get("id") else None,
                            violation_type,
                            zone_name,
                            scene_focus,
                            int(target.get("target_samples") or 0),
                            0,
                            "open",
                            target.get("priority") or "medium",
                            "Data Collector",
                            checklist,
                            f"Auto-generated from training plan {plan.get('plan_code') or ''}",
                            now,
                            now,
                        ),
                    )
                    created.append(
                        {
                            "task_code": task_code,
                            "violation_type": violation_type,
                            "zone_name": zone_name,
                            "target_samples": int(target.get("target_samples") or 0),
                        }
                    )
            conn.commit()
            conn.close()
            self.add_audit_log("sample_collection_tasks_created", "training_plan_draft", str(plan.get("id") or "0"), detail_text=str(len(created)))
        except Exception as exc:
            print(f"[DB] create_sample_collection_tasks failed: {exc}")
            return {"created": 0, "tasks": []}
        return {"created": len(created), "tasks": created, "source_plan_id": int(plan.get('id') or 0)}

    def get_sample_collection_tasks(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT sct.*, tpd.plan_code
                    FROM sample_collection_tasks sct
                    LEFT JOIN training_plan_drafts tpd ON tpd.id = sct.source_plan_id
                """
                params = []
                if status:
                    sql += " WHERE sct.status = %s"
                    params.append(status)
                sql += " ORDER BY sct.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_sample_collection_tasks failed: {exc}")
        for row in rows:
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def update_sample_collection_task(self, task_id: int, payload: dict):
        fields = []
        values = []
        allowed = {"collected_samples", "status", "priority", "assignee", "checklist_text", "note_text"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(task_id))
        if not fields:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(f"UPDATE sample_collection_tasks SET {', '.join(fields)} WHERE id = %s", tuple(values))
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("sample_collection_task_updated", "sample_collection_task", str(task_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_sample_collection_task failed: {exc}")
            return False

    def create_experiment_record(self, payload: dict):
        now = _now()
        experiment_code = f"EXP-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
        metrics = {
            "precision_before": float(payload.get("precision_before") or 0.0),
            "precision_after": float(payload.get("precision_after") or 0.0),
            "recall_before": float(payload.get("recall_before") or 0.0),
            "recall_after": float(payload.get("recall_after") or 0.0),
            "map50_before": float(payload.get("map50_before") or 0.0),
            "map50_after": float(payload.get("map50_after") or 0.0),
            "false_positive_rate_before": float(payload.get("false_positive_rate_before") or 0.0),
            "false_positive_rate_after": float(payload.get("false_positive_rate_after") or 0.0),
        }
        delta_fp = metrics["false_positive_rate_before"] - metrics["false_positive_rate_after"]
        delta_map = metrics["map50_after"] - metrics["map50_before"]
        conclusion = (
            f"False-positive rate changed by {delta_fp:.3f}; mAP50 changed by {delta_map:.3f}. "
            "Use this record to compare training rounds and justify model iteration results."
        )
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO experiment_records (
                        experiment_code, name, baseline_model, candidate_model, source_plan_id, dataset_scope,
                        metrics_json, conclusion_text, status, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        experiment_code,
                        payload.get("name") or "Model iteration experiment",
                        payload.get("baseline_model") or "baseline",
                        payload.get("candidate_model") or "candidate",
                        int(payload.get("source_plan_id")) if payload.get("source_plan_id") is not None else None,
                        payload.get("dataset_scope") or "validation split",
                        json.dumps(metrics, ensure_ascii=False),
                        conclusion,
                        payload.get("status") or "completed",
                        now,
                        now,
                    ),
                )
                experiment_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("experiment_record_created", "experiment_record", str(experiment_id), detail_text=experiment_code)
            return {
                "id": experiment_id,
                "experiment_code": experiment_code,
                "conclusion_text": conclusion,
                "metrics": metrics,
                "source_plan_id": int(payload.get("source_plan_id")) if payload.get("source_plan_id") is not None else None,
            }
        except Exception as exc:
            print(f"[DB] create_experiment_record failed: {exc}")
            return None

    def get_experiment_records(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM experiment_records"
                params = []
                if status:
                    sql += " WHERE status = %s"
                    params.append(status)
                sql += " ORDER BY updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_experiment_records failed: {exc}")
        for row in rows:
            try:
                row["metrics"] = json.loads(row.get("metrics_json") or "{}")
            except Exception:
                row["metrics"] = {}
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def _get_experiment_record(self, experiment_id: int) -> dict | None:
        records = self.get_experiment_records(limit=500)
        return next((row for row in records if int(row.get("id") or 0) == int(experiment_id)), None)

    def _get_latest_experiment_for_model(self, model_key: str) -> dict | None:
        records = self.get_experiment_records(limit=500)
        for row in records:
            if str(row.get("candidate_model") or "").strip() == str(model_key):
                return row
        return None

    def upsert_model_version(self, payload: dict):
        now = _now()
        model_key = str(payload.get("model_key") or "").strip()
        if not model_key:
            return None
        version_code = str(payload.get("version_code") or f"MV-{model_key}").strip()
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM model_versions WHERE model_key = %s LIMIT 1", (model_key,))
                existing = cur.fetchone() or None
                if payload.get("status") == "active":
                    cur.execute("UPDATE model_versions SET status = 'candidate', updated_at = %s WHERE status = 'active'", (now,))
                if existing:
                    cur.execute(
                        """
                        UPDATE model_versions
                        SET version_code = %s,
                            name = %s,
                            model_path = %s,
                            backbone_tag = %s,
                            status = %s,
                            metric_map50 = %s,
                            metric_precision = %s,
                            metric_recall = %s,
                            note_text = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (
                            version_code,
                            payload.get("name") or model_key,
                            payload.get("model_path") or "",
                            payload.get("backbone_tag") or "",
                            payload.get("status") or existing.get("status") or "candidate",
                            float(payload.get("metric_map50") or existing.get("metric_map50") or 0.0),
                            float(payload.get("metric_precision") or existing.get("metric_precision") or 0.0),
                            float(payload.get("metric_recall") or existing.get("metric_recall") or 0.0),
                            payload.get("note_text") or existing.get("note_text") or "",
                            now,
                            int(existing["id"]),
                        ),
                    )
                    version_id = int(existing["id"])
                else:
                    cur.execute(
                        """
                        INSERT INTO model_versions (
                            version_code, model_key, name, model_path, backbone_tag, status,
                            metric_map50, metric_precision, metric_recall, note_text, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            version_code,
                            model_key,
                            payload.get("name") or model_key,
                            payload.get("model_path") or "",
                            payload.get("backbone_tag") or "",
                            payload.get("status") or "candidate",
                            float(payload.get("metric_map50") or 0.0),
                            float(payload.get("metric_precision") or 0.0),
                            float(payload.get("metric_recall") or 0.0),
                            payload.get("note_text") or "",
                            now,
                            now,
                        ),
                    )
                    version_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("model_version_upserted", "model_version", str(version_id), detail_text=model_key)
            return {"id": version_id, "model_key": model_key, "version_code": version_code}
        except Exception as exc:
            print(f"[DB] upsert_model_version failed: {exc}")
            return None

    def get_model_versions(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM model_versions"
                params = []
                if status:
                    sql += " WHERE status = %s"
                    params.append(status)
                sql += " ORDER BY updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_model_versions failed: {exc}")
        for row in rows:
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def set_active_model_version(self, model_key: str):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("UPDATE model_versions SET status = 'candidate', updated_at = %s WHERE status = 'active'", (_now(),))
                cur.execute(
                    "UPDATE model_versions SET status = 'active', updated_at = %s WHERE model_key = %s",
                    (_now(), str(model_key)),
                )
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("model_version_activated", "model_version", str(model_key), detail_text=model_key)
            return updated
        except Exception as exc:
            print(f"[DB] set_active_model_version failed: {exc}")
            return False

    def get_experiment_comparison_summary(self, limit: int = 50):
        experiments = self.get_experiment_records(limit=limit)
        summary = {
            "total_experiments": len(experiments),
            "avg_map50_gain": 0.0,
            "avg_precision_gain": 0.0,
            "avg_recall_gain": 0.0,
            "avg_false_positive_reduction": 0.0,
            "best_iteration": None,
            "latest_iteration": None,
            "ranked_iterations": [],
        }
        if not experiments:
            return summary

        map_gains = []
        precision_gains = []
        recall_gains = []
        fp_reductions = []
        ranked = []
        for row in experiments:
            metrics = row.get("metrics") or {}
            map_gain = float(metrics.get("map50_after") or 0.0) - float(metrics.get("map50_before") or 0.0)
            precision_gain = float(metrics.get("precision_after") or 0.0) - float(metrics.get("precision_before") or 0.0)
            recall_gain = float(metrics.get("recall_after") or 0.0) - float(metrics.get("recall_before") or 0.0)
            fp_reduction = float(metrics.get("false_positive_rate_before") or 0.0) - float(metrics.get("false_positive_rate_after") or 0.0)
            score = round(map_gain * 0.45 + precision_gain * 0.2 + recall_gain * 0.15 + fp_reduction * 0.2, 4)
            ranked_item = {
                "experiment_code": row.get("experiment_code") or "",
                "name": row.get("name") or "",
                "baseline_model": row.get("baseline_model") or "",
                "candidate_model": row.get("candidate_model") or "",
                "map50_gain": round(map_gain, 4),
                "precision_gain": round(precision_gain, 4),
                "recall_gain": round(recall_gain, 4),
                "false_positive_reduction": round(fp_reduction, 4),
                "score": score,
                "updated_at": row.get("updated_at"),
            }
            ranked.append(ranked_item)
            map_gains.append(map_gain)
            precision_gains.append(precision_gain)
            recall_gains.append(recall_gain)
            fp_reductions.append(fp_reduction)

        ranked.sort(key=lambda item: (-item["score"], item["experiment_code"]))
        summary["avg_map50_gain"] = round(sum(map_gains) / len(map_gains), 4)
        summary["avg_precision_gain"] = round(sum(precision_gains) / len(precision_gains), 4)
        summary["avg_recall_gain"] = round(sum(recall_gains) / len(recall_gains), 4)
        summary["avg_false_positive_reduction"] = round(sum(fp_reductions) / len(fp_reductions), 4)
        summary["best_iteration"] = ranked[0]
        summary["latest_iteration"] = ranked[0]
        latest_sorted = sorted(ranked, key=lambda item: item.get("updated_at") or "", reverse=True)
        if latest_sorted:
            summary["latest_iteration"] = latest_sorted[0]
        for item in ranked:
            item["updated_at"] = self._normalize_dt(item.get("updated_at"))
        if summary["best_iteration"]:
            summary["best_iteration"]["updated_at"] = self._normalize_dt(summary["best_iteration"].get("updated_at"))
        if summary["latest_iteration"]:
            summary["latest_iteration"]["updated_at"] = self._normalize_dt(summary["latest_iteration"].get("updated_at"))
        summary["ranked_iterations"] = ranked[:10]
        return summary

    def create_data_quality_check(self, source_plan_id: int | None = None):
        plan = None
        plans = self.get_training_plan_drafts(limit=200)
        if source_plan_id is not None:
            for row in plans:
                if int(row.get("id") or 0) == int(source_plan_id):
                    plan = row
                    break
        if plan is None and plans:
            plan = plans[0]
        tasks = self.get_sample_collection_tasks(limit=300)
        if plan:
            tasks = [row for row in tasks if int(row.get("source_plan_id") or 0) == int(plan.get("id") or 0)]
        total_samples = sum(int(row.get("target_samples") or 0) for row in tasks)
        labeled_samples = sum(int(row.get("collected_samples") or 0) for row in tasks)
        hard_negative_samples = sum(int(row.get("collected_samples") or 0) for row in tasks if "hard-negative" in str(row.get("checklist_text") or "").lower() or "hard negative" in str(row.get("checklist_text") or "").lower())
        completion_ratio = (labeled_samples / total_samples) if total_samples else 0.0
        zone_diversity = len({str(row.get("zone_name") or "").strip() for row in tasks if str(row.get("zone_name") or "").strip()})
        completed_tasks = sum(1 for row in tasks if str(row.get("status") or "") in {"completed", "closed"})
        completion_task_ratio = (completed_tasks / len(tasks)) if tasks else 0.0
        hard_negative_ratio = (hard_negative_samples / labeled_samples) if labeled_samples else 0.0
        coverage_score = min(
            100.0,
            round(
                completion_ratio * 45
                + completion_task_ratio * 20
                + min(zone_diversity, 4) * 7
                + min(hard_negative_ratio, 0.3) * 40,
                2,
            ),
        )
        checklist = [
            {"item": "sample_volume", "passed": labeled_samples >= max(20, int(total_samples * 0.8)) if total_samples else False, "detail": f"{labeled_samples}/{total_samples} collected"},
            {"item": "class_coverage", "passed": len(tasks) >= 2, "detail": f"{len(tasks)} collection tasks linked"},
            {"item": "hard_negative_coverage", "passed": hard_negative_samples >= max(10, int(max(labeled_samples, 1) * 0.12)) if total_samples else False, "detail": f"{hard_negative_samples} hard-negative tagged samples"},
            {"item": "zone_diversity", "passed": zone_diversity >= 2, "detail": f"{zone_diversity} distinct zones covered"},
            {"item": "task_completion", "passed": completion_task_ratio >= 0.6 if tasks else False, "detail": f"{completed_tasks}/{len(tasks)} tasks completed"},
            {"item": "plan_binding", "passed": bool(plan), "detail": f"source plan: {plan.get('plan_code') if plan else 'none'}"},
        ]
        status = "ready" if all(item["passed"] for item in checklist[:5]) else "needs_more_data"
        summary_text = (
            f"Collected {labeled_samples} / {total_samples} target samples; "
            f"coverage score {coverage_score}; zones {zone_diversity}; completed tasks {completed_tasks}/{len(tasks)}; status {status}."
        )
        now = _now()
        check_code = f"DQC-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO data_quality_checks (
                        check_code, source_plan_id, scope_name, status, total_samples, labeled_samples,
                        hard_negative_samples, coverage_score, checklist_json, summary_text, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        check_code,
                        int(plan["id"]) if plan and plan.get("id") else None,
                        plan.get("title") if plan else "training data scope",
                        status,
                        int(total_samples),
                        int(labeled_samples),
                        int(hard_negative_samples),
                        float(coverage_score),
                        json.dumps(checklist, ensure_ascii=False),
                        summary_text,
                        now,
                        now,
                    ),
                )
                check_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("data_quality_check_created", "data_quality_check", str(check_id), detail_text=check_code)
            return {
                "id": check_id,
                "check_code": check_code,
                "status": status,
                "coverage_score": coverage_score,
                "summary_text": summary_text,
                "checklist": checklist,
            }
        except Exception as exc:
            print(f"[DB] create_data_quality_check failed: {exc}")
            return None

    def _get_data_quality_check(self, check_id: int) -> dict | None:
        checks = self.get_data_quality_checks(limit=500)
        return next((row for row in checks if int(row.get("id") or 0) == int(check_id)), None)

    def _get_latest_data_quality_check_for_plan(self, source_plan_id: int) -> dict | None:
        checks = self.get_data_quality_checks(limit=500)
        for row in checks:
            if int(row.get("source_plan_id") or 0) == int(source_plan_id):
                return row
        return None

    def get_data_quality_checks(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT dqc.*, tpd.plan_code
                    FROM data_quality_checks dqc
                    LEFT JOIN training_plan_drafts tpd ON tpd.id = dqc.source_plan_id
                """
                params = []
                if status:
                    sql += " WHERE dqc.status = %s"
                    params.append(status)
                sql += " ORDER BY dqc.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_data_quality_checks failed: {exc}")
        for row in rows:
            row["checklist"] = self._json_loads_list(row.get("checklist_json"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def create_model_release_review(
        self,
        model_key: str,
        experiment_record_id: int | None = None,
        data_quality_check_id: int | None = None,
    ):
        versions = self.get_model_versions(limit=200)
        version = next((row for row in versions if str(row.get("model_key") or "") == str(model_key)), None)
        if not version:
            return None
        experiment = self._get_experiment_record(int(experiment_record_id)) if experiment_record_id is not None else self._get_latest_experiment_for_model(model_key)
        latest_check = self._get_data_quality_check(int(data_quality_check_id)) if data_quality_check_id is not None else None
        if not experiment:
            return None
        if str(experiment.get("candidate_model") or "").strip() not in {str(model_key), str(version.get("name") or "").strip()}:
            return None
        source_plan_id = int(experiment.get("source_plan_id") or 0) if experiment.get("source_plan_id") is not None else 0
        if latest_check is None and source_plan_id:
            latest_check = self._get_latest_data_quality_check_for_plan(source_plan_id)
        if data_quality_check_id is not None and not latest_check:
            return None
        if latest_check and source_plan_id and int(latest_check.get("source_plan_id") or 0) != source_plan_id:
            return None
        metrics = experiment.get("metrics") if experiment else {}
        fp_reduction = float(metrics.get("false_positive_rate_before") or 0.0) - float(metrics.get("false_positive_rate_after") or 0.0)
        map_gain = float(metrics.get("map50_after") or 0.0) - float(metrics.get("map50_before") or 0.0)
        checklist = [
            {"item": "data_quality_ready", "passed": bool(latest_check and str(latest_check.get("status") or "") == "ready"), "detail": latest_check.get("summary_text") if latest_check else "no data quality check"},
            {"item": "map_gain_positive", "passed": map_gain >= 0, "detail": f"map50 gain {map_gain:.4f}"},
            {"item": "false_positive_reduced", "passed": fp_reduction >= 0, "detail": f"false-positive reduction {fp_reduction:.4f}"},
            {"item": "model_path_exists", "passed": bool(version.get("model_path")) and os.path.exists(str(version.get("model_path") or "")), "detail": version.get("model_path") or "missing path"},
        ]
        decision = "pending"
        summary_text = (
            f"Release review for {version.get('name') or model_key}: awaiting explicit reviewer decision; "
            f"map50 gain {map_gain:.4f}; false-positive reduction {fp_reduction:.4f}."
        )
        now = _now()
        review_code = f"MRV-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO model_release_reviews (
                        review_code, model_version_id, experiment_record_id, data_quality_check_id, reviewer,
                        decision, checklist_json, summary_text, created_at, updated_at, decided_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        review_code,
                        int(version["id"]),
                        int(experiment["id"]) if experiment and experiment.get("id") else None,
                        int(latest_check["id"]) if latest_check and latest_check.get("id") else None,
                        "",
                        decision,
                        json.dumps(checklist, ensure_ascii=False),
                        summary_text,
                        now,
                        now,
                        None,
                    ),
                )
                review_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("model_release_review_created", "model_release_review", str(review_id), detail_text=review_code)
            return {"id": review_id, "review_code": review_code, "decision": decision, "summary_text": summary_text, "checklist": checklist}
        except Exception as exc:
            print(f"[DB] create_model_release_review failed: {exc}")
            return None

    def decide_model_release_review(self, review_id: int, decision: str, reviewer: str = "", note: str = ""):
        decision = str(decision or "").strip().lower()
        if decision not in {"approved", "rejected"}:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM model_release_reviews WHERE id = %s", (int(review_id),))
                row = cur.fetchone() or None
                if not row:
                    conn.close()
                    return False
                checklist = self._json_loads_list(row.get("checklist_json"))
                if decision == "approved" and any(not bool(item.get("passed")) for item in checklist):
                    conn.close()
                    return False
                summary_text = str(row.get("summary_text") or "")
                if note:
                    summary_text = f"{summary_text} Note: {note}"
                cur.execute(
                    """
                    UPDATE model_release_reviews
                    SET reviewer = %s,
                        decision = %s,
                        summary_text = %s,
                        updated_at = %s,
                        decided_at = %s
                    WHERE id = %s
                    """,
                    (reviewer, decision, summary_text, _now(), _now(), int(review_id)),
                )
                model_version_id = int(row.get("model_version_id") or 0)
            conn.commit()
            conn.close()
            if decision == "approved" and model_version_id:
                versions = self.get_model_versions(limit=200)
                active_before = next((item for item in versions if str(item.get("status") or "") == "active"), None)
                version = next((item for item in versions if int(item.get("id") or 0) == model_version_id), None)
                if version:
                    self.set_active_model_version(version.get("model_key") or "")
                    self.record_model_rollout_event(
                        target_model_key=version.get("model_key") or "",
                        previous_model_key=(active_before.get("model_key") or "") if active_before else "",
                        rollout_type="full",
                        traffic_ratio=100,
                        status="approved",
                        operator_name=reviewer or "reviewer",
                        note_text="Activated after release approval",
                    )
            self.add_audit_log("model_release_review_decided", "model_release_review", str(review_id), actor_name=reviewer or "reviewer", detail_text=decision)
            return True
        except Exception as exc:
            print(f"[DB] decide_model_release_review failed: {exc}")
            return False

    def get_model_release_reviews(self, limit: int = 100, decision: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT mrr.*, mv.model_key, mv.name AS model_name, er.experiment_code
                    FROM model_release_reviews mrr
                    LEFT JOIN model_versions mv ON mv.id = mrr.model_version_id
                    LEFT JOIN experiment_records er ON er.id = mrr.experiment_record_id
                """
                params = []
                if decision:
                    sql += " WHERE mrr.decision = %s"
                    params.append(decision)
                sql += " ORDER BY mrr.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_model_release_reviews failed: {exc}")
        for row in rows:
            row["checklist"] = self._json_loads_list(row.get("checklist_json"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            row["decided_at"] = self._normalize_dt(row.get("decided_at"))
        return rows

    def record_model_rollout_event(
        self,
        target_model_key: str,
        previous_model_key: str = "",
        rollout_type: str = "full",
        traffic_ratio: int = 100,
        status: str = "executed",
        operator_name: str = "",
        note_text: str = "",
    ):
        now = _now()
        version = next((row for row in self.get_model_versions(limit=200) if str(row.get("model_key") or "") == str(target_model_key)), None)
        rollout_code = f"ROL-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
        executed_at = now if status in {"executed", "rolled_back", "approved"} else None
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO model_rollout_events (
                        rollout_code, model_version_id, previous_model_key, target_model_key, rollout_type,
                        traffic_ratio, status, operator_name, note_text, created_at, updated_at, executed_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        rollout_code,
                        int(version["id"]) if version and version.get("id") else None,
                        previous_model_key,
                        target_model_key,
                        rollout_type,
                        max(1, min(int(traffic_ratio or 100), 100)),
                        status,
                        operator_name,
                        note_text,
                        now,
                        now,
                        executed_at,
                    ),
                )
                rollout_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("model_rollout_recorded", "model_rollout_event", str(rollout_id), actor_name=operator_name or "system", detail_text=rollout_code)
            return {"id": rollout_id, "rollout_code": rollout_code}
        except Exception as exc:
            print(f"[DB] record_model_rollout_event failed: {exc}")
            return None

    def get_model_rollout_events(self, limit: int = 100, rollout_type: str | None = None, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT mre.*, mv.name AS model_name
                    FROM model_rollout_events mre
                    LEFT JOIN model_versions mv ON mv.id = mre.model_version_id
                    WHERE 1 = 1
                """
                params = []
                if rollout_type:
                    sql += " AND mre.rollout_type = %s"
                    params.append(rollout_type)
                if status:
                    sql += " AND mre.status = %s"
                    params.append(status)
                sql += " ORDER BY mre.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_model_rollout_events failed: {exc}")
        for row in rows:
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            row["executed_at"] = self._normalize_dt(row.get("executed_at"))
        return rows

    def get_model_governance_summary(self):
        versions = self.get_model_versions(limit=200)
        rollouts = self.get_model_rollout_events(limit=200)
        reviews = self.get_model_release_reviews(limit=200)
        summary = {
            "active_model": next((row for row in versions if str(row.get("status") or "") == "active"), None),
            "total_versions": len(versions),
            "approved_reviews": sum(1 for row in reviews if str(row.get("decision") or "") == "approved"),
            "rejected_reviews": sum(1 for row in reviews if str(row.get("decision") or "") == "rejected"),
            "gray_rollouts": sum(1 for row in rollouts if str(row.get("rollout_type") or "") == "gray"),
            "rollback_events": sum(1 for row in rollouts if str(row.get("rollout_type") or "") == "rollback"),
            "latest_rollout": rollouts[0] if rollouts else None,
        }
        return summary

    def get_operational_health(self):
        summary = {
            "database": {"status": "down", "name": self.db_name},
            "schema_marker_path": self.schema_marker_path,
            "schema_marker_exists": os.path.exists(self.schema_marker_path),
            "startup_flags": {
                "schema_init": os.getenv("ENABLE_STARTUP_SCHEMA_INIT", "0"),
                "seed": os.getenv("ENABLE_STARTUP_SEED", "0"),
                "incident_sync": os.getenv("ENABLE_STARTUP_INCIDENT_SYNC", "0"),
            },
            "table_counts": {},
        }
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT 1 AS ok")
                cur.fetchone()
                summary["database"]["status"] = "up"
                for table_name in ("alerts", "incident_cases", "devices", "rules", "model_versions"):
                    try:
                        cur.execute(f"SELECT COUNT(*) AS total FROM {table_name}")
                        summary["table_counts"][table_name] = int((cur.fetchone() or {}).get("total") or 0)
                    except Exception:
                        summary["table_counts"][table_name] = None
            conn.close()
        except Exception as exc:
            summary["database"]["error"] = str(exc)
        return summary

    def run_maintenance_actions(
        self,
        seed_platform: bool = False,
        seed_templates: bool = False,
        sync_incidents: bool = False,
        operator_name: str = "",
        dry_run: bool = False,
        confirm_high_risk: bool = False,
    ):
        results = {
            "seed_platform": {"requested": seed_platform, "status": "skipped"},
            "seed_templates": {"requested": seed_templates, "status": "skipped"},
            "sync_incidents": {"requested": sync_incidents, "status": "skipped"},
            "dry_run": dry_run,
        }
        sync_preview = self._get_pending_incident_sync_count() if sync_incidents else None
        if sync_preview is not None:
            results["sync_incidents"]["pending_candidates"] = sync_preview
        if dry_run:
            if seed_platform:
                results["seed_platform"]["status"] = "preview"
            if seed_templates:
                results["seed_templates"]["status"] = "preview"
            if sync_incidents:
                results["sync_incidents"]["status"] = "preview"
            self._log_maintenance_audit(results, operator_name, action_type="maintenance_preview")
            return results
        if seed_platform:
            try:
                self._seed_platform_data()
                results["seed_platform"]["status"] = "completed"
            except Exception as exc:
                results["seed_platform"] = {"requested": True, "status": "failed", "error": str(exc)}
        if seed_templates:
            try:
                self._seed_emergency_templates()
                results["seed_templates"]["status"] = "completed"
            except Exception as exc:
                results["seed_templates"] = {"requested": True, "status": "failed", "error": str(exc)}
        if sync_incidents:
            if not confirm_high_risk:
                results["sync_incidents"]["status"] = "blocked"
                results["sync_incidents"]["error"] = "confirm_high_risk=true is required for incident synchronization"
                self._log_maintenance_audit(results, operator_name, action_type="maintenance_blocked")
                return results
            try:
                self._sync_incidents_from_alerts()
                results["sync_incidents"]["status"] = "completed"
            except Exception as exc:
                results["sync_incidents"] = {"requested": True, "status": "failed", "error": str(exc)}
        self._log_maintenance_audit(results, operator_name, action_type="maintenance_run")
        return results

    def _get_pending_incident_sync_count(self) -> int:
        lookback_days = max(1, int(os.getenv("INCIDENT_SYNC_LOOKBACK_DAYS", "30")))
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM alerts a
                    WHERE a.timestamp >= DATE_SUB(NOW(), INTERVAL %s DAY)
                      AND NOT EXISTS (
                          SELECT 1 FROM incident_cases ic WHERE ic.alert_id = a.id
                      )
                    """,
                    (lookback_days,),
                )
                row = cur.fetchone() or {}
            conn.close()
            return int(row.get("total") or 0)
        except Exception as exc:
            print(f"[DB] pending incident sync count failed: {exc}")
            return -1

    def _log_maintenance_audit(self, results: dict, operator_name: str, action_type: str):
        try:
            requested_actions = [name for name, item in results.items() if isinstance(item, dict) and item.get("requested")]
            if requested_actions:
                self.add_audit_log(
                    action_type,
                    "platform",
                    "0",
                    actor_name=operator_name or "system",
                    detail_text=json.dumps(results, ensure_ascii=False),
                )
        except Exception as exc:
            print(f"[DB] maintenance audit log failed: {exc}")

    def update_incident(self, incident_id: int, payload: dict):
        current_status = str(payload.get("status") or "").strip()
        now = _now()
        fields = []
        values = []
        allowed = {"status", "severity", "owner_name", "action_notes", "rule_name", "zone_name"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        if current_status == "acknowledged":
            fields.append("acknowledged_at = %s")
            values.append(now)
        if current_status == "resolved":
            fields.append("resolved_at = %s")
            values.append(now)
        fields.append("updated_at = %s")
        values.append(now)
        values.append(int(incident_id))
        if not fields:
            return False

        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT status FROM incident_cases WHERE id = %s",
                    (int(incident_id),),
                )
                before_row = cur.fetchone() or {}
                before_status = str(before_row.get("status") or "")
                cur.execute(
                    f"UPDATE incident_cases SET {', '.join(fields)} WHERE id = %s",
                    tuple(values),
                )
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.refresh_incident_suggestion(incident_id)
                if current_status in {"resolved", "closed"}:
                    self._sync_corrective_action_status_for_incident(incident_id, current_status)
                elif before_status != current_status and current_status in {"acknowledged", "in_progress"}:
                    self.ensure_corrective_action_for_incident(incident_id, use_llm=False)
                self.add_audit_log("incident_updated", "incident", str(incident_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_incident failed: {exc}")
            return False

    def _sync_corrective_action_status_for_incident(self, incident_id: int, incident_status: str):
        target_status = "completed" if incident_status in {"resolved", "closed"} else "in_progress"
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                completed_at = _now() if target_status == "completed" else None
                cur.execute(
                    """
                    UPDATE corrective_actions
                    SET status = %s,
                        completed_at = %s,
                        updated_at = %s
                    WHERE incident_id = %s
                    """,
                    (target_status, completed_at, _now(), int(incident_id)),
                )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] sync corrective action status failed: {exc}")

    def get_risk_engine_summary(self):
        summary = {
            "open_incidents": 0,
            "critical_open": 0,
            "composite_open": 0,
            "escalated_open": 0,
            "overdue_new": 0,
            "overdue_acknowledged": 0,
        }
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        SUM(CASE WHEN status NOT IN ('resolved', 'closed') THEN 1 ELSE 0 END) AS open_incidents,
                        SUM(CASE WHEN status NOT IN ('resolved', 'closed') AND severity = 'critical' THEN 1 ELSE 0 END) AS critical_open,
                        SUM(CASE WHEN status NOT IN ('resolved', 'closed') AND composite_event_type <> '' THEN 1 ELSE 0 END) AS composite_open,
                        SUM(CASE WHEN status NOT IN ('resolved', 'closed') AND escalation_level > 0 THEN 1 ELSE 0 END) AS escalated_open
                    FROM incident_cases
                    """
                )
                row = cur.fetchone() or {}
                for key in ("open_incidents", "critical_open", "composite_open", "escalated_open"):
                    summary[key] = int(row.get(key) or 0)

                now = _now()
                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM incident_cases
                    WHERE status = 'new'
                      AND created_at <= DATE_SUB(%s, INTERVAL %s MINUTE)
                    """,
                    (now, OVERDUE_ACK_MINUTES),
                )
                summary["overdue_new"] = int((cur.fetchone() or {}).get("total") or 0)

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM incident_cases
                    WHERE status = 'acknowledged'
                      AND acknowledged_at IS NOT NULL
                      AND acknowledged_at <= DATE_SUB(%s, INTERVAL %s MINUTE)
                      AND resolved_at IS NULL
                    """,
                    (now, OVERDUE_RESOLVE_MINUTES),
                )
                summary["overdue_acknowledged"] = int((cur.fetchone() or {}).get("total") or 0)
            conn.close()
        except Exception as exc:
            print(f"[DB] get_risk_engine_summary failed: {exc}")
        return summary

    def get_zone_profiles(self):
        profiles = []
        try:
            self._ensure_zone_responsibility_schema()
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        d.zone_name,
                        COUNT(DISTINCT d.id) AS device_count,
                        ROUND(AVG(d.risk_score), 1) AS device_risk_avg,
                        SUM(CASE WHEN d.status = 'online' AND d.enabled = 1 THEN 1 ELSE 0 END) AS online_devices
                    FROM devices d
                    GROUP BY d.zone_name
                    ORDER BY device_risk_avg DESC, device_count DESC
                    """
                )
                device_rows = cur.fetchall() or []

                cur.execute(
                    """
                    SELECT
                        zone_name,
                        COUNT(*) AS alerts_7d,
                        SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) AS critical_alerts_7d,
                        SUM(CASE WHEN timestamp >= DATE_SUB(NOW(), INTERVAL 1 DAY) THEN 1 ELSE 0 END) AS alerts_24h
                    FROM alerts
                    WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                    GROUP BY zone_name
                    """
                )
                alert_rows = {row["zone_name"]: row for row in (cur.fetchall() or [])}

                cur.execute(
                    """
                    SELECT
                        zone_name,
                        SUM(CASE WHEN status NOT IN ('resolved', 'closed') THEN 1 ELSE 0 END) AS open_incidents,
                        SUM(CASE WHEN severity = 'critical' AND status NOT IN ('resolved', 'closed') THEN 1 ELSE 0 END) AS critical_open
                    FROM incident_cases
                    GROUP BY zone_name
                    """
                )
                incident_rows = {row["zone_name"]: row for row in (cur.fetchall() or [])}

                cur.execute(
                    """
                    SELECT *
                    FROM zone_responsibility_profiles
                    """
                )
                responsibility_rows = {
                    (row.get("zone_name") or "Main Workshop"): self._normalize_zone_responsibility_row(row)
                    for row in (cur.fetchall() or [])
                }

            conn.close()

            for device_row in device_rows:
                zone_name = device_row.get("zone_name") or "Main Workshop"
                alert_row = alert_rows.get(zone_name, {})
                incident_row = incident_rows.get(zone_name, {})
                responsibility_row = responsibility_rows.get(zone_name, self._normalize_zone_responsibility_row({"zone_name": zone_name}))
                alerts_7d = int(alert_row.get("alerts_7d") or 0)
                alerts_24h = int(alert_row.get("alerts_24h") or 0)
                critical_alerts_7d = int(alert_row.get("critical_alerts_7d") or 0)
                open_incidents = int(incident_row.get("open_incidents") or 0)
                critical_open = int(incident_row.get("critical_open") or 0)
                base_score = float(device_row.get("device_risk_avg") or 0)
                safety_score = max(
                    0.0,
                    min(
                        100.0,
                        100.0 - (base_score * 0.45 + alerts_7d * 1.2 + critical_alerts_7d * 5 + open_incidents * 2.5 + critical_open * 5),
                    ),
                )
                if critical_open > 0:
                    trend = "critical"
                elif alerts_24h >= 5 or open_incidents >= 3:
                    trend = "rising"
                elif alerts_7d == 0 and open_incidents == 0:
                    trend = "stable"
                else:
                    trend = "watch"
                profiles.append(
                    {
                        "zone_name": zone_name,
                        "device_count": int(device_row.get("device_count") or 0),
                        "online_devices": int(device_row.get("online_devices") or 0),
                        "device_risk_avg": round(base_score, 1),
                        "alerts_7d": alerts_7d,
                        "alerts_24h": alerts_24h,
                        "critical_alerts_7d": critical_alerts_7d,
                        "open_incidents": open_incidents,
                        "critical_open": critical_open,
                        "safety_score": round(safety_score, 1),
                        "trend": trend,
                        "team_name": responsibility_row.get("team_name") or "",
                        "owner_name": responsibility_row.get("owner_name") or "",
                        "deputy_owner": responsibility_row.get("deputy_owner") or "",
                        "owner_phone": responsibility_row.get("owner_phone") or "",
                        "owner_wecom_userid": responsibility_row.get("owner_wecom_userid") or "",
                        "escalation_contact": responsibility_row.get("escalation_contact") or "",
                        "notify_enabled": responsibility_row.get("notify_enabled"),
                        "urgent_notify_enabled": responsibility_row.get("urgent_notify_enabled"),
                    }
                )
        except Exception as exc:
            print(f"[DB] get_zone_profiles failed: {exc}")
        profiles.sort(key=lambda item: (item["safety_score"], -item["alerts_24h"]))
        return profiles

    def get_risk_forecast(self):
        forecast = {"hot_hours": [], "zone_forecast": [], "generated_at": _now().strftime("%Y-%m-%d %H:%M:%S")}
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT HOUR(timestamp) AS hour_slot, COUNT(*) AS total
                    FROM alerts
                    WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                    GROUP BY HOUR(timestamp)
                    ORDER BY total DESC, hour_slot ASC
                    LIMIT 5
                    """
                )
                forecast["hot_hours"] = [
                    {
                        "hour_slot": int(row.get("hour_slot") or 0),
                        "total": int(row.get("total") or 0),
                    }
                    for row in (cur.fetchall() or [])
                ]

                cur.execute(
                    """
                    SELECT
                        zone_name,
                        SUM(CASE WHEN timestamp >= DATE_SUB(NOW(), INTERVAL 1 DAY) THEN 1 ELSE 0 END) AS alerts_1d,
                        SUM(CASE WHEN timestamp >= DATE_SUB(NOW(), INTERVAL 3 DAY) THEN 1 ELSE 0 END) AS alerts_3d,
                        SUM(CASE WHEN timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY) THEN 1 ELSE 0 END) AS alerts_7d,
                        SUM(CASE WHEN severity = 'critical' AND timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY) THEN 1 ELSE 0 END) AS critical_7d
                    FROM alerts
                    WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                    GROUP BY zone_name
                    """
                )
                rows = cur.fetchall() or []
            conn.close()

            for row in rows:
                alerts_1d = int(row.get("alerts_1d") or 0)
                alerts_3d = int(row.get("alerts_3d") or 0)
                alerts_7d = int(row.get("alerts_7d") or 0)
                critical_7d = int(row.get("critical_7d") or 0)
                weighted_score = alerts_1d * 0.5 + alerts_3d * 0.35 + alerts_7d * 0.15 + critical_7d * 2.0
                if weighted_score >= 12:
                    level = "critical"
                elif weighted_score >= 7:
                    level = "high"
                elif weighted_score >= 3:
                    level = "medium"
                else:
                    level = "low"
                forecast["zone_forecast"].append(
                    {
                        "zone_name": row.get("zone_name") or "Main Workshop",
                        "alerts_1d": alerts_1d,
                        "alerts_3d": alerts_3d,
                        "alerts_7d": alerts_7d,
                        "critical_7d": critical_7d,
                        "forecast_score": round(weighted_score, 2),
                        "forecast_level": level,
                    }
                )
        except Exception as exc:
            print(f"[DB] get_risk_forecast failed: {exc}")
        forecast["zone_forecast"].sort(key=lambda item: (-item["forecast_score"], item["zone_name"]))
        return forecast

    def _task_exists(self, cur, title: str, zone_name: str, source_device_code: str) -> bool:
        cur.execute(
            """
            SELECT COUNT(*) AS total
            FROM patrol_tasks
            WHERE status IN ('open', 'in_progress')
              AND title = %s
              AND zone_name = %s
              AND source_device_code = %s
            """,
            (title, zone_name, source_device_code),
        )
        return int((cur.fetchone() or {}).get("total") or 0) > 0

    def _build_patrol_checklist(self, task_type: str, zone_name: str, source_device_code: str, context: str = "") -> str:
        if task_type == "critical_incident_followup":
            return (
                f"1. 到 {zone_name} 现场复核高危事件是否已解除。\n"
                f"2. 核查 {source_device_code or '相关设备'} 画面与现场是否一致。\n"
                "3. 记录处置证据、责任人和复查结果。\n"
                "4. 如仍存在风险，立即升级并通知主管。"
            )
        if task_type == "device_offline_check":
            return (
                f"1. 检查 {source_device_code} 设备供电、网络和视频源状态。\n"
                f"2. 确认 {zone_name} 区域是否存在监控盲区。\n"
                "3. 记录故障原因并安排恢复时间。\n"
                "4. 恢复后补充心跳验证。"
            )
        return (
            f"1. 巡查 {zone_name} 区域人员作业与劳保佩戴情况。\n"
            f"2. 复核 {source_device_code or '相关摄像头'} 的监控覆盖与告警真实性。\n"
            "3. 检查是否存在重复风险点和整改遗漏。\n"
            "4. 填写巡检结果并反馈异常。"
        )

    def create_patrol_task(self, payload: dict):
        now = _now()
        task_code = f"TASK-{now.strftime('%Y%m%d%H%M%S')}-{int(now.microsecond / 1000):03d}"
        title = (payload.get("title") or "Safety patrol task").strip()
        task_type = (payload.get("task_type") or "zone_patrol").strip()
        zone_name = (payload.get("zone_name") or "").strip()
        source_device_code = (payload.get("source_device_code") or "").strip()
        checklist_text = (payload.get("checklist_text") or "").strip() or self._build_patrol_checklist(
            task_type,
            zone_name,
            source_device_code,
            str(payload.get("context") or ""),
        )
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO patrol_tasks (
                        task_code, task_type, title, status, priority, zone_name, source_device_code,
                        related_incident_id, assignee, checklist_text, result_notes, due_at, created_at, updated_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        task_code,
                        task_type,
                        title,
                        payload.get("status") or "open",
                        payload.get("priority") or "medium",
                        zone_name,
                        source_device_code,
                        payload.get("related_incident_id"),
                        payload.get("assignee") or "",
                        checklist_text,
                        payload.get("result_notes") or "",
                        payload.get("due_at"),
                        now,
                        now,
                    ),
                )
                task_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("patrol_task_created", "patrol_task", str(task_id), detail_text=title)
            return {"id": task_id, "task_code": task_code}
        except Exception as exc:
            raise RuntimeError(f"create_patrol_task failed: {exc}") from exc

    def get_patrol_tasks(self, limit: int = 100, status: str | None = None):
        tasks = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM patrol_tasks"
                params = []
                if status:
                    sql += " WHERE status = %s"
                    params.append(status)
                sql += " ORDER BY created_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                tasks = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_patrol_tasks failed: {exc}")
        for row in tasks:
            row["due_at"] = self._normalize_dt(row.get("due_at"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            row["completed_at"] = self._normalize_dt(row.get("completed_at"))
        return tasks

    def get_trajectory_records(self, limit: int = 100, incident_id: int | None = None):
        records = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM trajectory_records"
                params = []
                if incident_id is not None:
                    sql += " WHERE incident_id = %s"
                    params.append(int(incident_id))
                sql += " ORDER BY created_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                records = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_trajectory_records failed: {exc}")
        for row in records:
            row["start_time"] = self._normalize_dt(row.get("start_time"))
            row["end_time"] = self._normalize_dt(row.get("end_time"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["path_points"] = self._json_loads_list(row.get("path_points_json"))
        return records

    def get_behavior_insights(self):
        insights = {"patterns": [], "by_zone": [], "by_tag": []}
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT zone_name, AVG(dwell_seconds) AS avg_dwell, AVG(path_length) AS avg_path,
                           COUNT(*) AS total
                    FROM trajectory_records
                    GROUP BY zone_name
                    ORDER BY total DESC
                    """
                )
                insights["by_zone"] = [
                    {
                        "zone_name": row.get("zone_name") or "Main Workshop",
                        "avg_dwell": round(float(row.get("avg_dwell") or 0), 2),
                        "avg_path": round(float(row.get("avg_path") or 0), 3),
                        "total": int(row.get("total") or 0),
                    }
                    for row in (cur.fetchall() or [])
                ]

                cur.execute(
                    """
                    SELECT behavior_tags
                    FROM trajectory_records
                    WHERE behavior_tags <> ''
                    """
                )
                tag_counter = {}
                for row in cur.fetchall() or []:
                    for tag in [item.strip() for item in str(row.get("behavior_tags") or "").split(",") if item.strip()]:
                        tag_counter[tag] = tag_counter.get(tag, 0) + 1
                insights["by_tag"] = [{"tag": key, "total": value} for key, value in sorted(tag_counter.items(), key=lambda item: item[1], reverse=True)]

                cur.execute(
                    """
                    SELECT track_id, zone_name, source_device_code, violation_type, dwell_seconds, path_length, displacement, behavior_tags, created_at
                    FROM trajectory_records
                    ORDER BY created_at DESC
                    LIMIT 20
                    """
                )
                insights["patterns"] = [
                    {
                        "track_id": row.get("track_id") or "",
                        "zone_name": row.get("zone_name") or "",
                        "source_device_code": row.get("source_device_code") or "",
                        "violation_type": row.get("violation_type") or "",
                        "dwell_seconds": round(float(row.get("dwell_seconds") or 0), 2),
                        "path_length": round(float(row.get("path_length") or 0), 3),
                        "displacement": round(float(row.get("displacement") or 0), 3),
                        "behavior_tags": [item for item in str(row.get("behavior_tags") or "").split(",") if item],
                        "created_at": self._normalize_dt(row.get("created_at")),
                    }
                    for row in (cur.fetchall() or [])
                ]
            conn.close()
        except Exception as exc:
            print(f"[DB] get_behavior_insights failed: {exc}")
        return insights

    def get_emergency_templates(self):
        templates = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM emergency_plan_templates ORDER BY severity DESC, id ASC")
                templates = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_emergency_templates failed: {exc}")
        for row in templates:
            row["stages"] = self._json_loads_list(row.get("stages_json"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return templates

    def get_emergency_runs(self, limit: int = 100, status: str | None = None):
        runs = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT epr.*, ic.incident_code, ic.severity AS incident_severity, ic.zone_name, ic.source_device_code
                    FROM emergency_plan_runs epr
                    LEFT JOIN incident_cases ic ON ic.id = epr.incident_id
                """
                params = []
                if status:
                    sql += " WHERE epr.status = %s"
                    params.append(status)
                sql += " ORDER BY epr.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                runs = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_emergency_runs failed: {exc}")
        for row in runs:
            row["stages"] = self._json_loads_list(row.get("stages_json"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            row["completed_at"] = self._normalize_dt(row.get("completed_at"))
        return runs

    def get_training_cards(self, limit: int = 100, status: str | None = None):
        cards = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT tc.*, ic.incident_code, ic.zone_name, ic.severity AS incident_severity
                    FROM training_cards tc
                    LEFT JOIN incident_cases ic ON ic.id = tc.incident_id
                """
                params = []
                if status:
                    sql += " WHERE tc.status = %s"
                    params.append(status)
                sql += " ORDER BY tc.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                cards = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_training_cards failed: {exc}")
        for row in cards:
            row["key_points"] = self._json_loads_list(row.get("key_points_json"))
            row["quiz"] = self._json_loads_list(row.get("quiz_json"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            row["completed_at"] = self._normalize_dt(row.get("completed_at"))
        return cards

    def get_corrective_actions(self, limit: int = 100, status: str | None = None, priority: str | None = None):
        actions = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT ca.*, ic.incident_code, ic.zone_name, ic.severity AS incident_severity
                    FROM corrective_actions ca
                    LEFT JOIN incident_cases ic ON ic.id = ca.incident_id
                    WHERE 1 = 1
                """
                params = []
                if status:
                    sql += " AND ca.status = %s"
                    params.append(status)
                if priority:
                    sql += " AND ca.priority = %s"
                    params.append(priority)
                sql += " ORDER BY ca.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                actions = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_corrective_actions failed: {exc}")
        for row in actions:
            row["due_at"] = self._normalize_dt(row.get("due_at"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            row["completed_at"] = self._normalize_dt(row.get("completed_at"))
        return actions

    def update_corrective_action(self, action_id: int, payload: dict):
        fields = []
        values = []
        allowed = {"status", "priority", "assignee", "root_cause", "measures_text", "verification_note", "due_at"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        if payload.get("status") == "completed":
            fields.append("completed_at = %s")
            values.append(_now())
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(action_id))
        if not fields:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT incident_id FROM corrective_actions WHERE id = %s", (int(action_id),))
                base_row = cur.fetchone() or {}
                cur.execute(f"UPDATE corrective_actions SET {', '.join(fields)} WHERE id = %s", tuple(values))
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                if payload.get("status") == "completed" and base_row.get("incident_id"):
                    self.ensure_verification_review_for_incident(int(base_row["incident_id"]))
                self.add_audit_log("corrective_action_updated", "corrective_action", str(action_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_corrective_action failed: {exc}")
            return False

    def get_corrective_action_summary(self):
        summary = {"open": 0, "overdue": 0, "completed": 0, "by_priority": []}
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        SUM(CASE WHEN status NOT IN ('completed', 'closed') THEN 1 ELSE 0 END) AS open_total,
                        SUM(CASE WHEN status NOT IN ('completed', 'closed') AND due_at IS NOT NULL AND due_at < %s THEN 1 ELSE 0 END) AS overdue_total,
                        SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) AS completed_total
                    FROM corrective_actions
                    """,
                    (_now(),),
                )
                row = cur.fetchone() or {}
                summary["open"] = int(row.get("open_total") or 0)
                summary["overdue"] = int(row.get("overdue_total") or 0)
                summary["completed"] = int(row.get("completed_total") or 0)
                cur.execute(
                    """
                    SELECT priority, COUNT(*) AS total
                    FROM corrective_actions
                    GROUP BY priority
                    ORDER BY total DESC
                    """
                )
                summary["by_priority"] = [
                    {"priority": row.get("priority") or "medium", "total": int(row.get("total") or 0)}
                    for row in (cur.fetchall() or [])
                ]
            conn.close()
        except Exception as exc:
            print(f"[DB] get_corrective_action_summary failed: {exc}")
        return summary

    def _score_level(self, score: int) -> str:
        if score >= 85:
            return "excellent"
        if score >= 70:
            return "stable"
        if score >= 55:
            return "watch"
        return "critical"

    def get_team_safety_scores(self):
        teams = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        zone_name AS team_name,
                        COUNT(*) AS incidents_7d,
                        SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) AS critical_7d,
                        AVG(CASE
                            WHEN acknowledged_at IS NOT NULL THEN TIMESTAMPDIFF(MINUTE, created_at, acknowledged_at)
                            ELSE NULL
                        END) AS avg_response_minutes,
                        SUM(CASE WHEN status IN ('resolved', 'closed') THEN 1 ELSE 0 END) AS closed_total
                    FROM incident_cases
                    WHERE created_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                    GROUP BY zone_name
                    """
                )
                incident_rows = {row.get("team_name") or "Main Workshop": row for row in (cur.fetchall() or [])}

                cur.execute(
                    """
                    SELECT
                        COALESCE(ic.zone_name, '') AS team_name,
                        SUM(CASE WHEN ca.status NOT IN ('completed', 'closed') AND ca.due_at IS NOT NULL AND ca.due_at < %s THEN 1 ELSE 0 END) AS overdue_actions
                    FROM corrective_actions ca
                    LEFT JOIN incident_cases ic ON ic.id = ca.incident_id
                    GROUP BY COALESCE(ic.zone_name, '')
                    """,
                    (_now(),),
                )
                overdue_action_rows = {row.get("team_name") or "Main Workshop": int(row.get("overdue_actions") or 0) for row in (cur.fetchall() or [])}

                cur.execute(
                    """
                    SELECT
                        COALESCE(ic.zone_name, '') AS team_name,
                        SUM(CASE WHEN vr.result = 'pending' AND vr.created_at <= DATE_SUB(%s, INTERVAL 12 HOUR) THEN 1 ELSE 0 END) AS overdue_reviews
                    FROM verification_reviews vr
                    LEFT JOIN incident_cases ic ON ic.id = vr.incident_id
                    GROUP BY COALESCE(ic.zone_name, '')
                    """,
                    (_now(),),
                )
                overdue_review_rows = {row.get("team_name") or "Main Workshop": int(row.get("overdue_reviews") or 0) for row in (cur.fetchall() or [])}

                cur.execute(
                    """
                    SELECT DISTINCT zone_name AS team_name
                    FROM devices
                    WHERE zone_name <> ''
                    UNION
                    SELECT DISTINCT zone_name AS team_name
                    FROM incident_cases
                    WHERE zone_name <> ''
                    """
                )
                team_names = [row.get("team_name") or "Main Workshop" for row in (cur.fetchall() or [])]

            conn.close()
        except Exception as exc:
            print(f"[DB] get_team_safety_scores failed: {exc}")
            return teams

        seen = set()
        for team_name in team_names:
            if not team_name or team_name in seen:
                continue
            seen.add(team_name)
            incident_row = incident_rows.get(team_name, {})
            incidents_7d = int(incident_row.get("incidents_7d") or 0)
            critical_7d = int(incident_row.get("critical_7d") or 0)
            closed_total = int(incident_row.get("closed_total") or 0)
            closure_rate = round((closed_total / incidents_7d) * 100, 1) if incidents_7d else 100.0
            avg_response_minutes = round(float(incident_row.get("avg_response_minutes") or 0), 1)
            overdue_total = int(overdue_action_rows.get(team_name, 0)) + int(overdue_review_rows.get(team_name, 0))
            score = 100
            score -= min(incidents_7d * 4, 24)
            score -= min(critical_7d * 8, 24)
            score -= min(overdue_total * 10, 30)
            score -= min(max(avg_response_minutes - 5, 0) * 0.8, 12)
            if incidents_7d:
                score += min(closure_rate * 0.12, 12)
            score = max(0, min(int(round(score)), 100))
            level = self._score_level(score)
            teams.append(
                {
                    "team_name": team_name,
                    "score": score,
                    "level": level,
                    "incidents_7d": incidents_7d,
                    "critical_7d": critical_7d,
                    "closure_rate": closure_rate,
                    "overdue_total": overdue_total,
                    "avg_response_minutes": avg_response_minutes,
                }
            )
        teams.sort(key=lambda item: (-item["score"], item["team_name"]))
        for index, row in enumerate(teams, start=1):
            row["rank"] = index
        return teams

    def snapshot_team_scores(self):
        scores = self.get_team_safety_scores()
        if not scores:
            return {"inserted": 0}
        inserted = 0
        snapshot_date = _now().date()
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                for row in scores:
                    cur.execute(
                        """
                        SELECT id FROM team_score_snapshots
                        WHERE team_name = %s AND snapshot_date = %s
                        LIMIT 1
                        """,
                        (row["team_name"], snapshot_date),
                    )
                    existing = cur.fetchone() or None
                    if existing:
                        cur.execute(
                            """
                            UPDATE team_score_snapshots
                            SET score = %s,
                                level = %s,
                                incidents_7d = %s,
                                critical_7d = %s,
                                closure_rate = %s,
                                overdue_total = %s,
                                avg_response_minutes = %s,
                                created_at = %s
                            WHERE id = %s
                            """,
                            (
                                row["score"],
                                row["level"],
                                row["incidents_7d"],
                                row["critical_7d"],
                                row["closure_rate"],
                                row["overdue_total"],
                                row["avg_response_minutes"],
                                _now(),
                                int(existing["id"]),
                            ),
                        )
                    else:
                        cur.execute(
                            """
                            INSERT INTO team_score_snapshots (
                                team_name, score, level, incidents_7d, critical_7d,
                                closure_rate, overdue_total, avg_response_minutes, snapshot_date, created_at
                            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            """,
                            (
                                row["team_name"],
                                row["score"],
                                row["level"],
                                row["incidents_7d"],
                                row["critical_7d"],
                                row["closure_rate"],
                                row["overdue_total"],
                                row["avg_response_minutes"],
                                snapshot_date,
                                _now(),
                            ),
                        )
                        inserted += 1
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] snapshot_team_scores failed: {exc}")
        return {"inserted": inserted, "total": len(scores), "snapshot_date": str(snapshot_date)}

    def get_team_score_history(self, team_name: str | None = None, limit: int = 30):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM team_score_snapshots"
                params = []
                if team_name:
                    sql += " WHERE team_name = %s"
                    params.append(team_name)
                sql += " ORDER BY snapshot_date DESC, team_name ASC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_team_score_history failed: {exc}")
        for row in rows:
            row["snapshot_date"] = str(row.get("snapshot_date") or "")
            row["created_at"] = self._normalize_dt(row.get("created_at"))
        return rows

    def get_risk_heatmap(self, zone_name: str | None = None, window_hours: int = 24, grid_size: int = 6):
        grid = max(4, min(int(grid_size or 6), 12))
        heat = {}
        source_count = 0
        zones = set()
        severity_weight = {"low": 1.0, "medium": 1.4, "high": 1.8, "critical": 2.4}
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT tr.zone_name, tr.path_points_json, tr.behavior_tags, tr.path_length, tr.displacement,
                           COALESCE(ic.severity, 'medium') AS incident_severity
                    FROM trajectory_records tr
                    LEFT JOIN incident_cases ic ON ic.id = tr.incident_id
                    WHERE tr.created_at >= DATE_SUB(NOW(), INTERVAL %s HOUR)
                """
                params = [max(int(window_hours or 24), 1)]
                if zone_name:
                    sql += " AND tr.zone_name = %s"
                    params.append(zone_name)
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_risk_heatmap failed: {exc}")
            rows = []

        for row in rows:
            current_zone = row.get("zone_name") or "Main Workshop"
            zones.add(current_zone)
            points = self._json_loads_list(row.get("path_points_json"))
            if not points:
                continue
            source_count += 1
            tags = [item.strip() for item in str(row.get("behavior_tags") or "").split(",") if item.strip()]
            tag_bonus = 0.4 if "deep_entry" in tags else (0.25 if "wandering" in tags else 0.0)
            weight = severity_weight.get(str(row.get("incident_severity") or "medium").lower(), 1.4) + tag_bonus
            for point in points:
                try:
                    x = max(0.0, min(float(point.get("x", 0.0)), 0.9999))
                    y = max(0.0, min(float(point.get("y", 0.0)), 0.9999))
                except Exception:
                    continue
                cell_x = min(grid - 1, int(x * grid))
                cell_y = min(grid - 1, int(y * grid))
                key = (current_zone, cell_x, cell_y)
                bucket = heat.setdefault(
                    key,
                    {"zone_name": current_zone, "cell_x": cell_x, "cell_y": cell_y, "score": 0.0, "samples": 0},
                )
                bucket["score"] += weight
                bucket["samples"] += 1

        cells = []
        for bucket in heat.values():
            score = round(bucket["score"], 2)
            cells.append(
                {
                    "zone_name": bucket["zone_name"],
                    "cell_x": bucket["cell_x"],
                    "cell_y": bucket["cell_y"],
                    "score": score,
                    "samples": int(bucket["samples"]),
                    "intensity": min(1.0, round(score / 12.0, 3)),
                }
            )
        cells.sort(key=lambda item: (-item["score"], item["zone_name"], item["cell_y"], item["cell_x"]))
        hotspots = cells[: min(12, len(cells))]
        return {
            "zone_name": zone_name or "all",
            "window_hours": max(int(window_hours or 24), 1),
            "grid_size": grid,
            "zones": sorted(zones),
            "source_count": source_count,
            "cells": cells,
            "hotspots": hotspots,
        }

    def get_emergency_resources(self, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM emergency_resources"
                params = []
                if status:
                    sql += " WHERE status = %s"
                    params.append(status)
                sql += " ORDER BY capacity_score DESC, id ASC"
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_emergency_resources failed: {exc}")
        for row in rows:
            row["skill_tags_list"] = [item.strip() for item in str(row.get("skill_tags") or "").split(",") if item.strip()]
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def _incident_skill_tags(self, incident: dict) -> list[str]:
        violation_type = str(incident.get("violation_type") or "").lower()
        severity = str(incident.get("severity") or "medium").lower()
        tags = []
        if violation_type in {"fire", "smoke"}:
            tags.extend(["fire", "smoke", "evacuation"])
        elif violation_type in {"no_helmet", "no_vest", "wandering", "loitering", "deep_entry"}:
            tags.extend(["ppe", "inspection", "training"])
        else:
            tags.extend(["inspection"])
        if severity == "critical":
            tags.append("isolation")
        if "device" in str(incident.get("rule_name") or "").lower():
            tags.append("repair")
        return sorted(set(tags))

    def recommend_dispatch_for_incident(self, incident_id: int):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                incident = cur.fetchone() or None
                if not incident:
                    conn.close()
                    return None
                cur.execute("SELECT * FROM emergency_resources ORDER BY capacity_score DESC, id ASC")
                resources = cur.fetchall() or []
                cur.execute("SELECT * FROM dispatch_recommendations WHERE incident_id = %s LIMIT 1", (int(incident_id),))
                existing = cur.fetchone() or None
            conn.close()
        except Exception as exc:
            print(f"[DB] recommend_dispatch_for_incident failed to load data: {exc}")
            return None

        target_zone = incident.get("zone_name") or "Main Workshop"
        needed_tags = self._incident_skill_tags(incident)
        candidates = []
        for row in resources:
            skill_tags = [item.strip() for item in str(row.get("skill_tags") or "").split(",") if item.strip()]
            score = float(row.get("capacity_score") or 0)
            if str(row.get("status") or "").lower() == "available":
                score += 18
            elif str(row.get("status") or "").lower() == "standby":
                score += 8
            else:
                score -= 12
            if (row.get("zone_name") or "") == target_zone:
                score += 16
            matched_tags = sorted(set(skill_tags).intersection(needed_tags))
            score += len(matched_tags) * 9
            if incident.get("severity") == "critical" and row.get("resource_type") == "equipment":
                score += 10
            candidates.append(
                {
                    "id": int(row["id"]),
                    "resource_code": row.get("resource_code") or "",
                    "name": row.get("name") or "",
                    "zone_name": row.get("zone_name") or "",
                    "status": row.get("status") or "",
                    "resource_type": row.get("resource_type") or "",
                    "matched_tags": matched_tags,
                    "dispatch_score": round(score, 2),
                }
            )
        candidates.sort(key=lambda item: (-item["dispatch_score"], item["name"]))
        primary = candidates[0] if candidates else None
        backup = candidates[1] if len(candidates) > 1 else None
        if not primary:
            return None
        rationale = (
            f"Primary resource selected for zone {target_zone} with skill match {', '.join(primary['matched_tags']) or 'general inspection'}; "
            f"backup prepared to reduce single-point response risk."
        )
        now = _now()
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                if existing:
                    cur.execute(
                        """
                        UPDATE dispatch_recommendations
                        SET primary_resource_id = %s,
                            backup_resource_id = %s,
                            priority = %s,
                            dispatch_score = %s,
                            rationale_text = %s,
                            updated_at = %s
                        WHERE id = %s
                        """,
                        (
                            int(primary["id"]),
                            int(backup["id"]) if backup else None,
                            incident.get("severity") or "medium",
                            float(primary["dispatch_score"]),
                            rationale,
                            now,
                            int(existing["id"]),
                        ),
                    )
                    recommendation_code = existing.get("recommendation_code") or ""
                    recommendation_id = int(existing["id"])
                else:
                    recommendation_code = f"DSP-{now.strftime('%Y%m%d%H%M%S')}-{int(incident_id):04d}"
                    cur.execute(
                        """
                        INSERT INTO dispatch_recommendations (
                            recommendation_code, incident_id, primary_resource_id, backup_resource_id,
                            priority, dispatch_score, status, rationale_text, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            recommendation_code,
                            int(incident_id),
                            int(primary["id"]),
                            int(backup["id"]) if backup else None,
                            incident.get("severity") or "medium",
                            float(primary["dispatch_score"]),
                            "open",
                            rationale,
                            now,
                            now,
                        ),
                    )
                    recommendation_id = int(cur.lastrowid)
            conn.commit()
            conn.close()
            self.add_audit_log("dispatch_recommendation_synced", "dispatch_recommendation", str(recommendation_id), detail_text=recommendation_code)
        except Exception as exc:
            print(f"[DB] recommend_dispatch_for_incident failed to save data: {exc}")
            return None
        return {
            "id": recommendation_id,
            "recommendation_code": recommendation_code,
            "incident_id": int(incident_id),
            "incident_code": incident.get("incident_code") or "",
            "target_zone": target_zone,
            "required_tags": needed_tags,
            "primary_resource": primary,
            "backup_resource": backup,
            "rationale_text": rationale,
            "candidate_count": len(candidates),
        }

    def get_dispatch_recommendations(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT dr.*, ic.incident_code, ic.zone_name,
                           er1.resource_code AS primary_resource_code, er1.name AS primary_resource_name,
                           er2.resource_code AS backup_resource_code, er2.name AS backup_resource_name
                    FROM dispatch_recommendations dr
                    LEFT JOIN incident_cases ic ON ic.id = dr.incident_id
                    LEFT JOIN emergency_resources er1 ON er1.id = dr.primary_resource_id
                    LEFT JOIN emergency_resources er2 ON er2.id = dr.backup_resource_id
                """
                params = []
                if status:
                    sql += " WHERE dr.status = %s"
                    params.append(status)
                sql += " ORDER BY dr.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_dispatch_recommendations failed: {exc}")
        for row in rows:
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def update_dispatch_recommendation(self, recommendation_id: int, payload: dict):
        fields = []
        values = []
        allowed = {"status"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(recommendation_id))
        if not fields:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(f"UPDATE dispatch_recommendations SET {', '.join(fields)} WHERE id = %s", tuple(values))
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("dispatch_recommendation_updated", "dispatch_recommendation", str(recommendation_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_dispatch_recommendation failed: {exc}")
            return False

    def get_risk_trend_anomalies(self):
        result = {"zones": [], "hours": [], "generated_at": _now().strftime("%Y-%m-%d %H:%M:%S")}
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT zone_name,
                           SUM(CASE WHEN timestamp >= DATE_SUB(NOW(), INTERVAL 1 DAY) THEN 1 ELSE 0 END) AS alerts_1d,
                           SUM(CASE WHEN timestamp >= DATE_SUB(NOW(), INTERVAL 3 DAY) AND timestamp < DATE_SUB(NOW(), INTERVAL 1 DAY) THEN 1 ELSE 0 END) AS alerts_prev_2d,
                           SUM(CASE WHEN severity = 'critical' AND timestamp >= DATE_SUB(NOW(), INTERVAL 3 DAY) THEN 1 ELSE 0 END) AS critical_3d
                    FROM alerts
                    WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                    GROUP BY zone_name
                    """
                )
                zone_rows = cur.fetchall() or []
                cur.execute(
                    """
                    SELECT HOUR(timestamp) AS hour_slot,
                           SUM(CASE WHEN timestamp >= DATE_SUB(NOW(), INTERVAL 1 DAY) THEN 1 ELSE 0 END) AS alerts_1d,
                           SUM(CASE WHEN timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY) AND timestamp < DATE_SUB(NOW(), INTERVAL 1 DAY) THEN 1 ELSE 0 END) AS alerts_prev_6d
                    FROM alerts
                    WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                    GROUP BY HOUR(timestamp)
                    """
                )
                hour_rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_risk_trend_anomalies failed: {exc}")
            return result

        for row in zone_rows:
            alerts_1d = int(row.get("alerts_1d") or 0)
            prev_2d = int(row.get("alerts_prev_2d") or 0)
            baseline = prev_2d / 2 if prev_2d else 0.0
            surge_ratio = round(alerts_1d / baseline, 2) if baseline > 0 else (99.0 if alerts_1d > 0 else 0.0)
            anomaly_score = round(alerts_1d * 1.2 + surge_ratio * 2 + int(row.get("critical_3d") or 0) * 3, 2)
            if alerts_1d >= 3 or surge_ratio >= 2.0:
                result["zones"].append(
                    {
                        "zone_name": row.get("zone_name") or "Main Workshop",
                        "alerts_1d": alerts_1d,
                        "baseline_2d_avg": round(baseline, 2),
                        "surge_ratio": surge_ratio,
                        "critical_3d": int(row.get("critical_3d") or 0),
                        "anomaly_score": anomaly_score,
                    }
                )
        for row in hour_rows:
            alerts_1d = int(row.get("alerts_1d") or 0)
            prev_6d = int(row.get("alerts_prev_6d") or 0)
            baseline = prev_6d / 6 if prev_6d else 0.0
            if alerts_1d >= 2 and (baseline == 0 or alerts_1d >= baseline * 2):
                result["hours"].append(
                    {
                        "hour_slot": int(row.get("hour_slot") or 0),
                        "alerts_1d": alerts_1d,
                        "baseline_6d_avg": round(baseline, 2),
                        "surge_ratio": round(alerts_1d / baseline, 2) if baseline > 0 else 99.0,
                    }
                )
        result["zones"].sort(key=lambda item: (-item["anomaly_score"], item["zone_name"]))
        result["hours"].sort(key=lambda item: (-item["alerts_1d"], item["hour_slot"]))
        return result

    def run_cross_camera_scan(self, window_hours: int = 24, bucket_minutes: int = 10):
        result = {"created": 0, "clusters": []}
        rows = []
        now = _now()
        bucket_span = max(int(bucket_minutes or 10), 5)
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, incident_code, zone_name, source_device_code, severity, created_at
                    FROM incident_cases
                    WHERE created_at >= DATE_SUB(NOW(), INTERVAL %s HOUR)
                    ORDER BY created_at ASC
                    """,
                    (max(int(window_hours or 24), 1),),
                )
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] run_cross_camera_scan failed to load incidents: {exc}")
            return result

        grouped = {}
        severity_rank = {"low": 1, "medium": 2, "high": 3, "critical": 4}
        for row in rows:
            zone = row.get("zone_name") or "Main Workshop"
            device = row.get("source_device_code") or "CAM-01"
            created_at = row.get("created_at")
            if not created_at:
                continue
            minute_slot = (created_at.minute // bucket_span) * bucket_span
            bucket_started = created_at.replace(minute=minute_slot, second=0, microsecond=0)
            key = (zone, bucket_started)
            bucket = grouped.setdefault(key, {"incidents": [], "devices": set(), "max_severity": "medium"})
            bucket["incidents"].append(row)
            bucket["devices"].add(device)
            current = str(row.get("severity") or "medium").lower()
            if severity_rank.get(current, 2) > severity_rank.get(bucket["max_severity"], 2):
                bucket["max_severity"] = current

        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                for (zone, bucket_started), payload in grouped.items():
                    if len(payload["devices"]) < 2:
                        continue
                    incident_ids = sorted(int(item["id"]) for item in payload["incidents"])
                    devices = sorted(payload["devices"])
                    cluster_key = f"{zone}|{bucket_started.strftime('%Y%m%d%H%M')}|{'-'.join(devices)}"
                    cur.execute("SELECT id FROM cross_camera_clusters WHERE cluster_key = %s LIMIT 1", (cluster_key,))
                    if cur.fetchone():
                        continue
                    cluster_code = f"CLC-{now.strftime('%Y%m%d%H%M%S')}-{len(incident_ids):02d}"
                    reason = f"Multiple cameras reported incidents in {zone} within the same {bucket_span}-minute window."
                    cur.execute(
                        """
                        INSERT INTO cross_camera_clusters (
                            cluster_code, cluster_key, zone_name, severity, status, incident_count, device_count,
                            devices_json, incident_ids_json, reason_text, bucket_started_at, created_at, updated_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            cluster_code,
                            cluster_key,
                            zone,
                            payload["max_severity"],
                            "open",
                            len(incident_ids),
                            len(devices),
                            json.dumps(devices, ensure_ascii=False),
                            json.dumps(incident_ids, ensure_ascii=False),
                            reason,
                            bucket_started,
                            now,
                            now,
                        ),
                    )
                    result["created"] += 1
                    result["clusters"].append(
                        {
                            "cluster_code": cluster_code,
                            "zone_name": zone,
                            "device_count": len(devices),
                            "incident_count": len(incident_ids),
                        }
                    )
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] run_cross_camera_scan failed to write clusters: {exc}")
        return result

    def get_cross_camera_clusters(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM cross_camera_clusters"
                params = []
                if status:
                    sql += " WHERE status = %s"
                    params.append(status)
                sql += " ORDER BY updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_cross_camera_clusters failed: {exc}")
        for row in rows:
            row["devices"] = self._json_loads_list(row.get("devices_json"))
            row["incident_ids"] = self._json_loads_list(row.get("incident_ids_json"))
            row["bucket_started_at"] = self._normalize_dt(row.get("bucket_started_at"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return rows

    def update_cross_camera_cluster(self, cluster_id: int, payload: dict):
        fields = []
        values = []
        allowed = {"severity", "status", "reason_text"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(cluster_id))
        if not fields:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(f"UPDATE cross_camera_clusters SET {', '.join(fields)} WHERE id = %s", tuple(values))
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("cross_camera_cluster_updated", "cross_camera_cluster", str(cluster_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_cross_camera_cluster failed: {exc}")
            return False

    def run_accountability_scan(self):
        result = {"created": 0, "items": []}
        now = _now()
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ca.id, ca.incident_id, ca.action_code, ca.assignee, ca.priority, ca.due_at, ic.zone_name
                    FROM corrective_actions ca
                    LEFT JOIN incident_cases ic ON ic.id = ca.incident_id
                    WHERE ca.status NOT IN ('completed', 'closed')
                      AND ca.due_at IS NOT NULL
                      AND ca.due_at < %s
                    ORDER BY ca.due_at ASC
                    LIMIT 20
                    """,
                    (now,),
                )
                overdue_actions = cur.fetchall() or []
                for row in overdue_actions:
                    cur.execute(
                        """
                        SELECT id FROM accountability_escalations
                        WHERE escalation_type = 'overdue_corrective_action'
                          AND related_action_id = %s
                          AND status IN ('open', 'tracking')
                        LIMIT 1
                        """,
                        (int(row["id"]),),
                    )
                    if cur.fetchone():
                        continue
                    code = f"ACC-{now.strftime('%Y%m%d%H%M%S')}-{int(row['id']):04d}"
                    cur.execute(
                        """
                        INSERT INTO accountability_escalations (
                            escalation_code, escalation_type, related_incident_id, related_action_id, related_review_id,
                            team_name, owner_name, severity, status, reason_text, action_required, due_at, created_at, updated_at, closed_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            code,
                            "overdue_corrective_action",
                            int(row["incident_id"]) if row.get("incident_id") else None,
                            int(row["id"]),
                            None,
                            row.get("zone_name") or "Main Workshop",
                            row.get("assignee") or "Safety Supervisor",
                            "high" if str(row.get("priority") or "").lower() != "critical" else "critical",
                            "open",
                            f"Corrective action {row.get('action_code') or ''} is overdue.",
                            "Escalate to supervisor, reassign owner, and complete rectification verification.",
                            now + datetime.timedelta(hours=4),
                            now,
                            now,
                            None,
                        ),
                    )
                    result["created"] += 1
                    result["items"].append({"type": "overdue_corrective_action", "action_id": int(row["id"]), "code": code})

                cur.execute(
                    """
                    SELECT vr.id, vr.incident_id, vr.review_code, vr.reviewer, ic.zone_name
                    FROM verification_reviews vr
                    LEFT JOIN incident_cases ic ON ic.id = vr.incident_id
                    WHERE vr.result = 'pending'
                      AND vr.created_at <= DATE_SUB(%s, INTERVAL 12 HOUR)
                    ORDER BY vr.created_at ASC
                    LIMIT 20
                    """,
                    (now,),
                )
                overdue_reviews = cur.fetchall() or []
                for row in overdue_reviews:
                    cur.execute(
                        """
                        SELECT id FROM accountability_escalations
                        WHERE escalation_type = 'overdue_verification_review'
                          AND related_review_id = %s
                          AND status IN ('open', 'tracking')
                        LIMIT 1
                        """,
                        (int(row["id"]),),
                    )
                    if cur.fetchone():
                        continue
                    code = f"ACC-{now.strftime('%Y%m%d%H%M%S')}-{int(row['id']):04d}-R"
                    cur.execute(
                        """
                        INSERT INTO accountability_escalations (
                            escalation_code, escalation_type, related_incident_id, related_action_id, related_review_id,
                            team_name, owner_name, severity, status, reason_text, action_required, due_at, created_at, updated_at, closed_at
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                        """,
                        (
                            code,
                            "overdue_verification_review",
                            int(row["incident_id"]) if row.get("incident_id") else None,
                            None,
                            int(row["id"]),
                            row.get("zone_name") or "Main Workshop",
                            row.get("reviewer") or "Safety Supervisor",
                            "high",
                            "open",
                            f"Verification review {row.get('review_code') or ''} is overdue.",
                            "Complete closure review, validate evidence, and confirm final risk removal.",
                            now + datetime.timedelta(hours=4),
                            now,
                            now,
                            None,
                        ),
                    )
                    result["created"] += 1
                    result["items"].append({"type": "overdue_verification_review", "review_id": int(row["id"]), "code": code})
            conn.commit()
            conn.close()
        except Exception as exc:
            print(f"[DB] run_accountability_scan failed: {exc}")
        return result

    def get_accountability_escalations(self, limit: int = 100, status: str | None = None):
        rows = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT *
                    FROM accountability_escalations
                """
                params = []
                if status:
                    sql += " WHERE status = %s"
                    params.append(status)
                sql += " ORDER BY updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_accountability_escalations failed: {exc}")
        for row in rows:
            row["due_at"] = self._normalize_dt(row.get("due_at"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
            row["closed_at"] = self._normalize_dt(row.get("closed_at"))
        return rows

    def update_accountability_escalation(self, escalation_id: int, payload: dict):
        fields = []
        values = []
        allowed = {"owner_name", "severity", "status", "reason_text", "action_required", "due_at"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        if payload.get("status") in {"closed", "resolved"}:
            fields.append("closed_at = %s")
            values.append(_now())
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(escalation_id))
        if not fields:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(f"UPDATE accountability_escalations SET {', '.join(fields)} WHERE id = %s", tuple(values))
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("accountability_escalation_updated", "accountability_escalation", str(escalation_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_accountability_escalation failed: {exc}")
            return False

    def get_verification_reviews(self, limit: int = 100, result: str | None = None):
        reviews = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = """
                    SELECT vr.*, ic.incident_code, ic.zone_name, ca.action_code, ca.title AS corrective_title
                    FROM verification_reviews vr
                    LEFT JOIN incident_cases ic ON ic.id = vr.incident_id
                    LEFT JOIN corrective_actions ca ON ca.id = vr.corrective_action_id
                """
                params = []
                if result:
                    sql += " WHERE vr.result = %s"
                    params.append(result)
                sql += " ORDER BY vr.updated_at DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                reviews = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_verification_reviews failed: {exc}")
        for row in reviews:
            row["reviewed_at"] = self._normalize_dt(row.get("reviewed_at"))
            row["created_at"] = self._normalize_dt(row.get("created_at"))
            row["updated_at"] = self._normalize_dt(row.get("updated_at"))
        return reviews

    def update_verification_review(self, review_id: int, payload: dict):
        fields = []
        values = []
        allowed = {"reviewer", "result", "score", "evidence_note", "next_action"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        if payload.get("result") in {"passed", "rejected"}:
            fields.append("reviewed_at = %s")
            values.append(_now())
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(review_id))
        if not fields:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT incident_id, corrective_action_id FROM verification_reviews WHERE id = %s",
                    (int(review_id),),
                )
                base_row = cur.fetchone() or {}
                cur.execute(f"UPDATE verification_reviews SET {', '.join(fields)} WHERE id = %s", tuple(values))
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                result = str(payload.get("result") or "").strip().lower()
                if result == "passed" and base_row.get("incident_id"):
                    self._sync_corrective_action_status_for_incident(int(base_row["incident_id"]), "resolved")
                self.add_audit_log("verification_review_updated", "verification_review", str(review_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_verification_review failed: {exc}")
            return False

    def get_incident_timeline(self, incident_id: int):
        timeline = []
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                incident = cur.fetchone() or None
                if not incident:
                    conn.close()
                    return []
                timeline.append(
                    {
                        "kind": "incident_created",
                        "title": incident.get("title") or "Incident created",
                        "detail": incident.get("description") or "",
                        "timestamp": self._normalize_dt(incident.get("created_at")),
                    }
                )
                cur.execute(
                    """
                    SELECT created_at, action_type, detail_text
                    FROM audit_logs
                    WHERE (target_type = 'incident' AND target_id = %s)
                       OR (target_type = 'corrective_action' AND target_id IN (
                            SELECT CONVERT(CAST(id AS CHAR) USING utf8mb4) COLLATE utf8mb4_unicode_ci
                            FROM corrective_actions
                            WHERE incident_id = %s
                       ))
                       OR (target_type = 'training_card' AND target_id IN (
                            SELECT CONVERT(CAST(id AS CHAR) USING utf8mb4) COLLATE utf8mb4_unicode_ci
                            FROM training_cards
                            WHERE incident_id = %s
                       ))
                       OR (target_type = 'verification_review' AND target_id IN (
                            SELECT CONVERT(CAST(id AS CHAR) USING utf8mb4) COLLATE utf8mb4_unicode_ci
                            FROM verification_reviews
                            WHERE incident_id = %s
                       ))
                    ORDER BY created_at ASC
                    """,
                    (str(incident_id), int(incident_id), int(incident_id), int(incident_id)),
                )
                for row in cur.fetchall() or []:
                    timeline.append(
                        {
                            "kind": row.get("action_type") or "audit",
                            "title": (row.get("action_type") or "audit").replace("_", " "),
                            "detail": row.get("detail_text") or "",
                            "timestamp": self._normalize_dt(row.get("created_at")),
                        }
                    )
                cur.execute(
                    """
                    SELECT action_code, title, status, assignee, updated_at
                    FROM corrective_actions
                    WHERE incident_id = %s
                    ORDER BY updated_at ASC
                    """,
                    (int(incident_id),),
                )
                for row in cur.fetchall() or []:
                    timeline.append(
                        {
                            "kind": "corrective_action",
                            "title": row.get("title") or "Corrective action",
                            "detail": f"{row.get('action_code') or ''} | {row.get('status') or ''} | {row.get('assignee') or ''}".strip(),
                            "timestamp": self._normalize_dt(row.get("updated_at")),
                        }
                    )
                cur.execute(
                    """
                    SELECT review_code, result, reviewer, score, updated_at
                    FROM verification_reviews
                    WHERE incident_id = %s
                    ORDER BY updated_at ASC
                    """,
                    (int(incident_id),),
                )
                for row in cur.fetchall() or []:
                    timeline.append(
                        {
                            "kind": "verification_review",
                            "title": row.get("review_code") or "Verification review",
                            "detail": f"{row.get('result') or ''} | reviewer:{row.get('reviewer') or '-'} | score:{row.get('score') or 0}",
                            "timestamp": self._normalize_dt(row.get("updated_at")),
                        }
                    )
                cur.execute(
                    """
                    SELECT card_code, status, updated_at
                    FROM training_cards
                    WHERE incident_id = %s
                    ORDER BY updated_at ASC
                    """,
                    (int(incident_id),),
                )
                for row in cur.fetchall() or []:
                    timeline.append(
                        {
                            "kind": "training_card",
                            "title": row.get("card_code") or "Training card",
                            "detail": row.get("status") or "",
                            "timestamp": self._normalize_dt(row.get("updated_at")),
                        }
                    )
            conn.close()
        except Exception as exc:
            print(f"[DB] get_incident_timeline failed: {exc}")
        return sorted(timeline, key=lambda item: item.get("timestamp") or "")

    def get_incident_accountability_chain(self, incident_id: int):
        chain = {"incident": None, "responsibility_chain": [], "closure_gate": {}}
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM incident_cases WHERE id = %s", (int(incident_id),))
                incident = cur.fetchone() or None
                if not incident:
                    conn.close()
                    return chain
                chain["incident"] = {
                    "incident_id": int(incident["id"]),
                    "incident_code": incident.get("incident_code") or "",
                    "zone_name": incident.get("zone_name") or "",
                    "severity": incident.get("severity") or "",
                    "status": incident.get("status") or "",
                    "responsible_team": incident.get("responsible_team") or "",
                    "owner_name": incident.get("owner_name") or incident.get("suggested_owner") or "",
                }
                responsibility_chain = [
                    {"role": "device_source", "owner": incident.get("source_device_code") or "CAM-01", "status": "captured"},
                    {"role": "zone_owner", "owner": incident.get("zone_name") or "Main Workshop", "status": "flagged"},
                    {"role": "responsible_team", "owner": incident.get("responsible_team") or incident.get("zone_name") or "Main Workshop", "status": "assigned"},
                    {"role": "incident_owner", "owner": incident.get("suggested_owner") or incident.get("owner_name") or "Safety Supervisor", "status": incident.get("status") or "new"},
                ]
                cur.execute(
                    """
                    SELECT action_code, assignee, status, due_at
                    FROM corrective_actions
                    WHERE incident_id = %s
                    ORDER BY updated_at DESC
                    LIMIT 1
                    """,
                    (int(incident_id),),
                )
                action = cur.fetchone() or None
                if action:
                    responsibility_chain.append(
                        {
                            "role": "rectification_owner",
                            "owner": action.get("assignee") or "Safety Supervisor",
                            "status": action.get("status") or "open",
                            "due_at": self._normalize_dt(action.get("due_at")),
                            "action_code": action.get("action_code") or "",
                        }
                    )
                cur.execute(
                    """
                    SELECT review_code, reviewer, result, score
                    FROM verification_reviews
                    WHERE incident_id = %s
                    ORDER BY updated_at DESC
                    LIMIT 1
                    """,
                    (int(incident_id),),
                )
                review = cur.fetchone() or None
                if review:
                    responsibility_chain.append(
                        {
                            "role": "verifier",
                            "owner": review.get("reviewer") or "Safety Supervisor",
                            "status": review.get("result") or "pending",
                            "score": int(review.get("score") or 0),
                            "review_code": review.get("review_code") or "",
                        }
                    )
                chain["responsibility_chain"] = responsibility_chain
                chain["closure_gate"] = {
                    "incident_status": incident.get("status") or "",
                    "has_corrective_action": bool(action),
                    "has_verification_review": bool(review),
                    "can_close": bool(action and review and str(review.get("result") or "").lower() == "passed"),
                }
            conn.close()
        except Exception as exc:
            print(f"[DB] get_incident_accountability_chain failed: {exc}")
        return chain

    def update_training_card(self, card_id: int, payload: dict):
        fields = []
        values = []
        allowed = {"status", "summary_text", "followup_action"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        if payload.get("status") == "completed":
            fields.append("completed_at = %s")
            values.append(_now())
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(card_id))
        if not fields:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(f"UPDATE training_cards SET {', '.join(fields)} WHERE id = %s", tuple(values))
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("training_card_updated", "training_card", str(card_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_training_card failed: {exc}")
            return False

    def update_emergency_run(self, run_id: int, payload: dict):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM emergency_plan_runs WHERE id = %s", (int(run_id),))
                row = cur.fetchone() or None
                if not row:
                    conn.close()
                    return False
                stages = self._json_loads_list(row.get("stages_json"))
                current_index = int(row.get("current_stage_index") or 0)
                next_action = str(payload.get("action") or "").strip().lower()
                ack_by = str(payload.get("ack_by") or "").strip()
                ack_note = str(payload.get("ack_note") or "").strip()
                status = str(payload.get("status") or row.get("status") or "active").strip()
                if next_action == "advance":
                    current_index = min(current_index + 1, max(len(stages) - 1, 0))
                elif next_action == "rollback":
                    current_index = max(current_index - 1, 0)
                if payload.get("current_stage_index") is not None:
                    current_index = max(0, min(int(payload.get("current_stage_index")), max(len(stages) - 1, 0)))
                completed_at = None
                if status == "completed":
                    completed_at = _now()
                cur.execute(
                    """
                    UPDATE emergency_plan_runs
                    SET status = %s,
                        current_stage_index = %s,
                        latest_ack_by = %s,
                        latest_ack_note = %s,
                        completed_at = %s,
                        updated_at = %s
                    WHERE id = %s
                    """,
                    (status, current_index, ack_by, ack_note, completed_at, _now(), int(run_id)),
                )
            conn.commit()
            conn.close()
            self.add_audit_log("emergency_run_updated", "emergency_run", str(run_id), detail_text=str(payload))
            return True
        except Exception as exc:
            print(f"[DB] update_emergency_run failed: {exc}")
            return False

    def update_patrol_task(self, task_id: int, payload: dict):
        fields = []
        values = []
        allowed = {"status", "priority", "assignee", "checklist_text", "result_notes", "due_at"}
        for key, value in payload.items():
            if key not in allowed:
                continue
            fields.append(f"{key} = %s")
            values.append(value)
        if payload.get("status") == "completed":
            fields.append("completed_at = %s")
            values.append(_now())
        fields.append("updated_at = %s")
        values.append(_now())
        values.append(int(task_id))
        if not fields:
            return False
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(f"UPDATE patrol_tasks SET {', '.join(fields)} WHERE id = %s", tuple(values))
                updated = cur.rowcount > 0
            conn.commit()
            conn.close()
            if updated:
                self.add_audit_log("patrol_task_updated", "patrol_task", str(task_id), detail_text=str(payload))
            return updated
        except Exception as exc:
            print(f"[DB] update_patrol_task failed: {exc}")
            return False

    def generate_patrol_tasks(self):
        created = []
        try:
            zone_profiles = self.get_zone_profiles()[:3]
            critical_incidents = []
            device_rows = []
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, incident_code, zone_name, source_device_code, severity
                    FROM incident_cases
                    WHERE status NOT IN ('resolved', 'closed')
                      AND severity = 'critical'
                    ORDER BY updated_at DESC
                    LIMIT 5
                    """
                )
                critical_incidents = cur.fetchall() or []

                cur.execute(
                    """
                    SELECT device_code, zone_name, status
                    FROM devices
                    WHERE status <> 'online' OR enabled = 0
                    ORDER BY updated_at DESC
                    LIMIT 5
                    """
                )
                device_rows = cur.fetchall() or []
            conn.close()

            conn = self._get_conn()
            with conn.cursor() as cur:
                for profile in zone_profiles:
                    if profile["trend"] not in {"critical", "rising"}:
                        continue
                    title = f"{profile['zone_name']} zone focused patrol"
                    if self._task_exists(cur, title, profile["zone_name"], ""):
                        continue
                    task = {
                        "task_type": "zone_patrol",
                        "title": title,
                        "priority": "high" if profile["trend"] == "critical" else "medium",
                        "zone_name": profile["zone_name"],
                        "assignee": "安全巡检员",
                        "due_at": _now() + datetime.timedelta(hours=2),
                        "context": str(profile),
                    }
                    created.append(self.create_patrol_task(task))

                for row in critical_incidents:
                    title = f"Critical incident follow-up {row['incident_code']}"
                    if self._task_exists(cur, title, row.get("zone_name") or "", row.get("source_device_code") or ""):
                        continue
                    task = {
                        "task_type": "critical_incident_followup",
                        "title": title,
                        "priority": "critical",
                        "zone_name": row.get("zone_name") or "",
                        "source_device_code": row.get("source_device_code") or "",
                        "related_incident_id": int(row["id"]),
                        "assignee": "值班主管",
                        "due_at": _now() + datetime.timedelta(minutes=30),
                    }
                    created.append(self.create_patrol_task(task))

                for row in device_rows:
                    title = f"Device status check {row['device_code']}"
                    if self._task_exists(cur, title, row.get("zone_name") or "", row.get("device_code") or ""):
                        continue
                    task = {
                        "task_type": "device_offline_check",
                        "title": title,
                        "priority": "medium",
                        "zone_name": row.get("zone_name") or "",
                        "source_device_code": row.get("device_code") or "",
                        "assignee": "设备维护员",
                        "due_at": _now() + datetime.timedelta(hours=4),
                    }
                    created.append(self.create_patrol_task(task))
            conn.close()
        except Exception as exc:
            print(f"[DB] generate_patrol_tasks failed: {exc}")
        return {"created_count": len(created), "tasks": created}

    def get_audit_logs(self, limit: int = 100, action_type: str | None = None):
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                sql = "SELECT * FROM audit_logs WHERE 1 = 1"
                params = []
                if action_type:
                    sql += " AND action_type = %s"
                    params.append(action_type)
                sql += " ORDER BY id DESC LIMIT %s"
                params.append(int(limit))
                cur.execute(sql, tuple(params))
                rows = cur.fetchall() or []
            conn.close()
            for row in rows:
                row["created_at"] = self._normalize_dt(row.get("created_at"))
            return rows
        except Exception as exc:
            print(f"[DB] get_audit_logs failed: {exc}")
            return []

    def get_platform_overview(self):
        overview = {
            "summary": {
                "device_total": 0,
                "device_online": 0,
                "rule_total": 0,
                "rule_enabled": 0,
                "incident_open": 0,
                "incident_critical": 0,
                "avg_risk_score": 0,
                "audit_events_24h": 0,
            },
            "risk_by_zone": [],
            "incident_status": [],
            "top_devices": [],
            "health": self.get_health_summary(),
            "risk_engine": self.get_risk_engine_summary(),
        }
        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*) AS device_total,
                        SUM(CASE WHEN status = 'online' AND enabled = 1 THEN 1 ELSE 0 END) AS device_online,
                        COALESCE(AVG(risk_score), 0) AS avg_risk_score
                    FROM devices
                    """
                )
                row = cur.fetchone() or {}
                overview["summary"]["device_total"] = int(row.get("device_total") or 0)
                overview["summary"]["device_online"] = int(row.get("device_online") or 0)
                overview["summary"]["avg_risk_score"] = round(float(row.get("avg_risk_score") or 0), 1)

                cur.execute(
                    """
                    SELECT
                        COUNT(*) AS rule_total,
                        SUM(CASE WHEN enabled = 1 THEN 1 ELSE 0 END) AS rule_enabled
                    FROM rules
                    """
                )
                row = cur.fetchone() or {}
                overview["summary"]["rule_total"] = int(row.get("rule_total") or 0)
                overview["summary"]["rule_enabled"] = int(row.get("rule_enabled") or 0)

                cur.execute(
                    """
                    SELECT
                        SUM(CASE WHEN status NOT IN ('resolved', 'closed') THEN 1 ELSE 0 END) AS incident_open,
                        SUM(CASE WHEN severity = 'critical' AND status NOT IN ('resolved', 'closed') THEN 1 ELSE 0 END) AS incident_critical
                    FROM incident_cases
                    """
                )
                row = cur.fetchone() or {}
                overview["summary"]["incident_open"] = int(row.get("incident_open") or 0)
                overview["summary"]["incident_critical"] = int(row.get("incident_critical") or 0)

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM audit_logs
                    WHERE created_at >= DATE_SUB(NOW(), INTERVAL 24 HOUR)
                    """
                )
                row = cur.fetchone() or {}
                overview["summary"]["audit_events_24h"] = int(row.get("total") or 0)

                cur.execute(
                    """
                    SELECT zone_name, ROUND(AVG(risk_score), 1) AS risk_score, COUNT(*) AS device_count
                    FROM devices
                    GROUP BY zone_name
                    ORDER BY risk_score DESC
                    LIMIT 6
                    """
                )
                overview["risk_by_zone"] = cur.fetchall() or []

                cur.execute(
                    """
                    SELECT status, COUNT(*) AS total
                    FROM incident_cases
                    GROUP BY status
                    ORDER BY total DESC
                    """
                )
                overview["incident_status"] = cur.fetchall() or []

                cur.execute(
                    """
                    SELECT device_code, name, status, risk_score, zone_name
                    FROM devices
                    ORDER BY risk_score DESC, updated_at DESC
                    LIMIT 5
                    """
                )
                overview["top_devices"] = cur.fetchall() or []
            conn.close()
        except Exception as exc:
            print(f"[DB] get_platform_overview failed: {exc}")
        return overview

    def get_defense_snapshot(self):
        snapshot = {
            "summary": {
                "alerts_total": 0,
                "alerts_7d": 0,
                "incidents_total": 0,
                "closure_rate": 0.0,
                "avg_ack_minutes": 0.0,
                "avg_resolve_hours": 0.0,
            },
            "top_rule": {"rule_name": "暂无数据", "total": 0},
            "top_zone": {"zone_name": "暂无数据", "risk_score": 0, "device_count": 0},
            "top_alert_type": {"violation_type": "unknown", "total": 0},
            "incident_status": [],
            "daily_alerts": [],
            "workflow": [
                {
                    "step": "01",
                    "title": "实时检测",
                    "detail": "摄像头视频流进入 YOLO 检测器，输出人员与烟火目标结果。",
                },
                {
                    "step": "02",
                    "title": "规则过滤",
                    "detail": "结合电子围栏、规则优先级与时序平滑，减少瞬时误报。",
                },
                {
                    "step": "03",
                    "title": "告警升级",
                    "detail": "检测告警自动写入档案，并升级为可跟踪的事件工单。",
                },
                {
                    "step": "04",
                    "title": "闭环处置",
                    "detail": "支持责任人认领、处理记录、状态流转和审计留痕。",
                },
                {
                    "step": "05",
                    "title": "AI总结",
                    "detail": "基于历史告警自动生成安全分析报告并推送到邮件或企微。",
                },
            ],
            "innovation_points": [
                "将目标检测、规则引擎、工单流转和消息通知整合到一个平台，而不是单点演示检测结果。",
                "引入时序平滑和区域约束，降低单帧误检对业务告警的影响。",
                "将检测结果结构化沉淀为设备、规则、事件、审计四类数据资产，便于答辩时强调工程化能力。",
                "接入 AI 问答与自动报告，让系统具备从识别到总结的辅助决策能力。",
            ],
            "talking_points": [],
        }

        try:
            conn = self._get_conn()
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) AS total FROM alerts")
                snapshot["summary"]["alerts_total"] = int((cur.fetchone() or {}).get("total") or 0)

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM alerts
                    WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                    """
                )
                snapshot["summary"]["alerts_7d"] = int((cur.fetchone() or {}).get("total") or 0)

                cur.execute("SELECT COUNT(*) AS total FROM incident_cases")
                incidents_total = int((cur.fetchone() or {}).get("total") or 0)
                snapshot["summary"]["incidents_total"] = incidents_total

                cur.execute(
                    """
                    SELECT COUNT(*) AS total
                    FROM incident_cases
                    WHERE status IN ('resolved', 'closed')
                    """
                )
                closed_total = int((cur.fetchone() or {}).get("total") or 0)
                snapshot["summary"]["closure_rate"] = round(
                    (closed_total / incidents_total) * 100, 1
                ) if incidents_total else 0.0

                cur.execute(
                    """
                    SELECT AVG(TIMESTAMPDIFF(MINUTE, created_at, acknowledged_at)) AS avg_minutes
                    FROM incident_cases
                    WHERE acknowledged_at IS NOT NULL
                    """
                )
                snapshot["summary"]["avg_ack_minutes"] = round(
                    float((cur.fetchone() or {}).get("avg_minutes") or 0), 1
                )

                cur.execute(
                    """
                    SELECT AVG(TIMESTAMPDIFF(MINUTE, created_at, resolved_at)) AS avg_minutes
                    FROM incident_cases
                    WHERE resolved_at IS NOT NULL
                    """
                )
                avg_resolve_minutes = float((cur.fetchone() or {}).get("avg_minutes") or 0)
                snapshot["summary"]["avg_resolve_hours"] = round(avg_resolve_minutes / 60.0, 1)

                cur.execute(
                    """
                    SELECT rule_name, COUNT(*) AS total
                    FROM incident_cases
                    GROUP BY rule_name
                    ORDER BY total DESC, rule_name ASC
                    LIMIT 1
                    """
                )
                top_rule = cur.fetchone() or {}
                if top_rule:
                    snapshot["top_rule"] = {
                        "rule_name": top_rule.get("rule_name") or "通用安全规则",
                        "total": int(top_rule.get("total") or 0),
                    }

                cur.execute(
                    """
                    SELECT zone_name, ROUND(AVG(risk_score), 1) AS risk_score, COUNT(*) AS device_count
                    FROM devices
                    GROUP BY zone_name
                    ORDER BY risk_score DESC, device_count DESC
                    LIMIT 1
                    """
                )
                top_zone = cur.fetchone() or {}
                if top_zone:
                    snapshot["top_zone"] = {
                        "zone_name": top_zone.get("zone_name") or "未命名区域",
                        "risk_score": float(top_zone.get("risk_score") or 0),
                        "device_count": int(top_zone.get("device_count") or 0),
                    }

                cur.execute(
                    """
                    SELECT violation_type, COUNT(*) AS total
                    FROM alerts
                    WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
                    GROUP BY violation_type
                    ORDER BY total DESC, violation_type ASC
                    LIMIT 1
                    """
                )
                top_type = cur.fetchone() or {}
                if top_type:
                    snapshot["top_alert_type"] = {
                        "violation_type": top_type.get("violation_type") or "unknown",
                        "total": int(top_type.get("total") or 0),
                    }

                cur.execute(
                    """
                    SELECT status, COUNT(*) AS total
                    FROM incident_cases
                    GROUP BY status
                    ORDER BY total DESC, status ASC
                    """
                )
                snapshot["incident_status"] = cur.fetchall() or []

                cur.execute(
                    """
                    SELECT DATE(timestamp) AS day, COUNT(*) AS total
                    FROM alerts
                    WHERE timestamp >= DATE_SUB(CURDATE(), INTERVAL 6 DAY)
                    GROUP BY DATE(timestamp)
                    ORDER BY day ASC
                    """
                )
                for row in cur.fetchall() or []:
                    day = row.get("day")
                    snapshot["daily_alerts"].append(
                        {
                            "date": day.strftime("%Y-%m-%d") if hasattr(day, "strftime") else str(day),
                            "count": int(row.get("total") or 0),
                        }
                    )
            conn.close()
        except Exception as exc:
            print(f"[DB] get_defense_snapshot failed: {exc}")

        top_zone_name = snapshot["top_zone"]["zone_name"]
        top_rule_name = snapshot["top_rule"]["rule_name"]
        top_type_label = self._violation_label(snapshot["top_alert_type"]["violation_type"])
        closure_rate = snapshot["summary"]["closure_rate"]
        avg_ack_minutes = snapshot["summary"]["avg_ack_minutes"]
        if closure_rate > 0 or avg_ack_minutes > 0:
            closing_point = (
                f"事件闭环率达到 {closure_rate}%，平均响应 {avg_ack_minutes} 分钟，"
                "能体现系统的管理价值而不只是算法指标。"
            )
        else:
            closing_point = (
                "当前大部分事件仍处于新建或待认领状态，答辩时可以强调系统已经完成了事件留痕与流转设计，"
                "后续可继续补充更多真实处置数据来验证闭环效率。"
            )

        snapshot["talking_points"] = [
            f"系统当前已沉淀 {snapshot['summary']['alerts_total']} 条告警记录和 {snapshot['summary']['incidents_total']} 条事件工单，说明平台不仅能识别，还能留痕和管理。",
            f"近 7 天最常见的风险类型是 {top_type_label}，可结合 {top_zone_name} 区域展开原因分析与整改建议。",
            f"规则命中最高的是 {top_rule_name}，答辩时可以据此说明规则配置如何反映真实业务风险。",
            closing_point,
        ]
        return snapshot


alert_manager = AlertManager()
