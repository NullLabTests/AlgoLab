"""Append-only communication/provenance log for Protocol 245.

JSONL file with hash chain. Tampering (edit/delete/reorder) breaks verification.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from algolab.util import utc_now

LOG_SCHEMA_VERSION = "collab-log/1.0"


def _sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class LogEntry:
    seq: int
    prev_hash: str
    entry_hash: str
    record: dict[str, Any]


class AppendOnlyLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._seq = 0
        self._last_hash = "GENESIS"
        if self.path.exists():
            # load to continue
            entries = list(self.read_all())
            if entries:
                last = entries[-1]
                self._seq = int(last["seq"])
                self._last_hash = str(last["entry_hash"])

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        self._seq += 1
        payload = {
            "schema_version": LOG_SCHEMA_VERSION,
            "seq": self._seq,
            "prev_hash": self._last_hash,
            "timestamp_utc": utc_now(),
            "record": record,
        }
        # hash over canonical payload without entry_hash
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        entry_hash = _sha256_text(canonical)
        payload["entry_hash"] = entry_hash
        line = json.dumps(payload, sort_keys=True, ensure_ascii=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
        self._last_hash = entry_hash
        return payload

    def read_all(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        out = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                out.append(json.loads(line))
        return out

    @staticmethod
    def verify_entries(entries: Iterable[dict[str, Any]]) -> tuple[bool, list[str]]:
        errors: list[str] = []
        prev = "GENESIS"
        seen = 0
        for i, e in enumerate(entries, start=1):
            seen += 1
            if e.get("seq") != i:
                errors.append(f"seq mismatch at index {i}: got {e.get('seq')}")
            if e.get("prev_hash") != prev:
                errors.append(f"prev_hash mismatch at seq {e.get('seq')}")
            copy = dict(e)
            claimed = copy.pop("entry_hash", None)
            canonical = json.dumps(copy, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            actual = _sha256_text(canonical)
            if claimed != actual:
                errors.append(f"entry_hash mismatch at seq {e.get('seq')}")
            prev = str(claimed)
        if seen == 0:
            return True, []
        return (len(errors) == 0), errors

    def verify(self) -> tuple[bool, list[str]]:
        return self.verify_entries(self.read_all())
