from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from episwarm.engine.resources import RegionalResourceSystem
from episwarm.engine.session import SimulationSession
from episwarm.engine.sim import run_simulation
from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack, SeedingConfig
from episwarm.population.build import build_synthetic_population
from episwarm.service.live import LiveRun

LONDON_DIR = Path("regions/reference_london")
SYNTH_DIR = Path("regions/example_synthetic")


def _load_ancestral_disease() -> DiseasePack:
    return DiseasePack(**yaml.safe_load(Path("diseases/sars_cov_2_ancestral.yaml").read_text(encoding="utf-8")))


def _load_baseline_scenario(horizon: int = 30, seed: int = 42, area_id: str | None = None, cases: int = 25) -> ScenarioPack:
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = horizon
    s_pack.random_seed = seed
    s_pack.behavior_mode = "none"
    s_pack.seeding = SeedingConfig(area_id=area_id, seed_all_areas=False, initial_cases_per_area=cases, seeded_state="I_symp")
    return s_pack


def test_phase3_invalid_area_id_raises_no_silent_fallback():
    pop = build_synthetic_population(LONDON_DIR, scale_agents=1000, random_seed=42)
    d_pack = _load_ancestral_disease()
    s_pack = _load_baseline_scenario(horizon=5, area_id="INVALID_BOROUGH", cases=10)
    with pytest.raises(ValueError, match="Unknown seeding area_id"):
        run_simulation(pop, d_pack, s_pack, enable_behavior=False)

    s_pack_map = _load_baseline_scenario(horizon=5, area_id=None, cases=10)
    s_pack_map.seeding.area_seeds = {"INVALID_BOROUGH": 5}
    with pytest.raises(ValueError, match="Unknown seeding area_id"):
        run_simulation(pop, d_pack, s_pack_map, enable_behavior=False)


def test_phase3_all_33_london_borough_ids_seed_cleanly():
    pop = build_synthetic_population(LONDON_DIR, scale_agents=3300, random_seed=42)
    assert len(pop.area_id_to_int) == 33
    d_pack = _load_ancestral_disease()
    # Verify spot-checked boroughs including City of London (E09000001), Hammersmith (E09000013), Camden (E09000007)
    for aid in ("E09000001", "E09000007", "E09000013", "E09000033"):
        s_pack = _load_baseline_scenario(horizon=2, area_id=aid, cases=5)
        res = run_simulation(pop, d_pack, s_pack, enable_behavior=False)
        assert res.horizon_days == 2
        assert np.sum(res.daily_state_counts[0]) == pop.n_agents


def test_phase3_spatial_seeding_produces_distinct_propagation():
    pop = build_synthetic_population(LONDON_DIR, scale_agents=5000, random_seed=42)
    d_pack = _load_ancestral_disease()

    res_camden = run_simulation(pop, d_pack, _load_baseline_scenario(horizon=20, seed=42, area_id="E09000007", cases=20), enable_behavior=False)
    res_bromley = run_simulation(pop, d_pack, _load_baseline_scenario(horizon=20, seed=42, area_id="E09000006", cases=20), enable_behavior=False)

    idx_camden = pop.area_id_to_int["E09000007"]
    idx_bromley = pop.area_id_to_int["E09000006"]
    assert res_camden.daily_area_active_infections[0, idx_camden] == 20
    assert res_camden.daily_area_active_infections[0, idx_bromley] == 0
    assert res_bromley.daily_area_active_infections[0, idx_bromley] == 20
    assert res_bromley.daily_area_active_infections[0, idx_camden] == 0
    # Propagation diverges across boroughs
    assert not np.array_equal(res_camden.daily_area_infections, res_bromley.daily_area_infections)


def test_phase3_zero_r0_generates_zero_secondary_infections():
    pop = build_synthetic_population(SYNTH_DIR, scale_agents=1000, random_seed=7)
    d_pack = _load_ancestral_disease()
    d_pack.transmission.r0 = 0.0
    s_pack = _load_baseline_scenario(horizon=15, seed=7, area_id="A01", cases=10)
    res = run_simulation(pop, d_pack, s_pack, enable_behavior=False)
    # With r0=0.0, S count never drops below initial S (pop.n_agents - 10)
    idx_s = res.state_names.index("S")
    assert int(res.daily_state_counts[-1, idx_s]) == pop.n_agents - 10


def test_phase3_ancestral_baseline_transmission_and_invariants():
    pop = build_synthetic_population(LONDON_DIR, scale_agents=5000, random_seed=101)
    d_pack = _load_ancestral_disease()
    s_pack = _load_baseline_scenario(horizon=40, seed=101, area_id="E09000033", cases=30)

    res1 = run_simulation(pop, d_pack, s_pack, enable_behavior=False)
    res2 = run_simulation(pop, d_pack, s_pack, enable_behavior=False)

    # Bitwise seed reproducibility
    assert np.array_equal(res1.daily_state_counts, res2.daily_state_counts)
    assert res1.total_infections == res2.total_infections
    assert res1.total_deaths == res2.total_deaths
    assert res1.target_r0 == 2.8
    assert res1.calibrated_beta > 0.0
    assert res1.total_infections > 30  # Sustained transmission beyond initial 30 seeds

    # Population conservation & non-negativity
    assert np.all(res1.daily_state_counts >= 0)
    assert np.all(res1.daily_area_infections >= 0)
    assert np.all(res1.daily_hospital_demand >= 0)
    assert np.all(res1.daily_icu_demand >= 0)
    row_sums = np.sum(res1.daily_state_counts, axis=1)
    assert np.all(row_sums == pop.n_agents)

    # Absorbing states R and D monotonically non-decreasing
    idx_r = res1.state_names.index("R")
    idx_d = res1.state_names.index("D")
    assert np.all(np.diff(res1.daily_state_counts[:, idx_r]) >= 0)
    assert np.all(np.diff(res1.daily_state_counts[:, idx_d]) >= 0)


