"""Independent verification of run/task submissions.

Verification is local and evidence-oriented: it re-reads artifacts from
disk, verifies the artifact manifest hashes, optionally re-executes the
workload in a clean artifact dir, and compares observed metrics/hash to
the submitted/recorded values. Verification never mutates run artifacts.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from algolab.distributed.protocol import canonical_json, sha256_text, utc_now
from algolab.execution.artifacts import RunArtifacts, hash_file
from algolab.storage.run_repository import RunRepository
from algolab.workloads import get_workload


class VerificationError(RuntimeError):
    pass


@dataclass(frozen=True)
class VerificationRecord:
    verification_id: str
    task_id: str
    experiment_id: str
    submission_id: str | None
    verdict: str
    reason: str
    observed_hash: str | None = None
    expected_hash: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def _insert(
    conn: sqlite3.Connection,
    rec: VerificationRecord,
    *,
    verifier: str,
    payload: dict[str, Any],
) -> None:
    with conn:
        conn.execute(
            """INSERT INTO verifications(verification_id,task_id,experiment_id,submission_id,verifier,verdict,reason,observed_hash,expected_hash,payload,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                rec.verification_id,
                rec.task_id,
                rec.experiment_id,
                rec.submission_id,
                verifier,
                rec.verdict,
                rec.reason,
                rec.observed_hash,
                rec.expected_hash,
                canonical_json(payload),
                utc_now(),
            ),
        )


def _artifact_manifest_hash(artifacts: RunArtifacts) -> str | None:
    p = artifacts.dir / "artifact_manifest.json"
    if not p.is_file():
        return None
    return hash_file(p)


def verify_task_artifacts(
    conn: sqlite3.Connection,
    *,
    task_id: str,
    submission_id: str | None = None,
    verifier: str = "local-verifier",
    artifacts_dir: Path,
) -> VerificationRecord:
    run = RunRepository(conn, producer=verifier).get(task_id)
    artifacts = RunArtifacts(artifacts_dir, task_id)
    payload: dict[str, Any] = {"task_id": task_id, "artifact_dir": str(artifacts.dir)}
    if not artifacts.dir.exists():
        rec = VerificationRecord(
            f"VER-{os.urandom(8).hex()}",
            task_id,
            run.experiment_id,
            submission_id,
            "FAILED",
            "artifact directory missing",
        )
        _insert(conn, rec, verifier=verifier, payload=payload)
        return rec
    manifest_ok = artifacts.verify_manifest()
    manifest_hash = _artifact_manifest_hash(artifacts)
    payload["artifact_manifest_ok"] = manifest_ok
    payload["artifact_manifest_hash"] = manifest_hash
    expected_hash = None
    if submission_id:
        row = conn.execute(
            "SELECT artifact_manifest_hash, metrics, status FROM task_submissions WHERE submission_id=?",
            (submission_id,),
        ).fetchone()
        if row is None:
            rec = VerificationRecord(
                f"VER-{os.urandom(8).hex()}",
                task_id,
                run.experiment_id,
                submission_id,
                "FAILED",
                "submission not found",
                manifest_hash,
                None,
            )
            _insert(conn, rec, verifier=verifier, payload=payload)
            return rec
        expected_hash = row["artifact_manifest_hash"]
        payload["submission_status"] = row["status"]
        payload["submission_metrics"] = json.loads(row["metrics"] or "{}")
    # basic consistency checks
    completion = (
        artifacts.read_json("completion.json")
        if artifacts.file_exists("completion.json")
        else {}
    )
    metrics = (
        artifacts.read_json("metrics.json")
        if artifacts.file_exists("metrics.json")
        else None
    )
    payload["completion"] = completion
    payload["metrics"] = metrics
    if not manifest_ok:
        verdict, reason = "FAILED", "artifact manifest hash verification failed"
    elif completion.get("status") != run.status:
        verdict, reason = (
            "FAILED",
            f"completion status {completion.get('status')!r} != run status {run.status!r}",
        )
    elif run.status == "SUCCEEDED" and metrics is None:
        verdict, reason = "FAILED", "successful run missing metrics.json"
    elif expected_hash and manifest_hash and expected_hash != manifest_hash:
        verdict, reason = (
            "FAILED",
            "submission artifact manifest hash does not match observed artifact manifest hash",
        )
    else:
        verdict, reason = "VERIFIED", "artifacts present and hash-verified"
    rec = VerificationRecord(
        f"VER-{os.urandom(8).hex()}",
        task_id,
        run.experiment_id,
        submission_id,
        verdict,
        reason,
        manifest_hash,
        expected_hash,
    )
    _insert(conn, rec, verifier=verifier, payload=payload)
    return rec


