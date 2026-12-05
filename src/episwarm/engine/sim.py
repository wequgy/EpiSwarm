"""Simulation engine stepping through epidemic progression, generic resources, and rumor/compliance dynamics (Spec 5-9)."""

import time
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Literal, Optional, Tuple, Any, Set, Union
import numpy as np
import pandas as pd

from scipy.optimize import root_scalar
from episwarm.population.build import PopulationSoA
from episwarm.population.network import ContactNetwork, CalendarSchedule
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack, InterventionAction, ResourceAddAction
from episwarm.packs.behavior import BehaviorPack, DecisionQuestion, BehaviorExecutionConfig
from episwarm.behavior.policy_rules import RulePolicy
from episwarm.population.age_bands import resolve_age_bands_from_contacts, assign_age_bands
from episwarm.engine.state_graph import CompiledStateGraph
from episwarm.engine.infection import evaluate_daily_infections
from episwarm.engine.contacts import parse_contact_matrix, parse_layer_contact_matrices, analytical_beta_from_r0
from episwarm.engine.resources import RegionalResourceSystem
from episwarm.behavior.network import build_social_network
from episwarm.behavior.rumor import RumorDynamicsEngine
from episwarm.behavior.compliance import DynamicComplianceEngine
from episwarm.behavior.buckets import AgentBucket, SituationBucket, continuous_to_band
from episwarm.behavior.policy_base import DecisionPolicy
from episwarm.behavior.factory import create_decision_policy
from episwarm.behavior.hierarchical import compute_individual_probabilities
from episwarm.behavior.memory import AgentMemoryStore
from episwarm.behavior.teacher_student import CoMixEmpiricalTeacher
from episwarm.ai.gemini_decision import log_decision_to_disk, log_decisions_batch_to_disk, sample_action


@dataclass
class SimulationCheckpoint:
    """Complete serialized snapshot of simulation state allowing seamless pause & resume."""
    day: int
    states: np.ndarray
    dwell_remaining: np.ndarray
    individual_k: np.ndarray
    susceptibility_mult: np.ndarray
    severity_odds: np.ndarray
    agent_masking: np.ndarray
    agent_isolating: np.ndarray
    agent_vaccinated: np.ndarray
    agent_work_avoid: np.ndarray
    saved_compliance: np.ndarray
    pop_compliance: np.ndarray
    daily_state_counts: np.ndarray
    daily_area_infections: np.ndarray
    daily_hospital_demand: np.ndarray
    daily_icu_demand: np.ndarray
    daily_incident_symptomatic: np.ndarray
    daily_incident_hospitalized: np.ndarray
    daily_incident_icu: np.ndarray
    daily_incident_deaths: np.ndarray
    daily_mean_compliance: np.ndarray
    daily_rumor_beliefs: Dict[str, np.ndarray]
    n_seed: int
    calib_beta: float
    empirical_r0: float
    target_r0: float
    rng_state: Any
    total_overflow_deaths: int = 0
    event_logs: List[str] = field(default_factory=list)
    unserved_days: Optional[np.ndarray] = None
    prev_area_measures_desc: Optional[Dict[int, str]] = None
    prev_area_risk_bands: Optional[np.ndarray] = None
    current_rumor_beliefs: Optional[np.ndarray] = None
    current_compliance_fatigue: Optional[np.ndarray] = None
    memory_store: Optional[Any] = None
    decision_counts: Dict[str, int] = field(default_factory=dict)
    deep_agents: Optional[np.ndarray] = None
    agent_work_scale: Optional[np.ndarray] = None
    agent_community_scale: Optional[np.ndarray] = None
    seed_agent_mask: Optional[np.ndarray] = None
    symptom_onset_day: Optional[np.ndarray] = None
    ever_isolates: Optional[np.ndarray] = None


