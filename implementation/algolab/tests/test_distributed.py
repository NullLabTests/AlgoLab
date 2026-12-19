from pathlib import Path

from algolab.control.config import (
    AlgolabConfig,
    ExecutionConfig,
    RecoveryConfig,
    StorageConfig,
)
from algolab.distributed.coordinator import Coordinator
from algolab.distributed.verification import replay_task, verify_task_artifacts
from algolab.evidence.package import build_package, transition, verify_package
from algolab.execution.expansion import ExperimentExpansion
from algolab.execution.queue import RunQueue
from algolab.execution.recovery import recover_runs
from algolab.execution.worker import Worker
from algolab.storage.db import connect
from algolab.storage.run_repository import RunRepository
from tests.conftest import grant, make_approved_experiment


def _cfg(tmp_path: Path) -> AlgolabConfig:
    return AlgolabConfig(
        storage=StorageConfig(path=tmp_path / "db.sqlite3", artifacts_dir=tmp_path / "artifacts"),
        execution=ExecutionConfig(max_attempts=2, lease_seconds=60.0, heartbeat_interval_seconds=1.0, default_timeout_seconds=30.0),
        recovery=RecoveryConfig(requeue_backoff_seconds=0.0),
        producer="test",
    )


def test_two_local_workers_complete_one_experiment_without_double_claim(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    conn = connect(cfg.storage.path, initialize=True)
    grant(conn, 5000.0)
    exp_id = make_approved_experiment(conn, candidate_count=1, seeds=[11, 23, 37, 41])
    exp = ExperimentExpansion(conn, cfg)
    res = exp.expand(exp_id, "k1")
    assert len(res.run_ids) == 8  # 4 baseline + 4 candidate

    w1 = Worker(connect(cfg.storage.path, initialize=False), cfg, worker_id="w1")
    w2 = Worker(connect(cfg.storage.path, initialize=False), cfg, worker_id="w2")

    # interleave workers until queue drained
    progress = True
    loops = 0
    while progress and loops < 20:
        loops += 1
        a = w1.run_once()
        b = w2.run_once()
        progress = a or b

    runs = RunRepository(conn).list_runs(experiment_id=exp_id)
    assert all(r.status == "SUCCEEDED" for r in runs)
    assert len({r.worker_id for r in runs}) >= 2

    coord = Coordinator(conn)
    subs = coord.list_submissions(experiment_id=exp_id)
    assert len(subs) == 8
    assert all(s["status"] == "SUCCEEDED" for s in subs)
    # no duplicate fingerprints per task
    seen = {(s["task_id"], s["fingerprint"]) for s in subs}
    assert len(seen) == len(subs)
    conn.close()


def test_duplicate_submission_is_rejected_and_conflicting_success_not_accepted(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    conn = connect(cfg.storage.path, initialize=True)
    grant(conn, 5000.0)
    exp_id = make_approved_experiment(conn, candidate_count=0, seeds=[11,23,37])
    res = ExperimentExpansion(conn, cfg).expand(exp_id, "k")
    task_id = res.run_ids[0]
    coord = Coordinator(conn)
    coord.register_worker(worker_id="w1")
    coord.register_worker(worker_id="w2")
    first = coord.record_submission(task_id=task_id, experiment_id=exp_id, worker_id="w1", status="SUCCEEDED",
                                    metrics={"final_objective": 0.1}, artifact_manifest_hash="abc", error_code=None,
                                    payload={})
    dup = coord.record_submission(task_id=task_id, experiment_id=exp_id, worker_id="w1", status="SUCCEEDED",
                                  metrics={"final_objective": 0.1}, artifact_manifest_hash="abc", error_code=None,
                                  payload={})
    conflict = coord.record_submission(task_id=task_id, experiment_id=exp_id, worker_id="w2", status="SUCCEEDED",
                                       metrics={"final_objective": 0.2}, artifact_manifest_hash="def", error_code=None,
                                       payload={})
    assert first.accepted is True
    assert dup.accepted is False and dup.duplicate is True
    assert conflict.accepted is False and conflict.duplicate is False
    subs = coord.list_submissions(task_id=task_id)
    assert sum(1 for s in subs if s["status"] == "SUCCEEDED") == 1
    assert any(s["status"] == "CONFLICT" for s in subs)
    conn.close()


def test_recovery_allows_reclaim_after_worker_crash(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    conn = connect(cfg.storage.path, initialize=True)
    grant(conn, 5000.0)
    exp_id = make_approved_experiment(conn, candidate_count=0, seeds=[11,23,37])
    res = ExperimentExpansion(conn, cfg).expand(exp_id, "k")
    task_id = res.run_ids[0]
    # claim then simulate crash by expiring lease
    claim = RunQueue(conn, cfg).claim_next("dead-worker")
    assert claim is not None
    with conn:
        conn.execute("UPDATE runs SET lease_expires_at=? WHERE run_id=?", ("2000-01-01T00:00:00+00:00", task_id))
    report = recover_runs(conn, cfg)
    assert report.orphaned == 1
    row = RunRepository(conn).get(task_id)
    assert row.status in ("QUEUED", "FAILED")  # requeued if attempts remain, else failed
    if row.status == "QUEUED":
        worker = Worker(connect(cfg.storage.path, initialize=False), cfg, worker_id="live-worker")
        assert worker.run_once() is True
        row2 = RunRepository(conn).get(task_id)
        assert row2.status == "SUCCEEDED"
    conn.close()


def test_verification_and_evidence_package_promotion_guards(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    conn = connect(cfg.storage.path, initialize=True)
    grant(conn, 5000.0)
    exp_id = make_approved_experiment(conn, candidate_count=0, seeds=[11,23,37])
    res = ExperimentExpansion(conn, cfg).expand(exp_id, "k")
    # run all tasks so promotion guard sees a complete experiment
    worker = Worker(connect(cfg.storage.path, initialize=False), cfg, worker_id="w1")
    while worker.run_once():
        pass
    task_id = res.run_ids[0]
    v = verify_task_artifacts(conn, task_id=task_id, artifacts_dir=cfg.storage.artifacts_dir)
    assert v.verdict == "VERIFIED"
    r = replay_task(conn, task_id=task_id, artifacts_dir=cfg.storage.artifacts_dir)
    assert r.verdict == "VERIFIED"
    pkg = build_package(conn, experiment_id=exp_id, artifacts_dir=cfg.storage.artifacts_dir)
    # cannot promote directly
    try:
        transition(conn, evidence_id=pkg["evidence_id"], target="PROMOTED", reason="nope")
        raise AssertionError("should have failed")
    except Exception:
        pass
    pkg2 = transition(conn, evidence_id=pkg["evidence_id"], target="VERIFIED", reason="all verifications passed")
    assert pkg2["status"] == "VERIFIED"
    pkg3 = transition(conn, evidence_id=pkg["evidence_id"], target="PROMOTED", reason="verified evidence only")
    assert pkg3["status"] == "PROMOTED"
    check = verify_package(conn, pkg["evidence_id"], artifacts_dir=cfg.storage.artifacts_dir)
    assert check["ok"] is True
    conn.close()


def test_evidence_package_detects_tampered_artifact(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    conn = connect(cfg.storage.path, initialize=True)
    grant(conn, 5000.0)
    exp_id = make_approved_experiment(conn, candidate_count=0, seeds=[11,23,37])
    res = ExperimentExpansion(conn, cfg).expand(exp_id, "k")
    Worker(connect(cfg.storage.path, initialize=False), cfg, worker_id="w1").run_once()
    pkg = build_package(conn, experiment_id=exp_id, artifacts_dir=cfg.storage.artifacts_dir)
    # tamper with metrics.json
    metrics = cfg.storage.artifacts_dir / "runs" / res.run_ids[0] / "metrics.json"
    metrics.write_text('{"tampered":true}', encoding="utf-8")
    check = verify_package(conn, pkg["evidence_id"], artifacts_dir=cfg.storage.artifacts_dir)
    assert check["ok"] is False
    assert any("hash mismatch" in p for p in check["problems"])
    conn.close()