def test_phase3_age_severity_gradient():
    from episwarm.engine.state_graph import CompiledStateGraph
    d_pack = _load_ancestral_disease()
    bands = ["0-4", "5-17", "18-64", "65+"]
    sg = CompiledStateGraph(d_pack, bands)
    idx_symp = sg.name_to_idx["I_symp"]
    idx_h = sg.name_to_idx["H"]
    rng = np.random.default_rng(123)
    n_trials = 2000
    rates = {}
    for band in bands:
        next_s, _ = sg.resolve_next_state(
            current_state_idx=idx_symp,
            agent_age_bands=np.full(n_trials, band, dtype=object),
            comorbidity_multipliers=np.ones(n_trials, dtype=np.float32),
            rng=rng,
        )
        rates[band] = float(np.mean(next_s == idx_h))
    assert rates["65+"] > rates["18-64"] > rates["5-17"]


def test_phase3_synthetic_constrained_capacity_overflow_and_unmet_demand():
    pop = build_synthetic_population(SYNTH_DIR, scale_agents=1000, random_seed=42)
    d_pack = _load_ancestral_disease()
    d_pack.transmission.r0 = 3.2
    # Elevate unserved mortality sensitivity in this synthetic fixture to verify attributable overflow deaths
    d_pack.unserved_outcome.theta_0 = 2.5
    d_pack.unserved_outcome.theta_delay = 0.5
    s_pack = _load_baseline_scenario(horizon=45, seed=42, area_id="A01", cases=40)

    # 1. Synthetic constrained capacity fixture: only 2 acute beds and 1 ICU bed across A01/A02
    constrained_df = pd.DataFrame([
        {"area_id": "A01", "resource_id": "res_bed", "nominal": 1.0, "effective_low": 1.0, "effective_high": 1.0, "upper_cap_of_extra": 0.0, "restock_rate": 0.0},
        {"area_id": "A01", "resource_id": "res_support", "nominal": 1.0, "effective_low": 1.0, "effective_high": 1.0, "upper_cap_of_extra": 0.0, "restock_rate": 0.0},
        {"area_id": "A02", "resource_id": "res_bed", "nominal": 1.0, "effective_low": 1.0, "effective_high": 1.0, "upper_cap_of_extra": 0.0, "restock_rate": 0.0},
        {"area_id": "A02", "resource_id": "res_support", "nominal": 0.0, "effective_low": 0.0, "effective_high": 0.0, "upper_cap_of_extra": 0.0, "restock_rate": 0.0},
    ])
    res_constrained = run_simulation(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        resources_df=constrained_df,
        enable_behavior=False,
        compute_attributable_overflow=True,
    )
    assert res_constrained.daily_unmet_demand, "Constrained synthetic fixture should record daily_unmet_demand"
    assert sum(int(np.sum(v)) for v in res_constrained.daily_unmet_demand.values()) > 0
    assert res_constrained.overflow_deaths > 0, "Constrained capacity with elevated unserved risk must yield positive overflow_deaths"

    # 2. Sufficient capacity fixture (scaled by sampling_ratio=110 -> 50000 nominal ~= 454 simulated beds)
    sufficient_df = pd.DataFrame([
        {"area_id": "A01", "resource_id": "res_bed", "nominal": 50000.0, "effective_low": 50000.0, "effective_high": 50000.0, "upper_cap_of_extra": 0.0, "restock_rate": 0.0},
        {"area_id": "A01", "resource_id": "res_support", "nominal": 50000.0, "effective_low": 50000.0, "effective_high": 50000.0, "upper_cap_of_extra": 0.0, "restock_rate": 0.0},
        {"area_id": "A02", "resource_id": "res_bed", "nominal": 50000.0, "effective_low": 50000.0, "effective_high": 50000.0, "upper_cap_of_extra": 0.0, "restock_rate": 0.0},
        {"area_id": "A02", "resource_id": "res_support", "nominal": 50000.0, "effective_low": 50000.0, "effective_high": 50000.0, "upper_cap_of_extra": 0.0, "restock_rate": 0.0},
    ])
    res_sufficient = run_simulation(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        resources_df=sufficient_df,
        enable_behavior=False,
        compute_attributable_overflow=True,
    )
    assert sum(int(np.sum(v)) for v in res_sufficient.daily_unmet_demand.values()) == 0
    assert res_sufficient.overflow_deaths == 0
    assert res_constrained.overflow_deaths > res_sufficient.overflow_deaths
