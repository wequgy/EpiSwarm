"""LiveRun session manager, honest frame emission, and append-only JSONL store (Phase R5-B)."""

from __future__ import annotations

import json
import os
import tempfile
import pickle
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from episwarm.engine.session import SimulationSession
from episwarm.engine.sim import SimulationCheckpoint, SimulationResults
from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import InterventionAction, ScenarioPack
from episwarm.population.build import PopulationSoA
from episwarm.service.config import RUNS_DIR
from episwarm.service.day_journal import DayCommitError, RunDayJournal


class LiveDayFrame(BaseModel):
    """Structured daily telemetry frame emitted to viewers and persisted to frames.jsonl."""

    job_id: str
    day: int
    date_iso: Optional[str] = None
    execution_state: str = Field(
        default="running",
        description="preparing | running | paused | completed | failed | stopped | backend_error",
    )
    global_counts: Dict[str, int] = Field(default_factory=dict)
    area_metrics: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    hospital_status: Optional[Dict[str, Dict[str, Any]]] = None
    active_infectious_agents: Optional[int] = None
    exposure_growth_ratio: Optional[float] = None
    exposure_window_days: Optional[int] = None
    effective_r: Optional[float] = None
    effective_r_status: str = "unavailable"
    cumulative_deaths: int = 0
    active_measures: List[str] = Field(default_factory=list)
    narrative_events: List[Dict[str, str]] = Field(default_factory=list)
    commuter_flows: List[Dict[str, Any]] = Field(default_factory=list)
    sampled_agents: List[Dict[str, Any]] = Field(default_factory=list)
    wall_time_sec: float = 0.0
    agent_days_per_sec: float = 0.0
    decisions_per_sec: float = 0.0
    backend_status: str = "rule"
    decision_sources: Dict[str, Any] = Field(default_factory=dict)
    region_loaded: str = ""
    region_requested: str = ""
    pack_status: str = "synthetic"
    synthetic: bool = True


