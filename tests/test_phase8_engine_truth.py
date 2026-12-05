"""Phase 8 Tier 1 Engine Truth Tests: conservation, paired-seed determinism, R0 monotonicity."""

from pathlib import Path
import numpy as np
import yaml

from episwarm.engine.session import SimulationSession
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population


def test_tier1_conservation_and_determinism():
    """Total agents across all compartments must equal pop.n_agents every day, and same seed must be bitwise identical."""
    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=2000, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 20
    s_pack.random_seed = 42

    res1 = SimulationSession(pop=pop, disease_pack=d_pack, scenario_pack=s_pack, behavior_mode="none").advance(20)
    res2 = SimulationSession(pop=pop, disease_pack=d_pack, scenario_pack=s_pack, behavior_mode="none").advance(20)

    assert np.all(res1.daily_state_counts.sum(axis=1) == pop.n_agents)
    assert np.array_equal(res1.daily_state_counts, res2.daily_state_counts)


def test_tier1_r0_monotonicity():
    """Higher R0 must produce higher final attack rate under Common Random Numbers."""
    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=2000, random_seed=42)
    d_low = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    d_high = d_low.model_copy(deep=True)
    d_low.transmission.r0 = 1.2
    d_high.transmission.r0 = 3.2

    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 30
    s_pack.random_seed = 42

    ar_low = SimulationSession(pop=pop, disease_pack=d_low, scenario_pack=s_pack, behavior_mode="none").advance(30).attack_rate
    ar_high = SimulationSession(pop=pop, disease_pack=d_high, scenario_pack=s_pack, behavior_mode="none").advance(30).attack_rate
    assert ar_high > ar_low
