import json
from pathlib import Path

import numpy as np

from episwarm.engine.sim import SimulationResults
from episwarm.observation.config import DelayDistribution, HospitalObservationConfig
from episwarm.service.simulation import SimulationService


def test_build_capacity_no_fabrication_when_missing(tmp_path: Path):
    svc = SimulationService()
    res = SimulationResults(
        run_id="r1",
        scenario_name="baseline",
        disease_name="respiratory_generic",
        horizon_days=5,
        n_agents=100,
        sampling_ratio=1.0,
        calibrated_beta=0.1,
        target_r0=2.5,
        empirical_r0=2.5,
        daily_state_counts=np.zeros((5, 2), dtype=np.int32),
        state_names=["S", "I"],
        daily_area_infections=np.zeros((5, 1), dtype=np.int32),
        daily_hospital_demand=np.array([10, 20, 30, 40, 50], dtype=np.int32),
        daily_icu_demand=np.array([2, 4, 6, 8, 10], dtype=np.int32),
        total_infections=50,
        total_deaths=1,
        attack_rate=0.5,
    )
    cap = svc._build_capacity(res, "job_missing", region_dir=tmp_path)
    assert cap.hospital_capacity_beds is None
    assert cap.icu_capacity_beds is None
    assert cap.capacity_status == "unavailable"
    assert cap.overflow_days_hospital is None
    assert cap.overflow_days_icu is None


def test_build_capacity_reads_real_capacity_csv(tmp_path: Path):
    (tmp_path / "capacity.csv").write_text(
        "area_id,category,nominal\nA01,acute,25\nA01,icu,5\n",
        encoding="utf-8",
    )
    svc = SimulationService()
    res = SimulationResults(
        run_id="r2",
        scenario_name="baseline",
        disease_name="respiratory_generic",
        horizon_days=5,
        n_agents=100,
        sampling_ratio=1.0,
        calibrated_beta=0.1,
        target_r0=2.5,
        empirical_r0=2.5,
        daily_state_counts=np.zeros((5, 2), dtype=np.int32),
        state_names=["S", "I"],
        daily_area_infections=np.zeros((5, 1), dtype=np.int32),
        daily_hospital_demand=np.array([10, 20, 30, 40, 50], dtype=np.int32),
        daily_icu_demand=np.array([2, 4, 6, 8, 10], dtype=np.int32),
        total_infections=50,
        total_deaths=1,
        attack_rate=0.5,
    )
    cap = svc._build_capacity(res, "job_real", region_dir=tmp_path)
    assert cap.hospital_capacity_beds == 25.0
    assert cap.icu_capacity_beds == 5.0
    assert cap.overflow_days_hospital == 3
    assert cap.overflow_days_icu == 3


def test_hospital_observation_config_accepts_expected_fields():
    cfg = HospitalObservationConfig(
        admission_delay=DelayDistribution(dist_type="gamma", mean=5.5, std=2.0, max_days=21),
        acute_los=DelayDistribution(dist_type="gamma", mean=8.0, std=3.0, max_days=45),
        icu_los=DelayDistribution(dist_type="gamma", mean=10.0, std=4.0, max_days=45),
    )
    assert cfg.admission_delay.mean == 5.5
    assert cfg.acute_los.mean == 8.0
    assert cfg.icu_los.mean == 10.0


def test_case_reference_wave1_matches_33_london_boroughs():
    data = json.loads(Path("case_files/demos/case_reference_wave1.json").read_text(encoding="utf-8"))
    area_sec = data["sections"]["area_population"]
    assert len(area_sec["areas"]) == 33
    assert area_sec["total_population"] == 9002488
    assert sum(a["population"] for a in area_sec["areas"]) == 9002488