@dataclass
class SimulationResults:
    """Outcomes and time-series telemetry from a simulation run."""
    run_id: str
    scenario_name: str
    disease_name: str
    horizon_days: int
    n_agents: int
    sampling_ratio: float
    calibrated_beta: float
    target_r0: float
    empirical_r0: float

    # Time-series aggregates (days x n_states)
    daily_state_counts: np.ndarray
    state_names: List[str]

    # Daily area incident cases (days x n_areas)
    daily_area_infections: np.ndarray

    # Daily healthcare metrics
    daily_hospital_demand: np.ndarray
    daily_icu_demand: np.ndarray

    # Final summary statistics
    total_infections: int
    total_deaths: int
    attack_rate: float
    overflow_deaths: int = 0
    daily_unmet_demand: Dict[str, int] = field(default_factory=dict)

    # Rumor & Compliance telemetry (Spec 7 & 8)
    daily_mean_compliance: Optional[np.ndarray] = None
    daily_rumor_beliefs: Dict[str, np.ndarray] = field(default_factory=dict)
    deaths_attributable_to_rumor: int = 0

    # Incident daily events for surveillance & observation modeling (Phase 18)
    daily_incident_symptomatic: Optional[np.ndarray] = None
    daily_incident_hospitalized: Optional[np.ndarray] = None
    daily_incident_icu: Optional[np.ndarray] = None
    daily_incident_deaths: Optional[np.ndarray] = None

    manifest: Dict[str, Any] = field(default_factory=dict)
    assumptions: List[Dict[str, Any]] = field(default_factory=list)
    is_paused: bool = False
    current_day: int = 0
    checkpoint: Optional[SimulationCheckpoint] = None
    event_logs: List[str] = field(default_factory=list)
    daily_area_active_infections: Optional[np.ndarray] = None
    daily_area_mean_compliance: Optional[np.ndarray] = None
    daily_sampled_states: Dict[int, List[str]] = field(default_factory=dict)

    def summary_table(self) -> str:
        lines = [
            "================ Simulation Outcome Summary ================",
            f"Scenario:             {self.scenario_name}",
            f"Pathogen:             {self.disease_name}",
            f"Simulated Days:       {self.horizon_days}",
            f"Total Agents:         {self.n_agents:,} (Represents {int(self.n_agents * self.sampling_ratio):,} persons)",
            f"Target R0:            {self.target_r0:.2f} | Calibrated Beta: {self.calibrated_beta:.4f} (Empirical R0: {self.empirical_r0:.2f})",
            f"Total Infections:     {self.total_infections:,} ({self.attack_rate*100:.1f}% Attack Rate)",
            f"Cumulative Fatalities:{self.total_deaths:,} ({self.total_deaths / max(1, self.total_infections)*100:.2f}% CFR)",
            f"Overflow Deaths:      {self.overflow_deaths:,}",
            f"Peak Hospital Demand: {int(np.max(self.daily_hospital_demand)):,} beds",
            f"Peak ICU Demand:      {int(np.max(self.daily_icu_demand)):,} beds",
            "============================================================"
        ]
        return "\n".join(lines)


