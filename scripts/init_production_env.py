"""
Initialize production-safe secrets in .env.

The script updates weak/default deployment values, creates a timestamped backup,
and prints the generated admin password once.
"""

from __future__ import annotations

import argparse
import datetime as dt
import secrets
import string
from pathlib import Path


DEFAULT_API_TOKEN = "workshop_safety_admin_token_2026"
DEFAULT_ADMIN_PASSWORD = "admin123"
EXAMPLE_API_TOKEN = "change_me_to_a_strong_random_string"


def generate_password(length: int = 20) -> str:
    alphabet = string.ascii_letters + string.digits + "!@#$%^&*_-+="
    while True:
        password = "".join(secrets.choice(alphabet) for _ in range(length))
        if (
            any(char.islower() for char in password)
            and any(char.isupper() for char in password)
            and any(char.isdigit() for char in password)
            and any(char in "!@#$%^&*_-+=" for char in password)
        ):
            return password


def parse_env(lines: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def should_replace_secret(current: str, defaults: set[str], min_length: int, force: bool) -> bool:
    if force:
        return True
    normalized = (current or "").strip()
    return not normalized or normalized in defaults or len(normalized) < min_length


def update_env_lines(lines: list[str], updates: dict[str, str]) -> list[str]:
    remaining = dict(updates)
    output: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                output.append(f"{key}={remaining.pop(key)}\n")
                continue
        output.append(line if line.endswith("\n") else f"{line}\n")
    if remaining:
        if output and output[-1].strip():
            output.append("\n")
        output.append("# Production initialization\n")
        for key, value in remaining.items():
            output.append(f"{key}={value}\n")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate production-safe .env secrets.")
    parser.add_argument("--env-file", default=".env", help="Path to the .env file to update.")
    parser.add_argument("--admin-username", default=None, help="Admin username to write when missing.")
    parser.add_argument("--force", action="store_true", help="Replace existing strong secrets too.")
    parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing.")
    parser.add_argument("--show-token", action="store_true", help="Print the generated API token once.")
    args = parser.parse_args()

    env_path = Path(args.env_file)
    lines = env_path.read_text(encoding="utf-8").splitlines(keepends=True) if env_path.exists() else []
    current = parse_env(lines)

    updates: dict[str, str] = {"APP_ENV": "production"}
    generated_admin_password = None
    generated_api_token = None

    if should_replace_secret(
        current.get("API_TOKEN", ""),
        {DEFAULT_API_TOKEN, EXAMPLE_API_TOKEN},
        min_length=24,
        force=args.force,
    ):
        generated_api_token = secrets.token_urlsafe(36)
        updates["API_TOKEN"] = generated_api_token

    if should_replace_secret(
        current.get("ADMIN_PASSWORD", ""),
        {DEFAULT_ADMIN_PASSWORD, "admin", "password"},
        min_length=12,
        force=args.force,
    ):
        generated_admin_password = generate_password()
        updates["ADMIN_PASSWORD"] = generated_admin_password

    if args.admin_username:
        updates["ADMIN_USERNAME"] = args.admin_username
    elif not current.get("ADMIN_USERNAME"):
        updates["ADMIN_USERNAME"] = "admin"

    updates.setdefault("LOGIN_MAX_ATTEMPTS", current.get("LOGIN_MAX_ATTEMPTS", "5") or "5")
    updates.setdefault("LOGIN_WINDOW_SECONDS", current.get("LOGIN_WINDOW_SECONDS", "300") or "300")

    if args.dry_run:
        print(f"Would update {env_path}: {', '.join(sorted(updates))}")
        return 0

    if env_path.exists():
        timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = env_path.with_name(f"{env_path.name}.bak.{timestamp}")
        backup_path.write_text("".join(lines), encoding="utf-8")
        print(f"Backup created: {backup_path}")

    env_path.write_text("".join(update_env_lines(lines, updates)), encoding="utf-8")
    print(f"Updated: {env_path}")
    print(f"ADMIN_USERNAME={updates.get('ADMIN_USERNAME', current.get('ADMIN_USERNAME', 'admin'))}")
    if generated_admin_password:
        print(f"ADMIN_PASSWORD={generated_admin_password}")
    else:
        print("ADMIN_PASSWORD kept existing strong value")
    if generated_api_token and args.show_token:
        print(f"API_TOKEN={generated_api_token}")
    elif generated_api_token:
        print("API_TOKEN generated and written; rerun with --show-token only if you need to copy it.")
    else:
        print("API_TOKEN kept existing strong value")
    print("Store the generated credentials in a password manager before restarting production.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
