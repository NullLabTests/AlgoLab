"""Bundle verification for Protocol 246 outputs (fail-closed)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .log import AppendOnlyLog


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scan_log_for_holdout_leak(log_path: Path) -> list[str]:
    errors: list[str] = []
    if not log_path.exists():
        return ["missing:communication.jsonl"]
    for i, line in enumerate(log_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        obj = json.loads(line)
        t = obj.get("type")
        if t == "holdout_eval":
            if (obj.get("eval") or {}).get("split") != "holdout":
                errors.append(f"line {i}: holdout_eval missing split=holdout")
            continue
        blob = json.dumps(obj).lower()
        if '"split": "holdout"' in blob or "holdout_tasks" in blob or '"type": "holdout_eval"' in blob:
            errors.append(f"line {i}: potential holdout leakage in non-holdout record")
    return errors


def verify_bundle(out_dir: Path) -> dict[str, Any]:
    out_dir = Path(out_dir)
    errors: list[str] = []
    required = ["manifest.json", "raw_results.json", "communication.jsonl", "summary.json", "analysis.json", "checksums.sha256"]
    for name in required:
        if not (out_dir / name).exists():
            errors.append(f"missing:{name}")

    checksum_errors: list[str] = []
    checksums_path = out_dir / "checksums.sha256"
    if checksums_path.exists():
        for line in checksums_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            digest, name = line.split(None, 1)
            name = name.strip()
            p = out_dir / name
            if not p.exists():
                checksum_errors.append(f"missing-target:{name}")
                continue
            actual = sha256_file(p)
            if actual != digest:
                checksum_errors.append(f"mismatch:{name}")
    else:
        checksum_errors.append("checksums.sha256 missing")

    log_ok, log_errors = AppendOnlyLog(out_dir / "communication.jsonl").verify()
    holdout_leak_errors = _scan_log_for_holdout_leak(out_dir / "communication.jsonl")

    manifest_errors: list[str] = []
    manifest = {}
    mp = out_dir / "manifest.json"
    if mp.exists():
        manifest = json.loads(mp.read_text(encoding="utf-8"))
        for key in ["protocol_id","protocol_version","seeds","families","conditions","budget_accounting","task_suite"]:
            if key not in manifest:
                manifest_errors.append(f"missing_manifest:{key}")
        if manifest.get("protocol_id") != "protocol-246":
            manifest_errors.append("protocol_id_mismatch")
        # code_revision is required for execution-grade bundles (drafts may still be audited but flagged)
        if not manifest.get("code_revision"):
            manifest_errors.append("missing_manifest:code_revision")

    # budget/holdout/coverage invariants from raw results
    budget_errors: list[str] = []
    coverage_errors: list[str] = []
    rows = []
    rr = out_dir / "raw_results.json"
    if rr.exists():
        rows = json.loads(rr.read_text(encoding="utf-8"))
        seen = set()
        for i, r in enumerate(rows):
            if r.get("dev_evals_used") != 600:
                budget_errors.append(f"row {i}: dev_evals_used!=600")
            if r.get("holdout_evals_used") != 600:
                budget_errors.append(f"row {i}: holdout_evals_used!=600")
            if r.get("total_evals_used") != 1200:
                budget_errors.append(f"row {i}: total_evals_used!=1200")
            if r.get("candidate_eval_count", 0) > 4:
                budget_errors.append(f"row {i}: candidate_eval_count>4")
            if r.get("revision_eval_count", 0) < 0:
                budget_errors.append(f"row {i}: revision_eval_count<0")
            if r.get("condition") in ("D0_static_baseline", "D1_single_iterative", "D2_non_consequential_control") and r.get("revision_eval_count", 0) != 0:
                budget_errors.append(f"row {i}: revision_eval_count!=0 for non-D3")
            if r.get("condition") == "D3_consequential_critic" and r.get("revision_eval_count", 0) > 4:
                budget_errors.append(f"row {i}: revision_eval_count>4 for D3")
            # holdout eval must exist and be holdout split
            he = r.get("holdout_eval") or {}
            if he.get("split") != "holdout":
                budget_errors.append(f"row {i}: holdout_eval.split!=holdout")
            if he.get("budget_evals") != 600:
                budget_errors.append(f"row {i}: holdout_eval.budget_evals!=600")
            row_key = (r.get("condition"), r.get("family"), r.get("seed"))
            if row_key in seen:
                coverage_errors.append(f"duplicate_row:{row_key}")
            seen.add(row_key)
        # coverage vs manifest
        if manifest:
            expected = {(c,f,s) for c in manifest.get("conditions",[]) for f in manifest.get("families",[]) for s in manifest.get("seeds",[])}
            missing = expected - seen
            extra = seen - expected
            for m in sorted(missing):
                coverage_errors.append(f"missing_row:{m}")
            for e in sorted(extra):
                coverage_errors.append(f"extra_row:{e}")

    ok = not errors and not checksum_errors and log_ok and not budget_errors and not holdout_leak_errors and not manifest_errors and not coverage_errors
    return {
        "ok": ok,
        "errors": errors,
        "checksum_errors": checksum_errors,
        "log_ok": log_ok,
        "log_errors": log_errors,
        "holdout_leak_errors": holdout_leak_errors,
        "manifest_errors": manifest_errors,
        "budget_errors": budget_errors,
        "coverage_errors": coverage_errors,
        "rows": len(rows),
    }
