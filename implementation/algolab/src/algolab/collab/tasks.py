"""Deterministic synthetic task suite for Protocol 245.

Three distinct families, each with disjoint dev/holdout seed ranges.
Held-out instances are never exposed to policy generation/selection/modification.

Families
- arith:  f(x) = (a*x + b) mod m  (bounded affine/mod grammar)
- list:   f(xs) = aggregate(map/filter transform of xs) (bounded list grammar)
- string: f(s)  = case/slice/replace transform (bounded string grammar)

All generation is seeded and pure; no network, no data download.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

TASK_SUITE_VERSION = "1.0.0"

FAMILIES: tuple[str, ...] = ("arith", "list", "string")
DEV_COUNT = 24
HOLDOUT_COUNT = 24
EXAMPLES_PER_TASK = 5
HOLDOUT_SEED_OFFSET = 1000

# Family base seeds (frozen). dev: [base, base+DEV_COUNT)
# holdout: [base+HOLDOUT_SEED_OFFSET, base+HOLDOUT_SEED_OFFSET+HOLDOUT_COUNT)
FAMILY_BASE_SEEDS: dict[str, int] = {
    "arith": 10_000,
    "list": 20_000,
    "string": 30_000,
}


@dataclass(frozen=True)
class TaskInstance:
    task_id: str
    family: str
    split: str  # dev | holdout
    seed: int
    spec: dict[str, Any]
    examples: tuple[dict[str, Any], ...]  # {inp, out}

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _task_id(family: str, split: str, seed: int) -> str:
    raw = f"{family}:{split}:{seed}:{TASK_SUITE_VERSION}".encode()
    return "tsk_" + hashlib.sha256(raw).hexdigest()[:16]


# ----------------------- arith -----------------------

def _arith_spec(rng: random.Random) -> dict[str, Any]:
    return {
        "op": "affine_mod",
        "a": rng.randint(-5, 5),
        "b": rng.randint(-9, 9),
        "m": rng.choice([7, 11, 13, 17, 19]),
    }


def _arith_fn(spec: dict[str, Any]) -> Callable[[int], int]:
    a, b, m = int(spec["a"]), int(spec["b"]), int(spec["m"])

    def f(x: int) -> int:
        return (a * int(x) + b) % m

    return f


def _arith_examples(rng: random.Random, spec: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    f = _arith_fn(spec)
    xs = list(range(-6, 7))
    rng.shuffle(xs)
    return tuple({"inp": int(x), "out": int(f(x))} for x in xs[:EXAMPLES_PER_TASK])


# ----------------------- list -----------------------

_LIST_OPS = ("add", "mul", "neg", "abs", "square")


def _list_spec(rng: random.Random) -> dict[str, Any]:
    return {
        "map_op": rng.choice(_LIST_OPS),
        "k": rng.randint(-3, 3),
        "agg": rng.choice(["sum", "max", "min", "count_pos"]),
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


# ----------------------- string -----------------------

_STR_OPS = ("upper", "lower", "reverse", "strip_vowels", "prefix_k", "suffix_k")


def _string_spec(rng: random.Random) -> dict[str, Any]:
    return {
        "op": rng.choice(_STR_OPS),
        "k": rng.randint(1, 4),
        "replace_from": rng.choice(["a", "e", "i", "o", "u", "r", "s"]),
        "replace_to": rng.choice(["x", "y", "z", "q"]),
    }


def _string_fn(spec: dict[str, Any]) -> Callable[[str], str]:
    op, k = str(spec["op"]), int(spec["k"])
    rf, rt = str(spec["replace_from"]), str(spec["replace_to"])

    def f(s: str) -> str:
        s = str(s)
        if op == "upper":
            return s.upper()
        if op == "lower":
            return s.lower()
        if op == "reverse":
            return s[::-1]
        if op == "strip_vowels":
            return "".join(ch for ch in s if ch.lower() not in "aeiou")
        if op == "prefix_k":
            return s[:k]
        if op == "suffix_k":
            return s[-k:]
        if op == "replace":
            return s.replace(rf, rt)
        raise ValueError(op)

    return f


def _string_examples(rng: random.Random, spec: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    f = _string_fn(spec)
    alphabet = "abcdefghijklmnopqrstuvwxyz"
    out = []
    for _ in range(EXAMPLES_PER_TASK):
        n = rng.randint(1, 8)
        s = "".join(rng.choice(alphabet) for _ in range(n))
        out.append({"inp": s, "out": f(s)})
    return tuple(out)


# ----------------------- public api -----------------------

_SPEC = {"arith": _arith_spec, "list": _list_spec, "string": _string_spec}
_EX = {"arith": _arith_examples, "list": _list_examples, "string": _string_examples}


def generate_task(family: str, split: str, seed: int) -> TaskInstance:
    if family not in FAMILIES:
        raise ValueError(f"unknown family {family!r}")
    if split not in ("dev", "holdout"):
        raise ValueError(f"unknown split {split!r}")
    rng = random.Random(seed)
    spec = _SPEC[family](rng)
    # examples use a derived RNG so spec and examples are stable but separated
    ex_rng = random.Random(seed ^ 0xA5A5_1234)
    examples = _EX[family](ex_rng, spec)
    return TaskInstance(
        task_id=_task_id(family, split, seed),
        family=family,
        split=split,
        seed=seed,
        spec=spec,
        examples=examples,
    )


def generate_family(family: str) -> dict[str, list[TaskInstance]]:
    base = FAMILY_BASE_SEEDS[family]
    dev = [generate_task(family, "dev", base + i) for i in range(DEV_COUNT)]
    holdout = [
        generate_task(family, "holdout", base + HOLDOUT_SEED_OFFSET + i)
        for i in range(HOLDOUT_COUNT)
    ]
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
