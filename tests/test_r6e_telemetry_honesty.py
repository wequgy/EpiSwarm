"""Tests for Phase R6-E: honest effective_r (insufficient_data) and hospital_status."""

from pathlib import Path
import yaml

from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population
from episwarm.service.live import LiveRun


def test_r6e_effective_r_insufficient_data_below_threshold(tmp_path):
    """_estimate_effective_r must return (None, 'insufficient_data') when recent or lagged cases < 10."""
    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=500, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 15
    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))

    lr = LiveRun(
        job_id="test_r6e",
        storage_dir=tmp_path,
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_pack=b_pack,
        behavior_mode="none",
        region_dir="regions/example_synthetic",
    )
    g = lr._exposure_window_days
    lr._daily_new_infections_history = [1] * (2 * g)
    val = lr._exposure_growth_ratio(min_cases=10)
    assert val is None
    lr._daily_new_infections_history = [100] * (2 * g - 1)
    assert lr._exposure_growth_ratio() is None

    lr._daily_new_infections_history = [10] * g + [20] * g
    val2 = lr._exposure_growth_ratio(min_cases=10)
    assert val2 == 2.0


def test_r6e_hospital_status_null_without_capacity_files(tmp_path):
    """LiveRun on reference_london (which lacks capacity.csv/hospitals.csv) must emit hospital_status=None."""
    pop = build_synthetic_population(Path("regions/reference_london"), scale_agents=500, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 3
    s_pack.seeding.area_id = None
    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))

    lr = LiveRun(
        job_id="test_r6e_london",
        storage_dir=tmp_path,
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_pack=b_pack,
        behavior_mode="none",
        region_dir="regions/reference_london",
    )
    frames = lr.step(1)
    assert len(frames) == 1
    assert frames[0].hospital_status is None
