"""API v2 router providing WebSocket live streaming, step controls, and parameter registry (Phase S1)."""

import asyncio
from typing import Any, Dict, List, Optional, Union
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from episwarm.packs.scenario import InterventionAction
from episwarm.service.estimator import ResourceEstimate, ResourceEstimator
from episwarm.service.live import LiveDayFrame, LiveRun
from episwarm.service.parameters import ParameterDescriptor, ParameterRegistryService
from episwarm.population.build import build_synthetic_population
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.packs.behavior import BehaviorPack
from episwarm.api.v1.runs import job_manager
import yaml
from pathlib import Path

router = APIRouter(prefix="/v2", tags=["Live Simulation v2"])
registry_service = ParameterRegistryService()

# In-memory registry of active live runs
ACTIVE_LIVE_RUNS: Dict[str, LiveRun] = {}


def get_or_create_live_run(
    job_id: str,
    region_id: Optional[str] = None,
    disease_id: Optional[str] = None,
    scenario_id: Optional[str] = None,
    scale_agents: Optional[int] = None,
    behavior_mode: Optional[str] = None,
    allow_degrade: Optional[bool] = None,
    random_seed: Optional[int] = None,
    horizon_days: Optional[int] = None,
) -> LiveRun:
    """Retrieve active LiveRun or initialize a new instance using job parameters or defaults."""
    if job_id in ACTIVE_LIVE_RUNS:
        return ACTIVE_LIVE_RUNS[job_id]

    job = job_manager.get_job(job_id)
    if job and job.request:
        req = job.request
        region_id = region_id or req.region_id or "example_synthetic"
        disease_id = disease_id or req.disease_id or "respiratory_generic"
        scenario_id = scenario_id or req.scenario_id or "targeted_containment"
        scale_agents = scale_agents or req.scale_agents or 50000
        behavior_mode = behavior_mode or req.behavior_mode or "rule"
        allow_degrade = allow_degrade if allow_degrade is not None else getattr(req, "allow_degrade", False)
        random_seed = random_seed or req.random_seed or 42
        horizon_days = horizon_days or req.horizon_days or 60
    else:
        region_id = region_id or "example_synthetic"
        disease_id = disease_id or "respiratory_generic"
        scenario_id = scenario_id or "targeted_containment"
        scale_agents = scale_agents or 50000
        behavior_mode = behavior_mode or "rule"
        allow_degrade = allow_degrade if allow_degrade is not None else False
        random_seed = random_seed or 42
        horizon_days = horizon_days or 60

    r_dir = Path("regions") / region_id
    if not r_dir.exists():
        r_dir = Path("regions/example_synthetic")

    d_file = Path("diseases") / f"{disease_id}.yaml"
    with open(d_file, "r", encoding="utf-8") as f:
        d_pack = DiseasePack(**yaml.safe_load(f))

    s_file = Path("scenarios") / f"{scenario_id}.yaml"
    with open(s_file, "r", encoding="utf-8") as f:
        s_pack = ScenarioPack(**yaml.safe_load(f))
    s_pack.random_seed = random_seed
    if horizon_days is not None:
        s_pack.horizon_days = horizon_days

    b_file = Path("behavior/default.yaml")
    b_pack = None
    if b_file.exists():
        with open(b_file, "r", encoding="utf-8") as f:
            b_pack = BehaviorPack(**yaml.safe_load(f))

    pop = build_synthetic_population(
        region_dir=r_dir,
        scale_agents=scale_agents,
        random_seed=random_seed,
    )

    live_run = LiveRun(
        job_id=job_id,
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_pack=b_pack,
        behavior_mode=behavior_mode,
        allow_degrade=allow_degrade,
        region_dir=str(r_dir),
    )
    ACTIVE_LIVE_RUNS[job_id] = live_run
    return live_run


# ==============================================================================
# Parameter Registry Endpoints
# ==============================================================================

@router.get("/parameters/schema", response_model=List[ParameterDescriptor])
def list_parameters() -> List[ParameterDescriptor]:
    """Retrieve registry schema of all customizable simulation parameters."""
    return registry_service.list_parameters()


