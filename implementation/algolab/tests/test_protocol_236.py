"""Protocol-236 tests: alpha discovery-margin recalibration (registered lever).

Protocol 235 shipped a single 0.005 margin for every family. Protocol 236
pre-registers one lever: alpha's margin is recalibrated to 0.0035 (two
breast_cancer CV lattice steps), beta/gamma stay at 0.005, workload/task-suite
versions bump to 1.2.0, and the discovery gate version bumps to 1.1.0. These
tests pin the deterministic gate boundaries, explicit-threshold override,
metadata/manifest propagation, and the absence of any bypass.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from algolab.search import ExperimentConfig, PolicyComparison
from algolab.search import workload_hpo as hpo
from algolab.search.harness import resolve_workload
from algolab.storage.db import connect

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestRegisteredConstants:
    def test_versions_and_margins_match_preregistration(self) -> None:
        assert hpo.HPO_WORKLOAD_VERSION == "1.2.0"
        assert hpo.HPO_TASK_SUITE_VERSION == "1.2.0"
        assert hpo.DISCOVERY_GATE_VERSION == "1.1.0"
        assert hpo.DISCOVERY_MARGIN == 0.005  # global continuity bar
        assert hpo.FAMILY_DISCOVERY_MARGINS == {
            "alpha": 0.0035,
            "beta": 0.005,
            "gamma": 0.005,
        }

    def test_margin_resolution_is_family_keyed_and_fail_closed(self) -> None:
        assert hpo.discovery_margin("alpha") == 0.0035
        assert hpo.discovery_margin("beta") == 0.005
        assert hpo.discovery_margin("gamma") == 0.005
        with pytest.raises(KeyError):
            hpo.discovery_margin("delta")

    def test_view_and_environment_metadata_echo_registered_values(self) -> None:
        view = resolve_workload("hpo")
        assert view.environment_version == "1.2.0"
        assert view.task_suite_version == "1.2.0"
        assert view.discovery_gate_version == "1.1.0"
        meta = hpo.environment_metadata()
        assert meta["environment_version"] == "1.2.0"
        assert meta["task_suite_version"] == "1.2.0"
        assert meta["discovery_gate_version"] == "1.1.0"
        assert meta["promotion_threshold"] == 0.005
        assert meta["workload_metadata"]["family_discovery_margins"] == {
            "alpha": 0.0035,
            "beta": 0.005,
            "gamma": 0.005,
        }
        assert meta["workload_metadata"]["discovery_margin_absolute"] == 0.005


class TestGateBoundaries:
    def test_alpha_boundary_is_two_lattice_steps(self, monkeypatch) -> None:
        # effect_1/2 both exactly at the 0.0035 alpha margin -> discovery.
        monkeypatch.setattr(hpo, "_baseline_accuracy", lambda f, s: 0.9)
        monkeypatch.setattr(hpo, "_cv_accuracy", lambda f, p, s: 0.9035)
        at = hpo.run_attempt(
            "alpha", "k11", seed_base=7, trial=0, episode=0, attempt=0)
        assert at.effect_1 == pytest.approx(0.0035, abs=1e-6)
        assert at.discovery is True

        monkeypatch.setattr(hpo, "_cv_accuracy", lambda f, p, s: 0.903499)
        below = hpo.run_attempt(
            "alpha", "k11", seed_base=7, trial=0, episode=0, attempt=0)
        assert below.discovery is False

    def test_beta_boundary_stays_at_0_005(self, monkeypatch) -> None:
        monkeypatch.setattr(hpo, "_baseline_accuracy", lambda f, s: 0.9)
        monkeypatch.setattr(hpo, "_cv_accuracy", lambda f, p, s: 0.9035)
        below = hpo.run_attempt(
            "beta", "k11", seed_base=7, trial=0, episode=0, attempt=0)
        assert below.discovery is False
        monkeypatch.setattr(hpo, "_cv_accuracy", lambda f, p, s: 0.905)
        at = hpo.run_attempt(
            "beta", "k11", seed_base=7, trial=0, episode=0, attempt=0)
        assert at.discovery is True

    def test_gamma_boundary_stays_at_0_005(self, monkeypatch) -> None:
        monkeypatch.setattr(hpo, "_baseline_accuracy", lambda f, s: 0.9)
        monkeypatch.setattr(hpo, "_cv_accuracy", lambda f, p, s: 0.9035)
        below = hpo.run_attempt(
            "gamma", "k11", seed_base=7, trial=0, episode=0, attempt=0)
        assert below.discovery is False
        monkeypatch.setattr(hpo, "_cv_accuracy", lambda f, p, s: 0.905)
        at = hpo.run_attempt(
            "gamma", "k11", seed_base=7, trial=0, episode=0, attempt=0)
        assert at.discovery is True

    def test_both_replicates_must_clear_margin(self, monkeypatch) -> None:
        monkeypatch.setattr(hpo, "_baseline_accuracy", lambda f, s: 0.9)
        monkeypatch.setattr(
            hpo, "_cv_accuracy",
            lambda f, p, s: 0.9035 if str(s).endswith("1007") else 0.9034,
        )
        at = hpo.run_attempt(
            "alpha", "k11", seed_base=7, trial=0, episode=0, attempt=0)
        assert (at.effect_1 >= 0.0035) != (at.effect_2 >= 0.0035)
        assert at.discovery is False

    def test_explicit_threshold_overrides_not_bypassed(self, monkeypatch) -> None:
        monkeypatch.setattr(hpo, "_baseline_accuracy", lambda f, s: 0.9)
        monkeypatch.setattr(hpo, "_cv_accuracy", lambda f, p, s: 0.95)
        high_gate = hpo.run_attempt(
            "alpha", "k11", seed_base=7, trial=0, episode=0, attempt=0,
            threshold=1.0)
        assert high_gate.discovery is False
        low_gate = hpo.run_attempt(
            "beta", "k11", seed_base=7, trial=0, episode=0, attempt=0,
            threshold=0.0035)
        assert low_gate.discovery is True

    def test_unknown_family_fails_closed_before_measurement(self) -> None:
        with pytest.raises(KeyError):
            hpo.run_attempt(
                "delta", "k11", seed_base=7, trial=0, episode=0, attempt=0)


class TestProtocol236Bundle:
    def test_driver_config_is_conformant(self) -> None:
        path = REPO_ROOT / "scripts" / "run_protocol_236.py"
        spec = importlib.util.spec_from_file_location("run_protocol_236", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cfg = module.build_cfg()
        assert cfg.experiment_id == "protocol-236-v1"
        assert cfg.workload == "hpo"
        assert cfg.trials == 96
        assert cfg.episodes_per_trial == 2
        assert cfg.budget_credits == 150.0
        assert cfg.prior_attempts_per_family == 20
        assert cfg.prior_seed == 101
        assert cfg.analysis_seed == 11
        assert cfg.seed_base == 7
        assert cfg.top_k == 3
        assert cfg.promotion_threshold == 0.005
        assert len(cfg.arms) == 10
        assert cfg.ablations == ()

    def test_bundle_environment_records_family_margins(
        self, tmp_path: Path
    ) -> None:
        cfg = ExperimentConfig(
            experiment_id="protocol-236-smoke",
            workload="hpo",
            trials=1,
            episodes_per_trial=2,
            prior_attempts_per_family=1,
            budget_credits=20.0,
            promotion_threshold=hpo.DISCOVERY_MARGIN,
            arms=("static",),
            ablations=(),
        )
        d = tmp_path / "art"
        conn = connect(":memory:", initialize=True)
        comp = PolicyComparison(cfg, conn, d)
        results = comp.run()
        stats = comp.analyze(results)
        held_out = comp.analyze_held_out(comp.run_held_out())
        comp.write_report(results, stats, held_out)
        comp.write_artifact_bundle(stats, held_out)

        manifest = json.loads((d / "manifest.json").read_text())
        assert manifest["environment_version"] == "1.2.0"
        assert manifest["task_suite_version"] == "1.2.0"
        assert manifest["discovery_gate_version"] == "1.1.0"
        env = json.loads((d / "environment.json").read_text())
        assert env["environment_version"] == "1.2.0"
        assert env["discovery_gate_version"] == "1.1.0"
        assert env["workload_metadata"]["family_discovery_margins"] == {
            "alpha": 0.0035,
            "beta": 0.005,
            "gamma": 0.005,
        }
        # Budget accounting: 1 trial x 2 episodes x (20 credits / 10 per
        # attempt) = 4 main attempts, 40 credits; no silent overspend.
        assert stats["per_condition"]["static"]["attempts"] == 4
        assert stats["per_condition"]["static"]["compute_credits"] == 40.0
        assert held_out["per_condition"]["static"]["attempts"] == 4
        assert held_out["per_condition"]["static"]["compute_credits"] == 40.0

    def test_harness_uses_family_keyed_margin_without_bypass(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        # Same recorded effect (0.0035) on both training families: alpha
        # clears its registered 0.0035 margin, beta must not clear 0.005.
        monkeypatch.setattr(hpo, "_baseline_accuracy", lambda f, s: 0.9)
        monkeypatch.setattr(hpo, "_cv_accuracy", lambda f, p, s: 0.9035)
        cfg = ExperimentConfig(
            experiment_id="protocol-236-keyed-gate",
            workload="hpo",
            trials=1,
            episodes_per_trial=2,
            prior_attempts_per_family=1,
            budget_credits=20.0,
            promotion_threshold=hpo.DISCOVERY_MARGIN,
            arms=("static",),
            ablations=(),
        )
        d = tmp_path / "art"
        conn = connect(":memory:", initialize=True)
        comp = PolicyComparison(cfg, conn, d)
        results = comp.run()
        stats = comp.analyze(results)
        comp.write_artifact_bundle(stats, None)
        rows = [
            json.loads(line)
            for path in sorted((d / "conditions").glob("*/raw-results.jsonl"))
            for line in path.read_text().splitlines()
            if line
        ]
        by_family = {row["family"]: row["discovery"] for row in rows}
        assert by_family == {"alpha": True, "beta": False}


class TestMachineryControl:
    @staticmethod
    def _write_bundle(root: Path, effect: float) -> None:
        arm = root / "conditions" / "static"
        arm.mkdir(parents=True, exist_ok=True)
        beta = {"trial": 0, "family": "beta", "effect_1": effect,
                "effect_2": effect, "discovery": True}
        gamma = {"trial": 0, "family": "gamma", "effect_1": effect,
                 "effect_2": effect, "discovery": True}
        (arm / "raw-results.jsonl").write_text(json.dumps(beta) + "\n")
        (arm / "held-out-raw-results.jsonl").write_text(json.dumps(gamma) + "\n")

    def test_control_accepts_matching_and_rejects_mismatch(
        self, tmp_path: Path
    ) -> None:
        path = REPO_ROOT / "scripts" / "check_236_machinery_control.py"
        spec = importlib.util.spec_from_file_location(
            "check_236_machinery_control", path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        ref = tmp_path / "ref"
        candidate = tmp_path / "candidate"
        self._write_bundle(ref, 0.01)
        self._write_bundle(candidate, 0.01)
        ok = module.check(candidate, ref)
        assert ok["pass"] is True
        assert ok["records_compared"] == 2

        self._write_bundle(candidate, 0.02)
        failed = module.check(candidate, ref)
        assert failed["pass"] is False
        assert failed["problems"]
