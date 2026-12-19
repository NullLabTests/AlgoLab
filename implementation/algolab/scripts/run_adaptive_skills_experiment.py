#!/usr/bin/env python3
"""Run the reproducible adaptive-skills-v1 experiment bundle.

The run is CPU-only and deterministic when ``--timestamp`` is fixed (the
committed bundle uses ``2026-12-19T00:00:00+00:00``). It executes:

1. extraction of PROPOSED skills from dev-split structured evidence;
2. independent validation on fresh validation seeds;
3. retrieval and bounded composition, plus independent composition validation;
4. holdout evaluation of BASELINE, ADAPTIVE and ablations with equal per-task
   eval budgets, paired task-level analyses and bootstrap intervals;
5. fail-closed bundle verification plus export of example skill packages.

Usage (from implementation/algolab):

    PYTHONPATH=src .venv/bin/python scripts/run_adaptive_skills_experiment.py \\
        [--out experiments/adaptive-skills-v1] [--force]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from algolab.adaptive_skills.evaluation import (  # noqa: E402
    DEFAULT_BUDGET_PER_TASK,
    DEFAULT_TRIAL_SEEDS,
    run_adaptive_skills_evaluation,
)
from algolab.adaptive_skills.audit import validate_evidence_bundle  # noqa: E402

DEFAULT_TIMESTAMP = "2026-12-19T00:00:00+00:00"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _rechecksum(out_dir: Path) -> None:
    lines: list[str] = []
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(out_dir).as_posix()
        if rel == "checksums.sha256":
            continue
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {rel}")
    (out_dir / "checksums.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _export_examples(out_dir: Path) -> None:
    """Copy representative skill packages and provenance excerpts as standalone examples."""
    skills = json.loads((out_dir / "skills.json").read_text(encoding="utf-8"))["skills"]
    examples_root = out_dir / "examples"
    if examples_root.exists():
        shutil.rmtree(examples_root)
    for skill in skills:
        sid = str(skill["skill_id"])
        version = int(skill["version"])
        status = str(skill["status"])
        if status == "VALIDATED":
            bucket = "validated"
        elif status == "REJECTED":
            bucket = "rejected"
        elif status == "PROPOSED":
            bucket = "proposed"
        else:
            bucket = status.lower()
        src = out_dir / "skill_store" / "revisions" / sid / f"v{version}.json"
        dst = examples_root / bucket / sid / f"v{version}.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())

    provenance = json.loads(
        (out_dir / "provenance_events.json").read_text(encoding="utf-8")
    )
    by_stage: dict[str, dict] = {}
    for entry in provenance["provenance"]:
        by_stage.setdefault(str(entry["stage"]), entry)
    _write_json(
        examples_root / "provenance_examples.json",
        {
            "note": "One representative event per provenance stage, copied from the full hash-chained log.",
            "events": by_stage,
        },
    )
    (examples_root / "README.md").write_text(
        "# Adaptive-skills-v1 example packages\n\n"
        "- `validated/` — VALIDATED component and composed skill revisions (immutable JSON packages).\n"
        "- `rejected/` — candidates rejected by independent validation; revision and rejection evidence remain in `provenance_events.json` / `skills.json`.\n"
        "- `proposed/` — confounded-evidence proposals that were never validated or trusted.\n"
        "- `provenance_examples.json` — one event per stage (generation, validation, retrieval, composition, deployment, evaluation).\n",
        encoding="utf-8",
    )


def main_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        default=None,
        help="artifact directory (default: experiments/adaptive-skills-v1)",
    )
    parser.add_argument("--force", action="store_true", help="replace existing bundle")
    parser.add_argument(
        "--timestamp",
        default=DEFAULT_TIMESTAMP,
        help="fixed timestamp for deterministic artifacts",
    )
    parser.add_argument(
        "--trial-seeds",
        default=",".join(str(s) for s in DEFAULT_TRIAL_SEEDS),
        help="comma-separated replication seeds",
    )
    parser.add_argument("--budget-per-task", type=int, default=DEFAULT_BUDGET_PER_TASK)
    parser.add_argument("--bootstrap-iterations", type=int, default=2000)
    parser.add_argument(
        "--no-examples",
        action="store_true",
        help="skip standalone example package export",
    )
    args = parser.parse_args(argv)

    out_dir = (
        Path(args.out) if args.out else REPO_ROOT / "experiments" / "adaptive-skills-v1"
    )
    if out_dir.exists() and args.force:
        shutil.rmtree(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()):
        print(f"error: {out_dir} exists; use --force to replace", file=sys.stderr)
        return 1
    seeds = [int(x.strip()) for x in args.trial_seeds.split(",") if x.strip()]
    result = run_adaptive_skills_evaluation(
        out_dir,
        trial_seeds=seeds,
        budget_per_task=args.budget_per_task,
        bootstrap_iterations=args.bootstrap_iterations,
        timestamp=args.timestamp,
    )
    if not args.no_examples:
        _export_examples(out_dir)
        _rechecksum(out_dir)
    audit = validate_evidence_bundle(out_dir)
    if not audit["ok"]:
        print(f"audit failed: {audit['errors']}", file=sys.stderr)
        return 2
    print(f"wrote {out_dir}")
    print(f"rows={result['n_rows']} audit_ok={audit['ok']}")
    summary = result["summary"]["summary"]
    for condition in (
        "BASELINE",
        "ADAPTIVE",
        "ABLATION_SUCCESS_ONLY",
        "ABLATION_FAILURE_ONLY",
        "ABLATION_BOTH_NO_COMPOSITION",
        "ABLATION_ALL_PROPOSED",
    ):
        row = summary[f"{condition}::ALL"]
        print(
            f"{condition}: mean_tasks_solved={row['mean_tasks_solved']:.3f} "
            f"mean_evals={row['mean_evals_used']:.1f} "
            f"mean_skill_ops={row['mean_skill_ops']:.1f} "
            f"prevented={row['mean_prevented_attempts']:.1f}"
        )
    vr = result["validation_rate"]
    print(
        f"validation_rate: validated={vr['validated']} rejected={vr['rejected']} "
        f"proposed={vr['proposed']} total={vr['latest_skills']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