@router.get("/runs/estimate", response_model=ResourceEstimate)
def estimate_resources(
    scale_agents: int = Query(default=50000, ge=100, le=500000),
    n_replicates: int = Query(default=1, ge=1, le=50),
    horizon_days: int = Query(default=60, ge=1, le=365),
    behavior_mode: str = Query(default="rule"),
) -> ResourceEstimate:
    """Calculate hardware memory, wallclock time, and convergence recommendations."""
    return ResourceEstimator.estimate(
        scale_agents=scale_agents,
        n_replicates=n_replicates,
        horizon_days=horizon_days,
        behavior_mode=behavior_mode,
    )


# ==============================================================================
# Live Run Controls & Telemetry
# ==============================================================================

class StepRequest(BaseModel):
    n_days: int = 1


class InjectRequest(BaseModel):
    action: InterventionAction


class BranchRequest(BaseModel):
    branch_job_id: str
    checkpoint_day: Optional[int] = None
    overrides: Optional[Dict[str, Any]] = None


@router.post("/runs/{job_id}/step", response_model=List[LiveDayFrame])
def step_live_run(job_id: str, req: StepRequest) -> List[LiveDayFrame]:
    """Advance active simulation by N days."""
    live_run = get_or_create_live_run(job_id)
    return live_run.step(req.n_days)


@router.post("/runs/{job_id}/pause")
def pause_live_run(job_id: str) -> Dict[str, Any]:
    """Pause live run at current simulated day and snapshot state."""
    live_run = get_or_create_live_run(job_id)
    live_run.pause()
    return {"job_id": job_id, "status": "paused", "current_day": live_run.current_day}


@router.post("/runs/{job_id}/resume")
def resume_live_run(job_id: str) -> Dict[str, Any]:
    """Resume execution of paused simulation."""
    live_run = get_or_create_live_run(job_id)
    live_run.resume()
    return {"job_id": job_id, "status": "running", "current_day": live_run.current_day}


@router.post("/runs/{job_id}/inject")
def inject_intervention(job_id: str, req: InjectRequest) -> Dict[str, Any]:
    """Inject a dynamic policy intervention effective the next simulated day."""
    live_run = get_or_create_live_run(job_id)
    return live_run.inject_intervention(req.action)


@router.post("/runs/{job_id}/branch")
def branch_run(job_id: str, req: BranchRequest) -> Dict[str, Any]:
    """Fork an active run from a checkpoint into a new independent LiveRun."""
    live_run = get_or_create_live_run(job_id)
    branch = live_run.branch(
        branch_job_id=req.branch_job_id,
        checkpoint_day=req.checkpoint_day,
        overrides=req.overrides,
    )
    ACTIVE_LIVE_RUNS[req.branch_job_id] = branch
    return {
        "source_job_id": job_id,
        "branch_job_id": req.branch_job_id,
        "checkpoint_day": branch.current_day,
        "status": "branched_and_paused",
    }


@router.get("/runs/{job_id}/frames", response_model=List[LiveDayFrame])
def get_run_frames(job_id: str) -> List[LiveDayFrame]:
    """Retrieve full history of daily frames for playback and timeline scrub."""
    live_run = get_or_create_live_run(job_id)
    return live_run.frames


@router.get("/runs/{job_id}/frames/{day}", response_model=LiveDayFrame)
def get_single_frame(job_id: str, day: int) -> LiveDayFrame:
    """Retrieve telemetry frame for a specific historical day."""
    live_run = get_or_create_live_run(job_id)
    frame = live_run.get_frame(day)
    if not frame:
        raise HTTPException(status_code=404, detail=f"Frame for day {day} not found.")
    return frame


# ==============================================================================
# WebSocket Live Streaming Channel
# ==============================================================================

