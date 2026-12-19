"""Deterministic proposer/critic/selector roles for Protocol 246.

No holdout access. Critic evaluates candidate using dev evidence.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .programs import programs_for_family, run_program
from .strategy import StrategyPolicy, policy_diff


def _best_ops_for_family(family: str, dev_tasks: list[dict[str, Any]], top_n: int = 5) -> list[str]:
    progs = programs_for_family(family)
    solved_by: dict[str, int] = {}
    for prog in progs:
        op = str(prog.get("op") or prog.get("step1") or prog.get("map_op") or "identity")
        token = f"op:{op}"
        score = 0
        for t in dev_tasks:
            ok = True
            for ex in t["examples"]:
                if run_program(prog, ex["inp"]) != ex["out"]:
                    ok = False
                    break
            if ok:
                score += 1
                if score >= 3:
                    break
        if score:
            solved_by[token] = solved_by.get(token, 0) + score
    ranked = sorted(solved_by.items(), key=lambda x: (-x[1], x[0]))
    return [k for k, _ in ranked[:top_n]]


class ProposerAgent:
    name = "proposer"

    def propose(self, *, family: str, current: StrategyPolicy, dev_eval: dict[str, Any], dev_tasks: list[dict[str, Any]], round_index: int, critique: dict[str, Any] | None = None) -> dict[str, Any]:
        best_ops = _best_ops_for_family(family, dev_tasks)
        updates: dict[str, Any] = {}
        new_weights = dict(current.operator_weights)
        for i, op in enumerate(best_ops):
            new_weights[op] = round(1.0 - (i * 0.1), 3)
        # small deterministic exploration adjustment
        solved_rate = float(dev_eval.get("solved_rate", 0.0))
        new_epsilon = current.exploration_epsilon
        if solved_rate < 0.2:
            new_epsilon = min(0.35, round(current.exploration_epsilon + 0.05, 3))
        elif solved_rate > 0.8:
            new_epsilon = max(0.0, round(current.exploration_epsilon - 0.05, 3))
        new_beam = current.beam_width
        if critique and critique.get("recommendation") == "revise":
            # respond to complexity/instability critique by shrinking search / being conservative
            reasons = set(critique.get("soft_fails", []))
            if "R6" in reasons:
                new_beam = max(1, current.beam_width - 1)
                new_epsilon = max(0.0, round(current.exploration_epsilon - 0.05, 3))
            if "R5" in reasons or "R8" in reasons:
                # keep weights but reduce churn: only top 2 ops
                new_weights = {k: v for k, v in list(sorted(new_weights.items(), key=lambda x: (-x[1], x[0])))[:2]}
            if "R4" in reasons:
                # try slightly broader beam within cap
                new_beam = min(8, current.beam_width + 1)
        updates["operator_weights"] = new_weights
        updates["exploration_epsilon"] = new_epsilon
        updates["beam_width"] = new_beam
        updates["version"] = current.version + 1
        updates["parent_id"] = current.policy_id
        updates["name"] = current.name
        updates["rationale"] = f"round {round_index}: prioritize {best_ops[:3]} based on dev evidence" + (" after critique" if critique else "")
        candidate = current.with_updates(**updates)
        diff = policy_diff(current, candidate)
        return {
            "role": self.name,
            "type": "proposal",
            "round": round_index,
            "family": family,
            "current_policy_id": current.policy_id,
            "candidate_policy": asdict(candidate),
            "candidate_policy_checksum": candidate.checksum(),
            "diff": diff,
            "evidence_refs": [f"dev_eval:{family}:current"],
            "used_dev_only": True,
        }


class CriticAgent:
    name = "critic"

    def critique(self, *, family: str, proposal: dict[str, Any], current_dev: dict[str, Any], candidate_dev: dict[str, Any], baseline_dev: dict[str, Any], history: list[dict[str, Any]], min_delta: float = 0.05, max_weight_changes: int = 12) -> dict[str, Any]:
        hard: list[str] = []
        soft: list[str] = []
        checks: dict[str, dict[str, Any]] = {}

        def mark(
            rule: str,
            passed: bool,
            severity: str,
            detail: str,
            evidence: list[str] | None = None,
        ) -> None:
            checks[rule] = {"passed": passed, "severity": severity, "detail": detail, "evidence_refs": evidence or []}
            if not passed:
                (hard if severity == "hard" else soft).append(rule)

        # R0 schema / evidence
        diff = proposal.get("diff") or {}
        mark("R0", bool(proposal.get("evidence_refs")) and proposal.get("used_dev_only") is True and isinstance(diff, dict) and len(diff) > 0,
             "hard", "proposal has evidence refs, used_dev_only, and non-empty diff",
             ["proposal"])

        # R1 candidate eval present / budget-consistent
        cand_ok = isinstance(candidate_dev, dict) and "solved_per_100_evals" in candidate_dev and "evals_used" in candidate_dev
        mark("R1", cand_ok, "hard", "candidate dev eval present", [f"dev_eval:{family}:candidate"])

        # R2 no holdout reference (structural)
        blob = str(proposal).lower()
        mark("R2", "holdout" not in blob, "hard", "no holdout reference in proposal", ["proposal"])

        # Numeric rules only if candidate eval exists
        if cand_ok:
            cur = float(current_dev.get("solved_per_100_evals", 0.0))
            cand = float(candidate_dev.get("solved_per_100_evals", 0.0))
            base = float(baseline_dev.get("solved_per_100_evals", 0.0))
            cur_rate = float(current_dev.get("solved_rate", 0.0))
            cand_rate = float(candidate_dev.get("solved_rate", 0.0))
            delta = cand - cur
            mark("R3", not (cand < cur), "soft", f"candidate not worse than current ({cand:.4f} >= {cur:.4f})", [f"dev_eval:{family}:candidate", f"dev_eval:{family}:current"])
            mark("R4", not (delta < min_delta and cand_rate <= cur_rate), "soft", f"minimum improvement / no-noise gain (delta={delta:.4f}, min={min_delta})", [f"dev_eval:{family}:candidate"])
            mark("R5", not (cand > cur and (cur_rate - cand_rate) > 0.10), "soft", f"no solved_rate collapse (cur_rate={cur_rate:.3f}, cand_rate={cand_rate:.3f})", [f"dev_eval:{family}:candidate"])
            # R6 complexity/churn
            cand_policy = proposal.get("candidate_policy", {})
            weight_changes = 0
            before_after = diff.get("operator_weights")
            if isinstance(before_after, dict):
                b = before_after.get("before") or {}
                a = before_after.get("after") or {}
                keys = set(b.keys()) | set(a.keys())
                weight_changes = sum(1 for k in keys if b.get(k) != a.get(k))
            beam_delta = 0
            bw = diff.get("beam_width")
            if isinstance(bw, dict):
                beam_delta = int(bw.get("after") or 0) - int(bw.get("before") or 0)
            eps = float(cand_policy.get("exploration_epsilon", 0.0))
            mark("R6", not (weight_changes > max_weight_changes or eps > 0.35 or beam_delta > 2), "soft",
                 f"bounded churn (weight_changes={weight_changes}, eps={eps}, beam_delta={beam_delta})", ["proposal"])
            # R7 repeated fingerprint
            seen = {h.get("candidate_policy_checksum") for h in history if h.get("candidate_policy_checksum")}
            fp = proposal.get("candidate_policy_checksum")
            mark("R7", fp not in seen, "soft", "proposal fingerprint not repeated", ["proposal"])
            # R8 below baseline
            mark("R8", not (cand > cur and cand < base), "soft", f"not weak-vs-baseline (cand={cand:.4f}, base={base:.4f})", [f"dev_eval:{family}:baseline"])
        else:
            for r in ["R3","R4","R5","R6","R7","R8"]:
                mark(r, False, "soft", "candidate eval missing; cannot assess", [f"dev_eval:{family}:candidate"])

        if hard:
            recommendation = "reject"
        elif any(r in soft for r in ["R3", "R7"]):
            recommendation = "reject"
        elif soft:
            recommendation = "revise"
        else:
            recommendation = "accept"

        return {
            "role": self.name,
            "type": "critique",
            "family": family,
            "recommendation": recommendation,
            "hard_fails": hard,
            "soft_fails": soft,
            "checks": checks,
            "evidence_refs": [f"dev_eval:{family}:current", f"dev_eval:{family}:candidate", f"dev_eval:{family}:baseline", "proposal"],
        }


class SelectorAgent:
    name = "selector"

    def decide(self, *, proposal: dict[str, Any], critique: dict[str, Any], current_dev: dict[str, Any], candidate_dev: dict[str, Any], binding: bool, min_delta: float = 0.05, revision_available: bool = False) -> dict[str, Any]:
        cur = float(current_dev.get("solved_per_100_evals", 0.0))
        cand = float(candidate_dev.get("solved_per_100_evals", 0.0))
        delta = cand - cur
        hard = critique.get("hard_fails", []) if critique else []
        soft = critique.get("soft_fails", []) if critique else []
        rec = (critique or {}).get("recommendation", "accept")

        if not binding:
            # D2: log critique but ignore it; greedy dev improvement only
            decision = "accept" if delta > 0 else "reject"
            reason = "non_binding_greedy_dev_improvement" if decision == "accept" else "non_binding_no_dev_improvement"
            return {"role": self.name, "type": "decision", "decision": decision, "binding": False, "delta_dev_solved_per_100": delta, "reason": reason, "ignored_critique_recommendation": rec}

        # D3 binding
        if hard:
            return {"role": self.name, "type": "decision", "decision": "reject", "binding": True, "delta_dev_solved_per_100": delta, "reason": f"hard_fail:{hard[0]}", "hard_fails": hard}
        if "R3" in soft or "R7" in soft:
            return {"role": self.name, "type": "decision", "decision": "reject", "binding": True, "delta_dev_solved_per_100": delta, "reason": "binding_soft_reject", "soft_fails": soft}
        if rec == "revise" and revision_available and soft:
            return {"role": self.name, "type": "decision", "decision": "revise", "binding": True, "delta_dev_solved_per_100": delta, "reason": "binding_revise_requested", "soft_fails": soft}
        # accept only with meaningful improvement and no unresolved soft fails except R8 handled by revise path
        if delta >= (2 * min_delta) and "R5" not in soft:
            return {"role": self.name, "type": "decision", "decision": "accept", "binding": True, "delta_dev_solved_per_100": delta, "reason": "binding_accept_strong_delta"}
        if delta > 0 and not soft:
            return {"role": self.name, "type": "decision", "decision": "accept", "binding": True, "delta_dev_solved_per_100": delta, "reason": "binding_accept_no_soft_fails"}
        return {"role": self.name, "type": "decision", "decision": "reject", "binding": True, "delta_dev_solved_per_100": delta, "reason": "binding_insufficient_or_soft_fails", "soft_fails": soft}
