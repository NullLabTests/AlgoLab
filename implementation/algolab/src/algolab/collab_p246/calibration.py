"""Dev-only calibration gate for Protocol 246.

Uses development split only. Never reads or evaluates holdout.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from algolab.util import utc_now

from .evaluator import evaluate_strategy
from .strategy import default_baseline_policy
from .tasks import FAMILIES, generate_suite, suite_manifest

CALIBRATION_VERSION = "246-calibration-v1"


def _task_signature(task: dict[str, Any]) -> tuple:
    examples = tuple((json.dumps(ex["inp"], sort_keys=True), json.dumps(ex["out"], sort_keys=True)) for ex in task.get("examples", []))
    return (task.get("family"), task.get("spec", {}).get("op") or task.get("spec", {}).get("step1") or task.get("spec", {}).get("map_op"), examples)


def run_dev_calibration(*, out_path: Path, seeds: list[int] | None = None, budget_evals: int = 120, min_solved_rate: float = 0.10, max_solved_rate: float = 0.85) -> dict[str, Any]:
    seeds = list(seeds or [101, 103, 107])
    suite = generate_suite()
    baseline = default_baseline_policy()
    report: dict[str, Any] = {
        "protocol_id": "protocol-246",
        "calibration_version": CALIBRATION_VERSION,
        "created_at_utc": utc_now(),
        "uses_dev_only": True,
        "holdout_used": False,
        "seeds": seeds,
        "budget_evals": budget_evals,
        "thresholds": {"min_solved_rate": min_solved_rate, "max_solved_rate": max_solved_rate},
        "task_suite": suite_manifest(),
        "families": {},
        "eligible_families": [],
        "ineligible_families": [],
    }
    for family in FAMILIES:
        dev_tasks = suite[family]["dev"]
        # duplicate/trivial checks
        sigs = [_task_signature(t.to_dict()) for t in dev_tasks]
        duplicate_signatures = len(sigs) - len(set(sigs))
        example_outputs = [tuple(json.dumps(ex["out"], sort_keys=True) for ex in t.examples) for t in dev_tasks]
        unique_output_profiles = len(set(example_outputs))
        per_seed = []
        for seed in seeds:
            ev = evaluate_strategy(family=family, split="dev", tasks=dev_tasks, policy=baseline, budget_evals=budget_evals, seed=seed)
            per_seed.append({
                "seed": seed,
                "solved_rate": ev.solved_rate,
                "solved_per_100_evals": ev.solved_per_100_evals,
                "tasks_solved": ev.tasks_solved,
                "tasks_total": ev.tasks_total,
            })
        mean_solved_rate = sum(x["solved_rate"] for x in per_seed) / len(per_seed)
        rates = [x["solved_rate"] for x in per_seed]
        variation = max(rates) - min(rates)
        has_headroom = mean_solved_rate <= max_solved_rate
        non_trivial = mean_solved_rate >= min_solved_rate
        no_duplicates = duplicate_signatures == 0
        adequate_variation = unique_output_profiles >= max(3, len(dev_tasks) // 2)
        eligible = bool(has_headroom and non_trivial and no_duplicates and adequate_variation)
        fam_report = {
            "family": family,
            "dev_task_count": len(dev_tasks),
            "duplicate_signatures": duplicate_signatures,
            "unique_output_profiles": unique_output_profiles,
            "mean_solved_rate": mean_solved_rate,
            "min_solved_rate_observed": min(rates),
            "max_solved_rate_observed": max(rates),
            "variation_solved_rate": variation,
            "has_headroom": has_headroom,
            "non_trivial": non_trivial,
            "no_duplicates": no_duplicates,
            "adequate_variation": adequate_variation,
            "eligible": eligible,
            "per_seed": per_seed,
            "decision": "ELIGIBLE" if eligible else "INELIGIBLE",
        }
        report["families"][family] = fam_report
        (report["eligible_families"] if eligible else report["ineligible_families"]).append(family)

    report["gate_pass"] = len(report["ineligible_families"]) == 0 and len(report["eligible_families"]) == len(FAMILIES)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report
