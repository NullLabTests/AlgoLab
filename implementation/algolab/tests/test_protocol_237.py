"""Protocol-237 tests: second-substrate (S2) frozen contract and driver.

Protocol 237 changes the task surface only (iris / digits-300 / held-out
wine) while every gate, margin (0.005), operator, cost, seed and arm stays
byte-frozen from protocol-235-v1. These tests pin the driver configuration
and verify the CLI can reproduce the registered ``ablations=()`` grid.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from algolab.cli.main import main as cli_main
from algolab.search import workload_s2 as s2
from algolab.search.harness import ARMS_PROTOCOL_234, resolve_workload

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestProtocol237Contract:
    def test_frozen_s2_metadata(self) -> None:
        view = resolve_workload("s2")
        assert s2.S2_WORKLOAD_VERSION == "1.0.0"
        assert s2.S2_TASK_SUITE_VERSION == "1.0.0"
        assert s2.DISCOVERY_MARGIN == 0.005
        assert view.environment_version == "1.0.0"
        assert view.task_suite_version == "1.0.0"
        assert view.discovery_gate_version == "1.0.0"
        assert s2.TASK_FAMILIES == ("alpha", "beta")
        assert s2.HELD_OUT_FAMILY == "gamma"
        assert s2.operators() == (
            "k1", "k3", "k11", "k21", "dist-weight", "manhattan", "chebyshev")
        assert set(s2.NOMINAL_COSTS.values()) == {10.0}

    def test_driver_config_matches_frozen_grid(self) -> None:
        path = REPO_ROOT / "scripts" / "run_protocol_237.py"
        spec = importlib.util.spec_from_file_location("run_protocol_237", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cfg = module.build_cfg()
        assert cfg.experiment_id == "protocol-237-v1"
        assert cfg.workload == "s2"
        assert cfg.trials == 32
        assert cfg.episodes_per_trial == 2
        assert cfg.budget_credits == 150.0
        assert cfg.prior_attempts_per_family == 20
        assert cfg.prior_seed == 101
        assert cfg.analysis_seed == 11
        assert cfg.seed_base == 7
        assert cfg.top_k == 3
        assert cfg.promotion_threshold == 0.005
        assert cfg.arms == ARMS_PROTOCOL_234
        assert cfg.ablations == ()

    def test_cli_preserves_empty_ablation_grid(self, tmp_path: Path) -> None:
        db = tmp_path / "s2.db"
        out = tmp_path / "s2-artifacts"
        code = cli_main([
            "search-run", "protocol-237-grid",
            "--path", str(db),
            "--dir", str(out),
            "--workload", "s2",
            "--trials", "1",
            "--episodes", "1",
            "--prior-attempts", "1",
            "--arms", "static",
            "--ablations", "",
        ])
        assert code == 0
        manifest = json.loads((out / "manifest.json").read_text())
        assert manifest["ablations"] == []
        stats = json.loads((out / "statistics.json").read_text())
        assert set(stats["per_condition"]) == {"static"}

    def test_cli_propagates_manifest_provenance_flags(
            self, tmp_path: Path) -> None:
        db = tmp_path / "s2-provenance.db"
        out = tmp_path / "s2-provenance-artifacts"
        code = cli_main([
            "search-run", "protocol-237-provenance",
            "--path", str(db),
            "--dir", str(out),
            "--workload", "s2",
            "--trials", "1",
            "--episodes", "1",
            "--prior-attempts", "1",
            "--arms", "static",
            "--ablations", "",
            "--promotion-threshold", "0.005",
            "--producer", "research",
            "--notes", "protocol 237 second substrate",
        ])
        assert code == 0
        manifest = json.loads((out / "manifest.json").read_text())
        assert manifest["promotion_threshold"] == 0.005
        assert manifest["producer"] == "research"
        assert manifest["notes"] == "protocol 237 second substrate"
        environment = json.loads((out / "environment.json").read_text())
        assert environment["promotion_threshold"] == 0.005
