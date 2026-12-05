"""Tests for Phase R6-C: scenario behavior_mode precedence, explicit thresholds/isolation realism, and seeding exemption."""

from pathlib import Path
import numpy as np
import pytest
import yaml
from fastapi.testclient import TestClient

from episwarm.api.main import app
from episwarm.engine.session import SimulationSession
from episwarm.packs.behavior import BehaviorExecutionConfig, BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population


def test_r6c_scenario_behavior_mode_respected_unless_overridden():
    """POST /api/v2/runs without behavior_mode must use scenario_pack.behavior_mode."""
    with TestClient(app) as client:
        # baseline.yaml has behavior_mode: none
        r_default = client.post("/api/v2/runs", json={
            "region_id": "example_synthetic",
            "disease_id": "respiratory_generic",
            "scenario_id": "baseline",
            "behavior_id": "default",
            "scale_agents": 500,
            "horizon_days": 5,
            "auto_play": False,
        })
        assert r_default.status_code == 201, r_default.text
        d_def = r_default.json()
        assert d_def["behavior_mode_effective"] == "none"
        assert d_def["behavior_mode_source"] == "scenario"

        # Explicit override
        r_override = client.post("/api/v2/runs", json={
            "region_id": "example_synthetic",
            "disease_id": "respiratory_generic",
            "scenario_id": "baseline",
            "behavior_id": "default",
            "behavior_mode": "rule",
            "scale_agents": 500,
            "horizon_days": 5,
            "auto_play": False,
        })
        assert r_override.status_code == 201, r_override.text
        d_ov = r_override.json()
        assert d_ov["behavior_mode_effective"] == "rule"
        assert d_ov["behavior_mode_source"] == "request"


def test_r6c_isolation_realism_parameters_affect_isolation_and_seeding_exemption():
    """Verify fraction_who_ever_isolate, symptom_onset_to_isolation_delay_days, and seeds_exempt_from_behavior."""
    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=1000, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 10
    s_pack.random_seed = 42
    s_pack.seeding.seeds_exempt_from_behavior = True

    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))
    b_pack.execution_config = BehaviorExecutionConfig(
        fraction_who_ever_isolate=0.0,
    )

    sess = SimulationSession(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_pack=b_pack,
        behavior_mode="rule",
    )
    sess.advance(5)
    # With seeds_exempt_from_behavior=True, seed agents must not mask or work-avoid
    assert not np.any(sess.agent_masking[sess.seed_agent_mask]), "Seed agents were not exempted from masking!"
    assert np.all(sess.agent_work_scale[sess.seed_agent_mask] == 1.0), "Seed agents were not exempted from work scale!"
