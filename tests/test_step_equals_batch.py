"""Reproduction test R-6 / Step-equals-Batch: 30 daily steps must match one uninterrupted batch run (Phase R5-A)."""

from pathlib import Path
import numpy as np
import yaml

from episwarm.engine.sim import run_simulation
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population


def test_r6_step_equals_batch_30_days():
    """30-day run stepped 1 day at a time must yield identical daily_state_counts to uninterrupted batch run."""
    region_dir = Path("regions/example_synthetic")
    with open("diseases/respiratory_generic.yaml", "r", encoding="utf-8") as f:
        d_pack = DiseasePack(**yaml.safe_load(f))
    with open("scenarios/targeted_containment.yaml", "r", encoding="utf-8") as f:
        s_pack_batch = ScenarioPack(**yaml.safe_load(f))
    s_pack_batch.horizon_days = 30
    s_pack_batch.random_seed = 42

    pop_batch = build_synthetic_population(region_dir=region_dir, scale_agents=1000, random_seed=42)
    batch_res = run_simulation(
        pop=pop_batch,
        disease_pack=d_pack,
        scenario_pack=s_pack_batch,
        behavior_mode="rule",
        enable_rumor=True,
    )

    with open("scenarios/targeted_containment.yaml", "r", encoding="utf-8") as f:
        s_pack_step = ScenarioPack(**yaml.safe_load(f))
    s_pack_step.horizon_days = 30
    s_pack_step.random_seed = 42

    pop_step = build_synthetic_population(region_dir=region_dir, scale_agents=1000, random_seed=42)
    cp = None
    step_res = None
    for d in range(30):
        step_res = run_simulation(
            pop=pop_step,
            disease_pack=d_pack,
            scenario_pack=s_pack_step,
            behavior_mode="rule",
            pause_at_day=d + 1,
            checkpoint=cp,
            enable_rumor=True,
        )
        cp = step_res.checkpoint

    assert step_res is not None
    assert np.array_equal(batch_res.daily_state_counts, step_res.daily_state_counts), (
        "30-day stepped run diverged from uninterrupted batch run"
    )
