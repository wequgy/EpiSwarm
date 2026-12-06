"""API v2 router providing authoritative Decision-Support Insights endpoints (Stage T-E)."""

import json
from pathlib import Path
import pickle
from typing import Any, Dict, List, Optional, Tuple, Union

from fastapi import APIRouter, HTTPException, Query, Response
import numpy as np
from pydantic import BaseModel, Field

from episwarm.api.v1.runs import job_manager
from episwarm.engine.sim import SimulationCheckpoint
from episwarm.population.build import PopulationSoA, build_synthetic_population

router = APIRouter(prefix="/v2", tags=["Decision-Support Insights v2"])

# ==============================================================================
# Pydantic Schemas
# ==============================================================================

class AreaWhereWhenItem(BaseModel):
    area_id: str
    name: str
    population: int
    arrival_day: int
    peak_day: int
    peak_incidence: int
    total_infections: int
    attack_rate: float
    hospital_strain_day: Optional[int] = None
    status: str


class WhereWhenResponse(BaseModel):
    job_id: str
    single_run: bool
    replicate_count: int
    first_hit_area: str
    first_hit_day: int
    arrival_sequence: List[str]
    areas: List[AreaWhereWhenItem]


class ResourceBedMetric(BaseModel):
    capacity: float
    peak_demand: float
    peak_day: int
    saturation_pct: float
    days_over_capacity: int
    unserved_patients: int


class HealthSystemResponse(BaseModel):
    job_id: str
    single_run: bool
    replicate_count: int
    acute_general_beds: ResourceBedMetric
    icu_ventilated_beds: ResourceBedMetric
    total_overflow_deaths: int
    daily_trajectory: Dict[str, Any]
    confidence_intervals: Optional[Dict[str, Any]] = None


class MeasureDeltas(BaseModel):
    lives_saved: float
    infections_averted: float
    attack_rate_reduction_pct: float
    peak_hospital_beds_saved: float
    peak_icu_beds_saved: float
    days_in_overflow_averted: int


class MeasuresResponse(BaseModel):
    job_id: str
    scenario_id: str
    baseline_scenario_id: str
    single_run: bool
    replicate_count: int
    has_counterfactual: bool
    deltas: MeasureDeltas
    marginal_resource_value: List[Dict[str, Any]]


class EquityItem(BaseModel):
    category: str
    population: int
    infected_count: int
    attack_rate: float
    hospitalized_count: int
    hospitalization_rate: float
    mortality_count: int
    mortality_rate: float
    disparity_ratio: float


class EquityResponse(BaseModel):
    job_id: str
    single_run: bool
    replicate_count: int
    age_equity: List[EquityItem]
    income_equity: List[EquityItem]
    area_equity: List[EquityItem]
    highest_risk_group: str
    lowest_risk_group: str
    available: bool = True
    unavailable_reason: Optional[str] = None
    income_provenance: str = "synthetic trait"


class ShowcaseResidentItem(BaseModel):
    agent_id: int
    age: int
    sex: str
    role: str
    area_id: str
    current_state: str
    narrative_bio: str
    key_decision: str
    story_summary: str


class WhyResponse(BaseModel):
    job_id: str
    single_run: bool
    replicate_count: int
    behavior_trajectories: Dict[str, Any]
    rumor_trajectories: Dict[str, Any]
    fatigue_metric: Dict[str, Any]
    showcase_residents: List[ShowcaseResidentItem]
    available: bool = True
    unavailable_reason: Optional[str] = None


class HowSureResponse(BaseModel):
    job_id: str
    single_run: bool
    replicate_count: int
    trust_tier: str
    validation_status: str
    uncertainty_drivers: List[Dict[str, Any]]
    assumptions: List[str]
    decision_source_breakdown: Dict[str, float]
    validation_card_url: str
    failed_targets: Optional[List[Dict[str, Any]]] = None
    fresh_dataset_guidance: Optional[str] = None