def calibrate_beta_expectation(
    pop: PopulationSoA,
    state_graph: CompiledStateGraph,
    layer_matrices: Dict[str, np.ndarray],
    target_r0: float,
    rng: np.random.Generator,
    sample_size: int = 1500,
    mc_trials: int = 2000,
    age_bands: Optional[List[str]] = None,
    compliance_acquisition_reduction: float = 0.30
) -> Tuple[float, float]:
    """Expectation-based calibration (deterministic, scale-invariant) per Phase 15.

    Computes expected secondary infections from a typical infectious person analytically
    from venue structure and age-structured contact matrices, solves with Brent's method,
    and validates via a 2,000 index Monte Carlo trial with common random numbers.
    """
    if target_r0 <= 0.0:
        return 0.0, 0.0

    D = state_graph.mean_infectious_days
    from episwarm.population.age_bands import get_default_age_bands
    bands = age_bands or getattr(pop, "age_bands", None) or get_default_age_bands()
    n_bands = len(bands)
    agent_age_bands = assign_age_bands(pop.age, bands)

    mean_susc = float(np.mean(1.0 - compliance_acquisition_reduction * pop.compliance))

    # Representative sample of index cases
    sample_rng = np.random.default_rng(42)
    n_idx = min(pop.n_agents, sample_size)
    index_cases = sample_rng.choice(pop.n_agents, size=n_idx, replace=False)

    layer_venues = {
        "home": pop.household_id,
        "school": pop.school_id,
        "work": np.where(pop.wfh_possible, -1, pop.workplace_id),
        "community": pop.commute_area
    }

    # Precompute venue structure per layer
    layer_cache = []
    for l_name, v_ids in layer_venues.items():
        M_l = layer_matrices.get(l_name, np.eye(n_bands) * 2.0)
        c_l = np.sum(M_l, axis=1)
        valid = (v_ids >= 0)
        if not np.any(valid):
            continue
        max_vid = int(np.max(v_ids[valid]))
        bins = (max_vid + 1) * n_bands
        combined = v_ids[valid] * n_bands + agent_age_bands[valid]
        N_vb = np.bincount(combined, minlength=bins).reshape((max_vid + 1, n_bands))
        present_vb = (N_vb > 0)

        idx_venues = v_ids[index_cases]
        idx_ages = agent_age_bands[index_cases]
        valid_idx = (idx_venues >= 0)
        if not np.any(valid_idx):
            continue

        cur_v = idx_venues[valid_idx]
        cur_b = idx_ages[valid_idx]

        W = present_vb[:, None, :] * M_l[None, :, :]
        sum_W = np.sum(W, axis=2, keepdims=True)
        safe_sum = np.maximum(1e-9, sum_W)
        norm_W = np.where(sum_W > 0, W / safe_sum, 0.0)

        w_b = norm_W[cur_v, :, cur_b]
        n_cur_b = N_vb[cur_v, cur_b][:, None]

        co_members = N_vb[cur_v, :].astype(np.float64)
        row_indices = np.arange(len(cur_v))
        co_members[row_indices, cur_b] = np.maximum(0.0, co_members[row_indices, cur_b] - 1.0)

        factor = c_l[None, :] * (w_b / np.maximum(1, n_cur_b)) * D
        layer_cache.append((co_members, factor))

    def expected_r0(b: float) -> float:
        total = 0.0
        for co_members, factor in layer_cache:
            prob_inf = (1.0 - np.exp(-b * factor)) * mean_susc
            total += np.sum(co_members * prob_inf)
        return total / n_idx

    try:
        sol = root_scalar(lambda b: expected_r0(b) - target_r0, bracket=[0.005, 2.5], method="brentq")
        best_beta = float(sol.root)
    except Exception:
        best_beta = 0.13

    # Monte Carlo validation with common random numbers (2,000 index trials)
    rng_mc = np.random.default_rng(9999)
    mc_indices = rng_mc.choice(pop.n_agents, size=mc_trials, replace=True)
    trial_secondaries = np.zeros(mc_trials, dtype=np.int32)

    for l_name, v_ids in layer_venues.items():
        M_l = layer_matrices.get(l_name, np.eye(n_bands) * 2.0)
        c_l = np.sum(M_l, axis=1)
        valid = (v_ids >= 0)
        if not np.any(valid):
            continue
        max_vid = int(np.max(v_ids[valid]))
        bins = (max_vid + 1) * n_bands
        combined = v_ids[valid] * n_bands + agent_age_bands[valid]
        N_vb = np.bincount(combined, minlength=bins).reshape((max_vid + 1, n_bands))
        present_vb = (N_vb > 0)

        idx_venues = v_ids[mc_indices]
        idx_ages = agent_age_bands[mc_indices]
        valid_idx = (idx_venues >= 0)
        if not np.any(valid_idx):
            continue

        cur_v = idx_venues[valid_idx]
        cur_b = idx_ages[valid_idx]

        W = present_vb[:, None, :] * M_l[None, :, :]
        sum_W = np.sum(W, axis=2, keepdims=True)
        safe_sum = np.maximum(1e-9, sum_W)
        norm_W = np.where(sum_W > 0, W / safe_sum, 0.0)

        w_b = norm_W[cur_v, :, cur_b]
        n_cur_b = N_vb[cur_v, cur_b][:, None]

        lam_a = best_beta * c_l[None, :] * (w_b / np.maximum(1, n_cur_b))
        prob_inf_a = (1.0 - np.exp(-lam_a * D)) * mean_susc

        co_members = N_vb[cur_v, :].astype(np.float64)
        row_indices = np.arange(len(cur_v))
        co_members[row_indices, cur_b] = np.maximum(0.0, co_members[row_indices, cur_b] - 1.0)

        draws = rng_mc.binomial(n=co_members.astype(np.int64), p=np.clip(prob_inf_a, 0.0, 1.0))
        trial_secondaries[valid_idx] += np.sum(draws, axis=1)

    measured_r0 = float(np.mean(trial_secondaries))
    return best_beta, measured_r0


