from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from algolab.adaptive_skills import (
    PROPOSED,
    REJECTED,
    RETIRED,
    VALIDATED,
    VALIDATING,
    CircularValidationError,
    CompositionLimitError,
    DependencyCycleError,
    ImmutableVersionError,
    InvalidTransitionError,
    LeakageError,
    RetrievalPolicy,
    SkillSchemaError,
    SkillStore,
    apply_validation,
    compose_skills,
    evaluate_condition,
    evaluate_plan_on_tasks,
    extract_skills,
    retrieve_skills,
    validate_composed_on_tasks,
    validate_negative_on_tasks,
    validate_positive_on_tasks,
    validate_revision_content,
    validation_tasks,
)
from algolab.adaptive_skills.composition import (
    MAX_COMPOSITION_DEPTH,
    MAX_COMPOSITION_NODES,
)
from algolab.adaptive_skills.engine import flatten_implementations
from algolab.collab_p246.tasks import generate_suite, generate_task

TS = "2026-12-19T00:00:00+00:00"


def make_draft(skill_id: str = "skill-unit-positive", **overrides):
    draft = {
        "schema_version": "adaptive-skill/1.0",
        "skill_id": skill_id,
        "version": 1,
        "name": "unit-positive",
        "description": "A unit-test skill.",
        "created_at": TS,
        "source_experiment_ids": ["EXP-UNIT-1"],
        "source_protocol_ids": ["protocol-unit"],
        "generation": {
            "generator": "unit-generator/1.0",
            "generated_at": TS,
            "generation_evidence_refs": ["gen:evidence:1"],
        },
        "observed_outcomes": [{"metric": 1.0, "n": 2}],
        "inferred_explanations": ["Observed improvement may be due to the technique."],
        "preconditions": [],
        "applicability": {
            "task_families": ["list_transform"],
            "algorithm_classes": ["program_synthesis"],
            "tags": [],
            "features": {},
        },
        "instructions": ["Try the tested ordering."],
        "implementation": {
            "kind": "feature_priority",
            "family": "list_transform",
            "weights": {"agg=sum": 1.0},
        },
        "expected_benefits": ["Fewer evaluations."],
        "limitations": ["Synthetic validation only."],
        "failure_conditions": [],
        "dependencies": [],
        "evidence_refs": ["gen:evidence:1"],
        "skill_kind": "technique",
        "negative_knowledge": None,
        "composition": None,
        "change_summary": "initial",
    }
    draft.update(overrides)
    return draft


def make_negative_draft(skill_id: str = "skill-unit-negative", **overrides):
    impl = {
        "kind": "negative_guard",
        "family": "arith_compose",
        "forbidden_technique": "naive_enumeration",
    }
    negative = {
        "conditions": [{"field": "task_family", "op": "eq", "value": "arith_compose"}],
        "observations": [{"observed_failure_rate": 0.9}],
        "evidence_refs": ["gen:negative:1"],
        "recommendation": "Avoid naive enumeration for arith_compose.",
    }
    draft = make_draft(
        skill_id=skill_id,
        name="unit-negative",
        applicability={
            "task_families": ["arith_compose"],
            "algorithm_classes": ["program_synthesis"],
            "tags": [],
            "features": {},
        },
        implementation=impl,
        instructions=["Do not rely on naive enumeration."],
        evidence_refs=["gen:negative:1"],
        skill_kind="negative_knowledge",
        negative_knowledge=negative,
        generation={
            "generator": "unit-generator/1.0",
            "generated_at": TS,
            "generation_evidence_refs": ["gen:negative:1"],
        },
    )
    draft.update(overrides)
    return draft


def validate_fake(
    store: SkillStore,
    skill_id: str,
    *,
    validator: str = "validator.unit/1.0",
    passed: bool = True,
    suffix: str = "a",
):
    tests = [{"name": "unit_check", "passed": passed}]
    return apply_validation(
        store,
        skill_id,
        None,
        validator=validator,
        tests=tests,
        evidence_refs=[f"validation:unit:{suffix}"],
        metrics={"tasks_total": 2, "solved_delta": 1, "evals_saved": 0}
        if passed
        else {"tasks_total": 2, "solved_delta": -1},
        validation_tasks=["t1", "t2"],
        notes="unit validation",
        timestamp=TS,
    )


def test_schema_validation_and_invalid_skill_rejection(tmp_path: Path):
    valid = make_draft()
    validate_revision_content(valid)
    store = SkillStore(tmp_path / "store")

    invalid_cases = []
    bad = make_draft()
    del bad["instructions"]
    invalid_cases.append(bad)
    bad = make_draft(skill_id="../escape")
    invalid_cases.append(bad)
    bad = make_draft()
    bad["implementation"] = {"kind": "exec_python", "code": "print(1)"}
    invalid_cases.append(bad)
    bad = make_draft()
    bad["preconditions"] = [{"field": "x", "op": "eval", "value": 1}]
    invalid_cases.append(bad)
    bad = make_draft()
    bad["dependencies"] = [{"skill_id": "skill-unit-positive", "version": None}]
    invalid_cases.append(bad)
    bad = make_draft()
    bad["skill_kind"] = "negative_knowledge"
    bad["negative_knowledge"] = None
    bad["implementation"] = {
        "kind": "negative_guard",
        "family": "list_transform",
        "forbidden_technique": "naive_enumeration",
    }
    invalid_cases.append(bad)
    bad = make_draft()
    bad["skill_kind"] = "composed"
    bad["composition"] = None
    invalid_cases.append(bad)
    bad = make_draft()
    bad["evidence_refs"] = []
    invalid_cases.append(bad)

    for bad in invalid_cases:
        with pytest.raises(SkillSchemaError):
            validate_revision_content(bad)
        with pytest.raises(SkillSchemaError):
            store.create_version(bad, timestamp=TS)

    with pytest.raises(ValueError):
        store.create_version(make_draft(skill_id="../escape"), timestamp=TS)
    # Unsupported implementation kind also rejected through store validation.
    with pytest.raises(SkillSchemaError):
        store.create_version(
            {**make_draft(), "implementation": {"kind": "mystery"}}, timestamp=TS
        )