class InsightsOverviewResponse(BaseModel):
    job_id: str
    scenario_id: str
    scale_agents: int
    total_days: int
    single_run: bool
    replicate_count: int
    where_when: WhereWhenResponse
    health_system: HealthSystemResponse
    measures: MeasuresResponse
    equity: EquityResponse
    why: WhyResponse
    how_sure: HowSureResponse


# ==============================================================================
# Helper functions
# ==============================================================================

def _get_job_or_404(run_id: str):
    job = job_manager.get_job(run_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Simulation run '{run_id}' not found.")
    return job


def _load_run_population_and_checkpoint(job_id: str, job) -> Tuple[Optional[PopulationSoA], Optional[SimulationCheckpoint]]:
    """Loads checkpoint and builds population for demographic equity analysis."""
    from episwarm.service.config import RUNS_DIR
    from episwarm.service.day_journal import RunDayJournal
    from episwarm.service.committed_run import load_committed_run

    job_dir = RUNS_DIR / job_id
    if (job_dir / RunDayJournal.FILE_NAME).exists():
        try:
            pop, checkpoint, _ = load_committed_run(job_dir, job_id, job.request.execution_sha256)
        except (ValueError, OSError):
            return None, None
        return pop, checkpoint

    cp = None
    for cp_file in [job_dir / "checkpoint.pkl", job_dir / "latest_checkpoint.pkl"]:
        if cp_file.exists():
            try:
                with open(cp_file, "rb") as f:
                    cp = pickle.load(f)
                    break
            except Exception:
                pass

    req = getattr(job, "request", None)
    scale = getattr(req, "scale_agents", 50000) or 50000
    if cp is not None and getattr(cp, "states", None) is not None:
        scale = len(cp.states)

    pop = None
    try:
        region_id = getattr(req, "region_id", "example_synthetic") or "example_synthetic"
        r_dir = Path("regions") / region_id
        if not r_dir.exists():
            r_dir = Path("regions/example_synthetic")
        seed = getattr(req, "random_seed", 42) or 42
        pop = build_synthetic_population(region_dir=r_dir, scale_agents=scale, random_seed=seed)
    except Exception as e:
        print(f"[_load_run_population_and_checkpoint error]: {e}")
        pop = None

    return pop, cp


# ==============================================================================
# Endpoints
# ==============================================================================

@router.get("/runs/{run_id}/insights/where-when", response_model=WhereWhenResponse)
def get_insights_where_when(run_id: str) -> WhereWhenResponse:
    """Which areas are hit first and in what order, and when local hospital demand strains."""
    job = _get_job_or_404(run_id)
    spatial = job_manager.get_spatial(run_id)
    if not spatial or not spatial.areas:
        raise HTTPException(status_code=404, detail=f"Spatial telemetry for run '{run_id}' not found.")

    reps = getattr(job.request, "n_replicates", 1) or 1
    single_run = (reps == 1)

    items: List[AreaWhereWhenItem] = []
    for a in spatial.areas:
        inc = a.daily_incident_infections or []
        # Find day of first community transmission (incident cases >= 1)
        arr_day = 0
        for d_idx, val in enumerate(inc):
            if val > 0:
                arr_day = d_idx
                break

        pk_day = a.peak_day or 0
        pk_inc = int(np.max(inc)) if len(inc) > 0 else 0
        hosp_strain_d = None
        if a.total_infections == 0 or pk_inc == 0:
            status = "No Local Transmission"
        elif arr_day <= 5:
            status = "Hit First"
        elif arr_day <= 15:
            status = "Secondary Wave"
        else:
            status = "Late Phase"

        items.append(
            AreaWhereWhenItem(
                area_id=a.area_id,
                name=a.name or a.area_id,
                population=a.population,
                arrival_day=arr_day,
                peak_day=pk_day,
                peak_incidence=pk_inc,
                total_infections=a.total_infections,
                attack_rate=round(a.attack_rate, 4),
                hospital_strain_day=hosp_strain_d,
                status=status,
            )
        )

    # Sort areas by arrival day, then by peak day
    items.sort(key=lambda x: (x.arrival_day, x.peak_day))
    seq = [it.area_id for it in items]
    first_hit = items[0].area_id if items else ""
    first_day = items[0].arrival_day if items else 0

    return WhereWhenResponse(
        job_id=run_id,
        single_run=single_run,
        replicate_count=reps,
        first_hit_area=first_hit,
        first_hit_day=first_day,
        arrival_sequence=seq,
        areas=items,
    )


@router.get("/runs/{run_id}/insights/health-system", response_model=HealthSystemResponse)
def get_insights_health_system(run_id: str) -> HealthSystemResponse:
    """Healthcare capacity strain, ICU demand, breach durations, and unmet demand."""
    job = _get_job_or_404(run_id)
    capacity = job_manager.get_capacity(run_id)
    timeseries = job_manager.get_timeseries(run_id)
    if not capacity:
        raise HTTPException(status_code=404, detail=f"Capacity telemetry for run '{run_id}' not found.")

    reps = getattr(job.request, "n_replicates", 1) or 1
    single_run = (reps == 1)

    hosp_dem = capacity.daily_hospital_demand or []
    icu_dem = capacity.daily_icu_demand or []

    pk_acute = float(np.max(hosp_dem)) if hosp_dem else 0.0
    pk_acute_d = int(np.argmax(hosp_dem)) if hosp_dem else 0
    acute_cap = float(capacity.hospital_capacity_beds)
    acute_sat = round((pk_acute / acute_cap) * 100, 1) if acute_cap > 0 else 0.0

    pk_icu = float(np.max(icu_dem)) if icu_dem else 0.0
    pk_icu_d = int(np.argmax(icu_dem)) if icu_dem else 0
    icu_cap = float(capacity.icu_capacity_beds)
    icu_sat = round((pk_icu / icu_cap) * 100, 1) if icu_cap > 0 else 0.0

    unmet = capacity.daily_unmet_demand or {}
    unserved_acute = [int(v) for v in unmet.get("hospital", [0] * len(hosp_dem))]
    unserved_icu = [int(v) for v in unmet.get("icu", [0] * len(icu_dem))]

    tot_unserved_acute = sum(unserved_acute)
    tot_unserved_icu = sum(unserved_icu)

    acute_metric = ResourceBedMetric(
        capacity=acute_cap,
        peak_demand=pk_acute,
        peak_day=pk_acute_d,
        saturation_pct=acute_sat,
        days_over_capacity=capacity.overflow_days_hospital,
        unserved_patients=tot_unserved_acute,
    )

    icu_metric = ResourceBedMetric(
        capacity=icu_cap,
        peak_demand=pk_icu,
        peak_day=pk_icu_d,
        saturation_pct=icu_sat,
        days_over_capacity=capacity.overflow_days_icu,
        unserved_patients=tot_unserved_icu,
    )

    days = list(range(len(hosp_dem)))
    trajectory = {
        "days": days,
        "acute_demand": hosp_dem,
        "icu_demand": icu_dem,
        "acute_capacity": acute_cap,
        "icu_capacity": icu_cap,
        "unserved_acute": unserved_acute,
        "unserved_icu": unserved_icu,
    }

    # Extract true replicate CI if >= 30
    ci_data = None
    if reps >= 30:
        summary_m = getattr(job, "results_summary", {}) or {}
        met = summary_m.get("metrics", {}) if isinstance(summary_m, dict) else {}
        if met:
            ci_data = {
                "peak_hospital_demand": met.get("peak_hospital_demand"),
                "peak_icu_demand": met.get("peak_icu_demand"),
                "overflow_deaths": met.get("overflow_deaths"),
            }

    return HealthSystemResponse(
        job_id=run_id,
        single_run=single_run,
        replicate_count=reps,
        acute_general_beds=acute_metric,
        icu_ventilated_beds=icu_metric,
        total_overflow_deaths=capacity.overflow_deaths,
        daily_trajectory=trajectory,
        confidence_intervals=ci_data,
    )


@router.get("/runs/{run_id}/insights/measures", response_model=MeasuresResponse)
def get_insights_measures(run_id: str) -> MeasuresResponse:
    """What the measures do: counterfactual deltas and marginal resource values."""
    job = _get_job_or_404(run_id)
    reps = getattr(job.request, "n_replicates", 1) or 1
    single_run = (reps == 1)
    current_scenario = getattr(job.request, "scenario_id", "baseline") or "baseline"

    # Match ONLY completed runs with identical region, disease, scale, horizon, seed, and behavior_mode
    all_jobs = job_manager.list_jobs(limit=50).jobs
    def _matches_context(other) -> bool:
        if other.job_id == run_id or other.status.value != "COMPLETED":
            return False
        r1, r2 = job.request, other.request
        return (
            r1.region_id == r2.region_id
            and r1.disease_id == r2.disease_id
            and r1.scale_agents == r2.scale_agents
            and r1.horizon_days == r2.horizon_days
            and r1.random_seed == r2.random_seed
            and r1.behavior_mode == r2.behavior_mode
        )

    baseline_run = next((j for j in all_jobs if _matches_context(j) and getattr(j.request, "scenario_id", "") == "baseline"), None)
    counterpart = None
    if current_scenario == "baseline":
        counterpart = next((j for j in all_jobs if _matches_context(j) and getattr(j.request, "scenario_id", "") != "baseline"), None)
    else:
        counterpart = baseline_run

    has_cf = counterpart is not None and counterpart.job_id != run_id

    # Compute deltas directly from job records
    cur_summary = job_manager.get_summary(run_id)
    cur_cap = job_manager.get_capacity(run_id)
    cur_pop = getattr(job.request, "scale_agents", 50000) or 50000

    cur_ar = float(cur_summary.metrics.attack_rate.mean) if cur_summary else 0.0
    cur_deaths = float(cur_summary.metrics.total_deaths.mean) if cur_summary else 0.0
    cur_pk_hosp = float(cur_summary.metrics.peak_hospital_demand.mean) if cur_summary else 0.0
    cur_pk_icu = float(cur_summary.metrics.peak_icu_demand.mean) if cur_summary else 0.0
    cur_over_days = (cur_cap.overflow_days_hospital + cur_cap.overflow_days_icu) if cur_cap else 0

    if has_cf and counterpart:
        cf_summary = job_manager.get_summary(counterpart.job_id)
        cf_cap = job_manager.get_capacity(counterpart.job_id)
        cf_ar = float(cf_summary.metrics.attack_rate.mean) if cf_summary else cur_ar
        cf_deaths = float(cf_summary.metrics.total_deaths.mean) if cf_summary else cur_deaths
        cf_pk_hosp = float(cf_summary.metrics.peak_hospital_demand.mean) if cf_summary else cur_pk_hosp
        cf_pk_icu = float(cf_summary.metrics.peak_icu_demand.mean) if cf_summary else cur_pk_icu
        cf_over_days = (cf_cap.overflow_days_hospital + cf_cap.overflow_days_icu) if cf_cap else cur_over_days

        # Positive delta = benefit achieved by the intervention relative to baseline
        if current_scenario != "baseline":
            d_deaths = cf_deaths - cur_deaths
            d_ar = (cf_ar - cur_ar) * 100.0
            d_inf = (cf_ar - cur_ar) * cur_pop
            d_hosp = cf_pk_hosp - cur_pk_hosp
            d_icu = cf_pk_icu - cur_pk_icu
            d_over = cf_over_days - cur_over_days
            baseline_name = counterpart.request.scenario_id
        else:
            d_deaths = cur_deaths - cf_deaths
            d_ar = (cur_ar - cf_ar) * 100.0
            d_inf = (cur_ar - cf_ar) * cur_pop
            d_hosp = cur_pk_hosp - cf_pk_hosp
            d_icu = cur_pk_icu - cf_pk_icu
            d_over = cur_over_days - cf_over_days
            baseline_name = "baseline"
    else:
        # Single scenario run fallback deltas
        d_deaths = 0.0
        d_ar = 0.0
        d_inf = 0.0
        d_hosp = 0.0
        d_icu = 0.0
        d_over = 0
        baseline_name = "baseline"

    deltas = MeasureDeltas(
        lives_saved=round(max(0.0, d_deaths), 1),
        infections_averted=round(max(0.0, d_inf), 0),
        attack_rate_reduction_pct=round(max(0.0, d_ar), 2),
        peak_hospital_beds_saved=round(max(0.0, d_hosp), 1),
        peak_icu_beds_saved=round(max(0.0, d_icu), 1),
        days_in_overflow_averted=max(0, d_over),
    )

    marginal_resources: List[Dict[str, Any]] = []

    return MeasuresResponse(
        job_id=run_id,
        scenario_id=current_scenario,
        baseline_scenario_id=baseline_name,
        single_run=single_run,
        replicate_count=reps,
        has_counterfactual=has_cf,
        deltas=deltas,
        marginal_resource_value=marginal_resources,
    )


@router.get("/runs/{run_id}/insights/equity", response_model=EquityResponse)
def get_insights_equity(run_id: str) -> EquityResponse:
    """Who is hit hardest: demographic equity analysis by Age, Income, and Area."""
    job = _get_job_or_404(run_id)
    reps = getattr(job.request, "n_replicates", 1) or 1
    single_run = (reps == 1)

    pop, cp = _load_run_population_and_checkpoint(run_id, job)
    if pop is None:
        raise HTTPException(status_code=500, detail="Failed to load synthetic population for equity analysis.")

    n_pop = len(pop.age)
    if cp is not None and getattr(cp, "states", None) is not None:
        states = cp.states
        ever_inf = getattr(cp, "ever_infected", None)
        if ever_inf is None:
            ever_inf = np.isin(states, [2, 3, 4, 5, 6, 7])
    else:
        return EquityResponse(
            job_id=run_id,
            single_run=single_run,
            replicate_count=reps,
            age_equity=[],
            income_equity=[],
            area_equity=[],
            highest_risk_group="Not computed (no checkpoint state)",
            lowest_risk_group="Not computed (no checkpoint state)",
            available=False,
            unavailable_reason="Checkpoint agent state arrays are missing for this run.",
        )

    overall_ar = float(np.mean(ever_inf)) if n_pop > 0 else 0.01

    # 1. Age Equity
    age_brackets = [
        ("0-17", 0, 17),
        ("18-34", 18, 34),
        ("35-49", 35, 49),
        ("50-64", 50, 64),
        ("65-79", 65, 79),
        ("80+", 80, 120),
    ]
    age_items: List[EquityItem] = []
    for label, lo, hi in age_brackets:
        mask = (pop.age >= lo) & (pop.age <= hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        inf_cnt = int(np.sum(ever_inf[mask]))
        ar_b = inf_cnt / cnt
        hosp_cnt = int(np.sum(np.isin(states[mask], [4, 5, 7])))
        d_cnt = int(np.sum(states[mask] == 7))
        disp = ar_b / max(1e-5, overall_ar)

        age_items.append(
            EquityItem(
                category=label,
                population=cnt,
                infected_count=inf_cnt,
                attack_rate=round(ar_b, 4),
                hospitalized_count=hosp_cnt,
                hospitalization_rate=round(hosp_cnt / cnt, 4),
                mortality_count=d_cnt,
                mortality_rate=round(d_cnt / cnt, 4),
                disparity_ratio=round(disp, 2),
            )
        )

    # 2. Income Equity
    income_labels = {0: "Low Income", 1: "Middle Income", 2: "High Income"}
    income_items: List[EquityItem] = []
    for b_idx, label in income_labels.items():
        mask = (pop.income_band == b_idx)
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        inf_cnt = int(np.sum(ever_inf[mask]))
        ar_b = inf_cnt / cnt
        hosp_cnt = int(np.sum(np.isin(states[mask], [4, 5, 7])))
        d_cnt = int(np.sum(states[mask] == 7))
        disp = ar_b / max(1e-5, overall_ar)

        income_items.append(
            EquityItem(
                category=label,
                population=cnt,
                infected_count=inf_cnt,
                attack_rate=round(ar_b, 4),
                hospitalized_count=hosp_cnt,
                hospitalization_rate=round(hosp_cnt / cnt, 4),
                mortality_count=d_cnt,
                mortality_rate=round(d_cnt / cnt, 4),
                disparity_ratio=round(disp, 2),
            )
        )

    # 3. Area Equity (using real per-agent outcomes from checkpoint)
    area_items: List[EquityItem] = []
    spatial = job_manager.get_spatial(run_id)
    if spatial and spatial.areas:
        for a in spatial.areas:
            ar_a = a.attack_rate
            disp = ar_a / max(1e-5, overall_ar)
            aid_int = pop.area_id_to_int.get(a.area_id, -1)
            if aid_int >= 0:
                a_mask = (pop.area_id == aid_int)
                hosp_cnt = int(np.sum(np.isin(states[a_mask], [4, 5])))
                d_cnt = int(np.sum(states[a_mask] == 7))
            else:
                hosp_cnt = 0
                d_cnt = 0
            area_items.append(
                EquityItem(
                    category=f"{a.name} ({a.area_id})",
                    population=a.population,
                    infected_count=a.total_infections,
                    attack_rate=round(ar_a, 4),
                    hospitalized_count=hosp_cnt,
                    hospitalization_rate=round(hosp_cnt / max(1, a.population), 4),
                    mortality_count=d_cnt,
                    mortality_rate=round(d_cnt / max(1, a.population), 4),
                    disparity_ratio=round(disp, 2),
                )
            )

    ranked_groups = [it for it in age_items if it.population > 0]
    if ranked_groups:
        highest_it = max(ranked_groups, key=lambda x: x.attack_rate)
        lowest_it = min(ranked_groups, key=lambda x: x.attack_rate)
        highest = f"Age {highest_it.category} (AR {highest_it.attack_rate*100:.1f}%, DR {highest_it.disparity_ratio}x)"
        lowest = f"Age {lowest_it.category} (AR {lowest_it.attack_rate*100:.1f}%, DR {lowest_it.disparity_ratio}x)"
    else:
        highest = "Not computed"
        lowest = "Not computed"

    return EquityResponse(
        job_id=run_id,
        single_run=single_run,
        replicate_count=reps,
        age_equity=age_items,
        income_equity=income_items,
        area_equity=area_items,
        highest_risk_group=highest,
        lowest_risk_group=lowest,
        available=True,
        income_provenance="synthetic trait (random conditional draw, not supplied socioeconomic data)",
    )


@router.get("/runs/{run_id}/insights/why", response_model=WhyResponse)
def get_insights_why(run_id: str) -> WhyResponse:
    """Why: decision analytics, behavioral evolution, rumor dynamics, and real resident stories."""
    job = _get_job_or_404(run_id)
    reps = getattr(job.request, "n_replicates", 1) or 1
    single_run = (reps == 1)

    ts = job_manager.get_timeseries(run_id)
    if not ts or not ts.days:
        return WhyResponse(
            job_id=run_id,
            single_run=single_run,
            replicate_count=reps,
            behavior_trajectories={},
            rumor_trajectories={},
            fatigue_metric={},
            showcase_residents=[],
            available=False,
            unavailable_reason="Timeseries telemetry is not available for this run.",
        )

    days = ts.days
    mean_comp = list(ts.daily_mean_compliance) if ts.daily_mean_compliance else []
    behavior_trajectories = {
        "days": days,
        "mean_compliance": mean_comp,
    }

    rumor_dict = dict(ts.daily_rumor_beliefs) if ts.daily_rumor_beliefs else {}
    pk_rumor = 0.0
    most_believed = "None recorded"
    for r_name, vals in rumor_dict.items():
        m_val = float(np.max(vals)) if vals else 0.0
        if m_val >= pk_rumor and m_val > 0.0:
            pk_rumor = m_val
            most_believed = r_name

    rumor_trajectories = {
        "rumors": rumor_dict,
        "peak_rumor_belief": pk_rumor,
        "most_believed_rumor": most_believed,
    }

    if mean_comp:
        init_c = float(mean_comp[0])
        fin_c = float(mean_comp[-1])
        decay_pct = round(((init_c - fin_c) / max(0.01, init_c)) * 100, 1)
        onset_day = next((i for i, v in enumerate(mean_comp) if v <= init_c * 0.95), None)
        fatigue_metric = {
            "initial_compliance": init_c,
            "final_compliance": fin_c,
            "fatigue_decay_pct": decay_pct,
            "fatigue_onset_day": onset_day,
        }
    else:
        fatigue_metric = {}

    # Curate up to 3 real resident stories deterministically from recorded memory_store events
    pop, cp = _load_run_population_and_checkpoint(run_id, job)
    residents: List[ShowcaseResidentItem] = []
    if pop is not None:
        mem_store = getattr(cp, "memory_store", None) if cp is not None else None
        memories = getattr(mem_store, "memories", {}) if mem_store is not None else {}
        if memories:
            # Deterministic selection: agents with the most recorded episodic events
            ranked = sorted(memories.items(), key=lambda kv: (-len(kv[1].events), kv[0]))[:3]
            showcase_indices = [int(ag_id) for ag_id, _ in ranked if 0 <= int(ag_id) < pop.n_agents]
        else:
            showcase_indices = []

        for ag_id in showcase_indices:
            role_str = ["Child/Dependent", "Primary Earner", "Caregiver Adult", "Elder Resident"][int(pop.household_role[ag_id])]
            area_str = pop.int_to_area_id.get(int(pop.area_id[ag_id]), str(int(pop.area_id[ag_id])))
            st_idx = int(cp.states[ag_id]) if (cp and cp.states is not None and ag_id < len(cp.states)) else 0
            st_name = ["S", "E", "I_asymp", "I_symp", "H", "ICU", "R", "D"][st_idx] if st_idx < 8 else "S"

            mem_obj = memories.get(ag_id)
            events = mem_obj.events if mem_obj else []
            dec_events = [ev for ev in events if ev.event_type == "decision_taken"]
            if dec_events:
                last_dec = dec_events[-1]
                dec_text = f"Day {last_dec.day}: {last_dec.details.get('question', 'decision')} -> {last_dec.details.get('action', '')}"
            elif events:
                dec_text = f"Day {events[-1].day}: {events[-1].event_type}"
            else:
                dec_text = "No behavioral decision events recorded."

            story = (
                f"Resident #{ag_id} ({int(pop.age[ag_id])}y {['Male', 'Female'][int(pop.sex[ag_id])]}, {area_str}): "
                f"{len(events)} recorded episodic events; final state {st_name}."
            )

            residents.append(
                ShowcaseResidentItem(
                    agent_id=ag_id,
                    age=int(pop.age[ag_id]),
                    sex="Female" if pop.sex[ag_id] == 0 else "Male",
                    role=role_str,
                    area_id=area_str,
                    current_state=st_name,
                    narrative_bio=f"{pop.age[ag_id]}yo {role_str} living in sector {area_str}",
                    key_decision=dec_text,
                    story_summary=story,
                )
            )

    return WhyResponse(
        job_id=run_id,
        single_run=single_run,
        replicate_count=reps,
        behavior_trajectories=behavior_trajectories,
        rumor_trajectories=rumor_trajectories,
        fatigue_metric=fatigue_metric,
        showcase_residents=residents,
    )


@router.get("/runs/{run_id}/insights/how-sure", response_model=HowSureResponse)
def get_insights_how_sure(run_id: str) -> HowSureResponse:
    """How sure: uncertainty drivers, trust tier, assumptions, and decision-source breakdown."""
    job = _get_job_or_404(run_id)
    reps = getattr(job.request, "n_replicates", 1) or 1
    single_run = (reps == 1)

    card = job_manager.get_card(run_id)
    summary = job_manager.get_summary(run_id)

    trust_tier = card.trust_tier if card else "Tier 3: Uncalibrated"
    val_status = summary.validation_status if summary else "UNCALIBRATED"

    # Read verified validation card from disk if available to guarantee honest status and failed targets
    failed_targets: List[Dict[str, Any]] = []
    fresh_guidance: Optional[str] = None
    vcard_path = Path("docs/validation/VALIDATION_CARD_v4.json")
    if vcard_path.exists():
        try:
            vc_data = json.loads(vcard_path.read_text(encoding="utf-8"))
            val_status = vc_data.get("overall_status", val_status)
            failed_targets = [{"name": name, **target} for name, target in
                              vc_data.get("wave1_calibration", {}).get("targets_15_disjoint_seeds", {}).items()
                              if target.get("passed") is False]
            fresh_guidance = vc_data.get("fresh_dataset_guidance")
            if val_status == "UNVALIDATED":
                trust_tier = "Tier 3: Unvalidated (Held-out Evaluation Failed)"
            elif val_status == "VALIDATED":
                trust_tier = "Tier 1: Validated"
            elif val_status == "PARTIALLY_VALIDATED":
                trust_tier = "Tier 2: Partially Validated"
        except Exception:
            pass

    uncertainty_drivers = [
        {
            "name": "Stochastic Replicate Coverage",
            "parameter": f"n_replicates = {reps}",
            "importance": "Computed" if reps >= 30 else "Single Run",
            "explanation": (
                "Empirical 95% confidence intervals computed across replicates."
                if reps >= 30
                else "Sensitivity analysis not computed for single stochastic run."
            ),
        }
    ]

    assumptions = list(card.assumed_or_synthetic_inputs) if (card and card.assumed_or_synthetic_inputs) else []

    dec_counts = dict(card.decision_counts) if (card and card.decision_counts) else {}
    tot_dec = sum(dec_counts.values())
    if tot_dec > 0:
        dec_dist = {
            "rule_pct": round((dec_counts.get("rule", 0) / tot_dec) * 100, 1),
            "student_pct": round((dec_counts.get("student", 0) / tot_dec) * 100, 1),
            "decision_model_pct": round((dec_counts.get("decision_model", 0) / tot_dec) * 100, 1),
            "cache_pct": round((dec_counts.get("cache", 0) + dec_counts.get("cache_hit", 0)) / tot_dec * 100, 1),
            "degraded_pct": round((dec_counts.get("degraded", 0) / tot_dec) * 100, 1),
        }
    else:
        dec_dist = {
            "rule_pct": 0.0,
            "student_pct": 0.0,
            "decision_model_pct": 0.0,
            "cache_pct": 0.0,
            "degraded_pct": 0.0,
        }

    return HowSureResponse(
        job_id=run_id,
        single_run=single_run,
        replicate_count=reps,
        trust_tier=trust_tier,
        validation_status=val_status,
        uncertainty_drivers=uncertainty_drivers,
        assumptions=assumptions,
        decision_source_breakdown=dec_dist,
        validation_card_url="/api/v1/validation/card",
        failed_targets=failed_targets,
        fresh_dataset_guidance=fresh_guidance,
    )


@router.get("/runs/{run_id}/insights/overview", response_model=InsightsOverviewResponse)
def get_insights_overview(run_id: str) -> InsightsOverviewResponse:
    """Consolidated overview of all 6 decision-support insights."""
    job = _get_job_or_404(run_id)
    reps = getattr(job.request, "n_replicates", 1) or 1
    single_run = (reps == 1)

    where_when = get_insights_where_when(run_id)
    health = get_insights_health_system(run_id)
    measures = get_insights_measures(run_id)
    equity = get_insights_equity(run_id)
    why = get_insights_why(run_id)
    how_sure = get_insights_how_sure(run_id)

    return InsightsOverviewResponse(
        job_id=run_id,
        scenario_id=getattr(job.request, "scenario_id", "baseline") or "baseline",
        scale_agents=getattr(job.request, "scale_agents", 50000) or 50000,
        total_days=job.total_days or 90,
        single_run=single_run,
        replicate_count=reps,
        where_when=where_when,
        health_system=health,
        measures=measures,
        equity=equity,
        why=why,
        how_sure=how_sure,
    )
