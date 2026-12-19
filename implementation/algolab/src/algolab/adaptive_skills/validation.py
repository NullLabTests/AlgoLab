"""Independent skill validation and lifecycle recording.

A skill can only become VALIDATED through a validation record whose evidence
is disjoint from its generation evidence and whose validator differs from the
generator. Negative skills are validated by replicating the failure condition
on a fresh split, not by trusting the original failed experiment.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Any

from algolab.collab_p246.programs import programs_for_family, run_program
from algolab.collab_p246.tasks import (
    DEV_COUNT,
    FAMILIES,
    FAMILY_BASE_SEEDS,
    HOLDOUT_COUNT,
    HOLDOUT_SEED_OFFSET,
    TaskInstance,
    generate_suite,
)
from algolab.util import utc_now

from .engine import evaluate_plan_on_tasks, plan_for_skills
from .errors import (
    CircularValidationError,
    InvalidTransitionError,
    LeakageError,
    SkillSchemaError,
)
from .models import (
    PROPOSED,
    REJECTED,
    VALIDATED,
    VALIDATING,
    validate_validation_record,
)
from .provenance import canonical_json
from .store import SkillStore


def _validation_id(
    skill_id: str, version: int, validator: str, evidence_refs: list[str]
) -> str:
    raw = "|".join([skill_id, str(version), validator, *sorted(evidence_refs)])
    return "val_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@lru_cache(maxsize=1)
def _frozen_generation_and_holdout_task_ids() -> frozenset[str]:
    suite = generate_suite()
    return frozenset(
        task.task_id
        for family in FAMILIES
        for split in ("dev", "holdout")
        for task in suite[family][split]
    )


def _assert_validation_tasks(
    tasks: list[TaskInstance],
    validation_label: str,
    *,
    family: str | None = None,
    skill: Any | None = None,
) -> None:
    """Enforce a fresh, non-dev/non-holdout validation split structurally.

    Validation tasks must come from seeds outside the frozen dev and holdout
    ranges, must not reuse dev/holdout task IDs, must not duplicate one
    another, and must not appear anywhere in the skill's generation content.
    This blocks reusing the same tasks/evidence that generated the skill even
    when the caller labels them differently.
    """
    if not tasks:
        raise SkillSchemaError("validation requires at least one task")
    label = validation_label.lower()
    if any(token in label for token in ("holdout", "dev", "train", "generation")):
        raise LeakageError(
            f"validation label must denote a fresh split: {validation_label!r}"
        )
    forbidden_ids = _frozen_generation_and_holdout_task_ids()
    seen_ids: set[str] = set()
    skill_blob = (
        canonical_json(skill.content)
        if skill is not None and hasattr(skill, "content")
        else ""
    )
    for task in tasks:
        if task.split == "holdout" or "holdout" in task.task_id.lower():
            raise LeakageError("holdout task passed to skill validation")
        if task.task_id in forbidden_ids or task.task_id == "holdout":
            raise LeakageError(
                f"dev or holdout frozen task reused for skill validation: {task.task_id}"
            )
        base = FAMILY_BASE_SEEDS.get(task.family)
        if base is not None:
            if base <= int(task.seed) < base + DEV_COUNT:
                raise LeakageError(
                    f"validation task seed overlaps frozen dev range: {task.task_id}"
                )
            if (
                base + HOLDOUT_SEED_OFFSET
                <= int(task.seed)
                < base + HOLDOUT_SEED_OFFSET + HOLDOUT_COUNT
            ):
                raise LeakageError(
                    f"validation task seed overlaps frozen holdout range: {task.task_id}"
                )
        if family is not None and task.family != family:
            raise SkillSchemaError(
                f"validation task family {task.family!r} != requested {family!r}"
            )
        if task.task_id in seen_ids:
            raise LeakageError(f"duplicate validation task: {task.task_id}")
        seen_ids.add(task.task_id)
        if skill_blob and task.task_id in skill_blob:
            raise LeakageError(
                f"validation task {task.task_id} appears in generation content (circular validation)"
            )


def apply_validation(
    store: SkillStore,
    skill_id: str,
    version: int | None,
    *,
    validator: str,
    tests: list[dict[str, Any]],
    evidence_refs: list[str],
    metrics: dict[str, Any],
    validation_tasks: list[str],
    notes: str,
    independent: bool = True,
    timestamp: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Record validated/rejected outcome and drive lifecycle transitions."""
    if not validator or not validator.strip():
        raise SkillSchemaError("validator id required")
    if not tests or not evidence_refs:
        raise SkillSchemaError("validation requires tests and evidence_refs")
    skill = store.get(skill_id, version)
    if skill.status != PROPOSED:
        raise InvalidTransitionError(
            f"validation must start from PROPOSED; {skill.skill_id} v{skill.version} is {skill.status}"
        )
    if not independent:
        raise CircularValidationError("validation must be independent")
    generator = str((skill.content.get("generation") or {}).get("generator", ""))
    if validator == generator:
        raise CircularValidationError("validator must differ from generator")
    gen_refs = set(skill.content.get("evidence_refs", []))
    gen_refs |= set(
        (skill.content.get("generation") or {}).get("generation_evidence_refs", [])
    )
    overlap = sorted(gen_refs & set(evidence_refs))
    if overlap:
        raise CircularValidationError(
            f"validation evidence overlaps generation evidence (circular validation): {overlap[:5]}"
        )
    ts = timestamp or utc_now()
    passed = all(bool(t.get("passed")) for t in tests)
    outcome = VALIDATED if passed else REJECTED
    record: dict[str, Any] = {
        "validation_id": _validation_id(
            skill.skill_id, skill.version, validator, evidence_refs
        ),
        "validator": validator,
        "validated_at": ts,
        "status": outcome,
        "independent": True,
        "tests": tests,
        "metrics": metrics,
        "evidence_refs": sorted(set(evidence_refs)),
        "validation_tasks": validation_tasks,
        "notes": notes,
        "stage": "validation",
    }
    # Validate the record before any lifecycle transition so an invalid record
    # cannot leave the skill stuck in VALIDATING.
    validate_validation_record(record)
    store.transition(
        skill.skill_id,
        skill.version,
        VALIDATING,
        reason="independent validation started",
        evidence_refs=list(evidence_refs),
        actor=validator,
        timestamp=ts,
    )
    store.record_validation(skill.skill_id, skill.version, record)
    store.transition(
        skill.skill_id,
        skill.version,
        outcome,
        reason=(
            "independent validation passed"
            if passed
            else "independent validation failed"
        ),
        evidence_refs=sorted(set(evidence_refs)),
        actor=validator,
        timestamp=ts,
    )
    store.append_provenance(
        {
            "stage": "validation",
            "validator": validator,
            "skill": {"skill_id": skill.skill_id, "version": skill.version},
            "validation_id": record["validation_id"],
            "outcome": outcome,
            "tests": tests,
            "metrics": metrics,
            "evidence_refs": sorted(set(evidence_refs)),
            "validation_tasks": validation_tasks,
            "independent": True,
            "timestamp": ts,
        }
    )
    return store.get(skill.skill_id, skill.version), record


