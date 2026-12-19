"""Skill extraction from structured experiment evidence.

Extraction is deliberately conservative:

* observed outcomes and inferred explanations are stored in separate fields;
* extracted skills are always PROPOSED, never automatically validated;
* a record using multiple techniques without isolated attribution marks each
  proposal as confounded and records that limitation;
* failed observations may produce proposed negative knowledge, but never a
  validated negative skill;
* holdout-split evidence is rejected.
"""

from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Any

from algolab.collab_p246.tasks import (
    FAMILIES,
    FAMILY_BASE_SEEDS,
    HOLDOUT_COUNT,
    HOLDOUT_SEED_OFFSET,
    generate_suite,
)
from algolab.util import utc_now

from .engine import feature_weights_from_programs
from .errors import LeakageError, SkillSchemaError
from .models import SKILL_SCHEMA_VERSION
from .store import SkillStore


def _stable_skill_id(name: str, family: str | None, kind: str) -> str:
    raw = f"{name}|{family or '*'}|{kind}".encode()
    return "sk_" + hashlib.sha256(raw).hexdigest()[:12]


@lru_cache(maxsize=1)
def _holdout_markers() -> tuple[frozenset[str], frozenset[int]]:
    suite = generate_suite()
    holdout_ids = frozenset(
        task.task_id for family in FAMILIES for task in suite[family]["holdout"]
    )
    holdout_seeds = frozenset(
        FAMILY_BASE_SEEDS[family] + HOLDOUT_SEED_OFFSET + i
        for family in FAMILIES
        for i in range(HOLDOUT_COUNT)
    )
    return holdout_ids, holdout_seeds


def _contains_holdout(record: dict[str, Any]) -> bool:
    """Recursively reject nested holdout labels, task IDs, and seeds."""
    holdout_ids, holdout_seeds = _holdout_markers()

    def walk(obj: Any) -> bool:
        if isinstance(obj, dict):
            for key, value in obj.items():
                if "holdout" in str(key).lower():
                    return True
                if walk(value):
                    return True
            return False
        if isinstance(obj, (list, tuple, set)):
            return any(walk(item) for item in obj)
        if isinstance(obj, str):
            low = obj.lower()
            return "holdout" in low or obj in holdout_ids
        if isinstance(obj, int) and not isinstance(obj, bool):
            return obj in holdout_seeds
        return False

    return walk(record)


def _normalise_observed(observed: Any) -> list[dict[str, Any]]:
    if isinstance(observed, dict):
        return [dict(observed)]
    if isinstance(observed, list):
        out: list[dict[str, Any]] = []
        for item in observed:
            if not isinstance(item, dict):
                raise SkillSchemaError("observed entries must be objects")
            out.append(dict(item))
        if not out:
            raise SkillSchemaError("observed evidence must be non-empty")
        return out
    raise SkillSchemaError("observed evidence must be object or non-empty list")


