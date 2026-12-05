"""Execute frozen Phase 5 v2 Greater London Wave 1 calibration and independent replicate evaluation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import spearmanr

from episwarm.calibrate.engine import run_regional_calibration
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
POLYMOD_RECIP_PATH = Path("evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv")
DISEASE_PATH = Path("diseases/sars_cov_2_ancestral.yaml")
SCENARIO_PATH = Path("scenarios/baseline.yaml")
PROTOCOL_V2_PATH = Path("docs/validation/PROTOCOL_WAVE1_PHASE5_v2.md")
OUT_JSON_PATH = Path("docs/validation/phase5_v2_calibration_results.json")


def build_oxcgrt_wave1_interventions(policy_df: pd.DataFrame, start_date: str = "2020-03-01", horizon: int = 92) -> list[InterventionAction]:
    t0 = pd.to_datetime(start_date)
    actions = []
    for idx, row in policy_df.iterrows():
        ds = (pd.to_datetime(row["date_start"]) - t0).days
        de = (pd.to_datetime(row["date_end"]) - t0).days
        if de < 0 or ds >= horizon:
            continue
        actions.append(
            InterventionAction(
                name=f"oxcgrt_{row['measure']}_{idx}",
                measure_type=str(row["measure"]),
                area_id=str(row["area_id"]),
                start_day=max(0, int(ds)),
                end_day=min(horizon - 1, int(de)),
                stringency=float(row["stringency"]),
                cost_per_day=1.0,
            )
        )
    return actions


def main() -> None:
    v2_sha = hashlib.sha256(PROTOCOL_V2_PATH.read_bytes()).hexdigest()
    pop = build_synthetic_population(LONDON_DIR, scale_agents=50000, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(DISEASE_PATH.read_text(encoding="utf-8")))
    s_base = ScenarioPack(**yaml.safe_load(SCENARIO_PATH.read_text(encoding="utf-8")))
    contacts_df = pd.read_csv(POLYMOD_RECIP_PATH)
    obs_df = pd.read_csv(LONDON_DIR / "observed_cases.csv")
    w1_df = obs_df[(obs_df["date"] >= "2020-03-01") & (obs_df["date"] <= "2020-05-31")].reset_index(drop=True)
    horizon = len(w1_df)

    policy_df = pd.read_csv(LONDON_DIR / "policy_timeline.csv")
    s_base.horizon_days = horizon
    s_base.behavior_mode = "none"
    s_base.interventions = build_oxcgrt_wave1_interventions(policy_df, "2020-03-01", horizon)

    # 1. Optimization run (Nelder-Mead, max_iter=45, 5 paired seeds per eval)
    cal = run_regional_calibration(
        pop=pop,
        base_disease=d_pack,
        base_scenario=s_base,
        contacts_df=contacts_df,
        observed_df=w1_df,
        region_name="reference_london_wave1_v2",
        replicates_per_eval=5,
        max_iter=45,
        random_seed=42,
        enable_behavior=False,
        behavior_mode="none",
        n_final_reps=15,
    )

    best_r0 = float(cal.r0.estimate)
    best_i0 = int(round(cal.i0_seeds.estimate))

    # 2. Independent replicate evaluation with full spatial + Rt + mortality telemetry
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

    obs_cfg = ObservationConfig(
        name="regional_surveillance_calibration",
        ascertainment=AscertainmentModel(model_type="constant", base_fraction=0.15),
        hospital=HospitalObservationConfig(
            admission_delay=DelayDistribution(dist_type="gamma", mean=5.5, std=2.0, max_days=21),
            acute_los=DelayDistribution(dist_type="gamma", mean=8.0, std=3.0, max_days=45),
            icu_los=DelayDistribution(dist_type="gamma", mean=10.0, std=4.0, max_days=45),
        ),
    )

    d_best = d_pack.model_copy(deep=True)
    d_best.transmission.r0 = best_r0
    s_best = s_base.model_copy(deep=True)
    s_best.seeding = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=best_i0, seeded_state="I_symp")

    y_obs_dth = w1_df["deaths"].fillna(0.0).to_numpy(dtype=np.float64)
    obs_peak_day = int(np.argmax(y_obs_dth))
    obs_peak_val = float(np.max(y_obs_dth))
    obs_cum_dth = float(np.sum(y_obs_dth))

    per_seed = []
    obs_dth_matrix = []
    for rep in range(15):
        seed = 42 + rep * 777
        s_best.random_seed = seed
        res = run_simulation(pop, d_best, s_best, contacts_df=contacts_df, enable_behavior=False, behavior_mode="none")
        obs = generate_observations(res, obs_cfg, rng=np.random.default_rng(seed))
        scale = float(res.sampling_ratio)
        inf = np.sum(res.daily_area_infections, axis=1) * scale
        obs_d = obs.reported_deaths * scale
        lat_d = res.daily_incident_deaths * scale
        idx_s = res.state_names.index("S")
        final_s_pct = float(res.daily_state_counts[-1, idx_s] * scale / 9002488.0 * 100.0)
        obs_dth_matrix.append(obs_d)

        rt = np.full(len(inf), np.nan)
        for d in range(10, len(inf)):
            lag = np.sum(inf[d - 10 : d - 5])
            rec = np.sum(inf[d - 5 : d])
            if lag > 50:
                rt[d] = rec / lag

        cum_area = np.cumsum(res.daily_area_infections * scale, axis=0)
        sim_vec = []
        for aid in aids:
            a_idx = pop.area_id_to_int[aid]
            hits = np.where(cum_area[:, a_idx] >= 10)[0]
            sim_vec.append(int(hits[0]) if len(hits) > 0 else horizon)
        rho, pval = spearmanr(obs_vec, sim_vec)

        pk_day = int(np.argmax(obs_d))
        pk_val = float(np.max(obs_d))
        cum_obs = float(np.sum(obs_d))
        per_seed.append({
            "rep": rep,
            "seed": seed,
            "disjoint_from_opt": seed != 42,
            "empirical_r0": round(float(res.empirical_r0), 3),
            "calibrated_beta": round(float(res.calibrated_beta), 5),
            "inf_peak_day": int(np.argmax(inf)),
            "inf_peak_val": round(float(np.max(inf)), 1),
            "lat_dth_peak_day": int(np.argmax(lat_d)),
            "obs_dth_peak_day": pk_day,
            "obs_dth_peak_val": round(pk_val, 1),
            "cum_lat_dth": round(float(np.sum(lat_d)), 1),
            "cum_obs_dth": round(cum_obs, 1),
            "peak_timing_err_days": abs(pk_day - obs_peak_day),
            "peak_ratio": round(pk_val / obs_peak_val, 3),
            "cum_dth_rel_err_pct": round(abs(cum_obs - obs_cum_dth) / obs_cum_dth * 100.0, 2),
            "early_rt_d10_20": round(float(np.nanmean(rt[10:22])), 3),
            "post_lockdown_rt_d25_45": round(float(np.nanmean(rt[25:45])), 3),
            "final_s_pct": round(final_s_pct, 2),
            "spatial_rho": round(float(rho), 4) if not np.isnan(rho) else 0.0,
            "spatial_p": round(float(pval), 6) if not np.isnan(pval) else 1.0,
        })

    mean_obs_curve = np.mean(obs_dth_matrix, axis=0)
    ens_pk_day = int(np.argmax(mean_obs_curve))
    ens_pk_val = float(np.max(mean_obs_curve))
    ens_cum_dth = float(np.sum(mean_obs_curve))

    def summarize(vals: list[float]) -> dict[str, float]:
        arr = np.array(vals, dtype=np.float64)
        return {
            "mean": round(float(np.mean(arr)), 3),
            "sd": round(float(np.std(arr, ddof=1)), 3),
            "ci95_lo": round(float(np.percentile(arr, 2.5)), 3),
            "ci95_hi": round(float(np.percentile(arr, 97.5)), 3),
            "min": round(float(np.min(arr)), 3),
            "max": round(float(np.max(arr)), 3),
        }

    disjoint = [r for r in per_seed if r["disjoint_from_opt"]]
    out = {
        "protocol_v2_sha256": v2_sha,
        "optimization": {
            "converged": bool(cal.converged),
            "iterations": int(cal.iterations),
            "eval_count": int(cal.metadata["eval_count"]),
            "loss_value": round(float(cal.loss_value), 4),
            "r0": {"estimate": round(best_r0, 4), "ci95": [round(cal.r0.ci_95_lower, 4), round(cal.r0.ci_95_upper, 4)], "bounds": [2.0, 3.8]},
            "i0_seeds": {"estimate": best_i0, "ci95": [round(cal.i0_seeds.ci_95_lower, 1), round(cal.i0_seeds.ci_95_upper, 1)], "bounds": [20, 1500]},
            "behavior_kappa": {"estimate": 0.0, "status": "fixed_none"},
        },
        "observed_wave1": {
            "peak_day": obs_peak_day,
            "peak_deaths": obs_peak_val,
            "cum_deaths": obs_cum_dth,
        },
        "ensemble_15rep": {
            "peak_day": ens_pk_day,
            "peak_deaths": round(ens_pk_val, 1),
            "cum_deaths": round(ens_cum_dth, 1),
            "peak_timing_err_days": abs(ens_pk_day - obs_peak_day),
            "peak_ratio": round(ens_pk_val / obs_peak_val, 3),
            "cum_dth_rel_err_pct": round(abs(ens_cum_dth - obs_cum_dth) / obs_cum_dth * 100.0, 2),
        },
        "seed_summaries_all15": {
            k: summarize([r[k] for r in per_seed])
            for k in ["obs_dth_peak_day", "obs_dth_peak_val", "cum_obs_dth", "peak_timing_err_days", "peak_ratio", "cum_dth_rel_err_pct", "early_rt_d10_20", "post_lockdown_rt_d25_45", "final_s_pct", "spatial_rho"]
        },
        "seed_summaries_disjoint14": {
            k: summarize([r[k] for r in disjoint])
            for k in ["obs_dth_peak_day", "obs_dth_peak_val", "cum_obs_dth", "peak_timing_err_days", "peak_ratio", "cum_dth_rel_err_pct", "spatial_rho"]
        },
        "per_seed": per_seed,
    }
    OUT_JSON_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("WROTE:", OUT_JSON_PATH)
    print("OPT:", json.dumps(out["optimization"]))
    print("ENS:", json.dumps(out["ensemble_15rep"]))


if __name__ == "__main__":
    main()
