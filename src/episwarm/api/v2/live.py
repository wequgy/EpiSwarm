"""API v2 router providing unified server-driven simulation runs, state, frames, limits, and WebSocket viewers."""

from __future__ import annotations

import asyncio
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from episwarm.api.v1.runs import job_manager
from episwarm.packs.completeness import get_region_completeness, list_valid_pack_ids
from episwarm.packs.scenario import InterventionAction
from episwarm.service.config import LIMITS
from episwarm.service.estimator import ResourceEstimate, ResourceEstimator
from episwarm.service.live import LiveDayFrame, LiveRun
from episwarm.service.models import JobRecord, RunCreateRequest
from episwarm.service.parameters import ParameterDescriptor, ParameterRegistryService
from episwarm.service.runner import RunRunner, RunnerState, runner_registry

router = APIRouter(prefix="/v2", tags=["Live Simulation v2"])
registry_service = ParameterRegistryService()

# Backward-compatible alias for tests that inspect ACTIVE_LIVE_RUNS
ACTIVE_LIVE_RUNS: Dict[str, LiveRun] = {}


def get_or_create_live_run(job_id: str, **kwargs: Any) -> LiveRun:
    """Retrieve the single authoritative LiveRun owned by RunRunner for job_id."""
    runner = runner_registry.get(job_id)
    if runner is not None and runner.live_run is not None:
        ACTIVE_LIVE_RUNS[job_id] = runner.live_run
        return runner.live_run
    if job_id in ACTIVE_LIVE_RUNS:
        return ACTIVE_LIVE_RUNS[job_id]
    raise HTTPException(status_code=404, detail=f"Active runner for '{job_id}' not found.")


# ==============================================================================
# Limits & Parameter Registry
# ==============================================================================

@router.get("/limits")
def get_limits() -> Dict[str, Any]:
    """Single source of truth for population, horizon, replicate, and deep-agent limits."""
    return dict(LIMITS)


@router.get("/llm/preflight")
def llm_preflight(
    mode: str = Query(default="decision_model"),
    refresh: bool = Query(default=False),
) -> Dict[str, Any]:
    """Run real minimal LLM preflight check through production client paths."""
    from episwarm.service.llm_preflight import run_preflight
    return run_preflight(mode=mode, refresh=refresh)


@router.get("/parameters/schema", response_model=List[ParameterDescriptor])
def list_parameters() -> List[ParameterDescriptor]:
    """Retrieve registry schema of all customizable simulation parameters."""
    return registry_service.list_parameters()


@router.get("/runs/estimate", response_model=ResourceEstimate)
def estimate_resources(
    scale_agents: int = Query(default=20000, ge=LIMITS["min_agents"], le=LIMITS["max_agents"]),
    n_replicates: int = Query(default=1, ge=LIMITS["min_replicates"], le=LIMITS["max_replicates"]),
    horizon_days: int = Query(default=60, ge=LIMITS["min_horizon"], le=LIMITS["max_horizon"]),
    behavior_mode: str = Query(default="rule"),
    llm_deep_agents: int = Query(default=LIMITS["default_deep_agents"], ge=0, le=LIMITS["max_deep_agents"]),
) -> ResourceEstimate:
    """Estimate memory, wallclock duration, API calls, and USD cost prior to launching a job."""
    return ResourceEstimator.estimate(
        scale_agents=scale_agents,
        n_replicates=n_replicates,
        horizon_days=horizon_days,
        behavior_mode=behavior_mode,
        llm_deep_agents=llm_deep_agents,
    )


# ==============================================================================
# Unified Run Lifecycle (POST /v2/runs + state/frames/controls)
# ==============================================================================

@router.get("/regions/{region_id}/completeness")
def region_completeness(region_id: str) -> Dict[str, Any]:
    """Report present/MISSING contract files and degraded engine features for a region pack."""
    rep = get_region_completeness(region_id)
    if rep is None:
        valid = list_valid_pack_ids()["regions"]
        raise HTTPException(
            status_code=404,
            detail=f"Region pack '{region_id}' not found. Valid regions: {valid}",
        )
    return rep


