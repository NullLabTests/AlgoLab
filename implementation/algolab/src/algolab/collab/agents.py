"""Three deterministic strategy roles for Protocol 245.

Roles are distinct:
- Proposer: proposes a policy modification from dev evidence.
- Critic: evaluates proposal against dev evidence / risks; can recommend reject/revise.
- Selector: applies pre-registered rule to proposal+critique+dev metrics; only role
  that can accept a policy change.

All inputs are explicit. None of these functions accept holdout data.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from .strategy import StrategyPolicy, default_baseline_policy, policy_diff
from .programs import programs_for_family, program_key, run_program


def _best_ops_for_family(family: str, dev_tasks: list[dict[str, Any]], top_n: int = 5) -> list[str]:
    """Deterministic heuristic: find ops appearing in programs that solve dev tasks.
    Uses ONLY dev tasks (caller responsibility)."""
    progs = programs_for_family(family)
    solved_by: dict[str, int] = {}
    # brute force small space deterministically
    for prog in progs:
        k = program_key(prog)
        op = str(prog.get("op") or prog.get("map_op") or "identity")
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
        if score > 0:
            solved_by[token] = solved_by.get(token, 0) + score
            solved_by[k] = solved_by.get(k, 0) + score
    ranked = sorted(solved_by.items(), key=lambda kv: (-kv[1], kv[0]))
    return [k for k, _ in ranked[:top_n]]


class ProposerAgent:
    role = "proposer"

    def propose(
        self,
        *,
        round_index: int,
        family: str,
        current: StrategyPolicy,
        dev_evidence: dict[str, Any],
        dev_tasks_summary: list[dict[str, Any]],
        history: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Emit a policy proposal based on dev evidence only."""
        # evidence refs the proposer actually used
        evidence_refs = [
            f"dev_eval:{family}:round:{max(0, round_index-1)}",
            f"dev_tasks_summary:{family}",
        ]
        # deterministic proposal: adjust weights toward ops that solve dev tasks
        top_ops = _best_ops_for_family(family, dev_tasks_summary, top_n=6)
        new_weights = dict(current.operator_weights)
        for i, op in enumerate(top_ops):
            new_weights[op] = max(new_weights.get(op, 0.0), 1.0 - i * 0.1)
        # small scheduled tweaks based on round / evidence
        solved_rate = float(dev_evidence.get("solved_rate", 0.0))
        beam = current.beam_width
        epsilon = current.exploration_epsilon
        cost_penalty = current.cost_penalty
        if solved_rate < 0.3:
            beam = min(8, beam + 1)
            epsilon = min(0.5, epsilon + 0.05)
        elif solved_rate > 0.8:
            epsilon = max(0.0, epsilon - 0.05)
            cost_penalty = min(1.0, cost_penalty + 0.05)
        else:
            beam = min(8, max(2, beam))
        # also respond to prior critique if any
        last_critique = None
        for msg in reversed(history):
            if msg.get("role") == "critic" and msg.get("round") == round_index - 1:
                last_critique = msg
                break
        if last_critique and last_critique.get("payload", {}).get("recommendation") == "revise":
            # conservative move
            epsilon = max(0.0, epsilon - 0.05)
            evidence_refs.append(f"critique:{last_critique.get('id')}")

        candidate = current.with_updates(
            name=f"proposed-r{round_index}-{family}",
            version=current.version + 1,
            operator_weights=new_weights,
            beam_width=beam,
            exploration_epsilon=round(epsilon, 6),
            cost_penalty=round(cost_penalty, 6),
            parent_id=current.policy_id,
            rationale=f"Round {round_index}: weight top dev-solving ops; adjust beam/epsilon from dev solved_rate={solved_rate:.3f}.",
        )
        diff = policy_diff(current, candidate)
        return {
            "type": "proposal",
            "id": f"proposal-r{round_index}-{family}",
            "round": round_index,
            "family": family,
            "current_policy": asdict(current),
            "proposed_policy": asdict(candidate),
            "diff": diff,
            "rationale": candidate.rationale,
            "expected_effect": "Increase dev solved_rate by prioritizing observed-success operators.",
            "evidence_refs": evidence_refs,
            "used_dev_only": True,
        }


