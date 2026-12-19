"""Statistical analysis for Protocol 246.

Implements preregistered gates:
- PASS / FAIL / INCONCLUSIVE are distinct.
- Primary metric: holdout_solved_per_100_evals (paired by seed within family).
- Minimum practically meaningful effect: +MIN_PRACTICAL_DELTA solved/100 evals.
- Gate pass per family requires CI_low > 0, BH-FDR q <= alpha, and delta_mean >= MIN_PRACTICAL_DELTA.
- Missing/invalid rows => INCONCLUSIVE (fail closed for claims).
"""

from __future__ import annotations

from typing import Any

from algolab.statistics import InsufficientData, analyze, benjamini_hochberg

MIN_PRACTICAL_DELTA = 0.20
DEFAULT_BOOTSTRAP_ITERATIONS = 5000
DEFAULT_ALPHA = 0.05


def _is_valid_row(r: dict[str, Any]) -> tuple[bool, str | None]:
    required = ["condition", "family", "seed", "holdout_eval", "dev_evals_used", "holdout_evals_used", "total_evals_used"]
    for k in required:
        if k not in r:
            return False, f"missing:{k}"
    he = r.get("holdout_eval") or {}
    if "solved_per_100_evals" not in he:
        return False, "missing:holdout_eval.solved_per_100_evals"
    if r.get("dev_evals_used") != 600 or r.get("holdout_evals_used") != 600 or r.get("total_evals_used") != 1200:
        return False, "budget_invariant_failed"
    return True, None


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    invalid = []
    for i, r in enumerate(results):
        ok, reason = _is_valid_row(r)
        if not ok:
            invalid.append({"index": i, "reason": reason, "row": {k: r.get(k) for k in ("condition","family","seed")}})
            continue
        by.setdefault((r["condition"], r["family"]), []).append(r)
    summary: dict[str, Any] = {
        "invalid_rows": invalid,
        "invalid_row_count": len(invalid),
        "groups": {},
    }
    for (cond, fam), rows in sorted(by.items()):
        vals = [float(r["holdout_eval"]["solved_per_100_evals"]) for r in rows]
        summary["groups"][f"{cond}::{fam}"] = {
            "n": len(vals),
            "mean_holdout_solved_per_100_evals": (sum(vals) / len(vals)) if vals else None,
            "values": vals,
            "seeds": [r["seed"] for r in rows],
        }
    return summary


