"""Controlled parameter-identifiability grid (NO optimization) for Phase 5 readiness."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from episwarm.calibrate.metrics import compute_calibration_score
from episwarm.engine.sim import run_simulation
from episwarm.observation.config import (
    AscertainmentModel,
    DelayDistribution,
    HospitalObservationConfig,
    ObservationConfig,
)
from episwarm.observation.engine import generate_observations
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import InterventionAction, ScenarioPack, SeedingConfig
from episwarm.population.build import build_synthetic_population

LONDON_DIR = Path("regions/reference_london")
OUT_PATH = Path("docs/validation/phase5_identifiability_grid.json")


def eval_point(pop, d_base, s_base, c_df, obs_cfg, y_obs_w1, t_warmup: str, r0: float, i0: int, work_str: float) -> dict:
    t0 = pd.to_datetime(t_warmup)
    mar1 = pd.to_datetime("2020-03-01")
    may31 = pd.to_datetime("2020-05-31")
    offset = int((mar1 - t0).days)
    horizon = int((may31 - t0).days) + 1

    d_cand = d_base.model_copy(deep=True)
    d_cand.transmission.r0 = r0

    s_cand = s_base.model_copy(deep=True)
    s_cand.horizon_days = horizon
    s_cand.behavior_mode = "none"
    s_cand.seeding = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=i0, seeded_state="I_symp")
    s_cand.interventions = [
        InterventionAction(name="w_rec", measure_type="workplace_reduction", area_id="ALL", start_day=offset + 15, end_day=offset + 21, stringency=0.33, cost_per_day=1.0),
        InterventionAction(name="w_ld", measure_type="workplace_reduction", area_id="ALL", start_day=offset + 22, end_day=horizon - 1, stringency=work_str, cost_per_day=1.0),
        InterventionAction(name="sc_ld", measure_type="school_closure", area_id="ALL", start_day=offset + 22, end_day=horizon - 1, stringency=1.00, cost_per_day=1.5),
        InterventionAction(name="mc_ld", measure_type="movement_curfew", area_id="ALL", start_day=offset + 22, end_day=horizon - 1, stringency=0.70, cost_per_day=1.5),
    ]

    losses, pk_days, pk_vals, cum_dths = [], [], [], []
    for seed in [42, 819]:
        s_cand.random_seed = seed
        res = run_simulation(pop, d_cand, s_cand, contacts_df=c_df, enable_behavior=False, behavior_mode="none")
        obs = generate_observations(res, obs_cfg, rng=np.random.default_rng(seed))
        pred_w1 = obs.reported_deaths[offset : offset + 92] * float(res.sampling_ratio)
        sc = compute_calibration_score(
            pred_admissions=np.empty(0, dtype=np.float32),
            obs_admissions=np.empty(0, dtype=np.float32),
            pred_deaths=pred_w1,
            obs_deaths=y_obs_w1,
        )
        losses.append(float(sc["total_loss"]))
        pk_days.append(int(np.argmax(pred_w1)))
        pk_vals.append(float(np.max(pred_w1)))
        cum_dths.append(float(np.sum(pred_w1)))

    return {
        "t_warmup": t_warmup,
        "r0": r0,
        "i0": i0,
        "work_str": work_str,
        "loss_mean": round(float(np.mean(losses)), 4),
        "peak_day_mean": round(float(np.mean(pk_days)), 1),
        "peak_val_mean": round(float(np.mean(pk_vals)), 1),
        "cum_deaths_mean": round(float(np.mean(cum_dths)), 1),
    }


def main() -> None:
    pop = build_synthetic_population(LONDON_DIR, scale_agents=50000, random_seed=42)
    d_base = DiseasePack(**yaml.safe_load(Path("diseases/sars_cov_2_ancestral.yaml").read_text(encoding="utf-8")))
    s_base = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    c_df = pd.read_csv("evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv")

    obs_df = pd.read_csv(LONDON_DIR / "observed_cases.csv")
    w1_df = obs_df[(obs_df["date"] >= "2020-03-01") & (obs_df["date"] <= "2020-05-31")].reset_index(drop=True)
    y_obs_w1 = w1_df["deaths"].fillna(0.0).to_numpy(dtype=np.float32)

    obs_cfg = ObservationConfig(
        name="identifiability_det",
        ascertainment=AscertainmentModel(model_type="constant", base_fraction=0.15),
        hospital=HospitalObservationConfig(
            admission_delay=DelayDistribution(dist_type="gamma", mean=5.5, std=2.0, max_days=21),
            acute_los=DelayDistribution(dist_type="gamma", mean=8.0, std=3.0, max_days=45),
            icu_los=DelayDistribution(dist_type="gamma", mean=10.0, std=4.0, max_days=45),
        ),
        reporting_noise="none",
    )

    grid_r0_work = []
    for r0 in [2.4, 2.8, 3.2]:
        for work_str in [0.33, 0.55, 0.70]:
            grid_r0_work.append(eval_point(pop, d_base, s_base, c_df, obs_cfg, y_obs_w1, "2020-02-15", r0, 10, work_str))

    grid_t0_i0 = []
    for t_w, i0 in [("2020-02-03", 2), ("2020-02-15", 5), ("2020-02-15", 15), ("2020-02-22", 25), ("2020-03-01", 39)]:
        grid_t0_i0.append(eval_point(pop, d_base, s_base, c_df, obs_cfg, y_obs_w1, t_w, 2.8, i0, 0.70))

    out = {"grid_r0_vs_workplace": grid_r0_work, "grid_twarmup_vs_i0": grid_t0_i0}
    OUT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("WROTE:", OUT_PATH)
    for row in grid_r0_work:
        print("R0_WORK:", row)
    for row in grid_t0_i0:
        print("T0_I0:", row)


if __name__ == "__main__":
    main()
