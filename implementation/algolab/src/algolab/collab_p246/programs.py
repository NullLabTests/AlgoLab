"""Bounded program grammar and evaluator for Protocol 246 tasks."""

from __future__ import annotations

from typing import Any

GRAMMAR_VERSION = "246.1.0"


def arith_programs() -> list[dict[str, Any]]:
    programs: list[dict[str, Any]] = []
    for a in range(-4, 5):
        for b in range(-8, 9):
            for m in (5, 7, 9, 11, 13):
                for c in range(-3, 4):
                    programs.append({"family": "arith_compose", "op": "affine_mod_offset", "a": a, "b": b, "m": m, "c": c})
    return programs


def eval_arith(prog: dict[str, Any], x: int) -> int:
    return ((int(prog["a"]) * int(x) + int(prog["b"])) % int(prog["m"])) + int(prog["c"])


LIST_MAP_OPS = ("identity", "add", "mul", "neg", "abs", "square")
LIST_AGGS = ("sum", "max", "min", "count_pos", "sum_absdiff")


def list_programs() -> list[dict[str, Any]]:
    programs = []
    for op in LIST_MAP_OPS:
        for k in range(-3, 4):
            for agg in LIST_AGGS:
                if op in ("identity", "neg", "abs", "square") and k != 0:
                    continue
                programs.append({"family": "list_transform", "map_op": op, "k": k, "agg": agg})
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
    if agg == "sum_absdiff":
        anchor = mapped[0]
        return int(sum(abs(v - anchor) for v in mapped))
    raise ValueError(agg)


STEP1 = ("upper", "lower", "reverse", "strip_digits", "replace_vowels")
STEP2 = ("identity", "prefix_k", "suffix_k", "wrap_star", "drop_first")


def string_programs() -> list[dict[str, Any]]:
    programs = []
    for s1 in STEP1:
        for s2 in STEP2:
            for k in range(1, 5):
                for rt in ("x", "y", "z", "q"):
                    if s2 not in ("prefix_k", "suffix_k") and k != 1:
                        continue
                    if s1 != "replace_vowels" and rt != "x":
                        continue
                    programs.append({"family": "token_rewrite", "step1": s1, "step2": s2, "k": k, "replace_to": rt})
    return programs


def eval_string(prog: dict[str, Any], s: str) -> str:
    s1, s2 = str(prog["step1"]), str(prog["step2"])
    k, rt = int(prog["k"]), str(prog.get("replace_to", "x"))
    s = str(s)
    if s1 == "upper":
        t = s.upper()
    elif s1 == "lower":
        t = s.lower()
    elif s1 == "reverse":
        t = s[::-1]
    elif s1 == "strip_digits":
        t = "".join(ch for ch in s if not ch.isdigit())
    elif s1 == "replace_vowels":
        t = "".join(rt if ch.lower() in "aeiou" else ch for ch in s)
    else:
        raise ValueError(s1)
    if s2 == "identity":
        return t
    if s2 == "prefix_k":
        return t[:k]
    if s2 == "suffix_k":
        return t[-k:]
    if s2 == "wrap_star":
        return f"*{t}*"
    if s2 == "drop_first":
        return t[1:] if t else t
    raise ValueError(s2)


def programs_for_family(family: str) -> list[dict[str, Any]]:
    if family == "arith_compose":
        return arith_programs()
    if family == "list_transform":
        return list_programs()
    if family == "token_rewrite":
        return string_programs()
    raise ValueError(family)


def run_program(prog: dict[str, Any], inp: Any) -> Any:
    fam = prog["family"]
    if fam == "arith_compose":
        return eval_arith(prog, int(inp))
    if fam == "list_transform":
        return eval_list(prog, list(inp))
    if fam == "token_rewrite":
        return eval_string(prog, str(inp))
    raise ValueError(fam)


def program_key(prog: dict[str, Any]) -> str:
    items = sorted(prog.items())
    return "|".join(f"{k}={v}" for k, v in items)


def program_cost(prog: dict[str, Any]) -> float:
    fam = prog["family"]
    if fam == "arith_compose":
        return 1.0 + abs(int(prog["a"])) * 0.05 + abs(int(prog["b"])) * 0.02 + abs(int(prog["c"])) * 0.02
    if fam == "list_transform":
        base = 1.0
        if prog["map_op"] != "identity":
            base += 0.3
        if prog["agg"] in ("count_pos", "sum_absdiff"):
            base += 0.2
        return base
    if fam == "token_rewrite":
        base = 1.0
        if prog["step1"] != "lower":
            base += 0.2
        if prog["step2"] != "identity":
            base += 0.3
        return base
    return 1.0
