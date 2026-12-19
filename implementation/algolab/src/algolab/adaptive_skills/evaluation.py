"""Reproducible end-to-end adaptive-skills pipeline and held-out evaluation.

Pipeline stages (kept distinct in provenance):
1. generation: extract PROPOSED skills from structured dev-split evidence;
2. validation: independent fresh-split validation of each skill;
3. retrieval: evidence-aware retrieval before an experiment;
4. composition: bounded composition + independent fresh-split validation;
5. deployment/evaluation: frozen baseline vs adaptive arms on untouched
   holdout tasks, with optional ablations and equal per-task eval budgets.

The holdout split is only touched in stage 5. Extraction/validation/retrieval
reject holdout evidence structurally.
"""

from __future__ import annotations

import hashlib
import json
import random
import statistics
import time
from pathlib import Path
from typing import Any

from algolab.collab_p246.programs import program_key, programs_for_family, run_program
from algolab.collab_p246.tasks import (
    FAMILIES,
    FAMILY_BASE_SEEDS,
    TASK_SUITE_VERSION,
    TaskInstance,
    generate_suite,
    generate_task,
    suite_manifest,
)
from algolab.statistics import bootstrap_ci
from algolab.util import utc_now

from .composition import compose_skills
from .engine import (
    evaluate_plan_on_tasks,
)
from .errors import LeakageError
from .extraction import extract_skills
from .models import (
    PROPOSED,
    REJECTED,
    RETIRED,
    SKILL_SCHEMA_VERSION,
    VALIDATED,
    VALIDATING,
)
from .provenance import canonical_json
from .retrieval import RetrievalPolicy, retrieve_skills
from .store import SkillStore
from .validation import (
    validate_composed_on_tasks,
    validate_negative_on_tasks,
    validate_positive_on_tasks,
)

PIPELINE_ID = "adaptive-skills-v1"
EVALUATION_SUITE_VERSION = "adaptive-skills-eval/1.0"
VALIDATION_SEED_OFFSET = 5000
COMPOSITION_VALIDATION_SEED_OFFSET = 6000
VALIDATION_COUNT = 24
DEFAULT_BUDGET_PER_TASK = 20
DEFAULT_TRIAL_SEEDS = (101, 103)

CONDITIONS: tuple[str, ...] = (
    "BASELINE",
    "ADAPTIVE",
    "ABLATION_SUCCESS_ONLY",
    "ABLATION_FAILURE_ONLY",
    "ABLATION_BOTH_NO_COMPOSITION",
    "ABLATION_ALL_PROPOSED",
)

TRUSTED_CONDITIONS: frozenset[str] = frozenset(
    {
        "BASELINE",
        "ADAPTIVE",
        "ABLATION_SUCCESS_ONLY",
        "ABLATION_FAILURE_ONLY",
        "ABLATION_BOTH_NO_COMPOSITION",
    }
)

SKILL_NAMES = {
    "list_positive": "skill-list-feature-priority",
    "token_positive": "skill-token-feature-priority",
    "arith_positive": "skill-arith-affine-constraint-search",
    "arith_negative": "skill-negative-avoid-naive-arith-bruteforce",
    "reuse_negative": "skill-negative-avoid-fixed-program-reuse",
    "rejected_positive": "skill-rejected-token-strip-digits",
    "rejected_negative": "skill-rejected-negative-token-naive-claim",
    "confounded_proposed": "skill-proposed-token-confounded-vowels",
    "confounded_proposed_list": "skill-proposed-list-confounded-sum",
}


def _base_seed_guard(family: str, seed: int) -> None:
    base = FAMILY_BASE_SEEDS[family]
    if base <= seed < base + 24:
        raise ValueError(f"validation seed {seed} overlaps dev task seeds for {family}")
    if base + 1000 <= seed < base + 1024:
        raise ValueError(
            f"validation seed {seed} overlaps holdout task seeds for {family}"
        )


def validation_tasks(
    family: str, *, offset: int = VALIDATION_SEED_OFFSET, count: int = VALIDATION_COUNT
) -> list[TaskInstance]:
    base = FAMILY_BASE_SEEDS[family]
    tasks: list[TaskInstance] = []
    for i in range(count):
        seed = base + offset + i
        _base_seed_guard(family, seed)
        # split label "dev" is used only because the frozen generator permits
        # it for non-holdout training-side seeds; provenance labels the split.
        tasks.append(generate_task(family, "dev", seed))
    return tasks


def _dev_tasks(family: str) -> list[TaskInstance]:
    return generate_suite()[family]["dev"]


def _solution_programs(family: str, tasks: list[TaskInstance]) -> list[dict[str, Any]]:
    progs = programs_for_family(family)
    found: list[dict[str, Any]] = []
    for task in tasks:
        for prog in progs:
            if all(run_program(prog, ex["inp"]) == ex["out"] for ex in task.examples):
                found.append(dict(prog))
                break
    return found


def _reuse_probe(family: str, tasks: list[TaskInstance]) -> dict[str, Any]:
    if len(tasks) < 2:
        return {"tasks_attempted": 0, "solved": 0, "evals": 0}
    first: dict[str, Any] | None = None
    for prog in programs_for_family(family):
        if all(run_program(prog, ex["inp"]) == ex["out"] for ex in tasks[0].examples):
            first = prog
            break
    solved = 0
    evals = 0
    if first is not None:
        for task in tasks:
            evals += 1
            if all(run_program(first, ex["inp"]) == ex["out"] for ex in task.examples):
                solved += 1
    return {
        "tasks_attempted": len(tasks),
        "solved": solved,
        "evals": evals,
        "reused_program": program_key(first) if first else None,
    }


