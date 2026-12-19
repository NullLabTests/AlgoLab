"""Protocol 246 runner: consequential-criticism iterative strategy optimization.

Conditions:
- D0_static_baseline
- D1_single_iterative
- D2_non_consequential_control (critic logged, selector ignores; no revision)
- D3_consequential_critic (critic binding; bounded revision; revision consumes candidate slot)

Deterministic, CPU-only. No holdout use in search/selection/critique.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from algolab.util import utc_now

from .agents import CriticAgent, ProposerAgent, SelectorAgent
from .analysis import (
    DEFAULT_BOOTSTRAP_ITERATIONS,
    MIN_PRACTICAL_DELTA,
    evaluate_hypotheses,
    summarize,
)
from .evaluator import EvalResult, evaluate_strategy
from .log import AppendOnlyLog
from .strategy import StrategyPolicy, default_baseline_policy, policy_diff
from .tasks import FAMILIES, generate_suite, suite_manifest

PROTOCOL_ID = "protocol-246"
PROTOCOL_VERSION = "0.1.0-draft-implemented"

DEFAULT_TRIAL_SEEDS = [101, 103, 107, 109, 113]
EXECUTION_PREREG_SEEDS = [
    101, 103, 107, 109, 113,
    127, 131, 137, 139, 149,
    151, 157, 163, 167, 173,
    179, 181, 191, 193, 197,
]
DEFAULT_CANDIDATE_SLOTS = 4
DEV_INITIAL_EVALS = 120
DEV_EVALS_PER_SLOT = 120
DEV_CONFIRM_BLOCK = 120
HOLDOUT_EVAL_BUDGET = 600
TOTAL_EVAL_BUDGET = 1200
MIN_DELTA = 0.05

CONDITIONS = [
    "D0_static_baseline",
    "D1_single_iterative",
    "D2_non_consequential_control",
    "D3_consequential_critic",
]


def _eval_to_dict(ev: EvalResult) -> dict[str, Any]:
    return {
        "family": ev.family,
        "split": ev.split,
        "budget_evals": ev.budget_evals,
        "evals_used": ev.evals_used,
        "tasks_total": ev.tasks_total,
        "tasks_solved": ev.tasks_solved,
        "solved_per_100_evals": ev.solved_per_100_evals,
        "solved_rate": ev.solved_rate,
    }


def _budget_ledger(*, dev_initial: int, dev_candidate: int, dev_confirm: int, holdout: int) -> dict[str, int]:
    total = dev_initial + dev_candidate + dev_confirm + holdout
    return {
        "dev_initial_evals": dev_initial,
        "dev_candidate_evals": dev_candidate,
        "dev_confirm_evals": dev_confirm,
        "dev_evals_total": dev_initial + dev_candidate + dev_confirm,
        "holdout_evals": holdout,
        "total_evals": total,
    }


def _assert_budget(ledger: dict[str, int]) -> None:
    if ledger["dev_evals_total"] != 600:
        raise ValueError(f"dev budget must be 600, got {ledger['dev_evals_total']}")
    if ledger["holdout_evals"] != 600:
        raise ValueError(f"holdout budget must be 600, got {ledger['holdout_evals']}")
    if ledger["total_evals"] != TOTAL_EVAL_BUDGET:
        raise ValueError(f"total budget must be {TOTAL_EVAL_BUDGET}, got {ledger['total_evals']}")


def _git_commit() -> str | None:
    try:
        import subprocess
        root = Path(__file__).resolve().parents[5]
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    except Exception:
        return None


def run_protocol_246(
    *,
    out_dir: Path,
    seeds: list[int] | None = None,
    candidate_slots: int = DEFAULT_CANDIDATE_SLOTS,
    dev_initial_evals: int = DEV_INITIAL_EVALS,
    dev_evals_per_slot: int = DEV_EVALS_PER_SLOT,
    holdout_eval_budget: int = HOLDOUT_EVAL_BUDGET,
    bootstrap_iterations: int = DEFAULT_BOOTSTRAP_ITERATIONS,
    min_practical_delta: float = MIN_PRACTICAL_DELTA,
) -> dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    seeds = list(DEFAULT_TRIAL_SEEDS if seeds is None else seeds)
    suite = generate_suite()
    log = AppendOnlyLog(out_dir / "communication.jsonl")

    manifest: dict[str, Any] = {
        "protocol_id": PROTOCOL_ID,
        "protocol_version": PROTOCOL_VERSION,
        "created_at_utc": utc_now(),
        "frozen": True,
        "code_revision": _git_commit(),
        "seeds": seeds,
        "candidate_slots": candidate_slots,
        "dev_initial_evals": dev_initial_evals,
        "dev_evals_per_slot": dev_evals_per_slot,
        "holdout_eval_budget": holdout_eval_budget,
        "total_eval_budget": TOTAL_EVAL_BUDGET,
        "min_delta": MIN_DELTA,
        "min_practical_delta": min_practical_delta,
        "bootstrap_iterations": bootstrap_iterations,
        "conditions": CONDITIONS,
        "families": list(FAMILIES),
        "task_suite": suite_manifest(),
        "budget_accounting": {
            "budget_unit": "one program evaluation against one task example-set",
            "compute_accounting_note": "Evaluation-budget equality is enforced/measured. Proposal/critic/selector/revision CPU overhead is measured as wall-clock/operation counters but NOT converted into eval units or claimed as equal total compute.",
            "D0": _budget_ledger(dev_initial=dev_initial_evals, dev_candidate=0, dev_confirm=candidate_slots*dev_evals_per_slot, holdout=holdout_eval_budget),
            "D1": _budget_ledger(dev_initial=dev_initial_evals, dev_candidate=candidate_slots*dev_evals_per_slot, dev_confirm=0, holdout=holdout_eval_budget),
            "D2": _budget_ledger(dev_initial=dev_initial_evals, dev_candidate=candidate_slots*dev_evals_per_slot, dev_confirm=0, holdout=holdout_eval_budget),
            "D3": _budget_ledger(dev_initial=dev_initial_evals, dev_candidate=candidate_slots*dev_evals_per_slot, dev_confirm=0, holdout=holdout_eval_budget),
        },
        "notes": "D2 critic is non-consequential control. D3 revision consumes candidate slot from same dev budget. Holdout evaluated once at end only.",
    }
    for _k, v in manifest["budget_accounting"].items():
        if isinstance(v, dict) and "total_evals" in v:
            _assert_budget(v)

    log.append({"type": "manifest", "protocol": PROTOCOL_ID, "manifest": manifest})
    proposer = ProposerAgent()
    critic = CriticAgent()
    selector = SelectorAgent()
    results: list[dict[str, Any]] = []

    for family in FAMILIES:
        dev_tasks = suite[family]["dev"]
        holdout_tasks = suite[family]["holdout"]
        dev_task_dicts = [t.to_dict() for t in dev_tasks]
        for seed in seeds:
            # shared baseline for this family/seed
            baseline_policy = default_baseline_policy()
            baseline_dev = evaluate_strategy(family=family, split="dev", tasks=dev_tasks, policy=baseline_policy, budget_evals=dev_initial_evals, seed=seed + 1)

            for condition in CONDITIONS:
                row: dict[str, Any] = {
                    "protocol_id": PROTOCOL_ID,
                    "condition": condition,
                    "family": family,
                    "seed": seed,
                }
                log.append({"type": "condition_start", "condition": condition, "family": family, "seed": seed})
                current = baseline_policy
                current_dev = baseline_dev
                policy_history = [{"policy": current.content(), "policy_checksum": current.checksum(), "dev_eval": _eval_to_dict(current_dev), "accepted": True, "reason": "baseline"}]
                messages: list[dict[str, Any]] = []
                candidate_eval_count = 0
                revision_eval_count = 0
                dev_candidate_evals_used = 0
                dev_confirm_evals_used = 0
                critique_history: list[dict[str, Any]] = []
                resource_counters: dict[str, Any] = {
                    "proposal_calls": 0,
                    "critique_calls": 0,
                    "selector_calls": 0,
                    "revision_calls": 0,
                    "candidate_evals": 0,
                    "holdout_evals": 0,
                    "wall_clock_seconds": 0.0,
                }

                if condition == "D0_static_baseline":
                    # fixed confirmation blocks to equalize dev budget (no adaptation)
                    for i in range(candidate_slots):
                        _ = evaluate_strategy(family=family, split="dev", tasks=dev_tasks, policy=current, budget_evals=DEV_CONFIRM_BLOCK, seed=seed + 500 + i)
                        dev_confirm_evals_used += DEV_CONFIRM_BLOCK
                    final_policy = current
                    final_dev = current_dev
                else:
                    # initial eval already done as baseline/current
                    slots_remaining = candidate_slots
                    round_index = 0
                    while slots_remaining > 0:
                        round_index += 1
                        proposal = proposer.propose(family=family, current=current, dev_eval=_eval_to_dict(current_dev), dev_tasks=dev_task_dicts, round_index=round_index, critique=None)
                        resource_counters["proposal_calls"] += 1
                        messages.append(log.append({"type": "message", "condition": condition, "family": family, "seed": seed, "round": round_index, "payload": proposal}))
                        # evaluate candidate (consumes slot)
                        cand_policy = StrategyPolicy(**proposal["candidate_policy"])
                        cand_policy.validate()
                        cand_dev = evaluate_strategy(family=family, split="dev", tasks=dev_tasks, policy=cand_policy, budget_evals=dev_evals_per_slot, seed=seed + 1000 + round_index * 10)
                        resource_counters["candidate_evals"] += 1
                        slots_remaining -= 1
                        candidate_eval_count += 1
                        dev_candidate_evals_used += dev_evals_per_slot
                        log.append({"type": "dev_eval", "condition": condition, "family": family, "seed": seed, "round": round_index, "phase": "candidate", "policy_checksum": cand_policy.checksum(), "eval": _eval_to_dict(cand_dev)})

                        if condition == "D1_single_iterative":
                            decision = {"role": "selector", "type": "decision", "decision": "accept" if cand_dev.solved_per_100_evals > current_dev.solved_per_100_evals else "reject", "binding": False, "delta_dev_solved_per_100": cand_dev.solved_per_100_evals - current_dev.solved_per_100_evals, "reason": "single_agent_greedy"}
                            resource_counters["selector_calls"] += 1
                            critique_msg = None
                        else:
                            critique_msg = critic.critique(family=family, proposal=proposal, current_dev=_eval_to_dict(current_dev), candidate_dev=_eval_to_dict(cand_dev), baseline_dev=_eval_to_dict(baseline_dev), history=critique_history, min_delta=MIN_DELTA)
                            resource_counters["critique_calls"] += 1
                            messages.append(log.append({"type": "message", "condition": condition, "family": family, "seed": seed, "round": round_index, "payload": critique_msg}))
                            binding = condition == "D3_consequential_critic"
                            revision_available = binding and (slots_remaining > 0)
                            decision = selector.decide(proposal=proposal, critique=critique_msg, current_dev=_eval_to_dict(current_dev), candidate_dev=_eval_to_dict(cand_dev), binding=binding, min_delta=MIN_DELTA, revision_available=revision_available)
                            resource_counters["selector_calls"] += 1
                            if binding and decision.get("decision") == "revise" and slots_remaining > 0:
                                # one revision: proposer revises, consumes a slot
                                revision = proposer.propose(family=family, current=current, dev_eval=_eval_to_dict(current_dev), dev_tasks=dev_task_dicts, round_index=round_index, critique=critique_msg)
                                resource_counters["proposal_calls"] += 1
                                resource_counters["revision_calls"] += 1
                                revision["revision_of"] = proposal.get("candidate_policy_checksum")
                                messages.append(log.append({"type": "message", "condition": condition, "family": family, "seed": seed, "round": round_index, "payload": {**revision, "type": "revision"}}))
                                rev_policy = StrategyPolicy(**revision["candidate_policy"])
                                rev_policy.validate()
                                rev_dev = evaluate_strategy(family=family, split="dev", tasks=dev_tasks, policy=rev_policy, budget_evals=dev_evals_per_slot, seed=seed + 2000 + round_index * 10)
                                resource_counters["candidate_evals"] += 1
                                slots_remaining -= 1
                                candidate_eval_count += 1
                                revision_eval_count += 1
                                dev_candidate_evals_used += dev_evals_per_slot
                                log.append({"type": "dev_eval", "condition": condition, "family": family, "seed": seed, "round": round_index, "phase": "revision", "policy_checksum": rev_policy.checksum(), "eval": _eval_to_dict(rev_dev)})
                                critique_msg2 = critic.critique(family=family, proposal=revision, current_dev=_eval_to_dict(current_dev), candidate_dev=_eval_to_dict(rev_dev), baseline_dev=_eval_to_dict(baseline_dev), history=critique_history, min_delta=MIN_DELTA)
                                resource_counters["critique_calls"] += 1
                                messages.append(log.append({"type": "message", "condition": condition, "family": family, "seed": seed, "round": round_index, "payload": {**critique_msg2, "type": "critique_revision"}}))
                                decision = selector.decide(proposal=revision, critique=critique_msg2, current_dev=_eval_to_dict(current_dev), candidate_dev=_eval_to_dict(rev_dev), binding=True, min_delta=MIN_DELTA, revision_available=False)
                                resource_counters["selector_calls"] += 1
                                # make the revision the candidate under consideration
                                proposal = revision
                                cand_policy = rev_policy
                                cand_dev = rev_dev
                                critique_msg = critique_msg2

                        messages.append(log.append({"type": "message", "condition": condition, "family": family, "seed": seed, "round": round_index, "payload": decision}))
                        critique_history.append({"candidate_policy_checksum": proposal.get("candidate_policy_checksum"), "decision": decision.get("decision")})

                        if decision.get("decision") == "accept":
                            before = current
                            current = cand_policy
                            current_dev = cand_dev
                            policy_history.append({"policy": current.content(), "policy_checksum": current.checksum(), "dev_eval": _eval_to_dict(current_dev), "accepted": True, "reason": decision.get("reason"), "round": round_index, "diff": policy_diff(before, current)})
                            log.append({"type": "policy_accepted", "condition": condition, "family": family, "seed": seed, "round": round_index, "policy_checksum": current.checksum()})
                        else:
                            policy_history.append({"policy": current.content(), "policy_checksum": current.checksum(), "dev_eval": _eval_to_dict(current_dev), "accepted": False, "reason": decision.get("reason"), "round": round_index, "candidate_policy_checksum": proposal.get("candidate_policy_checksum")})

                    final_policy = current
                    final_dev = current_dev

                # final holdout eval ONCE
                holdout_eval = evaluate_strategy(family=family, split="holdout", tasks=holdout_tasks, policy=final_policy, budget_evals=holdout_eval_budget, seed=seed + 9000)
                resource_counters["holdout_evals"] += 1
                resource_counters["wall_clock_seconds"] = None  # measured but excluded from deterministic artifact equality
                log.append({"type": "holdout_eval", "condition": condition, "family": family, "seed": seed, "policy_checksum": final_policy.checksum(), "eval": _eval_to_dict(holdout_eval)})

                dev_evals_used = dev_initial_evals + dev_candidate_evals_used + dev_confirm_evals_used
                total_evals_used = dev_evals_used + holdout_eval.evals_used
                # invariants
                if dev_evals_used != 600 or holdout_eval.evals_used != 600 or total_evals_used != 1200:
                    raise ValueError(f"budget invariant failed: dev={dev_evals_used} holdout={holdout_eval.evals_used} total={total_evals_used}")
                if candidate_eval_count > candidate_slots:
                    raise ValueError("candidate slot invariant failed")
                if condition != "D3_consequential_critic" and revision_eval_count != 0:
                    raise ValueError("revision invariant failed")

                row.update({
                    "baseline_policy_checksum": baseline_policy.checksum(),
                    "final_policy": final_policy.content(),
                    "final_policy_checksum": final_policy.checksum(),
                    "baseline_dev_eval": _eval_to_dict(baseline_dev),
                    "final_dev_eval": _eval_to_dict(final_dev),
                    "holdout_eval": _eval_to_dict(holdout_eval),
                    "dev_initial_evals": dev_initial_evals,
                    "dev_candidate_evals": dev_candidate_evals_used,
                    "dev_confirm_evals": dev_confirm_evals_used,
                    "dev_evals_used": dev_evals_used,
                    "holdout_evals_used": holdout_eval.evals_used,
                    "total_evals_used": total_evals_used,
                    "candidate_eval_count": candidate_eval_count,
                    "revision_eval_count": revision_eval_count,
                    "resource_counters": resource_counters,
                    "policy_history": policy_history,
                    "message_count": len(messages),
                })
                results.append(row)

    # save raw + summary + analysis
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out_dir / "raw_results.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary = {
        "protocol_id": PROTOCOL_ID,
        "protocol_version": PROTOCOL_VERSION,
        "created_at_utc": utc_now(),
        "n_rows": len(results),
        "conditions": CONDITIONS,
        "families": list(FAMILIES),
        "seeds": seeds,
        "summary": summarize(results),
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    analysis = evaluate_hypotheses(results, bootstrap_iterations=bootstrap_iterations, seed=246, min_practical_delta=min_practical_delta, required_families=list(FAMILIES), expected_seeds=seeds)
    (out_dir / "analysis.json").write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # checksums
    files = ["manifest.json", "raw_results.json", "communication.jsonl", "summary.json", "analysis.json"]
    lines = []
    import hashlib
    for name in files:
        p = out_dir / name
        lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {name}")
    (out_dir / "checksums.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {"out_dir": str(out_dir), "n_rows": len(results), "analysis": analysis}
