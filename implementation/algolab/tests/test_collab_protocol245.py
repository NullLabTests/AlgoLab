"""Protocol 245 acceptance tests (deterministic, CPU-only)."""

from __future__ import annotations

import json
from pathlib import Path

from algolab.collab.agents import CriticAgent, ProposerAgent, SelectorAgent
from algolab.collab.analysis import evaluate_hypotheses, summarize
from algolab.collab.evaluator import evaluate_strategy
from algolab.collab.log import AppendOnlyLog
from algolab.collab.runner import (
    DEV_EVAL_BUDGET_TOTAL,
    HOLDOUT_EVAL_BUDGET,
    TOTAL_EVAL_BUDGET,
    run_protocol_245,
)
from algolab.collab.strategy import default_baseline_policy
from algolab.collab.tasks import FAMILIES, generate_suite


def test_three_families_have_disjoint_dev_holdout():
    suite = generate_suite()
    assert tuple(suite.keys()) == FAMILIES
    for fam in FAMILIES:
        dev = suite[fam]["dev"]
        hold = suite[fam]["holdout"]
        assert len(dev) == 24
        assert len(hold) == 24
        dev_ids = {t.task_id for t in dev}
        hold_ids = {t.task_id for t in hold}
        assert dev_ids.isdisjoint(hold_ids)
        dev_seeds = {t.seed for t in dev}
        hold_seeds = {t.seed for t in hold}
        assert dev_seeds.isdisjoint(hold_seeds)
        assert {t.split for t in dev} == {"dev"}
        assert {t.split for t in hold} == {"holdout"}


def test_deterministic_task_generation():
    a = generate_suite()
    b = generate_suite()
    for fam in FAMILIES:
        for split in ("dev", "holdout"):
            assert [t.to_dict() for t in a[fam][split]] == [t.to_dict() for t in b[fam][split]]


def test_evaluator_budget_enforced():
    suite = generate_suite()
    fam = "arith"
    tasks = suite[fam]["dev"]
    policy = default_baseline_policy()
    res = evaluate_strategy(policy=policy, tasks=tasks, budget_evals=50, seed=1, split="dev")
    assert res.evals_used <= 50
    assert res.budget_evals == 50
    assert res.tasks_total == 24


def test_evaluator_deterministic():
    suite = generate_suite()
    tasks = suite["list"]["dev"]
    policy = default_baseline_policy()
    a = evaluate_strategy(policy=policy, tasks=tasks, budget_evals=120, seed=99, split="dev")
    b = evaluate_strategy(policy=policy, tasks=tasks, budget_evals=120, seed=99, split="dev")
    assert a == b


def test_holdout_isolation_agents_do_not_receive_holdout():
    # structural: proposer.propose/critic.critique/selector.decide signatures take no holdout
    import inspect
    src = Path(inspect.getsourcefile(ProposerAgent)).read_text()
    assert "holdout" not in src.lower().split("def propose")[1].split("def ")[0].lower()
    # also ensure runner never passes holdout tasks to agents
    runner_src = Path(inspect.getsourcefile(__import__('algolab.collab.runner', fromlist=['run_protocol_245']).run_protocol_245)).read_text()
    # holdout_tasks only used in evaluate_strategy calls and never passed to proposer/critic/selector
    assert "holdout_tasks_summary" not in runner_src
    assert "propose(" in runner_src
    # ensure no agent call contains holdout_tasks
    for line in runner_src.splitlines():
        if "propose(" in line or "critique(" in line or "decide(" in line:
            assert "holdout" not in line.lower()


def test_append_only_log_detects_tamper(tmp_path: Path):
    log = AppendOnlyLog(tmp_path / "log.jsonl")
    log.append({"type": "a", "x": 1})
    log.append({"type": "b", "x": 2})
    ok, errs = log.verify()
    assert ok, errs
    # tamper
    entries = log.read_all()
    entries[0]["record"]["x"] = 999
    ok2, errs2 = AppendOnlyLog.verify_entries(entries)
    assert not ok2
    assert errs2


def test_decision_replay_reconstructs_final_policy(tmp_path: Path):
    # run tiny dry-run and reconstruct final policy from accepted decisions
    out = tmp_path / "dry"
    res = run_protocol_245(out_dir=out, trial_seeds=[101], rounds=4)
    results = res["results"]
    log_entries = AppendOnlyLog(out / "communication.jsonl").read_all()
    # for C3/arithmetic/seed101 reconstruct
    target = [r for r in results if r["condition"] == "C3_multi_iterative" and r["family"] == "arith" and r["seed"] == 101][0]
    # replay accepted policy ids from log
    accepted_policy = None
    for e in log_entries:
        rec = e["record"]
        if (rec.get("type") == "policy_accepted" and rec.get("condition") == "C3_multi_iterative"
                and rec.get("family") == "arith" and rec.get("seed") == 101):
            accepted_policy = rec["policy_id"]
    final_policy_id = target["final_policy"]["policy_id"]
    # final policy is either last accepted or baseline
    if accepted_policy is not None:
        assert accepted_policy == final_policy_id
    else:
        assert final_policy_id == "pol_baseline_v1"


def test_run_protocol_245_dry_run_budgets_and_determinism(tmp_path: Path):
    out1 = tmp_path / "r1"
    out2 = tmp_path / "r2"
    res1 = run_protocol_245(out_dir=out1, trial_seeds=[101], rounds=4)
    res2 = run_protocol_245(out_dir=out2, trial_seeds=[101], rounds=4)
    r1 = json.loads((out1 / "raw_results.json").read_text())
    r2 = json.loads((out2 / "raw_results.json").read_text())
    assert r1 == r2
    # budgets
    assert len(r1) == 4 * 3 * 1  # 4 conditions * 3 families * 1 seed
    for row in r1:
        assert row["total_evals_used"] == TOTAL_EVAL_BUDGET
        assert row["dev_evals_used"] == DEV_EVAL_BUDGET_TOTAL
        assert row["holdout_evals_used"] == HOLDOUT_EVAL_BUDGET
    # checksums/manifests identical except timestamp
    m1 = json.loads((out1 / "manifest.json").read_text())
    m2 = json.loads((out2 / "manifest.json").read_text())
    m1.pop("created_at_utc", None)
    m2.pop("created_at_utc", None)
    assert m1 == m2
    # log verifies
    assert json.loads((out1 / "log_verification.json").read_text())["verified"] is True


def test_analysis_schema(tmp_path: Path):
    out = tmp_path / "r"
    res = run_protocol_245(out_dir=out, trial_seeds=[101, 103], rounds=4)
    summary = summarize(res["results"])
    assert "C0_conventional_static::arith" in summary
    hyp = evaluate_hypotheses(res["results"], bootstrap_iterations=200, seed=1)
    assert set(hyp["tests"].keys()) == {"H1", "H2", "H3"}
    for h in hyp["tests"].values():
        assert h["gate"] in ("PASS", "FAIL")
        assert set(h["per_family"].keys()) == set(FAMILIES)
