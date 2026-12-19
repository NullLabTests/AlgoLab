"""Structured, versioned skill model and strict validation.

Lifecycle states are fixed: PROPOSED, VALIDATING, VALIDATED, RETIRED, REJECTED.
Immutable revision content is stored separately from lifecycle/validation
events; a full Skill view is reconstructed from both.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any, cast

from .errors import InvalidTransitionError, SkillSchemaError
from .provenance import canonical_json

SKILL_SCHEMA_VERSION = "adaptive-skill/1.0"

PROPOSED = "PROPOSED"
VALIDATING = "VALIDATING"
VALIDATED = "VALIDATED"
RETIRED = "RETIRED"
REJECTED = "REJECTED"

STATUSES: tuple[str, ...] = (PROPOSED, VALIDATING, VALIDATED, RETIRED, REJECTED)
TERMINAL_STATUSES: frozenset[str] = frozenset({RETIRED, REJECTED})

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    PROPOSED: frozenset({VALIDATING, REJECTED}),
    VALIDATING: frozenset({VALIDATED, REJECTED}),
    VALIDATED: frozenset({RETIRED}),
    RETIRED: frozenset(),
    REJECTED: frozenset(),
}

SKILL_KINDS: tuple[str, ...] = ("technique", "negative_knowledge", "composed")
CONDITION_OPS: tuple[str, ...] = (
    "eq",
    "ne",
    "in",
    "not_in",
    "gt",
    "gte",
    "lt",
    "lte",
    "contains",
    "exists",
)
IMPLEMENTATION_KINDS: tuple[str, ...] = (
    "feature_priority",
    "affine_constraint_search",
    "negative_guard",
    "composed_plan",
)

_SKILL_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")
_VALIDATION_STATUSES = (VALIDATED, REJECTED)

# Content fields that define identity/revision semantics. Lifecycle fields are
# intentionally excluded: a transition never mutates revision content.
REVISION_FIELDS: tuple[str, ...] = (
    "schema_version",
    "skill_id",
    "version",
    "name",
    "description",
    "created_at",
    "source_experiment_ids",
    "source_protocol_ids",
    "generation",
    "observed_outcomes",
    "inferred_explanations",
    "preconditions",
    "applicability",
    "instructions",
    "implementation",
    "expected_benefits",
    "limitations",
    "failure_conditions",
    "dependencies",
    "evidence_refs",
    "skill_kind",
    "negative_knowledge",
    "composition",
    "change_summary",
)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SkillSchemaError(message)


def _require_str_list(value: Any, name: str, *, allow_empty: bool = True) -> list[str]:
    _require(isinstance(value, list), f"{name} must be a list")
    out: list[str] = []
    for item in value:
        _require(
            isinstance(item, str) and bool(item.strip()),
            f"{name} entries must be non-empty strings",
        )
        out.append(item)
    if not allow_empty:
        _require(bool(out), f"{name} must be non-empty")
    return out


def _validate_condition(cond: Any, name: str) -> dict[str, Any]:
    _require(isinstance(cond, dict), f"{name} entry must be an object")
    field_name = cond.get("field")
    op = cond.get("op")
    _require(isinstance(field_name, str) and bool(field_name), f"{name}.field required")
    _require(isinstance(op, str) and op in CONDITION_OPS, f"{name}.op invalid: {op!r}")
    if op != "exists":
        _require("value" in cond, f"{name}.value required for op {op}")
    return dict(cond)


def _validate_dependencies(value: Any) -> list[dict[str, Any]]:
    _require(isinstance(value, list), "dependencies must be a list")
    out: list[dict[str, Any]] = []
    for dep in value:
        _require(isinstance(dep, dict), "dependency must be an object")
        sid = dep.get("skill_id")
        _require(
            isinstance(sid, str) and bool(_SKILL_ID_RE.match(sid)),
            "dependency.skill_id invalid",
        )
        ver = dep.get("version")
        _require(
            ver is None
            or (isinstance(ver, int) and not isinstance(ver, bool) and ver >= 1),
            "dependency.version must be null or int >= 1",
        )
        out.append({"skill_id": sid, "version": ver})
    return out


def _validate_implementation(impl: Any, skill_kind: str) -> dict[str, Any] | None:
    if impl is None:
        return None
    _require(isinstance(impl, dict), "implementation must be an object or null")
    kind = impl.get("kind")
    _require(kind in IMPLEMENTATION_KINDS, f"unsupported implementation kind: {kind!r}")
    if kind == "feature_priority":
        _require(
            isinstance(impl.get("family"), str) and bool(impl["family"]),
            "feature_priority.family required",
        )
        weights = impl.get("weights")
        _require(
            isinstance(weights, dict) and len(weights) > 0,
            "feature_priority.weights must be non-empty object",
        )
        for k, v in weights.items():
            _require(
                isinstance(k, str) and bool(k),
                "feature_priority weight key must be string",
            )
            _require(
                isinstance(v, (int, float)) and not isinstance(v, bool),
                "feature_priority weight must be numeric",
            )
    elif kind == "affine_constraint_search":
        _require(
            isinstance(impl.get("family"), str) and bool(impl["family"]),
            "affine_constraint_search.family required",
        )
    elif kind == "negative_guard":
        family = impl.get("family")
        _require(
            isinstance(family, str) and bool(family), "negative_guard.family required"
        )
        technique = impl.get("forbidden_technique")
        _require(
            isinstance(technique, str) and bool(technique),
            "negative_guard.forbidden_technique required",
        )
    elif kind == "composed_plan":
        comps = impl.get("components")
        _require(
            isinstance(comps, list) and len(comps) > 0,
            "composed_plan.components non-empty list required",
        )
        for comp in comps:
            _require(isinstance(comp, dict), "composed component must be object")
            _require(
                isinstance(comp.get("skill_id"), str),
                "composed component skill_id required",
            )
            _require(
                isinstance(comp.get("implementation"), dict),
                "composed component implementation required",
            )
            _validate_implementation(comp["implementation"], "component")
        _require(
            isinstance(impl.get("guards", []), list),
            "composed_plan.guards must be list",
        )
    if skill_kind == "negative_knowledge":
        _require(
            kind == "negative_guard",
            "negative_knowledge skills require negative_guard implementation",
        )
    elif skill_kind == "composed":
        _require(
            kind == "composed_plan",
            "composed skills require composed_plan implementation",
        )
    elif skill_kind == "technique":
        _require(
            kind in ("feature_priority", "affine_constraint_search"),
            "technique skills require feature_priority or affine_constraint_search implementation",
        )
    return cast(dict[str, Any], impl)


def validate_revision_content(content: dict[str, Any]) -> None:
    """Strict validation of immutable revision content."""
    _require(isinstance(content, dict), "skill content must be an object")
    allowed_fields = set(REVISION_FIELDS) | {"revision_checksum"}
    unknown = sorted(set(content) - allowed_fields)
    _require(not unknown, f"unknown top-level fields: {unknown}")
    _require(
        content.get("schema_version") == SKILL_SCHEMA_VERSION,
        f"schema_version must be {SKILL_SCHEMA_VERSION!r}",
    )
    sid = content.get("skill_id")
    _require(
        isinstance(sid, str) and bool(_SKILL_ID_RE.match(sid)),
        "skill_id must match safe identifier pattern",
    )
    version = content.get("version")
    _require(
        isinstance(version, int) and not isinstance(version, bool) and version >= 1,
        "version must be int >= 1",
    )
    for key in ("name", "description", "created_at", "change_summary"):
        val = content.get(key)
        _require(
            isinstance(val, str) and bool(val.strip()),
            f"{key} must be non-empty string",
        )
    _require_str_list(content.get("source_experiment_ids"), "source_experiment_ids")
    _require_str_list(content.get("source_protocol_ids"), "source_protocol_ids")
    generation_raw = content.get("generation")
    _require(isinstance(generation_raw, dict), "generation must be object")
    generation = cast(dict[str, Any], generation_raw)
    _require(
        isinstance(generation.get("generator"), str) and bool(generation["generator"]),
        "generation.generator required",
    )
    _require_str_list(
        generation.get("generation_evidence_refs"),
        "generation.generation_evidence_refs",
    )
    _require(
        isinstance(content.get("observed_outcomes"), list),
        "observed_outcomes must be list",
    )
    for obs in content["observed_outcomes"]:
        _require(isinstance(obs, dict), "observed_outcomes entries must be objects")
    _require_str_list(content.get("inferred_explanations"), "inferred_explanations")
    preconditions_raw = content.get("preconditions")
    _require(isinstance(preconditions_raw, list), "preconditions must be list")
    for i, cond in enumerate(cast(list[Any], preconditions_raw)):
        _validate_condition(cond, f"preconditions[{i}]")
    applicability_raw = content.get("applicability")
    _require(isinstance(applicability_raw, dict), "applicability must be object")
    applicability = cast(dict[str, Any], applicability_raw)
    for key in ("task_families", "algorithm_classes", "tags"):
        vals = applicability.get(key, [])
        _require_str_list(vals, f"applicability.{key}")
    _require(
        isinstance(applicability.get("features", {}), dict),
        "applicability.features must be object",
    )
    instructions = _require_str_list(
        content.get("instructions"), "instructions", allow_empty=False
    )
    _require(len(instructions) > 0, "instructions non-empty required")
    _require_str_list(content.get("expected_benefits"), "expected_benefits")
    _require_str_list(content.get("limitations"), "limitations")
    failure_conditions_raw = content.get("failure_conditions")
    _require(
        isinstance(failure_conditions_raw, list), "failure_conditions must be list"
    )
    for i, cond in enumerate(cast(list[Any], failure_conditions_raw)):
        _validate_condition(cond, f"failure_conditions[{i}]")
    deps = _validate_dependencies(content.get("dependencies"))
    for dep in deps:
        _require(not (dep["skill_id"] == sid), "skill cannot depend on itself")
    evidence_refs = _require_str_list(
        content.get("evidence_refs"), "evidence_refs", allow_empty=False
    )
    _require(len(evidence_refs) > 0, "evidence_refs required")
    skill_kind = content.get("skill_kind")
    _require(skill_kind in SKILL_KINDS, f"skill_kind invalid: {skill_kind!r}")
    _validate_implementation(content.get("implementation"), str(skill_kind))
    negative = content.get("negative_knowledge")
    if skill_kind == "negative_knowledge":
        _require(
            isinstance(negative, dict),
            "negative_knowledge object required for negative skills",
        )
        neg = cast(dict[str, Any], negative)
        neg_conditions = neg.get("conditions")
        _require(
            isinstance(neg_conditions, list) and len(neg_conditions) > 0,
            "negative_knowledge.conditions non-empty",
        )
        for i, cond in enumerate(cast(list[Any], neg_conditions)):
            _validate_condition(cond, f"negative_knowledge.conditions[{i}]")
        neg_observations = neg.get("observations")
        _require(
            isinstance(neg_observations, list) and len(neg_observations) > 0,
            "negative_knowledge.observations non-empty",
        )
        _require_str_list(
            neg.get("evidence_refs"),
            "negative_knowledge.evidence_refs",
            allow_empty=False,
        )
        _require(
            isinstance(neg.get("recommendation"), str)
            and bool(neg["recommendation"]),
            "negative_knowledge.recommendation required",
        )
    else:
        _require(
            negative is None, "negative_knowledge must be null for non-negative skills"
        )
    composition = content.get("composition")
    if skill_kind == "composed":
        _require(
            isinstance(composition, dict),
            "composition provenance object required for composed skills",
        )
        comp_obj = cast(dict[str, Any], composition)
        comps = comp_obj.get("components")
        _require(
            isinstance(comps, list) and len(comps) >= 1,
            "composition.components non-empty",
        )
        for comp in cast(list[Any], comps):
            _require(isinstance(comp, dict), "composition component must be object")
            _require(
                isinstance(comp.get("skill_id"), str),
                "composition component skill_id required",
            )
            _require(
                isinstance(comp.get("version"), int) and comp["version"] >= 1,
                "composition component version required",
            )
            _require(
                isinstance(comp.get("revision_checksum"), str),
                "composition component checksum required",
            )
        _require(
            isinstance(comp_obj.get("merge_decisions"), list),
            "composition.merge_decisions list required",
        )
    else:
        _require(
            composition is None, "composition must be null for non-composed skills"
        )


def revision_checksum(content: dict[str, Any]) -> str:
    payload = {k: content.get(k) for k in REVISION_FIELDS}
    # Timestamps are recorded for audit but excluded from the semantic revision
    # checksum so identical skill content has a stable identity across runs.
    payload.pop("created_at", None)
    generation = payload.get("generation")
    if isinstance(generation, dict):
        gen_copy = dict(generation)
        gen_copy.pop("generated_at", None)
        payload["generation"] = gen_copy
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def validate_lifecycle_transition(before: str, after: str) -> None:
    if before not in STATUSES or after not in STATUSES:
        raise InvalidTransitionError(
            f"unknown lifecycle state: {before!r} -> {after!r}"
        )
    if after not in ALLOWED_TRANSITIONS[before]:
        raise InvalidTransitionError(f"transition not allowed: {before} -> {after}")


def validate_validation_record(record: dict[str, Any]) -> None:
    _require(isinstance(record, dict), "validation record must be object")
    for key in ("validation_id", "validator", "validated_at", "notes"):
        _require(
            isinstance(record.get(key), str) and bool(record[key].strip()),
            f"validation.{key} required",
        )
    _require(
        record.get("status") in _VALIDATION_STATUSES,
        "validation.status must be VALIDATED or REJECTED",
    )
    _require(
        isinstance(record.get("independent"), bool),
        "validation.independent must be bool",
    )
    tests_raw = record.get("tests")
    _require(
        isinstance(tests_raw, list) and len(tests_raw) > 0,
        "validation.tests non-empty required",
    )
    tests = cast(list[Any], tests_raw)
    for test in tests:
        _require(isinstance(test, dict), "validation test must be object")
        _require(
            isinstance(test.get("name"), str) and bool(test["name"]),
            "validation test.name required",
        )
        _require(
            isinstance(test.get("passed"), bool), "validation test.passed bool required"
        )
    all_passed = all(t["passed"] for t in tests)
    expected_status = VALIDATED if all_passed else REJECTED
    _require(
        record.get("status") == expected_status,
        f"validation.status {record.get('status')!r} inconsistent with tests (expected {expected_status})",
    )
    _require_str_list(
        record.get("evidence_refs"), "validation.evidence_refs", allow_empty=False
    )
    _require(
        isinstance(record.get("metrics"), dict), "validation.metrics object required"
    )
    _require(
        isinstance(record.get("validation_tasks"), list),
        "validation.validation_tasks list required",
    )
    _require(
        "stage" not in record or record["stage"] == "validation",
        "validation record stage must be validation",
    )


def get_field(context: dict[str, Any], path: str) -> Any:
    cur: Any = context
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def evaluate_condition(cond: dict[str, Any], context: dict[str, Any]) -> bool:
    field_name = str(cond["field"])
    op = str(cond["op"])
    actual = get_field(context, field_name)
    expected = cond.get("value")
    if op == "exists":
        return actual is not None
    if op == "eq":
        return bool(actual == expected)
    if op == "ne":
        return bool(actual != expected)
    if op == "in":
        return isinstance(expected, list) and actual in expected
    if op == "not_in":
        return isinstance(expected, list) and actual not in expected
    if op == "contains":
        if isinstance(actual, (list, tuple, set, str)):
            return expected in actual
        return False
    try:
        if op == "gt":
            return bool(actual is not None and actual > expected)
        if op == "gte":
            return bool(actual is not None and actual >= expected)
        if op == "lt":
            return bool(actual is not None and actual < expected)
        if op == "lte":
            return bool(actual is not None and actual <= expected)
    except TypeError:
        return False
    return False


def preconditions_hold(
    conditions: list[dict[str, Any]], context: dict[str, Any]
) -> tuple[bool, str | None]:
    for cond in conditions:
        if not evaluate_condition(cond, context):
            return False, f"precondition_failed:{cond.get('field')}:{cond.get('op')}"
    return True, None


def failure_condition_matches(
    conditions: list[dict[str, Any]], context: dict[str, Any]
) -> str | None:
    for cond in conditions:
        if evaluate_condition(cond, context):
            return f"failure_condition_matched:{cond.get('field')}:{cond.get('op')}"
    return None


@dataclass
class Skill:
    """Full read-only view of one skill version."""

    content: dict[str, Any]
    status: str = PROPOSED
    validation_history: list[dict[str, Any]] = field(default_factory=list)
    lifecycle_history: list[dict[str, Any]] = field(default_factory=list)
    version_history: list[dict[str, Any]] = field(default_factory=list)
    updated_at: str | None = None

    @property
    def skill_id(self) -> str:
        return str(self.content["skill_id"])

    @property
    def version(self) -> int:
        return int(self.content["version"])

    @property
    def ref(self) -> dict[str, Any]:
        return {"skill_id": self.skill_id, "version": self.version}

    @property
    def revision_checksum_value(self) -> str:
        return str(self.content.get("revision_checksum", ""))

    def to_dict(self) -> dict[str, Any]:
        out = dict(self.content)
        out.update(
            {
                "status": self.status,
                "validation_history": [dict(v) for v in self.validation_history],
                "lifecycle_history": [dict(v) for v in self.lifecycle_history],
                "version_history": [dict(v) for v in self.version_history],
                "updated_at": self.updated_at or self.content.get("created_at"),
            }
        )
        return out