def replay_task(
    conn: sqlite3.Connection,
    *,
    task_id: str,
    artifacts_dir: Path,
    verifier: str = "local-verifier",
    submission_id: str | None = None,
) -> VerificationRecord:
    """Re-execute the workload with the recorded config/seed in a temp dir and compare metrics."""
    run = RunRepository(conn, producer=verifier).get(task_id)
    adapter = get_workload(run.workload)
    tmp = artifacts_dir / "_verification" / task_id / f"replay-{os.urandom(4).hex()}"
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "resolved_config.json").write_text(
        json.dumps(run.config, sort_keys=True, indent=2), encoding="utf-8"
    )
    argv = adapter.command(tmp, run.config, run.seed)
    env = os.environ.copy()
    # make local package importable when running from repo root
    src = Path(__file__).resolve().parents[2]
    pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(src) + (os.pathsep + pp if pp else "")
    proc = subprocess.run(
        argv,
        shell=False,
        cwd=tmp,
        env=env,
        capture_output=True,
        text=True,
        timeout=adapter.timeout_seconds(run.config),
    )
    payload: dict[str, Any] = {
        "argv": argv,
        "returncode": proc.returncode,
        "stdout_tail": proc.stdout[-1000:],
        "stderr_tail": proc.stderr[-1000:],
    }
    observed_hash = None
    expected_hash = None
    if proc.returncode != 0:
        rec = VerificationRecord(
            f"VER-{os.urandom(8).hex()}",
            task_id,
            run.experiment_id,
            submission_id,
            "FAILED",
            f"replay command failed with exit {proc.returncode}",
        )
        _insert(conn, rec, verifier=verifier, payload=payload)
        return rec
    metrics_path = tmp / "metrics.json"
    if not metrics_path.exists():
        rec = VerificationRecord(
            f"VER-{os.urandom(8).hex()}",
            task_id,
            run.experiment_id,
            submission_id,
            "FAILED",
            "replay produced no metrics.json",
        )
        _insert(conn, rec, verifier=verifier, payload=payload)
        return rec
    observed = json.loads(metrics_path.read_text(encoding="utf-8"))
    adapter.validate_metrics(observed)
    expected = run.metrics
    # compare stable scientific metrics only
    ignore = {"elapsed_s"}
    obs_f = {k: v for k, v in observed.items() if k not in ignore}
    exp_f = {k: v for k, v in expected.items() if k not in ignore}
    observed_hash = sha256_text(canonical_json(obs_f))
    expected_hash = sha256_text(canonical_json(exp_f))
    payload["observed_metrics"] = observed
    payload["expected_metrics"] = expected
    verdict = "VERIFIED" if obs_f == exp_f else "FAILED"
    reason = (
        "replay metrics matched recorded metrics"
        if verdict == "VERIFIED"
        else "replay metrics differed from recorded metrics"
    )
    rec = VerificationRecord(
        f"VER-{os.urandom(8).hex()}",
        task_id,
        run.experiment_id,
        submission_id,
        verdict,
        reason,
        observed_hash,
        expected_hash,
    )
    _insert(conn, rec, verifier=verifier, payload=payload)
    return rec


def list_verifications(
    conn: sqlite3.Connection,
    task_id: str | None = None,
    experiment_id: str | None = None,
) -> list[dict[str, Any]]:
    q = "SELECT * FROM verifications WHERE 1=1"
    params: list[Any] = []
    if task_id:
        q += " AND task_id=?"
        params.append(task_id)
    if experiment_id:
        q += " AND experiment_id=?"
        params.append(experiment_id)
    q += " ORDER BY created_at, verification_id"
    rows = conn.execute(q, params).fetchall()
    return [
        {k: row[k] for k in row.keys()}
        | {"payload": json.loads(row["payload"] or "{}")}
        for row in rows
    ]
