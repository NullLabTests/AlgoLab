#!/usr/bin/env python3
"""Check Protocol 236's preregistered machinery-invariant control.

Protocol 236 §4: per-family gating and the seed derivation rule are retained,
so for trials 0..31 the beta outcomes (main comparison) and gamma outcomes
(held-out transfer) must byte-reproduce the corresponding records in
``experiments/protocol-235-v1``. Alpha differs only via the margin.

Usage:
    .venv/bin/python scripts/check_236_machinery_control.py \\
        [--bundle experiments/protocol-236-v1] \\
        [--reference experiments/protocol-235-v1]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUNDLE = REPO_ROOT / "experiments" / "protocol-236-v1"
DEFAULT_REFERENCE = REPO_ROOT / "experiments" / "protocol-235-v1"
CONTROL_TRIALS = range(32)
CONTROL_FAMILIES = ("beta", "gamma")


def _load_records(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(path)
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def _control_records(bundle: Path) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Extract main-beta and held-out-gamma records for trials 0..31."""
    out: dict[tuple[str, str], list[dict[str, Any]]] = {}
    conditions = bundle / "conditions"
    if not conditions.is_dir():
        raise FileNotFoundError(conditions)
    for arm_dir in sorted(p for p in conditions.iterdir() if p.is_dir()):
        for filename, family in (("raw-results.jsonl", "beta"),
                                 ("held-out-raw-results.jsonl", "gamma")):
            path = arm_dir / filename
            if not path.is_file():
                continue
            records = [
                r for r in _load_records(path)
                if r.get("family") == family
                and isinstance(r.get("trial"), int)
                and r["trial"] in CONTROL_TRIALS
            ]
            out[(arm_dir.name, family)] = records
    return out


def check(bundle: Path, reference: Path) -> dict[str, Any]:
    candidate = _control_records(bundle)
    expected = _control_records(reference)
    problems: list[str] = []
    compared = 0
    keys = sorted(set(expected) | set(candidate))
    for key in keys:
        arm, family = key
        if family not in CONTROL_FAMILIES:
            continue
        if key not in candidate:
            problems.append(f"{arm}/{family}: missing in candidate bundle")
            continue
        if key not in expected:
            problems.append(f"{arm}/{family}: missing in reference bundle")
            continue
        ref_rows = expected[key]
        cand_rows = candidate[key]
        compared += len(ref_rows)
        if len(ref_rows) != len(cand_rows):
            problems.append(
                f"{arm}/{family}: record count {len(ref_rows)} != "
                f"{len(cand_rows)}")
            continue
        for index, (ref_row, cand_row) in enumerate(
                zip(ref_rows, cand_rows, strict=True)):
            if ref_row != cand_row:
                differing = sorted(
                    k for k in set(ref_row) | set(cand_row)
                    if ref_row.get(k) != cand_row.get(k))
                problems.append(
                    f"{arm}/{family}[{index}]: differs in {differing}")
                break
    return {
        "check": "protocol-236 machinery-invariant control",
        "pass": not problems and compared > 0,
        "records_compared": compared,
        "families": list(CONTROL_FAMILIES),
        "trials": [CONTROL_TRIALS[0], CONTROL_TRIALS[-1]],
        "problems": problems,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=DEFAULT_BUNDLE)
    parser.add_argument("--reference", type=Path, default=DEFAULT_REFERENCE)
    args = parser.parse_args(argv)
    try:
        result = check(args.bundle, args.reference)
    except FileNotFoundError as exc:
        print(f"error: missing artifact path {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
