"""Versioned strategy representation for Protocol 245.

A StrategyPolicy is a structured config (no code rewrite). It controls how
candidate programs are prioritized/evaluated by the deterministic solver.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

STRATEGY_SCHEMA_VERSION = "collab-strategy/1.0"


@dataclass(frozen=True)
class StrategyPolicy:
    policy_id: str
    name: str
    version: int
    operator_weights: dict[str, float] = field(default_factory=dict)
    exploration_epsilon: float = 0.0
    beam_width: int = 4
    cost_penalty: float = 0.1
    max_program_len: int = 3
    parent_id: str | None = None
    rationale: str = ""
    schema_version: str = STRATEGY_SCHEMA_VERSION

    def validate(self) -> None:
        if not self.policy_id:
            raise ValueError("policy_id required")
        if self.version < 1:
            raise ValueError("version must be >= 1")
        if not (0.0 <= self.exploration_epsilon <= 0.5):
            raise ValueError("exploration_epsilon out of range")
        if not (1 <= self.beam_width <= 16):
            raise ValueError("beam_width out of range")
        if self.cost_penalty < 0:
            raise ValueError("cost_penalty must be >= 0")
        if not (1 <= self.max_program_len <= 4):
            raise ValueError("max_program_len out of range")

    def content(self) -> dict[str, Any]:
        return asdict(self)

    def checksum(self) -> str:
        payload = json.dumps(self.content(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def with_updates(self, **changes: Any) -> "StrategyPolicy":
        base = asdict(self)
        base.update(changes)
        # new id if content changes
        base.pop("policy_id", None)
        candidate = StrategyPolicy(policy_id="tmp", **{k: v for k, v in base.items() if k != "policy_id"})
        cid = "pol_" + hashlib.sha256(json.dumps(candidate.content(), sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]
        return StrategyPolicy(**{**asdict(candidate), "policy_id": cid})


def default_baseline_policy() -> StrategyPolicy:
    return StrategyPolicy(
        policy_id="pol_baseline_v1",
        name="conventional-static",
        version=1,
        operator_weights={},  # uniform
        exploration_epsilon=0.0,
        beam_width=4,
        cost_penalty=0.1,
        max_program_len=3,
        parent_id=None,
        rationale="Fixed hand-specified baseline: uniform priorities, no learning.",
    )


def policy_diff(before: StrategyPolicy, after: StrategyPolicy) -> dict[str, dict[str, Any]]:
    b, a = asdict(before), asdict(after)
    diff: dict[str, dict[str, Any]] = {}
    for k in sorted(set(b) | set(a)):
        if b.get(k) != a.get(k):
            diff[k] = {"before": b.get(k), "after": a.get(k)}
    return diff
