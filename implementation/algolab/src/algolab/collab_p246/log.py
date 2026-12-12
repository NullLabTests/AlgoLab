"""Append-only JSONL communication/provenance log for Protocol 246."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class AppendOnlyLog:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._last_hash = "GENESIS"
        self._count = 0
        if self.path.exists():
            # recover state for append continuation
            for line in self.path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                obj = json.loads(line)
                self._last_hash = obj["entry_hash"]
                self._count = int(obj["seq"])

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        body = dict(record)
        self._count += 1
        body["seq"] = self._count
        body["prev_hash"] = self._last_hash
        payload = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
        body["entry_hash"] = hashlib.sha256(payload).hexdigest()
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(body, sort_keys=True) + "\n")
        self._last_hash = body["entry_hash"]
        return body

    def verify(self) -> tuple[bool, list[str]]:
        errors: list[str] = []
        prev = "GENESIS"
        seq = 0
        if not self.path.exists():
            return True, []
        for i, line in enumerate(self.path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            obj = json.loads(line)
            seq += 1
            if obj.get("seq") != seq:
                errors.append(f"line {i}: seq mismatch expected {seq} got {obj.get('seq')}")
            if obj.get("prev_hash") != prev:
                errors.append(f"line {i}: prev_hash mismatch")
            claimed = obj.get("entry_hash")
            body = {k: v for k, v in obj.items() if k != "entry_hash"}
            payload = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
            actual = hashlib.sha256(payload).hexdigest()
            if claimed != actual:
                errors.append(f"line {i}: entry_hash mismatch")
            prev = claimed
        return (len(errors) == 0), errors