class CriticAgent:
    role = "critic"

    def critique(
        self,
        *,
        round_index: int,
        family: str,
        proposal: dict[str, Any],
        dev_evidence: dict[str, Any],
        baseline_dev_evidence: dict[str, Any],
        history: list[dict[str, Any]],
    ) -> dict[str, Any]:
        evidence_refs = [
            f"proposal:{proposal['id']}",
            f"dev_eval:{family}:round:{max(0, round_index-1)}",
            f"baseline_dev_eval:{family}",
        ]
        risks: list[str] = []
        rec = "accept"
        score = 0.0
        # check proposal has evidence
        if not proposal.get("evidence_refs"):
            risks.append("missing_evidence_refs")
            rec = "reject"
        # check it uses dev only flag
        if not proposal.get("used_dev_only", False):
            risks.append("holdout_contamination_risk")
            rec = "reject"
        # check diff exists
        diff = proposal.get("diff", {})
        if not diff:
            risks.append("no_change")
            rec = "reject"
        # budget/complexity risk
        prop = proposal["proposed_policy"]
        if prop.get("beam_width", 0) > 8:
            risks.append("beam_too_large")
            rec = "revise"
        if prop.get("exploration_epsilon", 0) > 0.4:
            risks.append("high_exploration_risk")
            # not fatal
            score -= 0.1
        # compare to baseline evidence trend
        base_rate = float(baseline_dev_evidence.get("solved_rate", 0.0))
        cur_rate = float(dev_evidence.get("solved_rate", 0.0))
        if cur_rate < base_rate - 0.1:
            risks.append("dev_regression_signal")
            score -= 0.2
            if rec == "accept":
                rec = "revise"
        else:
            score += 0.2
        # reward evidence-backed weight changes
        if any(k == "operator_weights" for k in diff):
            score += 0.3
            evidence_refs.append(f"diff:{proposal['id']}:operator_weights")
        if rec == "reject":
            score -= 0.5
        return {
            "type": "critique",
            "id": f"critique-r{round_index}-{family}",
            "round": round_index,
            "family": family,
            "proposal_id": proposal["id"],
            "recommendation": rec,
            "risk_flags": risks,
            "score": round(score, 6),
            "evidence_refs": evidence_refs,
            "used_dev_only": True,
        }


class SelectorAgent:
    role = "selector"

    def decide(
        self,
        *,
        round_index: int,
        family: str,
        proposal: dict[str, Any],
        critique: dict[str, Any],
        dev_eval_current: dict[str, Any],
        dev_eval_candidate: dict[str, Any],
    ) -> dict[str, Any]:
        """Pre-registered selection rule. Only Selector can accept."""
        evidence_refs = [
            f"proposal:{proposal['id']}",
            f"critique:{critique['id']}",
            f"dev_eval_current:{family}:round:{round_index}",
            f"dev_eval_candidate:{family}:round:{round_index}",
        ]
        rec = critique.get("recommendation")
        risks = critique.get("risk_flags", [])
        # hard rejects
        if rec == "reject" or "holdout_contamination_risk" in risks or "missing_evidence_refs" in risks:
            decision = "reject"
            reason = "Rejected by critic hard rule / missing evidence / contamination risk."
        else:
            # compare dev metrics
            cur = float(dev_eval_current.get("solved_per_100_evals", 0.0))
            cand = float(dev_eval_candidate.get("solved_per_100_evals", 0.0))
            delta = cand - cur
            if delta > 0.0 and rec in ("accept", "revise"):
                # accept if improves; even "revise" is acceptable when dev improved (but note)
                decision = "accept"
                reason = f"Accepted: candidate dev solved_per_100_evals {cand:.4f} > current {cur:.4f} (delta={delta:.4f})."
                if rec == "revise":
                    reason += " Critic suggested revise but dev improvement met acceptance gate."
            elif delta == 0.0 and rec == "accept" and float(dev_eval_candidate.get("solved_rate", 0.0)) > float(dev_eval_current.get("solved_rate", 0.0)):
                decision = "accept"
                reason = "Accepted on tie-break: equal efficiency but higher solved_rate."
            else:
                decision = "reject"
                reason = f"Rejected: no dev efficiency improvement (candidate {cand:.4f} vs current {cur:.4f})."
        return {
            "type": "decision",
            "id": f"decision-r{round_index}-{family}",
            "round": round_index,
            "family": family,
            "proposal_id": proposal["id"],
            "critique_id": critique["id"],
            "decision": decision,
            "rationale": reason,
            "evidence_refs": evidence_refs,
            "used_dev_only": True,
        }
