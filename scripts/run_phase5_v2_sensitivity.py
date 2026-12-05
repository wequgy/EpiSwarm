"""Run Part H sensitivity and robustness suite (paired seeds, ceteris paribus)."""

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
OUT_PATH = Path("docs/validation/phase5_v2_sensitivity_results.json")


def main() -> None:
    pop = build_synthetic_population(LONDON_DIR, scale_agents=50000, random_seed=42)
    d_base = DiseasePack(**yaml.safe_load(Path("diseases/sars_cov_2_ancestral.yaml").read_text(encoding="utf-8")))
    s_base = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))

    recip_df = pd.read_csv("evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv")
    raw_df = pd.read_csv("evidence/raw/polymod/polymod_gb_contacts_by_layer.csv")
    comix_df = pd.read_csv(LONDON_DIR / "contacts.csv")

    obs_df = pd.read_csv(LONDON_DIR / "observed_cases.csv")
    w1_df = obs_df[(obs_df["date"] >= "2020-03-01") & (obs_df["date"] <= "2020-05-31")].reset_index(drop=True)
    horizon = len(w1_df)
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

    oxcgrt_std = [
        InterventionAction(name="oxcgrt_work", measure_type="workplace_reduction", area_id="ALL", start_day=15, end_day=91, stringency=0.33, cost_per_day=1.0),
        InterventionAction(name="oxcgrt_school", measure_type="school_closure", area_id="ALL", start_day=22, end_day=91, stringency=1.00, cost_per_day=1.5),
        InterventionAction(name="oxcgrt_curfew", measure_type="movement_curfew", area_id="ALL", start_day=22, end_day=91, stringency=0.67, cost_per_day=1.5),
    ]
    oxcgrt_shift7 = [
        InterventionAction(name="oxcgrt_work", measure_type="workplace_reduction", area_id="ALL", start_day=22, end_day=91, stringency=0.33, cost_per_day=1.0),
        InterventionAction(name="oxcgrt_school", measure_type="school_closure", area_id="ALL", start_day=29, end_day=91, stringency=1.00, cost_per_day=1.5),
        InterventionAction(name="oxcgrt_curfew", measure_type="movement_curfew", area_id="ALL", start_day=29, end_day=91, stringency=0.67, cost_per_day=1.5),
    ]
    oxcgrt_c2_2 = [
        InterventionAction(name="oxcgrt_work_1", measure_type="workplace_reduction", area_id="ALL", start_day=15, end_day=21, stringency=0.33, cost_per_day=1.0),
        InterventionAction(name="oxcgrt_work_2", measure_type="workplace_reduction", area_id="ALL", start_day=22, end_day=91, stringency=0.67, cost_per_day=1.0),
        InterventionAction(name="oxcgrt_school", measure_type="school_closure", area_id="ALL", start_day=22, end_day=91, stringency=1.00, cost_per_day=1.5),
        InterventionAction(name="oxcgrt_curfew", measure_type="movement_curfew", area_id="ALL", start_day=22, end_day=91, stringency=0.67, cost_per_day=1.5),
    ]

    seeding_unif_39 = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=39, seeded_state="I_symp")
    seeding_unif_100 = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=100, seeded_state="I_symp")
    seeding_hub_39 = SeedingConfig(area_seeds={"E09000033": 16, "E09000020": 12, "E09000028": 11}, seeded_state="I_symp")

    obs_negbin = ObservationConfig(
        name="regional_surveillance_calibration",
        ascertainment=AscertainmentModel(model_type="constant", base_fraction=0.15),
        hospital=HospitalObservationConfig(
            admission_delay=DelayDistribution(dist_type="gamma", mean=5.5, std=2.0, max_days=21),
            acute_los=DelayDistribution(dist_type="gamma", mean=8.0, std=3.0, max_days=45),
            icu_los=DelayDistribution(dist_type="gamma", mean=10.0, std=4.0, max_days=45),
        ),
        reporting_noise="negbin",
    )
    obs_none = obs_negbin.model_copy(update={"reporting_noise": "none"})

    cases = [
        ("H1_Calibrated_RecipPOLYMOD", recip_df, 2.0, seeding_unif_39, oxcgrt_std, obs_negbin),
        ("H2_RawPOLYMOD_GB", raw_df, 2.0, seeding_unif_39, oxcgrt_std, obs_negbin),
        ("H3_CoMixP1_LockdownRef", comix_df, 2.0, seeding_unif_39, oxcgrt_std, obs_negbin),
        ("H4_InitSeeds_100", recip_df, 2.0, seeding_unif_100, oxcgrt_std, obs_negbin),
        ("H5_EarlierIntro_7dShift", recip_df, 2.0, seeding_unif_39, oxcgrt_shift7, obs_negbin),
        ("H6_MultiHub_Central_ASSUMED", recip_df, 2.0, seeding_hub_39, oxcgrt_std, obs_negbin),
        ("H7_AncestralR0_WorkC2_067", recip_df, 2.8434, seeding_unif_39, oxcgrt_c2_2, obs_negbin),
        ("H8_ObsNoise_None", recip_df, 2.0, seeding_unif_39, oxcgrt_std, obs_none),
    ]

    results = {}
    for label, c_df, r0_val, seed_cfg, ivs, o_cfg in cases:
        d_cand = d_base.model_copy(deep=True)
        d_cand.transmission.r0 = r0_val
        s_cand = s_base.model_copy(deep=True)
        s_cand.horizon_days = horizon
        s_cand.behavior_mode = "none"
        s_cand.seeding = seed_cfg
        s_cand.interventions = ivs

        obs_curves, rhos, rts, final_s = [], [], [], []
        for rep in range(5):
            seed = 42 + rep * 777
            s_cand.random_seed = seed
            res = run_simulation(pop, d_cand, s_cand, contacts_df=c_df, enable_behavior=False, behavior_mode="none")
            obs = generate_observations(res, o_cfg, rng=np.random.default_rng(seed))
            scale = float(res.sampling_ratio)
            obs_curves.append(obs.reported_deaths * scale)
            inf = np.sum(res.daily_area_infections, axis=1) * scale
            idx_s = res.state_names.index("S")
            final_s.append(float(res.daily_state_counts[-1, idx_s] * scale / 9002488.0 * 100.0))

            rt = np.full(len(inf), np.nan)
            for d in range(10, len(inf)):
                lag = np.sum(inf[d - 10 : d - 5])
                rec = np.sum(inf[d - 5 : d])
                if lag > 50:
                    rt[d] = rec / lag
            rts.append(float(np.nanmean(rt[25:45])))

            cum_area = np.cumsum(res.daily_area_infections * scale, axis=0)
            sim_vec = [int(np.where(cum_area[:, pop.area_id_to_int[a]] >= 10)[0][0]) if np.any(cum_area[:, pop.area_id_to_int[a]] >= 10) else horizon for a in aids]
            rho, _ = spearmanr(obs_vec, sim_vec)
            rhos.append(float(rho) if not np.isnan(rho) else 0.0)

        mean_curve = np.mean(obs_curves, axis=0)
        pk_day = int(np.argmax(mean_curve))
        pk_val = float(np.max(mean_curve))
        cum_d = float(np.sum(mean_curve))
        results[label] = {
            "ens_peak_day": pk_day,
            "ens_peak_val": round(pk_val, 1),
            "ens_cum_deaths": round(cum_d, 1),
            "peak_timing_err": abs(pk_day - obs_pk_day),
            "peak_ratio": round(pk_val / obs_pk_val, 3),
            "cum_dth_rel_err_pct": round(abs(cum_d - obs_cum) / obs_cum * 100.0, 2),
            "post_lockdown_rt_mean": round(float(np.nanmean(rts)), 3),
            "final_s_pct_mean": round(float(np.mean(final_s)), 2),
            "spatial_rho_mean": round(float(np.mean(rhos)), 4),
            "spatial_rho_sd": round(float(np.std(rhos, ddof=1)), 4),
        }

    OUT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print("WROTE:", OUT_PATH)
    for k, v in results.items():
        print(k, v)


if __name__ == "__main__":
    main()
