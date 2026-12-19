"""Safe, provenance-preserving skill composition.

Composition resolves dependencies with bounded recursion and explicit cycle
detection, merges only declarative implementations, records every merge
decision, and always creates a PROPOSED skill that must be independently
validated before use.
"""

from __future__ import annotations

import hashlib
from typing import Any

from algolab.util import utc_now

from .errors import (
    CompositionLimitError,
    DependencyCycleError,
    SkillSchemaError,
)
from .models import SKILL_SCHEMA_VERSION, VALIDATED
from .provenance import canonical_json
from .store import SkillStore

MAX_COMPOSITION_DEPTH = 8
MAX_COMPOSITION_NODES = 32


def _resolve_ref(store: SkillStore, ref: dict[str, Any] | Any) -> Any:
    if hasattr(ref, "skill_id"):
        return ref
    if isinstance(ref, dict):
        sid = ref.get("skill_id")
        if not isinstance(sid, str):
            raise SkillSchemaError("skill reference requires skill_id")
        return store.get(sid, ref.get("version"))
    raise SkillSchemaError("invalid skill reference")


def _collect(
    store: SkillStore,
    skill: Any,
    *,
    depth: int,
    visiting: set[str],
    nodes: dict[tuple[str, int], Any],
    top_refs: list[dict[str, Any]],
    allow_unvalidated: bool = False,
) -> None:
    if depth > MAX_COMPOSITION_DEPTH:
        raise CompositionLimitError("composition depth limit exceeded")
    if not allow_unvalidated and skill.status != VALIDATED:
        raise SkillSchemaError(
            f"cannot compose non-validated skill {skill.skill_id} v{skill.version} ({skill.status})"
        )
    ref = (skill.skill_id, skill.version)
    if skill.skill_id in visiting:
        raise DependencyCycleError(
            f"composition dependency cycle involving {skill.skill_id}"
        )
    if len(nodes) >= MAX_COMPOSITION_NODES and ref not in nodes:
        raise CompositionLimitError("composition node limit exceeded")
    if ref in nodes:
        return
    visiting.add(skill.skill_id)
    nodes[ref] = skill
    # First dependencies, then flattened composed components.
    for dep in skill.content.get("dependencies", []):
        target = store.get(str(dep["skill_id"]), dep.get("version"))
        _collect(
            store,
            target,
            depth=depth + 1,
            visiting=visiting,
            nodes=nodes,
            top_refs=top_refs,
            allow_unvalidated=allow_unvalidated,
        )
    if skill.content.get("skill_kind") == "composed":
        for comp in (skill.content.get("composition") or {}).get("components", []):
            target = store.get(str(comp["skill_id"]), int(comp["version"]))
            if target.revision_checksum_value != comp.get("revision_checksum"):
                raise SkillSchemaError(
                    f"composed component checksum mismatch for {comp['skill_id']}"
                )
            _collect(
                store,
                target,
                depth=depth + 1,
                visiting=visiting,
                nodes=nodes,
                top_refs=top_refs,
                allow_unvalidated=allow_unvalidated,
            )
    visiting.remove(skill.skill_id)
    if skill.ref not in top_refs and depth == 0:
        top_refs.append(skill.ref)