class LiveRun:
    """Manages persistent SimulationSession stepping, checkpoints, and append-only frame storage."""

    def __init__(
        self,
        job_id: str,
        pop: PopulationSoA,
        disease_pack: DiseasePack,
        scenario_pack: ScenarioPack,
        behavior_pack: Optional[BehaviorPack] = None,
        behavior_mode: str = "rule",
        allow_degrade: bool = False,
        enable_rumor: bool = True,
        deep_agent_count: int = 500,
        max_llm_calls_per_day: Optional[int] = None,
        storage_dir: Optional[Path] = None,
        region_dir: str = "regions/example_synthetic",
        region_requested: Optional[str] = None,
        region_loaded: Optional[str] = None,
        pack_status: Optional[str] = None,
        synthetic: Optional[bool] = None,
        checkpoint_interval_days: int = 5,
        config_provenance: Optional[Dict[str, Any]] = None,
    ):
        self.job_id = job_id
        self.config_provenance = config_provenance or {}
        self.pop = pop
        self.region_dir = Path(region_dir)
        self.region_loaded = region_loaded or self.region_dir.name
        self.region_requested = region_requested or self.region_loaded
        if pack_status is None or synthetic is None:
            from episwarm.packs.completeness import get_region_status
            ps, is_syn = get_region_status(self.region_dir)
            self.pack_status = pack_status or ps
            self.synthetic = is_syn if synthetic is None else synthetic
        else:
            self.pack_status = pack_status
            self.synthetic = synthetic
        self.disease_pack = disease_pack
        self.scenario_pack = scenario_pack.model_copy(deep=True)
        self.behavior_pack = behavior_pack
        self.behavior_mode = behavior_mode
        self.allow_degrade = allow_degrade
        self.enable_rumor = enable_rumor
        self.deep_agent_count = deep_agent_count
        self.max_llm_calls_per_day = max_llm_calls_per_day
        self.checkpoint_interval_days = max(1, checkpoint_interval_days)
        self.storage_dir = Path(storage_dir or RUNS_DIR) / job_id
        self.storage_dir.mkdir(parents=True, exist_ok=True)

        start_date_str = getattr(self.scenario_pack, "start_date", None)
        self.base_date: Optional[datetime] = (
            datetime.fromisoformat(str(start_date_str)) if start_date_str else None
        )

        self.current_day: int = -1
        self.horizon_days: int = self.scenario_pack.horizon_days
        self.is_paused: bool = False
        self.is_completed: bool = False

        self.checkpoint: Optional[SimulationCheckpoint] = None
        self.frames: List[LiveDayFrame] = []
        self.injected_actions: List[Dict[str, Any]] = []
        self._daily_new_infections_history: List[int] = []

        # Subsample up to 250 representative agents for live visual animation
        sample_size = min(pop.n_agents, 250)
        rng = np.random.default_rng(42)
        self.sampled_agent_ids = rng.choice(pop.n_agents, size=sample_size, replace=False)

        # Load region capacity & OD tables once
        self._capacity_by_category = self._load_region_capacity()
        self._commute_od = self._load_commute_od()

        self._exposure_window_days = 5

        # Persistence files
        self.frames_jsonl_file = self.storage_dir / "frames.jsonl"
        self.frames_index_file = self.storage_dir / "frames_index.json"
        self.frames_file = self.storage_dir / "frames.json"
        self.checkpoint_file = self.storage_dir / "latest_checkpoint.pkl"

        self.journal = None
        self._journal_generation = None
        self._checkpoint_bytes = None
        digest = self.config_provenance.get("execution_sha256")
        journal_path = self.storage_dir / RunDayJournal.FILE_NAME
        has_legacy = self.frames_jsonl_file.exists() or self.frames_file.exists() or self.checkpoint_file.exists()
        if journal_path.exists() or (digest and not has_legacy):
            if not digest:
                raise DayCommitError("The existing day journal requires its execution manifest")
            self.journal = RunDayJournal(self.storage_dir, self.job_id, digest)
            self._journal_generation = self.journal.claim()
            artifacts, checkpoint_blob = self.journal.recover()
            self.frames = [LiveDayFrame.model_validate_json(frame) for frame in artifacts]
            if checkpoint_blob is not None:
                loaded = pickle.loads(checkpoint_blob)
                if not isinstance(loaded, SimulationCheckpoint) or not self.frames or self.frames[-1].day != loaded.day:
                    raise DayCommitError("Committed checkpoint and frame day do not agree")
                self.checkpoint = loaded
                self._checkpoint_bytes = checkpoint_blob
                self.current_day = loaded.day

        if self.journal is None and self.frames_jsonl_file.exists():
            try:
                with open(self.frames_jsonl_file, "r", encoding="utf-8") as f:
                    self.frames = [LiveDayFrame.model_validate_json(line) for line in f if line.strip()]
                if self.frames:
                    self.current_day = self.frames[-1].day
            except Exception as exc:
                raise ValueError(f"Cannot recover recorded state for {self.job_id}") from exc
        elif self.journal is None and self.frames_file.exists():
            try:
                with open(self.frames_file, "r", encoding="utf-8") as f:
                    f_data = json.load(f)
                self.frames = [LiveDayFrame.model_validate(item) for item in f_data]
                if self.frames:
                    self.current_day = self.frames[-1].day
            except Exception as exc:
                raise ValueError(f"Cannot recover recorded state for {self.job_id}") from exc

        if self.frames:
            days = [frame.day for frame in self.frames]
            if days != list(range(days[0], days[-1] + 1)) or any(frame.job_id != self.job_id for frame in self.frames):
                raise ValueError(f"Invalid frame identity or sequence for {self.job_id}")
            self._daily_new_infections_history = [
                sum(m.get("new_infections_today", 0) for m in frame.area_metrics.values())
                for frame in self.frames
            ]

        if self.journal is None and self.checkpoint_file.exists():
            try:
                with open(self.checkpoint_file, "rb") as f:
                    self.checkpoint = pickle.load(f)
                if not isinstance(self.checkpoint, SimulationCheckpoint):
                    raise ValueError("Invalid checkpoint type")
                if self.frames and self.current_day != self.checkpoint.day:
                    raise ValueError("Checkpoint and frame log end on different days")
                self.current_day = self.checkpoint.day
            except Exception as exc:
                raise ValueError(f"Cannot recover recorded state for {self.job_id}") from exc

        if self.frames and self.current_day < self.horizon_days - 1 and self.checkpoint is None:
            raise ValueError(f"Cannot recover unfinished run {self.job_id} without a checkpoint")

        if self.current_day >= self.horizon_days - 1:
            self.is_completed = True

        # Initialize persistent SimulationSession (one-time setup)
        self.session: Optional[SimulationSession] = None
        if not self.is_completed or self.journal is not None:
            self.session = self._create_session(
                checkpoint=pickle.loads(self._checkpoint_bytes) if self._checkpoint_bytes else self.checkpoint
            )
        if self.journal is not None and self._checkpoint_bytes is None:
            self._checkpoint_bytes = pickle.dumps(self.session.build_checkpoint(-1), protocol=pickle.HIGHEST_PROTOCOL)

    def _create_session(self, checkpoint: Optional[SimulationCheckpoint] = None) -> SimulationSession:
        from episwarm.engine.resources import RegionalResourceSystem
        resources_df = RegionalResourceSystem.compile_capacity_to_resources_df(self.region_dir)
        areas_df = None
        areas_path = self.region_dir / "areas.csv"
        if areas_path.exists():
            try:
                areas_df = pd.read_csv(areas_path)
            except Exception:
                pass
        contacts_df = None
        contacts_path = self.region_dir / "contacts.csv"
        if contacts_path.exists():
            try:
                contacts_df = pd.read_csv(contacts_path)
            except Exception:
                pass

        has_capacity = self._load_region_capacity() is not None
        return SimulationSession(
            pop=self.pop,
            disease_pack=self.disease_pack,
            scenario_pack=self.scenario_pack,
            contacts_df=contacts_df,
            resources_df=resources_df,
            areas_df=areas_df,
            behavior_pack=self.behavior_pack,
            enable_rumor=self.enable_rumor,
            behavior_mode=self.behavior_mode,
            allow_degrade=self.allow_degrade,
            compute_attributable_overflow=has_capacity,
            checkpoint=checkpoint,
            storage_dir=self.storage_dir,
            job_id=self.job_id,
            deep_agent_count=self.deep_agent_count,
            max_llm_calls_per_day=self.max_llm_calls_per_day,
            sampled_agent_ids=self.sampled_agent_ids,
            config_provenance=self.config_provenance,
        )

    def _load_region_capacity(self) -> Optional[Dict[str, int]]:
        cap_path = self.region_dir / "capacity.csv"
        if cap_path.exists():
            try:
                df = pd.read_csv(cap_path)
                if not df.empty and "category" in df.columns and "nominal" in df.columns:
                    acute = int(df[df["category"].astype(str).str.lower().isin(["general", "acute", "bed"])]["nominal"].sum())
                    icu = int(df[df["category"].astype(str).str.lower().isin(["icu", "critical", "support"])]["nominal"].sum())
                    return {"acute_capacity": acute, "icu_capacity": icu}
            except Exception:
                pass
        res_path = self.region_dir / "resources.csv"
        if res_path.exists():
            try:
                df = pd.read_csv(res_path)
                if not df.empty and "resource_id" in df.columns and "nominal" in df.columns:
                    acute = int(df[df["resource_id"].astype(str).str.contains("bed|general|acute", case=False, na=False)]["nominal"].sum())
                    icu = int(df[df["resource_id"].astype(str).str.contains("icu|support|vent", case=False, na=False)]["nominal"].sum())
                    return {"acute_capacity": acute, "icu_capacity": icu}
            except Exception:
                pass
        return None

    def _load_commute_od(self) -> List[Dict[str, Any]]:
        od_path = self.region_dir / "commute_od.csv"
        if od_path.exists():
            try:
                df = pd.read_csv(od_path)
                if not df.empty and {"from_area", "to_area", "share"}.issubset(df.columns):
                    flows = []
                    for _, row in df.iterrows():
                        f_a = str(row["from_area"])
                        t_a = str(row["to_area"])
                        if f_a != t_a:
                            flows.append({"from": f_a, "to": t_a, "share": float(row["share"])})
                    if flows:
                        return sorted(flows, key=lambda x: x["share"], reverse=True)[:10]
            except Exception:
                pass

        # Derive from population commute arrays if OD table absent
        od_counts: Dict[tuple, int] = {}
        for idx in range(self.pop.n_agents):
            ha = self.pop.int_to_area_id.get(int(self.pop.area_id[idx]))
            wa = self.pop.int_to_area_id.get(int(self.pop.commute_area[idx]))
            if ha and wa and ha != wa:
                od_counts[(ha, wa)] = od_counts.get((ha, wa), 0) + 1
        total_commuters = max(1, sum(od_counts.values()))
        top_pairs = sorted(od_counts.items(), key=lambda kv: kv[1], reverse=True)[:10]
        return [{"from": k[0], "to": k[1], "share": v / total_commuters} for k, v in top_pairs]

    def step(self, n_days: int = 1, execution_state: Optional[str] = None) -> List[LiveDayFrame]:
        """Advance the persistent session by n_days, emit honest frames, and persist incrementally."""
        if self.is_completed or self.session is None:
            return []

        if self.journal is not None:
            return self._step_committed(n_days, execution_state)

        start_day = self.session.next_day
        if start_day >= self.horizon_days:
            self.is_completed = True
            return []

        t0 = time.perf_counter()
        save_cp_now = (
            ((start_day + n_days) % self.checkpoint_interval_days == 0)
            or (start_day + n_days >= self.horizon_days)
        )
        results = self.session.advance(n_days=n_days, save_checkpoint=save_cp_now)
        elapsed = max(0.0001, time.perf_counter() - t0)

        end_day = results.current_day
        n_computed = max(1, end_day - start_day + 1)
        throughput_agent_days = float((self.pop.n_agents * n_computed) / elapsed)
        policy_backend = results.manifest.get("policy_backend", self.behavior_mode)
        decision_counts = results.manifest.get("decision_counts", {})
        total_decisions = sum(decision_counts.values()) if isinstance(decision_counts, dict) else 0
        throughput_decisions = float(total_decisions / elapsed)

        if self.session.is_completed:
            self.is_completed = True
            self.is_paused = False

        if results.checkpoint is not None:
            self.checkpoint = results.checkpoint
            self._save_checkpoint()

        new_frames: List[LiveDayFrame] = []
        for d in range(start_day, end_day + 1):
            frame = self._build_frame(
                results=results,
                day=d,
                wall_time_sec=elapsed / n_computed,
                agent_days_per_sec=throughput_agent_days,
                decisions_per_sec=throughput_decisions,
                backend_status=policy_backend,
                execution_state=execution_state,
            )
            self.frames.append(frame)
            new_frames.append(frame)

        self.current_day = end_day
        self._append_frames_to_disk(new_frames)
        return new_frames

    def _step_committed(self, n_days: int, execution_state: Optional[str]) -> List[LiveDayFrame]:
        new_frames = []
        for _ in range(min(n_days, self.horizon_days - self.current_day - 1)):
            day = self.current_day + 1
            started = time.perf_counter()
            history_size = len(self._daily_new_infections_history)
            try:
                with tempfile.TemporaryDirectory(prefix="pending-day-", dir=self.storage_dir, ignore_cleanup_errors=True) as stage:
                    self.session.storage_dir = Path(stage)
                    results = self.session.advance(n_days=1, save_checkpoint=True)
                    checkpoint = results.checkpoint
                    if checkpoint is None or checkpoint.day != day or results.current_day != day:
                        raise DayCommitError("Session did not produce the next day checkpoint")
                    elapsed = max(time.perf_counter() - started, 0.0001)
                    frame = self._build_frame(
                        results=results, day=day, wall_time_sec=elapsed,
                        agent_days_per_sec=self.pop.n_agents / elapsed,
                        backend_status=results.manifest.get("policy_backend", self.behavior_mode),
                        execution_state=execution_state,
                    )
                    path = Path(stage) / "decisions" / f"day_{day}.jsonl"
                    decisions = path.read_bytes() if path.exists() else b""
                    checkpoint_blob = pickle.dumps(checkpoint, protocol=pickle.HIGHEST_PROTOCOL)
                    self.journal.commit(self._journal_generation, day, frame.model_dump_json().encode(),
                                        checkpoint_blob, decisions)
            except Exception:
                del self._daily_new_infections_history[history_size:]
                # Rebuild from the last published state, never from a mutated failed day.
                self.session = self._create_session(checkpoint=pickle.loads(self._checkpoint_bytes))
                raise
            self._checkpoint_bytes = checkpoint_blob
            self.checkpoint = pickle.loads(checkpoint_blob)
            self.frames.append(frame)
            self.current_day = day
            new_frames.append(frame)
        self.is_completed = self.current_day == self.horizon_days - 1
        return new_frames

    def pause(self) -> Optional[SimulationCheckpoint]:
        """Mark paused and persist checkpoint."""
        self.is_paused = True
        if self.journal is None and self.session is not None and self.current_day >= 0:
            self.checkpoint = self.session.build_checkpoint(self.current_day)
            self._save_checkpoint()
        return self.checkpoint

    def resume(self) -> None:
        """Clear pause flag."""
        self.is_paused = False

    def inject_intervention(self, action: InterventionAction) -> Dict[str, Any]:
        """Dynamically inject an intervention into the active session."""
        if self.journal is not None:
            raise DayCommitError("Live changes require a new reviewed run while atomic storage is active")
        if action.start_day <= self.current_day:
            action.start_day = self.current_day + 1
        if action.end_day <= action.start_day:
            action.end_day = self.horizon_days

        self.scenario_pack.interventions.append(action)
        if self.session is not None:
            self.session.inject_intervention(action)

        record = {
            "injected_at_day": self.current_day,
            "action": action.model_dump(),
        }
        self.injected_actions.append(record)
        return record

    def branch(
        self,
        branch_job_id: str,
        checkpoint_day: Optional[int] = None,
        overrides: Optional[Dict[str, Any]] = None,
    ) -> "LiveRun":
        """Fork simulation from checkpoint_day into a new LiveRun instance."""
        target_day = checkpoint_day if checkpoint_day is not None else self.current_day
        cp = self.checkpoint
        if cp is None and self.session is not None and self.current_day >= 0:
            cp = self.session.build_checkpoint(self.current_day)

        branch_scenario = self.scenario_pack.model_copy(deep=True)
        if overrides:
            if "interventions" in overrides:
                branch_scenario.interventions = [
                    InterventionAction(**iv) for iv in overrides["interventions"]
                ]
            if "horizon_days" in overrides:
                branch_scenario.horizon_days = int(overrides["horizon_days"])

        branch_run = LiveRun(
            job_id=branch_job_id,
            pop=self.pop,
            disease_pack=self.disease_pack,
            scenario_pack=branch_scenario,
            behavior_pack=self.behavior_pack,
            behavior_mode=self.behavior_mode,
            allow_degrade=self.allow_degrade,
            enable_rumor=self.enable_rumor,
            deep_agent_count=self.deep_agent_count,
            storage_dir=self.storage_dir.parent,
            region_dir=str(self.region_dir),
        )
        branch_run.checkpoint = cp
        branch_run.current_day = target_day
        branch_run.is_paused = True
        if cp is not None:
            branch_run.session = branch_run._create_session(checkpoint=cp)
        return branch_run

    def _exposure_growth_ratio(self, min_cases: int = 10) -> Optional[float]:
        """Compare two complete adjacent windows of recorded new exposures."""
        days = self._exposure_window_days
        history = self._daily_new_infections_history
        if len(history) < 2 * days:
            return None
        previous = sum(history[-2 * days:-days])
        current = sum(history[-days:])
        return round(current / previous, 2) if min(previous, current) >= min_cases else None

    def _build_frame(
        self,
        results: SimulationResults,
        day: int,
        wall_time_sec: float = 0.0,
        agent_days_per_sec: float = 0.0,
        decisions_per_sec: float = 0.0,
        backend_status: str = "rule",
        execution_state: Optional[str] = None,
    ) -> LiveDayFrame:
        """Extract honest LiveDayFrame telemetry from SimulationResults for day d."""
        date_str = (
            (self.base_date + timedelta(days=day)).strftime("%Y-%m-%d")
            if self.base_date is not None
            else None
        )

        # 1. Global Counts
        st_names = results.state_names
        global_c: Dict[str, int] = {}
        for s_idx, name in enumerate(st_names):
            global_c[name] = int(results.daily_state_counts[day, s_idx])
        total_d = global_c.get("D", 0)

        # 2. Honest Area Metrics
        area_metrics: Dict[str, Dict[str, Any]] = {}
        total_new_today = 0
        area_active_map: Dict[str, int] = {}
        for aid_str, aid_int in self.pop.area_id_to_int.items():
            new_inf = (
                int(results.daily_area_infections[day, aid_int])
                if day < results.daily_area_infections.shape[0]
                else 0
            )
            total_new_today += new_inf
            if (
                results.daily_area_active_infections is not None
                and day < results.daily_area_active_infections.shape[0]
            ):
                active_inf = int(results.daily_area_active_infections[day, aid_int])
            else:
                active_inf = new_inf
            area_active_map[aid_str] = active_inf

            area_pop = int(np.sum(self.pop.area_id == aid_int))
            prevalence = float(active_inf) / float(max(1, area_pop))
            incidence = float(new_inf) / float(max(1, area_pop))

            if (
                results.daily_area_mean_compliance is not None
                and day < results.daily_area_mean_compliance.shape[0]
            ):
                area_comp = float(results.daily_area_mean_compliance[day, aid_int])
            elif results.daily_mean_compliance is not None and day < len(results.daily_mean_compliance):
                area_comp = float(results.daily_mean_compliance[day])
            else:
                area_comp = float(np.mean(self.pop.compliance[self.pop.area_id == aid_int]))

            area_metrics[aid_str] = {
                "active_infections": active_inf,
                "new_infections_today": new_inf,
                "prevalence_rate": round(prevalence, 5),
                "incidence_rate": round(incidence, 5),
                "mean_compliance": round(area_comp, 3),
            }

        self._daily_new_infections_history.append(total_new_today)

        # 3. Honest Hospital Status (null if region pack provides no capacity data)
        acute_occ = int(results.daily_hospital_demand[day])
        icu_occ = int(results.daily_icu_demand[day])
        hosp_status: Optional[Dict[str, Dict[str, Any]]] = None
        events: List[Dict[str, str]] = []
        if day == 0:
            events.append({"severity": "info", "message": "Simulation initialized from region pack."})

        if self._capacity_by_category is not None:
            acute_cap = self._capacity_by_category["acute_capacity"]
            icu_cap = self._capacity_by_category["icu_capacity"]
            is_breached = (icu_cap > 0 and icu_occ > icu_cap) or (acute_cap > 0 and acute_occ > acute_cap)
            hosp_status = {
                "regional_hospitals": {
                    "hospital_id": "regional_pack",
                    "acute_beds_occupied": acute_occ,
                    "acute_capacity": acute_cap,
                    "icu_beds_occupied": icu_occ,
                    "icu_capacity": icu_cap,
                    "is_breached": is_breached,
                    "unserved_today": max(0, icu_occ - icu_cap) + max(0, acute_occ - acute_cap),
                }
            }
            if icu_cap > 0 and icu_occ > icu_cap:
                events.append({
                    "severity": "critical",
                    "message": f"Day {day}: Critical care capacity exceeded ({icu_occ} / {icu_cap}).",
                })
            elif acute_cap > 0 and acute_occ > int(0.85 * acute_cap):
                events.append({
                    "severity": "warning",
                    "message": f"Day {day}: Acute bed occupancy at {round(100.0 * acute_occ / acute_cap, 1)}%.",
                })

        # 4. Honest Sampled Agents (real home_area, real work_area, exact day state)
        day_states = results.daily_sampled_states.get(day)
        sampled_list: List[Dict[str, Any]] = []
        for i, ag_id in enumerate(self.sampled_agent_ids[:250]):
            home_a = self.pop.int_to_area_id.get(int(self.pop.area_id[ag_id]), "")
            comm_a = self.pop.int_to_area_id.get(int(self.pop.commute_area[ag_id]), home_a)
            if day_states is not None and i < len(day_states):
                st_str = day_states[i]
            elif self.checkpoint is not None:
                st_idx = int(self.checkpoint.states[ag_id])
                st_str = st_names[st_idx] if st_idx < len(st_names) else st_names[0]
            else:
                st_str = st_names[0]
            sampled_list.append({
                "id": int(ag_id),
                "home_area": str(home_a),
                "work_area": str(comm_a),
                "state": st_str,
            })

        # 5. Honest Commuter Flows weighted by origin active infectious count
        commuter_flows: List[Dict[str, Any]] = []
        for edge in self._commute_od:
            orig = edge["from"]
            dest = edge["to"]
            share = edge["share"]
            orig_inf = area_active_map.get(orig, 0)
            commuter_flows.append({
                "from": orig,
                "to": dest,
                "volume": int(round(orig_inf * share)),
                "share": round(share, 4),
            })

        # 6. Decision sources provenance (B6)
        dc = results.manifest.get("decision_counts", {})
        decision_sources = {
            "llm_individual": int(dc.get("decision_model", 0)),
            "llm_cohort": int(dc.get("llm_cohort", 0) + dc.get("student", 0)),
            "cache_llm": int(dc.get("cache_hit", 0)),
            "rule_explicit": int(dc.get("rule", 0)),
            "degraded": int(dc.get("degraded", 0)),
            "backend": backend_status,
            "model": results.manifest.get("model", backend_status),
            "llm_latency_ms": float(results.manifest.get("llm_latency_ms", 0.0)),
        }

        eff_state = execution_state or (
            "completed" if self.is_completed else ("paused" if self.is_paused else "running")
        )

        infectious_states = [state.name for state in self.disease_pack.states if state.infectious]
        active_count = sum(global_c[name] for name in infectious_states)

        return LiveDayFrame(
            job_id=self.job_id,
            day=day,
            date_iso=date_str,
            execution_state=eff_state,
            global_counts=global_c,
            area_metrics=area_metrics,
            hospital_status=hosp_status,
            active_infectious_agents=active_count,
            exposure_growth_ratio=self._exposure_growth_ratio(),
            exposure_window_days=self._exposure_window_days,
            cumulative_deaths=total_d,
            active_measures=[
                iv.measure_type for iv in self.scenario_pack.interventions if iv.start_day <= day <= iv.end_day
            ],
            narrative_events=events,
            commuter_flows=commuter_flows,
            sampled_agents=sampled_list,
            wall_time_sec=round(wall_time_sec, 4),
            agent_days_per_sec=round(agent_days_per_sec, 1),
            decisions_per_sec=round(decisions_per_sec, 1),
            backend_status=backend_status,
            decision_sources=decision_sources,
            region_loaded=self.region_loaded,
            region_requested=self.region_requested,
            pack_status=self.pack_status,
            synthetic=self.synthetic,
        )

    def _save_checkpoint(self) -> None:
        if self.journal is None and self.checkpoint is not None:
            with tempfile.NamedTemporaryFile(dir=self.storage_dir, delete=False) as stream:
                temporary = Path(stream.name)
            try:
                with temporary.open("wb") as stream:
                    pickle.dump(self.checkpoint, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.checkpoint_file)
            finally:
                temporary.unlink(missing_ok=True)

    def _append_frames_to_disk(self, new_frames: List[LiveDayFrame]) -> None:
        if not new_frames:
            return
        with open(self.frames_jsonl_file, "a", encoding="utf-8") as f:
            for fr in new_frames:
                f.write(fr.model_dump_json() + "\n")
        index_data = {
            "job_id": self.job_id,
            "count": len(self.frames),
            "last_day": self.frames[-1].day,
        }
        with open(self.frames_index_file, "w", encoding="utf-8") as f:
            json.dump(index_data, f)

    def get_frame(self, day: int) -> Optional[LiveDayFrame]:
        if 0 <= day < len(self.frames):
            return self.frames[day]
        return None
