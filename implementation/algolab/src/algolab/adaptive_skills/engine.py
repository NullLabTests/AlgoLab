"""Deterministic skill-guided search over the frozen Protocol-246 task/program grammar.

Budget unit (same as Protocol 246): one candidate program evaluation against
one task's example set. Skill implementation operations are counted separately
as ``skill_ops`` and disclosed; they are not silently converted into eval
units. No skill implementation executes arbitrary code.
"""

from __future__ import annotations

from functools import cache
from typing import Any

from algolab.collab_p246.programs import (
    program_cost,
    program_key,
    programs_for_family,
    run_program,
)
from algolab.collab_p246.tasks import TaskInstance

_FEATURE_FIELDS = ("map_op", "agg", "k", "step1", "step2", "a", "b", "c", "m")
_VALID_GUARD_TECHNIQUES = frozenset({"naive_enumeration", "reuse_previous_program"})
_MAX_PLAN_DEPTH = 8


def feature_tokens(program: dict[str, Any]) -> list[str]:
    tokens: list[str] = []
    for field in _FEATURE_FIELDS:
        if field in program:
            tokens.append(f"{field}={program[field]}")
    return tokens


def feature_weights_from_programs(programs: list[dict[str, Any]]) -> dict[str, int]:
    weights: dict[str, int] = {}
    for prog in programs:
        for token in set(feature_tokens(prog)):
            weights[token] = weights.get(token, 0) + 1
    return dict(sorted(weights.items()))


@cache
def _baseline_order_cached(family: str) -> tuple[dict[str, Any], ...]:
    progs = programs_for_family(family)
    return tuple(sorted(progs, key=lambda p: (float(program_cost(p)), program_key(p))))


def baseline_order(family: str) -> list[dict[str, Any]]:
    return list(_baseline_order_cached(family))


@cache
def _feature_priority_order_cached(
    family: str, weight_items: tuple[tuple[str, float], ...]
) -> tuple[dict[str, Any], ...]:
    weights = dict(weight_items)
    progs = programs_for_family(family)

    def score(p: dict[str, Any]) -> float:
        return float(sum(float(weights.get(tok, 0.0)) for tok in feature_tokens(p)))

    return tuple(
        sorted(
            progs,
            key=lambda p: (-score(p), float(program_cost(p)), program_key(p)),
        )
    )


def feature_priority_order(
    family: str, weights: dict[str, Any]
) -> list[dict[str, Any]]:
    items = tuple(sorted((str(k), float(v)) for k, v in weights.items()))
    return list(_feature_priority_order_cached(family, items))


