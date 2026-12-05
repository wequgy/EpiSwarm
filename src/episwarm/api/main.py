"""FastAPI application service for EpiSwarm Studio (Phase 24).

Exposes simulation execution, replicate analysis, pre-registered validation cards,
assumptions provenance, and isometric diorama topology.
"""

from pathlib import Path
from typing import Dict, List, Optional, Any
import json

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import yaml
import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from episwarm.population.build import build_synthetic_population
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.engine.sim import run_simulation
from episwarm.analysis.replicates import run_replicates, ReplicateSummary
from episwarm.api.v1 import api_v1_router
from episwarm.api.v1.errors import register_problem_handlers


app = FastAPI(
    title="EpiSwarm Studio API",
    description="Agent-based epidemic simulation, policy optimization, and validation platform",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register RFC 7807 problem+json error handlers and mount API v1 & v2 routers
register_problem_handlers(app)
app.include_router(api_v1_router)

from episwarm.api.v2.live import router as api_v2_router
from episwarm.api.v2.case_files import router as case_files_router
from episwarm.api.v2.agents import router as agents_router
from episwarm.api.v2.insights import router as insights_router
app.include_router(api_v2_router, prefix="/api")
app.include_router(case_files_router, prefix="/api/v2")
app.include_router(agents_router, prefix="/api")
app.include_router(insights_router, prefix="/api")


class SimulationRequest(BaseModel):
    region_id: str = Field(default="example_synthetic", description="Region identifier")
    disease_id: str = Field(default="respiratory_generic", description="Pathogen pack identifier")
    scenario_id: str = Field(default="targeted_containment", description="Scenario pack identifier")
    scale_agents: int = Field(default=3000, ge=500, le=50000, description="Synthetic agent population size")
    behavior_mode: str = Field(default="rule", description="Behavior policy mode: none | rule | llm")
    n_replicates: int = Field(default=5, ge=1, le=50, description="Number of stochastic replicates for intervals")
    random_seed: int = Field(default=42, description="Random seed")
    horizon_days: Optional[int] = Field(default=None, description="Optional override for simulation horizon")
    pause_at_day: Optional[int] = Field(default=None, description="Optional day to pause simulation and return checkpoint")


class WhatIfRequest(BaseModel):
    region_id: str = "example_synthetic"
    disease_id: str = "respiratory_generic"
    scenario_a: str = "baseline"
    scenario_b: str = "targeted_containment"
    scale_agents: int = 3000
    n_replicates: int = 5
    random_seed: int = 42


@app.get("/health")
def get_health() -> Dict[str, str]:
    return {"status": "ok", "service": "episwarm-api", "version": "1.0.0"}


@app.get("/api/regions")
def list_regions() -> List[Dict[str, Any]]:
    regions_root = Path("regions")
    results = []
    if not regions_root.exists():
        return results

    for r_dir in sorted(regions_root.iterdir()):
        if r_dir.is_dir():
            yaml_path = r_dir / "region.yaml"
            meta = {}
            if yaml_path.exists():
                try:
                    with open(yaml_path, "r", encoding="utf-8") as f:
                        meta = yaml.safe_load(f)
                except Exception:
                    pass
            results.append({
                "id": r_dir.name,
                "name": meta.get("name", r_dir.name),
                "areas_file_exists": (r_dir / "areas.csv").exists(),
                "contacts_file_exists": (r_dir / "contacts.csv").exists(),
                "provenance_status": "REAL" if (r_dir / "observed_cases.csv").exists() else "SYNTHETIC"
            })
    return results


@app.get("/api/scenarios")
def list_scenarios() -> List[Dict[str, Any]]:
    scen_root = Path("scenarios")
    results = []
    if not scen_root.exists():
        return results

    for s_file in sorted(scen_root.glob("*.yaml")):
        try:
            with open(s_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            results.append({
                "id": s_file.stem,
                "name": data.get("name", s_file.stem),
                "horizon_days": data.get("horizon_days", 90),
                "behavior_mode": data.get("behavior_mode", "rule"),
                "n_interventions": len(data.get("interventions", []))
            })
        except Exception:
            pass
    return results


@app.get("/api/validation-card")
def get_validation_card() -> Dict[str, Any]:
    card_path = Path("docs/validation/VALIDATION_CARD.json")
    if not card_path.exists():
        return {
            "status": "UNCALIBRATED",
            "message": "No verified empirical validation card currently exists. Previous benchmark was quarantined per audit findings X1-X7.",
            "targets": {}
        }
    with open(card_path, "r", encoding="utf-8") as f:
        return json.load(f)


@app.get("/api/history")
def list_simulation_history(limit: int = 50) -> List[Dict[str, Any]]:
    """Return past simulation history records."""
    from episwarm.analysis.history import SimulationHistoryManager
    return SimulationHistoryManager().load_history(limit=limit)


@app.get("/api/history/{run_id}")
def get_simulation_run_history(run_id: str) -> Dict[str, Any]:
    """Return detailed manifest, events, and daily timeline for a specific past run."""
    from episwarm.analysis.history import SimulationHistoryManager
    run_record = SimulationHistoryManager().get_run(run_id)
    if not run_record:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found in history archive")
    return run_record


@app.get("/api/assumptions")
def get_assumptions() -> List[Dict[str, Any]]:
    """Return live list of all execution parameters, thresholds, and their provenance records."""
    from episwarm.packs.behavior import BehaviorExecutionConfig
    cfg = BehaviorExecutionConfig()

    return [
        {
            "parameter": "compliance_baseline",
            "value": cfg.compliance_baseline,
            "source": "assumed (F1 audit / Phase 17)",
            "status": "ASSUMED",
            "notes": "Baseline execution probability at zero compliance"
        },
        {
            "parameter": "compliance_slope",
            "value": cfg.compliance_slope,
            "source": "assumed (F1 audit / Phase 17)",
            "status": "ASSUMED",
            "notes": "Compliance multiplier slope"
        },
        {
            "parameter": "compliance_acquisition_reduction",
            "value": cfg.compliance_acquisition_reduction,
            "source": "assumed (Phase 17 audit F5)",
            "status": "ASSUMED",
            "notes": "Direct transmission acquisition reduction from compliance"
        },
        {
            "parameter": "area_risk_medium_threshold",
            "value": cfg.area_risk_medium_threshold,
            "source": "assumed (Phase 17 audit F5)",
            "status": "ASSUMED",
            "notes": "Incidence rate threshold for medium area risk band"
        },
        {
            "parameter": "area_risk_critical_threshold",
            "value": cfg.area_risk_critical_threshold,
            "source": "assumed (Phase 17 audit F5)",
            "status": "ASSUMED",
            "notes": "Incidence rate threshold for critical area risk band"
        },
        {
            "parameter": "external_inflow_fraction",
            "value": cfg.external_inflow_fraction,
            "source": "assumed (Phase 17 audit F5)",
            "status": "ASSUMED",
            "notes": "External patient inflow fraction into regional hospitals"
        }
    ]


@app.get("/api/diorama")
def get_diorama_topology(region_id: str = "example_synthetic") -> Dict[str, Any]:
    """Provide isometric coordinates, areas, and multi-layer layout for city diorama visualization."""
    region_dir = Path(f"regions/{region_id}")
    if not region_dir.exists():
        region_dir = Path("regions/example_synthetic")

    areas_file = region_dir / "areas.csv"
    if not areas_file.exists():
        raise HTTPException(status_code=404, detail=f"No areas file found for region {region_id}")

    df_areas = pd.read_csv(areas_file)
    n_areas = len(df_areas)

    cols = int(np.ceil(np.sqrt(n_areas)))
    boroughs = []
    for idx, row in df_areas.iterrows():
        col_idx = idx % cols
        row_idx = idx // cols
        iso_x = (col_idx - row_idx) * 90
        iso_y = (col_idx + row_idx) * 45

        boroughs.append({
            "id": str(row.get("area_id", f"A{idx:02d}")),
            "name": str(row.get("name", row.get("area_id", f"Area {idx+1}"))),
            "population": int(row.get("population", 50000)),
            "density": float(row.get("density", 4500)),
            "iso_x": iso_x,
            "iso_y": iso_y,
            "layers": ["household", "school", "workplace", "healthcare", "community"]
        })

    return {
        "region_id": region_dir.name,
        "n_boroughs": len(boroughs),
        "boroughs": boroughs,
        "layers": [
            {"id": "household", "name": "Households & Residential", "color": "#4a90e2", "altitude": 0},
            {"id": "school", "name": "Schools & Education", "color": "#f5a623", "altitude": 30},
            {"id": "workplace", "name": "Commercial & Workplaces", "color": "#7ed321", "altitude": 60},
            {"id": "healthcare", "name": "Clinics & Hospitals", "color": "#d0021b", "altitude": 90},
            {"id": "transit", "name": "Commute & Transit Network", "color": "#9013fe", "altitude": 15}
        ]
    }


@app.post("/api/simulate")
def run_simulation_endpoint(req: SimulationRequest) -> Dict[str, Any]:
    """Execute replicate simulation with confidence intervals and full assumptions."""
    region_dir = Path(f"regions/{req.region_id}")
    if not region_dir.exists():
        region_dir = Path("regions/example_synthetic")

    disease_file = Path(f"diseases/{req.disease_id}.yaml")
    if not disease_file.exists():
        disease_file = Path("diseases/respiratory_generic.yaml")
    with open(disease_file, "r", encoding="utf-8") as f:
        d_pack = DiseasePack(**yaml.safe_load(f))

    scenario_file = Path(f"scenarios/{req.scenario_id}.yaml")
    if not scenario_file.exists():
        scenario_file = Path("scenarios/targeted_containment.yaml")
    with open(scenario_file, "r", encoding="utf-8") as f:
        s_pack = ScenarioPack(**yaml.safe_load(f))

    if req.horizon_days:
        s_pack.horizon_days = req.horizon_days

    s_pack.behavior_mode = req.behavior_mode

    pop = build_synthetic_population(
        region_dir=region_dir,
        scale_agents=req.scale_agents,
        random_seed=req.random_seed
    )

    summary = run_replicates(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        n_replicates=req.n_replicates,
        base_seed=req.random_seed,
        behavior_mode=req.behavior_mode
    )

    return {
        "region_id": region_dir.name,
        "disease_id": d_pack.name,
        "scenario_id": s_pack.name,
        "behavior_mode": req.behavior_mode,
        "n_replicates": req.n_replicates,
        "scale_agents": req.scale_agents,
        "metrics": {
            "attack_rate": {
                "mean": summary.means["attack_rate"],
                "ci_lower": summary.ci_95_lower["attack_rate"],
                "ci_upper": summary.ci_95_upper["attack_rate"],
            },
            "peak_day": {
                "mean": summary.means["peak_day"],
                "ci_lower": summary.ci_95_lower["peak_day"],
                "ci_upper": summary.ci_95_upper["peak_day"],
            },
            "total_deaths": {
                "mean": summary.means["total_deaths"],
                "ci_lower": summary.ci_95_lower["total_deaths"],
                "ci_upper": summary.ci_95_upper["total_deaths"],
            },
            "peak_hospital_demand": {
                "mean": summary.means["peak_hospital_demand"],
                "ci_lower": summary.ci_95_lower["peak_hospital_demand"],
                "ci_upper": summary.ci_95_upper["peak_hospital_demand"],
            },
            "peak_icu_demand": {
                "mean": summary.means["peak_icu_demand"],
                "ci_lower": summary.ci_95_lower["peak_icu_demand"],
                "ci_upper": summary.ci_95_upper["peak_icu_demand"],
            }
        },
        "timeseries": {
            "replicate_seeds": [s.seed for s in summary.per_seed],
            "attack_rates": [s.attack_rate for s in summary.per_seed],
            "peak_days": [s.peak_day for s in summary.per_seed],
            "peak_hospital": [s.peak_hospital_demand for s in summary.per_seed]
        },
        "per_seed": [
            {
                "seed": s.seed,
                "attack_rate": s.attack_rate,
                "peak_day": s.peak_day,
                "total_deaths": s.total_deaths
            }
            for s in summary.per_seed
        ],
        "validation_status": "UNCALIBRATED",
        "validation_card_url": "/api/validation-card"
    }


@app.post("/api/what-if")
def compare_scenarios_endpoint(req: WhatIfRequest) -> Dict[str, Any]:
    """Compare two scenarios under paired replicate random seeds."""
    region_dir = Path(f"regions/{req.region_id}")
    if not region_dir.exists():
        region_dir = Path("regions/example_synthetic")

    disease_file = Path(f"diseases/{req.disease_id}.yaml")
    if not disease_file.exists():
        disease_file = Path("diseases/respiratory_generic.yaml")
    with open(disease_file, "r", encoding="utf-8") as f:
        d_pack = DiseasePack(**yaml.safe_load(f))

    with open(f"scenarios/{req.scenario_a}.yaml", "r", encoding="utf-8") as f:
        s_pack_a = ScenarioPack(**yaml.safe_load(f))

    with open(f"scenarios/{req.scenario_b}.yaml", "r", encoding="utf-8") as f:
        s_pack_b = ScenarioPack(**yaml.safe_load(f))

    pop = build_synthetic_population(
        region_dir=region_dir,
        scale_agents=req.scale_agents,
        random_seed=req.random_seed
    )

    summary = run_replicates(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack_a,
        paired_scenario=s_pack_b,
        n_replicates=req.n_replicates,
        base_seed=req.random_seed
    )

    return {
        "scenario_a": req.scenario_a,
        "scenario_b": req.scenario_b,
        "n_replicates": req.n_replicates,
        "means_a": summary.means,
        "delta_means": summary.delta_means,
        "delta_ci_95_lower": summary.delta_ci_95_lower,
        "delta_ci_95_upper": summary.delta_ci_95_upper,
        "comparison": {
            "delta_attack_rate": summary.delta_means.get("attack_rate", 0.0) if summary.delta_means else 0.0,
            "delta_deaths": summary.delta_means.get("total_deaths", 0.0) if summary.delta_means else 0.0,
            "delta_peak_hospital": summary.delta_means.get("peak_hospital_demand", 0.0) if summary.delta_means else 0.0
        }
    }


# ------------------------------------------------------------------------------
# Gemini Policy Advisor Consultation (Stage B4 & R3.3)
# ------------------------------------------------------------------------------
class AdvisorConsultRequest(BaseModel):
    job_id: Optional[str] = None
    prompt: Optional[str] = "Analyze current simulation state and provide policy recommendations."
    simulation_context: Optional[Dict[str, Any]] = None


@app.post("/api/advisor/consult")
async def consult_advisor(req: AdvisorConsultRequest):
    """Consult the Gemini Policy Advisor using server-side stored run telemetry (no canned fallback)."""
    from episwarm.advisor.llm_client import LLMAgentRuntime
    from episwarm.api.v1.runs import job_manager

    ctx = req.simulation_context or {}
    target_job_id = req.job_id or ctx.get("job_id")
    summary = job_manager.get_summary(target_job_id) if target_job_id else None
    cap = job_manager.get_capacity(target_job_id) if target_job_id else None
    job = job_manager.get_job(target_job_id) if target_job_id else None

    if summary is not None and job is not None:
        case_name = f"{summary.region_loaded} ({summary.pack_status})"
        pop_scale = summary.scale_agents
        scenario_policy = summary.scenario_id
        day = job.current_day
        horizon = job.total_days
        peak_cases = int(round(summary.metrics.peak_hospital_demand.mean))
        peak_beds = int(round(summary.metrics.peak_hospital_demand.mean))
        bed_capacity = int(round(cap.hospital_capacity_beds)) if cap else 0
        breached = bool(cap and (cap.overflow_days_hospital > 0 or cap.overflow_days_icu > 0))
        hosp_pct = round((peak_beds / bed_capacity) * 100, 1) if bed_capacity > 0 else None
        deaths = int(round(summary.metrics.total_deaths.mean))
        caveats = f"Validation: {summary.validation_status}; Synthetic: {summary.synthetic}; Pack status: {summary.pack_status}."
    else:
        return {
            "available": False,
            "status": "advisor_unavailable",
            "model": "none",
            "fallback": True,
            "response": "Advisor unavailable: a valid completed job_id is required to build server-side telemetry.",
        }

    system_prompt = (
        "You are the Senior Epidemiological Policy Advisor for EpiSwarm Studio, advising a government health authority. "
        "Analyze the outbreak simulation trajectory honestly, rigorously, and objectively using only the server-side telemetry provided. "
        "Explicitly note data-quality caveats (synthetic/assumed inputs and validation status)."
    )

    user_query = req.prompt or "Provide comprehensive situation analysis and top 2 recommended policy interventions based on this simulation."
    cap_line = (
        f"{peak_beds:,} beds against {bed_capacity:,} capacity ({hosp_pct}% occupancy)"
        if bed_capacity > 0
        else f"{peak_beds:,} hospital demand (capacity unconstrained / not provided)"
    )
    full_prompt = (
        f"### Server-Side Simulation Telemetry\n"
        f"- **Job ID**: {target_job_id}\n"
        f"- **Case / Region**: {case_name}\n"
        f"- **Data Caveats**: {caveats}\n"
        f"- **Synthetic Population Scale**: {pop_scale:,} agents\n"
        f"- **Active Intervention Scenario**: {scenario_policy}\n"
        f"- **Simulated Timeline**: Day {day} of {horizon}\n"
        f"- **Peak Acute Hospital Demand**: {cap_line}\n"
        f"- **Capacity Breach Status**: {'CRITICAL BREACH' if breached else 'WITHIN NOMINAL CAPACITY'}\n"
        f"- **Total Cumulative Deaths**: {deaths:,} fatalities\n\n"
        f"### Authority Official Inquiry:\n{user_query}"
    )

    runtime = LLMAgentRuntime(
        agent_name="health_authority_advisor",
        system_instruction=system_prompt,
    )

    response_text, transcript = runtime.run(
        user_prompt=full_prompt,
        fallback_fn=lambda: "ADVISOR_UNAVAILABLE",
    )

    if transcript.fallback or response_text == "ADVISOR_UNAVAILABLE":
        return {
            "available": False,
            "status": "advisor_unavailable",
            "model": transcript.model,
            "fallback": True,
            "response": "Advisor unavailable: LLM backend is not reachable or not configured.",
            "timestamp": transcript.timestamp,
        }

    return {
        "available": True,
        "status": "ok",
        "model": transcript.model,
        "fallback": False,
        "response": response_text,
        "timestamp": transcript.timestamp,
        "context_summary": {
            "day": day,
            "horizon": horizon,
            "hospital_occupancy_pct": hosp_pct,
            "total_deaths": deaths,
        }
    }


# ------------------------------------------------------------------------------
# SPA Static File Serving (Stage B4)
# ------------------------------------------------------------------------------
web_dist = Path("web/dist")
if web_dist.exists():
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import FileResponse

    assets_dir = web_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa_assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str):
        # Never intercept API routes
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail=f"API endpoint '/{full_path}' not found.")
        candidate = web_dist / full_path
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(web_dist / "index.html")

