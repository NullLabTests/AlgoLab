# Distributed Compute (v1 local-first)

## Scope
This increment implements a local, multi-process distributed execution protocol on top of AlgoLab's existing run queue. It proves safe task leasing, worker identity, idempotent/duplicate-aware submissions, verification, and evidence packaging without requiring network services.

## Components
- **Coordinator** (`algolab.distributed.coordinator.Coordinator`): registers workers, lists tasks, records submissions.
- **Protocol** (`algolab.distributed.protocol`): versioned task envelope (`algolab.task.v1`), deterministic task hash, submission fingerprint.
- **Queue/leases** (existing `RunQueue`): atomic claim via SQLite transaction; lease expiry + recovery.
- **Workers** (`Worker`): local subprocess executors; register identity; claim tasks; produce artifacts; record submission.
- **Verification** (`algolab.distributed.verification`): artifact manifest hash verification and clean replay.
- **Evidence package** (`algolab.evidence.package`): immutable manifest linking runs/submissions/verifications with guarded status transitions.

## Task lifecycle
1. Experiment approved and expanded into runs (existing).
2. Worker registers (`workers` table) and heartbeats.
3. Worker claims queued run atomically (`QUEUED -> CLAIMED`).
4. Worker executes workload subprocess in run artifact dir.
5. Worker finalizes run (`SUCCEEDED/FAILED/CANCELLED`) and writes artifact manifest/completion.
6. Worker records append-only submission (`task_submissions`) with deterministic fingerprint.
7. Verifier checks artifact hashes and/or replays workload; records `verifications`.
8. Evidence package built; may transition only through guarded states.

## Safety properties
- **No double claim:** SQLite `BEGIN IMMEDIATE` claim transaction.
- **Duplicate submission detection:** unique `(task_id, fingerprint)` plus explicit duplicate return.
- **Conflicting success detection:** second different successful submission for same task recorded as `CONFLICT`, not accepted.
- **Crash recovery:** expired leases become `ORPHANED`; recovery requeues or finalizes from verified artifacts.
- **Untrusted workers:** submissions are records, not truth; verification/evidence guards required for promotion.
- **No inbound ports:** local process model only.

## CLI
```bash
algolab worker-register --json
algolab worker-list
algolab worker-status
algolab task-list --experiment EXP-...
algolab task-inspect RUN-...
algolab submission-list --experiment EXP-...
algolab verify-task RUN-... --replay --json
algolab evidence-build EXP-... --json
algolab evidence-verify EVD-...
algolab evidence-transition EVD-... --to VERIFIED --reason "all checks passed"
```

## Local demo
```bash
PYTHONPATH=implementation/algolab/src python3 -m algolab.cli demo-distributed --json
```
The demo creates a local DB/artifacts workdir, expands a deterministic experiment, runs two local workers, verifies completed runs with replay, and builds an evidence package.

## Limitations / next
- Transport is local DB/process only; no remote HTTP/P2P transport yet.
- No cryptographic worker signatures (identity is local registration id).
- No multi-verifier quorum policy yet.
- Verification replay compares stable metrics; timing fields are excluded.
- Promotion means verified evidence package, not algorithmic discovery.
