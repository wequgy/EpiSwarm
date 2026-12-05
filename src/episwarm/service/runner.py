"""Server-driven simulation RunRunner with explicit state machine (Phase R5-B / B2)."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import yaml

from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import InterventionAction, ScenarioPack
from episwarm.population.build import build_synthetic_population
from episwarm.service.config import (
    BEHAVIOR_DIR,
    DISEASES_DIR,
    LIMITS,
    REGIONS_DIR,
    RUNS_DIR,
    SCENARIOS_DIR,
)
from episwarm.service.live import LiveDayFrame, LiveRun
from episwarm.service.models import RunCreateRequest


class RunnerState(str, Enum):
    CREATED = "created"
    PREFLIGHTING = "preflighting"
    PREPARING = "preparing"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    STOPPED = "stopped"
    BACKEND_ERROR = "backend_error"


class RunRunner:
    """Single authoritative server-side runner for one simulation job."""

    def __init__(
        self,
        job_id: str,
        req: RunCreateRequest,
        storage_dir: Optional[Path] = None,
        on_progress: Optional[Callable[[str, float, int, int], None]] = None,
        on_complete: Optional[Callable[[str, Any, Any, Any, Any, Path, RunCreateRequest], None]] = None,
        on_fail: Optional[Callable[[str, str], None]] = None,
        on_stop: Optional[Callable[[str], None]] = None,
    ):
        self.job_id = job_id
        self.req = req
        self.storage_dir = Path(storage_dir or RUNS_DIR)
        self.on_progress = on_progress
        self.on_complete = on_complete
        self.on_fail = on_fail
        self.on_stop = on_stop

        self._lock = threading.RLock()
        self._step_lock = threading.Lock()
        self._wake_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

        self.state: RunnerState = RunnerState.CREATED
        self.reason: str = "Created"
        self.user_paused: bool = False
        self.stop_requested: bool = False
        self.error: Optional[str] = None
        self.created_at: str = datetime.now(timezone.utc).isoformat()
        self.started_at: Optional[str] = None
        self.completed_at: Optional[str] = None

        self.live_run: Optional[LiveRun] = None
        self.total_days: int = req.horizon_days or 60
        self.current_day: int = -1
        self._region_dir: Path = REGIONS_DIR / req.region_id
        self._d_pack: Optional[DiseasePack] = None
        self._s_pack: Optional[ScenarioPack] = None

        # Viewer subscriptions: list of (asyncio.AbstractEventLoop, asyncio.Queue)
        self._subscribers: List[Tuple[asyncio.AbstractEventLoop, asyncio.Queue]] = []

    def subscribe(self, loop: asyncio.AbstractEventLoop, queue: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers.append((loop, queue))

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        with self._lock:
            self._subscribers = [(lp, q) for lp, q in self._subscribers if q is not queue]

    def _emit(self, payload: Dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for loop, q in subs:
            try:
                if not loop.is_closed():
                    loop.call_soon_threadsafe(q.put_nowait, payload)
            except Exception:
                pass

    def get_state_payload(self) -> Dict[str, Any]:
        with self._lock:
            last_ds = (
                self.live_run.frames[-1].decision_sources
                if (self.live_run and self.live_run.frames)
                else {}
            )
            backend = (
                self.live_run.frames[-1].backend_status
                if (self.live_run and self.live_run.frames)
                else self.req.behavior_mode
            )
            progress = (
                float(min(1.0, max(0.0, (self.current_day + 1) / max(1, self.total_days))))
                if self.current_day >= 0
                else 0.0
            )
            return {
                "job_id": self.job_id,
                "state": self.state.value,
                "reason": self.reason,
                "current_day": self.current_day,
                "total_days": self.total_days,
                "progress": round(progress, 4),
                "user_paused": self.user_paused,
                "error": self.error,
                "decision_sources": last_ds,
                "backend": backend,
                "model": last_ds.get("model", backend),
                "region_loaded": getattr(self, "region_loaded", self.req.region_id),
                "region_requested": getattr(self, "region_requested", self.req.region_id),
                "pack_status": getattr(self, "pack_status", "synthetic"),
                "synthetic": getattr(self, "synthetic", True),
                "behavior_mode_effective": getattr(self, "behavior_mode_effective", self.req.behavior_mode or "rule"),
                "behavior_mode_source": getattr(self, "behavior_mode_source", "request" if self.req.behavior_mode else "scenario"),
                "created_at": self.created_at,
            }

    def get_frames_since(self, since: int = 0) -> List[LiveDayFrame]:
        with self._lock:
            if not self.live_run:
                return []
            return [f for f in self.live_run.frames if f.day >= since]

    def start(self, auto_play: bool = True) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self.user_paused = not auto_play
            self.started_at = datetime.now(timezone.utc).isoformat()
            self._thread = threading.Thread(
                target=self._run_loop,
                name=f"episwarm-runner-{self.job_id}",
                daemon=True,
            )
            self._thread.start()

    def pause(self, reason: str = "Paused by user") -> None:
        with self._lock:
            self.user_paused = True
            if self.state == RunnerState.RUNNING:
                self.state = RunnerState.PAUSED
                self.reason = reason
            if self.live_run is not None:
                self.live_run.pause()
            self._wake_event.set()
        self._emit({"type": "state", **self.get_state_payload()})
        self._emit({"type": "paused", "current_day": self.current_day})

    def resume(self) -> None:
        with self._lock:
            if self.state in (RunnerState.COMPLETED, RunnerState.FAILED, RunnerState.STOPPED):
                return
            self.user_paused = False
            if self.live_run is not None:
                self.live_run.resume()
                if self.live_run.session is not None and getattr(self.live_run.session.active_policy, "client", None) is not None:
                    self.live_run.session.active_policy.client._consecutive_failures = 0
                self.state = RunnerState.RUNNING
                self.reason = "Running"
            self._wake_event.set()
        self._emit({"type": "state", **self.get_state_payload()})

    def stop(self) -> None:
        with self._lock:
            self.stop_requested = True
            self.user_paused = False
            self._wake_event.set()

    def step(self, n_days: int = 1) -> List[LiveDayFrame]:
        with self._step_lock:
            if self.live_run is None or self.live_run.is_completed:
                return []
            frames = self.live_run.step(n_days=n_days, execution_state=self.state.value)
            for fr in frames:
                self.current_day = fr.day
                self._emit({"type": "frame", "frame": fr.model_dump()})
            if self.on_progress and self.current_day >= 0:
                prog = float(min(1.0, (self.current_day + 1) / max(1, self.total_days)))
                self.on_progress(self.job_id, prog, self.current_day, self.total_days)
            if self.live_run.is_completed:
                self._finalize_completion()
            return frames

    def continue_in_rule_mode(self) -> None:
        """Explicit user action after backend_error: switch remaining days to RulePolicy marked DEGRADED."""
        from episwarm.behavior.policy_rules import RulePolicy

        with self._lock:
            if self.live_run is not None and self.live_run.session is not None:
                sess = self.live_run.session
                sess.effective_mode = "rule"
                sess.effective_enable_behavior = True
                sess.allow_degrade = True
                sess.policy_backend = "rule_degraded"
                sess.active_policy = RulePolicy()
            self.error = None
            self.user_paused = False
            self.state = RunnerState.RUNNING
            self.reason = "Explicitly continued in rule mode (degraded)"
            self._wake_event.set()
        self._emit({"type": "state", **self.get_state_payload()})

    def _prepare_session(self) -> None:
        with self._lock:
            self.state = RunnerState.PREPARING
            self.reason = "Loading packs and building synthetic population..."
        self._emit({"type": "state", **self.get_state_payload()})

        from episwarm.packs.completeness import get_region_completeness

        compiled_case: Optional[Dict[str, Any]] = None
        if getattr(self.req, "case_id", None):
            from episwarm.service.case_file import CaseFileService
            cf_svc = CaseFileService()
            compiled_case = cf_svc.compile_case_file(self.req.case_id)
            if compiled_case.get("errors"):
                raise ValueError(f"CaseFile '{self.req.case_id}' validation failed: {compiled_case['errors']}")

        if compiled_case and compiled_case.get("compiled_region_dir"):
            r_dir = Path(compiled_case["compiled_region_dir"])
            completeness = {"pack_status": "user_supplied", "synthetic": False, "source": f"case:{self.req.case_id}"}
            self.region_loaded = f"case:{self.req.case_id}"
        else:
            r_dir = REGIONS_DIR / self.req.region_id
            if not r_dir.exists() or not (r_dir / "region.yaml").exists():
                raise FileNotFoundError(f"Requested region pack '{self.req.region_id}' does not exist at {r_dir}.")
            completeness = get_region_completeness(self.req.region_id) or {}
            self.region_loaded = self.req.region_id

        self._region_dir = r_dir
        self.region_requested = self.req.region_id
        self.pack_status = completeness.get("pack_status", "synthetic")
        self.synthetic = bool(completeness.get("synthetic", True))
        self.region_completeness = completeness

        req_fields_set = getattr(self.req, "model_fields_set", set())
        dis_ov = compiled_case.get("disease_overrides", {}) if compiled_case else {}
        effective_disease_id = self.req.disease_id
        if dis_ov.get("preset_id") and "disease_id" not in req_fields_set:
            candidate_d_file = DISEASES_DIR / f"{dis_ov['preset_id']}.yaml"
            if candidate_d_file.exists():
                effective_disease_id = str(dis_ov["preset_id"])

        d_file = DISEASES_DIR / f"{effective_disease_id}.yaml"
        if not d_file.exists():
            raise FileNotFoundError(f"Requested disease pack '{effective_disease_id}' does not exist at {d_file}.")
        with open(d_file, "r", encoding="utf-8") as f:
            d_pack = DiseasePack(**yaml.safe_load(f))
        if dis_ov:
            if dis_ov.get("r0") is not None:
                d_pack.transmission.r0 = float(dis_ov["r0"])
            if dis_ov.get("incubation_mean_days") is not None:
                inc_days = float(dis_ov["incubation_mean_days"])
                for tr in d_pack.transitions:
                    if tr.from_state == "E" and tr.duration is not None:
                        tr.duration.mean_days = inc_days
            if dis_ov.get("infectious_mean_days") is not None:
                inf_days = float(dis_ov["infectious_mean_days"])
                for tr in d_pack.transitions:
                    if tr.from_state in ("I_symp", "I_asymp") and tr.duration is not None:
                        tr.duration.mean_days = inf_days
        self._d_pack = d_pack

        s_file = SCENARIOS_DIR / f"{self.req.scenario_id}.yaml"
        if not s_file.exists():
            raise FileNotFoundError(f"Requested scenario pack '{self.req.scenario_id}' does not exist at {s_file}.")
        with open(s_file, "r", encoding="utf-8") as f:
            s_pack = ScenarioPack(**yaml.safe_load(f))

        scen_ov = compiled_case.get("scenario_overrides", {}) if compiled_case else {}

        # Seed 0 is valid! Never use `or 42`.
        if "random_seed" in req_fields_set and self.req.random_seed is not None:
            seed = self.req.random_seed
        elif scen_ov.get("random_seed") is not None:
            seed = int(scen_ov["random_seed"])
        else:
            seed = self.req.random_seed if self.req.random_seed is not None else 42
        s_pack.random_seed = seed

        if self.req.horizon_days is not None:
            s_pack.horizon_days = self.req.horizon_days
        elif scen_ov.get("horizon_days") is not None:
            s_pack.horizon_days = int(scen_ov["horizon_days"])

        if scen_ov.get("interventions"):
            from episwarm.packs.scenario import InterventionAction
            compiled_ivs = []
            for idx, iv_raw in enumerate(scen_ov["interventions"]):
                if isinstance(iv_raw, InterventionAction):
                    compiled_ivs.append(iv_raw)
                elif isinstance(iv_raw, dict):
                    compiled_ivs.append(
                        InterventionAction(
                            name=str(iv_raw.get("name") or f"case_iv_{idx}"),
                            measure_type=str(iv_raw.get("measure_type") or iv_raw.get("type") or "mask_mandate"),
                            area_id=str(iv_raw.get("area_id") or "ALL"),
                            start_day=int(iv_raw.get("start_day", 0)),
                            end_day=int(iv_raw.get("end_day", s_pack.horizon_days)),
                            stringency=float(iv_raw.get("stringency", 0.5)),
                            cost_per_day=float(iv_raw.get("cost_per_day", 1.0)),
                            parameters=dict(iv_raw.get("parameters") or {}),
                        )
                    )
            if compiled_ivs:
                s_pack.interventions = compiled_ivs

        if self.req.behavior_mode is not None:
            effective_bm = self.req.behavior_mode
            bm_source = "request"
        elif scen_ov.get("behavior_mode") is not None:
            effective_bm = str(scen_ov["behavior_mode"])
            bm_source = "case_file"
        elif getattr(s_pack, "behavior_mode", None) is not None:
            effective_bm = s_pack.behavior_mode
            bm_source = "scenario"
        else:
            effective_bm = "rule"
            bm_source = "default"
        s_pack.behavior_mode = effective_bm
        self.behavior_mode_effective = effective_bm
        self.behavior_mode_source = bm_source
        self._s_pack = s_pack
        self.total_days = s_pack.horizon_days

        b_id = getattr(self.req, "behavior_id", "default") or "default"
        b_file = BEHAVIOR_DIR / f"{b_id}.yaml"
        if not b_file.exists():
            raise FileNotFoundError(f"Requested behavior pack '{b_id}' does not exist at {b_file}.")
        with open(b_file, "r", encoding="utf-8") as f:
            b_pack = BehaviorPack(**yaml.safe_load(f))

        effective_scale = (
            int(scen_ov["scale_agents"])
            if (scen_ov.get("scale_agents") is not None and "scale_agents" not in req_fields_set)
            else self.req.scale_agents
        )

        pop = build_synthetic_population(
            region_dir=r_dir,
            scale_agents=effective_scale,
            random_seed=seed,
        )

        config_provenance: Dict[str, Any] = {
            "case_id": getattr(self.req, "case_id", None),
            "region_source": f"case_file:{self.req.case_id}" if (compiled_case and compiled_case.get("compiled_region_dir")) else f"region_pack:{self.req.region_id}",
            "region_loaded": self.region_loaded,
            "pack_status": self.pack_status,
            "disease_source": "case_file" if (dis_ov.get("preset_id") and "disease_id" not in req_fields_set and effective_disease_id == str(dis_ov["preset_id"])) else "request",
            "r0_source": "case_file" if dis_ov.get("r0") is not None else "disease_pack",
            "incubation_source": "case_file" if dis_ov.get("incubation_mean_days") is not None else "disease_pack",
            "infectious_source": "case_file" if dis_ov.get("infectious_mean_days") is not None else "disease_pack",
            "seed_source": "request" if ("random_seed" in req_fields_set and self.req.random_seed is not None) else ("case_file" if scen_ov.get("random_seed") is not None else "default"),
            "horizon_source": "request" if self.req.horizon_days is not None else ("case_file" if scen_ov.get("horizon_days") is not None else "scenario_pack"),
            "interventions_source": "case_file" if scen_ov.get("interventions") else "scenario_pack",
            "behavior_mode_source": bm_source,
            "scale_agents_source": "case_file" if (scen_ov.get("scale_agents") is not None and "scale_agents" not in req_fields_set) else "request",
            "effective_scale_agents": effective_scale,
        }

        self.live_run = LiveRun(
            job_id=self.job_id,
            pop=pop,
            disease_pack=d_pack,
            scenario_pack=s_pack,
            behavior_pack=b_pack,
            behavior_mode=effective_bm,
            allow_degrade=self.req.allow_degrade,
            enable_rumor=getattr(self.req, "enable_rumor", True),
            deep_agent_count=getattr(self.req, "llm_deep_agents", LIMITS["default_deep_agents"]),
            max_llm_calls_per_day=getattr(self.req, "max_llm_calls_per_day", None),
            storage_dir=self.storage_dir,
            region_dir=str(r_dir),
            region_requested=self.req.region_id,
            region_loaded=self.region_loaded,
            pack_status=self.pack_status,
            synthetic=self.synthetic,
            checkpoint_interval_days=LIMITS["checkpoint_interval_days"],
            config_provenance=config_provenance,
        )

        with self._lock:
            if self.live_run.is_completed:
                self.state = RunnerState.COMPLETED
                self.reason = "Completed"
            elif self.user_paused:
                self.state = RunnerState.PAUSED
                self.reason = "Ready (paused)"
            else:
                self.state = RunnerState.RUNNING
                self.reason = "Running"
        self._emit({"type": "state", **self.get_state_payload()})

    def _finalize_completion(self) -> None:
        with self._lock:
            self.state = RunnerState.COMPLETED
            self.reason = "Simulation completed"
            self.completed_at = datetime.now(timezone.utc).isoformat()
            if self.live_run is not None:
                self.live_run.is_completed = True
                if self.live_run.session is not None:
                    self.live_run.checkpoint = self.live_run.session.build_checkpoint(self.current_day)
                    self.live_run._save_checkpoint()
        if self.on_complete and self.live_run and self.live_run.session and self._d_pack and self._s_pack:
            res = self.live_run.session.build_results(is_paused=False, checkpoint=self.live_run.checkpoint)
            self.on_complete(
                self.job_id,
                res,
                self.live_run.pop,
                self._d_pack,
                self._s_pack,
                self._region_dir,
                self.req,
            )
        self._emit({"type": "state", **self.get_state_payload()})
        self._emit({"type": "completed", "current_day": self.current_day})

    def _run_loop(self) -> None:
        try:
            self._prepare_session()
        except Exception as e:
            with self._lock:
                self.state = RunnerState.FAILED
                self.error = str(e)
                self.reason = f"Preparation failed: {e}"
            if self.on_fail:
                self.on_fail(self.job_id, str(e))
            self._emit({"type": "state", **self.get_state_payload()})
            self._emit({"type": "error", "message": str(e)})
            return

        while True:
            with self._lock:
                if self.stop_requested:
                    self.state = RunnerState.STOPPED
                    self.reason = "Stopped by user"
                    if self.live_run:
                        self.live_run.pause()
                    if self.on_stop:
                        self.on_stop(self.job_id)
                    self._emit({"type": "state", **self.get_state_payload()})
                    self._emit({"type": "stopped", "current_day": self.current_day})
                    return

                if self.live_run is not None and self.live_run.is_completed:
                    if self.state != RunnerState.COMPLETED:
                        self._finalize_completion()
                    return

                should_wait = self.user_paused or self.state in (RunnerState.PAUSED, RunnerState.BACKEND_ERROR)

            if should_wait:
                self._wake_event.wait(timeout=0.25)
                self._wake_event.clear()
                continue

            # Advance 1 day cooperatively
            try:
                t_step = time.perf_counter()
                with self._step_lock:
                    if self.user_paused or self.stop_requested:
                        continue
                    frames = self.live_run.step(1, execution_state="running")
                dt_step = max(0.0001, time.perf_counter() - t_step)

                for fr in frames:
                    self.current_day = fr.day
                    self._emit({"type": "frame", "frame": fr.model_dump()})
                    rem_days = max(0, self.total_days - (fr.day + 1))
                    self._emit({
                        "type": "progress",
                        "day": fr.day,
                        "total_days": self.total_days,
                        "eta_sec": round(rem_days * dt_step, 2),
                        "decision_sources": fr.decision_sources,
                    })

                if self.on_progress and self.current_day >= 0:
                    prog = float(min(1.0, (self.current_day + 1) / max(1, self.total_days)))
                    self.on_progress(self.job_id, prog, self.current_day, self.total_days)

                if self.live_run.is_completed:
                    self._finalize_completion()
                    return

            except Exception as e:
                from episwarm.ai.config import BackendUnavailable

                err_str = str(e)
                is_backend_err = isinstance(e, BackendUnavailable)
                with self._lock:
                    self.user_paused = True
                    self.error = err_str
                    if self.live_run:
                        self.live_run.pause()
                    if is_backend_err:
                        self.state = RunnerState.BACKEND_ERROR
                        self.reason = err_str
                    else:
                        self.state = RunnerState.FAILED
                        self.reason = err_str
                if self.state == RunnerState.FAILED and self.on_fail:
                    self.on_fail(self.job_id, err_str)
                self._emit({"type": "state", **self.get_state_payload()})
                self._emit({"type": "error", "message": err_str})
                if self.state == RunnerState.FAILED:
                    return


class RunRunnerRegistry:
    """Thread-safe registry ensuring at most one RunRunner per job_id."""

    def __init__(self):
        self._lock = threading.RLock()
        self._runners: Dict[str, RunRunner] = {}

    def get(self, job_id: str) -> Optional[RunRunner]:
        with self._lock:
            return self._runners.get(job_id)

    def register(self, runner: RunRunner) -> RunRunner:
        with self._lock:
            self._runners[runner.job_id] = runner
            return runner

    def remove(self, job_id: str) -> None:
        with self._lock:
            self._runners.pop(job_id, None)


runner_registry = RunRunnerRegistry()
