from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from algolab.adaptive_skills import (
    CONDITIONS,
    PROPOSED,
    REJECTED,
    RETIRED,
    VALIDATED,
    InvalidTransitionError,
    LeakageError,
    RetrievalPolicy,
    SkillSchemaError,
    SkillStore,
    compose_skills,
    retrieve_skills,
    run_adaptive_skills_evaluation,
    validate_evidence_bundle,
    validate_positive_on_tasks,
    validation_tasks,
)
from algolab.adaptive_skills.evaluation import SKILL_NAMES, TRUSTED_CONDITIONS
from algolab.collab_p246.tasks import FAMILIES, generate_suite

TS = "2026-12-19T00:00:00+00:00"


@pytest.fixture(scope="module")
def bundle(tmp_path_factory: pytest.TempPathFactory) -> dict:
    out = tmp_path_factory.mktemp("aks_eval") / "bundle"
    result = run_adaptive_skills_evaluation(
        out,
        trial_seeds=[101, 103],
        bootstrap_iterations=150,
        timestamp=TS,
    )
    return {"out": out, "result": result}


def test_end_to_end_artifacts_provenance_and_audit(bundle: dict):
    out: Path = bundle["out"]
    result = bundle["result"]
    manifest = json.loads((out / "manifest.json").read_text())
    analysis = json.loads((out / "analysis.json").read_text())
    raw = json.loads((out / "raw_results.json").read_text())
    provenance = json.loads((out / "provenance_events.json").read_text())
    skills = json.loads((out / "skills.json").read_text())

    assert manifest["pipeline_id"] == "adaptive-skills-v1"
    assert manifest["budget_per_task"] == 20
    assert manifest["trial_seeds"] == [101, 103]
    assert manifest["families"] == list(FAMILIES)
    assert len(manifest["holdout_task_ids"]) == 3
    frozen = generate_suite()
    for fam in FAMILIES:
        assert manifest["holdout_task_ids"][fam] == [
            t.task_id for t in frozen[fam]["holdout"]
        ]
        assert len(manifest["holdout_task_ids"][fam]) == 24
    # Validation and composition-validation splits are disjoint from dev/holdout.
    assert manifest["validation_split"]["seed_offset"] == 5000
    assert manifest["composition_validation_split"]["seed_offset"] == 6000
    assert manifest["validation_split"]["seed_offset"] not in (0, 1000)
    assert manifest["composition_validation_split"]["seed_offset"] not in (0, 1000)

    assert len(raw) == len(CONDITIONS) * len(FAMILIES) * 2
    assert result["n_rows"] == len(raw)

    # Trusted arms use only VALIDATED skills; baseline uses none; all-proposed is untrusted.
    for row in raw:
        assert row["budget_per_task"] == 20
        assert row["evals_used"] <= row["max_evals"]
        assert row["budget_respected"] is True
        assert row["tasks_total"] == 24
        assert 0.0 <= row["completion"] <= 1.0
        assert 0.0 <= row["quality"] <= 1.0
        assert row["attempts"] == row["evals_used"]
        if row["condition"] == "BASELINE":
            assert row["used_skills"] == []
            assert row["trusted"] is True
        elif row["condition"] in TRUSTED_CONDITIONS:
            assert row["trusted"] is True
            for used in row["used_skills"]:
                assert used["status"] == VALIDATED
                assert used["trusted"] is True
                stored = SkillStore(out / "skill_store").get(
                    used["skill_id"], used["version"]
                )
                assert stored.status == VALIDATED
                assert stored.revision_checksum_value == used["revision_checksum"]
        else:
            assert row["condition"] == "ABLATION_ALL_PROPOSED"
            assert row["trusted"] is False
            assert all(s["trusted"] is False for s in row["used_skills"])
            assert all(s["status"] in (VALIDATED, PROPOSED) for s in row["used_skills"])
    # The diagnostic all-proposed arm does surface unvalidated proposed skills.
    all_proposed_rows = [r for r in raw if r["condition"] == "ABLATION_ALL_PROPOSED"]
    assert any(
        any(s["status"] == PROPOSED for s in r["used_skills"])
        for r in all_proposed_rows
    )

    # Provenance stages are distinct and holdout only appears in evaluation/deployment.
    stages = {entry["stage"] for entry in provenance["provenance"]}
    assert {
        "generation",
        "validation",
        "retrieval",
        "composition",
        "deployment",
        "evaluation",
    } <= stages
    for entry in provenance["provenance"]:
        if entry["stage"] in ("generation", "validation", "retrieval", "composition"):
            assert "holdout" not in json.dumps(entry).lower()
        if entry["stage"] in ("deployment", "evaluation"):
            assert entry["evaluation_split"] == "holdout"
            assert "used_skills" in entry
            assert "retrieval" in entry or entry["stage"] == "evaluation"
    # Retrieved/used/influencing skills are recorded per condition/family.
    deployment_events = [
        e for e in provenance["provenance"] if e["stage"] == "deployment"
    ]
    assert len(deployment_events) == len(CONDITIONS) * len(FAMILIES)
    for ev in deployment_events:
        assert ev["condition"] in CONDITIONS
        if ev["condition"] in TRUSTED_CONDITIONS and ev["condition"] != "BASELINE":
            assert all(s["status"] == VALIDATED for s in ev["used_skills"])
        if ev["condition"] != "BASELINE":
            assert ev["retrieval"] is not None
            assert "considered" in ev["retrieval"]
            assert "selected" in ev["retrieval"]
            assert "rejected" in ev["retrieval"]

    audit_result = validate_evidence_bundle(out)
    assert audit_result["ok"], audit_result["errors"]
    assert audit_result["checks"]["pre_evaluation_holdout_leaks"] == []
    assert audit_result["checks"]["trusted_skill_violations"] == []
    assert audit_result["checks"]["budget_violations"] == []
    assert skills["store_verification"]["ok"] is True

    # Analysis explicitly reports required measures and limitations.
    for key in (
        "comparisons",
        "validation_rate",
        "negative_knowledge",
        "inappropriate_skill_degradation",
        "ablation_design",
        "limitations",
        "budget_accounting",
        "seed_variance_note",
    ):
        assert key in analysis
    assert "not a population claim" in analysis["seed_variance_note"].lower()
    assert analysis["budget_accounting"]["budget_per_task"] == 20
    assert analysis["budget_accounting"]["skill_ops_note"]
    assert set(analysis["comparisons"]) >= {
        "ADAPTIVE_vs_BASELINE",
        "ABLATION_SUCCESS_ONLY_vs_BASELINE",
        "ABLATION_FAILURE_ONLY_vs_BASELINE",
        "ABLATION_BOTH_NO_COMPOSITION_vs_BASELINE",
        "ABLATION_ALL_PROPOSED_vs_BASELINE",
    }