def calibrate_beta_numerical(
    pop: PopulationSoA,
    state_graph: CompiledStateGraph,
    initial_beta: float,
    target_r0: float,
    layer_weights: Dict[str, float],
    rng: np.random.Generator,
    trials: int = 50
) -> Tuple[float, float]:
    """Legacy numerical calibration (retained for backward compatibility)."""
    n_b = len(getattr(pop, "age_bands", [])) or 4
    matrices = {l: np.eye(n_b, dtype=np.float64) * w * 5.0 for l, w in layer_weights.items()}
    return calibrate_beta_expectation(pop, state_graph, matrices, target_r0, rng)


def run_simulation(
    pop: PopulationSoA,
    disease_pack: DiseasePack,
    scenario_pack: ScenarioPack,
    contacts_df: Optional[pd.DataFrame] = None,
    layer_weights: Optional[Dict[str, float]] = None,
    resources_df: Optional[pd.DataFrame] = None,
    environment_df: Optional[pd.DataFrame] = None,
    areas_df: Optional[pd.DataFrame] = None,
    behavior_pack: Optional[BehaviorPack] = None,
    enable_rumor: bool = True,
    policy: Optional[DecisionPolicy] = None,
    enable_behavior: Optional[bool] = None,
    behavior_mode: Optional[str] = None,
    allow_degrade: bool = False,
    unlimited_resources: bool = False,
    compute_attributable_overflow: bool = False,
    step_callback: Optional[Any] = None,
    checkpoint: Optional[SimulationCheckpoint] = None,
    pause_at_day: Optional[int] = None,
    contact_network: Optional[ContactNetwork] = None,
    calendar_schedule: Optional[CalendarSchedule] = None,
    storage_dir: Optional[Union[str, Path]] = None,
    job_id: Optional[str] = None,
    memory_store: Optional[AgentMemoryStore] = None,
    deep_agent_count: int = 500,
) -> SimulationResults:
    """Execute complete multi-day epidemic simulation (delegating to SimulationSession)."""
    from episwarm.engine.session import SimulationSession

    session = SimulationSession(
        pop=pop,
        disease_pack=disease_pack,
        scenario_pack=scenario_pack,
        contacts_df=contacts_df,
        layer_weights=layer_weights,
        resources_df=resources_df,
        environment_df=environment_df,
        areas_df=areas_df,
        behavior_pack=behavior_pack,
        enable_rumor=enable_rumor,
        policy=policy,
        enable_behavior=enable_behavior,
        behavior_mode=behavior_mode,
        allow_degrade=allow_degrade,
        unlimited_resources=unlimited_resources,
        compute_attributable_overflow=compute_attributable_overflow,
        step_callback=step_callback,
        checkpoint=checkpoint,
        contact_network=contact_network,
        calendar_schedule=calendar_schedule,
        storage_dir=storage_dir,
        job_id=job_id,
        memory_store=memory_store,
        deep_agent_count=deep_agent_count,
    )
    return session.advance(pause_at_day=pause_at_day)