@router.post("/case-files/{case_id}/compile")
def compile_case_file_endpoint(case_id: str) -> Dict[str, Any]:
    """Compile an 8-section CaseFile into executable region/disease/scenario overrides."""
    from episwarm.service.case_file import CaseFileService
    svc = CaseFileService()
    try:
        return svc.compile_case_file(case_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.post("/runs", response_model=JobRecord, status_code=status.HTTP_201_CREATED)
def create_and_start_run(req: RunCreateRequest):
    """Validate pack IDs, preflight LLM connectivity when needed, create RunRunner, and auto-start."""
    valid = list_valid_pack_ids()
    invalid_params = []
    if req.region_id not in valid["regions"]:
        invalid_params.append({
            "name": "region_id",
            "reason": f"Unknown region_id '{req.region_id}'. Valid regions: {valid['regions']}",
            "type": "pack_not_found",
        })
    if req.disease_id not in valid["diseases"]:
        invalid_params.append({
            "name": "disease_id",
            "reason": f"Unknown disease_id '{req.disease_id}'. Valid diseases: {valid['diseases']}",
            "type": "pack_not_found",
        })
    if req.scenario_id not in valid["scenarios"]:
        invalid_params.append({
            "name": "scenario_id",
            "reason": f"Unknown scenario_id '{req.scenario_id}'. Valid scenarios: {valid['scenarios']}",
            "type": "pack_not_found",
        })
    b_id = getattr(req, "behavior_id", "default") or "default"
    if b_id not in valid["behaviors"]:
        invalid_params.append({
            "name": "behavior_id",
            "reason": f"Unknown behavior_id '{b_id}'. Valid behaviors: {valid['behaviors']}",
            "type": "pack_not_found",
        })
    if invalid_params:
        return JSONResponse(
            status_code=422,
            media_type="application/problem+json",
            content={
                "type": "https://episwarm.local/problems/unknown-pack-id",
                "title": "Unknown pack identifier",
                "status": 422,
                "detail": "; ".join(p["reason"] for p in invalid_params),
                "invalid_params": invalid_params,
                "valid_ids": valid,
            },
        )

    # Resolve effective behavior_mode: request override -> scenario pack -> 'rule'
    effective_bm = req.behavior_mode
    bm_source = "request"
    if effective_bm is None:
        try:
            import yaml
            from episwarm.packs.completeness import SCENARIOS_DIR
            s_path = SCENARIOS_DIR / f"{req.scenario_id}.yaml"
            if s_path.exists():
                s_data = yaml.safe_load(s_path.read_text(encoding="utf-8")) or {}
                if s_data.get("behavior_mode"):
                    effective_bm = str(s_data["behavior_mode"])
                    bm_source = "scenario"
        except Exception:
            pass
        if effective_bm is None:
            effective_bm = "rule"
            bm_source = "default"

    if effective_bm not in ("rule", "none") and not req.use_mock:
        try:
            from episwarm.service.llm_preflight import run_preflight
            pf = run_preflight(mode=effective_bm, refresh=True)
            if not pf.get("ok", False):
                return JSONResponse(
                    status_code=409,
                    media_type="application/problem+json",
                    content={
                        "type": "https://episwarm.local/problems/llm-preflight-failed",
                        "title": "LLM preflight failed",
                        "status": 409,
                        "detail": pf.get("message", "LLM backend preflight check failed."),
                        "error_code": pf.get("error_code", "preflight_failed"),
                        "remediation": pf.get("remediation", ""),
                        "preflight": pf,
                    },
                )
        except ImportError:
            pass

    job_rec = job_manager.submit_job(req, auto_play=True)
    job_rec.behavior_mode_effective = effective_bm
    job_rec.behavior_mode_source = bm_source
    return job_rec


@router.get("/runs/{job_id}/state")
def get_run_state(job_id: str) -> Dict[str, Any]:
    """Return authoritative server-owned state for job_id."""
    runner = runner_registry.get(job_id)
    if runner is not None:
        return runner.get_state_payload()
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Run '{job_id}' not found.")
    return {
        "job_id": job.job_id,
        "state": job.status.value.lower(),
        "reason": job.error or job.status.value,
        "current_day": job.current_day,
        "total_days": job.total_days,
        "progress": job.progress,
        "user_paused": False,
        "error": job.error,
        "decision_sources": {},
        "backend": job.request.behavior_mode,
        "created_at": job.created_at,
    }


@router.get("/runs/{job_id}/frames", response_model=List[LiveDayFrame])
def get_run_frames(job_id: str, since: int = Query(default=0, ge=0)) -> List[LiveDayFrame]:
    """Return persisted frames with day >= since."""
    runner = runner_registry.get(job_id)
    if runner is not None:
        return runner.get_frames_since(since)
    raise HTTPException(status_code=404, detail=f"Runner for '{job_id}' not found.")


@router.post("/runs/{job_id}/pause")
def pause_run(job_id: str) -> Dict[str, Any]:
    runner = runner_registry.get(job_id)
    if not runner:
        raise HTTPException(status_code=404, detail=f"Runner for '{job_id}' not found.")
    runner.pause()
    return runner.get_state_payload()


@router.post("/runs/{job_id}/resume")
def resume_run(job_id: str) -> Dict[str, Any]:
    runner = runner_registry.get(job_id)
    if not runner:
        raise HTTPException(status_code=404, detail=f"Runner for '{job_id}' not found.")
    runner.resume()
    return runner.get_state_payload()


@router.post("/runs/{job_id}/stop")
def stop_run(job_id: str) -> Dict[str, Any]:
    runner = runner_registry.get(job_id)
    if not runner:
        raise HTTPException(status_code=404, detail=f"Runner for '{job_id}' not found.")
    runner.stop()
    return runner.get_state_payload()


class StepRequest(BaseModel):
    n_days: int = 1


@router.post("/runs/{job_id}/step")
def step_run(job_id: str, body: Optional[StepRequest] = None, n_days: int = Query(default=1, ge=1, le=30)) -> Dict[str, Any]:
    runner = runner_registry.get(job_id)
    if not runner:
        raise HTTPException(status_code=404, detail=f"Runner for '{job_id}' not found.")
    days = body.n_days if body is not None else n_days
    frames = runner.step(days)
    return {"frames": [f.model_dump() for f in frames], "state": runner.get_state_payload()}


@router.post("/runs/{job_id}/retry")
def retry_run(job_id: str) -> Dict[str, Any]:
    runner = runner_registry.get(job_id)
    if not runner:
        raise HTTPException(status_code=404, detail=f"Runner for '{job_id}' not found.")
    runner.resume()
    return runner.get_state_payload()


@router.post("/runs/{job_id}/continue-rule")
def continue_run_in_rule_mode(job_id: str) -> Dict[str, Any]:
    runner = runner_registry.get(job_id)
    if not runner:
        raise HTTPException(status_code=404, detail=f"Runner for '{job_id}' not found.")
    runner.continue_in_rule_mode()
    return runner.get_state_payload()


# ==============================================================================
# Intervention Injection & Branching
# ==============================================================================

class InjectRequest(BaseModel):
    action: InterventionAction


class BranchRequest(BaseModel):
    branch_job_id: str
    checkpoint_day: Optional[int] = None
    overrides: Optional[Dict[str, Any]] = None


@router.post("/runs/{job_id}/inject")
def inject_live_intervention(job_id: str, req: InjectRequest) -> Dict[str, Any]:
    live_run = get_or_create_live_run(job_id)
    record = live_run.inject_intervention(req.action)
    return {"status": "injected", "record": record}


@router.post("/runs/{job_id}/branch")
def branch_live_simulation(job_id: str, req: BranchRequest) -> Dict[str, Any]:
    live_run = get_or_create_live_run(job_id)
    branch = live_run.branch(
        branch_job_id=req.branch_job_id,
        checkpoint_day=req.checkpoint_day,
        overrides=req.overrides,
    )
    ACTIVE_LIVE_RUNS[req.branch_job_id] = branch
    return {
        "status": "branched",
        "source_job_id": job_id,
        "branch_job_id": req.branch_job_id,
        "checkpoint_day": branch.current_day,
    }


# ==============================================================================
# Passive WebSocket Viewer (Disconnect NEVER pauses/stops RunRunner)
# ==============================================================================

@router.websocket("/runs/{job_id}/live")
async def live_simulation_ws(websocket: WebSocket, job_id: str, since: int = 0):
    """Passive WebSocket viewer streaming server-driven state, frames, progress, and 15s pings."""
    await websocket.accept()

    runner = runner_registry.get(job_id)
    if runner is None:
        job = job_manager.get_job(job_id)
        if not job:
            await websocket.send_json({"type": "error", "message": f"Run '{job_id}' not found."})
            await websocket.close()
            return
        # If a job exists in DB without a live runner (e.g. after server restart), create one
        runner = RunRunner(job_id=job_id, req=job.request)
        runner_registry.register(runner)
        runner.start(auto_play=False)

    loop = asyncio.get_running_loop()
    q: asyncio.Queue = asyncio.Queue()
    runner.subscribe(loop, q)

    # 1. Send current authoritative state
    st = runner.get_state_payload()
    await websocket.send_json({"type": "state", **st})

    # 2. Send any missed frames since `since`
    missed = runner.get_frames_since(since)
    if missed:
        await websocket.send_json({
            "type": "history",
            "frames": [f.model_dump() for f in missed],
        })
        if runner.state == RunnerState.COMPLETED:
            await websocket.send_json({"type": "completed", "current_day": runner.current_day})

    stop_ws = asyncio.Event()

    async def _forward_events():
        try:
            while not stop_ws.is_set():
                try:
                    msg = await asyncio.wait_for(q.get(), timeout=15.0)
                    await websocket.send_json(msg)
                except asyncio.TimeoutError:
                    await websocket.send_json({"type": "ping"})
        except Exception:
            pass

    fwd_task = asyncio.create_task(_forward_events())

    try:
        while True:
            data = await websocket.receive_json()
            cmd_type = data.get("type")

            if cmd_type in ("play", "resume"):
                runner.resume()
            elif cmd_type == "pause":
                runner.pause()
            elif cmd_type == "step":
                n_days = int(data.get("n_days", 1))
                await loop.run_in_executor(None, runner.step, n_days)
            elif cmd_type == "stop":
                runner.stop()
            elif cmd_type == "retry":
                runner.resume()
            elif cmd_type == "continue_rule":
                runner.continue_in_rule_mode()
            elif cmd_type == "inject" and runner.live_run is not None:
                action = InterventionAction(**data.get("action", {}))
                rec = runner.live_run.inject_intervention(action)
                await websocket.send_json({"type": "injected", "record": rec})
            elif cmd_type == "branch" and runner.live_run is not None:
                b_id = data.get("branch_job_id")
                branch = runner.live_run.branch(
                    branch_job_id=b_id,
                    checkpoint_day=data.get("checkpoint_day"),
                    overrides=data.get("overrides"),
                )
                ACTIVE_LIVE_RUNS[b_id] = branch
                await websocket.send_json({
                    "type": "branched",
                    "source_job_id": job_id,
                    "branch_job_id": b_id,
                    "checkpoint_day": branch.current_day,
                })
            elif cmd_type == "seek" and runner.live_run is not None:
                target_day = int(data.get("target_day", 0))
                fr = runner.live_run.get_frame(target_day)
                if fr:
                    await websocket.send_json({"type": "seek_result", "frame": fr.model_dump()})
            elif cmd_type in ("ping", "pong"):
                if cmd_type == "ping":
                    await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        stop_ws.set()
        fwd_task.cancel()
        runner.unsubscribe(q)
