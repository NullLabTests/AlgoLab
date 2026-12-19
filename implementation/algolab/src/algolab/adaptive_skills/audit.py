"""Fail-closed verification of an adaptive-skills evaluation bundle.

Checks are read-only and independent of the generation code: integrity
(checksums + hash chains), lifecycle/store validity, row completeness and
uniqueness, trust boundaries, budget invariants, pre-evaluation holdout
leakage, and consistency of summary/analysis aggregates with raw results.
"""

from __future__ import annotations

import hashlib
import json
import statistics
from pathlib import Path
from typing import Any

from .evaluation import CONDITIONS, TRUSTED_CONDITIONS
from .models import PROPOSED, REJECTED, VALIDATED
from .provenance import canonical_json
from .store import SkillStore


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _close(a: Any, b: Any, tol: float = 1e-9) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a == b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return bool(abs(float(a) - float(b)) <= tol)
    return bool(a == b)


def validate_evidence_bundle(out_dir: Path) -> dict[str, Any]:
    out_dir = Path(out_dir)
    errors: list[str] = []
    checks: dict[str, Any] = {}
    required = [
        "manifest.json",
        "raw_results.json",
        "summary.json",
        "analysis.json",
        "skills.json",
        "provenance_events.json",
        "checksums.sha256",
    ]
    for name in required:
        if not (out_dir / name).exists():
            errors.append(f"missing artifact: {name}")
    if errors:
        return {"ok": False, "errors": errors, "checks": checks}
    # Checksum integrity
    checksum_errors: list[str] = []
    expected: dict[str, str] = {}
    for line in (out_dir / "checksums.sha256").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, _, name = line.partition("  ")
        expected[name] = digest
    actual_files = {
        p.relative_to(out_dir).as_posix()
        for p in out_dir.rglob("*")
        if p.is_file() and p.name != "checksums.sha256"
    }
    for rel in sorted(actual_files):
        digest = hashlib.sha256((out_dir / rel).read_bytes()).hexdigest()
        if expected.get(rel) != digest:
            checksum_errors.append(f"checksum mismatch: {rel}")
    for rel in sorted(set(expected) - actual_files):
        checksum_errors.append(f"missing checksummed file: {rel}")
    checks["checksum_errors"] = checksum_errors
    errors.extend(checksum_errors)

    store_root = out_dir / "skill_store"
    store: SkillStore | None = None
    if store_root.is_dir():
        store = SkillStore(store_root)
        store_verify = store.verify()
        checks["store_verification"] = store_verify
        if not store_verify["ok"]:
            errors.extend(f"store: {e}" for e in store_verify["errors"])
        prov_entries = store.provenance_entries()
    else:
        errors.append("missing skill_store directory")
        checks["store_verification"] = {
            "ok": False,
            "errors": ["missing skill_store directory"],
        }
        prov_entries = []

    # Lifecycle/pre-evaluation provenance leakage checks
    pre_eval_leaks: list[str] = []
    for entry in prov_entries:
        stage = entry.get("stage")
        if stage in ("generation", "validation", "retrieval", "composition"):
            blob = canonical_json(entry).lower()
            if "holdout" in blob:
                pre_eval_leaks.append(f"seq={entry.get('seq')} stage={stage}")
    checks["pre_evaluation_holdout_leaks"] = pre_eval_leaks
    if pre_eval_leaks:
        errors.append(f"holdout leakage in pre-evaluation provenance: {pre_eval_leaks}")

    raw: list[dict[str, Any]] = _read_json(out_dir / "raw_results.json")
    manifest = _read_json(out_dir / "manifest.json")
    summary_payload = _read_json(out_dir / "summary.json")
    analysis = _read_json(out_dir / "analysis.json")
    if manifest.get("pipeline_id") != "adaptive-skills-v1":
        errors.append("unexpected pipeline_id in manifest")
    families = list(manifest.get("families", []))
    seeds = list(manifest.get("trial_seeds", []))
    if len(set(seeds)) != len(seeds):
        errors.append("manifest trial_seeds contains duplicates")
    expected_keys = {
        (cond, fam, seed) for cond in CONDITIONS for fam in families for seed in seeds
    }
    expected_rows = len(expected_keys)
    if len(raw) != expected_rows:
        errors.append(f"raw_results row count {len(raw)} != expected {expected_rows}")
    row_keys: list[tuple[Any, Any, Any]] = []
    for row in raw:
        row_keys.append((row.get("condition"), row.get("family"), row.get("seed")))
    if len(set(row_keys)) != len(row_keys):
        errors.append("raw_results contains duplicate condition/family/seed rows")
    missing_rows = sorted(expected_keys - set(row_keys))
    extra_rows = sorted(set(row_keys) - expected_keys)
    if missing_rows:
        errors.append(f"raw_results missing rows: {missing_rows[:5]}")
    if extra_rows:
        errors.append(f"raw_results unexpected rows: {extra_rows[:5]}")
    checks["row_uniqueness_errors"] = [
        e for e in errors if "raw_results" in e and ("duplicate" in e or "rows" in e)
    ]

    budget = manifest.get("budget_per_task")
    trusted_violations: list[str] = []
    budget_violations: list[str] = []
    untrusted_rows = 0
    for row in raw:
        cond = row.get("condition")
        if cond not in CONDITIONS:
            errors.append(f"unknown condition {cond!r}")
            continue
        if row.get("budget_per_task") != budget:
            budget_violations.append(
                f"{cond}:{row.get('family')}:{row.get('seed')}:budget"
            )
        if row.get("evals_used", 0) > int(row.get("max_evals", 0)):
            budget_violations.append(
                f"{cond}:{row.get('family')}:{row.get('seed')}:over_budget"
            )
        if not row.get("budget_respected", False):
            budget_violations.append(
                f"{cond}:{row.get('family')}:{row.get('seed')}:flag"
            )
        per_task = row.get("per_task", [])
        if len(per_task) != int(row.get("tasks_total", -1)):
            budget_violations.append(
                f"{cond}:{row.get('family')}:{row.get('seed')}:task_count"
            )
        if sum(int(t.get("evals_used", 0)) for t in per_task) != int(
            row.get("evals_used", -1)
        ):
            budget_violations.append(
                f"{cond}:{row.get('family')}:{row.get('seed')}:evals_sum"
            )
        if cond in TRUSTED_CONDITIONS:
            if not row.get("trusted", False):
                errors.append(f"trusted condition row marked untrusted: {cond}")
            if cond == "BASELINE" and row.get("used_skills"):
                trusted_violations.append("BASELINE used skills")
            for used in row.get("used_skills", []):
                if used.get("status") != VALIDATED:
                    trusted_violations.append(
                        f"{cond} used non-validated {used.get('skill_id')}:{used.get('status')}"
                    )
                if store is None:
                    trusted_violations.append(
                        f"{cond} cannot verify skill {used.get('skill_id')}: store missing"
                    )
                    continue
                try:
                    stored = store.get(str(used["skill_id"]), int(used["version"]))
                    if stored.revision_checksum_value != used.get("revision_checksum"):
                        trusted_violations.append(
                            f"{cond} checksum mismatch for {used['skill_id']}"
                        )
                    if stored.status != VALIDATED:
                        trusted_violations.append(
                            f"{cond} stored status not VALIDATED for {used['skill_id']}"
                        )
                except Exception as exc:  # noqa: BLE001
                    trusted_violations.append(
                        f"{cond} missing skill {used.get('skill_id')}: {exc}"
                    )
        else:
            if row.get("trusted", True) is not False:
                errors.append(
                    f"untrusted diagnostic condition row marked trusted: {cond}"
                )
            untrusted_rows += 1
    checks["trusted_skill_violations"] = trusted_violations
    checks["budget_violations"] = budget_violations
    checks["untrusted_diagnostic_rows"] = untrusted_rows
    errors.extend(trusted_violations)
    errors.extend(budget_violations)

    # Derived summary consistency with raw results.
    derived_errors: list[str] = []
    summary = summary_payload.get("summary", {})
    expected_summary_keys = {
        f"{cond}::{fam}" for cond in CONDITIONS for fam in [*families, "ALL"]
    }
    if set(summary) != expected_summary_keys:
        derived_errors.append(
            "summary keys do not match expected condition/family table"
        )
    for key in sorted(expected_summary_keys):
        cond, fam = key.split("::", 1)
        rows = [
            r
            for r in raw
            if r.get("condition") == cond and (fam == "ALL" or r.get("family") == fam)
        ]
        if not rows or key not in summary:
            derived_errors.append(f"summary missing raw rows for {key}")
            continue
        got = summary[key]
        metrics = {
            "mean_tasks_solved": statistics.fmean([r["tasks_solved"] for r in rows]),
            "mean_solved_rate": statistics.fmean([r["solved_rate"] for r in rows]),
            "mean_evals_used": statistics.fmean([r["evals_used"] for r in rows]),
            "mean_solved_per_100_evals": statistics.fmean(
                [r["solved_per_100_evals"] for r in rows]
            ),
            "mean_skill_ops": statistics.fmean([r["skill_ops"] for r in rows]),
            "mean_total_ops": statistics.fmean([r["total_ops"] for r in rows]),
            "mean_completion": statistics.fmean([r["completion"] for r in rows]),
            "mean_quality": statistics.fmean([r["quality"] for r in rows]),
            "mean_prevented_attempts": statistics.fmean(
                [r["prevented_attempts"] for r in rows]
            ),
        }
        for metric, value in metrics.items():
            if not _close(got.get(metric), value):
                derived_errors.append(
                    f"summary {key}.{metric} inconsistent with raw_results"
                )
        if got.get("n_seeds") != len({r.get("seed") for r in rows}):
            derived_errors.append(
                f"summary {key}.n_seeds inconsistent with raw_results"
            )

    # Derived paired comparisons consistency for trusted arms.
    if seeds:
        primary_seed = seeds[0]
        for cond in CONDITIONS:
            if cond == "BASELINE":
                continue
            key = f"{cond}_vs_BASELINE"
            comp = (analysis.get("comparisons") or {}).get(key)
            if not isinstance(comp, dict):
                derived_errors.append(f"analysis missing comparison {key}")
                continue
            if cond not in TRUSTED_CONDITIONS:
                if (comp.get("overall") or {}).get(
                    "status"
                ) == "descriptive_paired_tasks":
                    derived_errors.append(
                        f"untrusted comparison {key} presented as trusted paired analysis"
                    )
                continue

            def task_map(c: str) -> dict[tuple[str, str], dict[str, Any]]:
                out: dict[tuple[str, str], dict[str, Any]] = {}
                for r in raw:
                    if (
                        r.get("condition") == c
                        and r.get("seed") == primary_seed
                        and r.get("trusted")
                    ):
                        for t in r.get("per_task", []):
                            out[(str(r.get("family")), str(t.get("task_id")))] = t
                return out

            base_map = task_map("BASELINE")
            cand_map = task_map(cond)
            common = sorted(set(base_map) & set(cand_map))
            overall = comp.get("overall") or {}
            if overall.get("status") != "descriptive_paired_tasks":
                derived_errors.append(f"trusted comparison {key} missing paired status")
                continue
            baseline_solved = sum(1 for k in common if base_map[k]["solved"])
            candidate_solved = sum(1 for k in common if cand_map[k]["solved"])
            regression_count = sum(
                1 for k in common if base_map[k]["solved"] and not cand_map[k]["solved"]
            )
            expected_overall = {
                "n_tasks": len(common),
                "baseline_solved": baseline_solved,
                "candidate_solved": candidate_solved,
                "delta_sum_tasks": candidate_solved - baseline_solved,
                "regression_count": regression_count,
                "baseline_evals": sum(int(base_map[k]["evals_used"]) for k in common),
                "candidate_evals": sum(int(cand_map[k]["evals_used"]) for k in common),
            }
            for field, value in expected_overall.items():
                if overall.get(field) != value:
                    derived_errors.append(
                        f"analysis comparison {key}.overall.{field} inconsistent with raw_results"
                    )

    # Validation-rate consistency with latest skill revisions.
    skills_payload = _read_json(out_dir / "skills.json")
    if not skills_payload.get("store_verification", {}).get("ok"):
        errors.append("skills.json store_verification not ok")
    latest_by_id: dict[str, dict[str, Any]] = {}
    for skill in skills_payload.get("skills", []):
        sid = str(skill.get("skill_id"))
        if sid not in latest_by_id or int(skill.get("version", 0)) >= int(
            latest_by_id[sid].get("version", 0)
        ):
            latest_by_id[sid] = skill
    vr = analysis.get("validation_rate") or {}
    expected_vr = {
        "latest_skills": len(latest_by_id),
        "validated": sum(
            1 for s in latest_by_id.values() if s.get("status") == VALIDATED
        ),
        "rejected": sum(
            1 for s in latest_by_id.values() if s.get("status") == REJECTED
        ),
        "proposed": sum(
            1 for s in latest_by_id.values() if s.get("status") == PROPOSED
        ),
    }
    for field, value in expected_vr.items():
        if vr.get(field) != value:
            derived_errors.append(
                f"analysis validation_rate.{field} inconsistent with skills.json"
            )
    checks["derived_artifact_errors"] = derived_errors
    errors.extend(derived_errors)
    checks["skill_count"] = len(skills_payload.get("skills", []))
    return {"ok": not errors, "errors": errors, "checks": checks}
