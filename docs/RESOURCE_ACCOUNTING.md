# Resource Accounting

## Current (implemented)
- **Budget ledger** (`ledger_entries`, `reservations`): credits and monetary cost; grant/reserve/charge/release; idempotent keys; partial charge + overrun audit.
- **Per-run resource usage** (`resource_usage.json`): wall seconds, user/system CPU seconds, max RSS, exit code.
- **Run-level charged credits/cost** stored on run rows and completion artifacts.
- **Schema v4 resource_records table** exists for future normalized resource rows (additive, not yet fully populated by worker).

## Principles
- Credits are not universal; CPU/GPU/memory/storage/network/energy must be tracked separately when available.
- Monetary limits override compute-credit limits (existing ledger rule).
- Missing measurements must be recorded as unknown, not zero.

## Next steps
- Populate `resource_records` from worker completion.
- Add worker capability/resource profiles.
- Add scheduler cost model using measured CPU-seconds and RSS.
- Add optional energy sampling where platform supports it.
