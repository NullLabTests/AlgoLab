"""Sealed bundle writing/verification for Protocol 245."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .analysis import evaluate_hypotheses, summarize
from .log import AppendOnlyLog


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_bundle_artifacts(out_dir: Path, *, results: list[dict[str, Any]], manifest: dict[str, Any]) -> dict[str, Any]:
    summary = summarize(results)
    analysis = evaluate_hypotheses(results, alpha=0.05, bootstrap_iterations=2000, seed=245)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    (out_dir / "analysis.json").write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n")

    # checksums for key artifacts
    names = ["manifest.json", "raw_results.json", "communication.jsonl", "summary.json", "analysis.json", "log_verification.json"]
    checksums = {}
    for name in names:
        p = out_dir / name
        if p.exists():
            checksums[name] = sha256_file(p)
    (out_dir / "checksums.json").write_text(json.dumps(checksums, indent=2, sort_keys=True) + "\n")
    return {"summary": summary, "analysis": analysis, "checksums": checksums}


def verify_bundle(out_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    required = ["manifest.json", "raw_results.json", "communication.jsonl", "summary.json", "analysis.json", "checksums.json", "log_verification.json"]
    for name in required:
        if not (out_dir / name).exists():
            errors.append(f"missing:{name}")

    checksums = json.loads((out_dir / "checksums.json").read_text()) if (out_dir / "checksums.json").exists() else {}
    for name, expected in checksums.items():
        p = out_dir / name
        if not p.exists():
            errors.append(f"checksum_target_missing:{name}")
            continue
        actual = sha256_file(p)
        if actual != expected:
            errors.append(f"checksum_mismatch:{name}:{expected}:{actual}")

    # log integrity
    log_ok, log_errors = AppendOnlyLog(out_dir / "communication.jsonl").verify()
    if not log_ok:
        errors.extend([f"log:{e}" for e in log_errors])

    # budget/holdout invariants from results
    results = json.loads((out_dir / "raw_results.json").read_text()) if (out_dir / "raw_results.json").exists() else []
    manifest = json.loads((out_dir / "manifest.json").read_text()) if (out_dir / "manifest.json").exists() else {}
    total = manifest.get("total_eval_budget")
    dev_total = manifest.get("dev_eval_budget_total")
    hold_total = manifest.get("holdout_eval_budget")
    families = set(manifest.get("families", []))
    for r in results:
        if total is not None and r.get("total_evals_used") != total:
            errors.append(f"budget_total:{r.get('condition')}:{r.get('family')}:{r.get('seed')}")
        if dev_total is not None and r.get("dev_evals_used") != dev_total:
            errors.append(f"budget_dev:{r.get('condition')}:{r.get('family')}:{r.get('seed')}")
        if hold_total is not None and r.get("holdout_evals_used") != hold_total:
            errors.append(f"budget_holdout:{r.get('condition')}:{r.get('family')}:{r.get('seed')}")
        if families and r.get("family") not in families:
            errors.append(f"unknown_family:{r.get('family')}")
        if r.get("holdout_eval", {}).get("split") != "holdout":
            errors.append(f"holdout_split:{r.get('condition')}:{r.get('family')}:{r.get('seed')}")
        if r.get("dev_eval", {}).get("split") != "dev":
            errors.append(f"dev_split:{r.get('condition')}:{r.get('family')}:{r.get('seed')}")

    # confirm no holdout task ids appear in proposer/critic message evidence? structural check on log
    entries = AppendOnlyLog(out_dir / "communication.jsonl").read_all() if (out_dir / "communication.jsonl").exists() else []
    holdout_ids = set()
    # holdout IDs are not stored in manifest but we can detect split markers in logs; ensure no message references "split:holdout" as input
    for e in entries:
        rec = e.get("record", {})
        if rec.get("type") == "message":
            refs = rec.get("evidence_refs", [])
            blob = json.dumps(rec.get("payload", {}), sort_keys=True)
            if "holdout_tasks" in blob.lower() or "holdout_examples" in blob.lower():
                errors.append(f"holdout_leak_message:{rec.get('role')}:{rec.get('round')}")
            # evidence refs should not point to holdout eval for decision inputs except final holdout_eval record
            for ref in refs:
                if isinstance(ref, str) and ref.startswith("holdout_eval:"):
                    errors.append(f"holdout_ref_in_message:{ref}")

    return {"verified": len(errors) == 0, "errors": errors, "checksums_checked": len(checksums), "log_verified": log_ok}
