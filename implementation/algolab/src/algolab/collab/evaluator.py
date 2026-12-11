"""Deterministic evaluator: scores a strategy on a task split under a fixed eval budget.

Budget unit = one program-evaluation against a task's example set (one program
tested on all K examples of one task). This is the fixed, countable unit.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from .programs import program_cost, program_key, programs_for_family, run_program
from .strategy import StrategyPolicy
from .tasks import TaskInstance


@dataclass(frozen=True)
class EvalResult:
    family: str
    split: str
    budget_evals: int
    evals_used: int
    tasks_total: int
    tasks_solved: int
    solved_per_100_evals: float
    solved_rate: float
    per_task: tuple[dict[str, Any], ...]


def _program_priority(prog: dict[str, Any], policy: StrategyPolicy) -> float:
    key = program_key(prog)
    w = policy.operator_weights.get(key)
    if w is None:
        op = str(prog.get("op") or prog.get("map_op") or "identity")
        w = policy.operator_weights.get(f"op:{op}", 0.0)
    return float(w) - policy.cost_penalty * float(program_cost(prog))


def _ordered_programs(family: str, policy: StrategyPolicy, rng: random.Random) -> list[dict[str, Any]]:
    progs = programs_for_family(family)
    scored = []
    for p in progs:
        pri = _program_priority(p, policy)
        jitter = rng.uniform(0, 1) * policy.exploration_epsilon
        scored.append((-(pri + jitter), program_key(p), p))
    scored.sort()
    return [p for _, _, p in scored]


def solve_task(task: TaskInstance, prog: dict[str, Any]) -> bool:
    for ex in task.examples:
        if run_program(prog, ex["inp"]) != ex["out"]:
            return False
    return True


def evaluate_strategy(
    *,
    policy: StrategyPolicy,
    tasks: list[TaskInstance],
    budget_evals: int,
    seed: int,
    split: str,
) -> EvalResult:
    """Evaluate policy on tasks with fixed eval budget.

    Budget unit = one program evaluated against one task (all examples).
    The function ALWAYS consumes exactly `budget_evals` evaluations unless the
    total program space is exhausted (then raises). This enforces fixed-cost
    comparability across conditions.

    Strategy: round-robin over unsolved tasks; for each task try next candidate
    program from policy-ordered list (beam_width candidates per visit).
    """
    if not tasks:
        raise ValueError("no tasks")
    if budget_evals < 0:
        raise ValueError("budget_evals must be >= 0")
    family = tasks[0].family
    if any(t.family != family for t in tasks):
        raise ValueError("mixed families")
    if any(t.split != split for t in tasks):
        raise ValueError("mixed split")
    rng = random.Random(seed)
    ordered = _ordered_programs(family, policy, rng)
    beam = max(1, min(policy.beam_width, 16))

    solved: dict[str, dict[str, Any] | None] = {t.task_id: None for t in tasks}
    next_idx = {t.task_id: 0 for t in tasks}
    evals_used = 0
    active = [t.task_id for t in tasks]
    all_ids = [t.task_id for t in tasks]
    task_by_id = {t.task_id: t for t in tasks}
    cursor = 0
    while evals_used < budget_evals and active:
        tid = active[cursor % len(active)]
        task = task_by_id[tid]
        tried = 0
        progressed = False
        while tried < beam and evals_used < budget_evals and next_idx[tid] < len(ordered):
            prog = ordered[next_idx[tid]]
            next_idx[tid] += 1
            tried += 1
            evals_used += 1
            progressed = True
            if solve_task(task, prog):
                solved[tid] = {"program": prog, "eval_index": evals_used}
                active.remove(tid)
                cursor = cursor % max(1, len(active)) if active else 0
                break
        if not progressed:
            if tid in active:
                active.remove(tid)
            cursor = cursor % max(1, len(active)) if active else 0
            continue
        if tid in active:
            cursor = (cursor + 1) % len(active)

    # Deterministic budget consumption for comparability.
    if evals_used < budget_evals:
        scan_ids = list(all_ids)
        i = 0
        while evals_used < budget_evals and scan_ids:
            tid = scan_ids[i % len(scan_ids)]
            if next_idx[tid] < len(ordered):
                _ = ordered[next_idx[tid]]
                next_idx[tid] += 1
                evals_used += 1
            else:
                scan_ids.remove(tid)
                if not scan_ids:
                    break
                i = i % len(scan_ids)
                continue
            i += 1
        if evals_used < budget_evals:
            raise ValueError(
                f"budget_evals={budget_evals} exceeds total program space for family={family}"
            )

    tasks_solved = sum(1 for v in solved.values() if v is not None)
    per_task = []
    for t in tasks:
        info = solved[t.task_id]
        per_task.append({
            "task_id": t.task_id,
            "seed": t.seed,
            "solved": info is not None,
            "program": info["program"] if info else None,
        })
    solved_per_100 = (tasks_solved / evals_used * 100.0) if evals_used else 0.0
    return EvalResult(
        family=family,
        split=split,
        budget_evals=budget_evals,
        evals_used=evals_used,
        tasks_total=len(tasks),
        tasks_solved=tasks_solved,
        solved_per_100_evals=round(solved_per_100, 6),
        solved_rate=round(tasks_solved / len(tasks), 6),
        per_task=tuple(per_task),
    )