def test_adaptive_outperforms_baseline_and_ablations_are_measured(bundle: dict):
    result = bundle["result"]
    summary = result["summary"]["summary"]
    baseline = summary["BASELINE::ALL"]
    adaptive = summary["ADAPTIVE::ALL"]
    success_only = summary["ABLATION_SUCCESS_ONLY::ALL"]
    failure_only = summary["ABLATION_FAILURE_ONLY::ALL"]
    no_comp = summary["ABLATION_BOTH_NO_COMPOSITION::ALL"]
    all_proposed = summary["ABLATION_ALL_PROPOSED::ALL"]

    assert adaptive["mean_tasks_solved"] > baseline["mean_tasks_solved"]
    assert adaptive["mean_solved_per_100_evals"] > baseline["mean_solved_per_100_evals"]
    assert adaptive["mean_evals_used"] <= baseline["mean_evals_used"]
    # Guided strategies solve arith tasks much more often on held-out tasks.
    assert (
        summary["ADAPTIVE::arith_compose"]["mean_tasks_solved"]
        > summary["BASELINE::arith_compose"]["mean_tasks_solved"]
    )

    # Success-only and both-no-composition carry the positive performance gain;
    # failure-only does not improve and shows prevention counter with lower solves.
    assert success_only["mean_tasks_solved"] >= baseline["mean_tasks_solved"]
    assert no_comp["mean_tasks_solved"] >= baseline["mean_tasks_solved"]
    assert failure_only["mean_tasks_solved"] <= baseline["mean_tasks_solved"]
    assert failure_only["mean_prevented_attempts"] > 0

    # All-proposed is untrusted and degrades relative to validated adaptive plan.
    assert all_proposed["trusted"] is False
    assert all_proposed["mean_tasks_solved"] < adaptive["mean_tasks_solved"]

    comparison = result["analysis"]["comparisons"]["ADAPTIVE_vs_BASELINE"]
    assert comparison["trusted"] is True
    overall = comparison["overall"]
    assert overall["status"] == "descriptive_paired_tasks"
    assert overall["n_tasks"] == 72
    assert overall["candidate_solved"] > overall["baseline_solved"]
    assert overall["delta_sum_tasks"] > 0
    assert overall["bootstrap_ci_low"] <= overall["bootstrap_ci_high"]
    assert overall["baseline_evals"] >= overall["candidate_evals"]
    assert "regression_count" in overall

    untrusted = result["analysis"]["comparisons"]["ABLATION_ALL_PROPOSED_vs_BASELINE"]
    assert untrusted["trusted"] is False
    assert untrusted["overall"]["status"] != "descriptive_paired_tasks"

    # Negative knowledge investigation and inappropriate degradation evidence.
    neg = result["analysis"]["negative_knowledge"]
    assert neg["baseline_prevented_attempts"] == 0.0
    assert neg["failure_only_prevented_attempts"] > 0.0
    reuse_guard = next(
        g for g in neg["guards"] if g["forbidden_technique"] == "reuse_previous_program"
    )
    assert reuse_guard["status"] == REJECTED
    assert reuse_guard["prevented_attempts_in_validation"] == 0
    assert any(
        g["forbidden_technique"] == "naive_enumeration" and g["status"] == VALIDATED
        for g in neg["guards"]
    )
    degrad = result["analysis"]["inappropriate_skill_degradation"]
    rejected = {r["skill_id"]: r for r in degrad["rejected_skills"]}
    bad_positive = rejected[SKILL_NAMES["rejected_positive"]]
    assert bad_positive["status"] == REJECTED
    assert bad_positive["solved_delta"] < 0
    assert "no_regression" in bad_positive["rejected_by_tests"]
    assert degrad["untrusted_all_proposed_vs_adaptive"]["trusted"] is False
    assert degrad["untrusted_all_proposed_vs_adaptive"]["mean_tasks_solved_delta"] < 0


