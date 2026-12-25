"""AlgoLab CLI (M0 contracts + M1 execution core).

Usage:
    algolab init-db [--config PATH] [--path PATH]
    algolab validate-manifest --type hypothesis|candidate|experiment --file PATH
    algolab budget-state [--config PATH]
    algolab create-hypothesis --file PATH
    algolab create-candidate --file PATH
    algolab create-experiment --file PATH
    algolab approve-experiment EXP_ID
    algolab expand-experiment EXP_ID --key IDEMPOTENCY_KEY
    algolab list-runs [--experiment EXP] [--status S] [--json]
    algolab show-run RUN_ID [--json]
    algolab cancel-run RUN_ID
    algolab worker [--once] [--poll-interval SECONDS]
    algolab recover-runs [--json]
    algolab aggregate-experiment EXP_ID [--json]
    algolab audit-log [--entity ID] [--limit N] [--json]

Exit codes: 0 = success, 1 = business failure, 2 = usage error.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

from algolab.control.budget import BudgetLedger
from algolab.control.config import AlgolabConfig, load_config
from algolab.core.models import (
    Candidate,
    Experiment,
    Hypothesis,
)
from algolab.distributed.coordinator import Coordinator
from algolab.distributed.verification import (
    list_verifications,
    replay_task,
    verify_task_artifacts,
)
from algolab.evidence.package import build_package, list_packages, verify_package
from algolab.evidence.package import transition as evidence_transition
from algolab.execution.aggregation import aggregate_experiment
from algolab.execution.expansion import ExperimentExpansion
from algolab.execution.logging import configure_logging
from algolab.execution.queue import RunQueue
from algolab.execution.recovery import recover_runs
from algolab.execution.worker import Worker
from algolab.schemas import SchemaNotFound, available_types
from algolab.storage.db import SCHEMA_VERSION, check_append_only, connect
from algolab.storage.event_store import EventStore
from algolab.storage.repositories import (
    CandidateRepository,
    ExperimentRepository,
    HypothesisRepository,
)
from algolab.storage.run_repository import RunRepository
from algolab.validation.schema_validator import (
    ManifestValidationError,
    validate_manifest,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="algolab",
        description="AlgoLab contracts + deterministic execution core (M1)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/algolab.yaml"),
        help="path to algolab.yaml (default: configs/algolab.yaml)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-db", help="create/initialize the SQLite database")
    p_init.add_argument(
        "--path", type=Path, default=None, help="override database path from config"
    )

    p_val = sub.add_parser(
        "validate-manifest", help="validate a manifest against its canonical schema"
    )
    p_val.add_argument(
        "--type",
        dest="schema_type",
        required=True,
        choices=sorted(available_types()),
        help="manifest type (hypothesis, candidate, experiment)",
    )
    p_val.add_argument(
        "--file", type=Path, required=True, help="path to a JSON manifest file"
    )

    p_state = sub.add_parser("budget-state", help="show budget ledger position")
    p_state.add_argument(
        "--path", type=Path, default=None, help="override database path from config"
    )

    p_grant = sub.add_parser(
        "budget-grant", help="grant compute credits to the budget pool"
    )
    p_grant.add_argument(
        "--credits", type=float, required=True, help="credits to grant"
    )
    p_grant.add_argument(
        "--cost",
        type=float,
        default=0.0,
        help="monetary budget to grant (overrides credits)",
    )
    p_grant.add_argument("--key", default=None, help="idempotency key")

    for kind in ("hypothesis", "candidate", "experiment"):
        p_create = sub.add_parser(
            f"create-{kind}", help=f"create a {kind} entity from a JSON manifest"
        )
        p_create.add_argument(
            "--file", type=Path, required=True, help="path to a JSON manifest"
        )

    p_approve = sub.add_parser(
        "approve-experiment", help="approve an experiment (planned -> approved)"
    )
    p_approve.add_argument("experiment_id", help="EXP-... id")

    p_expand = sub.add_parser(
        "expand-experiment", help="materialize runs for an approved experiment"
    )
    p_expand.add_argument("experiment_id", help="EXP-... id")
    p_expand.add_argument(
        "--key",
        dest="idempotency_key",
        required=True,
        help="idempotency key (repeat calls are no-ops)",
    )

    p_list = sub.add_parser("list-runs", help="list runs")
    p_list.add_argument("--experiment", default=None, help="filter by EXP-... id")
    p_list.add_argument("--status", default=None, help="filter by run status")
    p_list.add_argument("--json", action="store_true")

    p_show = sub.add_parser("show-run", help="show one run")
    p_show.add_argument("run_id", help="RUN-... id")
    p_show.add_argument("--json", action="store_true")

    p_cancel = sub.add_parser("cancel-run", help="cancel a run")
    p_cancel.add_argument("run_id", help="RUN-... id")

    p_worker = sub.add_parser("worker", help="run the execution worker")
    p_worker.add_argument(
        "--once", action="store_true", help="claim and execute a single run, then exit"
    )
    p_worker.add_argument(
        "--poll-interval",
        type=float,
        default=5.0,
        help="seconds between queue polls when idle",
    )

    p_recover = sub.add_parser(
        "recover-runs", help="reconcile orphaned runs (leases, artifacts)"
    )
    p_recover.add_argument("--json", action="store_true")

    p_agg = sub.add_parser(
        "aggregate-experiment", help="aggregate run metrics for an experiment"
    )
    p_agg.add_argument("experiment_id", help="EXP-... id")
    p_agg.add_argument("--json", action="store_true")

    p_audit = sub.add_parser("audit-log", help="print the append-only audit log")
    p_audit.add_argument("--entity", default=None, help="filter by entity id")
    p_audit.add_argument("--limit", type=int, default=100)
    p_audit.add_argument("--json", action="store_true")

    p_search = sub.add_parser(
        "search-run",
        help="run the protocol-230 A/B/C cumulative-search policy comparison",
    )
    p_search.add_argument("experiment_id", help="experiment id (also the manifest id)")
    p_search.add_argument(
        "--dir",
        type=Path,
        default=None,
        help="artifact directory (default: <artifacts>/<experiment_id>)",
    )
    p_search.add_argument(
        "--path", type=Path, default=None, help="override database path from config"
    )
    p_search.add_argument(
        "--budget",
        type=float,
        default=float("nan"),
        help="credits per episode (default: manifest default)",
    )
    p_search.add_argument(
        "--episodes",
        type=int,
        default=0,
        help="episodes per trial (default: manifest default)",
    )
    p_search.add_argument(
        "--trials",
        type=int,
        default=0,
        help="number of trials/seeds (default: manifest default)",
    )
    p_search.add_argument(
        "--workload",
        choices=("toy", "hpo", "s2", "transform", "compose"),
        default="toy",
        help="search workload (default: toy)",
    )
    p_search.add_argument(
        "--prior-attempts",
        type=int,
        default=0,
        help="prior attempts per family (default: manifest default)",
    )
    p_search.add_argument(
        "--prior-seed",
        type=int,
        default=0,
        help="seed for the K0 prior (default: manifest default)",
    )
    p_search.add_argument(
        "--analysis-seed",
        type=int,
        default=0,
        help="seed for statistics (default: manifest default)",
    )
    p_search.add_argument(
        "--seed-base",
        type=int,
        default=0,
        help="measurement seed base (default: manifest default)",
    )
    p_search.add_argument(
        "--top-k",
        type=int,
        default=0,
        help="top-K operators cycled by condition B (default: manifest default)",
    )
    p_search.add_argument(
        "--arms",
        type=str,
        default=None,
        help="comma-separated policy arms (default: procedural set)",
    )
    p_search.add_argument(
        "--ablations",
        type=str,
        default=None,
        help="comma-separated ablations; empty string disables ablations "
             "(default: permuted,shuffled)",
    )
    p_search.add_argument(
        "--promotion-threshold",
        type=float,
        default=None,
        help="promotion/decision threshold recorded in the manifest "
             "(default: harness default 0.15)",
    )
    p_search.add_argument(
        "--producer",
        type=str,
        default=None,
        help="producer label recorded in the manifest (default: config producer)",
    )
    p_search.add_argument(
        "--notes",
        type=str,
        default=None,
        help="free-form notes recorded in the manifest (default: empty)",
    )
    p_search.add_argument(
        "--force", action="store_true", help="reuse an existing artifact directory"
    )
    p_search.add_argument(
        "--json", action="store_true", help="emit the statistics document as JSON"
    )

    p_meta = sub.add_parser(
        "meta-search-run", help="run the preregistered protocol-241 meta-search pilot"
    )
    p_meta.add_argument(
        "--dir",
        type=Path,
        required=True,
        help="artifact directory for the sealed bundle",
    )
    p_meta.add_argument("--trials", type=int, default=4)
    p_meta.add_argument("--episodes", type=int, default=8)
    p_meta.add_argument("--budget", type=float, default=10.0)
    p_meta.add_argument("--seed-base", type=int, default=424_242)
    p_meta.add_argument("--confirmation-seed-base", type=int, default=989_898)
    p_meta.add_argument("--bootstrap-iterations", type=int, default=1000)
    p_meta.add_argument("--protocol-id", default="protocol-241")
    p_meta.add_argument("--protocol-version", default="1.0.0")
    p_meta.add_argument(
        "--arms", default=None, help="comma-separated arm names (default: all four)"
    )
    p_meta.add_argument(
        "--apply-bh",
        action="store_true",
        help="Benjamini-Hochberg FDR across non-baseline arms",
    )
    p_meta.add_argument(
        "--record-historical-choice",
        action="store_true",
        help="record the actual historical decision on the trace",
    )
    p_meta.add_argument(
        "--force", action="store_true", help="overwrite an existing sealed bundle"
    )
    p_meta.add_argument("--json", action="store_true")

    p_transfer = sub.add_parser(
        "meta-transfer-run",
        help="run a preregistered real-workload policy-transfer experiment",
    )
    p_transfer.add_argument(
        "--dir",
        type=Path,
        required=True,
        help="artifact directory for the sealed bundle",
    )
    p_transfer.add_argument(
        "--workloads", default="transform,hpo", help="comma-separated workload names"
    )
    p_transfer.add_argument("--trials", type=int, default=8)
    p_transfer.add_argument("--episodes", type=int, default=8)
    p_transfer.add_argument("--budget", type=float, default=40.0)
    p_transfer.add_argument("--seed-base", type=int, default=924_211)
    p_transfer.add_argument("--confirmation-seed-base", type=int, default=351_773)
    p_transfer.add_argument("--bootstrap-iterations", type=int, default=2_000)
    p_transfer.add_argument("--protocol-id", default="protocol-244")
    p_transfer.add_argument("--apply-bh", action="store_true")
    p_transfer.add_argument("--force", action="store_true")
    p_transfer.add_argument("--json", action="store_true")

    p_mverify = sub.add_parser(
        "meta-verify", help="independently verify a sealed meta-search bundle"
    )
    p_mverify.add_argument("--dir", type=Path, required=True)
    p_mverify.add_argument("--json", action="store_true")

    p_collab = sub.add_parser(
        "collab-run",
        help="run Protocol 245 collaborative iterative strategy optimization",
    )
    p_collab.add_argument(
        "--out",
        type=Path,
        required=True,
        help="output directory (must not already exist unless --force)",
    )
    p_collab.add_argument(
        "--seeds",
        type=int,
        nargs="+",
        default=None,
        help="trial seeds (default: frozen prereg seeds)",
    )
    p_collab.add_argument("--force", action="store_true")

    p_cverify = sub.add_parser(
        "collab-verify", help="verify a Protocol 245 sealed bundle"
    )
    p_cverify.add_argument("--dir", type=Path, required=True)
    p_cverify.add_argument("--json", action="store_true")

    p_c246 = sub.add_parser(
        "collab-p246-run",
        help="run Protocol 246 consequential-criticism harness (design-implemented)",
    )
    p_c246.add_argument("--out", type=Path, required=True)
    p_c246.add_argument("--seeds", type=int, nargs="+", default=None)
    p_c246.add_argument("--force", action="store_true")

    p_c246v = sub.add_parser("collab-p246-verify", help="verify a Protocol 246 bundle")
    p_c246v.add_argument("--dir", type=Path, required=True)
    p_c246v.add_argument("--json", action="store_true")

    p_c246c = sub.add_parser(
        "collab-p246-calibrate", help="run Protocol 246 dev-only calibration gate"
    )
    p_c246c.add_argument("--out", type=Path, required=True)
    p_c246c.add_argument("--seeds", type=int, nargs="+", default=None)
    p_c246c.add_argument("--budget-evals", type=int, default=120)
    p_c246c.add_argument("--json", action="store_true")

    p_wreg = sub.add_parser(
        "worker-register", help="register this worker with the coordinator"
    )
    p_wreg.add_argument("--worker-id", default=None)
    p_wreg.add_argument("--kind", default="local_process")
    p_wreg.add_argument("--json", action="store_true")

    p_wls = sub.add_parser("worker-list", help="list registered workers")
    p_wls.add_argument("--json", action="store_true")

    p_wstatus = sub.add_parser(
        "worker-status", help="show worker counts and active tasks"
    )
    p_wstatus.add_argument("--json", action="store_true")

    p_tasks = sub.add_parser("task-list", help="list distributed tasks (runs)")
    p_tasks.add_argument("--experiment", default=None)
    p_tasks.add_argument("--json", action="store_true")

    p_task = sub.add_parser("task-inspect", help="inspect one task")
    p_task.add_argument("task_id")
    p_task.add_argument("--json", action="store_true")

    p_sub = sub.add_parser("submission-list", help="list task submissions")
    p_sub.add_argument("--task", default=None)
    p_sub.add_argument("--experiment", default=None)
    p_sub.add_argument("--json", action="store_true")

    p_v = sub.add_parser(
        "verify-task",
        help="independently verify a task's artifacts (and optionally replay)",
    )
    p_v.add_argument("task_id")
    p_v.add_argument("--submission", default=None)
    p_v.add_argument("--replay", action="store_true")
    p_v.add_argument("--json", action="store_true")

    p_vls = sub.add_parser("verification-list", help="list verification records")
    p_vls.add_argument("--task", default=None)
    p_vls.add_argument("--experiment", default=None)
    p_vls.add_argument("--json", action="store_true")

    p_eb = sub.add_parser(
        "evidence-build", help="build an evidence package for an experiment"
    )
    p_eb.add_argument("experiment_id")
    p_eb.add_argument("--status", default="COMPLETED")
    p_eb.add_argument("--json", action="store_true")

    p_ev = sub.add_parser(
        "evidence-verify", help="verify an evidence package against local artifacts"
    )
    p_ev.add_argument("evidence_id")
    p_ev.add_argument("--json", action="store_true")

    p_et = sub.add_parser(
        "evidence-transition", help="transition evidence package status (guarded)"
    )
    p_et.add_argument("evidence_id")
    p_et.add_argument("--to", required=True)
    p_et.add_argument("--reason", required=True)
    p_et.add_argument("--json", action="store_true")

    p_els = sub.add_parser("evidence-list", help="list evidence packages")
    p_els.add_argument("--experiment", default=None)
    p_els.add_argument("--json", action="store_true")

    p_demo = sub.add_parser(
        "demo-distributed", help="run a local two-worker distributed demo"
    )
    p_demo.add_argument(
        "--workdir", type=Path, default=Path("artifacts/demo-distributed")
    )
    p_demo.add_argument("--json", action="store_true")

    return parser


def _open(
    config_path: Path, override_path: Path | None = None
) -> tuple[sqlite3.Connection, AlgolabConfig]:
    if override_path is not None:
        # --path overrides configuration entirely (no config file required).
        from algolab.control.config import default_config

        config = default_config()
    else:
        config = load_config(config_path)
    # Relative storage paths are resolved against the current directory so
    # workers, adapters, and recovery all agree on absolute artifact paths.
    from algolab.control.config import StorageConfig

    if (
        not config.storage.path.is_absolute()
        or not config.storage.artifacts_dir.is_absolute()
    ):
        config = config.model_copy(
            update={
                "storage": StorageConfig(
                    path=config.storage.path.resolve(),
                    artifacts_dir=config.storage.artifacts_dir.resolve(),
                )
            }
        )
    db_path = override_path if override_path is not None else config.storage.path
    conn = connect(db_path, initialize=True)
    check_append_only(conn)
    return conn, config


def _error(message: str, code: int = 1) -> int:
    print(f"error: {message}", file=sys.stderr)
    return code


def _emit(payload: Any, as_json: bool) -> int:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(payload)
    return 0


def _load_manifest(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ValueError(f"file not found: {path}") from None
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def cmd_init_db(args: argparse.Namespace) -> int:
    conn, config = _open(args.config, args.path)
    path = args.path or config.storage.path
    print(
        f"initialized AlgoLab database at {path} (schema user_version={SCHEMA_VERSION})"
    )
    conn.close()
    return 0


def cmd_validate_manifest(args: argparse.Namespace) -> int:
    if not args.file.exists():
        return _error(f"file not found: {args.file}", 2)
    try:
        manifest = json.loads(args.file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return _error(f"invalid JSON in {args.file}: {exc}", 2)
    try:
        validate_manifest(manifest, args.schema_type)
    except SchemaNotFound as exc:
        return _error(str(exc), 2)
    except ManifestValidationError as exc:
        print(f"invalid {args.schema_type} manifest: {exc}", file=sys.stderr)
        for error in exc.errors:
            print(f"  - {error}", file=sys.stderr)
        return 1
    print(f"OK: {args.file} is a valid {args.schema_type} manifest")
    return 0


def cmd_budget_state(args: argparse.Namespace) -> int:
    conn, config = _open(args.config, args.path)
    ledger = BudgetLedger(conn, producer=config.producer)
    balance = ledger.balance()
    print("budget ledger:")
    for key, value in balance.items():
        print(f"  {key}: {value}")
    events = EventStore(conn).count()
    print(f"  audit events: {events}")
    conn.close()
    return 0


def cmd_budget_grant(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    try:
        with conn:
            BudgetLedger(conn, producer=config.producer).grant(
                args.credits, cost=args.cost, key=args.key
            )
    except Exception as exc:  # noqa: BLE001
        return _error(str(exc))
    print(f"granted {args.credits} credits (cost {args.cost})")
    conn.close()
    return 0


def cmd_create(args: argparse.Namespace, entity_type: str) -> int:
    try:
        manifest = _load_manifest(args.file)
        validate_manifest(manifest, entity_type)
    except ValueError as exc:
        return _error(str(exc))
    conn, config = _open(args.config)
    constructors: dict[str, Any] = {
        "hypothesis": Hypothesis.model_validate,
        "candidate": Candidate.model_validate,
        "experiment": Experiment.model_validate,
    }
    repo_classes: dict[str, Any] = {
        "hypothesis": HypothesisRepository,
        "candidate": CandidateRepository,
        "experiment": ExperimentRepository,
    }
    try:
        with conn:
            entity = constructors[entity_type](manifest)
            entity_id = repo_classes[entity_type](
                conn, producer=config.producer
            ).create(entity)
    except Exception as exc:  # noqa: BLE001 - report cleanly
        return _error(str(exc))
    print(f"created {entity_type} {entity_id}")
    return 0


def cmd_approve_experiment(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    try:
        with conn:
            ExperimentRepository(conn, producer=config.producer).transition(
                args.experiment_id, "approved"
            )
    except Exception as exc:  # noqa: BLE001
        return _error(str(exc))
    print(f"approved {args.experiment_id}")
    return 0


def cmd_expand_experiment(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    try:
        result = ExperimentExpansion(conn, config).expand(
            args.experiment_id, args.idempotency_key
        )
    except Exception as exc:  # noqa: BLE001
        return _error(str(exc))
    print(
        f"expanded {args.experiment_id}: {result.created} created, "
        f"{result.existing} existing"
    )
    for run_id in result.run_ids:
        print(f"  {run_id}")
    return 0


def cmd_list_runs(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    from algolab.storage.run_repository import RunRepository

    runs = RunRepository(conn, producer=config.producer).list_runs(
        experiment_id=args.experiment, status=args.status
    )
    if args.json:
        return _emit([_run_dict(r) for r in runs], True)
    if not runs:
        print("no runs")
        return 0
    print(
        f"{'RUN ID':<22} {'EXP':<22} {'CAND':<22} {'BASELINE':<8} "
        f"{'SEED':<6} {'STATUS':<10} {'CREDITS':<8}"
    )
    for r in runs:
        print(
            f"{r.run_id:<22} {r.experiment_id:<22} "
            f"{(r.candidate_id or '-'):<22} {str(r.is_baseline):<8} "
            f"{r.seed:<6} {r.status:<10} {r.credits_charged:<8.4f}"
        )
    return 0


def _run_dict(run: Any) -> dict[str, Any]:
    return {
        "run_id": run.run_id,
        "experiment_id": run.experiment_id,
        "candidate_id": run.candidate_id,
        "is_baseline": run.is_baseline,
        "seed": run.seed,
        "workload": run.workload,
        "status": run.status,
        "attempt_number": run.attempt_number,
        "max_attempts": run.max_attempts,
        "worker_id": run.worker_id,
        "credits_reserved": run.credits_reserved,
        "credits_charged": run.credits_charged,
        "cost_charged": run.cost_charged,
        "error_code": run.error_code,
        "artifact_dir": run.artifact_dir,
        "metrics": run.metrics,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
    }


def cmd_show_run(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    from algolab.storage.run_repository import RunNotFound, RunRepository

    try:
        run = RunRepository(conn, producer=config.producer).get(args.run_id)
    except RunNotFound as exc:
        return _error(str(exc))
    if args.json:
        return _emit(_run_dict(run), True)
    print(f"run_id:      {run.run_id}")
    print(f"experiment:  {run.experiment_id}")
    print(f"candidate:   {run.candidate_id or '-'}")
    print(f"is_baseline: {run.is_baseline}")
    print(f"seed:        {run.seed}")
    print(f"workload:    {run.workload}")
    print(f"status:      {run.status}")
    print(f"attempts:    {run.attempt_number}/{run.max_attempts}")
    print(f"worker:      {run.worker_id or '-'}")
    print(f"error_code:  {run.error_code or '-'}")
    print(f"credits:     reserved={run.credits_reserved} charged={run.credits_charged}")
    print(f"artifacts:   {run.artifact_dir or '-'}")
    print("config:")
    for key, value in run.config.items():
        print(f"  {key}: {value}")
    return 0


def cmd_cancel_run(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    try:
        status = RunQueue(conn, config).cancel(args.run_id)
    except Exception as exc:  # noqa: BLE001
        return _error(str(exc))
    print(f"cancelled {args.run_id} (status now {status})")
    return 0


def cmd_worker(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    configure_logging()
    worker = Worker(conn, config)
    if args.once:
        worker.run_once()
    else:
        worker.run_loop(args.poll_interval)
    conn.close()
    return 0


def cmd_recover_runs(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    try:
        report = recover_runs(conn, config)
    except Exception as exc:  # noqa: BLE001
        return _error(str(exc))
    return _emit(report.to_dict(), args.json)


def cmd_aggregate_experiment(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    try:
        report = aggregate_experiment(conn, args.experiment_id)
    except Exception as exc:  # noqa: BLE001
        return _error(str(exc))
    return _emit(report, args.json)


def cmd_audit_log(args: argparse.Namespace) -> int:
    conn, config = _open(args.config)
    store = EventStore(conn)
    if args.entity is not None:
        events = store.list_for_entity(args.entity)
    else:
        events = store.list_all(limit=args.limit)
    if args.json:
        return _emit([e.model_dump(mode="json") for e in events], True)
    if not events:
        print("no events")
        return 0
    for event in events:
        transition = ""
        if event.old_state or event.new_state:
            transition = f" {event.old_state} -> {event.new_state}"
        print(
            f"{event.created_at} {event.event_id} {event.entity_type} "
            f"{event.entity_id} {event.mutation}{transition} "
            f"producer={event.producer}"
        )
    return 0


def cmd_search_run(args: argparse.Namespace) -> int:
    from algolab.search import ExperimentConfig, HarnessError
    from algolab.search import main as run_search
    from algolab.search.harness import (
        DEFAULT_ABLATIONS,
        DEFAULT_BUDGET_CREDITS,
        DEFAULT_EPISODES_PER_TRIAL,
        DEFAULT_PRIOR_ATTEMPTS_PER_FAMILY,
        DEFAULT_TRIALS,
    )
    from algolab.search.toy import PROMOTION_THRESHOLD

    conn, config = _open(args.config, args.path)
    artifact_dir = args.dir or config.storage.artifacts_dir / args.experiment_id
    cfg = ExperimentConfig(
        experiment_id=args.experiment_id,
        budget_credits=args.budget
        if not math.isnan(args.budget)
        else DEFAULT_BUDGET_CREDITS,
        episodes_per_trial=args.episodes or DEFAULT_EPISODES_PER_TRIAL,
        trials=args.trials or DEFAULT_TRIALS,
        prior_attempts_per_family=args.prior_attempts
        or DEFAULT_PRIOR_ATTEMPTS_PER_FAMILY,
        prior_seed=args.prior_seed or 101,
        analysis_seed=args.analysis_seed or 11,
        seed_base=args.seed_base or 7,
        top_k=args.top_k or 3,
        promotion_threshold=(
            args.promotion_threshold
            if args.promotion_threshold is not None
            else PROMOTION_THRESHOLD
        ),
        producer=(
            args.producer if args.producer is not None else config.producer
        ),
        notes=args.notes if args.notes is not None else "",
        workload=args.workload,
        arms=tuple(a.strip() for a in args.arms.split(","))
        if args.arms
        else ("static", "knowledge-informed", "adaptive", "random"),
        ablations=(
            tuple(a.strip() for a in args.ablations.split(",") if a.strip())
            if args.ablations is not None
            else DEFAULT_ABLATIONS
        ),
    )
    try:
        if cfg.workload == "compose":
            # Protocol 240: the compose workload is only meaningful together
            # with its pre-registered primary analysis, so the generic and
            # protocol-specific paths cannot diverge.
            from algolab.search.compose_experiment import run_protocol_240

            run_protocol_240(cfg, conn, artifact_dir, force=args.force)
            rc = 0
        else:
            rc = run_search(cfg, conn, artifact_dir, force=args.force)
    except HarnessError as exc:
        conn.close()
        return _error(str(exc))
    if args.json:
        stats_path = artifact_dir / "statistics.json"
        if stats_path.exists():
            print(
                json.dumps(json.loads(stats_path.read_text()), indent=2, sort_keys=True)
            )
    conn.close()
    return rc


def cmd_meta_search_run(args: argparse.Namespace) -> int:
    from algolab.meta_search.protocol_241 import ARMS, run_pilot

    arms = ARMS
    if args.arms:
        selected = {name.strip() for name in args.arms.split(",")}
        arms = tuple(p for p in ARMS if p.name in selected)
        if not arms:
            print(f"no known arms in {args.arms!r}", file=sys.stderr)
            return 2

    if (args.dir / "checksums.json").exists() and not args.force:
        print(
            f"refusing to overwrite sealed bundle: {args.dir} (use --force)",
            file=sys.stderr,
        )
        return 2
    result = run_pilot(
        args.dir,
        trials=args.trials,
        episodes=args.episodes,
        budget=args.budget,
        seed_base=args.seed_base,
        confirmation_seed_base=args.confirmation_seed_base,
        bootstrap_iterations=args.bootstrap_iterations,
        protocol_id=args.protocol_id,
        protocol_version=args.protocol_version,
        apply_bh=args.apply_bh,
        record_historical_choice=args.record_historical_choice,
        arms=arms,
    )
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        for summary in result["summaries"]:
            print(
                f"{summary['arm']:>16}  d={summary['prospective_delta']:+.6f}  "
                f"ci_low={summary['prospective_ci_low']:+.6f}  "
                f"{summary['promotion']}"
            )
    return 0


def cmd_meta_transfer_run(args: argparse.Namespace) -> int:
    from algolab.meta_search.transfer import run_transfer

    workloads = tuple(
        name.strip() for name in args.workloads.split(",") if name.strip()
    )
    if not workloads:
        print("no workloads selected", file=sys.stderr)
        return 2
    if (args.dir / "checksums.json").exists() and not args.force:
        print(
            f"refusing to overwrite sealed bundle: {args.dir} (use --force)",
            file=sys.stderr,
        )
        return 2
    result = run_transfer(
        args.dir,
        workloads=workloads,
        trials=args.trials,
        episodes=args.episodes,
        budget=args.budget,
        seed_base=args.seed_base,
        confirmation_seed_base=args.confirmation_seed_base,
        bootstrap_iterations=args.bootstrap_iterations,
        protocol_id=args.protocol_id,
        apply_bh=args.apply_bh,
    )
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        for summary in result["summaries"]:
            q = summary.get("primary_q")
            q_text = f"{q:.4f}" if q is not None else "n/a"
            print(
                f"{summary['workload']:>10} {summary['arm']:>15}  "
                f"d={summary['prospective_delta']:+.6f}  "
                f"ci_low={summary['prospective_ci_low']:+.6f}  "
                f"q={q_text}  {summary['promotion']}"
            )
    return 0


def cmd_meta_verify(args: argparse.Namespace) -> int:
    from algolab.meta_search.protocol_241 import verify_pilot

    verdict = verify_pilot(args.dir)
    if args.json:
        print(json.dumps(verdict, indent=2, sort_keys=True))
    else:
        print(
            f"verified={verdict['verified']} files={verdict['n_files_verified']} "
            f"trace_integrity={verdict['trace_integrity']}"
        )
    return 0 if verdict["verified"] else 1


def cmd_collab_run(args: argparse.Namespace) -> int:
    """Run Protocol 245 collaborative iterative strategy optimization."""
    import shutil

    from algolab.collab.runner import run_protocol_245

    out = args.out
    if out.exists() and not args.force:
        return _error(f"{out} already exists; refusing to overwrite (use --force)")
    if out.exists() and args.force:
        shutil.rmtree(out)
    result = run_protocol_245(out_dir=out, trial_seeds=args.seeds, rounds=4)
    n = len(result["results"])
    print(f"collab run complete: {out} ({n} result rows)")
    return 0


def cmd_collab_verify(args: argparse.Namespace) -> int:
    """Verify a Protocol 245 bundle."""
    from algolab.collab.bundle import verify_bundle

    report = verify_bundle(args.dir)
    if args.json:
        return _emit(report, True)
    status = "VERIFIED" if report["verified"] else "FAILED"
    print(f"{status} {args.dir}")
    for err in report.get("errors", []):
        print(f"  - {err}")
    return 0 if report["verified"] else 1


def cmd_collab_p246_run(args: argparse.Namespace) -> int:
    from algolab.collab_p246.runner import run_protocol_246

    out = args.out
    if out.exists() and not args.force:
        return _error(f"{out} already exists; refusing to overwrite (use --force)")
    if out.exists() and args.force:
        shutil.rmtree(out)
    result = run_protocol_246(out_dir=out, seeds=args.seeds)
    print(
        json.dumps(
            {"out_dir": str(out), "n_rows": result["n_rows"]}, indent=2, sort_keys=True
        )
    )
    return 0


def cmd_collab_p246_verify(args: argparse.Namespace) -> int:
    from algolab.collab_p246.bundle import verify_bundle

    report = verify_bundle(args.dir)
    if args.json:
        return _emit(report, True)
    status = "VERIFIED" if report.get("ok") else "FAILED"
    print(f"{status} {args.dir}")
    for k in ("errors", "checksum_errors", "log_errors", "budget_errors"):
        for err in report.get(k, []):
            print(f"  - {err}")
    return 0 if report.get("ok") else 1


def cmd_collab_p246_calibrate(args: argparse.Namespace) -> int:
    from algolab.collab_p246.calibration import run_dev_calibration

    report = run_dev_calibration(
        out_path=args.out, seeds=args.seeds, budget_evals=args.budget_evals
    )
    if args.json:
        return _emit(report, True)
    print(
        json.dumps(
            {
                "out": str(args.out),
                "gate_pass": report["gate_pass"],
                "eligible_families": report["eligible_families"],
                "ineligible_families": report["ineligible_families"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0 if report["gate_pass"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    command = args.command
    if command == "init-db":
        return cmd_init_db(args)
    if command == "validate-manifest":
        return cmd_validate_manifest(args)
    if command == "budget-state":
        return cmd_budget_state(args)
    if command == "budget-grant":
        return cmd_budget_grant(args)
    if command in ("create-hypothesis", "create-candidate", "create-experiment"):
        return cmd_create(args, command.split("-", 1)[1])
    if command == "approve-experiment":
        return cmd_approve_experiment(args)
    if command == "expand-experiment":
        return cmd_expand_experiment(args)
    if command == "list-runs":
        return cmd_list_runs(args)
    if command == "show-run":
        return cmd_show_run(args)
    if command == "cancel-run":
        return cmd_cancel_run(args)
    if command == "worker":
        return cmd_worker(args)
    if command == "recover-runs":
        return cmd_recover_runs(args)
    if command == "aggregate-experiment":
        return cmd_aggregate_experiment(args)
    if command == "audit-log":
        return cmd_audit_log(args)
    if command == "search-run":
        return cmd_search_run(args)
    if command == "meta-search-run":
        return cmd_meta_search_run(args)
    if command == "meta-transfer-run":
        return cmd_meta_transfer_run(args)
    if command == "meta-verify":
        return cmd_meta_verify(args)
    if command == "collab-run":
        return cmd_collab_run(args)
    if command == "collab-verify":
        return cmd_collab_verify(args)
    if command == "collab-p246-run":
        return cmd_collab_p246_run(args)
    if command == "collab-p246-verify":
        return cmd_collab_p246_verify(args)
    if command == "collab-p246-calibrate":
        return cmd_collab_p246_calibrate(args)
    if command == "worker-register":
        conn, config = _open(args.config, None)
        ident = Coordinator(conn, producer=config.producer).register_worker(
            worker_id=args.worker_id, worker_kind=args.kind
        )
        conn.close()
        print(json.dumps(ident.to_dict(), indent=2))
        return 0
    if command == "worker-list":
        conn, config = _open(args.config, None)
        rows = Coordinator(conn, producer=config.producer).list_workers()
        conn.close()
        print(
            json.dumps(rows, indent=2)
            if args.json
            else "\n".join(
                f"{r['worker_id']}\t{r['status']}\t{r['worker_kind']}" for r in rows
            )
            or "(no workers)"
        )
        return 0
    if command == "worker-status":
        conn, config = _open(args.config, None)
        workers = Coordinator(conn, producer=config.producer).list_workers()
        runs = RunRepository(conn, producer=config.producer).list_runs()
        conn.close()
        out = {
            "workers_total": len(workers),
            "workers_active": sum(1 for w in workers if w["status"] == "active"),
            "tasks_running": sum(
                1 for r in runs if r.status in ("CLAIMED", "STARTING", "RUNNING")
            ),
            "tasks_queued": sum(1 for r in runs if r.status == "QUEUED"),
            "tasks_total": len(runs),
        }
        print(
            json.dumps(out, indent=2)
            if args.json
            else "\n".join(f"{k}: {v}" for k, v in out.items())
        )
        return 0
    if command == "task-list":
        conn, config = _open(args.config, None)
        rows = Coordinator(conn, producer=config.producer).list_tasks(
            experiment_id=args.experiment
        )
        conn.close()
        print(
            json.dumps(rows, indent=2)
            if args.json
            else "\n".join(
                f"{r['task_id']}\t{r['status']}\t{r.get('worker_id') or '-'}\t{r['experiment_id']}"
                for r in rows
            )
            or "(no tasks)"
        )
        return 0
    if command == "task-inspect":
        conn, config = _open(args.config, None)
        try:
            row = Coordinator(conn, producer=config.producer).get_task(args.task_id)
        except Exception as exc:
            conn.close()
            return _error(str(exc))
        conn.close()
        print(json.dumps(row, indent=2))
        return 0
    if command == "submission-list":
        conn, config = _open(args.config, None)
        rows = Coordinator(conn, producer=config.producer).list_submissions(
            task_id=args.task, experiment_id=args.experiment
        )
        conn.close()
        print(
            json.dumps(rows, indent=2)
            if args.json
            else "\n".join(
                f"{r['submission_id']}\t{r['task_id']}\t{r['worker_id']}\t{r['status']}"
                for r in rows
            )
            or "(no submissions)"
        )
        return 0
    if command == "verify-task":
        conn, config = _open(args.config, None)
        rec = verify_task_artifacts(
            conn,
            task_id=args.task_id,
            submission_id=args.submission,
            artifacts_dir=config.storage.artifacts_dir,
        )
        replay = (
            replay_task(
                conn,
                task_id=args.task_id,
                artifacts_dir=config.storage.artifacts_dir,
                submission_id=args.submission,
            )
            if args.replay
            else None
        )
        conn.close()
        verify_out = {
            "artifact_verification": rec.to_dict(),
            "replay": replay.to_dict() if replay else None,
        }
        print(json.dumps(verify_out, indent=2))
        return (
            0
            if rec.verdict == "VERIFIED"
            and (replay is None or replay.verdict == "VERIFIED")
            else 1
        )
    if command == "verification-list":
        conn, config = _open(args.config, None)
        rows = list_verifications(
            conn, task_id=args.task, experiment_id=args.experiment
        )
        conn.close()
        print(
            json.dumps(rows, indent=2)
            if args.json
            else "\n".join(
                f"{r['verification_id']}\t{r['task_id']}\t{r['verdict']}" for r in rows
            )
            or "(no verifications)"
        )
        return 0
    if command == "evidence-build":
        conn, config = _open(args.config, None)
        try:
            manifest = build_package(
                conn,
                experiment_id=args.experiment_id,
                artifacts_dir=config.storage.artifacts_dir,
                status=args.status,
            )
        except Exception as exc:
            conn.close()
            return _error(str(exc))
        conn.close()
        print(json.dumps(manifest, indent=2))
        return 0
    if command == "evidence-verify":
        conn, config = _open(args.config, None)
        out = verify_package(
            conn, args.evidence_id, artifacts_dir=config.storage.artifacts_dir
        )
        conn.close()
        print(json.dumps(out, indent=2))
        return 0 if out["ok"] else 1
    if command == "evidence-transition":
        conn, config = _open(args.config, None)
        try:
            manifest = evidence_transition(
                conn, evidence_id=args.evidence_id, target=args.to, reason=args.reason
            )
        except Exception as exc:
            conn.close()
            return _error(str(exc))
        conn.close()
        print(
            json.dumps(
                {
                    "evidence_id": args.evidence_id,
                    "status": manifest["status"],
                    "package_hash": manifest["package_hash"],
                },
                indent=2,
            )
        )
        return 0
    if command == "evidence-list":
        conn, config = _open(args.config, None)
        rows = list_packages(conn, experiment_id=args.experiment)
        conn.close()
        print(
            json.dumps(rows, indent=2)
            if args.json
            else "\n".join(
                f"{r['evidence_id']}\t{r['experiment_id']}\t{r['status']}" for r in rows
            )
            or "(no evidence packages)"
        )
        return 0
    if command == "demo-distributed":
        import os as _os
        import shutil
        import subprocess

        workdir = args.workdir.resolve()
        if workdir.exists():
            shutil.rmtree(workdir)
        (workdir / "configs").mkdir(parents=True)
        db_path = workdir / "demo.sqlite3"
        artifacts_dir = workdir / "artifacts"
        config_path = workdir / "configs" / "algolab.yaml"
        config_path.write_text(
            "storage:\n  path: "
            + str(db_path)
            + "\n  artifacts_dir: "
            + str(artifacts_dir)
            + "\n"
            "budget:\n  weekly_credits: 500\n  lifetime_cap_credits: 5000\n  max_run_credits: 500\n  max_cost: 500\n",
            encoding="utf-8",
        )
        env = _os.environ.copy()
        src = str(Path(__file__).resolve().parents[2])
        env["PYTHONPATH"] = src + (
            _os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else ""
        )

        def run_cli2(*cmd: str) -> str:
            p = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "algolab.cli",
                    "--config",
                    str(config_path),
                    *cmd,
                ],
                capture_output=True,
                text=True,
                env=env,
            )
            if p.returncode != 0:
                raise RuntimeError(
                    f"command failed: {' '.join(cmd)}\n{p.stdout}\n{p.stderr}"
                )
            return p.stdout.strip()

        run_cli2("init-db")
        run_cli2(
            "budget-grant", "--credits", "500", "--cost", "500", "--key", "demo-grant"
        )
        import uuid

        hyp_id = f"HYP-{uuid.uuid4().hex[:24]}"
        cand_id = f"CAND-{uuid.uuid4().hex[:24]}"
        exp_id = f"EXP-{uuid.uuid4().hex[:24]}"
        hyp = workdir / "hyp.json"
        cand = workdir / "cand.json"
        exp = workdir / "exp.json"
        hyp.write_text(
            json.dumps(
                {
                    "id": hyp_id,
                    "schema_version": "1.0.0",
                    "statement": "A deterministic optimizer config can be evaluated by independent workers and verified reproducibly.",
                    "mechanism": "Queue leases, artifact manifests, and replay verification allow independent workers to contribute safely.",
                    "baseline": "quadratic_optimizer/default",
                    "primary_metric": "final_objective",
                    "predicted_effect": {
                        "direction": "decrease",
                        "minimum_relative_change": 0.0,
                    },
                    "disconfirmation": "Metrics differ on replay or artifacts fail hash verification.",
                    "confounders": ["seed"],
                    "status": "draft",
                    "parent_ids": [],
                }
            ),
            encoding="utf-8",
        )
        cand.write_text(
            json.dumps(
                {
                    "id": cand_id,
                    "schema_version": "1.0.0",
                    "hypothesis_ids": [hyp_id],
                    "parent_ids": [],
                    "kind": "optimizer",
                    "changes": [{"max_iterations": 200, "dim": 8}],
                    "expected_mechanism": "Smaller problem for fast deterministic demo.",
                    "resource_delta": {},
                    "validators": ["static_validation"],
                    "risks": [],
                }
            ),
            encoding="utf-8",
        )
        exp.write_text(
            json.dumps(
                {
                    "id": exp_id,
                    "schema_version": "1.0.0",
                    "hypothesis_ids": [hyp_id],
                    "candidate_ids": [cand_id],
                    "baseline_ids": ["quadratic_optimizer/default"],
                    "primary_metric": "final_objective",
                    "secondary_metrics": [],
                    "seeds": [11, 23, 37, 41],
                    "budget": {"max_compute_credits": 500.0, "max_cost": 500.0},
                    "stages": ["screening"],
                    "stop_conditions": ["budget_exceeded"],
                    "status": "planned",
                }
            ),
            encoding="utf-8",
        )
        run_cli2("create-hypothesis", "--file", str(hyp))
        run_cli2("create-candidate", "--file", str(cand))
        run_cli2("create-experiment", "--file", str(exp))
        run_cli2("approve-experiment", exp_id)
        run_cli2("expand-experiment", exp_id, "--key", "demo-expand-1")
        # two workers in parallel
        p1 = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "algolab.cli",
                "--config",
                str(config_path),
                "worker",
                "--once",
            ],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        p2 = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "algolab.cli",
                "--config",
                str(config_path),
                "worker",
                "--once",
            ],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        p1.communicate()
        p2.communicate()
        # drain
        subprocess.run(
            [
                sys.executable,
                "-m",
                "algolab.cli",
                "--config",
                str(config_path),
                "worker",
            ],
            env=env,
            capture_output=True,
            text=True,
        )
        runs = json.loads(run_cli2("list-runs", "--experiment", exp_id, "--json"))
        submissions = json.loads(
            run_cli2("submission-list", "--experiment", exp_id, "--json")
        )
        verifications = []
        for r in runs:
            if r["status"] == "SUCCEEDED":
                v = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "algolab.cli",
                        "--config",
                        str(config_path),
                        "verify-task",
                        r["run_id"],
                        "--replay",
                        "--json",
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                )
                verifications.append({"run_id": r["run_id"], "ok": v.returncode == 0})
        ev = json.loads(run_cli2("evidence-build", exp_id, "--json"))
        result = {
            "ok": all(r["status"] == "SUCCEEDED" for r in runs)
            and len(verifications) == len(runs),
            "experiment_id": exp_id,
            "runs_total": len(runs),
            "runs_succeeded": sum(1 for r in runs if r["status"] == "SUCCEEDED"),
            "submissions": len(submissions),
            "verifications_ok": sum(1 for v in verifications if v["ok"]),
            "evidence_id": ev["evidence_id"],
            "evidence_status": ev["status"],
            "workdir": str(workdir),
        }
        print(json.dumps(result, indent=2))
        return 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
