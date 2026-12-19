"""Append-only hash-chained logs for adaptive-skills provenance.

The log is deliberately independent of the main SQLite event store so the
adaptive-skills subsystem stays purely additive and can be exercised in
isolation. Every record is canonical JSON followed by a sha256 chain.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from algolab.util import utc_now

from .errors import ProvenanceIntegrityError

GENESIS_HASH = "GENESIS"


def canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class HashChainedLog:
    """Append-only JSONL log with seq/prev_hash/entry_hash fields."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            self.path.write_text("", encoding="utf-8")

    def read_entries(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        for line_no, line in enumerate(
            self.path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ProvenanceIntegrityError(
                    f"{self.path}:{line_no}: invalid JSON: {exc}"
                ) from exc
            if not isinstance(obj, dict):
                raise ProvenanceIntegrityError(
                    f"{self.path}:{line_no}: record is not an object"
                )
            entries.append(obj)
        return entries

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        entries = self.read_entries()
        last_hash = str(entries[-1]["entry_hash"]) if entries else GENESIS_HASH
        seq = (int(entries[-1]["seq"]) + 1) if entries else 1
        body = dict(record)
        body["seq"] = seq
        body["prev_hash"] = last_hash
        if "recorded_at" not in body:
            body["recorded_at"] = body.get("timestamp") or utc_now()
        payload = canonical_json(body).encode("utf-8")
        body["entry_hash"] = sha256_bytes(payload)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(canonical_json(body) + "\n")
        return body

    def verify(self) -> tuple[bool, list[str]]:
        errors: list[str] = []
        try:
            entries = self.read_entries()
        except ProvenanceIntegrityError as exc:
            return False, [str(exc)]
        prev = GENESIS_HASH
        for idx, entry in enumerate(entries, start=1):
            if entry.get("seq") != idx:
                errors.append(f"entry {idx}: non-contiguous seq {entry.get('seq')!r}")
            if entry.get("prev_hash") != prev:
                errors.append(f"entry {idx}: prev_hash mismatch")
            claimed = entry.get("entry_hash")
            body = {k: v for k, v in entry.items() if k != "entry_hash"}
            actual = sha256_bytes(canonical_json(body).encode("utf-8"))
            if claimed != actual:
                errors.append(f"entry {idx}: entry_hash mismatch")
            prev = str(claimed)
        return not errors, errors
