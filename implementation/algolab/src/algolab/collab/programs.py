"""Bounded program grammar and evaluator for Protocol 245 tasks.

Programs are small typed expressions represented as dicts (JSON-serializable).
The grammar is intentionally small, closed, and deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

GRAMMAR_VERSION = "1.0.0"


# -------- arith programs: f(x)->int --------

def arith_programs() -> list[dict[str, Any]]:
    programs: list[dict[str, Any]] = []
    for a in range(-5, 6):
        for b in range(-6, 7):
            for m in (7, 11, 13, 17, 19):
                programs.append({"family": "arith", "op": "affine_mod", "a": a, "b": b, "m": m})
    return programs


def eval_arith(prog: dict[str, Any], x: int) -> int:
    return (int(prog["a"]) * int(x) + int(prog["b"])) % int(prog["m"])


# -------- list programs: f(xs)->int --------

LIST_MAP_OPS = ("identity", "add", "mul", "neg", "abs", "square")
LIST_AGGS = ("sum", "max", "min", "count_pos")


def list_programs() -> list[dict[str, Any]]:
    programs = []
    for op in LIST_MAP_OPS:
        for k in range(-3, 4):
            for agg in LIST_AGGS:
                # skip meaningless k for ops that don't use it
                if op in ("identity", "neg", "abs", "square") and k != 0:
                    continue
                programs.append({"family": "list", "map_op": op, "k": k, "agg": agg})
    return programs


def _list_map(x: int, op: str, k: int) -> int:
    if op == "identity":
        return x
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


def eval_list(prog: dict[str, Any], xs: list[int]) -> int:
    mapped = [_list_map(int(x), str(prog["map_op"]), int(prog["k"])) for x in xs]
    if not mapped:
        return 0
    agg = str(prog["agg"])
    if agg == "sum":
        return int(sum(mapped))
    if agg == "max":
        return int(max(mapped))
    if agg == "min":
        return int(min(mapped))
    if agg == "count_pos":
        return int(sum(1 for v in mapped if v > 0))
    raise ValueError(agg)


# -------- string programs: f(s)->str --------

STRING_OPS = ("identity", "upper", "lower", "reverse", "strip_vowels", "prefix_k", "suffix_k", "replace")


def string_programs() -> list[dict[str, Any]]:
    programs = []
    for op in STRING_OPS:
        for k in range(1, 5):
            for rf in ("a", "e", "i", "o", "u", "r", "s"):
                for rt in ("x", "y", "z", "q"):
                    if op not in ("prefix_k", "suffix_k") and k != 1:
                        continue
                    if op != "replace" and not (rf == "a" and rt == "x"):
                        continue
                    programs.append({"family": "string", "op": op, "k": k, "replace_from": rf, "replace_to": rt})
    return programs


def eval_string(prog: dict[str, Any], s: str) -> str:
    op, k = str(prog["op"]), int(prog["k"])
    rf, rt = str(prog.get("replace_from", "a")), str(prog.get("replace_to", "x"))
    s = str(s)
    if op == "identity":
        return s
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


# -------- registry --------

def programs_for_family(family: str) -> list[dict[str, Any]]:
    if family == "arith":
        return arith_programs()
    if family == "list":
        return list_programs()
    if family == "string":
        return string_programs()
    raise ValueError(family)


def run_program(prog: dict[str, Any], inp: Any) -> Any:
    fam = prog["family"]
    if fam == "arith":
        return eval_arith(prog, int(inp))
    if fam == "list":
        return eval_list(prog, list(inp))
    if fam == "string":
        return eval_string(prog, str(inp))
    raise ValueError(fam)


def program_key(prog: dict[str, Any]) -> str:
    items = sorted(prog.items())
    return "|".join(f"{k}={v}" for k, v in items)


def program_cost(prog: dict[str, Any]) -> float:
    # simple structural cost: longer / more specific programs cost slightly more
    fam = prog["family"]
    if fam == "arith":
        return 1.0 + abs(int(prog["a"])) * 0.05 + abs(int(prog["b"])) * 0.02
    if fam == "list":
        base = 1.0
        if prog["map_op"] != "identity":
            base += 0.3
        if prog["agg"] in ("count_pos",):
            base += 0.2
        return base
    if fam == "string":
        base = 1.0
        if prog["op"] != "identity":
            base += 0.2
        if prog["op"] == "replace":
            base += 0.3
        return base
    return 1.0
