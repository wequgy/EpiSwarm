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
    ):
        self.t_sim_start = time.perf_counter()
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
        self.target_r0 = disease_pack.transmission.r0 or 2.5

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
        )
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

        self.deep_agents = np.arange(min(deep_agent_count, pop.n_agents), dtype=np.int32)
        self.student_teacher = CoMixEmpiricalTeacher() if self.effective_mode == "student" else None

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

        self.decision_questions = (
            behavior_pack.questions
            if behavior_pack and behavior_pack.questions
            else [
                DecisionQuestion(id="wear_mask", type="noul", options=["yes", "no"], plain_instructions="Decide whether to wear a mask in public venues."),
                DecisionQuestion(id="isolate_symptomatic", type="noul", options=["yes", "no"], plain_instructions="Decide whether to isolate at home when symptomatic."),
                DecisionQuestion(id="workplace_attendance", type="choice", options=["usual", "reduced", "avoid"], plain_instructions="Decide whether to attend workplace as usual, reduced, or avoid."),
                DecisionQuestion(id="accept_vaccine", type="noul", options=["yes", "no"], plain_instructions="Decide whether to accept vaccination if offered."),
            ]
        )

        # Agent action & state arrays
        self.agent_masking = np.zeros(pop.n_agents, dtype=bool)
        self.agent_isolating = np.zeros(pop.n_agents, dtype=bool)
        self.agent_work_avoid = np.zeros(pop.n_agents, dtype=bool)
        self.agent_vaccinated = np.zeros(pop.n_agents, dtype=bool)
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
                seed_chosen_list = []
                for aid_str, count in area_seeds.items():
                    if aid_str in pop.area_id_to_int and count > 0:
                        aid_int = pop.area_id_to_int[aid_str]
                        el = np.where(pop.area_id == aid_int)[0]
                        if len(el) > 0:
                            chosen_el = self.rng.choice(el, size=min(len(el), count), replace=False)
                            seed_chosen_list.extend(chosen_el)
                seed_chosen = np.array(seed_chosen_list, dtype=np.int32) if seed_chosen_list else np.empty(0, dtype=np.int32)
            elif seeding.area_id and seeding.area_id in pop.area_id_to_int:
                target_aid_int = pop.area_id_to_int[seeding.area_id]
                eligible = np.where(pop.area_id == target_aid_int)[0]
                n_seed = min(len(eligible), seeding.initial_cases_per_area)
                seed_chosen = self.rng.choice(eligible, size=n_seed, replace=False)
            else:
                eligible = np.arange(pop.n_agents)
                n_seed = min(len(eligible), seeding.initial_cases_per_area)
                seed_chosen = self.rng.choice(eligible, size=n_seed, replace=False)

            if len(seed_chosen) > 0:
                self.states[seed_chosen] = seeded_state_idx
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

    @property
    def is_completed(self) -> bool:
        return self.next_day >= self.horizon

    def inject_intervention(self, action: InterventionAction) -> None:
        self.scenario_pack.interventions.append(action)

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
        )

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

        if self.rumor_engine and self.compliance_engine:
            rumor_tele = self.rumor_engine.step_day(day, active_corrections, self.rng)
            for tid, stat in rumor_tele.items():
                if tid in self.daily_rumor_beliefs:
                    self.daily_rumor_beliefs[tid][day] = stat["mean_belief"]

            pop.compliance = self.compliance_engine.step_day(
                area_enforcements, area_rates.astype(np.float32), self.rumor_engine.beliefs
            )
            self.daily_mean_compliance[day] = float(np.mean(pop.compliance))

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
                            questions=self.decision_questions,
                            agent_contexts=agent_contexts,
                            shared_situation=shared_sit,
                            job_id=self.job_id,
                            storage_dir=self.storage_dir,
                            rng=self.rng,
                        )
                        self.decision_backend_time_sec += time.perf_counter() - t0_dec
                        for ctx in agent_contexts:
                            idx = ctx["agent_idx"]
                            ag_id = ctx["agent_id"]
                            dec_map = batch_decisions.get(ag_id, {})
                            for q_id, act in dec_map.items():
                                if q_id == "wear_mask":
                                    self.agent_masking[idx] = act == "yes"
                                elif q_id == "isolate_symptomatic":
                                    self.agent_isolating[idx] = (act == "yes") if (symp_idx >= 0 and self.states[idx] == symp_idx) else False
                                elif q_id == "workplace_attendance":
                                    self.agent_work_avoid[idx] = act in ("avoid", "reduced")
                                elif q_id == "accept_vaccine":
                                    self.agent_vaccinated[idx] = act == "yes"
                                self.decision_source_counts["decision_model"] += 1
                                self.memory_store.record_event(ag_id, day, "decision_taken", {"question": q_id, "action": act})

                    # 2. Cohort agents -> sampled from cached LLM cohort probabilities (bucket x situation)
                    if len(trig_cohort) > 0:
                        t0_coh = time.perf_counter()
                        occ_map = {0: "none", 1: "service", 2: "manufacturing"}
                        trust_arr = getattr(pop, "trust_authority", pop.trust)

                        # Deduplicate unique (sit_b, ag_b) pairs across triggered cohort agents
                        agent_bs = []
                        missing_cohort_qs: Dict[str, Dict[str, Any]] = {}
                        missing_meta: Dict[str, tuple] = {}

                        for idx in trig_cohort:
                            aid_int = int(pop.area_id[idx])
                            h_grp = "symptomatic" if (symp_idx >= 0 and self.states[idx] == symp_idx) else "susceptible"
                            sit_b = SituationBucket(
                                health_state_group=h_grp,
                                local_risk_level=str(area_risk_bands[aid_int]),
                                active_measures=",".join(sorted(area_active_measures.get(aid_int, []))) or "none",
                                household_member_sick=bool(pop.household_id[idx] in symptomatic_households),
                            )
                            ag_b = AgentBucket(
                                age_band=str(self.agent_age_bands[idx]),
                                occupation_class=occ_map.get(int(pop.occupation_class[idx]), "service"),
                                has_comorbidity=bool(pop.risk_factor_bits[idx] > 0),
                                trust_band=continuous_to_band(float(trust_arr[idx])),
                                risk_tolerance_band=continuous_to_band(float(pop.risk_tolerance[idx])),
                            )
                            agent_bs.append((idx, sit_b, ag_b))

                            if hasattr(self.active_policy, "client"):
                                s_h = sit_b.to_hash()
                                b_h = ag_b.to_hash()
                                for q in self.decision_questions:
                                    c_key = f"{q.id}_{s_h}_{b_h}"
                                    if c_key not in missing_cohort_qs and self.active_policy.cache.get(
                                        self.active_policy.model_name, q.id, s_h, b_h,
                                        source=DecisionSource.LLM_INDIVIDUAL.value,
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
                        if missing_cohort_qs and hasattr(self.active_policy, "client"):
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
                                        source=DecisionSource.LLM_INDIVIDUAL.value, fallback=False,
                                    )

                        for idx, sit_b, ag_b in agent_bs:
                            for q in self.decision_questions:
                                probs = self.active_policy.decide(q, sit_b, ag_b, context=shared_sit)
                                act = sample_action(probs, self.rng)
                                if q.id == "wear_mask":
                                    self.agent_masking[idx] = act == "yes"
                                elif q.id == "isolate_symptomatic":
                                    self.agent_isolating[idx] = (act == "yes") if (symp_idx >= 0 and self.states[idx] == symp_idx) else False
                                elif q.id == "workplace_attendance":
                                    self.agent_work_avoid[idx] = act in ("avoid", "reduced")
                                elif q.id == "accept_vaccine":
                                    self.agent_vaccinated[idx] = act == "yes"
                                self.decision_source_counts["llm_cohort"] += 1
                        self.decision_backend_time_sec += time.perf_counter() - t0_coh

                elif self.effective_mode == "student":
                    t0_dec = time.perf_counter()
                    student_records: List[Dict[str, Any]] = []
                    for idx in trig_indices:
                        ag_id = int(pop.agent_id[idx])
                        age = int(pop.age[idx])
                        stringency = float(area_enforcements[pop.area_id[idx]])
                        fatigue = float(day) / float(max(1, self.horizon)) * 0.5
                        p_mask, _ = self.student_teacher.get_macro_prior("wear_mask", age, stringency, fatigue)
                        p_iso, _ = self.student_teacher.get_macro_prior("isolate_symptomatic", age, stringency, fatigue)
                        p_work, _ = self.student_teacher.get_macro_prior("workplace_attendance", age, stringency, fatigue)

                        self.agent_masking[idx] = bool(self.rng.random() < p_mask)
                        self.agent_isolating[idx] = bool(self.rng.random() < p_iso) if (symp_idx >= 0 and self.states[idx] == symp_idx) else False
                        self.agent_work_avoid[idx] = bool(self.rng.random() < p_work)
                        self.decision_source_counts["student"] += 3

                        if self.storage_dir:
                            student_records.append({
                                "agent_id": ag_id,
                                "day": day,
                                "trigger": "empirical_student",
                                "decisions": {
                                    "wear_mask": bool(self.agent_masking[idx]),
                                    "isolate_symptomatic": bool(self.agent_isolating[idx]),
                                    "workplace_attendance": bool(self.agent_work_avoid[idx]),
                                },
                                "backend": "student_comix_zenodo_4677018",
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

                    self.agent_masking[trig_indices] = (trusts * enforces > 0.35) | (risks < 0.35)
                    self.agent_isolating[trig_indices] = symps & ((trusts > 0.35) | (risks < 0.65))
                    self.agent_work_avoid[trig_indices] = ((enforces > 0.5) & (trusts > 0.4)) | symps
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
                service_levels, adverse_probs, _ = self.resource_system.route_and_allocate(
                    patient_areas=pop.area_id[care_indices],
                    resource_needs=patient_needs,
                    self_care=pop.self_care[care_indices],
                    support=pop.support[care_indices],
                    alt_care=pop.alt_care_access[care_indices],
                    unserved_days=self.unserved_days[care_indices],
                    severity_levels=state_graph.severity_level[self.states[care_indices]],
                    p_served_adverse=p_served_ref,
                )

            unserved_now = service_levels == 0.0
            self.unserved_days[care_indices[unserved_now]] += 1
            self.unserved_days[care_indices[~unserved_now]] = 0

            agent_adverse_probs = np.full(pop.n_agents, getattr(self.disease_pack, "default_adverse_probability", 0.05), dtype=np.float32)
            agent_adverse_probs[care_indices] = adverse_probs

        # D. Dwell time countdown & state transitions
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
                    self.daily_incident_symptomatic[day] += int(np.sum(next_st == state_graph.idx_symp))
                self.daily_incident_hospitalized[day] += int(np.sum(state_graph.needs_bed[next_st] == 1))
                self.daily_incident_icu[day] += int(np.sum(state_graph.needs_bed[next_st] == 3))
                if state_graph.idx_D >= 0:
                    self.daily_incident_deaths[day] += int(np.sum(next_st == state_graph.idx_D))

        # E. Evaluate new infections (S -> E)
        effective_isolating = self.agent_isolating.copy()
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
            mask_inward_efficacy=self.disease_pack.transmission.mask_inward_efficacy,
            mask_outward_efficacy=self.disease_pack.transmission.mask_outward_efficacy,
            vaccine_efficacy_acquisition=self.disease_pack.transmission.vaccine_efficacy_acquisition,
            compliance_acquisition_reduction=exec_cfg.compliance_acquisition_reduction,
            age_band_labels=self.age_bands,
            contact_network=self.contact_network,
            calendar_multipliers=cal_mults,
        )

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
