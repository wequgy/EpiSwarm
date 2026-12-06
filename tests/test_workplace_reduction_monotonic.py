"""Verify that higher workplace_reduction stringency lowers workplace contact intensity."""

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from episwarm.engine.sim import run_simulation
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import InterventionAction, ScenarioPack, SeedingConfig
from episwarm.population.build import build_synthetic_population


def test_higher_workplace_reduction_reduces_infections():
    """Higher workplace_reduction stringency (scale = 1 - stringency) lowers mean infections."""
    london_dir = Path("regions/reference_london")
    pop = build_synthetic_population(london_dir, scale_agents=10000, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/sars_cov_2_ancestral.yaml").read_text(encoding="utf-8")))
    d_pack.transmission.r0 = 2.8
    c_df = pd.read_csv("evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv")

    s_base = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_base.horizon_days = 45
    s_base.behavior_mode = "none"
    s_base.seeding = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=50, seeded_state="I_symp")

    mean_totals = []
    for work_str in [0.0, 0.704, 1.0]:
        rep_totals = []
        for seed in [42, 101, 202, 303, 404]:
            s_cand = s_base.model_copy(deep=True)
            s_cand.random_seed = seed
            s_cand.interventions = [
                InterventionAction(
                    name="work_test",
                    measure_type="workplace_reduction",
                    area_id="ALL",
                    start_day=0,
                    end_day=44,
                    stringency=work_str,
                    cost_per_day=1.0,
                )
            ]
            res = run_simulation(pop, d_pack, s_cand, contacts_df=c_df, enable_behavior=False, behavior_mode="none")
            rep_totals.append(int(res.total_infections))
        mean_totals.append(float(np.mean(rep_totals)))

    assert mean_totals[0] > mean_totals[1] > mean_totals[2], (
        f"Expected monotonic decrease with higher workplace_reduction, got {mean_totals}"
    )
