from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT_PATH = ROOT / "tmp" / "model_quality_report.json"


MODEL_SPECS = {
    "safety": {
        "results": ROOT / "runs" / "detect" / "workshop_safety_model6" / "results.csv",
        "weights": ROOT / "runs" / "detect" / "workshop_safety_model6" / "weights" / "best.pt",
        "thresholds": {
            "metrics/mAP50(B)": 0.95,
            "metrics/recall(B)": 0.90,
            "metrics/mAP50-95(B)": 0.75,
        },
    },
    "fire_smoke": {
        "results": ROOT / "runs" / "detect" / "runs" / "detect" / "fire_smoke_model" / "results.csv",
        "weights": ROOT / "models" / "fire_smoke.pt",
        "thresholds": {
            "metrics/mAP50(B)": 0.85,
            "metrics/recall(B)": 0.80,
            "metrics/mAP50-95(B)": 0.55,
        },
    },
}


def parse_float(value: Any) -> float | None:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def load_results(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as file_obj:
        return list(csv.DictReader(file_obj))


def summarize_metric(rows: list[dict[str, str]], metric_name: str) -> dict[str, float | None]:
    values = [parse_float(row.get(metric_name)) for row in rows]
    clean_values = [value for value in values if value is not None]
    if not clean_values:
        return {"last": None, "best": None}
    return {"last": clean_values[-1], "best": max(clean_values)}


def evaluate_model(name: str, spec: dict[str, Any]) -> dict[str, Any]:
    results_path = Path(spec["results"])
    rows = load_results(results_path)
    metrics = {
        metric_name: summarize_metric(rows, metric_name)
        for metric_name in spec["thresholds"]
    }
    failures = []
    for metric_name, threshold in spec["thresholds"].items():
        best_value = metrics[metric_name]["best"]
        if best_value is None or best_value < threshold:
            failures.append(
                {
                    "metric": metric_name,
                    "best": best_value,
                    "threshold": threshold,
                }
            )
    weights_path = Path(spec["weights"])
    if not weights_path.exists():
        failures.append(
            {
                "metric": "weights",
                "best": None,
                "threshold": "file exists",
            }
        )
    return {
        "name": name,
        "status": "pass" if not failures else "insufficient",
        "epochs": len(rows),
        "results_path": str(results_path),
        "weights_path": str(weights_path),
        "weights_exists": weights_path.exists(),
        "metrics": metrics,
        "thresholds": spec["thresholds"],
        "failures": failures,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate trained model metrics against production thresholds.")
    parser.add_argument("--json-output", default=str(DEFAULT_REPORT_PATH), help="Path to write JSON report.")
    parser.add_argument("--fail-on-insufficient", action="store_true", help="Return exit code 2 when any model fails.")
    args = parser.parse_args()

    evaluations = [evaluate_model(name, spec) for name, spec in MODEL_SPECS.items()]
    insufficient = [item for item in evaluations if item["status"] != "pass"]
    report = {
        "status": "pass" if not insufficient else "insufficient",
        "models": evaluations,
        "recommendations": [
            {
                "model": item["name"],
                "action": "continue_training",
                "reason": item["failures"],
            }
            for item in insufficient
        ],
    }

    output_path = Path(args.json_output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    for item in evaluations:
        print(f"[{item['status'].upper()}] {item['name']} epochs={item['epochs']} weights={item['weights_exists']}")
        for metric_name, values in item["metrics"].items():
            threshold = item["thresholds"][metric_name]
            best = values["best"]
            print(f"  {metric_name}: best={best if best is not None else 'N/A'} threshold={threshold}")
    print(f"Report written: {output_path}")

    if insufficient and args.fail_on_insufficient:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
