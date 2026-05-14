import os
import sys


def main() -> int:
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)

    os.environ["ENABLE_STARTUP_SCHEMA_INIT"] = "1"
    os.environ["ENABLE_STARTUP_SEED"] = "1"
    os.environ["ENABLE_STARTUP_INCIDENT_SYNC"] = "1"

    from core.alert_manager import alert_manager

    print(f"Database bootstrap complete for {alert_manager.db_name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
