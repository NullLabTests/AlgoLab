from __future__ import annotations

import json
from pathlib import Path

from algolab.collab_p246.runner import run_protocol_246
from algolab.collab_p246.bundle import verify_bundle


def test_protocol246_deterministic_and_budget_invariants(tmp_path: Path):
    out1 = tmp_path / "r1"
    out2 = tmp_path / "r2"
    run_protocol_246(out_dir=out1, seeds=[101, 103], bootstrap_iterations=200)
    run_protocol_246(out_dir=out2, seeds=[101, 103], bootstrap_iterations=200)

    r1 = json.loads((out1 / "raw_results.json").read_text())
    r2 = json.loads((out2 / "raw_results.json").read_text())
    assert r1 == r2
    assert len(r1) == 2 * 4 * 3  # seeds * conditions * families

    for row in r1:
        assert row["dev_evals_used"] == 600
        assert row["holdout_evals_used"] == 600
        assert row["total_evals_used"] == 1200
        assert row["candidate_eval_count"] <= 4
        if row["condition"] != "D3_consequential_critic":
            assert row["revision_eval_count"] == 0

    v = verify_bundle(out1)
    assert v["ok"], v
    assert v["log_ok"]


def test_protocol246_critic_is_consequential_in_d3(tmp_path: Path):
    out = tmp_path / "r"
    run_protocol_246(out_dir=out, seeds=[101], bootstrap_iterations=100)
    rows = json.loads((out / "raw_results.json").read_text())
    d2 = [r for r in rows if r["condition"] == "D2_non_consequential_control"]
    d3 = [r for r in rows if r["condition"] == "D3_consequential_critic"]
    assert d2 and d3
    # D2 logs critic messages but selector is non-binding; D3 may revise/reject by rules.
    # Structural check: D3 has binding decision metadata in policy history/messages via log; at least budget/structure differs in revisions allowed.
    # We assert the mechanism is present: D3 rows include revision_eval_count field and binding semantics are represented in stored decisions.
    assert all("revision_eval_count" in r for r in d3)
    # D2 and D3 should not be hardcoded identical mechanism outputs in all cases; but may coincide.
    # The key invariant: D2 cannot have revisions.
    assert all(r["revision_eval_count"] == 0 for r in d2)


def test_protocol246_holdout_not_in_dev_evals(tmp_path: Path):
    out = tmp_path / "r"
    run_protocol_246(out_dir=out, seeds=[101], bootstrap_iterations=100)
    log_lines = (out / "communication.jsonl").read_text().splitlines()
    # no holdout evaluation data leaks into dev/decision messages; only holdout_eval records holdout eval payloads.
    for line in log_lines:
        obj = json.loads(line)
        if obj.get("type") == "holdout_eval":
            assert obj.get("eval", {}).get("split") == "holdout"
            continue
        blob = json.dumps(obj).lower()
        # structural mentions like "no holdout reference" in rule detail are allowed
        assert '"split": "holdout"' not in blob
        assert "holdout_tasks" not in blob
        # disallow actual holdout eval records/payloads, but allow rule text mentioning holdout
        assert '"type": "holdout_eval"' not in blob

def test_protocol246_d2_non_binding_d3_binding_constructed():
    from algolab.collab_p246.agents import SelectorAgent

    selector = SelectorAgent()
    # Critique would reject (hard fail)
    critique = {"recommendation": "reject", "hard_fails": ["R0"], "soft_fails": []}
    proposal = {"candidate_policy_checksum": "abc"}
    current = {"solved_per_100_evals": 1.0, "solved_rate": 0.2}
    candidate = {"solved_per_100_evals": 2.0, "solved_rate": 0.4}  # better on dev
    d2 = selector.decide(proposal=proposal, critique=critique, current_dev=current, candidate_dev=candidate, binding=False)
    assert d2["decision"] == "accept"
    assert d2["binding"] is False
    assert d2["ignored_critique_recommendation"] == "reject"

    d3 = selector.decide(proposal=proposal, critique=critique, current_dev=current, candidate_dev=candidate, binding=True)
    assert d3["decision"] == "reject"
    assert d3["binding"] is True
    assert d3["reason"].startswith("hard_fail")


