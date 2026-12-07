# Evolution Architecture (target / implemented increment)

## Goal
Evolve AlgoLab into a verifiable, AI-orchestrated, distributed scientific discovery laboratory while preserving existing research history and M0/M1 execution behavior.

## Implemented in this increment (additive)
- **Distributed protocol v1 (local-first):** versioned task envelopes derived from existing run records, worker registry, append-only task submissions, conflict/duplicate detection.
- **Coordinator:** SQLite-backed coordinator (`algolab.distributed.coordinator`) for worker registration/heartbeat/listing, task listing, submission recording.
- **Execution integration:** `Worker` registers with coordinator and records an append-only submission after each finalized run.
- **Verification:** artifact-manifest verification and clean replay verification (`algolab.distributed.verification`) producing append-only verification records.
- **Evidence packages:** build/verify/transition evidence manifests (`algolab.evidence.package`) with guarded promotion states.
- **Schema v4:** additive tables for workers/task_submissions/verifications/evidence_packages/resource_records (append-only triggers on scientific/audit records).
- **CLI:** `worker-register/list/status`, `task-list/inspect`, `submission-list`, `verify-task`, `verification-list`, `evidence-build/verify/transition/list`.
- **Demo:** `algolab demo-distributed` runs a local two-worker experiment, verifies runs, and builds an evidence package.

## Target six-layer mapping

| Layer | Current increment | Next increment |
|---|---|---|
| Research intelligence | Existing research-line policies/meta-search preserved; no autonomous promotion authority added | Add explicit role interfaces (director/hypothesis/impl/experiment/reviewer/verifier/meta) with model-independent adapters and budgeted decision logs |
| Experiment execution | Existing deterministic subprocess run path + artifacts + recovery preserved | Add resource profiles, container/sandbox adapters, measurement-fidelity classes, remote execution receipts |
| Distributed compute | Local multi-process coordinator/worker protocol, leases, duplicate/conflict checks | Add outbound-only remote transport, authenticated workers, task leasing API, object-store artifact transport |
| Algorithm discovery | Existing workload adapters and search harnesses preserved | Add common problem/candidate plugins for non-KL domains, explicit baseline/correctness oracle contracts |
| Evidence & verification | Hash-verified artifacts, submission/verifications, evidence package states/guards | Add signed artifacts, multi-verifier quorum, clean-checkout replay command, statistical promotion reports |
| Knowledge & memory | Existing event store/evidence tables/search history preserved | Add research lineage graph, hypothesis/candidate/outcome index, deterministic historical replay CLI over all runs |

## Non-negotiable invariants
- No result promoted without verification records and verified artifacts.
- Agents/workers cannot self-promote.
- Existing append-only history remains intact.
- CPU-only local path remains default.
- No paid services required.
