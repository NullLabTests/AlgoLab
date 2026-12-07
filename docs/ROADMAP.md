# Roadmap

## M0 Audit and preservation (done in this increment)
- Audited existing architecture/history/tests.
- Preserved research history and existing behavior.
- Added evolution audit/architecture docs.

## M1 Unified research and evidence architecture (partial)
- Added evidence package schema/status guards and verification records.
- Still needed: full hypothesis->candidate->experiment->result->evidence linkage CLI, signed manifests, clean-checkout replay command.

## M2 Experiment execution and resource accounting (partial)
- Existing deterministic subprocess execution/budget/recovery preserved.
- Added resource_records schema placeholder.
- Still needed: resource profile scheduler, normalized resource record emission, measurement-fidelity labels.

## M3 Multi-worker task distribution (local-first done)
- Added coordinator, worker registry, task envelopes, submission dedup/conflict handling, local two-worker demo/tests.
- Still needed: remote transport, authenticated outbound-only worker agent, object-store artifact sync.

## M4 Independent verification and reproducibility (partial)
- Added artifact verification + replay verification + evidence verification.
- Still needed: independent clean-checkout verifier workflow, quorum/multi-machine verification records.

## M5 Agent research and meta-learning (not started in this increment)
- Existing meta-search harness preserved.
- Still needed: role-separated agent interfaces, policy replay CLI over historical runs, promotion gate for policy defaults.

## M6 Research-domain plugins and cryptography demonstration (not started)
- Still needed: pluggable problem interface, toy-group Pollard-rho style distributed workload as validation domain (authorized/public-toy only).

## M7 Observability/docs/end-to-end validation (partial)
- Added docs and tests for distributed/verification increment.
- Still needed: dashboard/status UI, end-to-end clean-checkout CI job, performance scaling report.