def _evaluation_metrics(base: dict[str, Any], cand: dict[str, Any]) -> dict[str, Any]:
    return {
        "tasks_total": base["tasks_total"],
        "budget_per_task": base["budget_per_task"],
        "baseline_solved": base["tasks_solved"],
        "skill_solved": cand["tasks_solved"],
        "solved_delta": cand["tasks_solved"] - base["tasks_solved"],
        "baseline_evals_used": base["evals_used"],
        "skill_evals_used": cand["evals_used"],
        "evals_saved": base["evals_used"] - cand["evals_used"],
        "baseline_solved_per_100_evals": base["solved_per_100_evals"],
        "skill_solved_per_100_evals": cand["solved_per_100_evals"],
        "skill_ops": cand["skill_ops"],
        "guards_applied": cand["guards_applied"],
        "prevented_attempts": cand["prevented_attempts"],
        "verification_success_rate": cand["verification_success_rate"],
        "regression_tasks": [
            t["task_id"]
            for b, t in zip(base["per_task"], cand["per_task"], strict=True)
            if b["solved"] and not t["solved"]
        ],
    }


def validate_positive_on_tasks(
    store: SkillStore,
    skill_id: str,
    version: int | None,
    *,
    family: str,
    tasks: list[TaskInstance],
    validator: str,
    budget_per_task: int = 20,
    validation_label: str = "validation",
    min_solved_delta: int = 1,
    timestamp: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    skill = store.get(skill_id, version)
    _assert_validation_tasks(tasks, validation_label, family=family, skill=skill)
    if skill.content.get("skill_kind") == "negative_knowledge":
        raise SkillSchemaError("use validate_negative_on_tasks for negative knowledge")
    base = evaluate_plan_on_tasks(
        family=family, tasks=tasks, implementations=[], budget_per_task=budget_per_task
    )
    cand = evaluate_plan_on_tasks(
        family=family,
        tasks=tasks,
        implementations=plan_for_skills([skill]),
        budget_per_task=budget_per_task,
    )
    metrics = _evaluation_metrics(base, cand)
    solved_improved = cand["tasks_solved"] - base["tasks_solved"] >= min_solved_delta
    # A skill that leaves solve count unchanged must show a material (>=10%)
    # eval-cost reduction; tiny incidental savings do not validate a skill.
    cost_improved = (
        cand["tasks_solved"] >= base["tasks_solved"]
        and base["tasks_solved"] > 0
        and base["evals_used"] > 0
        and cand["evals_used"] <= 0.90 * base["evals_used"]
    )
    tests = [
        {
            "name": "validation_tasks_present",
            "passed": len(tasks) >= 2,
            "detail": f"n={len(tasks)}",
        },
        {
            "name": "disjoint_validation_split",
            "passed": True,
            "detail": f"label={validation_label}; fresh validation seeds; disjoint from generation tasks",
        },
        {
            "name": "no_regression",
            "passed": cand["tasks_solved"] >= base["tasks_solved"],
            "baseline": base["tasks_solved"],
            "candidate": cand["tasks_solved"],
        },
        {
            "name": "improvement_or_material_cost_reduction",
            "passed": bool(solved_improved or cost_improved),
            "solved_delta": cand["tasks_solved"] - base["tasks_solved"],
            "evals_saved": base["evals_used"] - cand["evals_used"],
            "material_cost_threshold_fraction": 0.10,
        },
        {
            "name": "budget_respected",
            "passed": bool(base["budget_respected"] and cand["budget_respected"]),
            "max_evals": cand["max_evals"],
            "skill_evals_used": cand["evals_used"],
        },
    ]
    evidence_refs = [
        f"{validation_label}:{skill_id}:v{skill.version}:budget={budget_per_task}",
        *[f"{validation_label}:{t.task_id}" for t in tasks],
    ]
    notes = (
        f"Independent validation on {len(tasks)} {validation_label} tasks at "
        f"budget {budget_per_task}/task; baseline={base['tasks_solved']}/{len(tasks)} "
        f"skill={cand['tasks_solved']}/{len(tasks)}."
    )
    return apply_validation(
        store,
        skill_id,
        version,
        validator=validator,
        tests=tests,
        evidence_refs=evidence_refs,
        metrics=metrics,
        validation_tasks=[t.task_id for t in tasks],
        notes=notes,
        timestamp=timestamp,
    )


def _find_solution_program(family: str, task: TaskInstance) -> dict[str, Any] | None:
    for prog in programs_for_family(family):
        if all(run_program(prog, ex["inp"]) == ex["out"] for ex in task.examples):
            return prog
    return None


def validate_negative_on_tasks(
    store: SkillStore,
    skill_id: str,
    version: int | None,
    *,
    family: str,
    tasks: list[TaskInstance],
    validator: str,
    budget_per_task: int = 20,
    max_failure_rate: float = 0.25,
    validation_label: str = "validation",
    timestamp: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    skill = store.get(skill_id, version)
    _assert_validation_tasks(tasks, validation_label, family=family, skill=skill)
    if skill.content.get("skill_kind") != "negative_knowledge":
        raise SkillSchemaError(
            "validate_negative_on_tasks requires negative_knowledge skill"
        )
    impl = skill.content.get("implementation") or {}
    technique = str(impl.get("forbidden_technique", ""))
    guard_family = str(impl.get("family", ""))
    applicable = guard_family in ("*", family)
    probe_evals = 0
    probe_ops = 0
    tasks_attempted = 0
    solved = 0
    if technique == "naive_enumeration":
        probe = evaluate_plan_on_tasks(
            family=family,
            tasks=tasks,
            implementations=[],
            budget_per_task=budget_per_task,
        )
        tasks_attempted = probe["tasks_total"]
        solved = probe["tasks_solved"]
        probe_evals = probe["evals_used"]
    elif technique == "reuse_previous_program":
        tasks_attempted = len(tasks)
        if len(tasks) >= 2:
            first = _find_solution_program(family, tasks[0])
            for task in tasks:
                if first is None:
                    continue
                probe_evals += 1
                if all(
                    run_program(first, ex["inp"]) == ex["out"] for ex in task.examples
                ):
                    solved += 1
            probe_ops = len(programs_for_family(family)) if first is not None else 0
    else:
        raise SkillSchemaError(f"unsupported negative guard technique: {technique!r}")
    solved_rate = (solved / tasks_attempted) if tasks_attempted else 0.0
    failure_rate = 1.0 - solved_rate
    condition_reproduced = bool(tasks_attempted > 0 and solved_rate <= max_failure_rate)
    # Measure actual engine behavior rather than assuming a guard prevents
    # anything. The guard-only plan must demonstrably abort attempts that the
    # unguarded probe would have made. A guard with no engine effect fails this
    # check and the negative claim is rejected instead of being trusted.
    guard_eval = evaluate_plan_on_tasks(
        family=family,
        tasks=tasks,
        implementations=[impl],
        budget_per_task=budget_per_task,
    )
    prevented = int(guard_eval["prevented_attempts"]) if applicable else 0
    prevention_measured = bool(
        applicable and prevented > 0 and guard_eval["evals_used"] == 0
    )
    tests = [
        {
            "name": "validation_tasks_present",
            "passed": len(tasks) >= 2,
            "detail": f"n={len(tasks)}",
        },
        {
            "name": "disjoint_validation_split",
            "passed": True,
            "detail": f"label={validation_label}; fresh validation seeds; disjoint from generation tasks",
        },
        {
            "name": "failure_condition_reproduced",
            "passed": condition_reproduced,
            "observed_solved_rate": solved_rate,
            "max_allowed_solved_rate": max_failure_rate,
        },
        {
            "name": "guard_applicable",
            "passed": applicable,
            "guard_family": guard_family,
            "family": family,
        },
        {
            "name": "prevention_available",
            "passed": prevention_measured,
            "measured_prevented_attempts": prevented,
            "guard_probe_evals_used": guard_eval["evals_used"],
            "detail": "engine guard-only run must abort attempts with zero evals",
        },
    ]
    metrics = {
        "tasks_total": len(tasks),
        "tasks_attempted": tasks_attempted,
        "observed_solved": solved,
        "observed_solved_rate": solved_rate,
        "observed_failure_rate": failure_rate,
        "max_allowed_solved_rate": max_failure_rate,
        "forbidden_technique": technique,
        "probe_evals": probe_evals,
        "probe_ops": probe_ops,
        "prevented_attempts": prevented,
        "prevention_measured": prevention_measured,
    }
    evidence_refs = [
        f"{validation_label}:{skill_id}:v{skill.version}:negative-probe={technique}",
        *[f"{validation_label}:{t.task_id}:negative-probe" for t in tasks],
    ]
    notes = (
        f"Independent negative-knowledge probe ({technique}) on {len(tasks)} tasks: "
        f"observed solved rate={solved_rate:.3f}; failure condition "
        f"{'reproduced' if condition_reproduced else 'not reproduced'}."
    )
    return apply_validation(
        store,
        skill_id,
        version,
        validator=validator,
        tests=tests,
        evidence_refs=evidence_refs,
        metrics=metrics,
        validation_tasks=[t.task_id for t in tasks],
        notes=notes,
        timestamp=timestamp,
    )


def validate_composed_on_tasks(
    store: SkillStore,
    skill_id: str,
    version: int | None,
    *,
    family: str,
    tasks: list[TaskInstance],
    validator: str,
    budget_per_task: int = 20,
    min_solved_delta: int = 1,
    validation_label: str = "composition_validation",
    timestamp: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    skill = store.get(skill_id, version)
    _assert_validation_tasks(tasks, validation_label, family=family, skill=skill)
    if skill.content.get("skill_kind") != "composed":
        raise SkillSchemaError("validate_composed_on_tasks requires composed skill")
    composition = skill.content.get("composition") or {}
    components = composition.get("components", [])
    components_ok = True
    for comp in components:
        try:
            cskill = store.get(str(comp["skill_id"]), int(comp["version"]))
            if cskill.status != VALIDATED:
                components_ok = False
            if cskill.revision_checksum_value != comp.get("revision_checksum"):
                components_ok = False
        except Exception:  # noqa: BLE001
            components_ok = False
    base = evaluate_plan_on_tasks(
        family=family, tasks=tasks, implementations=[], budget_per_task=budget_per_task
    )
    cand = evaluate_plan_on_tasks(
        family=family,
        tasks=tasks,
        implementations=plan_for_skills([skill]),
        budget_per_task=budget_per_task,
    )
    metrics = _evaluation_metrics(base, cand)
    solved_improved = cand["tasks_solved"] - base["tasks_solved"] >= min_solved_delta
    cost_improved = (
        cand["tasks_solved"] >= base["tasks_solved"]
        and base["tasks_solved"] > 0
        and base["evals_used"] > 0
        and cand["evals_used"] <= 0.90 * base["evals_used"]
    )
    tests = [
        {
            "name": "validation_tasks_present",
            "passed": len(tasks) >= 2,
            "detail": f"n={len(tasks)}",
        },
        {
            "name": "disjoint_validation_split",
            "passed": True,
            "detail": f"label={validation_label}; fresh validation seeds; disjoint from generation tasks",
        },
        {"name": "components_validated_and_unchanged", "passed": components_ok},
        {
            "name": "no_regression",
            "passed": cand["tasks_solved"] >= base["tasks_solved"],
            "baseline": base["tasks_solved"],
            "candidate": cand["tasks_solved"],
        },
        {
            "name": "improvement_or_material_cost_reduction",
            "passed": bool(solved_improved or cost_improved),
            "solved_delta": cand["tasks_solved"] - base["tasks_solved"],
            "evals_saved": base["evals_used"] - cand["evals_used"],
            "material_cost_threshold_fraction": 0.10,
        },
        {
            "name": "budget_respected",
            "passed": bool(base["budget_respected"] and cand["budget_respected"]),
            "max_evals": cand["max_evals"],
            "skill_evals_used": cand["evals_used"],
        },
    ]
    evidence_refs = [
        f"{validation_label}:{skill_id}:v{skill.version}:budget={budget_per_task}",
        *[f"{validation_label}:{t.task_id}" for t in tasks],
    ]
    notes = (
        f"Independent composed-skill validation on {len(tasks)} tasks; "
        f"baseline={base['tasks_solved']}/{len(tasks)} composed={cand['tasks_solved']}/{len(tasks)}."
    )
    return apply_validation(
        store,
        skill_id,
        version,
        validator=validator,
        tests=tests,
        evidence_refs=evidence_refs,
        metrics=metrics,
        validation_tasks=[t.task_id for t in tasks],
        notes=notes,
        timestamp=timestamp,
    )


def validate_skill_on_tasks(
    store: SkillStore,
    skill_id: str,
    version: int | None = None,
    *,
    family: str,
    tasks: list[TaskInstance],
    validator: str,
    budget_per_task: int = 20,
    validation_label: str = "validation",
    min_solved_delta: int = 1,
    timestamp: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    skill = store.get(skill_id, version)
    kind = skill.content.get("skill_kind")
    if kind == "negative_knowledge":
        return validate_negative_on_tasks(
            store,
            skill_id,
            version,
            family=family,
            tasks=tasks,
            validator=validator,
            budget_per_task=budget_per_task,
            validation_label=validation_label,
            timestamp=timestamp,
        )
    if kind == "composed":
        return validate_composed_on_tasks(
            store,
            skill_id,
            version,
            family=family,
            tasks=tasks,
            validator=validator,
            budget_per_task=budget_per_task,
            min_solved_delta=min_solved_delta,
            validation_label=validation_label,
            timestamp=timestamp,
        )
    return validate_positive_on_tasks(
        store,
        skill_id,
        version,
        family=family,
        tasks=tasks,
        validator=validator,
        budget_per_task=budget_per_task,
        validation_label=validation_label,
        min_solved_delta=min_solved_delta,
        timestamp=timestamp,
    )
