"""Bundle verification for Protocol 246 outputs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .log import AppendOnlyLog


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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

    # budget/holdout invariants from raw results
    budget_errors: list[str] = []
    rows = []
    rr = out_dir / "raw_results.json"
    if rr.exists():
        rows = json.loads(rr.read_text(encoding="utf-8"))
        for i, r in enumerate(rows):
            if r.get("dev_evals_used") != 600:
                budget_errors.append(f"row {i}: dev_evals_used!=600")
            if r.get("holdout_evals_used") != 600:
                budget_errors.append(f"row {i}: holdout_evals_used!=600")
            if r.get("total_evals_used") != 1200:
                budget_errors.append(f"row {i}: total_evals_used!=1200")
            if r.get("candidate_eval_count", 0) > 4:
                budget_errors.append(f"row {i}: candidate_eval_count>4")
            if r.get("condition") in ("D0_static_baseline", "D1_single_iterative", "D2_non_consequential_control") and r.get("revision_eval_count", 0) != 0:
                budget_errors.append(f"row {i}: revision_eval_count!=0 for non-D3")

    ok = not errors and not checksum_errors and log_ok and not budget_errors
    return {
        "ok": ok,
        "errors": errors,
        "checksum_errors": checksum_errors,
        "log_ok": log_ok,
        "log_errors": log_errors,
        "budget_errors": budget_errors,
        "rows": len(rows),
    }
