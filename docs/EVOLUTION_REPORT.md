# Evolution Report (2026-12-07)

## Mission
Evolve AlgoLab toward a verifiable, distributed scientific discovery platform while preserving existing research history and scientific constraints.

## Inspected
- Real AlgoLab repo: `/home/illy/AlgoLaB` (git main, `865c6de`).
- Core code: storage, events, budget ledger, run queue/worker/recovery/artifacts, CLI, search/meta-search, workloads.
- Docs/specs: README, MASTER_SPEC, intent, STATUS, initial audit, protocols 230-244, DREAM_RSI audit/report.
- Tests executed in `implementation/algolab/tests`.

## Implemented
- **Audit docs:** `docs/EVOLUTION_AUDIT.md`, `docs/ARCHITECTURE_CURRENT.md`, `docs/EVOLUTION_ARCHITECTURE.md`.
- **Distributed protocol (local-first):** `algolab.distributed.protocol` (task envelopes, worker identity, submission fingerprint).
- **Coordinator:** `algolab.distributed.coordinator` (worker registry, task listing, append-only submissions, duplicate/conflict detection).
- **Verification:** `algolab.distributed.verification` (artifact hash verification + clean replay verification; append-only verification records).
- **Evidence packages:** `algolab.evidence.package` (build/verify/transition; guarded status machine; promotion blocked without verification).
- **Storage schema v4 (additive):** `workers`, `task_submissions`, `verifications`, `evidence_packages`, `resource_records` with append-only triggers where appropriate.
- **Execution integration:** worker registers with coordinator and records append-only submission after run finalization.
- **CLI additions:** `worker-register/list/status`, `task-list/inspect`, `submission-list`, `verify-task`, `verification-list`, `evidence-build/verify/transition/list`, `demo-distributed`.
- **Fix:** worker subprocess env now resolves relative `PYTHONPATH` entries to absolute paths, preventing silent import failure when running from repo root with relative PYTHONPATH.
- **Tests:** `tests/test_distributed.py` covering two workers/one experiment, duplicate+conflicting submission rejection, worker crash/lease recovery, verification+promotion guards, tampered artifact detection.

## Preserved
- Existing experiment bundles and protocol history untouched.
- Existing M0/M1 command behavior retained.
- No promotion criteria weakened; no discovery claims manufactured.
- Existing event-store/budget append-only invariants preserved.

## Actual checks run
- `PYTHONPATH=implementation/algolab/src python3 -m pytest -q` (implementation/algolab): **478 passed, 1 skipped, 20 warnings** before this increment (baseline).
- `PYTHONPATH=implementation/algolab/src python3 -m pytest -q tests/test_distributed.py`: **5 passed** after fixes.
- `PYTHONPATH=implementation/algolab/src python3 -m pytest -q`: **483 passed, 1 skipped, 12 warnings** (final).

Warnings were third-party sklearn deprecation/resource warnings seen during existing search tests; no test failures.

## Demonstrated capability
- A deterministic experiment can be expanded into runs, executed by two local workers, recovered after lease expiry, verified by artifact hash + replay, and packaged as evidence.
- Duplicate and conflicting submissions cannot silently overwrite accepted results.

## Limitations / blockers
- Distributed transport is local SQLite/process only (no remote authenticated outbound worker transport yet).
- No cryptographic signatures for workers/submissions.
- No sandbox/container isolation for untrusted candidate code.
- Resource accounting is not yet normalized into `resource_records` per run.
- Evidence promotion guard is implemented but not yet wired into a full hypothesis->candidate->discovery CLI workflow.
- Meta-search policy replay/promotion remains research-line specific; no new policy promoted.
- `demo-distributed` CLI command is implemented but not yet covered by a dedicated CLI smoke test in this run.

## Next milestone recommendation
Implement an outbound-only remote worker agent (HTTP pull) with signed submissions, artifact upload, and verifier quorum; then add a clean-checkout `verify-package` workflow that replays runs in an isolated environment and records machine-independent verification.