def test_skill_lifecycle_statuses_and_rejected_skills_isolated(bundle: dict):
    out: Path = bundle["out"]
    store = SkillStore(out / "skill_store")
    skills_payload = json.loads((out / "skills.json").read_text())
    skills = skills_payload["skills"]
    by_id = {s["skill_id"]: s for s in skills}

    assert by_id[SKILL_NAMES["arith_positive"]]["status"] == VALIDATED
    assert by_id[SKILL_NAMES["list_positive"]]["status"] == VALIDATED
    assert by_id[SKILL_NAMES["token_positive"]]["status"] == VALIDATED
    assert by_id[SKILL_NAMES["arith_negative"]]["status"] == VALIDATED
    # Reuse guard reproduces failure but has no measured engine prevention, so
    # it is rejected rather than trusted as a prevention mechanism.
    assert by_id[SKILL_NAMES["reuse_negative"]]["status"] == REJECTED
    assert by_id[SKILL_NAMES["rejected_positive"]]["status"] == REJECTED
    assert by_id[SKILL_NAMES["rejected_negative"]]["status"] == REJECTED
    assert by_id[SKILL_NAMES["confounded_proposed"]]["status"] == PROPOSED
    assert by_id[SKILL_NAMES["confounded_proposed_list"]]["status"] == PROPOSED
    # Confounded proposals retain explicit limitation and stay unvalidated.
    for sid in (
        SKILL_NAMES["confounded_proposed"],
        SKILL_NAMES["confounded_proposed_list"],
    ):
        content = by_id[sid]
        assert content["generation"]["confounded"] is True
        assert any("Attribution confounded" in text for text in content["limitations"])
        assert content["validation_history"] == []
    # Rejected skills have independent validation evidence, not silent deletion.
    for sid in (SKILL_NAMES["rejected_positive"], SKILL_NAMES["rejected_negative"]):
        val = by_id[sid]["validation_history"]
        assert len(val) == 1 and val[0]["status"] == REJECTED
        assert val[0]["independent"] is True
        assert val[0]["evidence_refs"]
        assert any(not t["passed"] for t in val[0]["tests"])
    reuse_val = by_id[SKILL_NAMES["reuse_negative"]]["validation_history"]
    assert len(reuse_val) == 1 and reuse_val[0]["status"] == REJECTED
    failed_reuse_tests = {t["name"] for t in reuse_val[0]["tests"] if not t["passed"]}
    assert "prevention_available" in failed_reuse_tests
    assert reuse_val[0]["metrics"]["prevented_attempts"] == 0
    assert reuse_val[0]["metrics"]["prevention_measured"] is False
    arith_neg_val = by_id[SKILL_NAMES["arith_negative"]]["validation_history"][0]
    assert arith_neg_val["status"] == VALIDATED
    assert arith_neg_val["metrics"]["prevention_measured"] is True
    assert arith_neg_val["metrics"]["prevented_attempts"] == 24
    # Composed skills were independently validated after composition.
    composed = [s for s in skills if s.get("skill_kind") == "composed"]
    assert len(composed) == 3
    assert all(s["status"] == VALIDATED for s in composed)
    for s in composed:
        assert s["composition"]["components"]
        assert s["composition"]["merge_decisions"]
        assert s["validation_history"][0]["status"] == VALIDATED
    # Validation rate records all statuses.
    vr = bundle["result"]["validation_rate"]
    assert vr["validated"] == 7
    assert vr["rejected"] == 3
    assert vr["proposed"] == 2
    assert vr["latest_skills"] == 12
    assert 0.0 < vr["validated_fraction_of_latest"] < 1.0

    # Trusted retrieval never selects rejected/proposed skills.
    result = retrieve_skills(
        store,
        {
            "task_family": "token_rewrite",
            "algorithm_class": "program_synthesis",
            "tags": [],
            "features": {"examples_count": 5},
        },
        policy=RetrievalPolicy(max_selected=5),
        record_provenance=False,
        timestamp=TS,
    )
    selected_ids = {s["skill_id"] for s in result.selected}
    assert SKILL_NAMES["rejected_positive"] not in selected_ids
    assert SKILL_NAMES["confounded_proposed"] not in selected_ids
    rejected_reasons = {r["skill_id"]: r["reason"] for r in result.rejected}
    assert (
        rejected_reasons[SKILL_NAMES["rejected_positive"]]
        == "status_not_allowed:REJECTED"
    )
    assert (
        rejected_reasons[SKILL_NAMES["confounded_proposed"]]
        == "status_not_allowed:PROPOSED"
    )

    # Composed skill retrieval has provenance and warnings; no automatic application.
    arith_result = retrieve_skills(
        store,
        {
            "task_family": "arith_compose",
            "algorithm_class": "program_synthesis",
            "tags": [],
            "features": {"examples_count": 5},
        },
        policy=RetrievalPolicy(),
        record_provenance=False,
        timestamp=TS,
    )
    assert arith_result.selected
    assert all(s["status"] == VALIDATED for s in arith_result.selected)
    assert (
        arith_result.warnings
    )  # negative knowledge recommendations surface as warnings