@router.websocket("/runs/{job_id}/live")
async def live_websocket_channel(websocket: WebSocket, job_id: str):
    """Bidirectional WebSocket streaming and control channel for live runs with responsive pacing."""
    await websocket.accept()
    live_run = get_or_create_live_run(job_id)
    
    # Send initial status frame and existing history if available
    await websocket.send_json({
        "type": "connected",
        "job_id": job_id,
        "current_day": live_run.current_day,
        "horizon_days": live_run.horizon_days,
        "is_paused": live_run.is_paused,
        "is_completed": live_run.is_completed,
        "frames_count": len(live_run.frames),
    })

    if live_run.frames:
        await websocket.send_json({
            "type": "history",
            "frames": [f.model_dump() for f in live_run.frames],
        })

    current_pace: Union[float, str] = 2.0
    run_task: Optional[asyncio.Task] = None
    stop_event = asyncio.Event()

    async def step_and_broadcast(n_days: int = 1):
        loop = asyncio.get_running_loop()
        try:
            frames = await loop.run_in_executor(None, live_run.step, n_days)
            for frame in frames:
                await websocket.send_json({"type": "frame", "frame": frame.model_dump()})
            if live_run.is_completed:
                await websocket.send_json({"type": "completed", "current_day": live_run.current_day})
            return frames
        except Exception as e:
            await websocket.send_json({"type": "error", "message": str(e)})
            live_run.pause()
            return []

    async def play_loop():
        nonlocal current_pace
        try:
            while not live_run.is_paused and not live_run.is_completed and not stop_event.is_set():
                frames = await step_and_broadcast(1)
                if not frames or live_run.is_completed:
                    break
                
                # Dynamic pacing throttler
                pace_str = str(current_pace).strip().lower()
                if pace_str in ("full", "max", "0"):
                    await asyncio.sleep(0.001)
                else:
                    try:
                        p = float(current_pace)
                        delay = max(0.001, 1.0 / p)
                        await asyncio.sleep(delay)
                    except (ValueError, ZeroDivisionError):
                        await asyncio.sleep(0.5)
        except asyncio.CancelledError:
            pass

    try:
        while True:
            data = await websocket.receive_json()
            cmd_type = data.get("type")

            if cmd_type in ("play", "resume"):
                if "pace" in data:
                    current_pace = data["pace"]
                live_run.resume()
                stop_event.clear()
                if run_task is None or run_task.done():
                    run_task = asyncio.create_task(play_loop())

            elif cmd_type == "pause":
                stop_event.set()
                if run_task and not run_task.done():
                    run_task.cancel()
                live_run.pause()
                await websocket.send_json({
                    "type": "paused",
                    "current_day": live_run.current_day,
                })

            elif cmd_type == "set_pace":
                current_pace = data.get("pace", 2.0)
                await websocket.send_json({"type": "pace_updated", "pace": current_pace})

            elif cmd_type == "step":
                stop_event.set()
                if run_task and not run_task.done():
                    run_task.cancel()
                n_days = int(data.get("n_days", 1))
                await step_and_broadcast(n_days)

            elif cmd_type == "inject":
                action_data = data.get("action", {})
                action = InterventionAction(**action_data)
                record = live_run.inject_intervention(action)
                await websocket.send_json({"type": "injected", "record": record})

            elif cmd_type == "branch":
                branch_job_id = data.get("branch_job_id")
                checkpoint_day = data.get("checkpoint_day")
                overrides = data.get("overrides")
                branch = live_run.branch(
                    branch_job_id=branch_job_id,
                    checkpoint_day=checkpoint_day,
                    overrides=overrides,
                )
                ACTIVE_LIVE_RUNS[branch_job_id] = branch
                await websocket.send_json({
                    "type": "branched",
                    "source_job_id": job_id,
                    "branch_job_id": branch_job_id,
                    "checkpoint_day": branch.current_day,
                })

            elif cmd_type == "seek":
                target_day = int(data.get("target_day", 0))
                frame = live_run.get_frame(target_day)
                if frame:
                    await websocket.send_json({"type": "seek_result", "frame": frame.model_dump()})

            elif cmd_type == "stop":
                stop_event.set()
                if run_task and not run_task.done():
                    run_task.cancel()
                live_run.pause()
                await websocket.send_json({"type": "stopped", "current_day": live_run.current_day})
                break

    except WebSocketDisconnect:
        stop_event.set()
        if run_task and not run_task.done():
            run_task.cancel()
        live_run.pause()
    except Exception:
        stop_event.set()
        if run_task and not run_task.done():
            run_task.cancel()
        live_run.pause()

