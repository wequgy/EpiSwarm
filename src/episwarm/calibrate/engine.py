"""Regional epidemic calibration engine against empirical hospitalizations and deaths (Phase 21).

Fits transmission R0, seed takeoff timing I0, and behavioral compliance multiplier kappa
using Nelder-Mead optimization on observed hospital admissions and deaths with 95% intervals.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pandas as pd
from scipy.optimize import minimize

from episwarm.population.build import PopulationSoA
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack, SeedingConfig
from episwarm.packs.schema import ProvenanceRecord, ProvenanceStatus
from episwarm.engine.sim import run_simulation
from episwarm.observation.config import (
    ObservationConfig, AscertainmentModel, DayOfWeekEffect,
    DelayDistribution, HospitalObservationConfig
)
from episwarm.observation.engine import generate_observations
from episwarm.calibrate.metrics import compute_calibration_score


@dataclass
class CalibratedParameter:
    """Represents a fitted parameter with estimate and confidence bounds."""
    name: str
    estimate: float
    ci_95_lower: float
    ci_95_upper: float
    prior_bounds: Tuple[float, float]
    provenance_source: str


@dataclass
class CalibrationResult:
    """Outcomes and diagnostics from regional calibration."""
    r0: CalibratedParameter
    i0_seeds: CalibratedParameter
    behavior_kappa: CalibratedParameter
    loss_value: float
    converged: bool
    iterations: int
    replicate_admissions: np.ndarray  # Shape: (replicates, days)
    replicate_deaths: np.ndarray      # Shape: (replicates, days)
    observed_admissions: np.ndarray
    observed_deaths: np.ndarray
    metadata: Dict[str, Any] = field(default_factory=dict)


def run_regional_calibration(
    pop: PopulationSoA,
    base_disease: DiseasePack,
    base_scenario: ScenarioPack,
    contacts_df: Optional[pd.DataFrame],
    observed_df: pd.DataFrame,
    region_name: str = "target_region",
    replicates_per_eval: int = 5,
    max_iter: int = 15,
    random_seed: int = 42,
    enable_behavior: bool = False,
    behavior_mode: str = "none",
    n_final_reps: int = 15,
) -> CalibrationResult:
    """Calibrate EpiSwarm model against empirical regional hospital admissions (if available) and deaths.

    Separates epidemiological calibration (behavior_mode='none', enable_behavior=False) from
    joint behavioral coupling (kappa) unless enable_behavior=True is explicitly requested.
    """
    horizon = len(observed_df)

    # Observation config matching regional surveillance
    obs_cfg = ObservationConfig(
        name="regional_surveillance_calibration",
        ascertainment=AscertainmentModel(model_type="constant", base_fraction=0.15),
        hospital=HospitalObservationConfig(
            admission_delay=DelayDistribution(dist_type="gamma", mean=5.5, std=2.0, max_days=21),
            acute_los=DelayDistribution(dist_type="gamma", mean=8.0, std=3.0, max_days=45),
            icu_los=DelayDistribution(dist_type="gamma", mean=10.0, std=4.0, max_days=45),
        )
    )

    adm_col = "admissions" if "admissions" in observed_df.columns else ("hospitalized" if "hospitalized" in observed_df.columns else None)
    if "deaths" not in observed_df.columns:
        raise ValueError(
            f"observed_df for '{region_name}' must contain 'deaths'; "
            f"found columns: {list(observed_df.columns)}"
        )
    has_admissions = adm_col is not None and bool(observed_df[adm_col].notna().any())
    y_obs_adm = observed_df[adm_col].fillna(0.0).to_numpy(dtype=np.float32) if has_admissions else np.empty(0, dtype=np.float32)
    y_obs_dth = observed_df["deaths"].fillna(0.0).to_numpy(dtype=np.float32)

    eval_history: List[Tuple[float, float, float, float]] = []

    def objective_fn(params: np.ndarray) -> float:
        from episwarm.packs.behavior import BehaviorExecutionConfig, BehaviorPack
        if enable_behavior:
            r0_val, log_i0, kappa_val = params
        else:
            r0_val, log_i0 = params
            kappa_val = 0.0
        i0_val = int(round(np.exp(log_i0)))

        # Update candidate packs
        d_cand = base_disease.model_copy(deep=True)
        d_cand.transmission.r0 = float(r0_val)

        s_cand = base_scenario.model_copy(deep=True)
        s_cand.horizon_days = horizon
        s_cand.behavior_mode = behavior_mode if enable_behavior else "none"
        s_cand.seeding = SeedingConfig(
            area_id=None,
            seed_all_areas=False,
            initial_cases_per_area=max(1, i0_val),
            seeded_state=getattr(base_scenario.seeding, "seeded_state", "I_symp"),
        )

        b_cand = BehaviorPack(
            name="calibration_eval",
            context="Calibration objective evaluation",
            execution_config=BehaviorExecutionConfig(
                compliance_acquisition_reduction=float(np.clip(kappa_val, 0.0, 0.90)),
            ),
            provenance=ProvenanceRecord(source="Calibration evaluation", status=ProvenanceStatus.ASSUMED),
        )

        rep_losses = []
        for rep in range(replicates_per_eval):
            s_cand.random_seed = random_seed + rep * 101
            sim_res = run_simulation(
                pop=pop,
                disease_pack=d_cand,
                scenario_pack=s_cand,
                contacts_df=contacts_df,
                behavior_pack=b_cand,
                enable_behavior=enable_behavior,
                behavior_mode=s_cand.behavior_mode,
            )
            obs = generate_observations(sim_res, obs_cfg, rng=np.random.default_rng(s_cand.random_seed))
            scale = float(sim_res.sampling_ratio)
            pred_adm = (obs.hospital_admissions * scale) if has_admissions else np.empty(0, dtype=np.float32)
            pred_dth = obs.reported_deaths * scale
            score = compute_calibration_score(
                pred_admissions=pred_adm,
                obs_admissions=y_obs_adm,
                pred_deaths=pred_dth,
                obs_deaths=y_obs_dth
            )
            rep_losses.append(score["total_loss"])

        mean_loss = float(np.mean(rep_losses))
        eval_history.append((float(r0_val), float(i0_val), float(kappa_val), mean_loss))
        return mean_loss

    if enable_behavior:
        init_x = np.array([2.60, 5.52, 0.75], dtype=np.float64)
        bounds = [(2.0, 3.8), (np.log(20.0), np.log(1500.0)), (0.2, 1.5)]
    else:
        init_x = np.array([2.80, 5.52], dtype=np.float64)
        bounds = [(2.0, 3.8), (np.log(20.0), np.log(1500.0))]

    opt_res = minimize(
        objective_fn,
        init_x,
        method="Nelder-Mead",
        bounds=bounds,
        options={"maxiter": max_iter, "disp": False}
    )

    best_r0 = float(opt_res.x[0])
    best_seed = int(round(np.exp(opt_res.x[1])))
    best_kappa = float(opt_res.x[2]) if enable_behavior else 0.0

    # Replicate run at best parameters
    from episwarm.packs.behavior import BehaviorExecutionConfig, BehaviorPack
    d_best = base_disease.model_copy(deep=True)
    d_best.transmission.r0 = best_r0
    s_best = base_scenario.model_copy(deep=True)
    s_best.horizon_days = horizon
    s_best.behavior_mode = behavior_mode if enable_behavior else "none"
    s_best.seeding = SeedingConfig(
        area_id=None,
        seed_all_areas=False,
        initial_cases_per_area=max(1, best_seed),
        seeded_state=getattr(base_scenario.seeding, "seeded_state", "I_symp"),
    )
    b_best = BehaviorPack(
        name="calibration_best",
        context="Calibrated behavior pack",
        execution_config=BehaviorExecutionConfig(
            compliance_acquisition_reduction=float(np.clip(best_kappa, 0.0, 0.90)),
        ),
        provenance=ProvenanceRecord(source="Calibration best fit", status=ProvenanceStatus.ASSUMED),
    )

    arr_adm = np.zeros((n_final_reps, horizon), dtype=np.float32)
    arr_dth = np.zeros((n_final_reps, horizon), dtype=np.float32)

    for rep in range(n_final_reps):
        s_best.random_seed = random_seed + rep * 777
        sim_res = run_simulation(
            pop=pop,
            disease_pack=d_best,
            scenario_pack=s_best,
            contacts_df=contacts_df,
            behavior_pack=b_best,
            enable_behavior=enable_behavior,
            behavior_mode=s_best.behavior_mode,
        )
        obs = generate_observations(sim_res, obs_cfg, rng=np.random.default_rng(s_best.random_seed))
        scale = float(sim_res.sampling_ratio)
        arr_adm[rep, :] = obs.hospital_admissions[:horizon] * scale
        arr_dth[rep, :] = obs.reported_deaths[:horizon] * scale

    # Derive posterior/profile-weighted 95% intervals from evaluated points (never hardcoded)
    def _weighted_ci(idx: int, point_est: float, b_lo: float, b_hi: float) -> Tuple[float, float]:
        if len(eval_history) < 3:
            return point_est, point_est
        vals = np.array([row[idx] for row in eval_history], dtype=np.float64)
        losses = np.array([row[3] for row in eval_history], dtype=np.float64)
        min_l = float(np.min(losses))
        scale_l = max(1e-6, abs(min_l) * 0.25)
        w = np.exp(-np.clip((losses - min_l) / scale_l, 0.0, 50.0))
        w /= max(1e-12, float(np.sum(w)))
        order = np.argsort(vals)
        v_sorted, w_sorted = vals[order], w[order]
        cdf = np.cumsum(w_sorted)
        lo_v = float(np.interp(0.025, cdf, v_sorted))
        hi_v = float(np.interp(0.975, cdf, v_sorted))
        return max(b_lo, min(point_est, lo_v)), min(b_hi, max(point_est, hi_v))

    r0_lo, r0_hi = _weighted_ci(0, best_r0, 2.0, 3.8)
    i0_lo, i0_hi = _weighted_ci(1, float(best_seed), 20.0, 1500.0)
    kap_lo, kap_hi = _weighted_ci(2, best_kappa, 0.2, 1.5) if enable_behavior else (0.0, 0.0)

    return CalibrationResult(
        r0=CalibratedParameter(
            name="r0",
            estimate=best_r0,
            ci_95_lower=r0_lo,
            ci_95_upper=r0_hi,
            prior_bounds=(2.0, 3.8),
            provenance_source=f"Calibrated against empirical Wave 1 surveillance for {region_name}"
        ),
        i0_seeds=CalibratedParameter(
            name="initial_seeds",
            estimate=float(best_seed),
            ci_95_lower=i0_lo,
            ci_95_upper=i0_hi,
            prior_bounds=(20.0, 1500.0),
            provenance_source=f"Calibrated against takeoff timing for {region_name}"
        ),
        behavior_kappa=CalibratedParameter(
            name="behavioral_coupling_kappa",
            estimate=best_kappa,
            ci_95_lower=kap_lo,
            ci_95_upper=kap_hi,
            prior_bounds=(0.2, 1.5) if enable_behavior else (0.0, 0.0),
            provenance_source=(
                f"Calibrated against observed non-pharmaceutical intervention drop for {region_name}"
                if enable_behavior
                else f"Fixed (behavior_mode={behavior_mode}, enable_behavior=False)"
            ),
        ),
        loss_value=float(opt_res.fun),
        converged=bool(opt_res.success),
        iterations=int(opt_res.nit),
        observed_admissions=y_obs_adm,
        observed_deaths=y_obs_dth,
        replicate_admissions=arr_adm,
        replicate_deaths=arr_dth,
        metadata={
            "region": region_name,
            "wave": 1,
            "enable_behavior": enable_behavior,
            "behavior_mode": behavior_mode if enable_behavior else "none",
            "has_admissions": has_admissions,
            "sampling_ratio": float(pop.sampling_ratio),
            "eval_count": len(eval_history),
        }
    )
