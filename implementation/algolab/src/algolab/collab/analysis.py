"""Statistical analysis for Protocol 245."""

from __future__ import annotations

from typing import Any

from algolab.statistics import InsufficientData, analyze, benjamini_hochberg


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    # group by condition, family
    by: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for r in results:
        by.setdefault((r["condition"], r["family"]), []).append(r)
    summary = {}
    for (cond, fam), rows in sorted(by.items()):
        vals = [float(r["holdout_eval"]["solved_per_100_evals"]) for r in rows]
        summary[f"{cond}::{fam}"] = {
            "n": len(vals),
            "mean_holdout_solved_per_100_evals": sum(vals) / len(vals),
            "values": vals,
            "seeds": [r["seed"] for r in rows],
        }
    return summary


def evaluate_hypotheses(results: list[dict[str, Any]], *, alpha: float = 0.05, bootstrap_iterations: int = 2000, seed: int = 245) -> dict[str, Any]:
    families = sorted({r["family"] for r in results})
    def series(cond: str, fam: str) -> list[float]:
        rows = sorted([r for r in results if r["condition"] == cond and r["family"] == fam], key=lambda x: x["seed"])
        return [float(r["holdout_eval"]["solved_per_100_evals"]) for r in rows]

    hypotheses = {
        "H1": ("C0_conventional_static", "C3_multi_iterative"),
        "H2": ("C1_single_iterative", "C3_multi_iterative"),
        "H3": ("C2_multi_non_iterative", "C3_multi_iterative"),
    }
    out: dict[str, Any] = {"alpha": alpha, "bootstrap_iterations": bootstrap_iterations, "families": families, "tests": {}}
    for hid, (base, cand) in hypotheses.items():
        per_family = {}
        pvals = []
        fams_with_stats = []
        for i, fam in enumerate(families):
            b = series(base, fam)
            c = series(cand, fam)
            rec: dict[str, Any] = {
                "baseline": base,
                "candidate": cand,
                "family": fam,
                "n": len(b),
            }
            try:
                eff = analyze(b, c, metric="holdout_solved_per_100_evals", bootstrap_iterations=bootstrap_iterations, seed=seed + i * 100)
                rec.update({
                    "delta_mean": eff.delta,
                    "ci_low": eff.ci_low,
                    "ci_high": eff.ci_high,
                    "p_value": eff.p_value,
                    "effect_size_d": eff.effect_size,
                    "status": "ok",
                })
                pvals.append(eff.p_value)
                fams_with_stats.append(fam)
            except InsufficientData as e:
                rec.update({
                    "delta_mean": (sum(c)/len(c) - sum(b)/len(b)) if b and c else None,
                    "ci_low": None,
                    "ci_high": None,
                    "p_value": None,
                    "effect_size_d": None,
                    "status": f"insufficient_data:{e}",
                })
            per_family[fam] = rec
        # BH-FDR only over families with p-values
        adjusted = benjamini_hochberg(pvals) if pvals else []
        q_by_fam = {f: q for f, q in zip(fams_with_stats, adjusted, strict=False)}
        pass_count = 0
        for f in families:
            rec = per_family[f]
            q = q_by_fam.get(f)
            rec["q_value_bh"] = q
            ci_pass = rec.get("ci_low") is not None and rec["ci_low"] > 0.0
            q_pass = q is not None and q <= alpha
            rec["gate_pass"] = bool(ci_pass and q_pass)
            if rec["gate_pass"]:
                pass_count += 1
        out["tests"][hid] = {"baseline": base, "candidate": cand, "per_family": per_family,
                             "families_passed": pass_count,
                             "gate": "PASS" if pass_count >= 2 else "FAIL"}
    return out
