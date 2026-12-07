# Evidence Model

## Purpose
Make every run/result independently inspectable and prevent promotion without verification.

## Evidence package (`algolab.evidence_package.v1`)
Built by `algolab evidence-build EXP_ID`. The manifest captures:
- experiment id and package id/hash
- run records (status, candidate/baseline, seed, config fingerprint, metrics)
- artifact directory + artifact manifest hash + manifest verification result per run
- submission records
- verification records
- summary counts

The package hash is SHA-256 over canonical JSON (excluding `package_hash`).

## Statuses
`PROPOSED -> REGISTERED -> RUNNING -> COMPLETED -> REPRODUCED/VERIFIED -> PROMOTED` with `REJECTED`/`SUPERSEDED` side exits.

## Guards
- `VERIFIED` requires at least one verification record and all recorded verifications verdict=`VERIFIED`.
- `PROMOTED` requires current status `VERIFIED`, all runs `SUCCEEDED`, all artifact manifests verified, and verification records present/all verified.
- Promotion note is explicit: verified evidence package only; **not** an algorithmic discovery declaration.

## Verification
`verify-task` performs:
- artifact manifest hash verification;
- completion/status consistency check;
- optional clean replay in a temp dir (`--replay`) comparing stable metrics.

`evidence-verify` re-checks package hash and artifact hashes against local artifacts.

## Reproducibility metadata
Run artifacts already include config, environment snapshot, stdout/stderr, metrics, resource usage, artifact manifest, completion record. Evidence packages reference those artifacts by hash.
