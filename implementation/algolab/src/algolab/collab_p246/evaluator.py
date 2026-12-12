"""Deterministic evaluator: scores a strategy on a task split under a fixed eval budget.

Budget unit = one program evaluation against one task's example set.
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
        op = str(prog.get("op") or prog.get("step1") or prog.get("map_op") or "identity")
        w = policy.operator_weights.get(f"op:{op}", 0.0)
    return float(w) - policy.cost_penalty * float(program_cost(prog))


def _ordered_programs(family: str, policy: StrategyPolicy, rng: random.Random) -> list[dict[str, Any]]:
    progs = programs_for_family(family)
    scored = []
    for p in progs:
        noise = rng.random() * policy.exploration_epsilon
        scored.append((_program_priority(p, policy) + noise, program_key(p), p))
    scored.sort(key=lambda x: (-x[0], x[1]))
    # beam_width interpreted as priority tiers: keep top beam_width*chunk but at least 1
    # (simple, deterministic). We keep full list to allow fixed-budget consumption.
    return [p for _, _, p in scored]


def evaluate_strategy(*, family: str, split: str, tasks: list[TaskInstance], policy: StrategyPolicy, budget_evals: int, seed: int) -> EvalResult:
    if budget_evals < 0:
        raise ValueError("budget_evals must be >= 0")
    rng = random.Random(seed)
    ordered = _ordered_programs(family, policy, rng)
    # beam_width limits front window (deterministic truncation) to make policy meaningful
    window = max(1, min(len(ordered), policy.beam_width * 32))
    ordered = ordered[:window]
    evals_used = 0
    tasks_solved = 0
    per_task: list[dict[str, Any]] = []
    for task in tasks:
        solved = False
        chosen = None
        for prog in ordered:
            if evals_used >= budget_evals:
                break
            evals_used += 1
            ok = True
            for ex in task.examples:
                if run_program(prog, ex["inp"]) != ex["out"]:
                    ok = False
                    break
            if ok:
                solved = True
                chosen = program_key(prog)
                break
        if solved:
            tasks_solved += 1
        per_task.append({"task_id": task.task_id, "solved": solved, "program": chosen})
        if evals_used >= budget_evals:
            # remaining tasks are unsolved due to budget exhaustion
            # but we still record them as not attempted/unsolved for accounting
            pass
    # If budget exhausted mid-loop, mark remaining tasks
    if len(per_task) < len(tasks):
        for task in tasks[len(per_task):]:
            per_task.append({"task_id": task.task_id, "solved": False, "program": None, "budget_exhausted": True})
    solved_per_100 = (tasks_solved / evals_used * 100.0) if evals_used else 0.0
    return EvalResult(
        family=family,
        split=split,
        budget_evals=budget_evals,
        evals_used=evals_used,
        tasks_total=len(tasks),
        tasks_solved=tasks_solved,
        solved_per_100_evals=solved_per_100,
        solved_rate=(tasks_solved / len(tasks)) if tasks else 0.0,
        per_task=tuple(per_task),
    )
