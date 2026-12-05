"""Execute frozen Phase 5 v4 constrained 2-parameter (R0, I0) Wave 1 calibration."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from scipy.optimize import minimize
from scipy.stats import spearmanr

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
POLYMOD_RECIP_PATH = Path("evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv")
MOBILITY_PATH = Path("evidence/raw/google_mobility_greater_london_wave1.csv")
DISEASE_PATH = Path("diseases/sars_cov_2_ancestral.yaml")
SCENARIO_PATH = Path("scenarios/baseline.yaml")
PROTOCOL_V4_PATH = Path("docs/validation/PROTOCOL_WAVE1_PHASE5_v4.md")
OUT_JSON_PATH = Path("docs/validation/phase5_v4_calibration_results.json")
OUT_PNG_PATH = Path("docs/validation/phase5_v4_obs_vs_sim.png")

OPT_SEEDS = [101, 202, 303, 404, 505]
EVAL_SEEDS = list(range(1001, 1016))  # 15 disjoint seeds


def build_v4_interventions() -> list[InterventionAction]:
    # Day 0 = 2020-02-15, Day 15 = 2020-03-01, Day 106 = 2020-05-31
    return [
        InterventionAction(name="gm_work_p1", measure_type="workplace_reduction", area_id="ALL", start_day=0, end_day=29, stringency=0.034, cost_per_day=1.0),
        InterventionAction(name="gm_work_p2", measure_type="workplace_reduction", area_id="ALL", start_day=30, end_day=34, stringency=0.336, cost_per_day=1.0),
        InterventionAction(name="gm_work_p3", measure_type="workplace_reduction", area_id="ALL", start_day=35, end_day=36, stringency=0.370, cost_per_day=1.0),
        InterventionAction(name="gm_work_p4", measure_type="workplace_reduction", area_id="ALL", start_day=37, end_day=87, stringency=0.704, cost_per_day=1.0),
        InterventionAction(name="gm_work_p5", measure_type="workplace_reduction", area_id="ALL", start_day=88, end_day=106, stringency=0.601, cost_per_day=1.0),
        InterventionAction(name="uk_school_closure", measure_type="school_closure", area_id="ALL", start_day=37, end_day=106, stringency=1.000, cost_per_day=1.5),
        InterventionAction(name="uk_movement_curfew", measure_type="movement_curfew", area_id="ALL", start_day=37, end_day=106, stringency=0.670, cost_per_day=1.5),
    ]


def main() -> None:
    v4_sha = hashlib.sha256(PROTOCOL_V4_PATH.read_bytes()).hexdigest()
    pop = build_synthetic_population(LONDON_DIR, scale_agents=50000, random_seed=42)
    d_base = DiseasePack(**yaml.safe_load(DISEASE_PATH.read_text(encoding="utf-8")))
    s_base = ScenarioPack(**yaml.safe_load(SCENARIO_PATH.read_text(encoding="utf-8")))
    contacts_df = pd.read_csv(POLYMOD_RECIP_PATH)

    obs_df = pd.read_csv(LONDON_DIR / "observed_cases.csv")
    w1_df = obs_df[(obs_df["date"] >= "2020-03-01") & (obs_df["date"] <= "2020-05-31")].reset_index(drop=True)
    y_obs_w1 = w1_df["deaths"].fillna(0.0).to_numpy(dtype=np.float64)
    obs_pk_day = int(np.argmax(y_obs_w1))
    obs_pk_val = float(np.max(y_obs_w1))
    obs_cum_dth = float(np.sum(y_obs_w1))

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
        name="v4_det_fractional",
        ascertainment=AscertainmentModel(model_type="constant", base_fraction=0.15),
        hospital=HospitalObservationConfig(
            admission_delay=DelayDistribution(dist_type="gamma", mean=5.5, std=2.0, max_days=21),
            acute_los=DelayDistribution(dist_type="gamma", mean=8.0, std=3.0, max_days=45),
            icu_los=DelayDistribution(dist_type="gamma", mean=10.0, std=4.0, max_days=45),
        ),
        reporting_noise="none",
    )
    obs_nb = obs_det.model_copy(update={"name": "v4_negbin", "reporting_noise": "negbin"})

    s_base.horizon_days = 107  # Feb 15 (Day 0) .. May 31 (Day 106)
    s_base.behavior_mode = "none"
    s_base.interventions = build_v4_interventions()

    eval_history: list[tuple[float, float, float]] = []

    def objective_fn(params: np.ndarray) -> float:
        r0_val = float(params[0])
        i0_val = int(round(np.exp(float(params[1]))))
        i0_val = max(5, min(500, i0_val))

        d_cand = d_base.model_copy(deep=True)
        d_cand.transmission.r0 = r0_val
        s_cand = s_base.model_copy(deep=True)
        s_cand.seeding = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=i0_val, seeded_state="I_symp")

        losses = []
        for seed in OPT_SEEDS:
            s_cand.random_seed = seed
            res = run_simulation(pop, d_cand, s_cand, contacts_df=contacts_df, enable_behavior=False, behavior_mode="none")
            obs = generate_observations(res, obs_det, rng=np.random.default_rng(seed))
            pred_w1 = obs.reported_deaths[15:107] * float(res.sampling_ratio)
            sc = compute_calibration_score(
                pred_admissions=np.empty(0, dtype=np.float32),
                obs_admissions=np.empty(0, dtype=np.float32),
                pred_deaths=pred_w1,
                obs_deaths=y_obs_w1,
            )
            losses.append(float(sc["total_loss"]))
        mean_loss = float(np.mean(losses))
        eval_history.append((r0_val, float(i0_val), mean_loss))
        return mean_loss

    init_x = np.array([2.80, np.log(15.0)], dtype=np.float64)
    bounds = [(2.0, 3.8), (np.log(5.0), np.log(500.0))]
    opt_res = minimize(objective_fn, init_x, method="Nelder-Mead", bounds=bounds, options={"maxiter": 45, "disp": False})

    best_r0 = float(opt_res.x[0])
    best_i0 = int(round(np.exp(float(opt_res.x[1]))))

    # Profile-weighted 95% intervals
    vals_r0 = np.array([r[0] for r in eval_history])
    vals_i0 = np.array([r[1] for r in eval_history])
    losses_arr = np.array([r[2] for r in eval_history])
    min_l = float(np.min(losses_arr))
    w = np.exp(-np.clip((losses_arr - min_l) / max(1e-6, abs(min_l) * 0.25), 0.0, 50.0))
    w /= max(1e-12, float(np.sum(w)))

    def wci(vals: np.ndarray, est: float, lo: float, hi: float) -> list[float]:
        ord_idx = np.argsort(vals)
        cdf = np.cumsum(w[ord_idx])
        return [
            round(max(lo, min(est, float(np.interp(0.025, cdf, vals[ord_idx])))), 4),
            round(min(hi, max(est, float(np.interp(0.975, cdf, vals[ord_idx])))), 4),
        ]

    # Independent 15-seed evaluation (EVAL_SEEDS = 1001..1015)
    d_best = d_base.model_copy(deep=True)
    d_best.transmission.r0 = best_r0
    s_best = s_base.model_copy(deep=True)
    s_best.seeding = SeedingConfig(area_id=None, seed_all_areas=False, initial_cases_per_area=best_i0, seeded_state="I_symp")

    per_seed = []
    det_curves, nb_curves, lat_curves, inf_curves = [], [], [], []
    for rep, seed in enumerate(EVAL_SEEDS):
        s_best.random_seed = seed
        res = run_simulation(pop, d_best, s_best, contacts_df=contacts_df, enable_behavior=False, behavior_mode="none")
        scale = float(res.sampling_ratio)
        obs_f = generate_observations(res, obs_det, rng=np.random.default_rng(seed))
        obs_n = generate_observations(res, obs_nb, rng=np.random.default_rng(seed))

        inf_full = np.sum(res.daily_area_infections, axis=1) * scale
        lat_w1 = res.daily_incident_deaths[15:107] * scale
        det_w1 = obs_f.reported_deaths[15:107] * scale
        nb_w1 = obs_n.reported_deaths[15:107] * scale
        det_curves.append(det_w1)
        nb_curves.append(nb_w1)
        lat_curves.append(lat_w1)
        inf_curves.append(inf_full[15:107])

        idx_s = res.state_names.index("S")
        final_s_pct = float(res.daily_state_counts[-1, idx_s] * scale / 9002488.0 * 100.0)

        rt = np.full(len(inf_full), np.nan)
        for d in range(10, len(inf_full)):
            lag = np.sum(inf_full[d - 10 : d - 5])
            rec = np.sum(inf_full[d - 5 : d])
            if lag > 50:
                rt[d] = rec / lag

        cum_area_w1 = np.cumsum(res.daily_area_infections[15:107] * scale, axis=0)
        sim_vec = [
            int(np.where(cum_area_w1[:, pop.area_id_to_int[a]] >= 10)[0][0])
            if np.any(cum_area_w1[:, pop.area_id_to_int[a]] >= 10)
            else 92
            for a in aids
        ]
        rho, pval = spearmanr(obs_vec, sim_vec)

        pk_day = int(np.argmax(det_w1))
        pk_val = float(np.max(det_w1))
        cum_det = float(np.sum(det_w1))
        per_seed.append({
            "rep": rep,
            "seed": seed,
            "empirical_r0": round(float(res.empirical_r0), 3),
            "calibrated_beta": round(float(res.calibrated_beta), 5),
            "cum_infections_total": int(round(res.total_infections * scale)),
            "lat_dth_peak_day_w1": int(np.argmax(lat_w1)),
            "det_dth_peak_day_w1": pk_day,
            "det_dth_peak_val_w1": round(pk_val, 1),
            "cum_lat_dth_w1": round(float(np.sum(lat_w1)), 1),
            "cum_det_dth_w1": round(cum_det, 1),
            "cum_nb_dth_w1": round(float(np.sum(nb_w1)), 1),
            "peak_timing_err_days": abs(pk_day - obs_pk_day),
            "peak_ratio": round(pk_val / obs_pk_val, 3),
            "cum_dth_rel_err_pct": round(abs(cum_det - obs_cum_dth) / obs_cum_dth * 100.0, 2),
            "early_rt_mar1_15": round(float(np.nanmean(rt[15:30])), 3),
            "post_lockdown_rt_mar26_apr15": round(float(np.nanmean(rt[40:60])), 3),
            "final_s_pct": round(final_s_pct, 2),
            "spatial_rho": round(float(rho), 4) if not np.isnan(rho) else 0.0,
            "spatial_p": round(float(pval), 6) if not np.isnan(pval) else 1.0,
        })

    ens_det = np.mean(det_curves, axis=0)
    ens_nb = np.mean(nb_curves, axis=0)
    ens_lat = np.mean(lat_curves, axis=0)
    ens_pk_day = int(np.argmax(ens_det))
    ens_pk_val = float(np.max(ens_det))
    ens_cum = float(np.sum(ens_det))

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

    # Plot Observed vs Simulated Death Curves
    days_w1 = np.arange(92)
    q05 = np.percentile(det_curves, 5, axis=0)
    q95 = np.percentile(det_curves, 95, axis=0)
    plt.figure(figsize=(10, 5))
    plt.fill_between(days_w1, q05, q95, color="#3b82f6", alpha=0.2, label="Simulated 5–95% seed band (fractional)")
    plt.plot(days_w1, ens_det, color="#1d4ed8", lw=2.2, label="Simulated Mean (Fractional Expected Deaths)")
    plt.plot(days_w1, ens_nb, color="#60a5fa", lw=1.2, ls=":", label="Simulated Mean (NegBin Noise)")
    plt.plot(days_w1, y_obs_w1, color="#111827", lw=2.0, ls="--", label="Observed London Wave 1 Deaths")
    plt.axvline(22, color="#9ca3af", ls="--", lw=1, label="Lockdown 1 (Mar 23)")
    plt.title(f"Phase 5 v4 Constrained Calibration (R0={best_r0:.3f}, I0={best_i0} on Feb 15)")
    plt.xlabel("Wave 1 Day (0 = 2020-03-01, 38 = 2020-04-08, 91 = 2020-05-31)")
    plt.ylabel("Daily Deaths (Greater London)")
    plt.legend(fontsize=8)
    plt.grid(alpha=0.25)
    plt.tight_layout()
    plt.savefig(OUT_PNG_PATH, dpi=150)
    plt.close()

    out = {
        "protocol_v4_sha256": v4_sha,
        "sampling_ratio": round(float(pop.sampling_ratio), 5),
        "optimization": {
            "converged": bool(opt_res.success),
            "status_message": str(opt_res.message),
            "iterations": int(opt_res.nit),
            "eval_count": int(len(eval_history)),
            "loss_value": round(float(opt_res.fun), 4),
            "r0": {"estimate": round(best_r0, 4), "ci95": wci(vals_r0, best_r0, 2.0, 3.8), "bounds": [2.0, 3.8]},
            "i0_seeds_feb15": {"estimate": best_i0, "ci95": wci(vals_i0, float(best_i0), 5.0, 500.0), "bounds": [5, 500], "residents_represented": round(best_i0 * float(pop.sampling_ratio), 1)},
        },
        "observed_wave1": {"peak_day": obs_pk_day, "peak_deaths": obs_pk_val, "cum_deaths": obs_cum_dth},
        "ensemble_15rep": {
            "peak_day": ens_pk_day,
            "peak_deaths_det": round(ens_pk_val, 1),
            "cum_deaths_det": round(ens_cum, 1),
            "cum_deaths_nb": round(float(np.sum(ens_nb)), 1),
            "cum_deaths_lat": round(float(np.sum(ens_lat)), 1),
            "peak_timing_err_days": abs(ens_pk_day - obs_pk_day),
            "peak_ratio": round(ens_pk_val / obs_pk_val, 3),
            "cum_dth_rel_err_pct": round(abs(ens_cum - obs_cum_dth) / obs_cum_dth * 100.0, 2),
        },
        "seed_summaries": {
            k: summarize([r[k] for r in per_seed])
            for k in ["det_dth_peak_day_w1", "det_dth_peak_val_w1", "cum_det_dth_w1", "cum_nb_dth_w1", "peak_timing_err_days", "peak_ratio", "cum_dth_rel_err_pct", "early_rt_mar1_15", "post_lockdown_rt_mar26_apr15", "final_s_pct", "spatial_rho", "cum_infections_total"]
        },
        "daily_series": {
            "obs_deaths": [round(float(x), 1) for x in y_obs_w1],
            "sim_det_deaths_mean": [round(float(x), 2) for x in ens_det],
            "sim_nb_deaths_mean": [round(float(x), 2) for x in ens_nb],
            "sim_lat_deaths_mean": [round(float(x), 2) for x in ens_lat],
            "sim_inf_mean": [round(float(x), 1) for x in np.mean(inf_curves, axis=0)],
        },
        "per_seed": per_seed,
    }
    OUT_JSON_PATH.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("WROTE:", OUT_JSON_PATH)
    print("OPT:", json.dumps(out["optimization"]))
    print("ENS:", json.dumps(out["ensemble_15rep"]))
    print("SPATIAL_RHO:", json.dumps(out["seed_summaries"]["spatial_rho"]))


if __name__ == "__main__":
    main()
