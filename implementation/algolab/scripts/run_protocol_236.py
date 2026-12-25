"""Run the protocol-236-v1 experiment (auditable driver).

Protocol 236 is the higher-N real-workload promotion
(spec/research/236_HIGHER_N_REAL_WORKLOAD_PROMOTION.md). Its single registered
lever is an alpha-side discovery-margin recalibration (0.005 -> 0.0035) with
per-family margins and a workload-version bump (1.1.0 -> 1.2.0); the driver
also raises trials 32 -> 96 as registered.

The alpha-margin lever is implemented in ``algolab.search.workload_hpo``
(``FAMILY_DISCOVERY_MARGINS``; versions 1.2.0 / gate 1.1.0). Before treating
a sealed ``protocol-236-v1`` bundle as confirmatory, check the registered
machinery-invariant control: trials 0..31 must byte-reproduce protocol-235-v1
beta/gamma outcomes (``scripts/check_236_machinery_control.py``). See
``docs/quality/protocol-236-implementation-note.md``.

Usage (from implementation/algolab, using the project venv):

    .venv/bin/python scripts/run_protocol_236.py \\
        [--force] [--db /tmp/algolab-236.sqlite3]

Artifacts are written to experiments/protocol-236-v1.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from algolab.search import ExperimentConfig, main
from algolab.search import workload_hpo as hpo
from algolab.search.harness import ARMS_PROTOCOL_234
from algolab.storage.db import connect

EXPERIMENT_ID = "protocol-236-v1"
CHANGES_FROM_235 = (
    "trials 32->96; registered alpha discovery-margin recalibration "
    "(alpha 0.0035, beta/gamma 0.005; HPO_WORKLOAD_VERSION/"
    "HPO_TASK_SUITE_VERSION 1.1.0->1.2.0, discovery_gate_version "
    "1.0.0->1.1.0)"
)


def build_cfg() -> ExperimentConfig:
    return ExperimentConfig(
        experiment_id=EXPERIMENT_ID,
        workload="hpo",
        trials=96,
        episodes_per_trial=2,
        prior_attempts_per_family=20,
        budget_credits=150.0,
        promotion_threshold=hpo.DISCOVERY_MARGIN,
        arms=ARMS_PROTOCOL_234,
        ablations=(),
        analysis_seed=11,
        prior_seed=101,
        seed_base=7,
        top_k=3,
        producer="research",
        notes=f"protocol 236 {CHANGES_FROM_235}",
    )


def main_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="overwrite an existing committed bundle")
    parser.add_argument(
        "--db", default="/tmp/algolab-236.sqlite3",
        help="scratch sqlite path for attempt persistence (default: "
             "/tmp/algolab-236.sqlite3)")
    parser.add_argument(
        "--out", default=None,
        help="artifact directory (default: experiments/protocol-236-v1)")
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