def extract_skills(
    store: SkillStore,
    evidence_records: list[dict[str, Any]],
    *,
    generator: str = "extractor/1.0",
    timestamp: str | None = None,
) -> list[Any]:
    """Create PROPOSED skill versions from structured evidence records."""
    if not isinstance(evidence_records, list) or not evidence_records:
        raise SkillSchemaError("evidence_records must be a non-empty list")
    proposed: list[Any] = []
    for record in evidence_records:
        if not isinstance(record, dict):
            raise SkillSchemaError("evidence record must be object")
        if _contains_holdout(record):
            raise LeakageError("generation/extraction refused holdout evidence")
        for required in (
            "experiment_id",
            "protocol_id",
            "evidence_refs",
            "observed",
            "techniques",
        ):
            if required not in record:
                raise SkillSchemaError(f"evidence record missing {required}")
        refs = record.get("evidence_refs")
        if (
            not isinstance(refs, list)
            or not refs
            or not all(isinstance(r, str) and r for r in refs)
        ):
            raise SkillSchemaError("evidence_refs must be non-empty list of strings")
        sid_list = sorted(set(refs))
        techniques = record.get("techniques")
        if not isinstance(techniques, list) or not techniques:
            raise SkillSchemaError("techniques must be non-empty list")
        ts = timestamp or record.get("created_at") or utc_now()
        raw_task = record.get("task")
        task: dict[str, Any] = raw_task if isinstance(raw_task, dict) else {}
        family = task.get("family") if isinstance(task.get("family"), str) else None
        observed_list = _normalise_observed(record["observed"])
        confounded = len(techniques) > 1 and not bool(
            record.get("isolated_attribution", False)
        )
        base_inferred = record.get("inferred_explanations", [])
        if isinstance(base_inferred, str):
            base_inferred = [base_inferred]
        if not isinstance(base_inferred, list) or not all(
            isinstance(x, str) for x in base_inferred
        ):
            raise SkillSchemaError("inferred_explanations must be list of strings")
        for technique in techniques:
            if not isinstance(technique, dict):
                raise SkillSchemaError("technique entry must be object")
            name = technique.get("name")
            if not isinstance(name, str) or not name.strip():
                raise SkillSchemaError("technique.name required")
            kind = str(technique.get("skill_kind", "technique"))
            if kind not in ("technique", "negative_knowledge"):
                raise SkillSchemaError(f"extractor cannot create skill_kind {kind!r}")
            tech_family = technique.get("family") or family
            skill_id = str(
                technique.get("skill_id") or _stable_skill_id(name, tech_family, kind)
            )
            instructions = technique.get("instructions")
            if isinstance(instructions, str):
                instructions = [instructions]
            if not isinstance(instructions, list) or not instructions:
                if kind == "negative_knowledge":
                    instructions = [
                        str(
                            technique.get("recommendation")
                            or f"Avoid observed failure: {name}"
                        )
                    ]
                else:
                    instructions = [f"Apply observed technique: {name}"]
            inferred = list(base_inferred)
            inferred.append(
                "Technique effectiveness is inferred from the structured experiment observation; "
                "independent validation is required before deployment."
            )
            implementation = technique.get("implementation")
            if implementation is None and kind == "technique":
                successful = (
                    record["observed"].get("successful_programs")
                    if isinstance(record["observed"], dict)
                    else None
                )
                if isinstance(successful, list) and successful and tech_family:
                    weights = feature_weights_from_programs(
                        [p for p in successful if isinstance(p, dict)]
                    )
                    if weights:
                        implementation = {
                            "kind": "feature_priority",
                            "family": tech_family,
                            "weights": weights,
                            "derived_from": "frequency_of_observed_successful_programs",
                        }
                        inferred.append(
                            "Feature priority weights were inferred by counting features in observed "
                            "successful programs; this is associative evidence, not proof of causation."
                        )
            task_alg_class = task.get("algorithm_class")
            if isinstance(task_alg_class, list):
                default_alg_classes: list[Any] = task_alg_class
            elif task_alg_class:
                default_alg_classes = [task_alg_class]
            else:
                default_alg_classes = []
            applicability = technique.get("applicability") or {
                "task_families": [tech_family] if tech_family else [],
                "algorithm_classes": record.get(
                    "algorithm_classes", default_alg_classes
                ),
                "tags": record.get("tags", []),
                "features": record.get("features", {}),
            }
            limitations = [str(x) for x in technique.get("limitations", [])]
            if confounded:
                limitations.append(
                    f"Attribution confounded: {len(techniques)} techniques were used in experiment "
                    f"{record['experiment_id']} without isolated attribution."
                )
                inferred.append(
                    "No causal attribution to this technique alone is claimed because multiple "
                    "techniques co-occurred in the same experiment."
                )
            evidence_refs = list(sid_list)
            negative = None
            if kind == "negative_knowledge":
                neg_conditions = (
                    technique.get("negative_conditions")
                    or record.get("negative_conditions")
                    or [
                        {
                            "field": "task_family",
                            "op": "eq",
                            "value": tech_family or "*",
                        }
                    ]
                )
                recommendation = str(
                    technique.get("recommendation")
                    or (instructions[0] if instructions else f"Avoid {name}")
                )
                negative = {
                    "conditions": neg_conditions,
                    "observations": observed_list,
                    "evidence_refs": list(evidence_refs),
                    "recommendation": recommendation,
                }
                inferred.append(
                    "Negative knowledge is a proposed interpretation of observed failures and is "
                    "not validated until an independent replication/probe passes."
                )
            generation = {
                "generator": generator,
                "generated_at": ts,
                "generation_evidence_refs": list(evidence_refs),
                "source_experiment_id": str(record["experiment_id"]),
                "confounded": confounded,
                "observed_vs_inferred_separated": True,
            }
            draft: dict[str, Any] = {
                "schema_version": SKILL_SCHEMA_VERSION,
                "skill_id": skill_id,
                "name": name,
                "description": str(
                    technique.get("description")
                    or f"Skill extracted from {record['experiment_id']}: {name}"
                ),
                "created_at": ts,
                "source_experiment_ids": [str(record["experiment_id"])],
                "source_protocol_ids": [str(record["protocol_id"])],
                "generation": generation,
                "observed_outcomes": observed_list,
                "inferred_explanations": inferred,
                "preconditions": technique.get("preconditions", []),
                "applicability": applicability,
                "instructions": instructions,
                "implementation": implementation,
                "expected_benefits": [
                    str(x) for x in technique.get("expected_benefits", [])
                ],
                "limitations": limitations,
                "failure_conditions": technique.get("failure_conditions", []),
                "dependencies": technique.get("dependencies", []),
                "evidence_refs": evidence_refs,
                "skill_kind": kind,
                "negative_knowledge": negative,
                "composition": None,
                "change_summary": str(
                    technique.get("change_summary")
                    or "initial extraction from experiment evidence"
                ),
            }
            existing = [
                s for s in store.list_skills(latest_only=True) if s.skill_id == skill_id
            ]
            if existing:
                draft["change_summary"] = (
                    f"new version extracted from {record['experiment_id']}"
                )
            skill = store.create_version(draft, timestamp=ts)
            store.append_provenance(
                {
                    "stage": "generation",
                    "generator": generator,
                    "source_experiment_ids": [str(record["experiment_id"])],
                    "source_protocol_ids": [str(record["protocol_id"])],
                    "evidence_refs": evidence_refs,
                    "generated_skill": {
                        "skill_id": skill.skill_id,
                        "version": skill.version,
                        "revision_checksum": skill.revision_checksum_value,
                    },
                    "confounded": confounded,
                    "observed_outcomes": observed_list,
                    "inferred_explanations": inferred,
                    "timestamp": ts,
                }
            )
            proposed.append(skill)
    return proposed
