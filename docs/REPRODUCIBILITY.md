# Reproducibility

## Environment
- Python >= 3.11 (tested with local Python 3.14 in this run).
- CPU-only.
- No paid APIs.

## Setup
```bash
cd /home/illy/AlgoLaB/implementation/algolab
python3 -m venv .venv
. .venv/bin/activate
pip install -e .[dev]
```

## Tests
```bash
cd /home/illy/AlgoLaB
PYTHONPATH=implementation/algolab/src python3 -m pytest -q
```

## Local distributed demo (reproducible, deterministic workload)
```bash
cd /home/illy/AlgoLaB
PYTHONPATH=implementation/algolab/src python3 -m algolab.cli demo-distributed --json
```

## Verify a task
```bash
PYTHONPATH=implementation/algolab/src python3 -m algolab.cli verify-task RUN-... --replay --json
```

## Evidence package
```bash
PYTHONPATH=implementation/algolab/src python3 -m algolab.cli evidence-build EXP-... --json
PYTHONPATH=implementation/algolab/src python3 -m algolab.cli evidence-verify EVD-... --json
```

## Notes
- Run artifact manifests contain SHA-256 hashes for produced files.
- Replay verification compares stable metrics and ignores elapsed timing.
- Existing historical experiment bundles under `implementation/algolab/experiments/` are preserved as historical evidence.
