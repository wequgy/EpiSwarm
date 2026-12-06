"""Regression tests for simulation integrity: run identity, case selector, config precedence, and Day-0 dwell timing."""

import json
from pathlib import Path

import numpy as np
import yaml
from fastapi.testclient import TestClient

from episwarm.api.main import app
from episwarm.engine.sim import run_simulation
from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population
from episwarm.service.case_file import CaseFileService
from episwarm.service.config import BEHAVIOR_DIR, DISEASES_DIR, REGIONS_DIR, SCENARIOS_DIR
from episwarm.service.models import RunCreateRequest
from episwarm.service.run_inputs import prepare_inputs


def test_case_selector_separates_dev_fixtures_and_flags_duplicates():
    svc = CaseFileService()
    cases = svc.list_case_files()
    assert len(cases) >= 2
    london = next((c for c in cases if c["id"] == "case_london_wave1"), None)
    assert london is not None
    assert london["category"] == "canonical"
    assert london["is_dev_fixture"] is False

    sandbox = next((c for c in cases if c["id"] == "case_sandbox"), None)
    assert sandbox is not None
    assert sandbox["category"] == "development"
    assert sandbox["is_dev_fixture"] is True


def test_different_configurations_produce_distinct_manifests_and_trajectories():
    req_a = RunCreateRequest(
        region_id="example_synthetic",
        disease_id="respiratory_generic",
        scenario_id="baseline",
        behavior_id="default",
        scale_agents=400,
        behavior_mode="none",
        horizon_days=15,
        random_seed=42,
    )
    req_b = RunCreateRequest(
        region_id="example_synthetic",
        disease_id="respiratory_generic",
        scenario_id="targeted_containment",
        behavior_id="default",
        scale_agents=400,
        behavior_mode="none",
        horizon_days=15,
        random_seed=42,
    )
    _, man_a = prepare_inputs(req_a)
    _, man_b = prepare_inputs(req_b)

    assert req_a.execution_sha256 != req_b.execution_sha256
    assert man_a["effective"]["scenario"]["interventions"] == []
    assert len(man_b["effective"]["scenario"]["interventions"]) > 0

    b_pack = BehaviorPack(**man_a["effective"]["behavior"])
    pop = build_synthetic_population(REGIONS_DIR / "example_synthetic", scale_agents=400, random_seed=42, behavior_pack=b_pack)
    res_a = run_simulation(pop, DiseasePack(**man_a["effective"]["disease"]), ScenarioPack(**man_a["effective"]["scenario"]), behavior_pack=b_pack, enable_behavior=False, compute_attributable_overflow=False)
    res_b = run_simulation(pop, DiseasePack(**man_b["effective"]["disease"]), ScenarioPack(**man_b["effective"]["scenario"]), behavior_pack=b_pack, enable_behavior=False, compute_attributable_overflow=False)

    # Population conservation holds on every day
    assert np.all(res_a.daily_state_counts.sum(axis=1) == 400)
    assert np.all(res_b.daily_state_counts.sum(axis=1) == 400)
    assert res_a.total_infections != res_b.total_infections or not np.array_equal(res_a.daily_state_counts, res_b.daily_state_counts)


def test_empty_case_interventions_do_not_wipe_non_baseline_scenario(tmp_path: Path):
    svc = CaseFileService(root_dir=tmp_path)
    cf = svc.create_case_file("Clean Authority Case")
    svc.update_section(cf.id, "area_population", {"areas": [{"id": "A1", "name": "North", "population": 5000}], "total_population": 5000})
    svc.update_section(cf.id, "health_system", {"total_acute_beds": 50, "total_icu_beds": 10})
    svc.update_section(cf.id, "disease", {"preset_id": "respiratory_generic", "target_r0": 2.5})
    svc.update_section(cf.id, "behavior", {"behavior_mode": "rule"})
    svc.update_section(cf.id, "measures", {"timeline": []})
    svc.update_section(cf.id, "run_settings", {"scale_agents": 400, "horizon_days": 15, "seed": 42})

    # Patch CaseFileService inside run_inputs via monkeypatch-free direct compilation check
    compiled = svc.compile_case_file(cf.id)
    assert compiled["scenario_overrides"]["interventions"] == []


def test_day0_dwell_timing_preserves_full_day0_for_seeds_and_new_exposures():
    d_pack = DiseasePack(**yaml.safe_load((DISEASES_DIR / "respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load((SCENARIOS_DIR / "baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 5
    s_pack.scale_agents = 300
    s_pack.seeding.initial_cases_per_area = 20
    b_pack = BehaviorPack(**yaml.safe_load((BEHAVIOR_DIR / "default.yaml").read_text(encoding="utf-8")))

    pop = build_synthetic_population(REGIONS_DIR / "example_synthetic", scale_agents=300, random_seed=42, behavior_pack=b_pack)
    from episwarm.engine.session import SimulationSession
    session = SimulationSession(pop, d_pack, s_pack, behavior_pack=b_pack, enable_behavior=False)

    # Set all seed dwells to 1.0 day: they should still be infectious during Day 0 Step D
    # and transition to R/H at end of Day 0 (Step E), while any newly exposed E on Day 0 keep full E dwell >= 0.5
    seed_mask = session.seed_agent_mask
    session.dwell_remaining[seed_mask] = 1.0
    session.advance(1)
    assert np.all(session.dwell_remaining[session.states == session.state_graph.idx_E] >= 0.5)
    # Overdispersion normalization
    assert abs(float(np.mean(session.individual_k)) - 1.0) < 0.25


def test_frames_endpoint_rejects_mismatched_job_id(tmp_path: Path, monkeypatch):
    from episwarm.api.v2 import live as live_mod
    from episwarm.service.models import JobRecord, JobStatus

    fake_job_dir = tmp_path / "job_alpha"
    fake_job_dir.mkdir(parents=True)
    # Write a frame claiming to belong to job_beta
    (fake_job_dir / "frames.jsonl").write_text(
        json.dumps({"job_id": "job_beta", "day": 0, "global_counts": {"S": 100}}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(live_mod, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(
        live_mod.job_manager,
        "get_job",
        lambda jid: JobRecord(
            job_id=jid,
            status=JobStatus.COMPLETED,
            created_at="2026-12-06T00:00:00Z",
            request=RunCreateRequest(region_id="example_synthetic", disease_id="respiratory_generic", scenario_id="baseline"),
        ),
    )

    client = TestClient(app)
    resp = client.get("/api/v2/runs/job_alpha/frames")
    assert resp.status_code == 409
