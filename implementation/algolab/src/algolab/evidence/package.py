"""Evidence package builder/verifier.

An evidence package is a machine-readable manifest that points to the
immutable run artifacts and records hashes needed for independent
verification. It does not copy large artifacts; it references them and
captures their hashes.
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

from algolab.distributed.protocol import canonical_json, sha256_text, utc_now
from algolab.execution.artifacts import RunArtifacts, hash_file
from algolab.storage.run_repository import RunRepository


class EvidenceError(RuntimeError):
    pass


STATUSES = {
    "PROPOSED",
    "REGISTERED",
    "RUNNING",
    "COMPLETED",
    "REPRODUCED",
    "VERIFIED",
    "PROMOTED",
    "REJECTED",
    "SUPERSEDED",
}
TRANSITIONS = {
    None: {"PROPOSED", "REGISTERED"},
    "PROPOSED": {"REGISTERED", "REJECTED", "SUPERSEDED"},
    "REGISTERED": {"RUNNING", "REJECTED", "SUPERSEDED"},
    "RUNNING": {"COMPLETED", "REJECTED", "SUPERSEDED"},
    "COMPLETED": {"REPRODUCED", "VERIFIED", "REJECTED", "SUPERSEDED"},
    "REPRODUCED": {"VERIFIED", "REJECTED", "SUPERSEDED"},
    "VERIFIED": {"PROMOTED", "REJECTED", "SUPERSEDED"},
    "PROMOTED": {"SUPERSEDED"},
    "REJECTED": {"SUPERSEDED"},
    "SUPERSEDED": set(),
}


def _pkg_hash(manifest: dict[str, Any]) -> str:
    copy = dict(manifest)
    copy.pop("package_hash", None)
    return sha256_text(canonical_json(copy))


def build_package(
    conn: sqlite3.Connection,
    *,
    experiment_id: str,
    artifacts_dir: Path,
    status: str = "COMPLETED",
) -> dict[str, Any]:
    if status not in STATUSES:
        raise EvidenceError(f"unknown status {status}")
    runs = RunRepository(conn).list_runs(experiment_id=experiment_id)
    if not runs:
        raise EvidenceError(f"no runs for experiment {experiment_id}")
    run_entries = []
    for run in runs:
        art = RunArtifacts(artifacts_dir, run.run_id)
        manifest_hash = (
            hash_file(art.dir / "artifact_manifest.json")
            if (art.dir / "artifact_manifest.json").is_file()
            else None
        )
        run_entries.append(
            {
                "run_id": run.run_id,
                "status": run.status,
                "is_baseline": run.is_baseline,
                "candidate_id": run.candidate_id,
                "seed": run.seed,
                "workload": run.workload,
                "config_fingerprint": run.config_fingerprint,
                "metrics": run.metrics,
                "artifact_dir": str(art.dir),
                "artifact_manifest_hash": manifest_hash,
                "artifact_manifest_verified": art.verify_manifest()
                if manifest_hash
                else False,
            }
        )
    submissions = [
        dict(r)
        for r in conn.execute(
            "SELECT submission_id,task_id,worker_id,status,fingerprint,artifact_manifest_hash,error_code,created_at FROM task_submissions WHERE experiment_id=? ORDER BY created_at",
            (experiment_id,),
        ).fetchall()
    ]
    verifications = [
        dict(r)
        for r in conn.execute(
            "SELECT verification_id,task_id,submission_id,verifier,verdict,reason,observed_hash,expected_hash,created_at FROM verifications WHERE experiment_id=? ORDER BY created_at",
            (experiment_id,),
        ).fetchall()
    ]
    manifest = {
        "schema_version": "algolab.evidence_package.v1",
        "evidence_id": f"EVD-{os.urandom(8).hex()}",
        "experiment_id": experiment_id,
        "task_id": None,
        "created_at": utc_now(),
        "status": status,
        "runs": run_entries,
        "submissions": submissions,
        "verifications": verifications,
        "summary": {
            "runs_total": len(run_entries),
            "runs_succeeded": sum(1 for r in run_entries if r["status"] == "SUCCEEDED"),
            "verifications_verified": sum(
                1 for v in verifications if v["verdict"] == "VERIFIED"
            ),
            "verifications_failed": sum(
                1 for v in verifications if v["verdict"] != "VERIFIED"
            ),
        },
    }
    manifest["package_hash"] = _pkg_hash(manifest)
    with conn:
        conn.execute(
            """INSERT INTO evidence_packages(evidence_id,experiment_id,task_id,status,manifest,package_hash,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            (
                manifest["evidence_id"],
                experiment_id,
                None,
                status,
                canonical_json(manifest),
                manifest["package_hash"],
                manifest["created_at"],
                manifest["created_at"],
            ),
        )
    return manifest


