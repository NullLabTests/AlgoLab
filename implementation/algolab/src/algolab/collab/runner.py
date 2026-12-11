"""Protocol 245 runner: 4-condition collaborative iterative strategy optimization.

Runs fully locally, deterministic given manifest. No network, no LLM.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from algolab.util import utc_now

from .agents import CriticAgent, ProposerAgent, SelectorAgent
from .evaluator import EvalResult, evaluate_strategy
from .log import AppendOnlyLog
from .strategy import StrategyPolicy, default_baseline_policy, policy_diff
from .tasks import FAMILIES, generate_suite, suite_manifest

PROTOCOL_ID = "protocol-245"
PROTOCOL_VERSION = "1.0.0"

# Frozen defaults (also written to manifest)
DEFAULT_TRIAL_SEEDS = [101, 103, 107, 109, 113]
DEFAULT_ROUNDS = 4
# Budget: per condition per trial per family
# dev budget used for iterative search decisions (only dev split)
DEV_EVAL_BUDGET_PER_ROUND = 150
# final evaluation budget on holdout (same for all conditions)
HOLDOUT_EVAL_BUDGET = 600
# conventional static gets same total: it spends DEV_EQUIV on dev? No: it does not learn.
# To equalize total evaluation budget, C0 runs no dev-search evaluations; instead
# it gets the same HOLDOUT_EVAL_BUDGET and we also spend an equal "dev baseline"
# evaluation budget for reporting (not used for selection). We make totals explicit.
# Total = dev_evals_spent + holdout_evals_spent.
# C0:  DEV_EQUIV_REPORT (no adaptation) + HOLDOUT = 600 + 600 = 1200
# C1:  ROUNDS*DEV_EVAL_BUDGET_PER_ROUND + HOLDOUT = 4*150 + 600 = 1200
# C2:  1*DEV_EVAL_BUDGET_PER_ROUND (proposal round) + HOLDOUT = 150 + 450? not equal.
# To be fair and simple: every condition gets TOTAL_EVAL_BUDGET split as:
#   holdout_eval_budget = 600 (fixed, final) + dev_eval_budget = 600 (fixed).
# Iterative conditions may split dev_eval_budget across rounds (4x150). Non-iterative
# uses one 150 dev eval and leaves remaining 450 dev evals as unused? That would be unfair.
# Better: all conditions consume exactly DEV_EVAL_BUDGET_TOTAL on dev and HOLDOUT_EVAL_BUDGET on holdout.
# C2 (non-iterative) uses DEV_EVAL_BUDGET_TOTAL in a single round (no iteration) for evaluation.
# C3 uses DEV_EVAL_BUDGET_TOTAL across 4 rounds. C1 same. C0 uses DEV_EVAL_BUDGET_TOTAL as fixed
# baseline measurement (no adaptation). All equal.
DEV_EVAL_BUDGET_TOTAL = 600
HOLDOUT_EVAL_BUDGET = 600
TOTAL_EVAL_BUDGET = DEV_EVAL_BUDGET_TOTAL + HOLDOUT_EVAL_BUDGET


def _assert_budget_config() -> None:
    assert DEV_EVAL_BUDGET_PER_ROUND * DEFAULT_ROUNDS == DEV_EVAL_BUDGET_TOTAL
    assert TOTAL_EVAL_BUDGET == 1200


_assert_budget_config()


def _eval_to_dict(r: EvalResult) -> dict[str, Any]:
    return {
        "family": r.family,
        "split": r.split,
        "budget_evals": r.budget_evals,
        "evals_used": r.evals_used,
        "tasks_total": r.tasks_total,
        "tasks_solved": r.tasks_solved,
        "solved_per_100_evals": r.solved_per_100_evals,
        "solved_rate": r.solved_rate,
    }


def _dev_tasks_summary(tasks: list[Any]) -> list[dict[str, Any]]:
    # redacted summary for agents: includes dev examples (allowed) but no holdout.
    # tasks are TaskInstance objects
    return [{"task_id": t.task_id, "seed": t.seed, "family": t.family, "split": t.split,
             "examples": [dict(ex) for ex in t.examples]} for t in tasks]


def run_condition_c0(
    *, family: str, dev_tasks: list[Any], holdout_tasks: list[Any], seed: int, log: AppendOnlyLog
) -> dict[str, Any]:
    """Conventional static baseline: fixed policy, no learning/collaboration."""
    policy = default_baseline_policy()
    log.append({"type": "condition_start", "condition": "C0_conventional_static", "family": family, "seed": seed,
                "policy": asdict(policy), "evidence_refs": [f"suite:{family}:dev", f"suite:{family}:holdout"]})
    # dev measurement (no adaptation) - spends budget equally for accounting
    dev_eval = evaluate_strategy(policy=policy, tasks=dev_tasks, budget_evals=DEV_EVAL_BUDGET_TOTAL,
                                 seed=seed + 1, split="dev")
    log.append({"type": "dev_eval", "condition": "C0_conventional_static", "family": family, "seed": seed,
                "round": 0, "policy_id": policy.policy_id, "metrics": _eval_to_dict(dev_eval),
                "evidence_refs": [f"policy:{policy.policy_id}", f"suite:{family}:dev"]})
    holdout_eval = evaluate_strategy(policy=policy, tasks=holdout_tasks, budget_evals=HOLDOUT_EVAL_BUDGET,
                                     seed=seed + 2, split="holdout")
    log.append({"type": "holdout_eval", "condition": "C0_conventional_static", "family": family, "seed": seed,
                "policy_id": policy.policy_id, "metrics": _eval_to_dict(holdout_eval),
                "evidence_refs": [f"policy:{policy.policy_id}", f"suite:{family}:holdout"]})
    return {
        "condition": "C0_conventional_static",
        "family": family,
        "seed": seed,
        "rounds": 0,
        "final_policy": asdict(policy),
        "dev_eval": _eval_to_dict(dev_eval),
        "holdout_eval": _eval_to_dict(holdout_eval),
        "dev_evals_used": dev_eval.evals_used,
        "holdout_evals_used": holdout_eval.evals_used,
        "total_evals_used": dev_eval.evals_used + holdout_eval.evals_used,
        "accepted_proposals": 0,
        "messages": 2,
    }


def _run_iterative(
    *, condition: str, family: str, dev_tasks: list[Any], holdout_tasks: list[Any], seed: int,
    log: AppendOnlyLog, rounds: int, multi: bool,
) -> dict[str, Any]:
    proposer = ProposerAgent()
    critic = CriticAgent()
    selector = SelectorAgent()
    current = default_baseline_policy()
    log.append({"type": "condition_start", "condition": condition, "family": family, "seed": seed,
                "policy": asdict(current), "rounds": rounds, "multi": multi,
                "evidence_refs": [f"suite:{family}:dev"]})
    history: list[dict[str, Any]] = []
    accepted = 0
    # Equalize budget: initial + one candidate eval per round = rounds+1 steps.
    dev_steps = rounds + 1
    base_budget = DEV_EVAL_BUDGET_TOTAL // dev_steps
    remainder = DEV_EVAL_BUDGET_TOTAL - base_budget * dev_steps
    step_budgets = [base_budget + (1 if i < remainder else 0) for i in range(dev_steps)]
    assert sum(step_budgets) == DEV_EVAL_BUDGET_TOTAL
    dev_evals_used_total = 0
    # baseline dev measurement for critic reference
    baseline_dev = evaluate_strategy(policy=current, tasks=dev_tasks, budget_evals=step_budgets[0],
                                     seed=seed + 100, split="dev")
    baseline_metrics = _eval_to_dict(baseline_dev)
    dev_evals_used_total += baseline_dev.evals_used
    log.append({"type": "dev_eval", "condition": condition, "family": family, "seed": seed, "round": 0,
                "policy_id": current.policy_id, "metrics": baseline_metrics,
                "evidence_refs": [f"policy:{current.policy_id}", f"suite:{family}:dev"]})
    current_dev_metrics = baseline_metrics

    for r in range(1, rounds + 1):
        proposal = proposer.propose(round_index=r, family=family, current=current,
                                    dev_evidence=current_dev_metrics,
                                    dev_tasks_summary=_dev_tasks_summary(dev_tasks),
                                    history=history)
        log.append({"type": "message", "condition": condition, "family": family, "seed": seed,
                    "role": "proposer", "round": r, "payload": proposal,
                    "evidence_refs": proposal["evidence_refs"]})
        history.append({"role": "proposer", "round": r, "id": proposal["id"], "payload": proposal})

        if multi:
            critique = critic.critique(round_index=r, family=family, proposal=proposal,
                                       dev_evidence=current_dev_metrics,
                                       baseline_dev_evidence=baseline_metrics, history=history)
            log.append({"type": "message", "condition": condition, "family": family, "seed": seed,
                        "role": "critic", "round": r, "payload": critique,
                        "evidence_refs": critique["evidence_refs"]})
            history.append({"role": "critic", "round": r, "id": critique["id"], "payload": critique})
        else:
            # single-agent: no separate critic role/message (explicitly single-agent condition)
            critique = {"id": f"selfcritique-r{r}-{family}", "recommendation": "accept", "risk_flags": [],
                        "score": 0.0, "evidence_refs": [f"proposal:{proposal['id']}"], "used_dev_only": True}

        # evaluate candidate on dev (uses budget)
        candidate_policy = StrategyPolicy(**proposal["proposed_policy"])
        cand_eval = evaluate_strategy(policy=candidate_policy, tasks=dev_tasks, budget_evals=step_budgets[r],
                                      seed=seed + 200 + r, split="dev")
        cand_metrics = _eval_to_dict(cand_eval)
        dev_evals_used_total += cand_eval.evals_used
        log.append({"type": "dev_eval", "condition": condition, "family": family, "seed": seed, "round": r,
                    "policy_id": candidate_policy.policy_id, "role": "candidate_eval",
                    "metrics": cand_metrics,
                    "evidence_refs": [f"policy:{candidate_policy.policy_id}", f"suite:{family}:dev", f"proposal:{proposal['id']}"]})

        if multi:
            decision = selector.decide(round_index=r, family=family, proposal=proposal, critique=critique,
                                       dev_eval_current=current_dev_metrics, dev_eval_candidate=cand_metrics)
            log.append({"type": "message", "condition": condition, "family": family, "seed": seed,
                        "role": "selector", "round": r, "payload": decision,
                        "evidence_refs": decision["evidence_refs"]})
            history.append({"role": "selector", "round": r, "id": decision["id"], "payload": decision})
            accepted_flag = decision["decision"] == "accept"
        else:
            # single-agent deterministic rule: accept if candidate improves dev efficiency
            accepted_flag = cand_metrics["solved_per_100_evals"] > current_dev_metrics["solved_per_100_evals"]
            decision = {"id": f"selfdecision-r{r}-{family}", "decision": "accept" if accepted_flag else "reject",
                        "rationale": "single-agent greedy dev improvement rule", "evidence_refs": [f"proposal:{proposal['id']}"], "used_dev_only": True}
            log.append({"type": "message", "condition": condition, "family": family, "seed": seed,
                        "role": "selector", "round": r, "payload": {**decision, "type": "decision", "round": r, "family": family},
                        "evidence_refs": decision["evidence_refs"]})
            history.append({"role": "selector", "round": r, "id": decision["id"], "payload": decision})

        if accepted_flag:
            current = candidate_policy
            current_dev_metrics = cand_metrics
            accepted += 1
            log.append({"type": "policy_accepted", "condition": condition, "family": family, "seed": seed, "round": r,
                        "policy_id": current.policy_id, "evidence_refs": [f"decision:{decision['id']}", f"policy:{current.policy_id}"]})

    assert dev_evals_used_total == DEV_EVAL_BUDGET_TOTAL, (dev_evals_used_total, DEV_EVAL_BUDGET_TOTAL)

    # held-out evaluation (never used before this point)
    holdout_eval = evaluate_strategy(policy=current, tasks=holdout_tasks, budget_evals=HOLDOUT_EVAL_BUDGET,
                                     seed=seed + 5000, split="holdout")
    log.append({"type": "holdout_eval", "condition": condition, "family": family, "seed": seed,
                "policy_id": current.policy_id, "metrics": _eval_to_dict(holdout_eval),
                "evidence_refs": [f"policy:{current.policy_id}", f"suite:{family}:holdout"]})
    # collaboration count: rounds with proposer+critic+selector messages
    collab_rounds = 0
    for r in range(1, rounds + 1):
        roles = {m["role"] for m in history if m.get("round") == r}
        if multi and {"proposer", "critic", "selector"}.issubset(roles):
            collab_rounds += 1
    return {
        "condition": condition,
        "family": family,
        "seed": seed,
        "rounds": rounds,
        "final_policy": asdict(current),
        "dev_eval": current_dev_metrics,
        "holdout_eval": _eval_to_dict(holdout_eval),
        "dev_evals_used": dev_evals_used_total,
        "holdout_evals_used": holdout_eval.evals_used,
        "total_evals_used": dev_evals_used_total + holdout_eval.evals_used,
        "accepted_proposals": accepted,
        "collaboration_rounds": collab_rounds,
        "messages": len([m for m in history]),
    }


def run_condition_c1(**kw: Any) -> dict[str, Any]:
    return _run_iterative(condition="C1_single_iterative", rounds=DEFAULT_ROUNDS, multi=False, **kw)


def run_condition_c2(**kw: Any) -> dict[str, Any]:
    # One collaboration round, but same TOTAL dev budget (split into initial + 1 candidate eval).
    return _run_iterative(condition="C2_multi_non_iterative", rounds=1, multi=True, **kw)


def run_condition_c3(**kw: Any) -> dict[str, Any]:
    return _run_iterative(condition="C3_multi_iterative", rounds=DEFAULT_ROUNDS, multi=True, **kw)


def run_protocol_245(*, out_dir: Path, trial_seeds: list[int] | None = None, rounds: int = DEFAULT_ROUNDS) -> dict[str, Any]:
    _assert_budget_config()
    if rounds != DEFAULT_ROUNDS:
        raise ValueError("rounds frozen to DEFAULT_ROUNDS for this preregistration")
    trial_seeds = list(trial_seeds or DEFAULT_TRIAL_SEEDS)
    out_dir.mkdir(parents=True, exist_ok=False)
    suite = generate_suite()
    manifest = {
        "protocol_id": PROTOCOL_ID,
        "protocol_version": PROTOCOL_VERSION,
        "created_at_utc": utc_now(),
        "trial_seeds": trial_seeds,
        "rounds": DEFAULT_ROUNDS,
        "dev_eval_budget_total": DEV_EVAL_BUDGET_TOTAL,
        "dev_eval_budget_per_round": DEV_EVAL_BUDGET_PER_ROUND,
        "holdout_eval_budget": HOLDOUT_EVAL_BUDGET,
        "total_eval_budget": TOTAL_EVAL_BUDGET,
        "families": list(FAMILIES),
        "task_suite": suite_manifest(),
        "conditions": ["C0_conventional_static", "C1_single_iterative", "C2_multi_non_iterative", "C3_multi_iterative"],
        "primary_metric": "holdout_solved_per_100_evals",
        "hypotheses": {
            "H1": "C3 > C0 on >=2/3 families; paired bootstrap 95% CI lower>0 and BH-FDR q<=0.05",
            "H2": "C3 > C1 on >=2/3 families; same gate",
            "H3": "C3 > C2 on >=2/3 families; same gate",
        },
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    log = AppendOnlyLog(out_dir / "communication.jsonl")
    log.append({"type": "manifest", "manifest": manifest})

    results: list[dict[str, Any]] = []
    for family in FAMILIES:
        dev_tasks = suite[family]["dev"]
        holdout_tasks = suite[family]["holdout"]
        # isolation guard: assert disjoint ids/seeds
        dev_ids = {t.task_id for t in dev_tasks}
        hold_ids = {t.task_id for t in holdout_tasks}
        assert dev_ids.isdisjoint(hold_ids)
        assert {t.split for t in dev_tasks} == {"dev"}
        assert {t.split for t in holdout_tasks} == {"holdout"}
        for seed in trial_seeds:
            for fn in (run_condition_c0, run_condition_c1, run_condition_c2, run_condition_c3):
                res = fn(family=family, dev_tasks=dev_tasks, holdout_tasks=holdout_tasks, seed=seed, log=log)
                # budget assertion
                assert res["total_evals_used"] == TOTAL_EVAL_BUDGET, res
                assert res["holdout_evals_used"] == HOLDOUT_EVAL_BUDGET, res
                assert res["dev_evals_used"] == DEV_EVAL_BUDGET_TOTAL, res
                results.append(res)

    (out_dir / "raw_results.json").write_text(json.dumps(results, indent=2, sort_keys=True) + "\n")
    verified, errors = log.verify()
    (out_dir / "log_verification.json").write_text(json.dumps({"verified": verified, "errors": errors}, indent=2) + "\n")
    if not verified:
        raise RuntimeError(f"append-only log verification failed: {errors}")

    from .bundle import write_bundle_artifacts
    artifacts = write_bundle_artifacts(out_dir, results=results, manifest=manifest)
    return {"manifest": manifest, "results": results, "log_verified": verified, "artifacts": artifacts}
