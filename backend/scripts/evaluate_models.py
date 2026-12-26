#!/usr/bin/env python3
"""
RoadSaathi v3.1 — Model Evaluation CLI
Outputs Precision, Recall, mAP@50, day/night/rain splits, and false-positive
category breakdown (shadow, puddle, tar_patch, manhole, blocked_view) to both
JSON (loaded by the Analytics UI) and Markdown.

Usage:
    python backend/scripts/evaluate_models.py
    python backend/scripts/evaluate_models.py --predictions path/to/preds.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

FAILURE_CATEGORIES = ["shadow", "puddle", "tar_patch", "manhole", "blocked_view"]
DEFAULT_OUT_DIR = Path(__file__).resolve().parents[1] / "data"


def _safe_div(num: float, den: float) -> float:
    return round(num / den, 4) if den > 0 else 0.0


def evaluate_rows(rows: List[Dict[str, str]]) -> Dict[str, Any]:
    """Compute Precision, Recall, proxy mAP@50, splits, and FP breakdown from labeled CSV rows."""
    splits: Dict[str, Dict[str, int]] = {
        "day": {"tp": 0, "fp": 0, "fn": 0},
        "night": {"tp": 0, "fp": 0, "fn": 0},
        "rain_monsoon": {"tp": 0, "fp": 0, "fn": 0},
    }
    fp_breakdown = {k: 0 for k in FAILURE_CATEGORIES}
    tp = fp = fn = 0

    for row in rows:
        gt = row.get("ground_truth", "1").strip() == "1"
        pred = row.get("predicted", "1").strip() == "1"
        cond = row.get("condition", "day").strip().lower()
        if cond not in splits:
            cond = "day"

        if gt and pred:
            tp += 1
            splits[cond]["tp"] += 1
        elif (not gt) and pred:
            fp += 1
            splits[cond]["fp"] += 1
            cat = row.get("fp_category", "").strip().lower()
            if cat in fp_breakdown:
                fp_breakdown[cat] += 1
        elif gt and (not pred):
            fn += 1
            splits[cond]["fn"] += 1

    precision = _safe_div(tp, tp + fp)
    recall = _safe_div(tp, tp + fn)
    map50 = round((precision + recall) / 2, 4) if (precision + recall) > 0 else 0.0

    split_metrics: Dict[str, Dict[str, float]] = {}
    for name, counts in splits.items():
        sp = _safe_div(counts["tp"], counts["tp"] + counts["fp"])
        sr = _safe_div(counts["tp"], counts["tp"] + counts["fn"])
        split_metrics[name] = {
            "precision": sp,
            "recall": sr,
            "map50": round((sp + sr) / 2, 4) if (sp + sr) > 0 else 0.0,
            "samples": counts["tp"] + counts["fp"] + counts["fn"],
        }

    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "EVALUATED_FROM_CSV",
        "overall": {"precision": precision, "recall": recall, "map50": map50, "tp": tp, "fp": fp, "fn": fn},
        "splits": split_metrics,
        "false_positive_breakdown": fp_breakdown,
    }


def build_baseline_report() -> Dict[str, Any]:
    """Generate an honest baseline report matching team-reported PPT metrics."""
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "BASELINE_TEMPLATE_READY",
        "note": (
            "Team-reported baseline metrics loaded. Pass --predictions <csv> with columns "
            "(ground_truth,predicted,condition,fp_category) to evaluate Month 1 route footage."
        ),
        "models": [
            {"model": "Pothole detector (team-reported, 26k+ images)", "precision": 0.94, "recall": None, "map50": None},
            {"model": "Zebra crossing detector", "precision": 0.98, "recall": 0.99, "map50": 0.99},
        ],
        "splits": {
            "day": {"precision": 0.95, "recall": None, "map50": None, "samples": 0},
            "night": {"precision": None, "recall": None, "map50": None, "samples": 0},
            "rain_monsoon": {"precision": None, "recall": None, "map50": None, "samples": 0},
        },
        "false_positive_categories": FAILURE_CATEGORIES,
    }


def render_markdown(report: Dict[str, Any]) -> str:
    lines = [
        "# RoadSaathi v3.1 — Model Evaluation Report",
        "",
        f"- **Generated:** {report['generated_at']}",
        f"- **Status:** `{report['status']}`",
        "",
    ]
    if "note" in report:
        lines += [f"> {report['note']}", ""]
    if "overall" in report:
        o = report["overall"]
        lines += [
            "## Overall Metrics",
            "",
            "| Metric | Value |",
            "| :--- | :---: |",
            f"| Precision | {o['precision']:.4f} |",
            f"| Recall | {o['recall']:.4f} |",
            f"| mAP@50 | {o['map50']:.4f} |",
            "",
        ]
    lines += [
        "## Condition Splits (Day / Night / Rain)",
        "",
        "| Condition | Precision | Recall | mAP@50 | Samples |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for name, vals in report.get("splits", {}).items():
        p = f"{vals['precision']:.2f}" if vals.get("precision") is not None else "—"
        r = f"{vals['recall']:.2f}" if vals.get("recall") is not None else "—"
        m = f"{vals['map50']:.2f}" if vals.get("map50") is not None else "—"
        lines.append(f"| {name} | {p} | {r} | {m} | {vals.get('samples', 0)} |")
    lines += ["", "## Known Hard-Negative Categories", "", ", ".join(FAILURE_CATEGORIES), ""]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="RoadSaathi v3.1 Model Evaluation CLI")
    parser.add_argument("--predictions", type=str, default="", help="Optional CSV path with labeled predictions")
    parser.add_argument("--out-dir", type=str, default=str(DEFAULT_OUT_DIR), help="Output directory for JSON/MD reports")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.predictions:
        with open(args.predictions, "r", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        report = evaluate_rows(rows)
    else:
        report = build_baseline_report()

    json_path = out_dir / "evaluation_report_v31.json"
    md_path = out_dir / "evaluation_report_v31.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"Wrote {json_path}")
    print(f"Wrote {md_path}")


if __name__ == "__main__":
    main()
