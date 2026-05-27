from __future__ import annotations

import argparse
import csv
import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def latest_path(pattern: str, base: Path) -> Path | None:
    paths = list(base.glob(pattern))
    if not paths:
        return None
    return max(paths, key=lambda path: path.stat().st_mtime)


def read_tail(path: Path, max_lines: int = 80) -> list[str]:
    if not path or not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return lines[-max_lines:]


def latest_fire_run() -> Path | None:
    detect_dir = ROOT / "runs" / "detect" / "runs" / "detect"
    if not detect_dir.exists():
        return None
    runs = [
        path
        for path in detect_dir.iterdir()
        if path.is_dir() and path.name.startswith("fire_smoke_model")
    ]
    if not runs:
        return None
    return max(runs, key=lambda path: path.stat().st_mtime)


def parse_results(path: Path | None) -> dict:
    if not path or not path.exists():
        return {"exists": False, "epochs": 0, "latest": {}, "best": {}}
    rows = list(csv.DictReader(path.open("r", encoding="utf-8", newline="")))
    latest = rows[-1] if rows else {}
    best = {}
    for metric in ("metrics/mAP50(B)", "metrics/recall(B)", "metrics/mAP50-95(B)"):
        values = []
        for row in rows:
            try:
                values.append(float(str(row.get(metric, "")).strip()))
            except ValueError:
                pass
        best[metric] = max(values) if values else None
    return {
        "exists": True,
        "epochs": len(rows),
        "latest": latest,
        "best": best,
    }


def parse_progress(lines: list[str]) -> str:
    progress_pattern = re.compile(r"(\d+)/(\d+).+?(\d+)/(\d+).+?(\d+\.\d+|\d+)it/s")
    for line in reversed(lines):
        match = progress_pattern.search(line)
        if match:
            epoch_current, epoch_total, batch_current, batch_total, speed = match.groups()
            return f"epoch {epoch_current}/{epoch_total}, batch {batch_current}/{batch_total}, {speed} it/s"
    return "no active progress line found"


def gpu_summary() -> str:
    try:
        output = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=5,
        ).strip()
        return output or "nvidia-smi returned no GPU rows"
    except Exception as exc:
        return f"nvidia-smi unavailable: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Show local training status for fire/smoke model runs.")
    parser.add_argument("--tail", type=int, default=30, help="Number of latest log lines to print.")
    args = parser.parse_args()

    log_path = latest_path("train_fire_*.out.log", ROOT / "tmp")
    err_path = latest_path("train_fire_*.err.log", ROOT / "tmp")
    run_path = latest_fire_run()
    results = parse_results(run_path / "results.csv" if run_path else None)
    tail_lines = read_tail(log_path, args.tail) if log_path else []

    print(f"run_dir: {run_path or 'N/A'}")
    print(f"stdout: {log_path or 'N/A'}")
    print(f"stderr: {err_path or 'N/A'}")
    print(f"progress: {parse_progress(tail_lines)}")
    print(f"gpu: {gpu_summary()}")
    print(f"results_exists: {results['exists']}")
    print(f"epochs_recorded: {results['epochs']}")
    if results["best"]:
        for metric, value in results["best"].items():
            print(f"best {metric}: {value}")
    if tail_lines:
        print("\n--- log tail ---")
        for line in tail_lines:
            print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
