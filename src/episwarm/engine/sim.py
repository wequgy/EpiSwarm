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
    deep_agent_count: int = 20,
) -> SimulationResults:
    """Execute complete multi-day epidemic simulation with generic resources, vulnerability factors, and rumor dynamics."""
    t_sim_start = time.perf_counter()
    decision_backend_time_sec = 0.0
    rng = np.random.default_rng(scenario_pack.random_seed)
    # Derive age bands dynamically without hardcoding
    age_bands = resolve_age_bands_from_contacts(contacts_df)
    agent_age_bands_int = assign_age_bands(pop.age, age_bands)
    state_graph = CompiledStateGraph(disease_pack, age_bands)

    # Resolve execution constants & provenance
    exec_cfg = getattr(behavior_pack, "execution_config", None) or BehaviorExecutionConfig()

    # Resolve behavior mode: explicit arguments take precedence over scenario defaults
    if behavior_mode is not None:
        effective_mode = behavior_mode
        effective_enable_behavior = (effective_mode != "none")
    elif enable_behavior is not None:
        effective_enable_behavior = bool(enable_behavior)
        if not effective_enable_behavior:
            effective_mode = "none"
        else:
            scen_mode = getattr(scenario_pack, "behavior_mode", None)
            effective_mode = scen_mode if (scen_mode and scen_mode != "none") else "rule"
    else:
        scen_mode = getattr(scenario_pack, "behavior_mode", None)
        if scen_mode:
            effective_mode = scen_mode
        else:
            effective_mode = "none" if scenario_pack.name == "baseline" else "rule"
        effective_enable_behavior = (effective_mode != "none")

    if layer_weights is None:
        layer_weights = {"home": 0.35, "school": 0.25, "work": 0.25, "community": 0.15}

    layer_matrices = parse_layer_contact_matrices(contacts_df, age_bands, layer_weights)
    target_r0 = disease_pack.transmission.r0 or 2.5
    calib_beta, empirical_r0 = calibrate_beta_expectation(
        pop, state_graph, layer_matrices, target_r0, rng,
        age_bands=age_bands,
        compliance_acquisition_reduction=exec_cfg.compliance_acquisition_reduction
    )

    # 2. Disease-specific vulnerability factors (Spec 5.1)
    susceptibility_mult = np.ones(pop.n_agents, dtype=np.float32)
    severity_odds = np.ones(pop.n_agents, dtype=np.float32)

    for f_idx, vf in enumerate(disease_pack.vulnerability_factors):
        bit = 1 << f_idx
        has_bit = (pop.risk_factor_bits & bit) > 0
        if np.any(has_bit):
            susceptibility_mult[has_bit] *= float(vf.effects.susceptibility)
            severity_odds[has_bit] *= float(vf.effects.severity_odds)

    # Age-specific susceptibility (Spec 5.2 / Phase 22)
    if hasattr(disease_pack.transmission, "age_susceptibility") and disease_pack.transmission.age_susceptibility:
        for b_idx, b_label in enumerate(age_bands):
            mult = float(disease_pack.transmission.age_susceptibility.get(b_label, 1.0))
            susceptibility_mult[agent_age_bands_int == b_idx] *= mult

    # 3. Environment & Sanitation modifiers (Spec 5.2)
    n_areas = len(pop.int_to_area_id)
    area_crowding = np.ones(n_areas, dtype=np.float32)

    if environment_df is not None and not environment_df.empty and disease_pack.environment_modifiers:
        env_mods = disease_pack.environment_modifiers
        home_crowd_mod = env_mods.get("household_transmission", {}).get("persons_per_room", 0.0)
        if home_crowd_mod != 0.0 and "persons_per_room" in environment_df.columns:
            for _, r in environment_df.iterrows():
                aid_s = str(r.get("area_id", ""))
                if aid_s in pop.area_id_to_int:
                    aid_idx = pop.area_id_to_int[aid_s]
                    ppr = float(r.get("persons_per_room", 1.5))
                    area_crowding[aid_idx] = float(np.clip(1.0 + home_crowd_mod * (ppr - 1.5), 0.5, 3.0))

    # 4. Regional Healthcare Resource System (Spec 6.1, 6.2, 6.3, 6.4)
    if areas_df is None:
        areas_df = pd.DataFrame([{"area_id": aid} for aid in pop.area_id_to_int.keys()])

    resource_system = RegionalResourceSystem(
        resources_df=resources_df,
        areas_df=areas_df,
        area_id_to_int=pop.area_id_to_int,
        unserved_config=disease_pack.unserved_outcome,
        external_inflow_fraction=exec_cfg.external_inflow_fraction
    )

    for res_add in scenario_pack.resource_adds:
        if res_add.start_day == 0:
            resource_system.apply_resource_addition(res_add)

    # 5. Social Network, Rumor Dynamics, and Compliance Engines (Spec 7 & 8)
    horizon = scenario_pack.horizon_days
    needs_social_network = bool(behavior_pack and getattr(behavior_pack, "rumor_topics", None) and enable_rumor)
    social_network = build_social_network(pop, rng=rng) if needs_social_network else None

    rumor_engine: Optional[RumorDynamicsEngine] = None
    compliance_engine: Optional[DynamicComplianceEngine] = None
    daily_mean_compliance = np.zeros(horizon, dtype=np.float32)
    daily_rumor_beliefs: Dict[str, np.ndarray] = {}

    # Snapshot base compliance for isolated runs
    saved_compliance = np.copy(pop.compliance)

    if behavior_pack and behavior_pack.rumor_topics and enable_rumor:
        rumor_engine = RumorDynamicsEngine(pop, behavior_pack.rumor_topics, social_network)
        compliance_engine = DynamicComplianceEngine(pop, behavior_pack.compliance_weights, social_network)
        for t in behavior_pack.rumor_topics:
            daily_rumor_beliefs[t.id] = np.zeros(horizon, dtype=np.float32)

    # Initialize Behavior Decision Policy & Buckets (Spec 10 & Phase 16)
    active_policy = policy
    policy_backend = "none"
    if effective_enable_behavior:
        if active_policy is None:
            active_policy, policy_backend = create_decision_policy(
                preferred_mode=effective_mode,
                allow_degrade=allow_degrade,
            )
        else:
            policy_backend = active_policy.__class__.__name__.lower().replace("policy", "")

    # Initialize episodic memory store for individual agent decision-making (Stage T-C)
    if memory_store is None:
        if checkpoint and getattr(checkpoint, "memory_store", None) is not None:
            memory_store = checkpoint.memory_store
        else:
            memory_store = AgentMemoryStore(pop.n_agents)

    deep_agents = np.arange(min(deep_agent_count, pop.n_agents), dtype=np.int32)
    student_teacher = CoMixEmpiricalTeacher() if effective_mode == "student" else None

    decision_source_counts: Dict[str, int] = {
        "decision_model": 0,
        "cache_hit": 0,
        "student": 0,
        "rule": 0,
        "degraded": 0,
    }
    if checkpoint and getattr(checkpoint, "decision_counts", None):
        decision_source_counts.update(checkpoint.decision_counts)

    decision_questions = (behavior_pack.questions if behavior_pack and behavior_pack.questions else [
        DecisionQuestion(id="wear_mask", type="noul", options=["yes", "no"], plain_instructions="Decide whether to wear a mask in public venues."),
        DecisionQuestion(id="isolate_symptomatic", type="noul", options=["yes", "no"], plain_instructions="Decide whether to isolate at home when symptomatic."),
        DecisionQuestion(id="workplace_attendance", type="choice", options=["usual", "reduced", "avoid"], plain_instructions="Decide whether to attend workplace as usual, reduced, or avoid."),
        DecisionQuestion(id="accept_vaccine", type="noul", options=["yes", "no"], plain_instructions="Decide whether to accept vaccination if offered.")
    ])

    occ_classes = np.full(pop.n_agents, "service", dtype=object)
    occ_classes[pop.occupation_class == 0] = "none"
    occ_classes[pop.occupation_class == 2] = "manufacturing"

    trust_vals = getattr(pop, "trust_authority", getattr(pop, "trust", None))
    if trust_vals is None:
        trust_vals = np.full(pop.n_agents, 0.5, dtype=np.float32)

    agent_age_bands_int = assign_age_bands(pop.age, age_bands)
    agent_age_bands_arr = np.array(age_bands, dtype=object)[agent_age_bands_int]
    agent_age_bands = agent_age_bands_arr

    agent_buckets = [
        AgentBucket(
            age_band=agent_age_bands_arr[i],
            occupation_class=occ_classes[i],
            has_comorbidity=bool(pop.risk_factor_bits[i] > 0),
            trust_band=continuous_to_band(trust_vals[i]),
            risk_tolerance_band=continuous_to_band(pop.risk_tolerance[i])
        )
        for i in range(pop.n_agents)
    ]

    agent_masking = np.zeros(pop.n_agents, dtype=bool)
    agent_isolating = np.zeros(pop.n_agents, dtype=bool)
    agent_work_avoid = np.zeros(pop.n_agents, dtype=bool)
    agent_vaccinated = np.zeros(pop.n_agents, dtype=bool)
    prev_area_measures_desc = {aid: "none" for aid in range(n_areas)}
    prev_area_risk_bands = np.full(n_areas, "low", dtype=object)

    n_states = state_graph.n_states
    is_paused = False
    checkpoint_obj: Optional[SimulationCheckpoint] = None
    unserved_days = np.zeros(pop.n_agents, dtype=np.int16)

    if checkpoint is None:
        start_day = 0
        states = np.full(pop.n_agents, state_graph.idx_S, dtype=np.int16)
        dwell_remaining = np.zeros(pop.n_agents, dtype=np.float32)

        k_param = disease_pack.transmission.overdispersion_k
        individual_k = rng.gamma(shape=k_param, scale=1.0, size=pop.n_agents).astype(np.float32)
        individual_k /= max(1e-6, np.mean(individual_k))

        # 7. Seeding (Role-based without hardcoded state strings)
        seeding = scenario_pack.seeding
        seeded_name = getattr(seeding, "seeded_state", None)
        if seeded_name and seeded_name in state_graph.name_to_idx:
            seeded_state_idx = state_graph.name_to_idx[seeded_name]
        elif state_graph.idx_symp >= 0:
            seeded_state_idx = state_graph.idx_symp
        else:
            inf_ids = np.where(state_graph.is_infectious)[0]
            seeded_state_idx = int(inf_ids[0]) if len(inf_ids) > 0 else 1

        area_seeds = getattr(seeding, "area_seeds", None)
        if area_seeds:
            seed_chosen_list = []
            for aid_str, count in area_seeds.items():
                if aid_str in pop.area_id_to_int and count > 0:
                    aid_int = pop.area_id_to_int[aid_str]
                    el = np.where(pop.area_id == aid_int)[0]
                    if len(el) > 0:
                        chosen_el = rng.choice(el, size=min(len(el), count), replace=False)
                        seed_chosen_list.extend(chosen_el)
            seed_chosen = np.array(seed_chosen_list, dtype=np.int32) if seed_chosen_list else np.empty(0, dtype=np.int32)
        elif seeding.area_id and seeding.area_id in pop.area_id_to_int:
            target_aid_int = pop.area_id_to_int[seeding.area_id]
            eligible = np.where(pop.area_id == target_aid_int)[0]
            n_seed = min(len(eligible), seeding.initial_cases_per_area)
            seed_chosen = rng.choice(eligible, size=n_seed, replace=False)
        else:
            eligible = np.arange(pop.n_agents)
            n_seed = min(len(eligible), seeding.initial_cases_per_area)
            seed_chosen = rng.choice(eligible, size=n_seed, replace=False)

        if len(seed_chosen) > 0:
            states[seed_chosen] = seeded_state_idx
            dwell_remaining[seed_chosen] = state_graph.sample_state_dwell_time(
                seeded_state_idx, len(seed_chosen), rng
            )

        seed_mode = getattr(seeding, "seed_infectiousness", "mean")
        if seed_mode == "mean" and len(seed_chosen) > 0:
            individual_k[seed_chosen] = 1.0

        daily_state_counts = np.zeros((horizon, n_states), dtype=np.int32)
        daily_area_infections = np.zeros((horizon, n_areas), dtype=np.int32)
        daily_hospital_demand = np.zeros(horizon, dtype=np.int32)
        daily_icu_demand = np.zeros(horizon, dtype=np.int32)
        daily_incident_symptomatic = np.zeros(horizon, dtype=np.int32)
        daily_incident_hospitalized = np.zeros(horizon, dtype=np.int32)
        daily_incident_icu = np.zeros(horizon, dtype=np.int32)
        daily_incident_deaths = np.zeros(horizon, dtype=np.int32)
        total_overflow_deaths = 0
        n_seed = len(seed_chosen)
        event_logs = [f"Day 0: Initialized outbreak simulation (R0: {target_r0:.2f}, Seeds: {n_seed})."]
    else:
        start_day = checkpoint.day + 1
        states = np.copy(checkpoint.states)
        dwell_remaining = np.copy(checkpoint.dwell_remaining)
        individual_k = np.copy(checkpoint.individual_k)
        susceptibility_mult = np.copy(checkpoint.susceptibility_mult)
        severity_odds = np.copy(checkpoint.severity_odds)
        agent_masking = np.copy(checkpoint.agent_masking)
        agent_isolating = np.copy(checkpoint.agent_isolating)
        agent_work_avoid = np.copy(checkpoint.agent_work_avoid)
        agent_vaccinated = np.copy(checkpoint.agent_vaccinated)
        pop.compliance = np.copy(checkpoint.pop_compliance)
        saved_compliance = np.copy(checkpoint.saved_compliance)
        n_seed = checkpoint.n_seed
        calib_beta = checkpoint.calib_beta
        empirical_r0 = checkpoint.empirical_r0
        target_r0 = checkpoint.target_r0
        total_overflow_deaths = checkpoint.total_overflow_deaths
        event_logs = list(checkpoint.event_logs)
        event_logs.append(f"Day {start_day}: Resumed simulation from Day {checkpoint.day} checkpoint.")
        rng.bit_generator.state = checkpoint.rng_state

        daily_state_counts = np.zeros((horizon, n_states), dtype=np.int32)
        daily_area_infections = np.zeros((horizon, n_areas), dtype=np.int32)
        daily_hospital_demand = np.zeros(horizon, dtype=np.int32)
        daily_icu_demand = np.zeros(horizon, dtype=np.int32)
        daily_incident_symptomatic = np.zeros(horizon, dtype=np.int32)
        daily_incident_hospitalized = np.zeros(horizon, dtype=np.int32)
        daily_incident_icu = np.zeros(horizon, dtype=np.int32)
        daily_incident_deaths = np.zeros(horizon, dtype=np.int32)

        prev_len = min(horizon, checkpoint.daily_state_counts.shape[0])
        daily_state_counts[:prev_len] = checkpoint.daily_state_counts[:prev_len]
        daily_area_infections[:prev_len] = checkpoint.daily_area_infections[:prev_len]
        daily_hospital_demand[:prev_len] = checkpoint.daily_hospital_demand[:prev_len]
        daily_icu_demand[:prev_len] = checkpoint.daily_icu_demand[:prev_len]
        daily_incident_symptomatic[:prev_len] = checkpoint.daily_incident_symptomatic[:prev_len]
        daily_incident_hospitalized[:prev_len] = checkpoint.daily_incident_hospitalized[:prev_len]
        daily_incident_icu[:prev_len] = checkpoint.daily_incident_icu[:prev_len]
        daily_incident_deaths[:prev_len] = checkpoint.daily_incident_deaths[:prev_len]
        daily_mean_compliance[:prev_len] = checkpoint.daily_mean_compliance[:prev_len]
        for t_id, cp_arr in checkpoint.daily_rumor_beliefs.items():
            if t_id in daily_rumor_beliefs:
                daily_rumor_beliefs[t_id][:min(horizon, len(cp_arr))] = cp_arr[:min(horizon, len(cp_arr))]

        if getattr(checkpoint, "unserved_days", None) is not None:
            unserved_days = np.copy(checkpoint.unserved_days)
        if getattr(checkpoint, "prev_area_measures_desc", None) is not None:
            prev_area_measures_desc = dict(checkpoint.prev_area_measures_desc)
        if getattr(checkpoint, "prev_area_risk_bands", None) is not None:
            prev_area_risk_bands = np.copy(checkpoint.prev_area_risk_bands)
        if rumor_engine and getattr(checkpoint, "current_rumor_beliefs", None) is not None:
            rumor_engine.beliefs = np.copy(checkpoint.current_rumor_beliefs)
        if compliance_engine and getattr(checkpoint, "current_compliance_fatigue", None) is not None:
            compliance_engine.fatigue = np.copy(checkpoint.current_compliance_fatigue)

    # 8. Day-by-day stepping loop
    sim_horizon = horizon
    for day in range(start_day, horizon):
        # A. Resolve active interventions, corrections, and resource additions per area (Spec 4.1 & Phase 16)
        layer_scalings = {
            "home": np.ones(n_areas, dtype=np.float32),
            "school": np.ones(n_areas, dtype=np.float32),
            "work": np.ones(n_areas, dtype=np.float32),
            "community": np.ones(n_areas, dtype=np.float32)
        }
        # Day-of-week layer adjustment (Phase 22 / F9): weekend closures & home shifts
        dow = day % 7
        if getattr(scenario_pack, 'enable_day_of_week', False) and dow in (5, 6):
            layer_scalings["school"] *= 0.0
            layer_scalings["work"] *= 0.25
            layer_scalings["home"] *= 1.20
            layer_scalings["community"] *= 1.15
        active_corrections: Dict[str, float] = {}
        area_enforcements = np.zeros(n_areas, dtype=np.float32)
        area_active_measures: Dict[int, List[str]] = {aid: [] for aid in range(n_areas)}
        vaccine_available_areas: Set[int] = set()

        for iv in scenario_pack.interventions:
            if iv.start_day <= day <= iv.end_day:
                scale_val = max(0.0, 1.0 - iv.stringency)
                target_aids = list(range(n_areas)) if iv.area_id == "ALL" else ([pop.area_id_to_int[iv.area_id]] if iv.area_id in pop.area_id_to_int else [])

                for aid in target_aids:
                    area_active_measures[aid].append(iv.measure_type)
                    if iv.measure_type == "school_closure":
                        layer_scalings["school"][aid] = min(layer_scalings["school"][aid], scale_val)
                    elif iv.measure_type in ("workplace_reduction", "workplace_closure"):
                        layer_scalings["work"][aid] = min(layer_scalings["work"][aid], scale_val)
                    elif iv.measure_type in ("curfew", "market_closure", "stay_at_home", "movement_curfew"):
                        layer_scalings["community"][aid] = min(layer_scalings["community"][aid], scale_val)
                    elif iv.measure_type in ("lockdown", "statutory_lockdown"):
                        layer_scalings["community"][aid] = min(layer_scalings["community"][aid], scale_val)
                        layer_scalings["work"][aid] = min(layer_scalings["work"][aid], max(scale_val, 0.25))
                        layer_scalings["school"][aid] = min(layer_scalings["school"][aid], 0.0)
                    elif iv.measure_type == "vaccination":
                        vaccine_available_areas.add(aid)

                if iv.measure_type == "correction_campaign":
                    eff = float(iv.parameters.get("efficacy", 0.40) * iv.stringency)
                    tid = iv.parameters.get("topic_id", "all")
                    if tid == "all" and behavior_pack:
                        for top in behavior_pack.rumor_topics:
                            active_corrections[top.id] = max(active_corrections.get(top.id, 0.0), eff)
                    else:
                        active_corrections[tid] = max(active_corrections.get(tid, 0.0), eff)

                if iv.area_id == "ALL":
                    area_enforcements.fill(max(float(np.max(area_enforcements)), iv.stringency))
                else:
                    aid_int = pop.area_id_to_int.get(iv.area_id, -1)
                    if aid_int >= 0:
                        area_enforcements[aid_int] = max(area_enforcements[aid_int], iv.stringency)

        for res_add in scenario_pack.resource_adds:
            if res_add.start_day == day and day > 0:
                resource_system.apply_resource_addition(res_add)

        # B. Step Rumor and Dynamic Compliance Engines (Spec 7 & 8)
        daily_mean_compliance[day] = float(np.mean(pop.compliance))
        mask_red = np.zeros(pop.n_agents, dtype=np.float32)
        iso_red = np.zeros(pop.n_agents, dtype=np.float32)
        vax_red = np.zeros(pop.n_agents, dtype=np.float32)

        if rumor_engine and compliance_engine:
            rumor_tele = rumor_engine.step_day(day, active_corrections, rng)
            for tid, stat in rumor_tele.items():
                if tid in daily_rumor_beliefs:
                    daily_rumor_beliefs[tid][day] = stat["mean_belief"]

            recent_infections = daily_area_infections[max(0, day - 7):day + 1].sum(axis=0) if day > 0 else np.zeros(n_areas)
            area_pops = np.bincount(pop.area_id, minlength=n_areas)
            area_rates = recent_infections / np.maximum(1, area_pops)

            pop.compliance = compliance_engine.step_day(
                area_enforcements, area_rates.astype(np.float32), rumor_engine.beliefs
            )
            daily_mean_compliance[day] = float(np.mean(pop.compliance))

            m_r, i_r = rumor_engine.compute_behavior_distortions()
            mask_red = m_r
            iso_red = i_r
        else:
            recent_infections = daily_area_infections[max(0, day - 7):day + 1].sum(axis=0) if day > 0 else np.zeros(n_areas)
            area_pops = np.bincount(pop.area_id, minlength=n_areas)
            area_rates = recent_infections / np.maximum(1, area_pops)

        area_risk_bands = np.full(n_areas, "low", dtype=object)
        for aid in range(n_areas):
            rate = area_rates[aid]
            if rate > exec_cfg.area_risk_critical_threshold:
                area_risk_bands[aid] = "critical"
            elif rate > exec_cfg.area_risk_high_threshold:
                area_risk_bands[aid] = "high"
            elif rate > exec_cfg.area_risk_medium_threshold:
                area_risk_bands[aid] = "medium"
            else:
                area_risk_bands[aid] = "low"

        # Step Behavioral Decision Policy on Triggers (Spec 10 & Phase 17)
        if effective_enable_behavior and active_policy is not None:
            symp_idx = state_graph.idx_symp
            symptomatic_mask = (states == symp_idx) if symp_idx >= 0 else np.zeros(pop.n_agents, dtype=bool)
            symptomatic_households = set(pop.household_id[symptomatic_mask]) if np.any(symptomatic_mask) else set()

            area_measure_changed = np.array([
                ",".join(sorted(area_active_measures[aid])) != prev_area_measures_desc[aid]
                for aid in range(n_areas)
            ])
            area_risk_changed = (area_risk_bands != prev_area_risk_bands)

            agent_area_triggered = area_measure_changed[pop.area_id] | area_risk_changed[pop.area_id]
            agent_hh_triggered = np.isin(pop.household_id, list(symptomatic_households)) if symptomatic_households else np.zeros(pop.n_agents, dtype=bool)

            triggered_agents = (day == 0) | agent_area_triggered | symptomatic_mask | agent_hh_triggered
            if np.any(triggered_agents):
                trig_indices = np.where(triggered_agents)[0]

                # 1. Record episodic events in agent memory store
                record_all_memory = (effective_mode in ("decision_model", "full_agent") or pop.n_agents <= 5000)
                for idx in trig_indices:
                    ag_id = int(pop.agent_id[idx])
                    is_symp = (symp_idx >= 0 and states[idx] == symp_idx)
                    in_sick_hh = (pop.household_id[idx] in symptomatic_households)
                    if is_symp:
                        memory_store.record_event(ag_id, day, "symptom_onset", {"state": "symptomatic"})
                    if in_sick_hh:
                        memory_store.record_event(ag_id, day, "sick_household", {"household_id": int(pop.household_id[idx])})
                    if record_all_memory and area_measure_changed[pop.area_id[idx]]:
                        memory_store.record_event(ag_id, day, "measure_experienced", {"measures": area_active_measures.get(pop.area_id[idx], [])})

                # 2. For L4 Full Agent: Periodic Narrative Reflection for configured deep agents
                if effective_mode == "full_agent" and day % 7 == 0:
                    for idx in deep_agents:
                        ag_id = int(pop.agent_id[idx])
                        mem_obj = memory_store.get_or_create(ag_id)
                        ref_text = f"Day {day}: [GENERATED NARRATIVE] Household safe={pop.household_id[idx] not in symptomatic_households}. Health={states[idx]}."
                        mem_obj.latest_reflection = ref_text
                        memory_store.record_event(ag_id, day, "reflection", {"text": ref_text})

                # 3. Individual Decision Evaluation across Fidelity Ladder (L1 through L4)
                if effective_mode in ("decision_model", "full_agent"):
                    # L3 / L4: Gemini Decision 1 / Individual Model Decisions
                    agent_contexts = []
                    for idx in trig_indices:
                        ag_id = int(pop.agent_id[idx])
                        persona = memory_store.get_agent_persona_summary(pop, idx)
                        mem_obj = memory_store.get_or_create(ag_id)
                        mem_summary = mem_obj.build_summary()
                        trig_desc = "symptomatic" if (symp_idx >= 0 and states[idx] == symp_idx) else (
                            "household_sick" if (pop.household_id[idx] in symptomatic_households) else "environment_change"
                        )
                        agent_contexts.append({
                            "agent_id": ag_id,
                            "agent_idx": idx,
                            "persona": persona,
                            "memory": mem_summary,
                            "trigger": trig_desc,
                        })

                    shared_sit = (
                        f"Day {day}: Active measures across region: {area_active_measures}. "
                        f"ICU occupancy: {daily_icu_demand[max(0, day-1)]} beds."
                    )

                    if hasattr(active_policy, "decide_individual_batch"):
                        t0_dec = time.perf_counter()
                        batch_decisions = active_policy.decide_individual_batch(
                            day=day,
                            questions=decision_questions,
                            agent_contexts=agent_contexts,
                            shared_situation=shared_sit,
                            job_id=job_id,
                            storage_dir=storage_dir,
                            rng=rng,
                        )
                        decision_backend_time_sec += (time.perf_counter() - t0_dec)
                        for ctx in agent_contexts:
                            idx = ctx["agent_idx"]
                            ag_id = ctx["agent_id"]
                            dec_map = batch_decisions.get(ag_id, {})
                            for q_id, act in dec_map.items():
                                if q_id == "wear_mask":
                                    agent_masking[idx] = (act == "yes")
                                elif q_id == "isolate_symptomatic":
                                    agent_isolating[idx] = (act == "yes") if (symp_idx >= 0 and states[idx] == symp_idx) else False
                                elif q_id == "workplace_attendance":
                                    agent_work_avoid[idx] = (act in ("avoid", "reduced"))
                                elif q_id == "accept_vaccine":
                                    agent_vaccinated[idx] = (act == "yes")
                                decision_source_counts["decision_model"] += 1
                                memory_store.record_event(ag_id, day, "decision_taken", {"question": q_id, "action": act})

                elif effective_mode == "student":
                    # L2: Fitted CoMix Empirical Regression Model
                    t0_dec = time.perf_counter()
                    student_records: List[Dict[str, Any]] = []
                    for idx in trig_indices:
                        ag_id = int(pop.agent_id[idx])
                        age = int(pop.age[idx])
                        stringency = float(area_enforcements[pop.area_id[idx]])
                        fatigue = float(day) / float(max(1, horizon)) * 0.5
                        p_mask, _ = student_teacher.get_macro_prior("wear_mask", age, stringency, fatigue)
                        p_iso, _ = student_teacher.get_macro_prior("isolate_symptomatic", age, stringency, fatigue)
                        p_work, _ = student_teacher.get_macro_prior("workplace_attendance", age, stringency, fatigue)

                        agent_masking[idx] = bool(rng.random() < p_mask)
                        agent_isolating[idx] = bool(rng.random() < p_iso) if (symp_idx >= 0 and states[idx] == symp_idx) else False
                        agent_work_avoid[idx] = bool(rng.random() < p_work)
                        decision_source_counts["student"] += 3

                        if storage_dir:
                            student_records.append({
                                "agent_id": ag_id,
                                "day": day,
                                "trigger": "empirical_student",
                                "decisions": {
                                    "wear_mask": bool(agent_masking[idx]),
                                    "isolate_symptomatic": bool(agent_isolating[idx]),
                                    "workplace_attendance": bool(agent_work_avoid[idx]),
                                },
                                "backend": "student_comix_zenodo_4677018",
                            })
                    if storage_dir and student_records:
                        log_decisions_batch_to_disk(storage_dir, day, student_records)
                    decision_backend_time_sec += (time.perf_counter() - t0_dec)

                elif effective_mode == "rule":
                    # L1: Deterministic Rule Policy (vectorized for speed)
                    t0_dec = time.perf_counter()
                    enforces = np.array([area_enforcements[aid] for aid in pop.area_id[trig_indices]], dtype=np.float32)
                    trusts = pop.trust[trig_indices]
                    risks = pop.risk_tolerance[trig_indices]
                    symps = (states[trig_indices] == symp_idx) if symp_idx >= 0 else np.zeros(len(trig_indices), dtype=bool)

                    mask_arr = (trusts * enforces > 0.35) | (risks < 0.35)
                    iso_arr = symps & ((trusts > 0.35) | (risks < 0.65))
                    work_arr = (enforces > 0.5) & (trusts > 0.4) | symps

                    agent_masking[trig_indices] = mask_arr
                    agent_isolating[trig_indices] = iso_arr
                    agent_work_avoid[trig_indices] = work_arr
                    decision_source_counts["rule"] += len(trig_indices) * 3

                    if storage_dir:
                        log_sample_idx = trig_indices[:2000] if len(trig_indices) > 2000 else trig_indices
                        rule_records = [
                            {
                                "agent_id": int(pop.agent_id[idx]),
                                "day": day,
                                "trigger": "rule_heuristic",
                                "decisions": {
                                    "wear_mask": bool(agent_masking[idx]),
                                    "isolate_symptomatic": bool(agent_isolating[idx]),
                                    "workplace_attendance": bool(agent_work_avoid[idx]),
                                },
                                "backend": "rule_vectorized",
                            }
                            for idx in log_sample_idx
                        ]
                        log_decisions_batch_to_disk(storage_dir, day, rule_records)
                    decision_backend_time_sec += (time.perf_counter() - t0_dec)

            for aid in range(n_areas):
                prev_area_measures_desc[aid] = ",".join(sorted(area_active_measures[aid]))
            prev_area_risk_bands = np.copy(area_risk_bands)

        # C. Healthcare allocation & unserved outcomes (Spec 6.2 & 6.3)
        care_mask = state_graph.needs_care[states]
        agent_adverse_probs: Optional[np.ndarray] = None

        if np.any(care_mask):
            care_indices = np.where(care_mask)[0]
            n_care = len(care_indices)

            patient_needs = [state_graph.state_needs[states[idx]] for idx in care_indices]
            p_served_ref = np.array([state_graph.get_served_adverse_prob(states[idx]) for idx in care_indices], dtype=np.float32)

            if unlimited_resources:
                service_levels = np.ones(n_care, dtype=np.float32)
                adverse_probs = p_served_ref
            else:
                service_levels, adverse_probs, unmet_counts = resource_system.route_and_allocate(
                    patient_areas=pop.area_id[care_indices],
                    resource_needs=patient_needs,
                    self_care=pop.self_care[care_indices],
                    support=pop.support[care_indices],
                    alt_care=pop.alt_care_access[care_indices],
                    unserved_days=unserved_days[care_indices],
                    severity_levels=state_graph.severity_level[states[care_indices]],
                    p_served_adverse=p_served_ref
                )

            unserved_now = (service_levels == 0.0)
            unserved_days[care_indices[unserved_now]] += 1
            unserved_days[care_indices[~unserved_now]] = 0

            agent_adverse_probs = np.full(pop.n_agents, getattr(disease_pack, 'default_adverse_probability', 0.05), dtype=np.float32)
            agent_adverse_probs[care_indices] = adverse_probs

        # D. Dwell time countdown and state transitions
        non_absorbing = ~state_graph.is_absorbing[states] & (states != state_graph.idx_S)
        dwell_remaining[non_absorbing] -= 1.0
        expired_mask = non_absorbing & (dwell_remaining <= 0.0)

        if np.any(expired_mask):
            expired_indices = np.where(expired_mask)[0]
            expired_states = states[expired_indices].copy()
            for s_idx in np.unique(expired_states):
                group_mask = expired_indices[expired_states == s_idx]
                adv_override = agent_adverse_probs[group_mask] if agent_adverse_probs is not None else None

                next_st, new_dwell = state_graph.resolve_next_state(
                    s_idx,
                    agent_age_bands[group_mask],
                    pop.comorbidity_multiplier[group_mask],
                    rng,
                    vulnerability_odds=severity_odds[group_mask],
                    adverse_prob_override=adv_override
                )
                states[group_mask] = next_st
                dwell_remaining[group_mask] = new_dwell

                if state_graph.idx_symp >= 0:
                    daily_incident_symptomatic[day] += int(np.sum(next_st == state_graph.idx_symp))
                daily_incident_hospitalized[day] += int(np.sum(state_graph.needs_bed[next_st] == 1))
                daily_incident_icu[day] += int(np.sum(state_graph.needs_bed[next_st] == 3))
                if state_graph.idx_D >= 0:
                    daily_incident_deaths[day] += int(np.sum(next_st == state_graph.idx_D))

        # E. Evaluate new infections (S -> E) with behavior actions
        effective_isolating = agent_isolating.copy()
        cal_mults = calendar_schedule.get_layer_multipliers(day) if calendar_schedule is not None else None
        newly_infected = evaluate_daily_infections(
            pop, state_graph, states, calib_beta,
            layer_matrices, layer_scalings, individual_k, rng,
            susceptibility_multipliers=susceptibility_mult,
            area_crowding_multipliers=area_crowding,
            agent_age_bands=agent_age_bands_int,
            agent_masking=agent_masking if effective_enable_behavior else None,
            agent_vaccinated=agent_vaccinated if effective_enable_behavior else None,
            agent_isolating=effective_isolating if effective_enable_behavior else None,
            mask_inward_efficacy=disease_pack.transmission.mask_inward_efficacy,
            mask_outward_efficacy=disease_pack.transmission.mask_outward_efficacy,
            vaccine_efficacy_acquisition=disease_pack.transmission.vaccine_efficacy_acquisition,
            compliance_acquisition_reduction=exec_cfg.compliance_acquisition_reduction,
            age_band_labels=age_bands,
            contact_network=contact_network,
            calendar_multipliers=cal_mults
        )

        if np.any(newly_infected):
            n_new = int(np.sum(newly_infected))
            states[newly_infected] = state_graph.idx_E
            dwell_remaining[newly_infected] = state_graph.sample_state_dwell_time(
                state_graph.idx_E, n_new, rng
            )

            inf_areas = pop.area_id[newly_infected]
            counts_by_aid = np.bincount(inf_areas, minlength=n_areas)
            daily_area_infections[day, :] = counts_by_aid[:n_areas]

        # F. Record daily telemetry
        daily_state_counts[day, :] = np.bincount(states, minlength=n_states)[:n_states]
        daily_hospital_demand[day] = int(np.sum(state_graph.needs_bed[states] == 1))
        daily_icu_demand[day] = int(np.sum(state_graph.needs_bed[states] == 3))

        if step_callback is not None:
            symp_idx = state_graph.idx_symp
            symp_c = int(np.sum(states == symp_idx)) if symp_idx >= 0 else int(np.sum(state_graph.is_infectious[states]))
            step_callback(day, scenario_pack.horizon_days, {
                'active_infected': symp_c,
                'llm_calls': getattr(active_policy, 'model_calls_count', 0),
                'cache_hits': getattr(active_policy, 'cache_hits_count', 0),
                'fallbacks': getattr(active_policy, 'fallback_count', 0)
            })

        # Check for pause condition at end of step
        if pause_at_day is not None and day >= (pause_at_day - 1):
            is_paused = True
            sim_horizon = day + 1
            event_logs.append(f"Day {day}: Simulation paused by user at Day {day}.")
            checkpoint_obj = SimulationCheckpoint(
                day=day,
                states=np.copy(states),
                dwell_remaining=np.copy(dwell_remaining),
                individual_k=np.copy(individual_k),
                susceptibility_mult=np.copy(susceptibility_mult),
                severity_odds=np.copy(severity_odds),
                agent_masking=np.copy(agent_masking),
                agent_isolating=np.copy(agent_isolating),
                agent_vaccinated=np.copy(agent_vaccinated),
                agent_work_avoid=np.copy(agent_work_avoid),
                saved_compliance=np.copy(saved_compliance),
                pop_compliance=np.copy(pop.compliance),
                daily_state_counts=np.copy(daily_state_counts[:sim_horizon]),
                daily_area_infections=np.copy(daily_area_infections[:sim_horizon]),
                daily_hospital_demand=np.copy(daily_hospital_demand[:sim_horizon]),
                daily_icu_demand=np.copy(daily_icu_demand[:sim_horizon]),
                daily_incident_symptomatic=np.copy(daily_incident_symptomatic[:sim_horizon]),
                daily_incident_hospitalized=np.copy(daily_incident_hospitalized[:sim_horizon]),
                daily_incident_icu=np.copy(daily_incident_icu[:sim_horizon]),
                daily_incident_deaths=np.copy(daily_incident_deaths[:sim_horizon]),
                daily_mean_compliance=np.copy(daily_mean_compliance[:sim_horizon]),
                daily_rumor_beliefs={k: np.copy(v[:sim_horizon]) for k, v in daily_rumor_beliefs.items()},
                n_seed=n_seed,
                calib_beta=calib_beta,
                empirical_r0=empirical_r0,
                target_r0=target_r0,
                rng_state=rng.bit_generator.state,
                total_overflow_deaths=total_overflow_deaths,
                event_logs=list(event_logs),
                unserved_days=np.copy(unserved_days),
                prev_area_measures_desc=dict(prev_area_measures_desc),
                prev_area_risk_bands=np.copy(prev_area_risk_bands),
                current_rumor_beliefs=np.copy(rumor_engine.beliefs) if rumor_engine else None,
                current_compliance_fatigue=np.copy(compliance_engine.fatigue) if compliance_engine else None,
                memory_store=memory_store,
                decision_counts=dict(decision_source_counts),
            )
            break

    if not is_paused:
        sim_horizon = horizon
        event_logs.append(f"Day {horizon - 1}: Outbreak simulation completed over {horizon} days.")
        checkpoint_obj = SimulationCheckpoint(
            day=horizon - 1,
            states=np.copy(states),
            dwell_remaining=np.copy(dwell_remaining),
            individual_k=np.copy(individual_k),
            susceptibility_mult=np.copy(susceptibility_mult),
            severity_odds=np.copy(severity_odds),
            agent_masking=np.copy(agent_masking),
            agent_isolating=np.copy(agent_isolating),
            agent_vaccinated=np.copy(agent_vaccinated),
            agent_work_avoid=np.copy(agent_work_avoid),
            saved_compliance=np.copy(saved_compliance),
            pop_compliance=np.copy(pop.compliance),
            daily_state_counts=np.copy(daily_state_counts[:sim_horizon]),
            daily_area_infections=np.copy(daily_area_infections[:sim_horizon]),
            daily_hospital_demand=np.copy(daily_hospital_demand[:sim_horizon]),
            daily_icu_demand=np.copy(daily_icu_demand[:sim_horizon]),
            daily_incident_symptomatic=np.copy(daily_incident_symptomatic[:sim_horizon]),
            daily_incident_hospitalized=np.copy(daily_incident_hospitalized[:sim_horizon]),
            daily_incident_icu=np.copy(daily_incident_icu[:sim_horizon]),
            daily_incident_deaths=np.copy(daily_incident_deaths[:sim_horizon]),
            daily_mean_compliance=np.copy(daily_mean_compliance[:sim_horizon]),
            daily_rumor_beliefs={k: np.copy(v[:sim_horizon]) for k, v in daily_rumor_beliefs.items()},
            n_seed=n_seed,
            calib_beta=calib_beta,
            empirical_r0=empirical_r0,
            target_r0=target_r0,
            rng_state=rng.bit_generator.state,
            total_overflow_deaths=total_overflow_deaths,
            event_logs=list(event_logs),
            unserved_days=np.copy(unserved_days),
            prev_area_measures_desc=dict(prev_area_measures_desc),
            prev_area_risk_bands=np.copy(prev_area_risk_bands),
            current_rumor_beliefs=np.copy(rumor_engine.beliefs) if rumor_engine else None,
            current_compliance_fatigue=np.copy(compliance_engine.fatigue) if compliance_engine else None,
            memory_store=memory_store,
            decision_counts=dict(decision_source_counts),
        )

    # Restore pop baseline compliance to prevent mutative side effects
    pop.compliance = saved_compliance

    init_s = pop.n_agents - n_seed
    final_s = daily_state_counts[sim_horizon - 1, state_graph.idx_S]
    total_infections = max(0, init_s - final_s) + n_seed
    attack_rate = total_infections / float(pop.n_agents)

    total_deaths = 0
    if state_graph.idx_D >= 0:
        total_deaths = int(daily_state_counts[sim_horizon - 1, state_graph.idx_D])

    total_overflow_deaths = 0
    if compute_attributable_overflow and not unlimited_resources:
        # Paired counterfactual run with identical random seed streams
        unlim_run = run_simulation(
            pop, disease_pack, scenario_pack,
            contacts_df=contacts_df, layer_weights=layer_weights,
            resources_df=resources_df, environment_df=environment_df, areas_df=areas_df,
            behavior_pack=behavior_pack, enable_rumor=enable_rumor,
            policy=policy, enable_behavior=enable_behavior,
            unlimited_resources=True, compute_attributable_overflow=False
        )
        total_overflow_deaths = max(0, total_deaths - unlim_run.total_deaths)

    fb_rate = active_policy.fallback_rate if (effective_enable_behavior and active_policy is not None) else 0.0
    tot_queries = getattr(active_policy, "total_queries", 0) if active_policy else 0
    fb_count = getattr(active_policy, "fallback_count", 0) if active_policy else 0
    c_hits = getattr(getattr(active_policy, "cache", None), "hits", 0)

    decision_source_counts["cache_hit"] = max(decision_source_counts.get("cache_hit", 0), c_hits)
    decision_source_counts["degraded"] = max(decision_source_counts.get("degraded", 0), fb_count)

    # If decision_source_counts are empty (e.g. legacy/bucket mode or external policy), populate from active_policy
    if sum(decision_source_counts.values()) == 0 and tot_queries > 0:
        if "decision_model" in policy_backend:
            decision_source_counts["decision_model"] = max(0, tot_queries - fb_count - c_hits)
        elif "student" in policy_backend:
            decision_source_counts["student"] = max(0, tot_queries - fb_count)
        elif "rule" in policy_backend:
            decision_source_counts["rule"] = tot_queries
        elif policy_backend != "none":
            decision_source_counts[policy_backend] = tot_queries

    total_runtime_sec = max(0.001, time.perf_counter() - t_sim_start)
    manifest = {
        "timestamp": time.time(),
        "runtime_sec": round(total_runtime_sec, 3),
        "decision_backend_time_sec": round(decision_backend_time_sec, 3),
        "decision_backend_share_pct": round(min(100.0, (decision_backend_time_sec / total_runtime_sec) * 100.0), 1),
        "random_seed": scenario_pack.random_seed,
        "n_agents": pop.n_agents,
        "calibrated_beta": calib_beta,
        "target_r0": target_r0,
        "policy_backend": policy_backend,
        "policy_fallback_rate": fb_rate,
        "decision_counts": decision_source_counts,
        "degraded_count": decision_source_counts.get("degraded", 0),
        "cache_hits": decision_source_counts.get("cache_hit", 0),
        "allow_degrade": allow_degrade,
        "provenance_flags": ["synthetic" if "synthetic" in disease_pack.provenance.status else "assumed"]
    }

    return SimulationResults(
        run_id=f"run_{int(time.time()*1000)}",
        scenario_name=scenario_pack.name,
        disease_name=disease_pack.name,
        horizon_days=sim_horizon,
        n_agents=pop.n_agents,
        sampling_ratio=pop.sampling_ratio,
        calibrated_beta=calib_beta,
        target_r0=target_r0,
        empirical_r0=empirical_r0,
        daily_state_counts=daily_state_counts[:sim_horizon],
        state_names=state_graph.state_names,
        daily_area_infections=daily_area_infections[:sim_horizon],
        daily_hospital_demand=daily_hospital_demand[:sim_horizon],
        daily_icu_demand=daily_icu_demand[:sim_horizon],
        total_infections=total_infections,
        total_deaths=total_deaths,
        attack_rate=attack_rate,
        overflow_deaths=total_overflow_deaths,
        daily_mean_compliance=daily_mean_compliance[:sim_horizon],
        daily_rumor_beliefs={k: v[:sim_horizon] for k, v in daily_rumor_beliefs.items()},
        daily_incident_symptomatic=daily_incident_symptomatic[:sim_horizon],
        daily_incident_hospitalized=daily_incident_hospitalized[:sim_horizon],
        daily_incident_icu=daily_incident_icu[:sim_horizon],
        daily_incident_deaths=daily_incident_deaths[:sim_horizon],
        manifest=manifest,
        is_paused=is_paused,
        current_day=sim_horizon - 1,
        checkpoint=checkpoint_obj,
        event_logs=event_logs
    )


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
