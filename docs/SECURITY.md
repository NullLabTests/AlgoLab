# Security and Trust Boundaries

## Trust model
- Workers, agents, and external inputs are untrusted.
- Coordinator/verifier decisions are based on validated records and artifact hashes, not worker claims.

## Current controls
- Subprocess execution uses argv lists with `shell=False`.
- Environment is allowlisted; relative `PYTHONPATH` entries are resolved to absolute paths before subprocess launch.
- Artifact manifests are hash-verified.
- Task submissions are append-only; duplicates/conflicts are detected.
- Evidence promotion is guarded by verification/artifact checks.
- No public inbound ports in the local demo/worker model.

## Required next controls
- Worker authentication/authorization for remote transports.
- Signed task envelopes and submissions.
- Sandboxed execution (container/seccomp/nsjail) for untrusted candidate code.
- Resource quotas/cgroups for CPU/memory/disk.
- Input schema validation for remote messages.
- Secret redaction policy for artifacts/logs.
- Audit log export and tamper-evident packaging.
