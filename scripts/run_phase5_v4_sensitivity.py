"""Part 8 sensitivity analysis around the frozen v4 calibrated baseline (no refitting)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr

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
OUT_PATH = Path("docs/validation/phase5_v4_sensitivity_results.json")
SEEDS = [1001, 1002, 1003, 1004, 1005]


def make_ivs(ld1_work: float = 0.704) -> list[InterventionAction]:
    return [
        InterventionAction(name="gm_work_p1", measure_type="workplace_reduction", area_id="ALL", start_day=0, end_day=29, stringency=0.034, cost_per_day=1.0),
        InterventionAction(name="gm_work_p2", measure_type="workplace_reduction", area_id="ALL", start_day=30, end_day=34, stringency=0.336, cost_per_day=1.0),
        InterventionAction(name="gm_work_p3", measure_type="workplace_reduction", area_id="ALL", start_day=35, end_day=36, stringency=0.370, cost_per_day=1.0),
        InterventionAction(name="gm_work_p4", measure_type="workplace_reduction", area_id="ALL", start_day=37, end_day=87, stringency=ld1_work, cost_per_day=1.0),
        InterventionAction(name="gm_work_p5", measure_type="workplace_reduction", area_id="ALL", start_day=88, end_day=106, stringency=max(0.0, ld1_work - 0.103), cost_per_day=1.0),
        InterventionAction(name="uk_school_closure", measure_type="school_closure", area_id="ALL", start_day=37, end_day=106, stringency=1.000, cost_per_day=1.5),
        InterventionAction(name="uk_movement_curfew", measure_type="movement_curfew", area_id="ALL", start_day=37, end_day=106, stringency=0.670, cost_per_day=1.5),
    ]


def main() -> None:
    cal = json.loads(Path("docs/validation/phase5_v4_calibration_results.json").read_text(encoding="utf-8"))
    best_r0 = float(cal["optimization"]["r0"]["estimate"])
    best_i0 = int(cal["optimization"]["i0_seeds_feb15"]["estimate"])

    pop = build_synthetic_population(LONDON_DIR, scale_agents=50000, random_seed=42)
    d_base = DiseasePack(**yaml.safe_load(Path("diseases/sars_cov_2_ancestral.yaml").read_text(encoding="utf-8")))
    s_base = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_base.horizon_days = 107
    s_base.behavior_mode = "none"

    recip_df = pd.read_csv("evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv")
    raw_df = pd.read_csv("evidence/raw/polymod/polymod_gb_contacts_by_layer.csv")
    comix_df = pd.read_csv(LONDON_DIR / "contacts.csv")

    obs_df = pd.read_csv(LONDON_DIR / "observed_cases.csv")
    w1_df = obs_df[(obs_df["date"] >= "2020-03-01") & (obs_df["date"] <= "2020-05-31")].reset_index(drop=True)
    y_obs = w1_df["deaths"].fillna(0.0).to_numpy(dtype=np.float64)
    obs_pk_day = int(np.argmax(y_obs))
    obs_pk_val = float(np.max(y_obs))
    obs_cum = float(np.sum(y_obs))

    pos = pd.read_csv(LONDON_DIR / "positives_by_borough.csv")
    w1_pos = pos[(pos["date"] >= "2020-03-01") & (pos["date"] <= "2020-05-31")].copy()
    w1_pos["day"] = (pd.to_datetime(w1_pos["date"]) - pd.to_datetime("2020-03-01")).dt.days
    obs_arrivals = {}
    for aid_raw, grp in w1_pos.groupby("area_id"):
        grp = grp.sort_values("day")
        hit = grp.loc[grp["positives"].fillna(0).cumsum() >= 10, "day"]
        clean = str(aid_raw).replace("cases_", "")
        if not hit.empty and clean != "hackney_city":
            obs_arrivals[clean] = int(hit.iloc[0])
    aids = [a for a in obs_arrivals if a in pop.area_id_to_int]
    obs_vec = [obs_arrivals[a] for a in aids]

    obs_det = ObservationConfig(
        name="v4_sens_det",
        ascertainment=AscertainmentModel(model_type="constant", base_fraction=0.15),
        hospital=HospitalObservationConfig(
            admission_delay=DelayDistribution(dist_type="gamma", mean=5.5, std=2.0, max_days=21),
            acute_los=DelayDistribution(dist_type="gamma", mean=8.0, std=3.0, max_days=45),
            icu_los=DelayDistribution(dist_type="gamma", mean=10.0, std=4.0, max_days=45),
        ),
        reporting_noise="none",
    )

    unif = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=best_i0, seeded_state="I_symp")
    unif_half = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=max(5, best_i0 // 2), seeded_state="I_symp")
    unif_dbl = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=best_i0 * 2, seeded_state="I_symp")
    single_hub = SeedingConfig(area_id="E09000033", seed_all_areas=False, initial_cases_per_area=best_i0, seeded_state="I_symp")
    multi_hub = SeedingConfig(area_seeds={"E09000033": 8, "E09000020": 5, "E09000028": 5}, seeded_state="I_symp")

    arms = [
        ("S0_Primary_v4_Baseline", recip_df, make_ivs(0.704), unif),
        ("S1_WorkProxy_Minus15pct", recip_df, make_ivs(0.554), unif),
        ("S2_WorkProxy_Plus15pct", recip_df, make_ivs(0.854), unif),
        ("S3_I0_Half_9", recip_df, make_ivs(0.704), unif_half),
        ("S4_I0_Double_36", recip_df, make_ivs(0.704), unif_dbl),
        ("S5_RawPOLYMOD_GB", raw_df, make_ivs(0.704), unif),
        ("S6_CoMixP1_Reference", comix_df, make_ivs(0.704), unif),
        ("S7_SingleHub_Westminster_ASSUMED", recip_df, make_ivs(0.704), single_hub),
        ("S8_MultiHub_Central_ASSUMED", recip_df, make_ivs(0.704), multi_hub),
    ]

    out = {}
    for label, c_df, ivs, seed_cfg in arms:
        d_cand = d_base.model_copy(deep=True)
        d_cand.transmission.r0 = best_r0
        s_cand = s_base.model_copy(deep=True)
        s_cand.interventions = ivs
        s_cand.seeding = seed_cfg

        det_curves, rhos, rts, final_s = [], [], [], []
        for seed in SEEDS:
            s_cand.random_seed = seed
            res = run_simulation(pop, d_cand, s_cand, contacts_df=c_df, enable_behavior=False, behavior_mode="none")
            scale = float(res.sampling_ratio)
            obs_f = generate_observations(res, obs_det, rng=np.random.default_rng(seed))
            det_curves.append(obs_f.reported_deaths[15:107] * scale)
            inf_full = np.sum(res.daily_area_infections, axis=1) * scale
            idx_s = res.state_names.index("S")
            final_s.append(float(res.daily_state_counts[-1, idx_s] * scale / 9002488.0 * 100.0))

            rt = np.full(len(inf_full), np.nan)
            for d in range(10, len(inf_full)):
                lag = np.sum(inf_full[d - 10 : d - 5])
                rec = np.sum(inf_full[d - 5 : d])
                if lag > 50:
                    rt[d] = rec / lag
            rts.append(float(np.nanmean(rt[40:60])))

            cum_area_w1 = np.cumsum(res.daily_area_infections[15:107] * scale, axis=0)
            sim_vec = [int(np.where(cum_area_w1[:, pop.area_id_to_int[a]] >= 10)[0][0]) if np.any(cum_area_w1[:, pop.area_id_to_int[a]] >= 10) else 92 for a in aids]
            rho, _ = spearmanr(obs_vec, sim_vec)
            rhos.append(float(rho) if not np.isnan(rho) else 0.0)

        mean_curve = np.mean(det_curves, axis=0)
        pk_day = int(np.argmax(mean_curve))
        pk_val = float(np.max(mean_curve))
        cum_d = float(np.sum(mean_curve))
        out[label] = {
            "ens_peak_day": pk_day,
            "ens_peak_val": round(pk_val, 1),
            "ens_cum_deaths": round(cum_d, 1),
            "peak_timing_err_days": abs(pk_day - obs_pk_day),
            "peak_ratio": round(pk_val / obs_pk_val, 3),
            "cum_dth_rel_err_pct": round(abs(cum_d - obs_cum) / obs_cum * 100.0, 2),
            "post_lockdown_rt_mean": round(float(np.nanmean(rts)), 3),
            "final_s_pct_mean": round(float(np.mean(final_s)), 2),
            "spatial_rho_mean": round(float(np.mean(rhos)), 4),
            "spatial_rho_sd": round(float(np.std(rhos, ddof=1)), 4),
        }

    OUT_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("WROTE:", OUT_PATH)
    for k, v in out.items():
        print(k, v)


if __name__ == "__main__":
    main()
