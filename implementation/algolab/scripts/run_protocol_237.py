"""Run the protocol-237-v1 experiment (auditable driver).

Protocol 237 is the second-substrate transfer experiment
(spec/research/237_SECOND_SUBSTRATE_TRANSFER.md): the frozen protocol-234
ten-arm grid on the shifted sklearn KNN suite ``s2`` (iris / digits-300 /
held-out wine), with every gate, margin (0.005 for all families), operator,
cost, seed and arm byte-frozen from protocol-235-v1. The only registered
lever is the task surface.

The generic CLI defaults differ from the frozen grid (episodes, prior size,
arms and ablations), so this driver pins the exact configuration before
sealing ``experiments/protocol-237-v1``.

Usage (from implementation/algolab, using the project venv):

    .venv/bin/python scripts/run_protocol_237.py \\
        [--force] [--db /tmp/algolab-237.sqlite3]

Artifacts are written to experiments/protocol-237-v1.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from algolab.search import ExperimentConfig, main
from algolab.search import workload_s2 as s2
from algolab.search.harness import ARMS_PROTOCOL_234
from algolab.storage.db import connect

EXPERIMENT_ID = "protocol-237-v1"
CHANGES_FROM_235 = (
    "second substrate (S2: iris/digits-300/wine, same KNN knob set); "
    "all gates, margins 0.005, costs, seeds and 10 arms frozen from 235-v1"
)


def build_cfg() -> ExperimentConfig:
    return ExperimentConfig(
        experiment_id=EXPERIMENT_ID,
        workload="s2",
        trials=32,
        episodes_per_trial=2,
        prior_attempts_per_family=20,
        budget_credits=150.0,
        promotion_threshold=s2.DISCOVERY_MARGIN,
        arms=ARMS_PROTOCOL_234,
        ablations=(),
        analysis_seed=11,
        prior_seed=101,
        seed_base=7,
        top_k=3,
        producer="research",
        notes=f"protocol 237 {CHANGES_FROM_235}",
    )


def main_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="overwrite an existing committed bundle")
    parser.add_argument(
        "--db", default="/tmp/algolab-237.sqlite3",
        help="scratch sqlite path for attempt persistence (default: "
             "/tmp/algolab-237.sqlite3)")
    parser.add_argument(
        "--out", default=None,
        help="artifact directory (default: experiments/protocol-237-v1)")
    args = parser.parse_args(argv)

    artifact_dir = (
        Path(args.out) if args.out
        else Path(__file__).resolve().parents[1] / "experiments" / EXPERIMENT_ID)
    if artifact_dir.exists() and not args.force \
            and (artifact_dir / "manifest.json").exists():
        print(f"error: {artifact_dir} already has a manifest; "
              "use --force to overwrite", file=sys.stderr)
        return 1

    cfg = build_cfg()
    conn: sqlite3.Connection = connect(args.db, initialize=args.force)
    print(f"writing artifacts to: {artifact_dir}")
    return main(cfg, conn, artifact_dir, force=args.force, out=sys.stdout)


if __name__ == "__main__":
    raise SystemExit(main_cli())
