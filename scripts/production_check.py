from __future__ import annotations

import os
import sys
from pathlib import Path

import pymysql
from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_API_TOKEN = "workshop_safety_admin_token_2026"
DEFAULT_ADMIN_PASSWORD = "admin123"


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def first_existing(paths: list[Path]) -> Path:
    for path in paths:
        if path.exists():
            return path
    return paths[0]


def check_secret(name: str, value: str, insecure_values: set[str], min_length: int = 12) -> tuple[bool, str]:
    if not value:
        return False, f"{name} is empty"
    if value in insecure_values:
        return False, f"{name} still uses a default/example value"
    if len(value) < min_length:
        return False, f"{name} should be at least {min_length} characters"
    return True, "configured"


def check_writable_dir(relative_path: str) -> tuple[bool, str]:
    path = ROOT / relative_path
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write_check"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True, str(path)
    except Exception as exc:
        return False, str(exc)


def check_database() -> tuple[bool, str]:
    try:
        conn = pymysql.connect(
            host=env("DB_HOST", "localhost"),
            user=env("DB_USER", "root"),
            password=env("DB_PASSWORD", "123456"),
            database=env("DB_NAME", "workshop_safety_db"),
            connect_timeout=int(env("DB_CONNECT_TIMEOUT", "5")),
            read_timeout=int(env("DB_READ_TIMEOUT", "10")),
            write_timeout=int(env("DB_WRITE_TIMEOUT", "10")),
        )
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
        conn.close()
        return True, f"{env('DB_HOST', 'localhost')}/{env('DB_NAME', 'workshop_safety_db')}"
    except Exception as exc:
        return False, str(exc)


def check_model() -> tuple[bool, str]:
    configured = ROOT / env("WORKSHOP_MODEL_PATH", "runs/detect/workshop_safety_model6/weights/best.pt")
    selected = first_existing([configured, ROOT / "yolo26n.pt", ROOT / "yolov8n.pt"])
    if selected.exists():
        return True, str(selected)
    return False, f"missing model, expected {configured}"


def check_login_rate_limit() -> tuple[bool, str]:
    try:
        attempts = int(env("LOGIN_MAX_ATTEMPTS", "5"))
        window = int(env("LOGIN_WINDOW_SECONDS", "300"))
    except ValueError:
        return False, "LOGIN_MAX_ATTEMPTS and LOGIN_WINDOW_SECONDS must be integers"
    if attempts < 1:
        return False, "LOGIN_MAX_ATTEMPTS must be at least 1"
    if window < 60:
        return False, "LOGIN_WINDOW_SECONDS should be at least 60"
    if attempts > 20:
        return False, "LOGIN_MAX_ATTEMPTS is too high for production"
    return True, f"{attempts} attempts per {window} seconds"


def main() -> int:
    load_dotenv(ROOT / ".env")
    app_env = env("APP_ENV", "development").lower()
    production = app_env in {"production", "prod"}

    checks: list[tuple[str, bool, str, bool]] = []
    checks.append(("database", *check_database(), True))
    checks.append(("model", *check_model(), True))
    for directory in ("alerts", "uploads", "outputs", "static"):
        checks.append((f"writable:{directory}", *check_writable_dir(directory), True))

    token_ok, token_detail = check_secret(
        "API_TOKEN",
        env("API_TOKEN", DEFAULT_API_TOKEN),
        {DEFAULT_API_TOKEN, "change_me_to_a_strong_random_string"},
        min_length=24,
    )
    checks.append(("api_token", token_ok, token_detail, production))

    password_ok, password_detail = check_secret(
        "ADMIN_PASSWORD",
        env("ADMIN_PASSWORD", DEFAULT_ADMIN_PASSWORD),
        {DEFAULT_ADMIN_PASSWORD, "admin", "password"},
        min_length=12,
    )
    checks.append(("admin_password", password_ok, password_detail, production))
    checks.append(("login_rate_limit", *check_login_rate_limit(), production))

    failed_required = False
    for name, ok, detail, required in checks:
        if ok:
            prefix = "OK"
        elif required:
            prefix = "FAIL"
            failed_required = True
        else:
            prefix = "WARN"
        print(f"[{prefix}] {name}: {detail}")

    if failed_required:
        print("\nProduction check failed. Fix the FAIL items before deployment.")
        return 1

    print(f"\nProduction check passed for APP_ENV={app_env}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
