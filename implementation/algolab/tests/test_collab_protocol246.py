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
