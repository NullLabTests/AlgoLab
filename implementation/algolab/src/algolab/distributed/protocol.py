"""Distributed task/result protocol (v1).

This is a local-first, transport-agnostic protocol. It models the same
objects that a future network coordinator would carry: task envelopes,
worker identity/capabilities, leases, and signed-by-hash result
submissions. The current implementation uses SQLite for coordination and
the existing run/artifact system for execution.

Trust model: workers are untrusted. A submission is accepted for record
only after schema/identity checks; it never promotes evidence by itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import hashlib
import json
import socket
from typing import Any

PROTOCOL_VERSION = "algolab.task.v1"


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class WorkerIdentity:
    worker_id: str
    worker_kind: str  # local_process|local_thread|remote_http|future_p2p
    hostname: str
    pid: int | None
    capabilities: dict[str, Any]
    protocol_version: str = PROTOCOL_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "worker_id": self.worker_id,
            "worker_kind": self.worker_kind,
            "hostname": self.hostname,
            "pid": self.pid,
            "capabilities": self.capabilities,
            "protocol_version": self.protocol_version,
        }


def local_capabilities() -> dict[str, Any]:
    import os
    import platform

    return {
        "cpu_count": os.cpu_count() or 1,
        "platform": platform.platform(),
        "python": platform.python_version(),
        "machine": platform.machine(),
        "supports_subprocess": True,
        "supports_gpu": False,
        "network": "local",
    }


def make_local_worker_id(prefix: str = "worker") -> str:
    import os
    import uuid

    return f"{prefix}-{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"


def task_envelope_from_run(run: Any) -> dict[str, Any]:
    """Build a versioned task envelope from a RunRow-like object."""
    payload = {
        "protocol_version": PROTOCOL_VERSION,
        "task_id": run.run_id,
        "experiment_id": run.experiment_id,
        "candidate_id": run.candidate_id,
        "is_baseline": bool(run.is_baseline),
        "seed": int(run.seed),
        "workload": run.workload,
        "config": run.config,
        "config_fingerprint": run.config_fingerprint,
        "attempt_number": int(run.attempt_number),
        "max_attempts": int(run.max_attempts),
    }
    payload["task_hash"] = sha256_text(canonical_json(payload))
    return payload


def lease_expiry(now: str, seconds: float) -> str:
    base = datetime.fromisoformat(now)
    return (base + timedelta(seconds=seconds)).isoformat(timespec="seconds")


def submission_fingerprint(*, task_id: str, worker_id: str, status: str,
                           metrics: dict[str, Any] | None,
                           artifact_manifest_hash: str | None,
                           error_code: str | None) -> str:
    payload = {
        "task_id": task_id,
        "worker_id": worker_id,
        "status": status,
        "metrics": metrics or {},
        "artifact_manifest_hash": artifact_manifest_hash,
        "error_code": error_code,
    }
    return sha256_text(canonical_json(payload))