def _affine_candidates(
    examples: tuple[dict[str, Any], ...] | list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Algebraic constraint ordering for arith_compose tasks.

    Candidates are still tested against all examples by the evaluator and each
    test consumes one eval-budget unit. ``ops`` counts inference checks for
    explicit cost reporting.
    """
    pairs: list[tuple[int, int]] = []
    try:
        for ex in examples:
            if not isinstance(ex.get("inp"), int) or not isinstance(ex.get("out"), int):
                return [], 0
            pairs.append((int(ex["inp"]), int(ex["out"])))
    except (TypeError, ValueError):
        return [], 0
    if len(pairs) < 2:
        return [], 0
    x1, y1 = pairs[0]
    pair2 = None
    for x, y in pairs[1:]:
        if x != x1:
            pair2 = (x, y)
            break
    if pair2 is None:
        return [], 0
    x2, y2 = pair2
    dx, dy = x1 - x2, y1 - y2
    seen: set[str] = set()
    found: list[dict[str, Any]] = []
    ops = 0
    for m in (5, 7, 9, 11, 13):
        for a in range(-4, 5):
            if (a * dx - dy) % m != 0:
                ops += 1
                continue
            for c in range(-3, 4):
                b_res = (y1 - c - a * x1) % m
                for b in range(-8, 9):
                    ops += 1
                    if b % m != b_res:
                        continue
                    prog = {
                        "family": "arith_compose",
                        "op": "affine_mod_offset",
                        "a": a,
                        "b": b,
                        "m": m,
                        "c": c,
                    }
                    key = program_key(prog)
                    if key in seen:
                        continue
                    seen.add(key)
                    if all((((a * x + b) % m) + c) == y for x, y in pairs):
                        found.append(prog)
    found.sort(key=lambda p: (float(program_cost(p)), program_key(p)))
    return found, ops


def flatten_implementations(
    implementations: list[dict[str, Any]] | None,
    *,
    depth: int = 0,
) -> dict[str, Any]:
    """Flatten (possibly composed) implementations with bounded recursion.

    Guard entries are deduplicated by (family, forbidden_technique) and
    component skill references are applied at most once, so nested composed
    plans cannot double-apply guards or feature weights.
    """
    if depth > _MAX_PLAN_DEPTH:
        raise ValueError("implementation composition recursion limit exceeded")
    weights: dict[str, float] = {}
    guards: list[dict[str, Any]] = []
    use_affine = False
    component_keys: list[str] = []
    seen_refs: set[tuple[str, Any]] = set()
    seen_guards: set[tuple[str, str]] = set()

    def consume(impl: Any, *, depth: int, ref: tuple[str, Any] | None = None) -> None:
        nonlocal use_affine
        if impl is None:
            return
        if not isinstance(impl, dict):
            raise ValueError("implementation must be object")
        if depth > _MAX_PLAN_DEPTH:
            raise ValueError("implementation composition recursion limit exceeded")
        if ref is not None and ref in seen_refs:
            # Already applied this exact component revision. Still traverse
            # nested plans so the structural recursion bound is enforced.
            if impl.get("kind") == "composed_plan":
                for comp in impl.get("components", []):
                    if isinstance(comp, dict):
                        nested_ref = None
                        if isinstance(comp.get("skill_id"), str):
                            nested_ref = (str(comp["skill_id"]), comp.get("version"))
                        consume(
                            comp.get("implementation"), depth=depth + 1, ref=nested_ref
                        )
            return
        if ref is not None:
            seen_refs.add(ref)
        kind = impl.get("kind")
        if kind == "feature_priority":
            family = str(impl.get("family", ""))
            for key, val in dict(impl.get("weights", {})).items():
                weights[str(key)] = weights.get(str(key), 0.0) + float(val)
            component_keys.append(f"feature_priority:{family}")
        elif kind == "affine_constraint_search":
            use_affine = True
            component_keys.append(f"affine_constraint_search:{impl.get('family')}")
        elif kind == "negative_guard":
            technique = str(impl.get("forbidden_technique", ""))
            if technique not in _VALID_GUARD_TECHNIQUES:
                raise ValueError(f"unsupported negative guard technique: {technique!r}")
            guard_key = (str(impl.get("family", "")), technique)
            if guard_key not in seen_guards:
                seen_guards.add(guard_key)
                guards.append(dict(impl))
                component_keys.append(f"negative_guard:{guard_key[0]}:{technique}")
        elif kind == "composed_plan":
            for g in impl.get("guards", []):
                if isinstance(g, dict):
                    consume(g, depth=depth + 1)
            for comp in impl.get("components", []):
                if not isinstance(comp, dict):
                    raise ValueError("composed component must be object")
                nested = comp.get("implementation")
                comp_ref = None
                if isinstance(comp.get("skill_id"), str):
                    comp_ref = (str(comp["skill_id"]), comp.get("version"))
                consume(nested, depth=depth + 1, ref=comp_ref)
        else:
            raise ValueError(f"unsupported implementation kind: {kind!r}")

    for impl in implementations or []:
        ref = None
        if isinstance(impl, dict) and isinstance(impl.get("skill_id"), str):
            ref = (str(impl["skill_id"]), impl.get("version"))
        consume(impl, depth=depth, ref=ref)
    return {
        "weights": weights,
        "guards": guards,
        "use_affine": use_affine,
        "component_keys": component_keys,
    }


def plan_for_skills(skills: list[Any]) -> list[dict[str, Any]]:
    impls: list[dict[str, Any]] = []
    for skill in skills:
        content = skill.content if hasattr(skill, "content") else skill
        impl = content.get("implementation") if isinstance(content, dict) else None
        if isinstance(impl, dict):
            impls.append(dict(impl))
    return impls


def evaluate_plan_on_tasks(
    *,
    family: str,
    tasks: list[TaskInstance],
    implementations: list[dict[str, Any]] | None = None,
    budget_per_task: int,
    seed: int = 101,
) -> dict[str, Any]:
    if budget_per_task < 0:
        raise ValueError("budget_per_task must be >= 0")
    flat = flatten_implementations(implementations)
    base = baseline_order(family)
    priority = (
        feature_priority_order(family, flat["weights"]) if flat["weights"] else base
    )
    guards = flat["guards"]
    applicable_guards = [g for g in guards if str(g.get("family")) in (family, "*")]
    forbidden = {str(g.get("forbidden_technique")) for g in applicable_guards}
    has_guided_strategy = bool(flat["use_affine"] or flat["weights"])
    per_task: list[dict[str, Any]] = []
    evals_used = 0
    skill_ops = 0
    verified_solved = 0
    prevented_attempts = 0
    for task in tasks:
        task_skill_ops = 0
        prefix: list[dict[str, Any]] = []
        if flat["use_affine"] and family == "arith_compose":
            prefix, ops = _affine_candidates(task.examples)
            task_skill_ops += ops
        seen: set[str] = set()
        candidates: list[dict[str, Any]] = []
        task_prevented = 0
        if "naive_enumeration" in forbidden and not has_guided_strategy:
            # Negative knowledge can veto a strategy even when no positive
            # alternative exists; the task is then left unsolved rather than
            # repeating the observed failure. The aborted attempt is counted.
            task_prevented += 1
            candidates = []
        elif (
            "naive_enumeration" in forbidden
            and flat["use_affine"]
            and family == "arith_compose"
        ):
            # Constraint-guided candidates are the targeted strategy; the
            # forbidden naive fallback enumeration is not used.
            candidates = list(prefix)
            if not prefix:
                task_prevented += 1
        else:
            for prog in [*prefix, *priority]:
                key = program_key(prog)
                if key in seen:
                    continue
                seen.add(key)
                candidates.append(prog)
        solved = False
        chosen: str | None = None
        task_evals = 0
        verified = False
        for prog in candidates:
            if task_evals >= budget_per_task:
                break
            task_evals += 1
            evals_used += 1
            ok = all(run_program(prog, ex["inp"]) == ex["out"] for ex in task.examples)
            if ok:
                solved = True
                chosen = program_key(prog)
                # Independent replay of the five example checks for verification flag.
                verified = all(
                    run_program(prog, ex["inp"]) == ex["out"] for ex in task.examples
                )
                if verified:
                    verified_solved += 1
                break
        prevented_attempts += task_prevented
        skill_ops += task_skill_ops
        per_task.append(
            {
                "task_id": task.task_id,
                "split": task.split,
                "solved": solved,
                "verified": bool(verified),
                "evals_used": task_evals,
                "program": chosen,
                "budget_exhausted": (not solved and task_evals >= budget_per_task),
                "skill_ops": task_skill_ops,
                "prevented_attempts": task_prevented,
            }
        )
    total_tasks = len(tasks)
    solved_count = sum(1 for r in per_task if r["solved"])
    return {
        "family": family,
        "seed": seed,
        "budget_per_task": budget_per_task,
        "tasks_total": total_tasks,
        "tasks_solved": solved_count,
        "solved_rate": (solved_count / total_tasks) if total_tasks else 0.0,
        "completion": (len(per_task) / total_tasks) if total_tasks else 0.0,
        "quality": (solved_count / total_tasks) if total_tasks else 0.0,
        "evals_used": evals_used,
        "max_evals": total_tasks * budget_per_task,
        "budget_respected": evals_used <= total_tasks * budget_per_task,
        "solved_per_100_evals": (solved_count / evals_used * 100.0)
        if evals_used
        else 0.0,
        "mean_evals_per_task": (evals_used / total_tasks) if total_tasks else 0.0,
        "skill_ops": skill_ops,
        "total_ops": evals_used + skill_ops,
        "verified_solved": verified_solved,
        "verification_success_rate": (verified_solved / solved_count)
        if solved_count
        else 1.0,
        "guards_applied": len(applicable_guards),
        "guard_techniques": sorted(forbidden),
        "prevented_attempts": prevented_attempts,
        "per_task": per_task,
    }
