"""Local-first distributed coordinator.

Uses the existing SQLite run queue as the source of truth for task leasing
and adds worker registration, task envelopes, and append-only submission
records. This supports multiple local worker processes safely; transport
is abstracted so a future HTTP/P2P layer can carry the same envelopes.
"""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from typing import Any

from algolab.core.ids import new_id
from algolab.distributed.protocol import (
    WorkerIdentity,
    canonical_json,
    local_capabilities,
    make_local_worker_id,
    submission_fingerprint,
    task_envelope_from_run,
    utc_now,
)
from algolab.storage.run_repository import RunRepository


class CoordinatorError(RuntimeError):
    pass


@dataclass(frozen=True)
class SubmissionResult:
    submission_id: str
    accepted: bool
    duplicate: bool
    reason: str


class Coordinator:
    def __init__(self, conn: sqlite3.Connection, producer: str = "algolab"):
        self.conn = conn
        self.producer = producer

    def register_worker(
        self,
        *,
        worker_id: str | None = None,
        worker_kind: str = "local_process",
        capabilities: dict[str, Any] | None = None,
    ) -> WorkerIdentity:
        wid = worker_id or make_local_worker_id()
        caps = capabilities or local_capabilities()
        ident = WorkerIdentity(
            worker_id=wid,
            worker_kind=worker_kind,
            hostname=os.uname().nodename,
            pid=os.getpid(),
            capabilities=caps,
        )
        now = utc_now()
        with self.conn:
            self.conn.execute(
                """
                INSERT INTO workers(worker_id, worker_kind, hostname, pid, capabilities, protocol_version, status, registered_at, last_heartbeat_at, revoked_at)
                VALUES(?,?,?,?,?,?, 'active', ?, ?, NULL)
                ON CONFLICT(worker_id) DO UPDATE SET
                  worker_kind=excluded.worker_kind,
                  hostname=excluded.hostname,
                  pid=excluded.pid,
                  capabilities=excluded.capabilities,
                  protocol_version=excluded.protocol_version,
                  status='active',
                  last_heartbeat_at=excluded.last_heartbeat_at,
                  revoked_at=NULL
                """,
                (
                    ident.worker_id,
                    ident.worker_kind,
                    ident.hostname,
                    ident.pid,
                    canonical_json(ident.capabilities),
                    ident.protocol_version,
                    now,
                    now,
                ),
            )
        return ident

    def heartbeat(self, worker_id: str) -> None:
        now = utc_now()
        with self.conn:
            cur = self.conn.execute(
                "UPDATE workers SET last_heartbeat_at=?, status='active' WHERE worker_id=? AND status!='revoked'",
                (now, worker_id),
            )
            if cur.rowcount != 1:
                raise CoordinatorError(f"unknown or revoked worker {worker_id}")

    def list_workers(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM workers ORDER BY registered_at DESC, worker_id"
        ).fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "worker_id": r["worker_id"],
                    "worker_kind": r["worker_kind"],
                    "hostname": r["hostname"],
                    "pid": r["pid"],
                    "capabilities": json.loads(r["capabilities"]),
                    "protocol_version": r["protocol_version"],
                    "status": r["status"],
                    "registered_at": r["registered_at"],
                    "last_heartbeat_at": r["last_heartbeat_at"],
                    "revoked_at": r["revoked_at"],
                }
            )
        return out

    def revoke_worker(self, worker_id: str, reason: str = "revoked") -> None:
        with self.conn:
            cur = self.conn.execute(
                "UPDATE workers SET status='revoked', revoked_at=? WHERE worker_id=?",
                (utc_now(), worker_id),
            )
            if cur.rowcount != 1:
                raise CoordinatorError(f"unknown worker {worker_id}")
            self.conn.execute(
                "INSERT INTO events(event_id,entity_type,entity_id,mutation,old_state,new_state,payload,producer,created_at,trace_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    new_id("EVT") if False else f"EVT-{os.urandom(8).hex()}",
                    "worker",
                    worker_id,
                    "revoked",
                    "active",
                    "revoked",
                    canonical_json({"reason": reason}),
                    self.producer,
                    utc_now(),
                    None,
                ),
            )

    def list_tasks(self, experiment_id: str | None = None) -> list[dict[str, Any]]:
        runs = RunRepository(self.conn, producer=self.producer).list_runs(
            experiment_id=experiment_id
        )
        return [
            task_envelope_from_run(r)
            | {
                "status": r.status,
                "worker_id": r.worker_id,
                "lease_expires_at": r.lease_expires_at,
                "error_code": r.error_code,
            }
            for r in runs
        ]

    def get_task(self, task_id: str) -> dict[str, Any]:
        run = RunRepository(self.conn, producer=self.producer).get(task_id)
        env = task_envelope_from_run(run)
        env.update(
            {
                "status": run.status,
                "worker_id": run.worker_id,
                "lease_expires_at": run.lease_expires_at,
                "error_code": run.error_code,
                "artifact_dir": run.artifact_dir,
            }
        )
        return env

    def record_submission(
        self,
        *,
        task_id: str,
        experiment_id: str,
        worker_id: str,
        status: str,
        metrics: dict[str, Any] | None,
        artifact_manifest_hash: str | None,
        error_code: str | None,
        payload: dict[str, Any],
    ) -> SubmissionResult:
        # validate worker exists / active
        row = self.conn.execute(
            "SELECT status FROM workers WHERE worker_id=?", (worker_id,)
        ).fetchone()
        if row is None:
            # auto-register local worker for compatibility
            self.register_worker(worker_id=worker_id)
        elif row["status"] == "revoked":
            raise CoordinatorError(f"revoked worker cannot submit: {worker_id}")

        fp = submission_fingerprint(
            task_id=task_id,
            worker_id=worker_id,
            status=status,
            metrics=metrics,
            artifact_manifest_hash=artifact_manifest_hash,
            error_code=error_code,
        )
        # duplicate-content detection
        existing = self.conn.execute(
            "SELECT submission_id FROM task_submissions WHERE task_id=? AND fingerprint=?",
            (task_id, fp),
        ).fetchone()
        if existing is not None:
            return SubmissionResult(
                str(existing["submission_id"]),
                accepted=False,
                duplicate=True,
                reason="duplicate submission fingerprint for task",
            )

        # prevent conflicting accepted success for same task from different worker
        if status == "SUCCEEDED":
            accepted = self.conn.execute(
                "SELECT submission_id, worker_id, artifact_manifest_hash FROM task_submissions WHERE task_id=? AND status='SUCCEEDED'",
                (task_id,),
            ).fetchone()
            if accepted is not None:
                # allow same worker same manifest hash only (idempotent replay), else conflict
                if str(accepted["worker_id"]) != worker_id or str(
                    accepted["artifact_manifest_hash"] or ""
                ) != str(artifact_manifest_hash or ""):
                    sid = f"SUB-{os.urandom(8).hex()}"
                    with self.conn:
                        self.conn.execute(
                            """INSERT INTO task_submissions(submission_id,task_id,experiment_id,worker_id,status,fingerprint,metrics,artifact_manifest_hash,error_code,payload,created_at)
                               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                            (
                                sid,
                                task_id,
                                experiment_id,
                                worker_id,
                                "CONFLICT",
                                fp,
                                canonical_json(metrics or {}),
                                artifact_manifest_hash,
                                "conflicting_submission",
                                canonical_json(
                                    payload
                                    | {"conflict_with": str(accepted["submission_id"])}
                                ),
                                utc_now(),
                            ),
                        )
                    return SubmissionResult(
                        sid,
                        accepted=False,
                        duplicate=False,
                        reason="conflicting successful submission already accepted for task",
                    )

        sid = f"SUB-{os.urandom(8).hex()}"
        try:
            with self.conn:
                self.conn.execute(
                    """INSERT INTO task_submissions(submission_id,task_id,experiment_id,worker_id,status,fingerprint,metrics,artifact_manifest_hash,error_code,payload,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        sid,
                        task_id,
                        experiment_id,
                        worker_id,
                        status,
                        fp,
                        canonical_json(metrics or {}),
                        artifact_manifest_hash,
                        error_code,
                        canonical_json(payload),
                        utc_now(),
                    ),
                )
        except sqlite3.IntegrityError as exc:
            # unique(task_id,fingerprint) race
            row = self.conn.execute(
                "SELECT submission_id FROM task_submissions WHERE task_id=? AND fingerprint=?",
                (task_id, fp),
            ).fetchone()
            if row is not None:
                return SubmissionResult(
                    str(row["submission_id"]),
                    accepted=False,
                    duplicate=True,
                    reason="duplicate submission fingerprint for task",
                )
            raise CoordinatorError(f"submission rejected: {exc}") from exc
        return SubmissionResult(sid, accepted=True, duplicate=False, reason="accepted")

    def list_submissions(
        self, task_id: str | None = None, experiment_id: str | None = None
    ) -> list[dict[str, Any]]:
        q = "SELECT * FROM task_submissions WHERE 1=1"
        params: list[Any] = []
        if task_id:
            q += " AND task_id=?"
            params.append(task_id)
        if experiment_id:
            q += " AND experiment_id=?"
            params.append(experiment_id)
        q += " ORDER BY created_at, submission_id"
        rows = self.conn.execute(q, params).fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "submission_id": r["submission_id"],
                    "task_id": r["task_id"],
                    "experiment_id": r["experiment_id"],
                    "worker_id": r["worker_id"],
                    "status": r["status"],
                    "fingerprint": r["fingerprint"],
                    "metrics": json.loads(r["metrics"] or "{}"),
                    "artifact_manifest_hash": r["artifact_manifest_hash"],
                    "error_code": r["error_code"],
                    "payload": json.loads(r["payload"] or "{}"),
                    "created_at": r["created_at"],
                }
            )
        return out