def test_validation_refuses_holdout_and_harmful_skill_is_rejected(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    draft = {
        "schema_version": "adaptive-skill/1.0",
        "skill_id": "skill-harmful-unit",
        "version": 1,
        "name": "harmful-unit",
        "description": "Deliberately harmful ordering for adversarial validation.",
        "created_at": TS,
        "source_experiment_ids": ["EXP-ADV"],
        "source_protocol_ids": ["protocol-adv"],
        "generation": {
            "generator": "adv-gen/1.0",
            "generated_at": TS,
            "generation_evidence_refs": ["adv:gen:1"],
        },
        "observed_outcomes": [{"tasks_solved": 0}],
        "inferred_explanations": ["Claimed benefit unproven."],
        "preconditions": [],
        "applicability": {
            "task_families": ["token_rewrite"],
            "algorithm_classes": ["program_synthesis"],
            "tags": [],
            "features": {},
        },
        "instructions": ["Try wrong programs first."],
        "implementation": {
            "kind": "feature_priority",
            "family": "token_rewrite",
            "weights": {"step1=strip_digits": 1.0},
        },
        "expected_benefits": ["None."],
        "limitations": ["Adversarial candidate."],
        "failure_conditions": [],
        "dependencies": [],
        "evidence_refs": ["adv:gen:1"],
        "skill_kind": "technique",
        "negative_knowledge": None,
        "composition": None,
        "change_summary": "adversarial harmful candidate",
    }
    store.create_version(draft, timestamp=TS)
    holdout = generate_suite()["token_rewrite"]["holdout"]
    with pytest.raises(LeakageError):
        validate_positive_on_tasks(
            store,
            "skill-harmful-unit",
            None,
            family="token_rewrite",
            tasks=holdout,
            validator="validator.audit/1.0",
            budget_per_task=20,
            validation_label="holdout",
            timestamp=TS,
        )
    # Even mislabeled non-holdout label with holdout tasks is refused.
    with pytest.raises(LeakageError):
        validate_positive_on_tasks(
            store,
            "skill-harmful-unit",
            None,
            family="token_rewrite",
            tasks=holdout,
            validator="validator.audit/1.0",
            budget_per_task=20,
            validation_label="validation",
            timestamp=TS,
        )
    assert store.get("skill-harmful-unit").status == PROPOSED

    fresh = validation_tasks("token_rewrite", offset=5000, count=24)
    updated, record = validate_positive_on_tasks(
        store,
        "skill-harmful-unit",
        None,
        family="token_rewrite",
        tasks=fresh,
        validator="validator.audit/1.0",
        budget_per_task=20,
        validation_label="validation",
        timestamp=TS,
    )
    assert updated.status == REJECTED
    assert record["metrics"]["solved_delta"] < 0
    assert any(
        t["name"] == "no_regression" and not t["passed"] for t in record["tests"]
    )
    # Rejected skill cannot be composed into a trusted plan.
    with pytest.raises(SkillSchemaError):
        compose_skills(
            store,
            [{"skill_id": "skill-harmful-unit", "version": 1}],
            name="invalid-compose",
            description="must fail",
            timestamp=TS,
        )
    # Terminal rejection cannot later transition to validated/retired.
    with pytest.raises(InvalidTransitionError):
        store.transition(
            "skill-harmful-unit",
            1,
            RETIRED,
            reason="retire rejected",
            evidence_refs=["x"],
            timestamp=TS,
        )


def test_evaluation_reproducible_with_fixed_timestamp(tmp_path: Path):
    ts = "2026-12-19T01:02:03+00:00"
    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    run_adaptive_skills_evaluation(
        out_a, trial_seeds=[101], bootstrap_iterations=50, timestamp=ts
    )
    run_adaptive_skills_evaluation(
        out_b, trial_seeds=[101], bootstrap_iterations=50, timestamp=ts
    )
    checksums_a = (out_a / "checksums.sha256").read_text()
    checksums_b = (out_b / "checksums.sha256").read_text()
    assert checksums_a == checksums_b
    assert validate_evidence_bundle(out_a)["ok"]
    assert validate_evidence_bundle(out_b)["ok"]


def _rechecksum_bundle(out_dir: Path) -> None:
    import hashlib

    lines: list[str] = []
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(out_dir).as_posix()
        if rel == "checksums.sha256":
            continue
        lines.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {rel}")
    (out_dir / "checksums.sha256").write_text("\n".join(lines) + "\n")
    # Re-run examples export not needed; examples family includes provenance
    # excerpts only and does not affect audit-checked JSON artifacts.


def test_audit_detects_tampering_and_missing_artifacts(bundle: dict, tmp_path: Path):
    copy_dir = tmp_path / "bundle_copy"
    shutil.copytree(bundle["out"], copy_dir)
    assert validate_evidence_bundle(copy_dir)["ok"]
    # Mutate a result row: checksum must fail.
    raw_path = copy_dir / "raw_results.json"
    raw = json.loads(raw_path.read_text())
    raw[0]["tasks_solved"] = 999
    raw_path.write_text(json.dumps(raw, indent=2, sort_keys=True) + "\n")
    tampered = validate_evidence_bundle(copy_dir)
    assert tampered["ok"] is False
    assert any("checksum mismatch" in e for e in tampered["errors"])
    # Missing artifact also fails closed.
    copy2 = tmp_path / "bundle_missing"
    shutil.copytree(bundle["out"], copy2)
    (copy2 / "analysis.json").unlink()
    missing = validate_evidence_bundle(copy2)
    assert missing["ok"] is False
    assert any("missing artifact" in e for e in missing["errors"])

    # Re-checksummed tampered analysis must still fail derived-artifact checks.
    copy3 = tmp_path / "bundle_analysis_tamper"
    shutil.copytree(bundle["out"], copy3)
    analysis_path = copy3 / "analysis.json"
    analysis = json.loads(analysis_path.read_text())
    analysis["comparisons"]["ADAPTIVE_vs_BASELINE"]["overall"]["candidate_solved"] = 999
    analysis_path.write_text(json.dumps(analysis, indent=2, sort_keys=True) + "\n")
    _rechecksum_bundle(copy3)
    audit3 = validate_evidence_bundle(copy3)
    assert audit3["ok"] is False
    assert any(
        "candidate_solved" in e for e in audit3["checks"]["derived_artifact_errors"]
    )

    # Re-checksummed duplicate/missing raw rows must fail uniqueness/completeness.
    copy4 = tmp_path / "bundle_row_tamper"
    shutil.copytree(bundle["out"], copy4)
    raw_path4 = copy4 / "raw_results.json"
    raw4 = json.loads(raw_path4.read_text())
    raw4[-1] = json.loads(json.dumps(raw4[0]))
    raw_path4.write_text(json.dumps(raw4, indent=2, sort_keys=True) + "\n")
    _rechecksum_bundle(copy4)
    audit4 = validate_evidence_bundle(copy4)
    assert audit4["ok"] is False
    assert any("duplicate" in e for e in audit4["errors"])
    assert any("missing rows" in e for e in audit4["errors"])

    # Audit is read-only: a missing skill_store is not created as a side effect.
    copy5 = tmp_path / "bundle_no_store"
    shutil.copytree(bundle["out"], copy5)
    shutil.rmtree(copy5 / "skill_store")
    audit5 = validate_evidence_bundle(copy5)
    assert audit5["ok"] is False
    assert not (copy5 / "skill_store").exists()

    # Invalid bootstrap iterations are rejected rather than indexing empty CIs.
    with pytest.raises(ValueError):
        run_adaptive_skills_evaluation(
            tmp_path / "bad_boot",
            trial_seeds=[101],
            bootstrap_iterations=0,
            timestamp=TS,
        )