def compose_skills(
    store: SkillStore,
    refs: list[dict[str, Any] | Any],
    *,
    name: str,
    description: str,
    skill_id: str | None = None,
    retrieval_id: str | None = None,
    generator: str = "composer/1.0",
    allow_unvalidated: bool = False,
    timestamp: str | None = None,
) -> Any:
    if not refs:
        raise SkillSchemaError("composition requires at least one skill reference")
    if not name.strip() or not description.strip():
        raise SkillSchemaError("composition name and description required")
    resolved = [_resolve_ref(store, ref) for ref in refs]
    for skill in resolved:
        if not allow_unvalidated and skill.status != VALIDATED:
            raise SkillSchemaError(
                f"cannot compose non-validated skill {skill.skill_id} v{skill.version} ({skill.status})"
            )
    visiting: set[str] = set()
    nodes: dict[tuple[str, int], Any] = {}
    top_refs: list[dict[str, Any]] = []
    for skill in resolved:
        if skill.skill_id in visiting:
            raise DependencyCycleError(f"composition cycle involving {skill.skill_id}")
        nodes[(skill.skill_id, skill.version)] = skill
        visiting.add(skill.skill_id)
        for dep in skill.content.get("dependencies", []):
            target = store.get(str(dep["skill_id"]), dep.get("version"))
            if not allow_unvalidated and target.status != VALIDATED:
                raise SkillSchemaError(
                    f"dependency not validated: {target.skill_id} v{target.version}"
                )
            _collect(
                store,
                target,
                depth=1,
                visiting=visiting,
                nodes=nodes,
                top_refs=top_refs,
                allow_unvalidated=allow_unvalidated,
            )
        if skill.content.get("skill_kind") == "composed":
            for comp in (skill.content.get("composition") or {}).get("components", []):
                target = store.get(str(comp["skill_id"]), int(comp["version"]))
                if target.revision_checksum_value != comp.get("revision_checksum"):
                    raise SkillSchemaError(
                        f"composed component checksum mismatch for {comp['skill_id']}"
                    )
                if not allow_unvalidated and target.status != VALIDATED:
                    raise SkillSchemaError(
                        f"dependency not validated: {target.skill_id} v{target.version}"
                    )
                _collect(
                    store,
                    target,
                    depth=1,
                    visiting=visiting,
                    nodes=nodes,
                    top_refs=top_refs,
                    allow_unvalidated=allow_unvalidated,
                )
        visiting.remove(skill.skill_id)
        if skill.ref not in top_refs:
            top_refs.append(skill.ref)
    ordered_nodes = [nodes[k] for k in sorted(nodes)]
    positive_families: set[str] = set()
    components: list[dict[str, Any]] = []
    guards: list[dict[str, Any]] = []
    merge_decisions: list[dict[str, Any]] = []
    feature_components = 0
    affine_components = 0
    for skill in ordered_nodes:
        c = skill.content
        kind = str(c.get("skill_kind"))
        impl = c.get("implementation")
        role = "negative" if kind == "negative_knowledge" else "positive"
        comp_record: dict[str, Any] = {
            "skill_id": skill.skill_id,
            "version": skill.version,
            "revision_checksum": skill.revision_checksum_value,
            "role": role,
            "skill_kind": kind,
            "evidence_refs": list(c.get("evidence_refs", [])),
        }
        components.append(comp_record)
        if isinstance(impl, dict):
            kind_impl = impl.get("kind")
            if kind_impl == "feature_priority":
                feature_components += 1
                positive_families.add(str(impl.get("family")))
                merge_decisions.append(
                    {
                        "decision": "retain_priority",
                        "skill_id": skill.skill_id,
                        "version": skill.version,
                        "detail": "feature_priority weights merged additively",
                    }
                )
            elif kind_impl == "affine_constraint_search":
                affine_components += 1
                positive_families.add(str(impl.get("family")))
                merge_decisions.append(
                    {
                        "decision": "retain_constraint_search",
                        "skill_id": skill.skill_id,
                        "version": skill.version,
                        "detail": "constraint candidates ordered before priority/base enumeration",
                    }
                )
            elif kind_impl == "negative_guard":
                guards.append(dict(impl))
                merge_decisions.append(
                    {
                        "decision": "retain_negative_guard",
                        "skill_id": skill.skill_id,
                        "version": skill.version,
                        "detail": f"guard forbids {impl.get('forbidden_technique')}",
                    }
                )
            elif kind_impl == "composed_plan":
                merge_decisions.append(
                    {
                        "decision": "flatten_nested_plan",
                        "skill_id": skill.skill_id,
                        "version": skill.version,
                        "detail": "nested composed implementation flattened",
                    }
                )
            else:
                raise SkillSchemaError(
                    f"unsupported implementation in composition: {kind_impl!r}"
                )
        else:
            merge_decisions.append(
                {
                    "decision": "instructions_only",
                    "skill_id": skill.skill_id,
                    "version": skill.version,
                    "detail": "skill has no executable implementation",
                }
            )
    if len(positive_families) > 1:
        raise SkillSchemaError(
            f"cannot compose skills from different families: {sorted(positive_families)}"
        )
    family = next(iter(positive_families), "*")
    if feature_components > 1:
        merge_decisions.append(
            {
                "decision": "sum_priority_weights",
                "detail": f"{feature_components} priority components merged additively",
            }
        )
    if affine_components and feature_components:
        merge_decisions.append(
            {
                "decision": "strategy_order",
                "detail": "affine constraint candidates precede priority ordering",
            }
        )
    composed_impl_components = []
    for comp in components:
        cskill = nodes[(str(comp["skill_id"]), int(comp["version"]))]
        impl = cskill.content.get("implementation")
        if isinstance(impl, dict):
            # Nested composed_plan nodes are flattened to their leaf components;
            # including both the nested plan and its leaves would double-apply
            # weights/guards in the engine. Provenance still lists all nodes.
            if impl.get("kind") == "composed_plan":
                continue
            composed_impl_components.append(
                {
                    "skill_id": cskill.skill_id,
                    "version": cskill.version,
                    "revision_checksum": cskill.revision_checksum_value,
                    "role": comp["role"],
                    "implementation": dict(impl),
                }
            )
    implementation = {
        "kind": "composed_plan",
        "family": family,
        "components": composed_impl_components,
        # Negative guards are already declared as negative-guard components;
        # leave the top-level guards list empty so flattening does not double-count.
        "guards": [],
    }
    ts = timestamp or utc_now()
    digest = hashlib.sha256(
        canonical_json(
            {
                "top_refs": top_refs,
                "name": name,
                "family": family,
                "components": components,
            }
        ).encode("utf-8")
    ).hexdigest()[:12]
    sid = skill_id or f"composed_{family}_{digest}"
    source_experiments: set[str] = set()
    source_protocols: set[str] = set()
    evidence_refs: set[str] = set()
    observed: list[dict[str, Any]] = []
    expected: list[str] = []
    limitations: list[str] = []
    instructions: list[str] = []
    failure_conditions: list[dict[str, Any]] = []
    preconditions: list[dict[str, Any]] = []
    for skill in ordered_nodes:
        c = skill.content
        source_experiments.update(c.get("source_experiment_ids", []))
        source_protocols.update(c.get("source_protocol_ids", []))
        evidence_refs.update(c.get("evidence_refs", []))
        for val in skill.validation_history:
            evidence_refs.update(val.get("evidence_refs", []))
            observed.append(
                {
                    "component": {"skill_id": skill.skill_id, "version": skill.version},
                    "validation_id": val.get("validation_id"),
                    "metrics": dict(val.get("metrics", {})),
                }
            )
        expected.extend(str(x) for x in c.get("expected_benefits", []))
        limitations.extend(str(x) for x in c.get("limitations", []))
        failure_conditions.extend(c.get("failure_conditions", []))
        preconditions.extend(c.get("preconditions", []))
        instructions.extend(
            f"[{skill.skill_id} v{skill.version}] {line}"
            for line in c.get("instructions", [])
        )
    limitations.append(
        "Composed skill requires independent validation on a fresh split before deployment."
    )
    applicability_sets: dict[str, list[set[str]]] = {
        "task_families": [],
        "algorithm_classes": [],
        "tags": [],
    }
    for skill in ordered_nodes:
        app = skill.content.get("applicability") or {}
        for key in applicability_sets:
            vals = set(app.get(key, []))
            if vals:
                applicability_sets[key].append(vals)

    def intersect(key: str) -> list[str]:
        groups = applicability_sets[key]
        if not groups:
            return []
        out = set.intersection(*groups)
        return sorted(out)

    applicability = {
        "task_families": intersect("task_families"),
        "algorithm_classes": intersect("algorithm_classes"),
        "tags": intersect("tags"),
        "features": {},
    }
    if family != "*" and not applicability["task_families"]:
        applicability["task_families"] = [family]
    deps = [
        {"skill_id": skill.skill_id, "version": skill.version}
        for skill in ordered_nodes
    ]
    composition = {
        "components": components,
        "merge_decisions": merge_decisions,
        "input_refs": top_refs,
        "dependency_closure": deps,
        "retrieval_id": retrieval_id,
        "depth_limit": MAX_COMPOSITION_DEPTH,
        "node_limit": MAX_COMPOSITION_NODES,
    }
    generation_refs = sorted(evidence_refs)
    draft: dict[str, Any] = {
        "schema_version": SKILL_SCHEMA_VERSION,
        "skill_id": sid,
        "name": name,
        "description": description,
        "created_at": ts,
        "source_experiment_ids": sorted(source_experiments),
        "source_protocol_ids": sorted(source_protocols),
        "generation": {
            "generator": generator,
            "generated_at": ts,
            "generation_evidence_refs": generation_refs,
            "composed_from": top_refs,
            "observed_vs_inferred_separated": True,
        },
        "observed_outcomes": observed,
        "inferred_explanations": [
            "Composed skill combines independently validated components; the expected benefit of "
            "the combination is inferred and must be independently validated on a fresh split.",
        ],
        "preconditions": preconditions,
        "applicability": applicability,
        "instructions": instructions,
        "implementation": implementation,
        "expected_benefits": list(dict.fromkeys(expected)),
        "limitations": list(dict.fromkeys(limitations)),
        "failure_conditions": failure_conditions,
        "dependencies": deps,
        "evidence_refs": generation_refs,
        "skill_kind": "composed",
        "negative_knowledge": None,
        "composition": composition,
        "change_summary": "composition of validated skills with provenance",
    }
    skill = store.create_version(draft, timestamp=ts)
    store.append_provenance(
        {
            "stage": "composition",
            "generator": generator,
            "retrieval_id": retrieval_id,
            "input_refs": top_refs,
            "dependency_closure": deps,
            "components": components,
            "merge_decisions": merge_decisions,
            "composed_skill": {
                "skill_id": skill.skill_id,
                "version": skill.version,
                "revision_checksum": skill.revision_checksum_value,
            },
            "evidence_refs": generation_refs,
            "timestamp": ts,
            "combined": [
                {"skill_id": c["skill_id"], "version": c["version"], "role": c["role"]}
                for c in components
            ],
        }
    )
    return skill