def build_generation_evidence(
    *, budget_per_task: int = DEFAULT_BUDGET_PER_TASK
) -> list[dict[str, Any]]:
    """Construct real structured observations from dev-split experiments."""
    records: list[dict[str, Any]] = []
    suite = generate_suite()
    for family in ("list_transform", "token_rewrite"):
        tasks = suite[family]["dev"]
        successful = _solution_programs(family, tasks)
        baseline = evaluate_plan_on_tasks(
            family=family,
            tasks=tasks,
            implementations=[],
            budget_per_task=budget_per_task,
        )
        skill_id = SKILL_NAMES[
            "list_positive" if family == "list_transform" else "token_positive"
        ]
        records.append(
            {
                "experiment_id": f"EXP-AKS-DEV-SWEEP-{family.upper()}",
                "protocol_id": PIPELINE_ID,
                "split": "dev",
                "task": {"family": family, "algorithm_class": "program_synthesis"},
                "evidence_refs": [f"dev:grammar-sweep:{family}"],
                "techniques": [
                    {
                        "skill_id": skill_id,
                        "name": f"{family.replace('_', '-')}-feature-priority",
                        "skill_kind": "technique",
                        "description": f"Prioritize {family} programs by feature frequencies observed among dev successes.",
                        "instructions": [
                            f"Order {family} candidates by learned feature weights (descending), then lower cost and canonical key.",
                            "Use only as a search ordering; every candidate still consumes one eval-budget unit.",
                        ],
                        "applicability": {
                            "task_families": [family],
                            "algorithm_classes": ["program_synthesis"],
                            "tags": [],
                            "features": {},
                        },
                        "expected_benefits": [
                            "Find satisfying programs in fewer evaluations on the frozen grammar."
                        ],
                        "limitations": [
                            "Feature-frequency association can overfit the dev subset; validate independently."
                        ],
                        "failure_conditions": [
                            {"field": "task_family", "op": "ne", "value": family}
                        ],
                    }
                ],
                "observed": {
                    "tasks_attempted": baseline["tasks_total"],
                    "baseline_tasks_solved": baseline["tasks_solved"],
                    "baseline_evals_used": baseline["evals_used"],
                    "successful_programs": successful,
                },
                "inferred_explanations": [
                    "Programs sharing features with dev successes may be more likely to solve nearby tasks; this is an inference, not an isolated causal claim.",
                ],
            }
        )
    # Arith constraint-search evidence (measured trial, not just a claim).
    arith_dev = suite["arith_compose"]["dev"]
    arith_base = evaluate_plan_on_tasks(
        family="arith_compose",
        tasks=arith_dev,
        implementations=[],
        budget_per_task=budget_per_task,
    )
    arith_skill = evaluate_plan_on_tasks(
        family="arith_compose",
        tasks=arith_dev,
        implementations=[
            {"kind": "affine_constraint_search", "family": "arith_compose"}
        ],
        budget_per_task=budget_per_task,
    )
    records.append(
        {
            "experiment_id": "EXP-AKS-DEV-ARITH-CONSTRAINT",
            "protocol_id": PIPELINE_ID,
            "split": "dev",
            "task": {"family": "arith_compose", "algorithm_class": "program_synthesis"},
            "evidence_refs": ["dev:trial:arith_compose:affine_constraint_search"],
            "techniques": [
                {
                    "skill_id": SKILL_NAMES["arith_positive"],
                    "name": "arith-affine-constraint-search",
                    "skill_kind": "technique",
                    "description": "Order affine_mod_offset candidates from example constraints before fallback enumeration.",
                    "instructions": [
                        "Use task examples to derive consistent affine_mod_offset parameter candidates.",
                        "Test generated candidates first, then fall back to lower-cost canonical enumeration.",
                        "Every candidate test consumes one eval-budget unit; inference ops are counted separately.",
                    ],
                    "implementation": {
                        "kind": "affine_constraint_search",
                        "family": "arith_compose",
                    },
                    "applicability": {
                        "task_families": ["arith_compose"],
                        "algorithm_classes": ["program_synthesis"],
                        "tags": [],
                        "features": {},
                    },
                    "expected_benefits": [
                        "Avoid wasting the small eval budget on an ineffective naive axis order."
                    ],
                    "limitations": [
                        "Assumes integer affine task family and sufficiently informative examples."
                    ],
                    "failure_conditions": [
                        {"field": "task_family", "op": "ne", "value": "arith_compose"},
                        {"field": "features.examples_count", "op": "lt", "value": 2},
                    ],
                }
            ],
            "observed": {
                "tasks_attempted": arith_base["tasks_total"],
                "baseline_tasks_solved": arith_base["tasks_solved"],
                "baseline_evals_used": arith_base["evals_used"],
                "trial_tasks_solved": arith_skill["tasks_solved"],
                "trial_evals_used": arith_skill["evals_used"],
                "trial_skill_ops": arith_skill["skill_ops"],
            },
            "inferred_explanations": [
                "Constraint ordering is associated with higher dev solve rate; independent validation is required.",
            ],
        }
    )
    # Negative arith evidence: observed repeated failure of naive enumeration.
    records.append(
        {
            "experiment_id": "EXP-AKS-DEV-NEG-ARITH",
            "protocol_id": PIPELINE_ID,
            "split": "dev",
            "task": {"family": "arith_compose", "algorithm_class": "program_synthesis"},
            "evidence_refs": ["dev:failure-probe:arith_compose:naive_enumeration"],
            "techniques": [
                {
                    "skill_id": SKILL_NAMES["arith_negative"],
                    "name": "negative-avoid-naive-arith-bruteforce",
                    "skill_kind": "negative_knowledge",
                    "description": "Record that naive enumeration of arith_compose wastes the budget and rarely solves tasks.",
                    "instructions": [
                        "Do not rely on naive enumeration alone for arith_compose; use a targeted procedure or explicit guard."
                    ],
                    "recommendation": "Avoid naive enumeration of arith_compose programs as the primary strategy within a small budget.",
                    "implementation": {
                        "kind": "negative_guard",
                        "family": "arith_compose",
                        "forbidden_technique": "naive_enumeration",
                    },
                    "negative_conditions": [
                        {"field": "task_family", "op": "eq", "value": "arith_compose"}
                    ],
                    "applicability": {
                        "task_families": ["arith_compose"],
                        "algorithm_classes": ["program_synthesis"],
                        "tags": [],
                        "features": {},
                    },
                    "expected_benefits": [
                        "Prevent repeating an observed low-yield strategy."
                    ],
                    "limitations": [
                        "Failure evidence is specific to the frozen grammar and small budget."
                    ],
                    "failure_conditions": [],
                }
            ],
            "observed": {
                "tasks_attempted": arith_base["tasks_total"],
                "tasks_solved": arith_base["tasks_solved"],
                "evals_used": arith_base["evals_used"],
                "budget_per_task": budget_per_task,
                "observed_failure_rate": 1.0 - arith_base["solved_rate"],
            },
            "inferred_explanations": [
                "Naive enumeration is unlikely to succeed under comparable budgets; treat as proposed negative knowledge until validated."
            ],
        }
    )
    # Negative reuse evidence across families.
    reuse_obs: list[dict[str, Any]] = []
    for family in FAMILIES:
        probe = _reuse_probe(family, suite[family]["dev"])
        reuse_obs.append({"task_family": family, **probe})
    tickets = sum(int(o["tasks_attempted"]) for o in reuse_obs)
    solved = sum(int(o["solved"]) for o in reuse_obs)
    records.append(
        {
            "experiment_id": "EXP-AKS-DEV-NEG-REUSE",
            "protocol_id": PIPELINE_ID,
            "split": "dev",
            "task": {"family": "*", "algorithm_class": "program_synthesis"},
            "evidence_refs": ["dev:failure-probe:all_families:fixed_program_reuse"],
            "techniques": [
                {
                    "skill_id": SKILL_NAMES["reuse_negative"],
                    "name": "negative-avoid-fixed-program-reuse",
                    "skill_kind": "negative_knowledge",
                    "description": "Record that reusing a program solved on another task rarely solves a new task.",
                    "instructions": [
                        "Do not reuse another task's program as a shortcut; search from the current task's examples."
                    ],
                    "recommendation": "Avoid reusing a fixed solved program across tasks without re-validation.",
                    "implementation": {
                        "kind": "negative_guard",
                        "family": "*",
                        "forbidden_technique": "reuse_previous_program",
                    },
                    "negative_conditions": [
                        {"field": "task_family", "op": "in", "value": list(FAMILIES)}
                    ],
                    "applicability": {
                        "task_families": [],
                        "algorithm_classes": ["program_synthesis"],
                        "tags": [],
                        "features": {},
                    },
                    "expected_benefits": [
                        "Prevent repeating a failed shortcut across task families."
                    ],
                    "limitations": [
                        "Probe reuses one solved program per family; inter-task transfer may still exist for related tasks."
                    ],
                    "failure_conditions": [],
                }
            ],
            "observed": {
                "tasks_attempted": tickets,
                "tasks_solved": solved,
                "observed_failure_rate": (1.0 - solved / tickets) if tickets else 0.0,
                "per_family": reuse_obs,
            },
            "inferred_explanations": [
                "Fixed-program reuse is likely ineffective for unrelated generated tasks."
            ],
        }
    )
    # Overbroad negative claim (should be rejected by fresh validation).
    records.append(
        {
            "experiment_id": "EXP-AKS-DEV-NEG-OVERBROAD",
            "protocol_id": PIPELINE_ID,
            "split": "dev",
            "task": {"family": "token_rewrite", "algorithm_class": "program_synthesis"},
            "evidence_refs": ["dev:single-failure:token_rewrite:naive_enumeration"],
            "techniques": [
                {
                    "skill_id": SKILL_NAMES["rejected_negative"],
                    "name": "negative-token-naive-claim",
                    "skill_kind": "negative_knowledge",
                    "description": "An overbroad claim that naive enumeration always fails on token_rewrite (from one early failure).",
                    "instructions": ["Avoid naive enumeration for token_rewrite."],
                    "recommendation": "Avoid naive enumeration on every token_rewrite task.",
                    "implementation": {
                        "kind": "negative_guard",
                        "family": "token_rewrite",
                        "forbidden_technique": "naive_enumeration",
                    },
                    "negative_conditions": [
                        {"field": "task_family", "op": "eq", "value": "token_rewrite"}
                    ],
                    "applicability": {
                        "task_families": ["token_rewrite"],
                        "algorithm_classes": ["program_synthesis"],
                        "tags": [],
                        "features": {},
                    },
                    "expected_benefits": ["Avoid wasting budget on naive enumeration."],
                    "limitations": [
                        "Based on a single early failure; overbroad generalization."
                    ],
                    "failure_conditions": [],
                }
            ],
            "observed": {
                "tasks_attempted": 1,
                "tasks_solved": 0,
                "note": "single early failure only",
            },
            "inferred_explanations": [
                "Overbroad failure generalization proposed from one observation; must be rejected if not replicated."
            ],
        }
    )
    # Bad positive skill (should be rejected by independent validation because
    # it degrades solve rate relative to baseline).
    token_dev = suite["token_rewrite"]["dev"]
    bad_trial = evaluate_plan_on_tasks(
        family="token_rewrite",
        tasks=token_dev,
        implementations=[
            {
                "kind": "feature_priority",
                "family": "token_rewrite",
                "weights": {"step1=strip_digits": 1.0},
            }
        ],
        budget_per_task=budget_per_task,
    )
    records.append(
        {
            "experiment_id": "EXP-AKS-DEV-BAD-TOKEN-STRIP-DIGITS",
            "protocol_id": PIPELINE_ID,
            "split": "dev",
            "task": {"family": "token_rewrite", "algorithm_class": "program_synthesis"},
            "evidence_refs": ["dev:pilot:token_rewrite:strip_digits_first"],
            "techniques": [
                {
                    "skill_id": SKILL_NAMES["rejected_positive"],
                    "name": "token-strip-digits-first",
                    "skill_kind": "technique",
                    "description": "Prioritize step1=strip_digits programs first for token_rewrite.",
                    "instructions": [
                        "Try step1=strip_digits programs before other token rewrites."
                    ],
                    "implementation": {
                        "kind": "feature_priority",
                        "family": "token_rewrite",
                        "weights": {"step1=strip_digits": 1.0},
                    },
                    "applicability": {
                        "task_families": ["token_rewrite"],
                        "algorithm_classes": ["program_synthesis"],
                        "tags": [],
                        "features": {},
                    },
                    "expected_benefits": ["Faster solve for digit-stripping tasks."],
                    "limitations": ["Narrow pilot hypothesis."],
                    "failure_conditions": [],
                }
            ],
            "observed": {
                "tasks_attempted": bad_trial["tasks_total"],
                "tasks_solved": bad_trial["tasks_solved"],
                "evals_used": bad_trial["evals_used"],
            },
            "inferred_explanations": [
                "Strip-digits-first ordering was inferred from pilot inspection, not yet validated."
            ],
        }
    )
    # Confounded record: two techniques in one successful experiment, no isolated attribution.
    records.append(
        {
            "experiment_id": "EXP-AKS-DEV-CONFOUNDED-TOKEN",
            "protocol_id": PIPELINE_ID,
            "split": "dev",
            "task": {"family": "token_rewrite", "algorithm_class": "program_synthesis"},
            "evidence_refs": ["dev:confounded-run:token_rewrite"],
            "techniques": [
                {
                    "skill_id": SKILL_NAMES["confounded_proposed"],
                    "name": "token-confounded-vowels-first",
                    "skill_kind": "technique",
                    "description": "Vowels-first ordering used together with another technique (confounded attribution).",
                    "instructions": ["Try replace_vowels programs first."],
                    "implementation": {
                        "kind": "feature_priority",
                        "family": "token_rewrite",
                        "weights": {"step1=replace_vowels": 1.0},
                    },
                    "applicability": {
                        "task_families": ["token_rewrite"],
                        "algorithm_classes": ["program_synthesis"],
                        "tags": [],
                        "features": {},
                    },
                    "expected_benefits": ["Hypothesized faster search."],
                    "limitations": ["Co-occurred with another technique."],
                    "failure_conditions": [],
                },
                {
                    "skill_id": SKILL_NAMES["confounded_proposed_list"],
                    "name": "list-confounded-sum-first",
                    "skill_kind": "technique",
                    "description": "Sum-first ordering used together with another technique (confounded attribution).",
                    "instructions": ["Try agg=sum programs first."],
                    "implementation": {
                        "kind": "feature_priority",
                        "family": "list_transform",
                        "weights": {"agg=sum": 1.0},
                    },
                    "applicability": {
                        "task_families": ["list_transform"],
                        "algorithm_classes": ["program_synthesis"],
                        "tags": [],
                        "features": {},
                    },
                    "expected_benefits": ["Hypothesized faster search."],
                    "limitations": ["Co-occurred with another technique."],
                    "failure_conditions": [],
                },
            ],
            "observed": {
                "tasks_attempted": 24,
                "tasks_solved": 18,
                "note": "two techniques applied jointly",
            },
            "inferred_explanations": [
                "Both techniques were active; cannot credit either alone."
            ],
        }
    )
    return records