def _load(conn: sqlite3.Connection, evidence_id: str) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM evidence_packages WHERE evidence_id=?", (evidence_id,)
    ).fetchone()
    if row is None:
        raise EvidenceError(f"unknown evidence package {evidence_id}")
    return dict(row)


def transition(
    conn: sqlite3.Connection,
    *,
    evidence_id: str,
    target: str,
    reason: str,
    actor: str = "local-user",
) -> dict[str, Any]:
    if target not in STATUSES:
        raise EvidenceError(f"unknown status {target}")
    row = _load(conn, evidence_id)
    current = row["status"]
    allowed = TRANSITIONS.get(current, set())
    if target not in allowed:
        raise EvidenceError(f"invalid evidence transition {current} -> {target}")
    manifest: dict[str, Any] = json.loads(row["manifest"])
    # guards
    if target == "VERIFIED":
        vers = conn.execute(
            "SELECT verdict FROM verifications WHERE experiment_id=?",
            (row["experiment_id"],),
        ).fetchall()
        if not vers or any(v["verdict"] != "VERIFIED" for v in vers):
            raise EvidenceError(
                "cannot mark VERIFIED: all recorded verifications must be VERIFIED and at least one must exist"
            )
    if target == "PROMOTED":
        if current != "VERIFIED":
            raise EvidenceError("cannot promote without VERIFIED status")
        # require no failed runs and verified artifact manifests
        runs = manifest.get("runs", [])
        if not runs or any(r["status"] != "SUCCEEDED" for r in runs):
            raise EvidenceError("cannot promote: all runs must be SUCCEEDED")
        if any(not r.get("artifact_manifest_verified") for r in runs):
            raise EvidenceError("cannot promote: artifact manifests must verify")
        # must have verification records
        vers = conn.execute(
            "SELECT verdict FROM verifications WHERE experiment_id=?",
            (row["experiment_id"],),
        ).fetchall()
        if not vers or any(v["verdict"] != "VERIFIED" for v in vers):
            raise EvidenceError(
                "cannot promote: independent verification records required"
            )
        # preserve explicit non-discovery rule
        manifest["promotion_note"] = (
            "Promotion indicates evidence-package verification only; it does not declare an algorithmic discovery."
        )
    manifest["status"] = target
    manifest.setdefault("history", []).append(
        {
            "from": current,
            "to": target,
            "reason": reason,
            "actor": actor,
            "at": utc_now(),
        }
    )
    manifest["updated_at"] = utc_now()
    manifest["package_hash"] = _pkg_hash(manifest)
    with conn:
        conn.execute(
            "UPDATE evidence_packages SET status=?, manifest=?, package_hash=?, updated_at=? WHERE evidence_id=?",
            (
                target,
                canonical_json(manifest),
                manifest["package_hash"],
                manifest["updated_at"],
                evidence_id,
            ),
        )
    return manifest


def verify_package(
    conn: sqlite3.Connection, evidence_id: str, *, artifacts_dir: Path
) -> dict[str, Any]:
    row = _load(conn, evidence_id)
    manifest: dict[str, Any] = json.loads(row["manifest"])
    problems = []
    if row["package_hash"] != _pkg_hash(manifest):
        problems.append("package_hash mismatch")
    for run in manifest.get("runs", []):
        art = RunArtifacts(artifacts_dir, run["run_id"])
        if not (art.dir / "artifact_manifest.json").is_file():
            problems.append(f"missing artifact manifest for {run['run_id']}")
            continue
        if not art.verify_manifest():
            problems.append(f"artifact hash mismatch for {run['run_id']}")
        observed = hash_file(art.dir / "artifact_manifest.json")
        if (
            run.get("artifact_manifest_hash")
            and observed != run["artifact_manifest_hash"]
        ):
            problems.append(f"artifact_manifest_hash changed for {run['run_id']}")
    return {
        "evidence_id": evidence_id,
        "ok": not problems,
        "problems": problems,
        "status": manifest.get("status"),
        "package_hash": row["package_hash"],
    }


def list_packages(
    conn: sqlite3.Connection, experiment_id: str | None = None
) -> list[dict[str, Any]]:
    q = "SELECT evidence_id, experiment_id, task_id, status, package_hash, created_at, updated_at FROM evidence_packages WHERE 1=1"
    params: list[Any] = []
    if experiment_id:
        q += " AND experiment_id=?"
        params.append(experiment_id)
    q += " ORDER BY created_at DESC"
    return [dict(r) for r in conn.execute(q, params).fetchall()]