def test_creation_versioning_and_historical_preservation(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    v1 = store.create_version(make_draft(), timestamp=TS)
    assert v1.status == PROPOSED
    assert v1.version == 1
    assert v1.version_history[0]["version"] == 1
    v1_path = tmp_path / "store" / "revisions" / "skill-unit-positive" / "v1.json"
    original_bytes = v1_path.read_bytes()

    # Overwrite rejected; explicit new version required and old revision preserved.
    with pytest.raises(ImmutableVersionError):
        store.create_version(make_draft(), timestamp=TS)
    v2 = store.create_version(
        make_draft(
            version=2,
            description="Version two with updated instructions.",
            instructions=["Updated instruction."],
        ),
        timestamp="2026-12-19T00:01:00+00:00",
    )
    assert v1_path.read_bytes() == original_bytes
    assert v2.version == 2
    assert [h["version"] for h in v2.version_history] == [1, 2]
    assert v2.content["revision_checksum"] != v1.content["revision_checksum"]
    old = store.get("skill-unit-positive", 1)
    assert old.content["description"] == "A unit-test skill."
    assert old.status == PROPOSED
    exported = v2.to_dict()
    for field in (
        "skill_id",
        "name",
        "description",
        "created_at",
        "source_experiment_ids",
        "source_protocol_ids",
        "preconditions",
        "applicability",
        "instructions",
        "implementation",
        "expected_benefits",
        "limitations",
        "failure_conditions",
        "dependencies",
        "validation_history",
        "evidence_refs",
        "version_history",
        "status",
        "lifecycle_history",
        "updated_at",
    ):
        assert field in exported
    assert store.verify()["ok"]


def test_lifecycle_transitions_invalid_and_retirement_preserves_history(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    store.create_version(make_draft(), timestamp=TS)
    with pytest.raises(InvalidTransitionError):
        store.transition(
            "skill-unit-positive",
            1,
            VALIDATED,
            reason="skip",
            evidence_refs=["e"],
            timestamp=TS,
        )
    # A skill already in VALIDATING cannot jump to VALIDATED without a record.
    store.create_version(make_draft(skill_id="skill-unit-norecord"), timestamp=TS)
    store.transition(
        "skill-unit-norecord",
        1,
        VALIDATING,
        reason="start",
        evidence_refs=["v"],
        timestamp=TS,
    )
    with pytest.raises(InvalidTransitionError):
        store.transition(
            "skill-unit-norecord",
            1,
            VALIDATED,
            reason="no record",
            evidence_refs=["e"],
            timestamp=TS,
        )
    validated, record = validate_fake(store, "skill-unit-positive")
    assert validated.status == VALIDATED
    assert len(validated.validation_history) == 1
    assert validated.validation_history[0]["validation_id"] == record["validation_id"]
    with pytest.raises(InvalidTransitionError):
        store.transition(
            "skill-unit-positive", 1, RETIRED, reason="no evidence", timestamp=TS
        )
    retired = store.transition(
        "skill-unit-positive",
        1,
        RETIRED,
        reason="superseded",
        evidence_refs=["audit:retire"],
        timestamp=TS,
    )
    assert retired.status == RETIRED
    with pytest.raises(InvalidTransitionError):
        store.transition(
            "skill-unit-positive", 1, VALIDATING, reason="terminal", timestamp=TS
        )
    assert [h["to"] for h in retired.lifecycle_history] == [
        VALIDATING,
        VALIDATED,
        RETIRED,
    ]
    assert store.get("skill-unit-positive", 1).status == RETIRED

    # Rejected path also requires a failing validation record when leaving VALIDATING.
    store.create_version(make_draft(skill_id="skill-unit-reject"), timestamp=TS)
    rejected, _ = validate_fake(store, "skill-unit-reject", passed=False)
    assert rejected.status == REJECTED
    with pytest.raises(InvalidTransitionError):
        store.transition(
            "skill-unit-reject",
            1,
            VALIDATED,
            reason="terminal",
            evidence_refs=["e"],
            timestamp=TS,
        )
    assert store.get("skill-unit-reject").status == REJECTED


def test_circular_validation_and_independence_enforced(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    store.create_version(make_draft(), timestamp=TS)
    tests = [{"name": "ok", "passed": True}]
    with pytest.raises(CircularValidationError):
        apply_validation(
            store,
            "skill-unit-positive",
            None,
            validator="validator.unit/1.0",
            tests=tests,
            evidence_refs=["gen:evidence:1"],
            metrics={},
            validation_tasks=["t1"],
            notes="reuses generation evidence",
            timestamp=TS,
        )
    assert store.get("skill-unit-positive").status == PROPOSED
    with pytest.raises(CircularValidationError):
        apply_validation(
            store,
            "skill-unit-positive",
            None,
            validator="unit-generator/1.0",
            tests=tests,
            evidence_refs=["validation:new"],
            metrics={},
            validation_tasks=["t1"],
            notes="same generator",
            timestamp=TS,
        )
    with pytest.raises(CircularValidationError):
        apply_validation(
            store,
            "skill-unit-positive",
            None,
            validator="validator.unit/1.0",
            tests=tests,
            evidence_refs=["validation:new"],
            metrics={},
            validation_tasks=["t1"],
            notes="not independent",
            independent=False,
            timestamp=TS,
        )
    assert store.get("skill-unit-positive").status == PROPOSED
    ok, _ = validate_fake(store, "skill-unit-positive")
    assert ok.status == VALIDATED


def test_extraction_separates_observed_inferred_and_never_auto_validates(
    tmp_path: Path,
):
    store = SkillStore(tmp_path / "store")
    records = [
        {
            "experiment_id": "EXP-U-1",
            "protocol_id": "protocol-u",
            "split": "dev",
            "task": {
                "family": "list_transform",
                "algorithm_class": "program_synthesis",
            },
            "evidence_refs": ["dev:u:1"],
            "techniques": [
                {
                    "skill_id": "skill-u-positive",
                    "name": "u-feature-priority",
                    "skill_kind": "technique",
                    "description": "Derived priority.",
                    "instructions": ["Use learned priority."],
                    "implementation": {
                        "kind": "feature_priority",
                        "family": "list_transform",
                        "weights": {"agg=sum": 2},
                    },
                }
            ],
            "observed": {
                "tasks_attempted": 4,
                "solved": 3,
                "successful_programs": [{"family": "list_transform", "agg": "sum"}],
            },
            "inferred_explanations": [
                "Observed successes suggest this ordering may help."
            ],
        },
        {
            "experiment_id": "EXP-U-2",
            "protocol_id": "protocol-u",
            "split": "dev",
            "task": {"family": "arith_compose", "algorithm_class": "program_synthesis"},
            "evidence_refs": ["dev:u:2"],
            "techniques": [
                {
                    "skill_id": "skill-u-negative",
                    "name": "u-negative",
                    "skill_kind": "negative_knowledge",
                    "description": "Observed failure.",
                    "instructions": ["Avoid naive enumeration."],
                    "recommendation": "Avoid naive enumeration on arith.",
                    "implementation": {
                        "kind": "negative_guard",
                        "family": "arith_compose",
                        "forbidden_technique": "naive_enumeration",
                    },
                    "negative_conditions": [
                        {"field": "task_family", "op": "eq", "value": "arith_compose"}
                    ],
                }
            ],
            "observed": {
                "tasks_attempted": 4,
                "solved": 0,
                "observed_failure_rate": 1.0,
            },
            "inferred_explanations": ["Failure may be due to naive ordering."],
        },
        {
            "experiment_id": "EXP-U-3",
            "protocol_id": "protocol-u",
            "split": "dev",
            "task": {"family": "token_rewrite", "algorithm_class": "program_synthesis"},
            "evidence_refs": ["dev:u:3"],
            "techniques": [
                {
                    "skill_id": "skill-u-conf-a",
                    "name": "u-conf-a",
                    "skill_kind": "technique",
                    "implementation": {
                        "kind": "feature_priority",
                        "family": "token_rewrite",
                        "weights": {"step1=upper": 1},
                    },
                    "instructions": ["A"],
                },
                {
                    "skill_id": "skill-u-conf-b",
                    "name": "u-conf-b",
                    "skill_kind": "technique",
                    "implementation": {
                        "kind": "feature_priority",
                        "family": "token_rewrite",
                        "weights": {"step1=lower": 1},
                    },
                    "instructions": ["B"],
                },
            ],
            "observed": {"tasks_attempted": 4, "solved": 3},
            "inferred_explanations": ["Both techniques co-occurred."],
        },
    ]
    skills = extract_skills(store, records, timestamp=TS)
    by_id = {s.skill_id: s for s in skills}
    assert set(by_id) == {
        "skill-u-positive",
        "skill-u-negative",
        "skill-u-conf-a",
        "skill-u-conf-b",
    }
    for skill in skills:
        assert skill.status == PROPOSED
        assert skill.validation_history == []
        assert skill.content["observed_outcomes"]
        assert skill.content["inferred_explanations"]
        assert (
            skill.content["observed_outcomes"] != skill.content["inferred_explanations"]
        )
    neg = by_id["skill-u-negative"]
    assert neg.content["negative_knowledge"]["observations"][0]["solved"] == 0
    assert neg.content["negative_knowledge"]["evidence_refs"] == ["dev:u:2"]
    assert neg.content["skill_kind"] == "negative_knowledge"

    for sid in ("skill-u-conf-a", "skill-u-conf-b"):
        c = by_id[sid].content
        assert c["generation"]["confounded"] is True
        assert any("Attribution confounded" in text for text in c["limitations"])
        assert any(
            "No causal attribution" in text for text in c["inferred_explanations"]
        )
    assert store.provenance_entries()[0]["stage"] == "generation"
    # Holdout evidence is structurally refused for extraction.
    leaky = copy.deepcopy(records[0])
    leaky["evidence_refs"] = ["holdout:task:1"]
    with pytest.raises(LeakageError):
        extract_skills(store, [leaky], timestamp=TS)
    leaky2 = copy.deepcopy(records[0])
    leaky2["split"] = "holdout"
    with pytest.raises(LeakageError):
        extract_skills(store, [leaky2], timestamp=TS)
    # Nested/opaque holdout task IDs and seeds are rejected even without the
    # literal string "holdout" in refs or labels.
    holdout_task = generate_suite()["list_transform"]["holdout"][0]
    leaky3 = copy.deepcopy(records[0])
    leaky3["observed"] = {"task_id": holdout_task.task_id, "tasks_attempted": 1}
    with pytest.raises(LeakageError):
        extract_skills(store, [leaky3], timestamp=TS)
    leaky4 = copy.deepcopy(records[0])
    leaky4["observed"] = {"task_seed": holdout_task.seed, "tasks_attempted": 1}
    with pytest.raises(LeakageError):
        extract_skills(store, [leaky4], timestamp=TS)


def test_validation_rejects_dev_reused_and_malformed_records(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    store.create_version(make_draft(), timestamp=TS)
    dev_task = generate_suite()["list_transform"]["dev"][0]
    # Exact dev/generation tasks cannot be relabeled as validation tasks.
    with pytest.raises(LeakageError):
        validate_positive_on_tasks(
            store,
            "skill-unit-positive",
            None,
            family="list_transform",
            tasks=[dev_task],
            validator="validator.unit/1.0",
            budget_per_task=5,
            validation_label="validation",
            timestamp=TS,
        )
    fresh = validation_tasks("list_transform", offset=7000, count=2)
    with pytest.raises(LeakageError):
        validate_positive_on_tasks(
            store,
            "skill-unit-positive",
            None,
            family="list_transform",
            tasks=[fresh[0], fresh[0]],
            validator="validator.unit/1.0",
            budget_per_task=5,
            validation_label="validation",
            timestamp=TS,
        )
    with pytest.raises(SkillSchemaError):
        validate_positive_on_tasks(
            store,
            "skill-unit-positive",
            None,
            family="list_transform",
            tasks=[generate_task("arith_compose", "dev", 110_7000)],
            validator="validator.unit/1.0",
            budget_per_task=5,
            validation_label="validation",
            timestamp=TS,
        )
    with pytest.raises(LeakageError):
        validate_positive_on_tasks(
            store,
            "skill-unit-positive",
            None,
            family="list_transform",
            tasks=fresh,
            validator="validator.unit/1.0",
            budget_per_task=5,
            validation_label="dev_validation",
            timestamp=TS,
        )
    assert store.get("skill-unit-positive").status == PROPOSED
    # Invalid validation record must not leave the skill stuck in VALIDATING.
    with pytest.raises(SkillSchemaError):
        apply_validation(
            store,
            "skill-unit-positive",
            None,
            validator="validator.unit/1.0",
            tests=[{"name": "ok", "passed": True}],
            evidence_refs=["validation:bad"],
            metrics={},
            validation_tasks=["t1"],
            notes="",
            timestamp=TS,
        )
    assert store.get("skill-unit-positive").status == PROPOSED
    # A record whose status contradicts its tests is rejected.
    store.create_version(make_draft("skill-unit-inconsistent"), timestamp=TS)
    store.transition(
        "skill-unit-inconsistent",
        1,
        VALIDATING,
        reason="start",
        evidence_refs=["v"],
        timestamp=TS,
    )
    bad_record = {
        "validation_id": "val_bad",
        "validator": "validator.unit/1.0",
        "validated_at": TS,
        "status": VALIDATED,
        "independent": True,
        "tests": [{"name": "failed_test", "passed": False}],
        "metrics": {},
        "evidence_refs": ["validation:bad"],
        "validation_tasks": ["t1"],
        "notes": "contradictory record",
        "stage": "validation",
    }
    with pytest.raises(SkillSchemaError):
        store.record_validation("skill-unit-inconsistent", 1, bad_record)


def test_negative_knowledge_requires_fresh_replication_validation(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    store.create_version(make_negative_draft(), timestamp=TS)
    # Failing evidence (small arith tasks where naive enumeration does not solve).
    arith_tasks = validation_tasks("arith_compose", offset=7000, count=8)
    validated, rec = validate_negative_on_tasks(
        store,
        "skill-unit-negative",
        None,
        family="arith_compose",
        tasks=arith_tasks,
        validator="validator.unit/1.0",
        budget_per_task=5,
        validation_label="validation",
        timestamp=TS,
    )
    assert validated.status == VALIDATED
    assert all(t["passed"] for t in rec["tests"])
    assert rec["metrics"]["prevented_attempts"] == 8

    # Overbroad negative claim is rejected when the condition does not replicate.
    overbroad = make_negative_draft(
        skill_id="skill-unit-overbroad",
        applicability={
            "task_families": ["token_rewrite"],
            "algorithm_classes": ["program_synthesis"],
            "tags": [],
            "features": {},
        },
        implementation={
            "kind": "negative_guard",
            "family": "token_rewrite",
            "forbidden_technique": "naive_enumeration",
        },
        negative_knowledge={
            "conditions": [
                {"field": "task_family", "op": "eq", "value": "token_rewrite"}
            ],
            "observations": [{"tasks_solved": 0}],
            "evidence_refs": ["gen:negative:1"],
            "recommendation": "Avoid naive enumeration on token_rewrite.",
        },
    )
    store.create_version(overbroad, timestamp=TS)
    token_tasks = validation_tasks("token_rewrite", offset=5000, count=24)
    rejected, rec2 = validate_negative_on_tasks(
        store,
        "skill-unit-overbroad",
        None,
        family="token_rewrite",
        tasks=token_tasks,
        validator="validator.unit/1.0",
        budget_per_task=20,
        max_failure_rate=0.25,
        validation_label="validation",
        timestamp=TS,
    )
    assert rejected.status == REJECTED
    assert rec2["metrics"]["observed_solved_rate"] > 0.25

    # A negative claim whose guard has no measured engine prevention is
    # rejected even if the historical failure itself reproduces.
    reuse = make_negative_draft(
        skill_id="skill-unit-reuse",
        applicability={
            "task_families": ["list_transform"],
            "algorithm_classes": ["program_synthesis"],
            "tags": [],
            "features": {},
        },
        implementation={
            "kind": "negative_guard",
            "family": "list_transform",
            "forbidden_technique": "reuse_previous_program",
        },
        instructions=["Do not reuse a fixed program."],
        negative_knowledge={
            "conditions": [
                {"field": "task_family", "op": "eq", "value": "list_transform"}
            ],
            "observations": [{"observed_failure_rate": 0.9}],
            "evidence_refs": ["gen:negative:reuse"],
            "recommendation": "Avoid fixed program reuse.",
        },
        evidence_refs=["gen:negative:reuse"],
        generation={
            "generator": "unit-generator/1.0",
            "generated_at": TS,
            "generation_evidence_refs": ["gen:negative:reuse"],
        },
    )
    store.create_version(reuse, timestamp=TS)
    list_tasks = validation_tasks("list_transform", offset=7000, count=8)
    rejected_reuse, rec3 = validate_negative_on_tasks(
        store,
        "skill-unit-reuse",
        None,
        family="list_transform",
        tasks=list_tasks,
        validator="validator.unit/1.0",
        budget_per_task=5,
        validation_label="validation",
        timestamp=TS,
    )
    assert rejected_reuse.status == REJECTED
    assert rec3["metrics"]["prevented_attempts"] == 0
    assert rec3["metrics"]["prevention_measured"] is False
    assert any(
        t["name"] == "prevention_available" and not t["passed"] for t in rec3["tests"]
    )


def test_retrieval_features_matching_and_combined_provenance(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    for sid, weights in (
        ("skill-feat-a", {"agg=sum": 1}),
        ("skill-feat-b", {"agg=max": 1}),
    ):
        store.create_version(
            make_draft(
                sid,
                applicability={
                    "task_families": ["list_transform"],
                    "algorithm_classes": ["program_synthesis"],
                    "tags": [],
                    "features": {"domain": "alpha"},
                },
                implementation={
                    "kind": "feature_priority",
                    "family": "list_transform",
                    "weights": weights,
                },
            ),
            timestamp=TS,
        )
        validate_fake(store, sid, suffix=sid)
    mismatch = retrieve_skills(
        store,
        {
            "task_family": "list_transform",
            "algorithm_class": "program_synthesis",
            "tags": [],
            "features": {"domain": "other"},
        },
        policy=RetrievalPolicy(max_selected=2),
        record_provenance=False,
        timestamp=TS,
    )
    assert mismatch.selected == []
    assert {r["reason"] for r in mismatch.rejected} == {
        "applicability_features_mismatch"
    }
    matched = retrieve_skills(
        store,
        {
            "task_family": "list_transform",
            "algorithm_class": "program_synthesis",
            "tags": [],
            "features": {"domain": "alpha"},
        },
        policy=RetrievalPolicy(max_selected=2),
        timestamp=TS,
    )
    assert len(matched.selected) == 2
    assert len(matched.combined) == 2
    assert {c["skill_id"] for c in matched.combined} == {"skill-feat-a", "skill-feat-b"}
    ev = [e for e in store.provenance_entries() if e["stage"] == "retrieval"][-1]
    assert ev["combined"] == matched.combined


def test_retrieval_applicability_preconditions_status_and_provenance(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    store.create_version(
        make_draft(
            "skill-list-good",
            failure_conditions=[
                {"field": "features.small_budget", "op": "eq", "value": True}
            ],
        ),
        timestamp=TS,
    )
    validate_fake(store, "skill-list-good", suffix="list-good")
    # Proposed skill must never be returned by trusted retrieval.
    store.create_version(
        make_draft("skill-list-proposed", description="proposed"), timestamp=TS
    )
    # Wrong family.
    store.create_version(
        make_draft(
            "skill-arith-wrong",
            applicability={
                "task_families": ["arith_compose"],
                "algorithm_classes": ["program_synthesis"],
                "tags": [],
                "features": {},
            },
            implementation={
                "kind": "affine_constraint_search",
                "family": "arith_compose",
            },
        ),
        timestamp=TS,
    )
    validate_fake(store, "skill-arith-wrong", suffix="arith-wrong")
    # Precondition fails for examples_count < 10.
    store.create_version(
        make_draft(
            "skill-list-precondition",
            preconditions=[
                {"field": "features.examples_count", "op": "gte", "value": 10}
            ],
        ),
        timestamp=TS,
    )
    validate_fake(store, "skill-list-precondition", suffix="precond")
    # Failure condition always matches this query.
    store.create_version(
        make_draft(
            "skill-list-failurecondition",
            failure_conditions=[
                {"field": "features.examples_count", "op": "lt", "value": 10}
            ],
        ),
        timestamp=TS,
    )
    validate_fake(store, "skill-list-failurecondition", suffix="failcond")

    query = {
        "task_family": "list_transform",
        "algorithm_class": "program_synthesis",
        "tags": [],
        "features": {"examples_count": 5},
    }
    result = retrieve_skills(
        store, query, policy=RetrievalPolicy(max_selected=1), timestamp=TS
    )
    assert result.trusted is True
    assert [s["skill_id"] for s in result.selected] == ["skill-list-good"]
    selected = result.selected[0]
    assert (
        selected["evidence_refs"]
        and selected["limitations"]
        and selected["validation_metrics"]
    )
    reasons = {r["skill_id"]: r["reason"] for r in result.rejected}
    assert reasons["skill-list-proposed"] == "status_not_allowed:PROPOSED"
    assert reasons["skill-arith-wrong"] == "applicability_task_family_mismatch"
    assert reasons["skill-list-precondition"].startswith("precondition_failed")
    assert reasons["skill-list-failurecondition"].startswith(
        "failure_condition_matched"
    )
    assert reasons.get("skill-list-precondition")
    # Cap selection: only one positive skill allowed; others rejected by cap/supersede.
    considered_ids = {c["skill_id"] for c in result.considered}
    assert "skill-list-proposed" in considered_ids
    # Retrieval provenance records considered/selected/rejected/combined.
    retrieval_events = [
        e for e in store.provenance_entries() if e["stage"] == "retrieval"
    ]
    assert len(retrieval_events) == 1
    ev = retrieval_events[0]
    assert ev["considered"] and ev["selected"] and ev["rejected"]
    assert "combined" in ev and ev["combined"] == []
    assert ev["trusted"] is True

    # Failure condition query causes rejection of skill-list-good too.
    query_fail = {**query, "features": {"examples_count": 5, "small_budget": True}}
    result_fail = retrieve_skills(store, query_fail, timestamp=TS)
    assert "skill-list-good" in {r["skill_id"] for r in result_fail.rejected}

    # Trusted policy cannot be configured to allow non-validated statuses.
    with pytest.raises(ValueError):
        retrieve_skills(
            store,
            query,
            policy=RetrievalPolicy(allowed_statuses=("PROPOSED",)),
            timestamp=TS,
        )
    # Untrusted diagnostic retrieval explicitly allows proposed and is marked untrusted.
    diag = retrieve_skills(
        store,
        query,
        policy=RetrievalPolicy(
            trusted=False, allowed_statuses=("VALIDATED", "PROPOSED"), max_selected=4
        ),
        timestamp=TS,
    )
    assert diag.trusted is False
    assert "skill-list-proposed" in {s["skill_id"] for s in diag.selected}
    assert any(
        e.get("trusted") is False
        for e in store.provenance_entries()
        if e.get("stage") == "retrieval"
    )

    # Holdout/examples leakage in retrieval context refused.
    with pytest.raises(LeakageError):
        retrieve_skills(store, {**query, "split": "holdout"}, timestamp=TS)
    with pytest.raises(LeakageError):
        retrieve_skills(store, {**query, "examples": [1, 2]}, timestamp=TS)
    assert evaluate_condition(
        {"field": "features.examples_count", "op": "gte", "value": 5}, query
    )


def test_composition_provenance_cycle_recursion_and_independent_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    store = SkillStore(tmp_path / "store")
    arith_pos = make_draft(
        "skill-arith-pos",
        applicability={
            "task_families": ["arith_compose"],
            "algorithm_classes": ["program_synthesis"],
            "tags": [],
            "features": {},
        },
        implementation={"kind": "affine_constraint_search", "family": "arith_compose"},
    )
    store.create_version(arith_pos, timestamp=TS)
    validate_fake(store, "skill-arith-pos", suffix="pos")
    store.create_version(make_negative_draft("skill-arith-neg"), timestamp=TS)
    validate_fake(store, "skill-arith-neg", suffix="neg")

    composed = compose_skills(
        store,
        [
            {"skill_id": "skill-arith-pos", "version": 1},
            {"skill_id": "skill-arith-neg", "version": 1},
        ],
        name="composed-arith-unit",
        description="Unit composed arith plan.",
        retrieval_id="ret_unit",
        timestamp=TS,
    )
    assert composed.status == PROPOSED
    assert composed.content["skill_kind"] == "composed"
    comp_meta = composed.content["composition"]
    assert {c["skill_id"] for c in comp_meta["components"]} == {
        "skill-arith-pos",
        "skill-arith-neg",
    }
    assert comp_meta["input_refs"] and comp_meta["merge_decisions"]
    assert composed.content["dependencies"]
    assert "composed_plan" == composed.content["implementation"]["kind"]
    # Composition event records combined skills.
    comp_events = [e for e in store.provenance_entries() if e["stage"] == "composition"]
    assert len(comp_events) == 1
    assert {c["skill_id"] for c in comp_events[0]["combined"]} == {
        "skill-arith-pos",
        "skill-arith-neg",
    }
    assert comp_events[0]["retrieval_id"] == "ret_unit"

    # Cannot compose non-validated skills.
    store.create_version(make_draft("skill-list-proposed-only"), timestamp=TS)
    with pytest.raises(SkillSchemaError):
        compose_skills(
            store,
            [{"skill_id": "skill-list-proposed-only"}],
            name="bad",
            description="bad",
            timestamp=TS,
        )
    with pytest.raises(SkillSchemaError):
        compose_skills(store, [], name="empty", description="empty", timestamp=TS)

    # Independent composition validation required; cannot be trusted before that.
    arith_val_tasks = validation_tasks("arith_compose", offset=6000, count=12)
    validated_comp, rec = validate_composed_on_tasks(
        store,
        composed.skill_id,
        None,
        family="arith_compose",
        tasks=arith_val_tasks,
        validator="validator.composition.unit/1.0",
        budget_per_task=10,
        validation_label="composition_validation",
        timestamp=TS,
    )
    assert validated_comp.status == VALIDATED
    assert all(t["passed"] for t in rec["tests"])
    assert store.get(composed.skill_id).validation_history[0]["evidence_refs"]
    # Flattened composed plan contains each negative guard exactly once.
    composed_flat = flatten_implementations([validated_comp.content["implementation"]])
    assert len(composed_flat["guards"]) == 1
    assert composed_flat["use_affine"] is True

    # Nested composition flattens leaves without duplicating weights/guards.
    store.create_version(
        make_draft(
            "skill-list-a",
            implementation={
                "kind": "feature_priority",
                "family": "list_transform",
                "weights": {"agg=sum": 1},
            },
        ),
        timestamp=TS,
    )
    validate_fake(store, "skill-list-a", suffix="list-a")
    store.create_version(
        make_draft(
            "skill-list-b",
            implementation={
                "kind": "feature_priority",
                "family": "list_transform",
                "weights": {"map_op=abs": 1},
            },
        ),
        timestamp=TS,
    )
    validate_fake(store, "skill-list-b", suffix="list-b")
    inner = compose_skills(
        store,
        [
            {"skill_id": "skill-list-a", "version": 1},
            {"skill_id": "skill-list-b", "version": 1},
        ],
        name="inner",
        description="inner composed",
        timestamp=TS,
    )
    validate_fake(store, inner.skill_id, suffix="inner")
    outer = compose_skills(
        store,
        [
            {"skill_id": inner.skill_id, "version": 1},
            {"skill_id": "skill-list-a", "version": 1},
        ],
        name="outer",
        description="outer composed",
        timestamp=TS,
    )
    validate_fake(store, outer.skill_id, suffix="outer")
    outer_flat = flatten_implementations([outer.content["implementation"]])
    assert outer_flat["weights"] == {"agg=sum": 1.0, "map_op=abs": 1.0}
    # Engine also dedupes explicitly repeated nested guards/components.
    dup_impl = {
        "kind": "composed_plan",
        "family": "list_transform",
        "components": [
            {
                "skill_id": "dup",
                "version": 1,
                "implementation": {
                    "kind": "feature_priority",
                    "family": "list_transform",
                    "weights": {"agg=sum": 1},
                },
            },
            {
                "skill_id": "dup",
                "version": 1,
                "implementation": {
                    "kind": "feature_priority",
                    "family": "list_transform",
                    "weights": {"agg=sum": 1},
                },
            },
            {
                "skill_id": "guard",
                "version": 1,
                "implementation": {
                    "kind": "negative_guard",
                    "family": "list_transform",
                    "forbidden_technique": "naive_enumeration",
                },
            },
            {
                "skill_id": "guard",
                "version": 1,
                "implementation": {
                    "kind": "negative_guard",
                    "family": "list_transform",
                    "forbidden_technique": "naive_enumeration",
                },
            },
        ],
        "guards": [
            {
                "kind": "negative_guard",
                "family": "list_transform",
                "forbidden_technique": "naive_enumeration",
            }
        ],
    }
    dup_flat = flatten_implementations([dup_impl])
    assert dup_flat["weights"] == {"agg=sum": 1.0}
    assert len(dup_flat["guards"]) == 1
    # Node limit is enforced on nested composition closures.
    monkeypatch.setattr("algolab.adaptive_skills.composition.MAX_COMPOSITION_NODES", 1)
    with pytest.raises(CompositionLimitError):
        compose_skills(
            store,
            [{"skill_id": inner.skill_id, "version": 1}],
            name="too-many-nodes",
            description="too many nodes",
            timestamp=TS,
        )
    monkeypatch.setattr(
        "algolab.adaptive_skills.composition.MAX_COMPOSITION_NODES",
        MAX_COMPOSITION_NODES,
    )

    # Dependency cycle prevention at the store level.
    store.create_version(make_draft("skill-cycle-a"), timestamp=TS)
    store.create_version(
        make_draft(
            "skill-cycle-b", dependencies=[{"skill_id": "skill-cycle-a", "version": 1}]
        ),
        timestamp=TS,
    )
    with pytest.raises(DependencyCycleError):
        store.create_version(
            make_draft(
                "skill-cycle-a",
                version=2,
                dependencies=[{"skill_id": "skill-cycle-b", "version": 1}],
            ),
            timestamp=TS,
        )

    # Recursion bound: composition refuses depth beyond the configured limit.
    store.create_version(
        make_draft(
            "skill-depth-base",
            implementation={
                "kind": "feature_priority",
                "family": "list_transform",
                "weights": {"agg=sum": 1},
            },
        ),
        timestamp=TS,
    )
    validate_fake(store, "skill-depth-base", suffix="depth-base")
    store.create_version(
        make_draft(
            "skill-depth-child",
            dependencies=[{"skill_id": "skill-depth-base", "version": 1}],
            implementation={
                "kind": "feature_priority",
                "family": "list_transform",
                "weights": {"agg=max": 1},
            },
        ),
        timestamp=TS,
    )
    validate_fake(store, "skill-depth-child", suffix="depth-child")
    monkeypatch.setattr("algolab.adaptive_skills.composition.MAX_COMPOSITION_DEPTH", 0)
    with pytest.raises(CompositionLimitError):
        compose_skills(
            store,
            [{"skill_id": "skill-depth-child", "version": 1}],
            name="too-deep",
            description="too deep",
            timestamp=TS,
        )
    monkeypatch.setattr(
        "algolab.adaptive_skills.composition.MAX_COMPOSITION_DEPTH",
        MAX_COMPOSITION_DEPTH,
    )
    # Engine also refuses deeply nested declarative implementations.
    nested = {"kind": "affine_constraint_search", "family": "arith_compose"}
    for _ in range(10):
        nested = {
            "kind": "composed_plan",
            "family": "arith_compose",
            "components": [
                {
                    "skill_id": "nested",
                    "version": 1,
                    "revision_checksum": "x",
                    "implementation": nested,
                }
            ],
            "guards": [],
        }
    with pytest.raises(ValueError):
        flatten_implementations([nested])


def test_engine_budget_enforcement_and_guards():
    tasks = validation_tasks("list_transform", offset=7000, count=4)
    with pytest.raises(ValueError):
        evaluate_plan_on_tasks(
            family="list_transform", tasks=tasks, implementations=[], budget_per_task=-1
        )
    zero = evaluate_plan_on_tasks(
        family="list_transform", tasks=tasks, implementations=[], budget_per_task=0
    )
    assert (
        zero["evals_used"] == 0
        and zero["tasks_solved"] == 0
        and zero["budget_respected"]
    )
    result = evaluate_plan_on_tasks(
        family="list_transform",
        tasks=tasks,
        implementations=[
            {
                "kind": "feature_priority",
                "family": "list_transform",
                "weights": {"agg=sum": 1},
            },
            {
                "kind": "negative_guard",
                "family": "list_transform",
                "forbidden_technique": "naive_enumeration",
            },
        ],
        budget_per_task=5,
    )
    assert result["evals_used"] <= result["max_evals"]
    assert result["budget_respected"]
    assert result["guards_applied"] == 1
    # A guided strategy is available, so the naive-enumeration veto does not
    # abort the targeted search.
    assert result["prevented_attempts"] == 0
    assert result["verification_success_rate"] == 1.0

    # With only the negative guard and no positive alternative, naive search
    # is vetoed: zero evaluations are spent and attempts are counted as prevented.
    vetoed = evaluate_plan_on_tasks(
        family="list_transform",
        tasks=tasks,
        implementations=[
            {
                "kind": "negative_guard",
                "family": "list_transform",
                "forbidden_technique": "naive_enumeration",
            }
        ],
        budget_per_task=5,
    )
    assert vetoed["evals_used"] == 0
    assert vetoed["tasks_solved"] == 0
    assert vetoed["prevented_attempts"] == 4
    assert vetoed["guards_applied"] == 1
    with pytest.raises(ValueError):
        evaluate_plan_on_tasks(
            family="list_transform",
            tasks=tasks,
            implementations=[{"kind": "unknown"}],
            budget_per_task=5,
        )


def test_provenance_and_revision_tamper_detection(tmp_path: Path):
    store = SkillStore(tmp_path / "store")
    store.create_version(make_draft(), timestamp=TS)
    store.append_provenance(
        {"stage": "deployment", "condition": "TEST", "used_skills": [], "timestamp": TS}
    )
    with pytest.raises(ValueError):
        store.append_provenance({"stage": "invented_stage"})
    assert store.verify()["ok"]

    # Tamper a revision file.
    rev_path = tmp_path / "store" / "revisions" / "skill-unit-positive" / "v1.json"
    original = rev_path.read_text(encoding="utf-8")
    obj = json.loads(original)
    obj["description"] = "tampered"
    rev_path.write_text(json.dumps(obj), encoding="utf-8")
    assert not store.verify()["ok"]
    rev_path.write_text(original, encoding="utf-8")
    assert store.verify()["ok"]

    # Tamper the hash-chained event log.
    event_path = tmp_path / "store" / "events.jsonl"
    lines = event_path.read_text(encoding="utf-8").splitlines()
    tampered = json.loads(lines[0])
    tampered["status"] = "VALIDATED"
    lines[0] = json.dumps(tampered, sort_keys=True, separators=(",", ":"))
    event_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert not store.verify()["ok"]