def evaluate_hypotheses(
    results: list[dict[str, Any]],
    *,
    alpha: float = DEFAULT_ALPHA,
    bootstrap_iterations: int = DEFAULT_BOOTSTRAP_ITERATIONS,
    seed: int = 246,
    min_practical_delta: float = MIN_PRACTICAL_DELTA,
    required_families: list[str] | None = None,
    expected_seeds: list[int] | None = None,
) -> dict[str, Any]:
    invalid = []
    valid: list[dict[str, Any]] = []
    for i, r in enumerate(results):
        ok, reason = _is_valid_row(r)
        if not ok:
            invalid.append({"index": i, "reason": reason, "row": {k: r.get(k) for k in ("condition","family","seed")}})
        else:
            valid.append(r)

    families = sorted(set(required_families or {r["family"] for r in valid}))
    seeds = sorted(set(expected_seeds or {r["seed"] for r in valid}))

    def series(cond: str, fam: str) -> tuple[list[int], list[float], list[int]]:
        rows = sorted([r for r in valid if r["condition"] == cond and r["family"] == fam], key=lambda x: x["seed"])
        got_seeds = [int(r["seed"]) for r in rows]
        vals = [float(r["holdout_eval"]["solved_per_100_evals"]) for r in rows]
        missing = [s for s in seeds if s not in got_seeds]
        return got_seeds, vals, missing

    hypotheses = {
        "H1_D3_gt_D1": ("D1_single_iterative", "D3_consequential_critic"),
        "H2_D3_gt_D2": ("D2_non_consequential_control", "D3_consequential_critic"),
        "H3_D1_gt_D0": ("D0_static_baseline", "D1_single_iterative"),
    }
    out: dict[str, Any] = {
        "alpha": alpha,
        "bootstrap_iterations": bootstrap_iterations,
        "min_practical_delta": min_practical_delta,
        "families": families,
        "expected_seeds": seeds,
        "invalid_rows": invalid,
        "tests": {},
    }

    for hid, (base, cand) in hypotheses.items():
        per_family = {}
        pvals = []
        fams_with_stats = []
        family_statuses = []
        for i, fam in enumerate(families):
            b_seeds, b, b_missing = series(base, fam)
            c_seeds, c, c_missing = series(cand, fam)
            rec: dict[str, Any] = {
                "baseline": base,
                "candidate": cand,
                "family": fam,
                "n_baseline": len(b),
                "n_candidate": len(c),
                "baseline_seeds": b_seeds,
                "candidate_seeds": c_seeds,
                "missing_baseline_seeds": b_missing,
                "missing_candidate_seeds": c_missing,
            }
            # fail closed on missing/misaligned data
            if b_missing or c_missing or len(b) != len(c) or b_seeds != c_seeds:
                rec.update({"status": "inconclusive_missing_or_misaligned", "gate_pass": False, "gate_inconclusive": True})
                per_family[fam] = rec
                family_statuses.append("INCONCLUSIVE")
                continue
            if len(b) < 2:
                rec.update({"status": "inconclusive_insufficient_data", "gate_pass": False, "gate_inconclusive": True})
                per_family[fam] = rec
                family_statuses.append("INCONCLUSIVE")
                continue
            try:
                eff = analyze(b, c, metric="holdout_solved_per_100_evals", bootstrap_iterations=bootstrap_iterations, seed=seed + i * 100)
                delta = float(eff.delta)
                ci_low = float(eff.ci_low)
                ci_high = float(eff.ci_high)
                p = float(eff.p_value)
                rec.update({
                    "delta_mean": delta,
                    "ci_low": ci_low,
                    "ci_high": ci_high,
                    "p_value": p,
                    "effect_size_d": eff.effect_size,
                    "status": "ok",
                })
                pvals.append(p)
                fams_with_stats.append(fam)
                # practical/significance pre-gate; q applied later
                rec["gate_pass_candidate"] = bool(ci_low > 0.0 and delta >= min_practical_delta)
                rec["gate_inconclusive"] = bool(ci_low <= 0.0 <= ci_high and not (delta >= min_practical_delta and ci_low > 0.0))
            except InsufficientData as e:
                rec.update({
                    "delta_mean": (sum(c)/len(c) - sum(b)/len(b)) if b and c else None,
                    "ci_low": None, "ci_high": None, "p_value": None, "effect_size_d": None,
                    "status": f"inconclusive_insufficient_data:{e}", "gate_pass": False, "gate_inconclusive": True,
                })
                family_statuses.append("INCONCLUSIVE")
            per_family[fam] = rec

        adjusted = benjamini_hochberg(pvals) if pvals else []
        q_by_fam = {f: q for f, q in zip(fams_with_stats, adjusted, strict=False)}
        pass_count = 0
        inconclusive_count = 0
        for f in families:
            rec = per_family[f]
            if rec.get("status", "").startswith("inconclusive") or rec.get("gate_inconclusive") and rec.get("p_value") is None:
                rec["q_value_bh"] = None
                rec["gate_pass"] = False
                inconclusive_count += 1
                continue
            q = q_by_fam.get(f)
            rec["q_value_bh"] = q
            ci_pass = rec.get("ci_low") is not None and rec["ci_low"] > 0.0
            q_pass = q is not None and q <= alpha
            practical_pass = rec.get("delta_mean") is not None and rec["delta_mean"] >= min_practical_delta
            rec["gate_pass"] = bool(ci_pass and q_pass and practical_pass)
            # inconclusive when CI crosses zero / evidence insufficient for practical claim
            rec["gate_inconclusive"] = bool(not rec["gate_pass"] and (rec.get("ci_low") is None or (rec["ci_low"] <= 0.0 <= rec["ci_high"]) or inconclusive_count > 0))
            if rec["gate_pass"]:
                pass_count += 1
            elif rec["gate_inconclusive"]:
                inconclusive_count += 1

        if invalid:
            gate = "INCONCLUSIVE"
            reason = "invalid_rows_present"
        elif pass_count >= 2:
            gate = "PASS"
            reason = ">=2_families_pass_practical_and_statistical_gate"
        elif inconclusive_count > 0 and pass_count < 2:
            # If any family is inconclusive and we didn't reach pass threshold, cannot claim FAIL as definitive.
            gate = "INCONCLUSIVE"
            reason = "insufficient_or_mixed_evidence"
        else:
            gate = "FAIL"
            reason = "gate_not_met"

        out["tests"][hid] = {
            "baseline": base,
            "candidate": cand,
            "per_family": per_family,
            "families_passed": pass_count,
            "families_inconclusive": inconclusive_count,
            "gate": gate,
            "gate_reason": reason,
        }
    return out
