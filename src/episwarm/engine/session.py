"""Persistent simulation session (Phase R5-B / B1).

Separates one-time simulation initialization (beta calibration, social network,
rumor & compliance engines, policy, memory store) from day-by-day stepping so
interactive runs and stepped execution never re-initialize on every day.
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Union

import numpy as np
import pandas as pd

from episwarm.ai.gemini_decision import log_decisions_batch_to_disk
from episwarm.behavior.compliance import DynamicComplianceEngine
from episwarm.behavior.factory import create_decision_policy
from episwarm.behavior.memory import AgentMemoryStore
from episwarm.behavior.network import build_social_network
from episwarm.behavior.policy_base import DecisionPolicy
from episwarm.behavior.rumor import RumorDynamicsEngine
from episwarm.behavior.teacher_student import CoMixEmpiricalTeacher
from episwarm.engine.contacts import parse_layer_contact_matrices
from episwarm.engine.infection import evaluate_daily_infections
from episwarm.engine.resources import RegionalResourceSystem
from episwarm.engine.sim import (
    SimulationCheckpoint,
    SimulationResults,
    calibrate_beta_expectation,
)
from episwarm.engine.state_graph import CompiledStateGraph
from episwarm.packs.behavior import BehaviorExecutionConfig, BehaviorPack, DecisionQuestion
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import InterventionAction, ScenarioPack
from episwarm.population.age_bands import assign_age_bands, resolve_age_bands_from_contacts
from episwarm.population.build import PopulationSoA


class SimulationSession:
    """Persistent, stateful epidemic simulation session."""

    def __init__(
        self,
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
        contact_network: Optional[Any] = None,
        calendar_schedule: Optional[Any] = None,
        storage_dir: Optional[Union[str, Path]] = None,
        job_id: Optional[str] = None,
        memory_store: Optional[AgentMemoryStore] = None,
        deep_agent_count: int = 500,
        max_llm_calls_per_day: Optional[int] = None,
        sampled_agent_ids: Optional[np.ndarray] = None,
        config_provenance: Optional[Dict[str, Any]] = None,
    ):
        self.t_sim_start = time.perf_counter()
        self.config_provenance = config_provenance or {}
        self.pop = pop
        self.disease_pack = disease_pack
        self.scenario_pack = scenario_pack
        self.contacts_df = contacts_df
        self.layer_weights = layer_weights or {"home": 0.35, "school": 0.25, "work": 0.25, "community": 0.15}
        self.resources_df = resources_df
        self.environment_df = environment_df
        self.areas_df = areas_df
        self.behavior_pack = behavior_pack
        self.enable_rumor = enable_rumor
        self.allow_degrade = allow_degrade
        self.unlimited_resources = unlimited_resources
        self.compute_attributable_overflow = compute_attributable_overflow
        self.step_callback = step_callback
        self.contact_network = contact_network
        self.calendar_schedule = calendar_schedule
        self.storage_dir = storage_dir
        self.job_id = job_id
        self.deep_agent_count = deep_agent_count
        self.max_llm_calls_per_day = max_llm_calls_per_day
        self.sampled_agent_ids = sampled_agent_ids

        self.decision_backend_time_sec = 0.0
        self.rng = np.random.default_rng(scenario_pack.random_seed)

        # Age bands & state graph
        self.age_bands = resolve_age_bands_from_contacts(contacts_df)
        self.agent_age_bands_int = assign_age_bands(pop.age, self.age_bands)
        self.agent_age_bands = np.array(self.age_bands, dtype=object)[self.agent_age_bands_int]
        self.state_graph = CompiledStateGraph(disease_pack, self.age_bands)
        self.exec_cfg = getattr(behavior_pack, "execution_config", None) or BehaviorExecutionConfig()

        # Resolve behavior mode
        if behavior_mode is not None:
            self.effective_mode = behavior_mode
            self.effective_enable_behavior = self.effective_mode != "none"
        elif enable_behavior is not None:
            self.effective_enable_behavior = bool(enable_behavior)
            if not self.effective_enable_behavior:
                self.effective_mode = "none"
            else:
                scen_mode = getattr(scenario_pack, "behavior_mode", None)
                self.effective_mode = scen_mode if (scen_mode and scen_mode != "none") else "rule"
        else:
            scen_mode = getattr(scenario_pack, "behavior_mode", None)
            if scen_mode:
                self.effective_mode = scen_mode
            else:
                self.effective_mode = "none" if scenario_pack.name == "baseline" else "rule"
            self.effective_enable_behavior = self.effective_mode != "none"

        self.layer_matrices = parse_layer_contact_matrices(contacts_df, self.age_bands, self.layer_weights)
        self.target_r0 = float(disease_pack.transmission.r0) if disease_pack.transmission.r0 is not None else 2.5

        # Skip beta calibration if resuming from checkpoint (which already holds calib_beta)
        if checkpoint is None:
            self.calib_beta, self.empirical_r0 = calibrate_beta_expectation(
                pop,
                self.state_graph,
                self.layer_matrices,
                self.target_r0,
                self.rng,
                age_bands=self.age_bands,
                compliance_acquisition_reduction=self.exec_cfg.compliance_acquisition_reduction,
            )
        else:
            self.calib_beta = checkpoint.calib_beta
            self.empirical_r0 = checkpoint.empirical_r0

        # Vulnerability factors
        self.susceptibility_mult = np.ones(pop.n_agents, dtype=np.float32)
        self.severity_odds = np.ones(pop.n_agents, dtype=np.float32)
        for f_idx, vf in enumerate(disease_pack.vulnerability_factors):
            bit = 1 << f_idx
            has_bit = (pop.risk_factor_bits & bit) > 0
            if np.any(has_bit):
                self.susceptibility_mult[has_bit] *= float(vf.effects.susceptibility)
                self.severity_odds[has_bit] *= float(vf.effects.severity_odds)

        if hasattr(disease_pack.transmission, "age_susceptibility") and disease_pack.transmission.age_susceptibility:
            for b_idx, b_label in enumerate(self.age_bands):
                mult = float(disease_pack.transmission.age_susceptibility.get(b_label, 1.0))
                self.susceptibility_mult[self.agent_age_bands_int == b_idx] *= mult

        # Environment crowding
        self.n_areas = len(pop.int_to_area_id)
        self.area_crowding = np.ones(self.n_areas, dtype=np.float32)
        if environment_df is not None and not environment_df.empty and disease_pack.environment_modifiers:
            env_mods = disease_pack.environment_modifiers
            home_crowd_mod = env_mods.get("household_transmission", {}).get("persons_per_room", 0.0)
            if home_crowd_mod != 0.0 and "persons_per_room" in environment_df.columns:
                for _, r in environment_df.iterrows():
                    aid_s = str(r.get("area_id", ""))
                    if aid_s in pop.area_id_to_int:
                        aid_idx = pop.area_id_to_int[aid_s]
                        ppr = float(r.get("persons_per_room", 1.5))
                        self.area_crowding[aid_idx] = float(np.clip(1.0 + home_crowd_mod * (ppr - 1.5), 0.5, 3.0))

        # Resource system
        eff_areas_df = areas_df
        if eff_areas_df is None:
            eff_areas_df = pd.DataFrame([{"area_id": aid} for aid in pop.area_id_to_int.keys()])

        self.resource_system = RegionalResourceSystem(
            resources_df=resources_df,
            areas_df=eff_areas_df,
            area_id_to_int=pop.area_id_to_int,
            unserved_config=disease_pack.unserved_outcome,
            external_inflow_fraction=self.exec_cfg.external_inflow_fraction,
            sampling_ratio=pop.sampling_ratio,
        )
        if not self.resource_system.has_capacity:
            self.unlimited_resources = True
        for res_add in scenario_pack.resource_adds:
            if res_add.start_day == 0:
                self.resource_system.apply_resource_addition(res_add)

        # Social network, rumor & compliance
        self.horizon = scenario_pack.horizon_days
        needs_social = bool(behavior_pack and getattr(behavior_pack, "rumor_topics", None) and enable_rumor)
        self.social_network = build_social_network(pop, rng=self.rng) if needs_social else None

        self.rumor_engine: Optional[RumorDynamicsEngine] = None
        self.compliance_engine: Optional[DynamicComplianceEngine] = None
        self.daily_mean_compliance = np.zeros(self.horizon, dtype=np.float32)
        self.daily_rumor_beliefs: Dict[str, np.ndarray] = {}
        self.saved_compliance = np.copy(pop.compliance)
        self.area_pops = np.bincount(pop.area_id, minlength=self.n_areas)

        if behavior_pack and behavior_pack.rumor_topics and enable_rumor:
            self.rumor_engine = RumorDynamicsEngine(pop, behavior_pack.rumor_topics, self.social_network)
            self.compliance_engine = DynamicComplianceEngine(pop, behavior_pack.compliance_weights, self.social_network)
            for t in behavior_pack.rumor_topics:
                self.daily_rumor_beliefs[t.id] = np.zeros(self.horizon, dtype=np.float32)

        # Policy
        self.active_policy = policy
        self.policy_backend = "none"
        if self.effective_enable_behavior:
            if self.active_policy is None:
                self.active_policy, self.policy_backend = create_decision_policy(
                    preferred_mode=self.effective_mode,
                    allow_degrade=allow_degrade,
                )
            else:
                self.policy_backend = self.active_policy.__class__.__name__.lower().replace("policy", "")

        # Memory store
        if memory_store is not None:
            self.memory_store = memory_store
        elif checkpoint and getattr(checkpoint, "memory_store", None) is not None:
            self.memory_store = checkpoint.memory_store
        else:
            self.memory_store = AgentMemoryStore(pop.n_agents)

        if checkpoint is not None and getattr(checkpoint, "deep_agents", None) is not None:
            self.deep_agents = np.copy(checkpoint.deep_agents)
        else:
            self.deep_agents = self._select_stratified_deep_agents(deep_agent_count)
        self.student_teacher = CoMixEmpiricalTeacher() if self.effective_mode == "student" else None
        if self.effective_mode == "student":
            from episwarm.behavior.teacher_student import VectorizedStudentEvaluator
            self.student_evaluator: Optional[VectorizedStudentEvaluator] = VectorizedStudentEvaluator()
            if self.policy_backend != "locallogprob":
                # Local Ollama student model unavailable; explicitly label teacher-assisted fallback
                self.policy_backend = "student_comix_vectorized (fallback)"
        else:
            self.student_evaluator = None

        self.decision_source_counts: Dict[str, int] = {
            "decision_model": 0,
            "llm_cohort": 0,
            "cache_hit": 0,
            "student": 0,
            "rule": 0,
            "degraded": 0,
        }
        if checkpoint and getattr(checkpoint, "decision_counts", None):
            self.decision_source_counts.update(checkpoint.decision_counts)

        from episwarm.packs.behavior import QuestionEffect
        self.decision_questions = (
            behavior_pack.questions
            if behavior_pack and behavior_pack.questions
            else [
                DecisionQuestion(
                    id="wear_mask", type="noul", options=["yes", "no"],
                    plain_instructions="Decide whether to wear a mask in public venues.",
                    effect=QuestionEffect(target="mask_protection", option_values={"yes": 1.0, "no": 0.0}),
                ),
                DecisionQuestion(
                    id="isolate_symptomatic", type="noul", options=["yes", "no"],
                    plain_instructions="Decide whether to isolate at home when symptomatic.",
                    effect=QuestionEffect(target="symptomatic_isolation", option_values={"yes": 1.0, "no": 0.0}),
                ),
                DecisionQuestion(
                    id="workplace_attendance", type="choice", options=["usual", "reduced", "avoid"],
                    plain_instructions="Decide whether to attend workplace as usual, reduced, or avoid.",
                    effect=QuestionEffect(target="work_attendance", option_values={"usual": 1.0, "reduced": 0.5, "avoid": 0.0}),
                ),
                DecisionQuestion(
                    id="accept_vaccine", type="noul", options=["yes", "no"],
                    plain_instructions="Decide whether to accept vaccination if offered.",
                    effect=QuestionEffect(target="vaccination_uptake", option_values={"yes": 1.0, "no": 0.0}),
                ),
            ]
        )

        # Agent action & state arrays
        self.agent_masking = np.zeros(pop.n_agents, dtype=bool)
        self.agent_isolating = np.zeros(pop.n_agents, dtype=bool)
        self.agent_work_avoid = np.zeros(pop.n_agents, dtype=bool)
        self.agent_work_scale = np.ones(pop.n_agents, dtype=np.float32)
        self.agent_community_scale = np.ones(pop.n_agents, dtype=np.float32)
        self.agent_vaccinated = np.zeros(pop.n_agents, dtype=bool)
        self.agent_vax_willing = np.zeros(pop.n_agents, dtype=bool)
        self.agent_vax_dose_day = np.full(pop.n_agents, -1, dtype=np.int32)
        self._recorded_rumor_heard: set = set()
        self.seed_agent_mask = np.zeros(pop.n_agents, dtype=bool)
        self.symptom_onset_day = np.full(pop.n_agents, -1, dtype=np.int32)
        self.ever_isolates = self.rng.random(pop.n_agents) < self.exec_cfg.fraction_who_ever_isolate
        self.prev_area_measures_desc = {aid: "none" for aid in range(self.n_areas)}
        self.prev_area_risk_bands = np.full(self.n_areas, "low", dtype=object)
        self.n_states = self.state_graph.n_states
        self.unserved_days = np.zeros(pop.n_agents, dtype=np.int16)

        self.daily_state_counts = np.zeros((self.horizon, self.n_states), dtype=np.int32)
        self.daily_area_infections = np.zeros((self.horizon, self.n_areas), dtype=np.int32)
        self.daily_area_active_infections = np.zeros((self.horizon, self.n_areas), dtype=np.int32)
        self.daily_area_mean_compliance = np.zeros((self.horizon, self.n_areas), dtype=np.float32)
        self.daily_hospital_demand = np.zeros(self.horizon, dtype=np.int32)
        self.daily_icu_demand = np.zeros(self.horizon, dtype=np.int32)
        self.daily_incident_symptomatic = np.zeros(self.horizon, dtype=np.int32)
        self.daily_incident_hospitalized = np.zeros(self.horizon, dtype=np.int32)
        self.daily_incident_icu = np.zeros(self.horizon, dtype=np.int32)
        self.daily_incident_deaths = np.zeros(self.horizon, dtype=np.int32)
        self.daily_unmet_demand: Dict[str, np.ndarray] = {}
        self.daily_sampled_states: Dict[int, List[str]] = {}

        if checkpoint is None:
            self.next_day = 0
            self.current_day = -1
            self.states = np.full(pop.n_agents, self.state_graph.idx_S, dtype=np.int16)
            self.dwell_remaining = np.zeros(pop.n_agents, dtype=np.float32)

            k_param = disease_pack.transmission.overdispersion_k
            self.individual_k = self.rng.gamma(shape=k_param, scale=1.0, size=pop.n_agents).astype(np.float32)
            self.individual_k /= max(1e-6, np.mean(self.individual_k))

            seeding = scenario_pack.seeding
            seeded_name = getattr(seeding, "seeded_state", None)
            if seeded_name and seeded_name in self.state_graph.name_to_idx:
                seeded_state_idx = self.state_graph.name_to_idx[seeded_name]
            elif self.state_graph.idx_symp >= 0:
                seeded_state_idx = self.state_graph.idx_symp
            else:
                inf_ids = np.where(self.state_graph.is_infectious)[0]
                seeded_state_idx = int(inf_ids[0]) if len(inf_ids) > 0 else 1

            area_seeds = getattr(seeding, "area_seeds", None)
            if area_seeds:
                unknown_areas = [aid_str for aid_str in area_seeds if aid_str not in pop.area_id_to_int]
                if unknown_areas:
                    raise ValueError(f"Unknown seeding area_id(s) in area_seeds: {unknown_areas}")
                seed_chosen_list = []
                for aid_str, count in area_seeds.items():
                    if count > 0:
                        aid_int = pop.area_id_to_int[aid_str]
                        el = np.where(pop.area_id == aid_int)[0]
                        if len(el) > 0:
                            chosen_el = self.rng.choice(el, size=min(len(el), count), replace=False)
                            seed_chosen_list.extend(chosen_el)
                seed_chosen = np.array(seed_chosen_list, dtype=np.int32) if seed_chosen_list else np.empty(0, dtype=np.int32)
            elif seeding.area_id and seeding.area_id != "ALL" and not getattr(seeding, "seed_all_areas", False):
                if seeding.area_id not in pop.area_id_to_int:
                    raise ValueError(
                        f"Unknown seeding area_id '{seeding.area_id}' not present in region areas; "
                        f"refusing silent fallback to population-wide seeding."
                    )
                target_aid_int = pop.area_id_to_int[seeding.area_id]
                eligible = np.where(pop.area_id == target_aid_int)[0]
                n_seed = min(len(eligible), seeding.initial_cases_per_area)
                seed_chosen = self.rng.choice(eligible, size=n_seed, replace=False)
            else:
                eligible = np.arange(pop.n_agents)
                n_seed = min(len(eligible), seeding.initial_cases_per_area)
                seed_chosen = self.rng.choice(eligible, size=n_seed, replace=False)

            if len(seed_chosen) > 0:
                self.seed_agent_mask[seed_chosen] = True
                self.states[seed_chosen] = seeded_state_idx
                if self.state_graph.idx_symp >= 0 and seeded_state_idx == self.state_graph.idx_symp:
                    self.symptom_onset_day[seed_chosen] = 0
                self.dwell_remaining[seed_chosen] = self.state_graph.sample_state_dwell_time(
                    seeded_state_idx, len(seed_chosen), self.rng
                )

            seed_mode = getattr(seeding, "seed_infectiousness", "mean")
            if seed_mode == "mean" and len(seed_chosen) > 0:
                self.individual_k[seed_chosen] = 1.0

            self.total_overflow_deaths = 0
            self.n_seed = len(seed_chosen)
            self.event_logs = [f"Day 0: Initialized outbreak simulation (R0: {self.target_r0:.2f}, Seeds: {self.n_seed})."]
        else:
            self.next_day = checkpoint.day + 1
            self.current_day = checkpoint.day
            self.states = np.copy(checkpoint.states)
            self.dwell_remaining = np.copy(checkpoint.dwell_remaining)
            self.individual_k = np.copy(checkpoint.individual_k)
            self.susceptibility_mult = np.copy(checkpoint.susceptibility_mult)
            self.severity_odds = np.copy(checkpoint.severity_odds)
            self.agent_masking = np.copy(checkpoint.agent_masking)
            self.agent_isolating = np.copy(checkpoint.agent_isolating)
            self.agent_work_avoid = np.copy(checkpoint.agent_work_avoid)
            self.agent_vaccinated = np.copy(checkpoint.agent_vaccinated)
            pop.compliance = np.copy(checkpoint.pop_compliance)
            self.saved_compliance = np.copy(checkpoint.saved_compliance)
            self.n_seed = checkpoint.n_seed
            self.calib_beta = checkpoint.calib_beta
            self.empirical_r0 = checkpoint.empirical_r0
            self.target_r0 = checkpoint.target_r0
            self.total_overflow_deaths = checkpoint.total_overflow_deaths
            self.event_logs = list(checkpoint.event_logs)
            self.event_logs.append(f"Day {self.next_day}: Resumed simulation from Day {checkpoint.day} checkpoint.")
            self.rng.bit_generator.state = checkpoint.rng_state

            prev_len = min(self.horizon, checkpoint.daily_state_counts.shape[0])
            self.daily_state_counts[:prev_len] = checkpoint.daily_state_counts[:prev_len]
            self.daily_area_infections[:prev_len] = checkpoint.daily_area_infections[:prev_len]
            self.daily_hospital_demand[:prev_len] = checkpoint.daily_hospital_demand[:prev_len]
            self.daily_icu_demand[:prev_len] = checkpoint.daily_icu_demand[:prev_len]
            self.daily_incident_symptomatic[:prev_len] = checkpoint.daily_incident_symptomatic[:prev_len]
            self.daily_incident_hospitalized[:prev_len] = checkpoint.daily_incident_hospitalized[:prev_len]
            self.daily_incident_icu[:prev_len] = checkpoint.daily_incident_icu[:prev_len]
            self.daily_incident_deaths[:prev_len] = checkpoint.daily_incident_deaths[:prev_len]
            self.daily_mean_compliance[:prev_len] = checkpoint.daily_mean_compliance[:prev_len]
            for t_id, cp_arr in checkpoint.daily_rumor_beliefs.items():
                if t_id in self.daily_rumor_beliefs:
                    self.daily_rumor_beliefs[t_id][:min(self.horizon, len(cp_arr))] = cp_arr[:min(self.horizon, len(cp_arr))]

            if getattr(checkpoint, "unserved_days", None) is not None:
                self.unserved_days = np.copy(checkpoint.unserved_days)
            if getattr(checkpoint, "prev_area_measures_desc", None) is not None:
                self.prev_area_measures_desc = dict(checkpoint.prev_area_measures_desc)
            if getattr(checkpoint, "prev_area_risk_bands", None) is not None:
                self.prev_area_risk_bands = np.copy(checkpoint.prev_area_risk_bands)
            if self.rumor_engine and getattr(checkpoint, "current_rumor_beliefs", None) is not None:
                self.rumor_engine.beliefs = np.copy(checkpoint.current_rumor_beliefs)
            if self.compliance_engine and getattr(checkpoint, "current_compliance_fatigue", None) is not None:
                self.compliance_engine.fatigue = np.copy(checkpoint.current_compliance_fatigue)
            if getattr(checkpoint, "agent_work_scale", None) is not None:
                self.agent_work_scale = np.copy(checkpoint.agent_work_scale)
            if getattr(checkpoint, "agent_community_scale", None) is not None:
                self.agent_community_scale = np.copy(checkpoint.agent_community_scale)
            if getattr(checkpoint, "seed_agent_mask", None) is not None:
                self.seed_agent_mask = np.copy(checkpoint.seed_agent_mask)
            if getattr(checkpoint, "symptom_onset_day", None) is not None:
                self.symptom_onset_day = np.copy(checkpoint.symptom_onset_day)
            if getattr(checkpoint, "ever_isolates", None) is not None:
                self.ever_isolates = np.copy(checkpoint.ever_isolates)

    @property
    def is_completed(self) -> bool:
        return self.next_day >= self.horizon

    def inject_intervention(self, action: InterventionAction) -> None:
        self.scenario_pack.interventions.append(action)

    def _select_stratified_deep_agents(self, target_count: int) -> np.ndarray:
        """Select deep agents via proportional stratified sampling across area x age_band x comorbidity (R6-D)."""
        n = self.pop.n_agents
        if target_count <= 0 or n == 0:
            return np.empty(0, dtype=np.int32)
        if target_count >= n:
            return np.arange(n, dtype=np.int32)

        comorb = (self.pop.risk_factor_bits > 0).astype(np.int32)
        strata_keys = (
            self.pop.area_id.astype(np.int64) * 1000
            + self.agent_age_bands_int.astype(np.int64) * 10
            + comorb.astype(np.int64)
        )
        uniq_strata, inv, counts = np.unique(strata_keys, return_inverse=True, return_counts=True)
        exact_alloc = (counts.astype(np.float64) / float(n)) * float(target_count)
        alloc = np.floor(exact_alloc).astype(np.int32)
        remainder = int(target_count - np.sum(alloc))
        if remainder > 0:
            frac = exact_alloc - alloc
            order = np.argsort(-frac)
            for idx_s in order[:remainder]:
                if alloc[idx_s] < counts[idx_s]:
                    alloc[idx_s] += 1

        chosen_parts = []
        for s_i, k_take in enumerate(alloc):
            if k_take <= 0:
                continue
            members = np.where(inv == s_i)[0]
            if k_take >= len(members):
                chosen_parts.append(members)
            else:
                chosen_parts.append(self.rng.choice(members, size=int(k_take), replace=False))
        if not chosen_parts:
            return np.empty(0, dtype=np.int32)
        return np.sort(np.concatenate(chosen_parts).astype(np.int32))

    def build_checkpoint(self, day: Optional[int] = None) -> SimulationCheckpoint:
        d = self.current_day if day is None else day
        sim_h = max(1, d + 1)
        return SimulationCheckpoint(
            day=d,
            states=np.copy(self.states),
            dwell_remaining=np.copy(self.dwell_remaining),
            individual_k=np.copy(self.individual_k),
            susceptibility_mult=np.copy(self.susceptibility_mult),
            severity_odds=np.copy(self.severity_odds),
            agent_masking=np.copy(self.agent_masking),
            agent_isolating=np.copy(self.agent_isolating),
            agent_vaccinated=np.copy(self.agent_vaccinated),
            agent_work_avoid=np.copy(self.agent_work_avoid),
            saved_compliance=np.copy(self.saved_compliance),
            pop_compliance=np.copy(self.pop.compliance),
            daily_state_counts=np.copy(self.daily_state_counts[:sim_h]),
            daily_area_infections=np.copy(self.daily_area_infections[:sim_h]),
            daily_hospital_demand=np.copy(self.daily_hospital_demand[:sim_h]),
            daily_icu_demand=np.copy(self.daily_icu_demand[:sim_h]),
            daily_incident_symptomatic=np.copy(self.daily_incident_symptomatic[:sim_h]),
            daily_incident_hospitalized=np.copy(self.daily_incident_hospitalized[:sim_h]),
            daily_incident_icu=np.copy(self.daily_incident_icu[:sim_h]),
            daily_incident_deaths=np.copy(self.daily_incident_deaths[:sim_h]),
            daily_mean_compliance=np.copy(self.daily_mean_compliance[:sim_h]),
            daily_rumor_beliefs={k: np.copy(v[:sim_h]) for k, v in self.daily_rumor_beliefs.items()},
            n_seed=self.n_seed,
            calib_beta=self.calib_beta,
            empirical_r0=self.empirical_r0,
            target_r0=self.target_r0,
            rng_state=self.rng.bit_generator.state,
            total_overflow_deaths=self.total_overflow_deaths,
            event_logs=list(self.event_logs),
            unserved_days=np.copy(self.unserved_days),
            prev_area_measures_desc=dict(self.prev_area_measures_desc),
            prev_area_risk_bands=np.copy(self.prev_area_risk_bands),
            current_rumor_beliefs=np.copy(self.rumor_engine.beliefs) if self.rumor_engine else None,
            current_compliance_fatigue=np.copy(self.compliance_engine.fatigue) if self.compliance_engine else None,
            memory_store=self.memory_store,
            decision_counts=dict(self.decision_source_counts),
            deep_agents=np.copy(self.deep_agents),
            agent_work_scale=np.copy(self.agent_work_scale),
            agent_community_scale=np.copy(self.agent_community_scale),
            seed_agent_mask=np.copy(self.seed_agent_mask),
            symptom_onset_day=np.copy(self.symptom_onset_day),
            ever_isolates=np.copy(self.ever_isolates),
        )

    def _apply_question_effect(
        self,
        q: DecisionQuestion,
        idx: int,
        act: str,
        is_symp: bool,
        vax_available: bool,
    ) -> None:
        """Apply a single agent's chosen option via the question's declared QuestionEffect."""
        eff = q.effect
        if eff is None:
            return
        val = float(eff.option_values.get(act, 0.0))
        if eff.target == "mask_protection":
            self.agent_masking[idx] = val >= 0.5
        elif eff.target == "symptomatic_isolation":
            self.agent_isolating[idx] = (val >= 0.5) if is_symp else False
        elif eff.target == "work_attendance":
            self.agent_work_scale[idx] = val
            self.agent_work_avoid[idx] = val < 0.99
        elif eff.target == "community_attendance":
            self.agent_community_scale[idx] = val
        elif eff.target == "vaccination_uptake":
            if vax_available:
                self.agent_vax_willing[idx] = val >= 0.5

    @staticmethod
    def _distort_probs_by_rumor(
        q: DecisionQuestion,
        probs: Dict[str, float],
        mask_red: float,
        iso_red: float,
        vax_red: float,
        att_boost: float,
    ) -> Dict[str, float]:
        """Modulate option probabilities using active rumor belief distortions (Spec 7.4)."""
        eff = q.effect
        if eff is None:
            return probs
        out = dict(probs)
        changed = False
        if eff.target == "mask_protection" and mask_red > 0.0:
            for opt, v in eff.option_values.items():
                if v >= 0.5 and opt in out:
                    out[opt] *= max(0.05, 1.0 - mask_red)
                    changed = True
        elif eff.target == "symptomatic_isolation" and iso_red > 0.0:
            for opt, v in eff.option_values.items():
                if v >= 0.5 and opt in out:
                    out[opt] *= max(0.05, 1.0 - iso_red)
                    changed = True
        elif eff.target == "vaccination_uptake" and vax_red > 0.0:
            for opt, v in eff.option_values.items():
                if v >= 0.5 and opt in out:
                    out[opt] *= max(0.05, 1.0 - vax_red)
                    changed = True
        elif eff.target in ("work_attendance", "community_attendance") and att_boost > 0.0:
            for opt, v in eff.option_values.items():
                if v >= 0.99 and opt in out:
                    out[opt] *= 1.0 + att_boost
                    changed = True
        if not changed:
            return probs
        tot = sum(out.values())
        return {k: v / tot for k, v in out.items()} if tot > 0.0 else probs

    def _step_one_day(self, day: int) -> None:
        pop = self.pop
        n_areas = self.n_areas
        state_graph = self.state_graph
        exec_cfg = self.exec_cfg

        layer_scalings = {
            "home": np.ones(n_areas, dtype=np.float32),
            "school": np.ones(n_areas, dtype=np.float32),
            "work": np.ones(n_areas, dtype=np.float32),
            "community": np.ones(n_areas, dtype=np.float32),
        }
        dow = day % 7
        if getattr(self.scenario_pack, "enable_day_of_week", False) and dow in (5, 6):
            layer_scalings["school"] *= 0.0
            layer_scalings["work"] *= 0.25
            layer_scalings["home"] *= 1.20
            layer_scalings["community"] *= 1.15

        active_corrections: Dict[str, float] = {}
        area_enforcements = np.zeros(n_areas, dtype=np.float32)
        area_active_measures: Dict[int, List[str]] = {aid: [] for aid in range(n_areas)}

        for iv in self.scenario_pack.interventions:
            if iv.start_day <= day <= iv.end_day:
                scale_val = max(0.0, 1.0 - iv.stringency)
                target_aids = (
                    list(range(n_areas))
                    if iv.area_id == "ALL"
                    else ([pop.area_id_to_int[iv.area_id]] if iv.area_id in pop.area_id_to_int else [])
                )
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

                if iv.measure_type == "correction_campaign":
                    eff = float(iv.parameters.get("efficacy", 0.40) * iv.stringency)
                    tid = iv.parameters.get("topic_id", "all")
                    if tid == "all" and self.behavior_pack:
                        for top in self.behavior_pack.rumor_topics:
                            active_corrections[top.id] = max(active_corrections.get(top.id, 0.0), eff)
                    else:
                        active_corrections[tid] = max(active_corrections.get(tid, 0.0), eff)

                if iv.area_id == "ALL":
                    area_enforcements.fill(max(float(np.max(area_enforcements)), iv.stringency))
                else:
                    aid_int = pop.area_id_to_int.get(iv.area_id, -1)
                    if aid_int >= 0:
                        area_enforcements[aid_int] = max(area_enforcements[aid_int], iv.stringency)

        for res_add in self.scenario_pack.resource_adds:
            if res_add.start_day == day and day > 0:
                self.resource_system.apply_resource_addition(res_add)

        # Rumor & Compliance
        self.daily_mean_compliance[day] = float(np.mean(pop.compliance))
        recent_infections = (
            self.daily_area_infections[max(0, day - 7) : day + 1].sum(axis=0)
            if day > 0
            else np.zeros(n_areas)
        )
        area_rates = recent_infections / np.maximum(1, self.area_pops)

        mask_red = np.zeros(pop.n_agents, dtype=np.float32)
        iso_red = np.zeros(pop.n_agents, dtype=np.float32)
        vax_red = np.zeros(pop.n_agents, dtype=np.float32)
        att_boost = np.zeros(pop.n_agents, dtype=np.float32)

        if self.rumor_engine and self.compliance_engine:
            rumor_tele = self.rumor_engine.step_day(day, active_corrections, self.rng)
            for tid, stat in rumor_tele.items():
                if tid in self.daily_rumor_beliefs:
                    self.daily_rumor_beliefs[tid][day] = stat["mean_belief"]

            mask_red, iso_red, vax_red, att_boost = self.rumor_engine.compute_all_distortions()
            for k_top, top in enumerate(self.rumor_engine.topics):
                believers = np.where(self.rumor_engine.beliefs[k_top] > 0.05)[0]
                for b_idx in believers[:500]:
                    key = (int(b_idx), top.id)
                    if key not in self._recorded_rumor_heard:
                        self._recorded_rumor_heard.add(key)
                        self.memory_store.record_event(
                            int(pop.agent_id[b_idx]),
                            day,
                            "rumor_heard",
                            {"topic": top.id, "belief": float(self.rumor_engine.beliefs[k_top, b_idx])},
                        )

            pop.compliance = self.compliance_engine.step_day(
                area_enforcements, area_rates.astype(np.float32), self.rumor_engine.beliefs
            )
            self.daily_mean_compliance[day] = float(np.mean(pop.compliance))

        # Vaccination availability gating (R6-B)
        vax_cfg = getattr(self.scenario_pack, "vaccination", None)
        vax_iv = next(
            (iv for iv in self.scenario_pack.interventions if iv.measure_type == "vaccination" and iv.start_day <= day <= iv.end_day),
            None,
        )
        if vax_cfg is not None:
            vax_available = day >= vax_cfg.start_day
            vax_doses_per_day = vax_cfg.doses_per_day
            vax_cap = vax_cfg.coverage_cap
            vax_delay = vax_cfg.protection_delay_days
        elif vax_iv is not None:
            vax_available = True
            vax_doses_per_day = int(vax_iv.parameters.get("doses_per_day", 1000))
            vax_cap = float(vax_iv.parameters.get("coverage_cap", 1.0))
            vax_delay = int(vax_iv.parameters.get("protection_delay_days", 14))
        else:
            vax_available = False
            vax_doses_per_day = 0
            vax_cap = 0.0
            vax_delay = 14

        active_questions = [
            q for q in self.decision_questions
            if vax_available or not (q.effect and q.effect.target == "vaccination_uptake")
        ]

        # Per-area mean compliance
        area_comp_sum = np.bincount(pop.area_id, weights=pop.compliance, minlength=n_areas)
        self.daily_area_mean_compliance[day, :] = (area_comp_sum[:n_areas] / np.maximum(1, self.area_pops)).astype(np.float32)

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

        # Behavioral Decision Policy on Triggers
        if self.effective_enable_behavior and self.active_policy is not None:
            symp_idx = state_graph.idx_symp
            symptomatic_mask = (self.states == symp_idx) if symp_idx >= 0 else np.zeros(pop.n_agents, dtype=bool)
            symptomatic_households = set(pop.household_id[symptomatic_mask]) if np.any(symptomatic_mask) else set()

            area_measure_changed = np.array([
                ",".join(sorted(area_active_measures[aid])) != self.prev_area_measures_desc[aid]
                for aid in range(n_areas)
            ])
            area_risk_changed = area_risk_bands != self.prev_area_risk_bands

            agent_area_triggered = area_measure_changed[pop.area_id] | area_risk_changed[pop.area_id]
            agent_hh_triggered = (
                np.isin(pop.household_id, list(symptomatic_households))
                if symptomatic_households
                else np.zeros(pop.n_agents, dtype=bool)
            )
            deep_mask = np.zeros(pop.n_agents, dtype=bool)
            deep_mask[self.deep_agents] = True

            # C6: Trigger only on real state/measure/risk changes (never all 50k on day 0 in LLM mode)
            if self.effective_mode in ("decision_model", "full_agent"):
                triggered_agents = (
                    ((day == 0) & (deep_mask | symptomatic_mask))
                    | agent_area_triggered
                    | symptomatic_mask
                    | agent_hh_triggered
                )
            else:
                triggered_agents = (day == 0) | agent_area_triggered | symptomatic_mask | agent_hh_triggered

            if np.any(triggered_agents):
                trig_indices = np.where(triggered_agents)[0]
                record_all_memory = self.effective_mode in ("decision_model", "full_agent") or pop.n_agents <= 5000
                if record_all_memory:
                    for idx in trig_indices:
                        ag_id = int(pop.agent_id[idx])
                        is_symp = symp_idx >= 0 and self.states[idx] == symp_idx
                        in_sick_hh = pop.household_id[idx] in symptomatic_households
                        if is_symp:
                            self.memory_store.record_event(ag_id, day, "symptom_onset", {"state": "symptomatic"})
                        if in_sick_hh:
                            self.memory_store.record_event(ag_id, day, "sick_household", {"household_id": int(pop.household_id[idx])})
                        if area_measure_changed[pop.area_id[idx]]:
                            self.memory_store.record_event(ag_id, day, "measure_experienced", {"measures": area_active_measures.get(pop.area_id[idx], [])})

                if self.effective_mode == "full_agent" and day % 7 == 0:
                    for idx in self.deep_agents:
                        ag_id = int(pop.agent_id[idx])
                        mem_obj = self.memory_store.get_or_create(ag_id)
                        ref_text = f"Day {day}: [GENERATED NARRATIVE] Household safe={pop.household_id[idx] not in symptomatic_households}. Health={self.states[idx]}."
                        mem_obj.latest_reflection = ref_text
                        self.memory_store.record_event(ag_id, day, "reflection", {"text": ref_text})

                if self.effective_mode in ("decision_model", "full_agent"):
                    from episwarm.ai.config import BackendUnavailable, DecisionSource
                    from episwarm.ai.gemini_decision import sample_action
                    from episwarm.behavior.buckets import AgentBucket, SituationBucket, continuous_to_band

                    trig_deep = trig_indices[deep_mask[trig_indices]]
                    trig_cohort = trig_indices[~deep_mask[trig_indices]]

                    # Daily budget cap check (C5)
                    est_calls_today = len(trig_deep) * len(self.decision_questions)
                    if self.max_llm_calls_per_day is not None and est_calls_today > self.max_llm_calls_per_day:
                        raise BackendUnavailable(
                            f"backend_error: budget — daily LLM call limit ({self.max_llm_calls_per_day}) exceeded on Day {day} ({est_calls_today} requested).",
                            error_code="quota_exceeded",
                        )

                    # Cache-stable situation string (no per-day noise!)
                    sorted_measures = {aid: sorted(ms) for aid, ms in area_active_measures.items() if ms}
                    shared_sit = f"Active measures: {sorted_measures}. Risk bands: {list(area_risk_bands)}."

                    # 1. Deep agents -> true per-agent LLM decisions
                    if len(trig_deep) > 0 and hasattr(self.active_policy, "decide_individual_batch"):
                        agent_contexts = []
                        for idx in trig_deep:
                            ag_id = int(pop.agent_id[idx])
                            persona = self.memory_store.get_agent_persona_summary(pop, idx)
                            mem_obj = self.memory_store.get_or_create(ag_id)
                            mem_summary = mem_obj.build_summary()
                            trig_desc = (
                                "symptomatic"
                                if (symp_idx >= 0 and self.states[idx] == symp_idx)
                                else ("household_sick" if (pop.household_id[idx] in symptomatic_households) else "environment_change")
                            )
                            agent_contexts.append({
                                "agent_id": ag_id,
                                "agent_idx": idx,
                                "persona": persona,
                                "memory": mem_summary,
                                "trigger": trig_desc,
                            })

                        t0_dec = time.perf_counter()
                        batch_decisions = self.active_policy.decide_individual_batch(
                            day=day,
                            questions=active_questions,
                            agent_contexts=agent_contexts,
                            shared_situation=shared_sit,
                            job_id=self.job_id,
                            storage_dir=self.storage_dir,
                            rng=self.rng,
                        )
                        self.decision_backend_time_sec += time.perf_counter() - t0_dec
                        q_by_id = {q.id: q for q in active_questions}
                        for ctx in agent_contexts:
                            idx = ctx["agent_idx"]
                            ag_id = ctx["agent_id"]
                            is_symp = symp_idx >= 0 and self.states[idx] == symp_idx
                            dec_map = batch_decisions.get(ag_id, {})
                            for q_id, act in dec_map.items():
                                q_obj = q_by_id.get(q_id)
                                if q_obj is not None:
                                    self._apply_question_effect(q_obj, idx, act, is_symp, vax_available)
                                self.decision_source_counts["decision_model"] += 1
                                self.memory_store.record_event(ag_id, day, "decision_taken", {"question": q_id, "action": act})

                    # 2. Cohort agents -> sampled from cached LLM cohort probabilities (bucket x situation)
                    if len(trig_cohort) > 0:
                        t0_coh = time.perf_counter()
                        occ_map = {0: "none", 1: "service", 2: "manufacturing"}
                        trust_arr = getattr(pop, "trust_authority", pop.trust)

                        # Vectorized grouping by (area_id, is_symp, hh_sick, age_band, occ, has_comorb, trust_band, risk_band)
                        # so SituationBucket and AgentBucket are only instantiated once per unique cohort.
                        trig_aids = pop.area_id[trig_cohort]
                        trig_symp = (self.states[trig_cohort] == symp_idx) if symp_idx >= 0 else np.zeros(len(trig_cohort), dtype=bool)
                        trig_hh_sick = np.isin(pop.household_id[trig_cohort], list(symptomatic_households)) if symptomatic_households else np.zeros(len(trig_cohort), dtype=bool)
                        trig_age_b = self.agent_age_bands[trig_cohort]
                        trig_occ = pop.occupation_class[trig_cohort]
                        trig_comorb = pop.risk_factor_bits[trig_cohort] > 0
                        trig_trust_b = np.where(trust_arr[trig_cohort] < 0.33, "low", np.where(trust_arr[trig_cohort] < 0.67, "medium", "high"))
                        trig_risk_b = np.where(pop.risk_tolerance[trig_cohort] < 0.33, "low", np.where(pop.risk_tolerance[trig_cohort] < 0.67, "medium", "high"))

                        groups: Dict[tuple, List[int]] = {}
                        for pos, idx in enumerate(trig_cohort):
                            gkey = (
                                int(trig_aids[pos]),
                                bool(trig_symp[pos]),
                                bool(trig_hh_sick[pos]),
                                str(trig_age_b[pos]),
                                int(trig_occ[pos]),
                                bool(trig_comorb[pos]),
                                str(trig_trust_b[pos]),
                                str(trig_risk_b[pos]),
                            )
                            grp = groups.get(gkey)
                            if grp is None:
                                groups[gkey] = [int(idx)]
                            else:
                                grp.append(int(idx))

                        group_objects: List[tuple] = []
                        missing_cohort_qs: Dict[str, Dict[str, Any]] = {}
                        missing_meta: Dict[str, tuple] = {}
                        has_client = hasattr(self.active_policy, "client")

                        for gkey, idx_list in groups.items():
                            aid_int, is_s, hh_s, age_s, occ_i, com_b, tr_s, rk_s = gkey
                            sit_b = SituationBucket(
                                health_state_group="symptomatic" if is_s else "susceptible",
                                local_risk_level=str(area_risk_bands[aid_int]),
                                active_measures=",".join(sorted(area_active_measures.get(aid_int, []))) or "none",
                                household_member_sick=hh_s,
                            )
                            ag_b = AgentBucket(
                                age_band=age_s,
                                occupation_class=occ_map.get(occ_i, "service"),
                                has_comorbidity=com_b,
                                trust_band=tr_s,
                                risk_tolerance_band=rk_s,
                            )
                            s_h = sit_b.to_hash()
                            b_h = ag_b.to_hash()
                            idx_arr = np.asarray(idx_list, dtype=np.int32)
                            group_objects.append((idx_arr, is_s, sit_b, ag_b, s_h, b_h))

                            if has_client:
                                for q in active_questions:
                                    c_key = f"{q.id}_{s_h}_{b_h}"
                                    if c_key not in missing_cohort_qs and self.active_policy.cache.get(
                                        self.active_policy.model_name, q.id, s_h, b_h,
                                    ) is None:
                                        opt_names = [opt if isinstance(opt, str) else getattr(opt, "name", str(opt)) for opt in q.options]
                                        missing_cohort_qs[c_key] = {
                                            "type": "choice",
                                            "instructions": (
                                                f"Citizen Cohort: Age={ag_b.age_band}, Occ={ag_b.occupation_class}, "
                                                f"Comorbidity={ag_b.has_comorbidity}, Trust={ag_b.trust_band}, Risk={ag_b.risk_tolerance_band}. "
                                                f"Situation: Health={sit_b.health_state_group}, Risk={sit_b.local_risk_level}, "
                                                f"Measures={sit_b.active_measures}, HH_sick={sit_b.household_member_sick}. "
                                                f"Decision: {q.plain_instructions}"
                                            ),
                                            "options": opt_names,
                                        }
                                        missing_meta[c_key] = (q, s_h, b_h, opt_names)

                        # Batch-fetch all missing cohort probabilities in a single call
                        if missing_cohort_qs and has_client:
                            coh_res = self.active_policy.client.make_decisions(
                                input_context=shared_sit,
                                questions=missing_cohort_qs,
                            )
                            for c_key, (q, s_h, b_h, opt_names) in missing_meta.items():
                                res = coh_res.get(c_key)
                                if res and not res.fallback and res.probabilities:
                                    probs = {opt: float(res.probabilities.get(opt, 1e-4)) for opt in opt_names}
                                    tot = sum(probs.values())
                                    probs = {k: v / tot for k, v in probs.items()}
                                    self.active_policy.cache.put(
                                        self.active_policy.model_name, q.id, s_h, b_h, probs,
                                        fallback=False,
                                    )

                        bucket_probs_cache: Dict[tuple, Dict[str, float]] = {}
                        has_rumor_distort = self.rumor_engine is not None
                        for idx_arr, is_s, sit_b, ag_b, s_h, b_h in group_objects:
                            n_grp = len(idx_arr)
                            for q in active_questions:
                                ck = (q.id, s_h, b_h)
                                base_probs = bucket_probs_cache.get(ck)
                                if base_probs is None:
                                    base_probs = self.active_policy.decide(q, sit_b, ag_b, context=shared_sit)
                                    bucket_probs_cache[ck] = base_probs
                                opts = list(base_probs.keys())
                                if not has_rumor_distort:
                                    # Multinomial cohort sampling (R6-D)
                                    p_vec = np.array([max(0.0, float(base_probs[o])) for o in opts], dtype=np.float64)
                                    p_sum = p_vec.sum()
                                    p_vec = p_vec / p_sum if p_sum > 0 else np.full(len(opts), 1.0 / len(opts))
                                    counts = self.rng.multinomial(n_grp, p_vec)
                                    chosen_opts = np.repeat(np.arange(len(opts)), counts)
                                    self.rng.shuffle(chosen_opts)
                                    for pos_i, opt_i in enumerate(chosen_opts):
                                        self._apply_question_effect(q, int(idx_arr[pos_i]), opts[int(opt_i)], is_s, vax_available)
                                else:
                                    for idx in idx_arr:
                                        eff_probs = self._distort_probs_by_rumor(
                                            q, base_probs,
                                            float(mask_red[idx]), float(iso_red[idx]),
                                            float(vax_red[idx]), float(att_boost[idx]),
                                        )
                                        act = sample_action(eff_probs, self.rng)
                                        self._apply_question_effect(q, int(idx), act, is_s, vax_available)
                                self.decision_source_counts["llm_cohort"] += n_grp
                        self.decision_backend_time_sec += time.perf_counter() - t0_coh

                elif self.effective_mode == "student":
                    t0_dec = time.perf_counter()
                    student_records: List[Dict[str, Any]] = []
                    fatigue_val = float(day) / float(max(1, self.horizon)) * 0.5

                    # If LocalLogprobPolicy (local student LLM) is active, execute it directly via cohort buckets
                    if self.policy_backend == "locallogprob" and self.active_policy is not None:
                        from episwarm.behavior.buckets import AgentBucket, SituationBucket, continuous_to_band
                        from episwarm.ai.gemini_decision import sample_action
                        sorted_measures = {aid: sorted(ms) for aid, ms in area_active_measures.items() if ms}
                        shared_sit = f"Active measures: {sorted_measures}. Risk bands: {list(area_risk_bands)}."
                        for q in self.decision_questions:
                            if q.id == "isolate_symptomatic":
                                q_indices = trig_indices[self.states[trig_indices] == symp_idx] if symp_idx >= 0 else np.empty(0, dtype=np.int32)
                            elif q.id == "vaccination_uptake" and not vax_available:
                                continue
                            else:
                                q_indices = trig_indices
                            if len(q_indices) == 0:
                                continue
                            occ_map = {0: "none", 1: "service", 2: "manufacturing"}
                            for idx in q_indices:
                                ag_id = int(pop.agent_id[idx])
                                aid = int(pop.area_id[idx])
                                is_s = bool(symp_idx >= 0 and self.states[idx] == symp_idx)
                                hh_sick = pop.household_id[idx] in symptomatic_households
                                sit_b = SituationBucket(
                                    health_state_group="symptomatic" if is_s else "susceptible",
                                    local_risk_level=str(area_risk_bands[aid]),
                                    active_measures=",".join(sorted(area_active_measures.get(aid, []))) or "none",
                                    household_member_sick=hh_sick,
                                )
                                ag_b = AgentBucket(
                                    age_band=str(self.agent_age_bands[idx]),
                                    occupation_class=occ_map.get(int(pop.occupation_class[idx]), "service"),
                                    has_comorbidity=bool(pop.risk_factor_bits[idx] > 0),
                                    trust_band=continuous_to_band(float(pop.trust[idx])),
                                    risk_tolerance_band=continuous_to_band(float(pop.risk_tolerance[idx])),
                                )
                                probs = self.active_policy.decide(q, sit_b, ag_b, context=shared_sit)
                                act = sample_action(probs, self.rng)
                                self._apply_question_effect(q, int(idx), act, is_s, vax_available)
                                self.decision_source_counts["student"] += 1
                    else:
                        # Fallback path: CoMixEmpiricalTeacher macro priors + VectorizedStudentEvaluator
                        prior_mask = np.zeros(pop.n_agents, dtype=np.float32)
                        prior_iso = np.zeros(pop.n_agents, dtype=np.float32)
                        prior_work = np.zeros(pop.n_agents, dtype=np.float32)
                        for idx in trig_indices:
                            age = int(pop.age[idx])
                            stringency = float(area_enforcements[pop.area_id[idx]])
                            pm, _ = self.student_teacher.get_macro_prior("wear_mask", age, stringency, fatigue_val)
                            pi, _ = self.student_teacher.get_macro_prior("isolate_symptomatic", age, stringency, fatigue_val)
                            pw, _ = self.student_teacher.get_macro_prior("workplace_attendance", age, stringency, fatigue_val)
                            prior_mask[idx] = pm
                            prior_iso[idx] = pi
                            prior_work[idx] = pw

                        peer_norm = np.full(pop.n_agents, 0.5, dtype=np.float32)
                        fatigue_arr = np.full(pop.n_agents, fatigue_val, dtype=np.float32)
                        rumor_arr = self.rumor_engine.beliefs[0] if (self.rumor_engine is not None and len(self.rumor_engine.beliefs) > 0) else None

                        p_mask_vec = self.student_evaluator.evaluate_vectorized(pop, prior_mask, "wear_mask", peer_norm, fatigue_arr, rumor_arr)
                        p_iso_vec = self.student_evaluator.evaluate_vectorized(pop, prior_iso, "isolate_symptomatic", peer_norm, fatigue_arr, rumor_arr)
                        p_work_vec = self.student_evaluator.evaluate_vectorized(pop, prior_work, "workplace_attendance", peer_norm, fatigue_arr, rumor_arr)

                        for idx in trig_indices:
                            ag_id = int(pop.agent_id[idx])
                            p_mask = float(p_mask_vec[idx])
                            p_iso = float(p_iso_vec[idx])
                            p_work = float(p_work_vec[idx])

                            self.agent_masking[idx] = bool(self.rng.random() < p_mask)
                            self.agent_isolating[idx] = bool(self.rng.random() < p_iso) if (symp_idx >= 0 and self.states[idx] == symp_idx) else False
                            will_attend_work = bool(self.rng.random() < p_work)
                            self.agent_work_avoid[idx] = not will_attend_work
                            self.agent_work_scale[idx] = 1.0 if will_attend_work else 0.0
                            self.decision_source_counts["student"] += 3

                            if self.storage_dir:
                                student_records.append({
                                    "agent_id": ag_id,
                                    "day": day,
                                    "trigger": "vectorized_student_fallback",
                                    "decisions": {
                                        "wear_mask": bool(self.agent_masking[idx]),
                                        "isolate_symptomatic": bool(self.agent_isolating[idx]),
                                        "workplace_attendance": will_attend_work,
                                    },
                                    "backend": "student_comix_vectorized (fallback)",
                                })
                        if self.storage_dir and student_records:
                            log_decisions_batch_to_disk(self.storage_dir, day, student_records)
                    self.decision_backend_time_sec += time.perf_counter() - t0_dec

                elif self.effective_mode == "rule":
                    t0_dec = time.perf_counter()
                    enforces = area_enforcements[pop.area_id[trig_indices]]
                    trusts = pop.trust[trig_indices]
                    risks = pop.risk_tolerance[trig_indices]
                    symps = (self.states[trig_indices] == symp_idx) if symp_idx >= 0 else np.zeros(len(trig_indices), dtype=bool)
                    m_red_t = mask_red[trig_indices]
                    i_red_t = iso_red[trig_indices]
                    a_boost_t = att_boost[trig_indices]
                    v_red_t = vax_red[trig_indices]

                    self.agent_masking[trig_indices] = (
                        (trusts * enforces * (1.0 - m_red_t) > exec_cfg.rule_mask_trust_enforcement_threshold)
                        | (risks * (1.0 + m_red_t) < exec_cfg.rule_mask_risk_tolerance_threshold)
                    )
                    self.agent_isolating[trig_indices] = symps & (
                        (trusts * (1.0 - i_red_t) > exec_cfg.rule_isolation_trust_threshold)
                        | (risks * (1.0 + i_red_t) < exec_cfg.rule_isolation_risk_tolerance_threshold)
                    )
                    work_avoid_mask = (
                        (enforces > exec_cfg.rule_work_avoid_enforcement_threshold)
                        & (trusts * (1.0 - a_boost_t) > exec_cfg.rule_work_avoid_trust_threshold)
                    ) | symps
                    self.agent_work_avoid[trig_indices] = work_avoid_mask
                    self.agent_work_scale[trig_indices] = np.where(work_avoid_mask, 0.5, 1.0)
                    self.agent_community_scale[trig_indices] = np.where(work_avoid_mask, 0.5, 1.0)
                    if vax_available:
                        self.agent_vax_willing[trig_indices] = (trusts * (1.0 - v_red_t) > 0.40)
                    self.decision_source_counts["rule"] += len(trig_indices) * 3

                    if self.storage_dir:
                        log_sample_idx = trig_indices[:2000] if len(trig_indices) > 2000 else trig_indices
                        rule_records = [
                            {
                                "agent_id": int(pop.agent_id[idx]),
                                "day": day,
                                "trigger": "rule_heuristic",
                                "decisions": {
                                    "wear_mask": bool(self.agent_masking[idx]),
                                    "isolate_symptomatic": bool(self.agent_isolating[idx]),
                                    "workplace_attendance": bool(self.agent_work_avoid[idx]),
                                },
                                "backend": "rule_vectorized",
                            }
                            for idx in log_sample_idx
                        ]
                        log_decisions_batch_to_disk(self.storage_dir, day, rule_records)
                    self.decision_backend_time_sec += time.perf_counter() - t0_dec

            for aid in range(n_areas):
                self.prev_area_measures_desc[aid] = ",".join(sorted(area_active_measures[aid]))
            self.prev_area_risk_bands = np.copy(area_risk_bands)

        # B2. Vaccination dose administration & delayed protection (R6-B)
        if vax_available and vax_doses_per_day > 0:
            max_total_vax = int(round(vax_cap * pop.n_agents))
            already_dosed = int(np.sum(self.agent_vax_dose_day >= 0))
            remaining_cap = max(0, max_total_vax - already_dosed)
            doses_today = min(vax_doses_per_day, remaining_cap)
            if doses_today > 0:
                eligible_idx = np.where(self.agent_vax_willing & (self.agent_vax_dose_day < 0))[0]
                if len(eligible_idx) > 0:
                    chosen = eligible_idx if len(eligible_idx) <= doses_today else self.rng.choice(eligible_idx, size=doses_today, replace=False)
                    self.agent_vax_dose_day[chosen] = day
            self.agent_vaccinated = (self.agent_vax_dose_day >= 0) & ((day - self.agent_vax_dose_day) >= vax_delay)
        else:
            self.agent_vaccinated[:] = False

        # C. Healthcare allocation & unserved outcomes
        care_mask = state_graph.needs_care[self.states]
        agent_adverse_probs: Optional[np.ndarray] = None
        if np.any(care_mask):
            care_indices = np.where(care_mask)[0]
            n_care = len(care_indices)
            patient_needs = [state_graph.state_needs[self.states[idx]] for idx in care_indices]
            p_served_ref = np.array([state_graph.get_served_adverse_prob(self.states[idx]) for idx in care_indices], dtype=np.float32)

            if self.unlimited_resources:
                service_levels = np.ones(n_care, dtype=np.float32)
                adverse_probs = p_served_ref
            else:
                service_levels, adverse_probs, unmet_by_cat = self.resource_system.route_and_allocate(
                    patient_areas=pop.area_id[care_indices],
                    resource_needs=patient_needs,
                    self_care=pop.self_care[care_indices],
                    support=pop.support[care_indices],
                    alt_care=pop.alt_care_access[care_indices],
                    unserved_days=self.unserved_days[care_indices],
                    severity_levels=state_graph.severity_level[self.states[care_indices]],
                    p_served_adverse=p_served_ref,
                )
                for cat, cnt in (unmet_by_cat or {}).items():
                    if cat not in self.daily_unmet_demand:
                        self.daily_unmet_demand[cat] = np.zeros(self.horizon, dtype=np.int32)
                    self.daily_unmet_demand[cat][day] = int(cnt)

            unserved_now = service_levels == 0.0
            self.unserved_days[care_indices[unserved_now]] += 1
            self.unserved_days[care_indices[~unserved_now]] = 0

            agent_adverse_probs = np.full(pop.n_agents, getattr(self.disease_pack, "default_adverse_probability", 0.05), dtype=np.float32)
            agent_adverse_probs[care_indices] = adverse_probs

        # D. Evaluate new infections (S -> E) against today's active states BEFORE end-of-day dwell countdown
        effective_isolating = self.agent_isolating & self.ever_isolates
        if exec_cfg.symptom_onset_to_isolation_delay_days > 0.0:
            delay_mask = (self.symptom_onset_day >= 0) & ((day - self.symptom_onset_day) < exec_cfg.symptom_onset_to_isolation_delay_days)
            effective_isolating &= ~delay_mask
        if exec_cfg.household_isolation_leakage > 0.0 and np.any(effective_isolating):
            effective_isolating &= (self.rng.random(pop.n_agents) >= exec_cfg.household_isolation_leakage)
        if getattr(self.scenario_pack.seeding, "seeds_exempt_from_behavior", False) and np.any(self.seed_agent_mask):
            self.agent_masking[self.seed_agent_mask] = False
            effective_isolating[self.seed_agent_mask] = False
            self.agent_work_scale[self.seed_agent_mask] = 1.0
            self.agent_community_scale[self.seed_agent_mask] = 1.0
        cal_mults = self.calendar_schedule.get_layer_multipliers(day) if self.calendar_schedule is not None else None
        newly_infected = evaluate_daily_infections(
            pop,
            state_graph,
            self.states,
            self.calib_beta,
            self.layer_matrices,
            layer_scalings,
            self.individual_k,
            self.rng,
            susceptibility_multipliers=self.susceptibility_mult,
            area_crowding_multipliers=self.area_crowding,
            agent_age_bands=self.agent_age_bands_int,
            agent_masking=self.agent_masking if self.effective_enable_behavior else None,
            agent_vaccinated=self.agent_vaccinated if self.effective_enable_behavior else None,
            agent_isolating=effective_isolating if self.effective_enable_behavior else None,
            agent_work_scale=self.agent_work_scale if self.effective_enable_behavior else None,
            agent_community_scale=self.agent_community_scale if self.effective_enable_behavior else None,
            mask_inward_efficacy=self.disease_pack.transmission.mask_inward_efficacy,
            mask_outward_efficacy=self.disease_pack.transmission.mask_outward_efficacy,
            vaccine_efficacy_acquisition=self.disease_pack.transmission.vaccine_efficacy_acquisition,
            compliance_acquisition_reduction=exec_cfg.compliance_acquisition_reduction,
            age_band_labels=self.age_bands,
            contact_network=self.contact_network,
            calendar_multipliers=cal_mults,
        )

        # E. End-of-day dwell time countdown & state transitions for previously active states
        non_absorbing = ~state_graph.is_absorbing[self.states] & (self.states != state_graph.idx_S)
        self.dwell_remaining[non_absorbing] -= 1.0
        expired_mask = non_absorbing & (self.dwell_remaining <= 0.0)

        if np.any(expired_mask):
            expired_indices = np.where(expired_mask)[0]
            expired_states = self.states[expired_indices].copy()
            for s_idx in np.unique(expired_states):
                group_mask = expired_indices[expired_states == s_idx]
                adv_override = agent_adverse_probs[group_mask] if agent_adverse_probs is not None else None
                next_st, new_dwell = state_graph.resolve_next_state(
                    s_idx,
                    self.agent_age_bands[group_mask],
                    pop.comorbidity_multiplier[group_mask],
                    self.rng,
                    vulnerability_odds=self.severity_odds[group_mask],
                    adverse_prob_override=adv_override,
                )
                self.states[group_mask] = next_st
                self.dwell_remaining[group_mask] = new_dwell

                if state_graph.idx_symp >= 0:
                    newly_symp = group_mask[next_st == state_graph.idx_symp]
                    if len(newly_symp) > 0:
                        self.symptom_onset_day[newly_symp] = day
                    self.daily_incident_symptomatic[day] += int(len(newly_symp))
                self.daily_incident_hospitalized[day] += int(np.sum(state_graph.needs_bed[next_st] == 1))
                self.daily_incident_icu[day] += int(np.sum(state_graph.needs_bed[next_st] == 3))
                if state_graph.idx_D >= 0:
                    self.daily_incident_deaths[day] += int(np.sum(next_st == state_graph.idx_D))

        # Apply newly infected S -> E transitions after dwell countdown so new exposures start with full dwell
        if np.any(newly_infected):
            n_new = int(np.sum(newly_infected))
            self.states[newly_infected] = state_graph.idx_E
            self.dwell_remaining[newly_infected] = state_graph.sample_state_dwell_time(
                state_graph.idx_E, n_new, self.rng
            )
            inf_areas = pop.area_id[newly_infected]
            counts_by_aid = np.bincount(inf_areas, minlength=n_areas)
            self.daily_area_infections[day, :] = counts_by_aid[:n_areas]

        # F. Record daily telemetry
        self.daily_state_counts[day, :] = np.bincount(self.states, minlength=self.n_states)[: self.n_states]
        inf_mask = state_graph.is_infectious[self.states]
        if np.any(inf_mask):
            self.daily_area_active_infections[day, :] = np.bincount(pop.area_id[inf_mask], minlength=n_areas)[:n_areas]
        self.daily_hospital_demand[day] = int(np.sum(state_graph.needs_bed[self.states] == 1))
        self.daily_icu_demand[day] = int(np.sum(state_graph.needs_bed[self.states] == 3))

        if self.sampled_agent_ids is not None:
            st_names = state_graph.state_names
            self.daily_sampled_states[day] = [
                st_names[int(self.states[aid])] if int(self.states[aid]) < len(st_names) else st_names[0]
                for aid in self.sampled_agent_ids
            ]

        if self.step_callback is not None:
            symp_idx = state_graph.idx_symp
            symp_c = int(np.sum(self.states == symp_idx)) if symp_idx >= 0 else int(np.sum(inf_mask))
            self.step_callback(day, self.horizon, {
                "active_infected": symp_c,
                "llm_calls": getattr(self.active_policy, "model_calls_count", 0),
                "cache_hits": getattr(self.active_policy, "cache_hits_count", 0),
                "fallbacks": getattr(self.active_policy, "fallback_count", 0),
            })

    def advance(
        self,
        n_days: Optional[int] = None,
        pause_at_day: Optional[int] = None,
        save_checkpoint: bool = True,
    ) -> SimulationResults:
        """Advance the simulation by n_days (or to completion if n_days is None)."""
        if n_days is None and pause_at_day is None:
            target_end = self.horizon
        elif pause_at_day is not None:
            target_end = min(self.horizon, pause_at_day)
        else:
            target_end = min(self.horizon, self.next_day + int(n_days or 1))

        is_paused = False
        for day in range(self.next_day, target_end):
            self._step_one_day(day)
            self.current_day = day
            self.next_day = day + 1
            if pause_at_day is not None and day >= (pause_at_day - 1):
                is_paused = True
                self.event_logs.append(f"Day {day}: Simulation paused by user at Day {day}.")
                break

        if self.next_day >= self.horizon:
            is_paused = False
            self.event_logs.append(f"Day {self.horizon - 1}: Outbreak simulation completed over {self.horizon} days.")

        checkpoint_obj = self.build_checkpoint(self.current_day) if save_checkpoint else None
        return self.build_results(is_paused=is_paused, checkpoint=checkpoint_obj)

    def build_results(
        self,
        is_paused: bool = False,
        checkpoint: Optional[SimulationCheckpoint] = None,
    ) -> SimulationResults:
        sim_horizon = max(1, self.current_day + 1)

        # Restore baseline compliance on completion if running batch
        if self.next_day >= self.horizon:
            self.pop.compliance = self.saved_compliance

        init_s = self.pop.n_agents - self.n_seed
        final_s = int(self.daily_state_counts[sim_horizon - 1, self.state_graph.idx_S])
        total_infections = max(0, init_s - final_s) + self.n_seed
        attack_rate = total_infections / float(self.pop.n_agents)

        total_deaths = 0
        if self.state_graph.idx_D >= 0:
            total_deaths = int(self.daily_state_counts[sim_horizon - 1, self.state_graph.idx_D])

        total_overflow_deaths = 0
        if self.compute_attributable_overflow and not self.unlimited_resources and self.next_day >= self.horizon:
            from episwarm.engine.sim import run_simulation
            unlim_run = run_simulation(
                self.pop,
                self.disease_pack,
                self.scenario_pack,
                contacts_df=self.contacts_df,
                layer_weights=self.layer_weights,
                resources_df=self.resources_df,
                environment_df=self.environment_df,
                areas_df=self.areas_df,
                behavior_pack=self.behavior_pack,
                enable_rumor=self.enable_rumor,
                policy=self.active_policy,
                enable_behavior=self.effective_enable_behavior,
                unlimited_resources=True,
                compute_attributable_overflow=False,
            )
            total_overflow_deaths = max(0, total_deaths - unlim_run.total_deaths)

        fb_rate = self.active_policy.fallback_rate if (self.effective_enable_behavior and self.active_policy is not None) else 0.0
        tot_queries = getattr(self.active_policy, "total_queries", 0) if self.active_policy else 0
        fb_count = getattr(self.active_policy, "fallback_count", 0) if self.active_policy else 0
        c_hits = getattr(getattr(self.active_policy, "cache", None), "hits", 0)

        self.decision_source_counts["cache_hit"] = max(self.decision_source_counts.get("cache_hit", 0), c_hits)
        self.decision_source_counts["degraded"] = max(self.decision_source_counts.get("degraded", 0), fb_count)

        if sum(self.decision_source_counts.values()) == 0 and tot_queries > 0:
            if "decision_model" in self.policy_backend:
                self.decision_source_counts["decision_model"] = max(0, tot_queries - fb_count - c_hits)
            elif "student" in self.policy_backend:
                self.decision_source_counts["student"] = max(0, tot_queries - fb_count)
            elif "rule" in self.policy_backend:
                self.decision_source_counts["rule"] = tot_queries
            elif self.policy_backend != "none":
                self.decision_source_counts[self.policy_backend] = tot_queries

        total_runtime_sec = max(0.001, time.perf_counter() - self.t_sim_start)
        manifest = {
            "timestamp": time.time(),
            "runtime_sec": round(total_runtime_sec, 3),
            "decision_backend_time_sec": round(self.decision_backend_time_sec, 3),
            "decision_backend_share_pct": round(min(100.0, (self.decision_backend_time_sec / total_runtime_sec) * 100.0), 1),
            "random_seed": self.scenario_pack.random_seed,
            "n_agents": self.pop.n_agents,
            "calibrated_beta": self.calib_beta,
            "target_r0": self.target_r0,
            "policy_backend": self.policy_backend,
            "policy_fallback_rate": fb_rate,
            "decision_counts": dict(self.decision_source_counts),
            "degraded_count": self.decision_source_counts.get("degraded", 0),
            "cache_hits": self.decision_source_counts.get("cache_hit", 0),
            "allow_degrade": self.allow_degrade,
            "disease_id": self.disease_pack.name,
            "scenario_id": self.scenario_pack.name,
            "behavior_id": self.behavior_pack.name if self.behavior_pack is not None else "none",
            "horizon_days": self.horizon,
            "layer_weights": dict(self.layer_weights),
            "interventions": [iv.model_dump() for iv in self.scenario_pack.interventions],
            "enable_rumor": self.enable_rumor,
            "unlimited_resources": self.unlimited_resources,
            "config_provenance": dict(self.config_provenance),
            "provenance_flags": ["synthetic" if "synthetic" in self.disease_pack.provenance.status else "assumed"],
        }

        return SimulationResults(
            run_id=f"run_{int(time.time() * 1000)}",
            scenario_name=self.scenario_pack.name,
            disease_name=self.disease_pack.name,
            horizon_days=sim_horizon,
            n_agents=self.pop.n_agents,
            sampling_ratio=self.pop.sampling_ratio,
            calibrated_beta=self.calib_beta,
            target_r0=self.target_r0,
            empirical_r0=self.empirical_r0,
            daily_state_counts=self.daily_state_counts[:sim_horizon],
            state_names=self.state_graph.state_names,
            daily_area_infections=self.daily_area_infections[:sim_horizon],
            daily_hospital_demand=self.daily_hospital_demand[:sim_horizon],
            daily_icu_demand=self.daily_icu_demand[:sim_horizon],
            total_infections=total_infections,
            total_deaths=total_deaths,
            attack_rate=attack_rate,
            overflow_deaths=total_overflow_deaths,
            daily_unmet_demand={k: v[:sim_horizon] for k, v in self.daily_unmet_demand.items()},
            daily_mean_compliance=self.daily_mean_compliance[:sim_horizon],
            daily_rumor_beliefs={k: v[:sim_horizon] for k, v in self.daily_rumor_beliefs.items()},
            daily_incident_symptomatic=self.daily_incident_symptomatic[:sim_horizon],
            daily_incident_hospitalized=self.daily_incident_hospitalized[:sim_horizon],
            daily_incident_icu=self.daily_incident_icu[:sim_horizon],
            daily_incident_deaths=self.daily_incident_deaths[:sim_horizon],
            manifest=manifest,
            is_paused=is_paused,
            current_day=self.current_day,
            checkpoint=checkpoint,
            event_logs=self.event_logs,
            daily_area_active_infections=self.daily_area_active_infections[:sim_horizon],
            daily_area_mean_compliance=self.daily_area_mean_compliance[:sim_horizon],
            daily_sampled_states=self.daily_sampled_states,
        )