def run_paired_counterfactual_overflow(
    pop: PopulationSoA,
    disease_pack: DiseasePack,
    scenario_pack: ScenarioPack,
    contacts_df: Optional[pd.DataFrame] = None,
    layer_weights: Optional[Dict[str, float]] = None,
    resources_df: Optional[pd.DataFrame] = None,
    environment_df: Optional[pd.DataFrame] = None,
    areas_df: Optional[pd.DataFrame] = None,
    behavior_pack: Optional[BehaviorPack] = None,
    policy: Optional[DecisionPolicy] = None,
    enable_behavior: bool = True
) -> Tuple[SimulationResults, SimulationResults, int]:
    """Run paired constrained and unlimited-resource simulations to compute attributable overflow deaths (D6)."""
    constrained_res = run_simulation(
        pop, disease_pack, scenario_pack,
        contacts_df=contacts_df, layer_weights=layer_weights,
        resources_df=resources_df, environment_df=environment_df, areas_df=areas_df,
        behavior_pack=behavior_pack, policy=policy, enable_behavior=enable_behavior,
        unlimited_resources=False
    )
    unlimited_res = run_simulation(
        pop, disease_pack, scenario_pack,
        contacts_df=contacts_df, layer_weights=layer_weights,
        resources_df=resources_df, environment_df=environment_df, areas_df=areas_df,
        behavior_pack=behavior_pack, policy=policy, enable_behavior=enable_behavior,
        unlimited_resources=True
    )
    delta_deaths = max(0, constrained_res.total_deaths - unlimited_res.total_deaths)
    constrained_res.overflow_deaths = delta_deaths
    return constrained_res, unlimited_res, delta_deaths


def run_counterfactual_rumor_analysis(
    pop: PopulationSoA,
    disease_pack: DiseasePack,
    scenario_pack: ScenarioPack,
    behavior_pack: BehaviorPack,
    n_seeds: int = 5
) -> Dict[str, Any]:
    """Execute paired counterfactual evaluation comparing runs with and without misinformation (Spec 7.4).

    Returns:
        delta_deaths: array of (deaths_with_rumor - deaths_without_rumor)
        mean_delta_deaths: float
        ci_lower: float 95% CI
        ci_upper: float 95% CI
    """
    deltas = []
    base_seed = scenario_pack.random_seed

    for s_idx in range(n_seeds):
        scen_run = scenario_pack.model_copy(deep=True)
        scen_run.random_seed = base_seed + s_idx * 17

        # 1. Run with rumor active
        res_with = run_simulation(pop, disease_pack, scen_run, behavior_pack=behavior_pack, enable_rumor=True)

        # 2. Run counterfactual with rumor disabled (same seed)
        res_without = run_simulation(pop, disease_pack, scen_run, behavior_pack=behavior_pack, enable_rumor=False)

        diff = res_with.total_deaths - res_without.total_deaths
        deltas.append(diff)

    deltas_arr = np.array(deltas, dtype=np.float64)
    mean_diff = float(np.mean(deltas_arr))
    std_diff = float(np.std(deltas_arr, ddof=1)) if len(deltas) > 1 else 0.0
    se = std_diff / np.sqrt(len(deltas))

    return {
        "deltas": deltas,
        "mean_delta_deaths": mean_diff,
        "ci_lower": mean_diff - 1.96 * se,
        "ci_upper": mean_diff + 1.96 * se,
        "deaths_attributable_to_rumor": int(round(max(0.0, mean_diff)))
    }