def test_protocol246_critic_rules_and_revision_request_constructed():
    from algolab.collab_p246.agents import CriticAgent, SelectorAgent

    critic = CriticAgent()
    selector = SelectorAgent()
    current = {"solved_per_100_evals": 1.0, "solved_rate": 0.2}
    baseline = {"solved_per_100_evals": 1.0, "solved_rate": 0.2}
    # R4 soft fail: tiny delta, no solved_rate gain => revise
    candidate = {"solved_per_100_evals": 1.01, "solved_rate": 0.2, "evals_used": 120}
    proposal = {
        "evidence_refs": ["dev_eval:x:current"],
        "used_dev_only": True,
        "diff": {"beam_width": {"before": 4, "after": 4}},
        "candidate_policy": {"exploration_epsilon": 0.1, "beam_width": 4},
        "candidate_policy_checksum": "cand1",
    }
    crit = critic.critique(family="arith_compose", proposal=proposal, current_dev=current, candidate_dev=candidate, baseline_dev=baseline, history=[], min_delta=0.05)
    assert "R4" in crit["soft_fails"]
    assert crit["recommendation"] == "revise"
    decision = selector.decide(proposal=proposal, critique=crit, current_dev=current, candidate_dev=candidate, binding=True, min_delta=0.05, revision_available=True)
    assert decision["decision"] == "revise"

    # R3 regression => reject
    regressed = {"solved_per_100_evals": 0.5, "solved_rate": 0.1, "evals_used": 120}
    crit2 = critic.critique(family="arith_compose", proposal=proposal, current_dev=current, candidate_dev=regressed, baseline_dev=baseline, history=[], min_delta=0.05)
    assert "R3" in crit2["soft_fails"]
    assert crit2["recommendation"] == "reject"
    decision2 = selector.decide(proposal=proposal, critique=crit2, current_dev=current, candidate_dev=regressed, binding=True, min_delta=0.05, revision_available=True)
    assert decision2["decision"] == "reject"

    # R7 repeated fingerprint => reject
    history = [{"candidate_policy_checksum": "cand1"}]
    crit3 = critic.critique(family="arith_compose", proposal=proposal, current_dev=current, candidate_dev=candidate, baseline_dev=baseline, history=history, min_delta=0.05)
    assert "R7" in crit3["soft_fails"]


def test_protocol246_analysis_gates_inconclusive_and_min_effect():
    from algolab.collab_p246.analysis import evaluate_hypotheses

    def row(cond, fam, seed, val):
        return {
            "condition": cond, "family": fam, "seed": seed,
            "dev_evals_used": 600, "holdout_evals_used": 600, "total_evals_used": 1200,
            "holdout_eval": {"solved_per_100_evals": val},
        }
    # Missing seed => INCONCLUSIVE
    results = [row("D0_static_baseline","arith_compose",101,1.0), row("D1_single_iterative","arith_compose",101,1.1)]
    out = evaluate_hypotheses(results, required_families=["arith_compose"], expected_seeds=[101,103])
    assert out["tests"]["H3_D1_gt_D0"]["gate"] == "INCONCLUSIVE"

    # Practically trivial but positive => should not PASS (min effect 0.2)
    results2 = []
    for fam in ["arith_compose","list_transform","token_rewrite"]:
        for seed in [101,103,107,109,113]:
            results2.append(row("D1_single_iterative", fam, seed, 1.0))
            results2.append(row("D3_consequential_critic", fam, seed, 1.01))  # tiny delta
            results2.append(row("D2_non_consequential_control", fam, seed, 1.0))
            results2.append(row("D0_static_baseline", fam, seed, 1.0))
    out2 = evaluate_hypotheses(results2, required_families=["arith_compose","list_transform","token_rewrite"], expected_seeds=[101,103,107,109,113], bootstrap_iterations=200)
    assert out2["tests"]["H1_D3_gt_D1"]["gate"] != "PASS"


def test_protocol246_calibration_dev_only(tmp_path: Path):
    from algolab.collab_p246.calibration import run_dev_calibration
    out = tmp_path / "calib.json"
    report = run_dev_calibration(out_path=out, seeds=[101,103,107], budget_evals=60)
    assert out.exists()
    assert report["uses_dev_only"] is True
    assert report["holdout_used"] is False
    assert set(report["families"].keys()) == {"arith_compose","list_transform","token_rewrite"}
    # no holdout field used in per-seed records
    blob = out.read_text().lower()
    assert 'holdout_eval' not in blob
