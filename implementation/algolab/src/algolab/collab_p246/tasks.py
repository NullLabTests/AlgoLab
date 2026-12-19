"""Deterministic synthetic task suite for Protocol 246.

Families (frozen by this module version):
- arith_compose: f(x) = ((a*x + b) mod m) + c  (affine/mod + offset)
- list_transform: f(xs) = agg(map_op(xs, k)) with one composed aggregate (sum_absdiff)
- token_rewrite: f(s) = two-step deterministic token rewrite

Dev/holdout are disjoint by seed range. Holdout must never be used for search/selection.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

TASK_SUITE_VERSION = "246.1.0"
FAMILIES: tuple[str, ...] = ("arith_compose", "list_transform", "token_rewrite")
DEV_COUNT = 24
HOLDOUT_COUNT = 24
EXAMPLES_PER_TASK = 5
HOLDOUT_SEED_OFFSET = 1000
FAMILY_BASE_SEEDS: dict[str, int] = {
    "arith_compose": 110_000,
    "list_transform": 120_000,
    "token_rewrite": 130_000,
}


@dataclass(frozen=True)
class TaskInstance:
    task_id: str
    family: str
    split: str
    seed: int
    spec: dict[str, Any]
    examples: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _task_id(family: str, split: str, seed: int) -> str:
    raw = f"{family}:{split}:{seed}:{TASK_SUITE_VERSION}".encode()
    return "tsk246_" + hashlib.sha256(raw).hexdigest()[:16]


# ---- arith_compose ----

def _arith_spec(rng: random.Random) -> dict[str, Any]:
    return {
        "op": "affine_mod_offset",
        "a": rng.randint(-4, 4),
        "b": rng.randint(-8, 8),
        "m": rng.choice([5, 7, 9, 11, 13]),
        "c": rng.randint(-3, 3),
    }


def _arith_fn(spec: dict[str, Any]) -> Callable[[int], int]:
    a, b, m, c = int(spec["a"]), int(spec["b"]), int(spec["m"]), int(spec["c"])
    def f(x: int) -> int:
        return ((a * int(x) + b) % m) + c
    return f


def _arith_examples(rng: random.Random, spec: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    f = _arith_fn(spec)
    xs = list(range(-6, 7))
    rng.shuffle(xs)
    return tuple({"inp": int(x), "out": int(f(x))} for x in xs[:EXAMPLES_PER_TASK])


# ---- list_transform ----

_LIST_OPS = ("add", "mul", "neg", "abs", "square")


def _list_spec(rng: random.Random) -> dict[str, Any]:
    return {
        "map_op": rng.choice(_LIST_OPS),
        "k": rng.randint(-3, 3),
        "agg": rng.choice(["sum", "max", "min", "count_pos", "sum_absdiff"]),
    }


def _list_map(x: int, op: str, k: int) -> int:
    if op == "add":
        return x + k
    if op == "mul":
        return x * k
    if op == "neg":
        return -x
    if op == "abs":
        return abs(x)
    if op == "square":
        return x * x
    raise ValueError(op)


def _list_fn(spec: dict[str, Any]) -> Callable[[list[int]], int]:
    op, k, agg = str(spec["map_op"]), int(spec["k"]), str(spec["agg"])
    def f(xs: list[int]) -> int:
        mapped = [_list_map(int(x), op, k) for x in xs]
        if not mapped:
            return 0
        if agg == "sum":
            return int(sum(mapped))
        if agg == "max":
            return int(max(mapped))
        if agg == "min":
            return int(min(mapped))
        if agg == "count_pos":
            return int(sum(1 for v in mapped if v > 0))
        if agg == "sum_absdiff":
            # composed: sum of absolute differences from first element
            anchor = mapped[0]
            return int(sum(abs(v - anchor) for v in mapped))
        raise ValueError(agg)
    return f


def _list_examples(rng: random.Random, spec: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    f = _list_fn(spec)
    out = []
    for _ in range(EXAMPLES_PER_TASK):
        n = rng.randint(1, 5)
        xs = [rng.randint(-5, 5) for _ in range(n)]
        out.append({"inp": xs, "out": int(f(xs))})
    return tuple(out)


# ---- token_rewrite ----
# Two-step rewrite: step1 in {upper,lower,reverse,strip_digits,replace_vowels}
# step2 in {identity,prefix_k,suffix_k,wrap_star,drop_first}

_STEP1 = ("upper", "lower", "reverse", "strip_digits", "replace_vowels")
_STEP2 = ("identity", "prefix_k", "suffix_k", "wrap_star", "drop_first")


def _str_spec(rng: random.Random) -> dict[str, Any]:
    return {
        "step1": rng.choice(_STEP1),
        "step2": rng.choice(_STEP2),
        "k": rng.randint(1, 4),
        "replace_to": rng.choice(["x", "y", "z", "q"]),
    }


def _str_fn(spec: dict[str, Any]) -> Callable[[str], str]:
    step1, step2 = str(spec["step1"]), str(spec["step2"])
    k, rt = int(spec["k"]), str(spec["replace_to"])
    def f(s: str) -> str:
        s = str(s)
        # step 1
        if step1 == "upper":
            t = s.upper()
        elif step1 == "lower":
            t = s.lower()
        elif step1 == "reverse":
            t = s[::-1]
        elif step1 == "strip_digits":
            t = "".join(ch for ch in s if not ch.isdigit())
        elif step1 == "replace_vowels":
            t = "".join(rt if ch.lower() in "aeiou" else ch for ch in s)
        else:
            raise ValueError(step1)
        # step 2
        if step2 == "identity":
            return t
        if step2 == "prefix_k":
            return t[:k]
        if step2 == "suffix_k":
            return t[-k:]
        if step2 == "wrap_star":
            return f"*{t}*"
        if step2 == "drop_first":
            return t[1:] if t else t
        raise ValueError(step2)
    return f


def _str_examples(rng: random.Random, spec: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    f = _str_fn(spec)
    alphabet = "abcdefghijklmnopqrstuvwxyz0123"
    out = []
    for _ in range(EXAMPLES_PER_TASK):
        n = rng.randint(2, 8)
        s = "".join(rng.choice(alphabet) for _ in range(n))
        out.append({"inp": s, "out": f(s)})
    return tuple(out)


_SPEC = {"arith_compose": _arith_spec, "list_transform": _list_spec, "token_rewrite": _str_spec}
_EX = {"arith_compose": _arith_examples, "list_transform": _list_examples, "token_rewrite": _str_examples}


def generate_task(family: str, split: str, seed: int) -> TaskInstance:
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family!r}")
    if split not in ("dev", "holdout"):
        raise ValueError(f"unknown split {split!r}")
    rng = random.Random(seed)
    spec = _SPEC[family](rng)
    ex_rng = random.Random(seed ^ 0xA5A5_2460)
    examples = _EX[family](ex_rng, spec)
    return TaskInstance(task_id=_task_id(family, split, seed), family=family, split=split, seed=seed, spec=spec, examples=examples)


def generate_family(family: str) -> dict[str, list[TaskInstance]]:
    base = FAMILY_BASE_SEEDS[family]
    dev = [generate_task(family, "dev", base + i) for i in range(DEV_COUNT)]
    holdout = [generate_task(family, "holdout", base + HOLDOUT_SEED_OFFSET + i) for i in range(HOLDOUT_COUNT)]
    return {"dev": dev, "holdout": holdout}


def generate_suite() -> dict[str, dict[str, list[TaskInstance]]]:
    return {fam: generate_family(fam) for fam in FAMILIES}


def family_seeds(family: str) -> dict[str, list[int]]:
    base = FAMILY_BASE_SEEDS[family]
    return {
        "dev": [base + i for i in range(DEV_COUNT)],
        "holdout": [base + HOLDOUT_SEED_OFFSET + i for i in range(HOLDOUT_COUNT)],
    }


def suite_manifest() -> dict[str, Any]:
    return {
        "task_suite_version": TASK_SUITE_VERSION,
        "families": list(FAMILIES),
        "dev_count_per_family": DEV_COUNT,
        "holdout_count_per_family": HOLDOUT_COUNT,
        "examples_per_task": EXAMPLES_PER_TASK,
        "holdout_seed_offset": HOLDOUT_SEED_OFFSET,
        "family_base_seeds": FAMILY_BASE_SEEDS,
        "family_seeds": {f: family_seeds(f) for f in FAMILIES},
    }
