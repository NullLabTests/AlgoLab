"""Pre-experiment skill retrieval with explicit decisions and provenance."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from algolab.util import utc_now

from .errors import LeakageError, SkillNotFoundError
from .models import (
    VALIDATED,
    evaluate_condition,
    failure_condition_matches,
    preconditions_hold,
)
from .provenance import canonical_json
from .store import SkillStore


@dataclass(frozen=True)
class RetrievalPolicy:
    allowed_statuses: tuple[str, ...] = (VALIDATED,)
    trusted: bool = True
    include_positive: bool = True
    include_negative: bool = True
    include_composed: bool = True
    max_selected: int = 3
    min_score: float = 0.0
    require_validated_dependencies: bool = True


@dataclass
class RetrievalResult:
    retrieval_id: str
    query: dict[str, Any]
    trusted: bool
    considered: list[dict[str, Any]] = field(default_factory=list)
    selected: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    combined: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "retrieval_id": self.retrieval_id,
            "query": self.query,
            "trusted": self.trusted,
            "considered": self.considered,
            "selected": self.selected,
            "rejected": self.rejected,
            "warnings": self.warnings,
            "combined": self.combined,
        }


def _skill_summary(skill: Any) -> dict[str, Any]:
    c = skill.content
    return {
        "skill_id": skill.skill_id,
        "version": skill.version,
        "status": skill.status,
        "name": c.get("name"),
        "skill_kind": c.get("skill_kind"),
        "revision_checksum": skill.revision_checksum_value,
        "instructions": list(c.get("instructions", [])),
        "evidence_refs": list(c.get("evidence_refs", [])),
        "limitations": list(c.get("limitations", [])),
        "applicability": dict(c.get("applicability", {})),
        "failure_conditions": list(c.get("failure_conditions", [])),
        "validation_metrics": (
            dict(skill.validation_history[-1].get("metrics", {}))
            if skill.validation_history
            else {}
        ),
    }


def _check_context_no_holdout(task_context: dict[str, Any]) -> None:
    if not isinstance(task_context, dict):
        raise ValueError("task_context must be object")
    if task_context.get("split") == "holdout" or "holdout" in str(task_context).lower():
        raise LeakageError("retrieval context must not contain holdout task/label data")
    if "examples" in task_context:
        raise LeakageError("retrieval context must not include task examples")


def _dependency_ok(
    store: SkillStore, skill: Any, require_validated: bool
) -> tuple[bool, str]:
    for dep in skill.content.get("dependencies", []):
        try:
            target = store.get(str(dep["skill_id"]), dep.get("version"))
        except SkillNotFoundError:
            return False, f"dependency_missing:{dep['skill_id']}"
        if require_validated and target.status != VALIDATED:
            return False, f"dependency_unvalidated:{dep['skill_id']}"
    return True, ""


def _score_skill(
    skill: Any, family: str | None
) -> tuple[float, dict[str, Any], str | None]:
    c = skill.content
    applicability = c.get("applicability") or {}
    families = list(applicability.get("task_families", []))
    if families and (family is None or family not in families):
        return 0.0, {}, "applicability_task_family_mismatch"
    score = 1.0
    rationale: dict[str, Any] = {
        "base": 1.0,
        "family_match": bool(families and family in families),
    }
    validation = skill.validation_history[-1] if skill.validation_history else {}
    metrics = validation.get("metrics", {})
    if c.get("skill_kind") == "negative_knowledge":
        failure_rate = float(metrics.get("observed_failure_rate", 0.0))
        score += 0.5 * max(0.0, min(1.0, failure_rate))
        rationale["negative_failure_rate"] = failure_rate
    else:
        delta = float(metrics.get("solved_delta", 0.0))
        total = max(1.0, float(metrics.get("tasks_total", 1.0)))
        delta_rate = max(0.0, delta / total)
        evals_saved = float(metrics.get("evals_saved", 0.0))
        score += min(1.0, delta_rate) + (0.05 if evals_saved > 0 else 0.0)
        rationale["validated_solved_delta_rate"] = delta_rate
        rationale["evals_saved"] = evals_saved
        if c.get("skill_kind") == "composed":
            score += 0.05
            rationale["composed_preference"] = 0.05
    return score, rationale, None


def retrieve_skills(
    store: SkillStore,
    task_context: dict[str, Any],
    *,
    policy: RetrievalPolicy | None = None,
    record_provenance: bool = True,
    timestamp: str | None = None,
) -> RetrievalResult:
    policy = policy or RetrievalPolicy()
    if policy.trusted and any(s != VALIDATED for s in policy.allowed_statuses):
        raise ValueError("trusted retrieval allows only VALIDATED skills")
    if policy.max_selected < 1:
        raise ValueError("max_selected must be >= 1")
    _check_context_no_holdout(task_context)
    query = dict(task_context)
    family = (
        query.get("task_family") if isinstance(query.get("task_family"), str) else None
    )
    algorithm_class = query.get("algorithm_class")
    tags = set(query.get("tags", [])) if isinstance(query.get("tags"), list) else set()
    considered: list[dict[str, Any]] = []
    eligible: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    # Choose, for each skill ID, the newest revision allowed by the policy
    # (falling back to the newest revision so its rejection is recorded). This
    # keeps an older immutable VALIDATED revision usable when a newer revision
    # is still unvalidated, without hiding any revision from consideration.
    by_skill: dict[str, list[Any]] = {}
    for candidate in store.list_skills(latest_only=False):
        by_skill.setdefault(candidate.skill_id, []).append(candidate)
    chosen_versions: list[Any] = []
    for sid in sorted(by_skill):
        versions = sorted(by_skill[sid], key=lambda s: s.version)
        allowed = [s for s in versions if s.status in policy.allowed_statuses]
        chosen = allowed[-1] if allowed else versions[-1]
        chosen_versions.append(chosen)
        for other in versions:
            considered.append(
                {
                    "skill_id": other.skill_id,
                    "version": other.version,
                    "status": other.status,
                    "skill_kind": other.content.get("skill_kind"),
                    "revision_checksum": other.revision_checksum_value,
                }
            )
            if other is chosen:
                continue
            reason = (
                "superseded_by_newer_allowed_version"
                if other.version < chosen.version
                else "newer_version_not_allowed_by_policy"
            )
            rejected.append({**_skill_summary(other), "reason": reason, "score": None})
    for skill in chosen_versions:
        summary = _skill_summary(skill)
        c = skill.content
        kind = str(c.get("skill_kind"))
        is_negative = kind == "negative_knowledge"

        def reject(
            reason: str,
            score: float | None = None,
            _summary: dict[str, Any] = summary,
        ) -> None:
            rejected.append({**_summary, "reason": reason, "score": score})

        if skill.status not in policy.allowed_statuses:
            reject(f"status_not_allowed:{skill.status}")
            continue
        if is_negative and not policy.include_negative:
            reject("negative_skills_excluded")
            continue
        if not is_negative and kind == "composed" and not policy.include_composed:
            reject("composed_skills_excluded")
            continue
        if not is_negative and kind == "technique" and not policy.include_positive:
            reject("positive_skills_excluded")
            continue
        if kind == "composed" and not policy.include_positive:
            reject("positive_skills_excluded")
            continue
        deps_ok, dep_reason = _dependency_ok(
            store, skill, policy.require_validated_dependencies
        )
        if not deps_ok:
            reject(dep_reason)
            continue
        applicability = c.get("applicability") or {}
        alg_classes = applicability.get("algorithm_classes", [])
        if alg_classes and algorithm_class not in alg_classes:
            reject("applicability_algorithm_class_mismatch")
            continue
        skill_tags = set(applicability.get("tags", []))
        if skill_tags and not (skill_tags & tags):
            reject("applicability_tags_mismatch")
            continue
        skill_features = applicability.get("features") or {}
        if skill_features:
            raw_query_features = query.get("features")
            query_features: dict[str, Any] = (
                raw_query_features if isinstance(raw_query_features, dict) else {}
            )
            if not isinstance(skill_features, dict) or any(
                query_features.get(key) != expected
                for key, expected in skill_features.items()
            ):
                reject("applicability_features_mismatch")
                continue
        pre_ok, pre_reason = preconditions_hold(c.get("preconditions", []), query)
        if not pre_ok:
            reject(pre_reason or "precondition_failed")
            continue
        fail_reason = failure_condition_matches(c.get("failure_conditions", []), query)
        if fail_reason:
            reject(fail_reason)
            continue
        if is_negative:
            neg_conditions = (c.get("negative_knowledge") or {}).get("conditions", [])
            if neg_conditions and not all(
                evaluate_condition(cond, query) for cond in neg_conditions
            ):
                reject("negative_conditions_not_matched")
                continue
        score, rationale, skip_reason = _score_skill(skill, family)
        if skip_reason:
            reject(skip_reason, score)
            continue
        if score < policy.min_score:
            reject("below_min_score", score)
            continue
        entry = {**summary, "score": score, "score_rationale": rationale}
        eligible.append(entry)

    eligible.sort(
        key=lambda e: (-float(e["score"]), str(e["skill_id"]), int(e["version"]))
    )
    selected: list[dict[str, Any]] = []
    selected_refs: set[tuple[str, int]] = set()
    for entry in eligible:
        if len(selected) >= policy.max_selected:
            rejected.append({**entry, "reason": "not_selected_cap"})
            continue
        skill = store.get(entry["skill_id"], entry["version"])
        # A selected composed skill supersedes its components (avoid double-applying).
        superseded = False
        for sel in selected:
            if sel.get("skill_kind") == "composed":
                comps = {
                    (str(comp["skill_id"]), int(comp["version"]))
                    for comp in (
                        (
                            store.get(sel["skill_id"], sel["version"]).content.get(
                                "composition"
                            )
                            or {}
                        ).get("components", [])
                    )
                }
                if (skill.skill_id, skill.version) in comps:
                    superseded = True
                    rejected.append(
                        {**entry, "reason": "superseded_by_selected_composed_skill"}
                    )
                    break
        if superseded:
            continue
        selected.append(entry)
        selected_refs.add((skill.skill_id, skill.version))
    # If a composed skill is selected after a component, remove superseded component.
    if len(selected) > 1:
        composed = [s for s in selected if s.get("skill_kind") == "composed"]
        if composed:
            sup_refs: set[tuple[str, int]] = set()
            for comp_skill in composed:
                full = store.get(comp_skill["skill_id"], comp_skill["version"])
                for comp in (full.content.get("composition") or {}).get(
                    "components", []
                ):
                    sup_refs.add((str(comp["skill_id"]), int(comp["version"])))
            kept: list[dict[str, Any]] = []
            for entry in selected:
                ref = (str(entry["skill_id"]), int(entry["version"]))
                if ref in sup_refs and entry.get("skill_kind") != "composed":
                    rejected.append(
                        {**entry, "reason": "superseded_by_selected_composed_skill"}
                    )
                else:
                    kept.append(entry)
            selected = kept
    # Surface negative-knowledge warnings for selected guards and for negative
    # components bundled inside selected composed skills.
    for entry in selected:
        skill = store.get(entry["skill_id"], entry["version"])
        if skill.content.get("skill_kind") == "negative_knowledge":
            warnings.append(
                {
                    "skill_id": entry["skill_id"],
                    "version": entry["version"],
                    "recommendation": (
                        skill.content.get("negative_knowledge") or {}
                    ).get("recommendation"),
                    "conditions": (skill.content.get("negative_knowledge") or {}).get(
                        "conditions", []
                    ),
                    "evidence_refs": entry["evidence_refs"],
                }
            )
        elif skill.content.get("skill_kind") == "composed":
            for comp in (skill.content.get("composition") or {}).get("components", []):
                cskill = store.get(str(comp["skill_id"]), int(comp["version"]))
                if cskill.content.get("skill_kind") == "negative_knowledge":
                    warnings.append(
                        {
                            "skill_id": cskill.skill_id,
                            "version": cskill.version,
                            "component_of": skill.skill_id,
                            "recommendation": (
                                cskill.content.get("negative_knowledge") or {}
                            ).get("recommendation"),
                            "conditions": (
                                cskill.content.get("negative_knowledge") or {}
                            ).get("conditions", []),
                            "evidence_refs": cskill.content.get("evidence_refs", []),
                        }
                    )
    # Record which selected skills are intended to be combined into a plan:
    # a multi-skill selection, or the validated components of a selected
    # composed skill (single-skill selections need no combination).
    combined: list[dict[str, Any]] = []
    if len(selected) > 1:
        for entry in selected:
            combined.append(
                {
                    "skill_id": entry["skill_id"],
                    "version": entry["version"],
                    "role": entry.get("skill_kind"),
                }
            )
    elif len(selected) == 1 and selected[0].get("skill_kind") == "composed":
        full = store.get(selected[0]["skill_id"], selected[0]["version"])
        for comp in (full.content.get("composition") or {}).get("components", []):
            combined.append(
                {
                    "skill_id": comp["skill_id"],
                    "version": comp["version"],
                    "role": comp.get("role"),
                    "component_of": full.skill_id,
                }
            )
    ts = timestamp or utc_now()
    raw = {
        "query": query,
        "selected": [(s["skill_id"], s["version"]) for s in selected],
        "policy": {
            "allowed_statuses": list(policy.allowed_statuses),
            "trusted": policy.trusted,
            "include_positive": policy.include_positive,
            "include_negative": policy.include_negative,
            "include_composed": policy.include_composed,
            "max_selected": policy.max_selected,
        },
    }
    retrieval_id = (
        "ret_" + hashlib.sha256(canonical_json(raw).encode("utf-8")).hexdigest()[:16]
    )
    result = RetrievalResult(
        retrieval_id=retrieval_id,
        query=query,
        trusted=policy.trusted,
        considered=considered,
        selected=selected,
        rejected=rejected,
        warnings=warnings,
        combined=combined,
    )
    if record_provenance:
        store.append_provenance(
            {
                "stage": "retrieval",
                "retrieval_id": retrieval_id,
                "query": query,
                "trusted": policy.trusted,
                "policy": {
                    "allowed_statuses": list(policy.allowed_statuses),
                    "include_positive": policy.include_positive,
                    "include_negative": policy.include_negative,
                    "include_composed": policy.include_composed,
                    "max_selected": policy.max_selected,
                    "min_score": policy.min_score,
                },
                "considered": result.considered,
                "selected": result.selected,
                "rejected": result.rejected,
                "warnings": result.warnings,
                "combined": result.combined,
                "timestamp": ts,
            }
        )
    return result
