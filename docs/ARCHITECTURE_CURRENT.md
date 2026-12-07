# Current Architecture (pre-evolution snapshot, audited 2026-12-07)

## High-level shape
AlgoLab is a single Python package (`implementation/algolab/src/algolab`) with a SQLite-backed control plane and local subprocess execution.

## Components

```text
CLI (algolab.cli.main)
  -> config/control (AlgolabConfig, BudgetLedger)
  -> storage (SQLite schema v3, EventStore, repositories)
  -> execution (ExperimentExpansion, RunQueue, Worker, Recovery, Artifacts, Aggregation)
  -> workloads (quadratic_optimizer; search workloads for KL line)
  -> knowledge/search/meta_search (research-line evidence/policies/harnesses)
```

## Data plane
- SQLite file (`data/algolab.sqlite3` by default).
- Core tables: `events`, `entities`, `ledger_entries`, `reservations`, `runs`, `expansions`.
- Research tables (v3): `tasks`, `evidence`, `operator_uses`, `operator_stats`, `search_episodes`.
- Append-only triggers protect `events`, `ledger_entries`, and v3 scientific records; `entities` provenance columns are immutable.

## Control plane / lifecycle
- Entities: hypothesis/candidate/experiment manifests validated and stored.
- Experiment approval required before expansion.
- `ExperimentExpansion` materializes run rows idempotently (`expansions` key).
- `RunQueue.claim_next()` atomically claims queued runs (`BEGIN IMMEDIATE`).
- `Worker` executes workload subprocess (`shell=False`, argv list, env allowlist, cwd=run artifact dir), captures logs/resources, writes metrics/artifact manifest/completion.
- `recover_runs()` marks expired leases orphaned and reconciles from verified artifacts or requeues/fails.

## Budget model
- Credits + monetary cost tracked in append-only ledger.
- Reserve before/for run lifecycle; charge actual usage on success; release on non-success; partial charge releases remainder.

## Evidence/provenance (existing)
- Event store records mutations.
- Run artifacts include manifest/config/env/logs/metrics/resource usage/hash manifest/completion.
- Aggregation summarizes succeeded runs; does not declare discovery.

## Boundaries / trust
- Worker execution is local subprocess with explicit argv/env allowlist.
- No remote worker protocol, no worker auth, no result signature/verification quorum.
- CLI/operator is trusted local user.

## Observed limitations
- No first-class task submission/result schema for distributed workers.
- No evidence promotion state machine.
- No independent verification record object.
- No multidimensional resource accounting beyond credits/cost and per-run resource usage JSON.
- Search-harness task registration labels workloads as `toy-discovery` for schema-v3 task rows (research-line provenance smell; not changed in this snapshot except noted in audit).