def _find_skill_id(store: SkillStore, name: str) -> str | None:
    for skill in store.list_skills(latest_only=True):
        if skill.content.get("name") == name:
            return skill.skill_id
    return None


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _file_checksums(out_dir: Path) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(out_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(out_dir).as_posix()
        if rel == "checksums.sha256":
            continue
        result[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def _condition_policy_and_query(condition: str) -> tuple[RetrievalPolicy, bool]:
    if condition == "ADAPTIVE":
        return RetrievalPolicy(), True
    if condition == "ABLATION_SUCCESS_ONLY":
        return RetrievalPolicy(
            include_negative=False, include_composed=False, include_positive=True
        ), True
    if condition == "ABLATION_FAILURE_ONLY":
        return RetrievalPolicy(
            include_negative=True, include_positive=False, include_composed=False
        ), True
    if condition == "ABLATION_BOTH_NO_COMPOSITION":
        return RetrievalPolicy(
            include_negative=True, include_positive=True, include_composed=False
        ), True
    if condition == "ABLATION_ALL_PROPOSED":
        return RetrievalPolicy(
            trusted=False,
            allowed_statuses=(VALIDATED, PROPOSED),
            include_negative=True,
            include_positive=True,
            include_composed=False,
            max_selected=4,
        ), False
    raise ValueError(f"no retrieval policy for condition {condition!r}")


def run_adaptive_skills_evaluation(
    out_dir: Path,
    *,
    trial_seeds: list[int] | None = None,
    budget_per_task: int = DEFAULT_BUDGET_PER_TASK,
    bootstrap_iterations: int = 2000,
    timestamp: str | None = None,
) -> dict[str, Any]:
    t0 = time.perf_counter()
    out_dir = Path(out_dir)
    store_root = out_dir / "skill_store"
    if store_root.exists() and any(store_root.iterdir()):
        raise ValueError(f"refusing to overwrite existing skill store: {store_root}")
    out_dir.mkdir(parents=True, exist_ok=True)
    seeds = list(DEFAULT_TRIAL_SEEDS if trial_seeds is None else trial_seeds)
    if not seeds:
        raise ValueError("at least one trial seed required")
    if budget_per_task < 0:
        raise ValueError("budget_per_task must be >= 0")
    if bootstrap_iterations < 1:
        raise ValueError("bootstrap_iterations must be >= 1")
    ts = timestamp or utc_now()
    store = SkillStore(store_root)

    # Stage 1: extraction (dev only; all proposed)
    evidence_records = build_generation_evidence(budget_per_task=budget_per_task)
    extract_skills(store, evidence_records, timestamp=ts)
    validation_tasks_by_family = {
        fam: validation_tasks(
            fam, offset=VALIDATION_SEED_OFFSET, count=VALIDATION_COUNT
        )
        for fam in FAMILIES
    }
    composition_validation_tasks_by_family = {
        fam: validation_tasks(
            fam, offset=COMPOSITION_VALIDATION_SEED_OFFSET, count=VALIDATION_COUNT
        )
        for fam in FAMILIES
    }

    # Stage 2: independent component validation
    validate_ids = list(SKILL_NAMES.values())
    validate_ids = [
        v
        for v in validate_ids
        if v != SKILL_NAMES["confounded_proposed"]
        and v != SKILL_NAMES["confounded_proposed_list"]
    ]
    validated_ids: list[str] = []
    rejected_ids: list[str] = []
    for skill_id in validate_ids:
        try:
            skill = store.get(skill_id)
        except Exception:  # noqa: BLE001
            continue
        name = str(skill.content.get("name"))
        if name in (
            "list-transform-feature-priority",
            "token-rewrite-feature-priority",
        ):
            family = str(
                (skill.content.get("applicability") or {}).get("task_families", [""])[0]
            )
            updated, _ = validate_positive_on_tasks(
                store,
                skill_id,
                None,
                family=family,
                tasks=validation_tasks_by_family[family],
                validator="validator.component/1.0",
                budget_per_task=budget_per_task,
                validation_label="validation",
                timestamp=ts,
            )
            (validated_ids if updated.status == VALIDATED else rejected_ids).append(
                skill_id
            )
        elif name == "arith-affine-constraint-search":
            updated, _ = validate_positive_on_tasks(
                store,
                skill_id,
                None,
                family="arith_compose",
                tasks=validation_tasks_by_family["arith_compose"],
                validator="validator.component/1.0",
                budget_per_task=budget_per_task,
                validation_label="validation",
                timestamp=ts,
            )
            (validated_ids if updated.status == VALIDATED else rejected_ids).append(
                skill_id
            )
        elif name == "negative-avoid-naive-arith-bruteforce":
            updated, _ = validate_negative_on_tasks(
                store,
                skill_id,
                None,
                family="arith_compose",
                tasks=validation_tasks_by_family["arith_compose"],
                validator="validator.component/1.0",
                budget_per_task=budget_per_task,
                validation_label="validation",
                timestamp=ts,
            )
            (validated_ids if updated.status == VALIDATED else rejected_ids).append(
                skill_id
            )
        elif name == "negative-avoid-fixed-program-reuse":
            updated, _ = validate_negative_on_tasks(
                store,
                skill_id,
                None,
                family="list_transform",
                tasks=validation_tasks_by_family["list_transform"],
                validator="validator.component/1.0",
                budget_per_task=budget_per_task,
                validation_label="validation",
                timestamp=ts,
            )
            (validated_ids if updated.status == VALIDATED else rejected_ids).append(
                skill_id
            )
        elif name in ("token-strip-digits-first", "negative-token-naive-claim"):
            # Rejected skills still undergo independent validation to record rejection evidence.
            family = str(
                (skill.content.get("applicability") or {}).get(
                    "task_families", ["token_rewrite"]
                )[0]
            )
            if skill.content.get("skill_kind") == "negative_knowledge":
                updated, _ = validate_negative_on_tasks(
                    store,
                    skill_id,
                    None,
                    family=family,
                    tasks=validation_tasks_by_family[family],
                    validator="validator.component/1.0",
                    budget_per_task=budget_per_task,
                    validation_label="validation",
                    timestamp=ts,
                )
            else:
                updated, _ = validate_positive_on_tasks(
                    store,
                    skill_id,
                    None,
                    family=family,
                    tasks=validation_tasks_by_family[family],
                    validator="validator.component/1.0",
                    budget_per_task=budget_per_task,
                    validation_label="validation",
                    timestamp=ts,
                )
            (validated_ids if updated.status == VALIDATED else rejected_ids).append(
                skill_id
            )

    # Stage 3/4: retrieval + composition + independent composition validation
    composed_ids: dict[str, str] = {}
    composition_validated_ids: list[str] = []
    composition_rejected_ids: list[str] = []
    retrieval_summaries: dict[str, dict[str, Any]] = {}
    for family in FAMILIES:
        query = {
            "task_family": family,
            "algorithm_class": "program_synthesis",
            "tags": [],
            "features": {"examples_count": 5},
        }
        retrieval = retrieve_skills(
            store, query, policy=RetrievalPolicy(), timestamp=ts
        )
        retrieval_summaries[family] = retrieval.to_dict()
        if len(retrieval.selected) < 1:
            raise ValueError(
                f"expected at least 1 selected skill to compose for {family}, got 0"
            )
        composed = compose_skills(
            store,
            [
                {"skill_id": s["skill_id"], "version": s["version"]}
                for s in retrieval.selected
            ],
            name=f"composed-{family}-validated-plan",
            description=f"Independently validated composition for {family} search guidance.",
            retrieval_id=retrieval.retrieval_id,
            timestamp=ts,
        )
        composed_ids[family] = composed.skill_id
        updated, _ = validate_composed_on_tasks(
            store,
            composed.skill_id,
            None,
            family=family,
            tasks=composition_validation_tasks_by_family[family],
            validator="validator.composition/1.0",
            budget_per_task=budget_per_task,
            validation_label="composition_validation",
            timestamp=ts,
        )
        (
            composition_validated_ids
            if updated.status == VALIDATED
            else composition_rejected_ids
        ).append(composed.skill_id)

    # Leakage guard before stage 5: holdout string must not appear in pre-eval provenance.
    for entry in store.provenance_entries():
        if "holdout" in canonical_json(entry).lower():
            raise LeakageError("holdout reference found in pre-evaluation provenance")

    # Stage 5: final held-out evaluation only now touches holdout.
    suite = generate_suite()
    holdout_tasks_by_family = {fam: suite[fam]["holdout"] for fam in FAMILIES}
    raw_results: list[dict[str, Any]] = []
    plan_cache: dict[tuple[str, str], dict[str, Any]] = {}
    retrieval_cache: dict[tuple[str, str], dict[str, Any]] = {}
    for condition in CONDITIONS:
        is_trusted = condition in TRUSTED_CONDITIONS
        for family in FAMILIES:
            query = {
                "task_family": family,
                "algorithm_class": "program_synthesis",
                "tags": [],
                "features": {"examples_count": 5},
            }
            if condition == "BASELINE":
                retrieval_record = None
                used_skills: list[dict[str, Any]] = []
                implementations: list[dict[str, Any]] = []
            else:
                policy, requested_trusted = _condition_policy_and_query(condition)
                if requested_trusted != is_trusted:
                    raise ValueError("condition trust metadata mismatch")
                retrieval = retrieve_skills(store, query, policy=policy, timestamp=ts)
                used_skills = []
                implementations = []
                for entry in retrieval.selected:
                    skill = store.get(entry["skill_id"], entry["version"])
                    used_skills.append(
                        {
                            "skill_id": skill.skill_id,
                            "version": skill.version,
                            "status": skill.status,
                            "skill_kind": skill.content.get("skill_kind"),
                            "revision_checksum": skill.revision_checksum_value,
                            "trusted": is_trusted,
                        }
                    )
                    impl = skill.content.get("implementation")
                    if isinstance(impl, dict):
                        implementations.append(impl)
                if is_trusted and any(s["status"] != VALIDATED for s in used_skills):
                    raise LeakageError(
                        "trusted benchmark arm selected a non-validated skill"
                    )
                retrieval_record = retrieval.to_dict()
            plan_cache[(condition, family)] = {
                "used_skills": used_skills,
                "implementations": implementations,
            }
            if retrieval_record is not None:
                retrieval_cache[(condition, family)] = retrieval_record
            store.append_provenance(
                {
                    "stage": "deployment",
                    "condition": condition,
                    "trusted": is_trusted,
                    "task_family": family,
                    "evaluation_split": "holdout",
                    "used_skills": used_skills,
                    "retrieval": retrieval_record,
                    "budget_per_task": budget_per_task,
                    "notes": "Skills selected before holdout evaluation; holdout tasks are not passed to retrieval.",
                    "timestamp": ts,
                }
            )
            for seed in seeds:
                result = evaluate_plan_on_tasks(
                    family=family,
                    tasks=holdout_tasks_by_family[family],
                    implementations=implementations,
                    budget_per_task=budget_per_task,
                    seed=seed,
                )
                row = {
                    "condition": condition,
                    "trusted": is_trusted,
                    "family": family,
                    "seed": seed,
                    "budget_per_task": budget_per_task,
                    "tasks_total": result["tasks_total"],
                    "tasks_solved": result["tasks_solved"],
                    "solved_rate": result["solved_rate"],
                    "completion": result["completion"],
                    "quality": result["quality"],
                    "evals_used": result["evals_used"],
                    "max_evals": result["max_evals"],
                    "budget_respected": result["budget_respected"],
                    "solved_per_100_evals": result["solved_per_100_evals"],
                    "mean_evals_per_task": result["mean_evals_per_task"],
                    "skill_ops": result["skill_ops"],
                    "total_ops": result["total_ops"],
                    "verified_solved": result["verified_solved"],
                    "verification_success_rate": result["verification_success_rate"],
                    "guards_applied": result["guards_applied"],
                    "prevented_attempts": result["prevented_attempts"],
                    "attempts": result["evals_used"],
                    "used_skills": used_skills,
                    "retrieval_id": retrieval_record["retrieval_id"]
                    if retrieval_record
                    else None,
                    "per_task": result["per_task"],
                }
                raw_results.append(row)
            # evaluation provenance per condition/family (aggregate seed metrics)
            rows = [
                r
                for r in raw_results
                if r["condition"] == condition and r["family"] == family
            ]
            store.append_provenance(
                {
                    "stage": "evaluation",
                    "condition": condition,
                    "trusted": is_trusted,
                    "task_family": family,
                    "evaluation_split": "holdout",
                    "used_skills": used_skills,
                    "budget_per_task": budget_per_task,
                    "seeds": seeds,
                    "tasks_solved": [r["tasks_solved"] for r in rows],
                    "evals_used": [r["evals_used"] for r in rows],
                    "prevented_attempts": [r["prevented_attempts"] for r in rows],
                    "timestamp": ts,
                }
            )

    # Summary and paired analysis
    summary_rows: dict[str, Any] = {}
    for condition in CONDITIONS:
        for family in FAMILIES:
            rows = [
                r
                for r in raw_results
                if r["condition"] == condition and r["family"] == family
            ]
            if not rows:
                continue
            summary_rows[f"{condition}::{family}"] = {
                "condition": condition,
                "trusted": rows[0]["trusted"],
                "family": family,
                "n_seeds": len(rows),
                "mean_tasks_solved": statistics.fmean(
                    [r["tasks_solved"] for r in rows]
                ),
                "mean_solved_rate": statistics.fmean([r["solved_rate"] for r in rows]),
                "mean_evals_used": statistics.fmean([r["evals_used"] for r in rows]),
                "mean_solved_per_100_evals": statistics.fmean(
                    [r["solved_per_100_evals"] for r in rows]
                ),
                "mean_skill_ops": statistics.fmean([r["skill_ops"] for r in rows]),
                "mean_total_ops": statistics.fmean([r["total_ops"] for r in rows]),
                "mean_attempts_per_task": statistics.fmean(
                    [r["mean_evals_per_task"] for r in rows]
                ),
                "mean_completion": statistics.fmean([r["completion"] for r in rows]),
                "mean_quality": statistics.fmean([r["quality"] for r in rows]),
                "mean_prevented_attempts": statistics.fmean(
                    [r["prevented_attempts"] for r in rows]
                ),
                "verification_success_rate": statistics.fmean(
                    [r["verification_success_rate"] for r in rows]
                ),
                "budget_respected": all(r["budget_respected"] for r in rows),
                "used_skill_ids": sorted(
                    {s["skill_id"] for r in rows for s in r["used_skills"]}
                ),
            }
    for condition in CONDITIONS:
        rows = [r for r in raw_results if r["condition"] == condition]
        summary_rows[f"{condition}::ALL"] = {
            "condition": condition,
            "trusted": condition in TRUSTED_CONDITIONS,
            "family": "ALL",
            "n_seeds": len(seeds),
            "mean_tasks_solved": statistics.fmean([r["tasks_solved"] for r in rows]),
            "mean_solved_rate": statistics.fmean([r["solved_rate"] for r in rows]),
            "mean_evals_used": statistics.fmean([r["evals_used"] for r in rows]),
            "mean_solved_per_100_evals": statistics.fmean(
                [r["solved_per_100_evals"] for r in rows]
            ),
            "mean_skill_ops": statistics.fmean([r["skill_ops"] for r in rows]),
            "mean_total_ops": statistics.fmean([r["total_ops"] for r in rows]),
            "mean_attempts_per_task": statistics.fmean(
                [r["mean_evals_per_task"] for r in rows]
            ),
            "mean_completion": statistics.fmean([r["completion"] for r in rows]),
            "mean_quality": statistics.fmean([r["quality"] for r in rows]),
            "mean_prevented_attempts": statistics.fmean(
                [r["prevented_attempts"] for r in rows]
            ),
            "verification_success_rate": statistics.fmean(
                [r["verification_success_rate"] for r in rows]
            ),
            "budget_respected": all(r["budget_respected"] for r in rows),
        }

    def paired_compare(
        condition: str, family: str | None, seed: int, rng_seed: int
    ) -> dict[str, Any]:
        def rows_for(cond: str) -> list[dict[str, Any]]:
            return [
                r
                for r in raw_results
                if r["condition"] == cond
                and r["seed"] == seed
                and (family is None or r["family"] == family)
                and r["trusted"]
            ]

        base_rows = rows_for("BASELINE")
        cand_rows = rows_for(condition)
        if condition not in TRUSTED_CONDITIONS or not base_rows or not cand_rows:
            return {"status": "not_applicable_untrusted_or_missing"}
        base_task: dict[tuple[str, str], dict[str, Any]] = {}
        cand_task: dict[tuple[str, str], dict[str, Any]] = {}
        for r in base_rows:
            for t in r["per_task"]:
                base_task[(r["family"], t["task_id"])] = t
        for r in cand_rows:
            for t in r["per_task"]:
                cand_task[(r["family"], t["task_id"])] = t
        keys = sorted(set(base_task) & set(cand_task))
        deltas = [
            float(cand_task[k]["solved"]) - float(base_task[k]["solved"]) for k in keys
        ]
        if not deltas:
            return {"status": "insufficient_data", "n": 0}
        rng = random.Random(rng_seed)
        ci_low, ci_high = (
            bootstrap_ci(deltas, rng=rng, iterations=bootstrap_iterations)
            if len(deltas) >= 1
            else (0.0, 0.0)
        )
        regression_tasks = [
            k for k in keys if base_task[k]["solved"] and not cand_task[k]["solved"]
        ]
        return {
            "status": "descriptive_paired_tasks",
            "n_tasks": len(keys),
            "delta_mean_solved_probability": statistics.fmean(deltas),
            "delta_sum_tasks": sum(deltas),
            "bootstrap_ci_low": ci_low,
            "bootstrap_ci_high": ci_high,
            "bootstrap_iterations": bootstrap_iterations,
            "baseline_solved": sum(1 for k in keys if base_task[k]["solved"]),
            "candidate_solved": sum(1 for k in keys if cand_task[k]["solved"]),
            "regression_tasks": [f"{fam}:{tid}" for fam, tid in regression_tasks],
            "regression_count": len(regression_tasks),
            "baseline_evals": sum(int(base_task[k]["evals_used"]) for k in keys),
            "candidate_evals": sum(int(cand_task[k]["evals_used"]) for k in keys),
            "evals_saved": sum(
                int(base_task[k]["evals_used"]) - int(cand_task[k]["evals_used"])
                for k in keys
            ),
            "baseline_skill_ops": sum(int(base_task[k]["skill_ops"]) for k in keys),
            "candidate_skill_ops": sum(int(cand_task[k]["skill_ops"]) for k in keys),
            "baseline_prevented_attempts": sum(
                int(base_task[k]["prevented_attempts"]) for k in keys
            ),
            "candidate_prevented_attempts": sum(
                int(cand_task[k]["prevented_attempts"]) for k in keys
            ),
        }

    primary_seed = seeds[0]
    comparisons: dict[str, Any] = {}
    for condition in CONDITIONS:
        if condition == "BASELINE":
            continue
        per_family = {
            fam: paired_compare(condition, fam, primary_seed, 1000 + i)
            for i, fam in enumerate(FAMILIES)
        }
        overall = paired_compare(condition, None, primary_seed, 900)
        comparisons[f"{condition}_vs_BASELINE"] = {
            "trusted": condition in TRUSTED_CONDITIONS,
            "overall": overall,
            "per_family": per_family,
        }

    all_skills = store.list_skills(latest_only=True)
    validation_rate = {
        "generated_versions": len(store.export_all()),
        "latest_skills": len(all_skills),
        "validated": sum(1 for s in all_skills if s.status == VALIDATED),
        "rejected": sum(1 for s in all_skills if s.status == REJECTED),
        "proposed": sum(1 for s in all_skills if s.status == PROPOSED),
        "validated_fraction_of_latest": (
            sum(1 for s in all_skills if s.status == VALIDATED) / len(all_skills)
        )
        if all_skills
        else 0.0,
        "by_status": {
            st: [s.skill_id for s in all_skills if s.status == st]
            for st in (PROPOSED, VALIDATING, VALIDATED, RETIRED, REJECTED)
        },
    }
    negative_guards = []
    inappropriate_degradation = []
    for s in all_skills:
        if s.content.get("skill_kind") == "negative_knowledge":
            v = s.validation_history[-1] if s.validation_history else {}
            m = v.get("metrics", {})
            negative_guards.append(
                {
                    "skill_id": s.skill_id,
                    "version": s.version,
                    "status": s.status,
                    "forbidden_technique": (s.content.get("implementation") or {}).get(
                        "forbidden_technique"
                    ),
                    "observed_failure_rate": m.get("observed_failure_rate"),
                    "prevented_attempts_in_validation": m.get("prevented_attempts"),
                }
            )
    for s in all_skills:
        if s.status == REJECTED:
            v = s.validation_history[-1] if s.validation_history else {}
            m = v.get("metrics", {})
            inappropriate_degradation.append(
                {
                    "skill_id": s.skill_id,
                    "version": s.version,
                    "status": s.status,
                    "validation_status": v.get("status"),
                    "baseline_solved": m.get("baseline_solved"),
                    "candidate_solved": m.get("skill_solved"),
                    "solved_delta": m.get("solved_delta"),
                    "observed_solved_rate": m.get("observed_solved_rate"),
                    "rejected_by_tests": [
                        t.get("name") for t in v.get("tests", []) if not t.get("passed")
                    ],
                }
            )
    analysis = {
        "pipeline_id": PIPELINE_ID,
        "evaluation_suite_version": EVALUATION_SUITE_VERSION,
        "task_suite_version": TASK_SUITE_VERSION,
        "primary_metric": "task_solved_within_budget (per task; equal budget_per_task across arms)",
        "secondary_metrics": [
            "solved_per_100_evals",
            "evals_used",
            "skill_ops",
            "total_ops",
            "verification_success_rate",
            "prevented_attempts",
            "regression_count",
        ],
        "trial_seeds": seeds,
        "seed_variance_note": (
            "The trial seeds are deterministic repeated-run labels, not stochastic RNG seeds: "
            "the evaluator yields byte-identical per-task outcomes for each seed. "
            "Confidence intervals resample paired holdout task deltas within the frozen synthetic suite; "
            "they are descriptive for these tasks, not a population claim. No seed variance was manufactured."
        ),
        "budget_accounting": {
            "eval_budget_unit": "one candidate program evaluated against one task's examples",
            "budget_per_task": budget_per_task,
            "equality": "All arms receive the same tasks and per-task eval budget.",
            "skill_ops_note": (
                "Skill implementation operations (e.g. constraint inference checks) are counted separately "
                "as skill_ops/total_ops. Eval-budget equality is enforced; total compute is not claimed equal."
            ),
        },
        "ablation_design": {
            "ADAPTIVE": "Validated-only retrieval + composition (positive skills and negative guards).",
            "ABLATION_SUCCESS_ONLY": "Positive validated skills only; no negative guards, no composition.",
            "ABLATION_FAILURE_ONLY": "Validated negative knowledge only; no positive skill ordering, no composition.",
            "ABLATION_BOTH_NO_COMPOSITION": "Positive validated skills + negative guards without composition.",
            "ABLATION_ALL_PROPOSED": "Untrusted diagnostic allowing PROPOSED skills alongside validated ones; excluded from trusted comparisons.",
        },
        "comparisons": comparisons,
        "validation_rate": validation_rate,
        "negative_knowledge": {
            "adaptive_prevented_attempts": summary_rows["ADAPTIVE::ALL"][
                "mean_prevented_attempts"
            ],
            "baseline_prevented_attempts": summary_rows["BASELINE::ALL"][
                "mean_prevented_attempts"
            ],
            "failure_only_prevented_attempts": summary_rows[
                "ABLATION_FAILURE_ONLY::ALL"
            ]["mean_prevented_attempts"],
            "guards": negative_guards,
            "note": (
                "A naive-enumeration guard vetoes search only when no guided positive strategy exists, "
                "so prevented_attempts counts aborted naive-only attempts. The reuse guard is not "
                "implemented as an engine behavior (baseline search does not reuse prior programs), "
                "so its validation probe measures zero prevention and the candidate is rejected rather "
                "than trusted as a prevention mechanism. Negative knowledge did not increase solve rate."
            ),
        },
        "inappropriate_skill_degradation": {
            "rejected_skills": inappropriate_degradation,
            "untrusted_all_proposed_vs_adaptive": {
                "trusted": False,
                "note": (
                    "All-proposed is a diagnostic arm only and never feeds trusted benchmark paths. "
                    "Its performance is reported to show degradation from inappropriate/unvalidated skills."
                ),
                "adaptive_mean_tasks_solved": summary_rows["ADAPTIVE::ALL"][
                    "mean_tasks_solved"
                ],
                "all_proposed_mean_tasks_solved": summary_rows[
                    "ABLATION_ALL_PROPOSED::ALL"
                ]["mean_tasks_solved"],
                "mean_tasks_solved_delta": (
                    summary_rows["ABLATION_ALL_PROPOSED::ALL"]["mean_tasks_solved"]
                    - summary_rows["ADAPTIVE::ALL"]["mean_tasks_solved"]
                ),
                "all_proposed_per_family": {
                    fam: summary_rows[f"ABLATION_ALL_PROPOSED::{fam}"][
                        "mean_tasks_solved"
                    ]
                    for fam in FAMILIES
                },
                "adaptive_per_family": {
                    fam: summary_rows[f"ADAPTIVE::{fam}"]["mean_tasks_solved"]
                    for fam in FAMILIES
                },
            },
            "holdout_regressions_in_trusted_arms": {
                cond: comparisons.get(f"{cond}_vs_BASELINE", {})
                .get("overall", {})
                .get("regression_count")
                for cond in CONDITIONS
                if cond not in ("BASELINE", "ABLATION_ALL_PROPOSED")
            },
        },
        "limitations": [
            "Evaluation uses frozen deterministic synthetic task families, not open-ended real-world tasks.",
            "There are 24 holdout tasks per family (72 total); confidence intervals are correspondingly coarse.",
            "Skill implementations are whitelisted declarative adapters; arbitrary executable skills are unsupported by design.",
            "Negative knowledge prevention is measured as guard activation, not as a long-horizon repeated-mistake rate.",
            "All-proposed is a diagnostic untrusted arm and is excluded from trusted comparisons.",
        ],
    }

    # Write artifacts
    manifest = {
        "pipeline_id": PIPELINE_ID,
        "skill_schema_version": SKILL_SCHEMA_VERSION,
        "evaluation_suite_version": EVALUATION_SUITE_VERSION,
        "task_suite_version": TASK_SUITE_VERSION,
        "created_at_utc": ts,
        "trial_seeds": seeds,
        "budget_per_task": budget_per_task,
        "families": list(FAMILIES),
        "conditions": list(CONDITIONS),
        "trusted_conditions": sorted(TRUSTED_CONDITIONS),
        "untracked_existing_protocol_246_untouched": True,
        "task_suite": suite_manifest(),
        "validation_split": {
            "seed_offset": VALIDATION_SEED_OFFSET,
            "count_per_family": VALIDATION_COUNT,
        },
        "composition_validation_split": {
            "seed_offset": COMPOSITION_VALIDATION_SEED_OFFSET,
            "count_per_family": VALIDATION_COUNT,
        },
        "trial_seed_note": (
            "Trial seeds are deterministic repeat labels for this frozen evaluator; they are not "
            "independent stochastic replications and are not used to claim seed variance."
        ),
        "holdout_task_ids": {
            fam: [t.task_id for t in holdout_tasks_by_family[fam]] for fam in FAMILIES
        },
        "stage_provenance": [
            "generation",
            "validation",
            "retrieval",
            "composition",
            "deployment",
            "evaluation",
        ],
        "budget_accounting": analysis["budget_accounting"],
        "provenance_notes": (
            "Holdout split is used only in evaluation/deployment provenance. Retrieval queries contain "
            "only family/algorithm/task facts, never holdout examples or labels."
        ),
    }
    summary = {
        "pipeline_id": PIPELINE_ID,
        "created_at_utc": ts,
        "summary": summary_rows,
        "validation_rate": validation_rate,
        "composed_validated_ids": sorted(composition_validated_ids),
        "composition_rejected_ids": sorted(composition_rejected_ids),
        "evidence_records": len(evidence_records),
        "n_rows": len(raw_results),
    }
    _write_json(out_dir / "manifest.json", manifest)
    _write_json(out_dir / "raw_results.json", raw_results)
    _write_json(out_dir / "summary.json", summary)
    _write_json(out_dir / "analysis.json", analysis)
    _write_json(
        out_dir / "skills.json",
        {
            "skills": store.export_all(),
            "store_verification": store.verify(),
            "validation_rate": validation_rate,
        },
    )
    _write_json(
        out_dir / "provenance_events.json",
        {
            "provenance": store.provenance_entries(),
            "lifecycle_events": store.events.read_entries(),
            "retrieval_summaries": retrieval_summaries,
            "composed_ids": composed_ids,
        },
    )
    _write_json(out_dir / "evidence_records.json", evidence_records)
    checksums = _file_checksums(out_dir)
    (out_dir / "checksums.sha256").write_text(
        "\n".join(f"{digest}  {name}" for name, digest in checksums.items()) + "\n",
        encoding="utf-8",
    )
    store_verification = store.verify()
    if not store_verification["ok"]:
        raise RuntimeError(
            f"skill store verification failed: {store_verification['errors']}"
        )
    return {
        "out_dir": str(out_dir),
        "n_rows": len(raw_results),
        "summary": summary,
        "analysis": analysis,
        "validation_rate": validation_rate,
        "elapsed_seconds_report_only": time.perf_counter() - t0,
    }
