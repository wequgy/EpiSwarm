"""API v2 router providing Population and Agent Explorer endpoints (Stage T-D, fix T7)."""

import csv
import io
import json
from pathlib import Path
import pickle
import time
from typing import Any, Dict, List, Optional, Tuple, Union

from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
import numpy as np
from pydantic import BaseModel, Field

from episwarm.api.v1.runs import job_manager
from episwarm.api.v2.live import ACTIVE_LIVE_RUNS
from episwarm.behavior.memory import AgentMemoryStore
from episwarm.service.committed_run import load_committed_run
from episwarm.service.config import RUNS_DIR
from episwarm.service.day_journal import DayCommitError, RunDayJournal
from episwarm.engine.sim import SimulationCheckpoint
from episwarm.population.build import PopulationSoA, build_synthetic_population

router = APIRouter(prefix="/v2", tags=["Population and Agent Explorer v2"])

# In-memory LRU-style cache for population objects to make paginated queries sub-millisecond
_POPULATION_CACHE: Dict[str, Tuple[PopulationSoA, Optional[SimulationCheckpoint], Optional[AgentMemoryStore], List[str]]] = {}

ROLE_MAP = {0: "Child/Dependent", 1: "Primary Earner", 2: "Caregiver Adult", 3: "Elder Resident"}
ROUTINE_MAP = {
    0: "Student / Youth",
    1: "Office / Commercial",
    2: "Shift / Industrial",
    3: "Informal Market",
    4: "Homemaker",
    5: "Retired / Home",
}
INCOME_MAP = {0: "Low", 1: "Middle", 2: "High"}
DEFAULT_STATE_NAMES = ["S", "E", "I_asymp", "I_symp", "H", "ICU", "R", "D"]


# ==============================================================================
# Pydantic Schemas
# ==============================================================================

class AgentSummaryItem(BaseModel):
    agent_id: int
    area_id: str
    age: int
    sex: str
    household_id: int
    role: str
    routine: str
    income_band: str
    current_state: str
    compliance: float
    trust: float
    risk_tolerance: float
    rumor_susceptibility: float
    ever_infected: bool
    is_isolating: bool
    is_masking: bool
    is_vaccinated: bool


class AgentListResponse(BaseModel):
    job_id: str
    total_population: int
    filtered_count: int
    page: int
    page_size: int
    total_pages: int
    agents: List[AgentSummaryItem]


class HouseholdMember(BaseModel):
    agent_id: int
    age: int
    sex: str
    role: str
    current_state: str
    ever_infected: bool


class MemoryLogItem(BaseModel):
    day: int
    event_type: str
    details: Dict[str, Any]
    summary: str


class DecisionLogItem(BaseModel):
    day: int
    trigger: str
    question: str
    context_hash: str
    option_probabilities: Dict[str, float]
    sampled_action: str
    backend: str


class AgentDossierResponse(BaseModel):
    agent_id: int
    job_id: str
    demographics: Dict[str, Any]
    household: Dict[str, Any]
    routine: Dict[str, Any]
    risk_factors: Dict[str, Any]
    traits: Dict[str, Any]
    state_history: Dict[str, Any]
    narrative_bio: str
    memory_log: List[MemoryLogItem]
    decision_log: List[DecisionLogItem]


class AgePyramidBracket(BaseModel):
    bracket: str
    male_count: int
    female_count: int


class PopulationSummaryResponse(BaseModel):
    job_id: str
    total_agents: int
    mean_age: float
    female_percentage: float
    unique_households: int
    age_pyramid: List[AgePyramidBracket]
    household_sizes: Dict[str, int]
    role_distribution: Dict[str, int]
    routine_distribution: Dict[str, int]
    income_distribution: Dict[str, int]
    trait_distributions: Dict[str, List[int]]


# ==============================================================================
# Helper: Population & State Resolver
# ==============================================================================

def resolve_job_population_and_state(
    job_id: str,
) -> Tuple[PopulationSoA, Optional[SimulationCheckpoint], Optional[AgentMemoryStore], List[str], Path]:
    """Resolve population SoA, simulation checkpoint, episodic memory, and state labels for a job."""
    storage_dir = RUNS_DIR / job_id
    if (storage_dir / RunDayJournal.FILE_NAME).exists():
        job = job_manager.get_job(job_id)
        if not job or not job.request.execution_sha256:
            raise HTTPException(404, "No manifest for this run")
        try:
            pop, checkpoint, states = load_committed_run(storage_dir, job_id, job.request.execution_sha256)
        except (ValueError, OSError) as exc:
            raise HTTPException(409, str(exc)) from exc
        return pop, checkpoint, getattr(checkpoint, "memory_store", None), states, storage_dir

    # 1. Active live run in memory
    if job_id in ACTIVE_LIVE_RUNS:
        live_run = ACTIVE_LIVE_RUNS[job_id]
        state_names = [s.name for s in live_run.disease_pack.states] if live_run.disease_pack and live_run.disease_pack.states else DEFAULT_STATE_NAMES
        cp = live_run.checkpoint
        mem = getattr(cp, "memory_store", None)
        return live_run.pop, cp, mem, state_names, storage_dir

    # 2. Check in-memory population cache
    if job_id in _POPULATION_CACHE:
        pop, cp, mem, state_names = _POPULATION_CACHE[job_id]
        return pop, cp, mem, state_names, storage_dir

    # 3. Job from JobManager SQLite database
    job = job_manager.get_job(job_id)
    if job and job.request:
        req = job.request
        region_id = req.region_id or "example_synthetic"
        r_dir = Path("regions") / region_id
        if not r_dir.exists():
            r_dir = Path("regions/example_synthetic")

        pop = build_synthetic_population(
            region_dir=r_dir,
            scale_agents=req.scale_agents or 50000,
            random_seed=req.random_seed or 42,
        )

        cp: Optional[SimulationCheckpoint] = None
        for cp_file in ["latest_checkpoint.pkl", "checkpoint.pkl"]:
            p = storage_dir / cp_file
            if p.exists():
                try:
                    with open(p, "rb") as f:
                        cp = pickle.load(f)
                    break
                except Exception:
                    pass

        mem = getattr(cp, "memory_store", None) if cp else None
        state_names = DEFAULT_STATE_NAMES
        _POPULATION_CACHE[job_id] = (pop, cp, mem, state_names)
        return pop, cp, mem, state_names, storage_dir

    # 4. Fallback for test / demo jobs if storage directory exists or fallback synthetic
    if storage_dir.exists() or job_id.startswith("test_") or job_id in ("demo", "default"):
        cp = None
        for cp_file in ["latest_checkpoint.pkl", "checkpoint.pkl"]:
            p = storage_dir / cp_file
            if p.exists():
                try:
                    with open(p, "rb") as f:
                        cp = pickle.load(f)
                    break
                except Exception:
                    pass

        scale_agents = len(cp.states) if (cp is not None and hasattr(cp, "states")) else 500
        pop = build_synthetic_population(
            region_dir=Path("regions/example_synthetic"),
            scale_agents=scale_agents,
            random_seed=42,
        )
        mem = getattr(cp, "memory_store", None) if cp else None
        state_names = DEFAULT_STATE_NAMES
        _POPULATION_CACHE[job_id] = (pop, cp, mem, state_names)
        return pop, cp, mem, state_names, storage_dir

    raise HTTPException(status_code=404, detail=f"Simulation job '{job_id}' not found.")


def apply_agent_filters(
    pop: PopulationSoA,
    cp: Optional[SimulationCheckpoint],
    state_names: List[str],
    area_id: Optional[str] = None,
    age_min: Optional[int] = None,
    age_max: Optional[int] = None,
    role: Optional[str] = None,
    routine: Optional[str] = None,
    current_state: Optional[str] = None,
    ever_infected: Optional[bool] = None,
    ever_isolated: Optional[bool] = None,
    believed_rumor: Optional[bool] = None,
    trust_min: Optional[float] = None,
    trust_max: Optional[float] = None,
    compliance_min: Optional[float] = None,
    compliance_max: Optional[float] = None,
) -> np.ndarray:
    """Vectorized multi-dimensional filtering across population Structure-of-Arrays."""
    mask = np.ones(pop.n_agents, dtype=bool)

    # Area ID filter
    if area_id and area_id.upper() != "ALL":
        target_aids = [k for k, v in pop.int_to_area_id.items() if str(v) == area_id or str(k) == area_id]
        if target_aids:
            mask &= (pop.area_id == target_aids[0])

    # Age bounds
    if age_min is not None:
        mask &= (pop.age >= age_min)
    if age_max is not None:
        mask &= (pop.age <= age_max)

    # Household role
    if role and role.upper() != "ALL":
        target_role = [k for k, v in ROLE_MAP.items() if v.lower() == role.lower() or role.lower() in v.lower()]
        if target_role:
            mask &= (pop.household_role == target_role[0])

    # Routine template
    if routine and routine.upper() != "ALL":
        target_routine = [k for k, v in ROUTINE_MAP.items() if routine.lower() in v.lower()]
        if target_routine:
            mask &= (pop.routine_template == target_routine[0])

    # State and infection history
    if cp is not None:
        states = cp.states
        # State 0 is S; any non-zero state indicates infection experience
        ever_inf = (states != 0)
        if current_state and current_state.upper() != "ALL":
            if current_state in state_names:
                st_idx = state_names.index(current_state)
                mask &= (states == st_idx)
            else:
                # Match S, E, I, R, D abbreviations
                for idx_s, s_name in enumerate(state_names):
                    if current_state.lower() in s_name.lower():
                        mask &= (states == idx_s)
                        break

        if ever_infected is not None:
            mask &= (ever_inf if ever_infected else ~ever_inf)

        if ever_isolated is not None:
            is_iso = getattr(cp, "agent_isolating", np.zeros(pop.n_agents, dtype=bool))
            mask &= (is_iso if ever_isolated else ~is_iso)

        if believed_rumor is not None:
            if getattr(cp, "current_rumor_beliefs", None) is not None:
                rumor_believed = (cp.current_rumor_beliefs > 0.5)
            else:
                rumor_believed = (pop.rumor_susceptibility > 0.55)
            mask &= (rumor_believed if believed_rumor else ~rumor_believed)
    else:
        if ever_infected is True:
            mask &= np.zeros(pop.n_agents, dtype=bool)
        if believed_rumor is not None:
            rumor_believed = (pop.rumor_susceptibility > 0.55)
            mask &= (rumor_believed if believed_rumor else ~rumor_believed)

    # Trait ranges
    if trust_min is not None:
        mask &= (pop.trust >= trust_min)
    if trust_max is not None:
        mask &= (pop.trust <= trust_max)
    if compliance_min is not None:
        mask &= (pop.compliance >= compliance_min)
    if compliance_max is not None:
        mask &= (pop.compliance <= compliance_max)

    return mask


# ==============================================================================
# Endpoints
# ==============================================================================

@router.get("/runs/{job_id}/agents", response_model=AgentListResponse)
def list_agents(
    job_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    sort_by: str = Query(default="agent_id"),
    sort_dir: str = Query(default="asc"),
    area_id: Optional[str] = None,
    age_min: Optional[int] = None,
    age_max: Optional[int] = None,
    role: Optional[str] = None,
    routine: Optional[str] = None,
    current_state: Optional[str] = None,
    ever_infected: Optional[bool] = None,
    ever_isolated: Optional[bool] = None,
    believed_rumor: Optional[bool] = None,
    trust_min: Optional[float] = None,
    trust_max: Optional[float] = None,
    compliance_min: Optional[float] = None,
    compliance_max: Optional[float] = None,
) -> AgentListResponse:
    """Retrieve filtered, sorted, and paginated list of simulated agents in a run."""
    pop, cp, _, state_names, _ = resolve_job_population_and_state(job_id)

    mask = apply_agent_filters(
        pop=pop,
        cp=cp,
        state_names=state_names,
        area_id=area_id,
        age_min=age_min,
        age_max=age_max,
        role=role,
        routine=routine,
        current_state=current_state,
        ever_infected=ever_infected,
        ever_isolated=ever_isolated,
        believed_rumor=believed_rumor,
        trust_min=trust_min,
        trust_max=trust_max,
        compliance_min=compliance_min,
        compliance_max=compliance_max,
    )

    matching_indices = np.where(mask)[0]
    filtered_count = len(matching_indices)

    # Sorting
    if filtered_count > 0:
        if sort_by == "age":
            sort_vals = pop.age[matching_indices]
        elif sort_by == "compliance":
            sort_vals = pop.compliance[matching_indices]
        elif sort_by == "trust":
            sort_vals = pop.trust[matching_indices]
        elif sort_by == "risk_tolerance":
            sort_vals = pop.risk_tolerance[matching_indices]
        elif sort_by == "household_id":
            sort_vals = pop.household_id[matching_indices]
        elif sort_by == "area_id":
            sort_vals = pop.area_id[matching_indices]
        else:
            sort_vals = pop.agent_id[matching_indices]

        order = np.argsort(sort_vals)
        if sort_dir.lower() == "desc":
            order = order[::-1]
        sorted_indices = matching_indices[order]
    else:
        sorted_indices = np.array([], dtype=int)

    # Pagination slice
    total_pages = max(1, (filtered_count + page_size - 1) // page_size)
    start_idx = (page - 1) * page_size
    end_idx = min(start_idx + page_size, filtered_count)
    slice_indices = sorted_indices[start_idx:end_idx]

    states = cp.states if cp is not None else np.zeros(pop.n_agents, dtype=int)
    agent_masking = getattr(cp, "agent_masking", np.zeros(pop.n_agents, dtype=bool)) if cp else np.zeros(pop.n_agents, dtype=bool)
    agent_isolating = getattr(cp, "agent_isolating", np.zeros(pop.n_agents, dtype=bool)) if cp else np.zeros(pop.n_agents, dtype=bool)
    agent_vaccinated = getattr(cp, "agent_vaccinated", np.zeros(pop.n_agents, dtype=bool)) if cp else np.zeros(pop.n_agents, dtype=bool)

    items: List[AgentSummaryItem] = []
    for idx in slice_indices:
        st_idx = int(states[idx])
        st_label = state_names[st_idx] if 0 <= st_idx < len(state_names) else "S"
        area_code = pop.int_to_area_id.get(int(pop.area_id[idx]), str(pop.area_id[idx]))

        items.append(
            AgentSummaryItem(
                agent_id=int(pop.agent_id[idx]),
                area_id=area_code,
                age=int(pop.age[idx]),
                sex="Female" if pop.sex[idx] == 1 else "Male",
                household_id=int(pop.household_id[idx]),
                role=ROLE_MAP.get(int(pop.household_role[idx]), "Member"),
                routine=ROUTINE_MAP.get(int(pop.routine_template[idx]), "General"),
                income_band=INCOME_MAP.get(int(pop.income_band[idx]), "Middle"),
                current_state=st_label,
                compliance=round(float(pop.compliance[idx]), 2),
                trust=round(float(pop.trust[idx]), 2),
                risk_tolerance=round(float(pop.risk_tolerance[idx]), 2),
                rumor_susceptibility=round(float(pop.rumor_susceptibility[idx]), 2),
                ever_infected=bool(st_idx != 0),
                is_isolating=bool(agent_isolating[idx]),
                is_masking=bool(agent_masking[idx]),
                is_vaccinated=bool(agent_vaccinated[idx]),
            )
        )

    return AgentListResponse(
        job_id=job_id,
        total_population=pop.n_agents,
        filtered_count=filtered_count,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        agents=items,
    )


@router.get("/runs/{job_id}/population/summary", response_model=PopulationSummaryResponse)
def get_population_summary(job_id: str) -> PopulationSummaryResponse:
    """Retrieve population-level demographic aggregates, age pyramid, and trait distributions."""
    pop, _, _, _, _ = resolve_job_population_and_state(job_id)

    # 1. Age Pyramid
    brackets = [
        ("0-17", 0, 17),
        ("18-34", 18, 34),
        ("35-49", 35, 49),
        ("50-64", 50, 64),
        ("65-79", 65, 79),
        ("80+", 80, 150),
    ]
    pyramid: List[AgePyramidBracket] = []
    for b_label, lo, hi in brackets:
        b_mask = (pop.age >= lo) & (pop.age <= hi)
        m_cnt = int(np.sum(b_mask & (pop.sex == 0)))
        f_cnt = int(np.sum(b_mask & (pop.sex == 1)))
        pyramid.append(AgePyramidBracket(bracket=b_label, male_count=m_cnt, female_count=f_cnt))

    # 2. Household Sizes
    hh_counts = np.bincount(pop.household_id)
    non_zero_hh = hh_counts[hh_counts > 0]
    hh_sizes = {
        "1": int(np.sum(non_zero_hh == 1)),
        "2": int(np.sum(non_zero_hh == 2)),
        "3": int(np.sum(non_zero_hh == 3)),
        "4": int(np.sum(non_zero_hh == 4)),
        "5+": int(np.sum(non_zero_hh >= 5)),
    }

    # 3. Role, Routine, and Income Distributions
    role_dist = {v: int(np.sum(pop.household_role == k)) for k, v in ROLE_MAP.items()}
    routine_dist = {v: int(np.sum(pop.routine_template == k)) for k, v in ROUTINE_MAP.items()}
    income_dist = {v: int(np.sum(pop.income_band == k)) for k, v in INCOME_MAP.items()}

    # 4. Trait Distributions (10-bin histograms in [0.0, 1.0])
    bins = np.linspace(0.0, 1.0, 11)
    trait_dist = {
        "compliance": [int(c) for c in np.histogram(pop.compliance, bins=bins)[0]],
        "trust": [int(c) for c in np.histogram(pop.trust, bins=bins)[0]],
        "risk_tolerance": [int(c) for c in np.histogram(pop.risk_tolerance, bins=bins)[0]],
        "rumor_susceptibility": [int(c) for c in np.histogram(pop.rumor_susceptibility, bins=bins)[0]],
    }

    return PopulationSummaryResponse(
        job_id=job_id,
        total_agents=pop.n_agents,
        mean_age=round(float(np.mean(pop.age)), 1),
        female_percentage=round(float(np.mean(pop.sex) * 100), 1),
        unique_households=len(non_zero_hh),
        age_pyramid=pyramid,
        household_sizes=hh_sizes,
        role_distribution=role_dist,
        routine_distribution=routine_dist,
        income_distribution=income_dist,
        trait_distributions=trait_dist,
    )


@router.get("/runs/{job_id}/agents/export")
def export_agents_csv(
    job_id: str,
    area_id: Optional[str] = None,
    age_min: Optional[int] = None,
    age_max: Optional[int] = None,
    role: Optional[str] = None,
    routine: Optional[str] = None,
    current_state: Optional[str] = None,
    ever_infected: Optional[bool] = None,
    ever_isolated: Optional[bool] = None,
    believed_rumor: Optional[bool] = None,
    trust_min: Optional[float] = None,
    trust_max: Optional[float] = None,
    compliance_min: Optional[float] = None,
    compliance_max: Optional[float] = None,
) -> StreamingResponse:
    """Stream standard RFC 4180 CSV export of filtered agents."""
    pop, cp, _, state_names, _ = resolve_job_population_and_state(job_id)

    mask = apply_agent_filters(
        pop=pop,
        cp=cp,
        state_names=state_names,
        area_id=area_id,
        age_min=age_min,
        age_max=age_max,
        role=role,
        routine=routine,
        current_state=current_state,
        ever_infected=ever_infected,
        ever_isolated=ever_isolated,
        believed_rumor=believed_rumor,
        trust_min=trust_min,
        trust_max=trust_max,
        compliance_min=compliance_min,
        compliance_max=compliance_max,
    )
    matching_indices = np.where(mask)[0]

    states = cp.states if cp is not None else np.zeros(pop.n_agents, dtype=int)
    agent_masking = getattr(cp, "agent_masking", np.zeros(pop.n_agents, dtype=bool)) if cp else np.zeros(pop.n_agents, dtype=bool)
    agent_isolating = getattr(cp, "agent_isolating", np.zeros(pop.n_agents, dtype=bool)) if cp else np.zeros(pop.n_agents, dtype=bool)
    agent_vaccinated = getattr(cp, "agent_vaccinated", np.zeros(pop.n_agents, dtype=bool)) if cp else np.zeros(pop.n_agents, dtype=bool)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "agent_id", "area_id", "age", "sex", "household_id", "role", "routine",
        "income_band", "state", "compliance", "trust", "risk_tolerance",
        "rumor_susceptibility", "ever_infected", "is_isolating", "is_masking", "is_vaccinated"
    ])

    for idx in matching_indices:
        st_idx = int(states[idx])
        st_label = state_names[st_idx] if 0 <= st_idx < len(state_names) else "S"
        area_code = pop.int_to_area_id.get(int(pop.area_id[idx]), str(pop.area_id[idx]))
        writer.writerow([
            int(pop.agent_id[idx]),
            area_code,
            int(pop.age[idx]),
            "Female" if pop.sex[idx] == 1 else "Male",
            int(pop.household_id[idx]),
            ROLE_MAP.get(int(pop.household_role[idx]), "Member"),
            ROUTINE_MAP.get(int(pop.routine_template[idx]), "General"),
            INCOME_MAP.get(int(pop.income_band[idx]), "Middle"),
            st_label,
            round(float(pop.compliance[idx]), 3),
            round(float(pop.trust[idx]), 3),
            round(float(pop.risk_tolerance[idx]), 3),
            round(float(pop.rumor_susceptibility[idx]), 3),
            int(st_idx != 0),
            int(agent_isolating[idx]),
            int(agent_masking[idx]),
            int(agent_vaccinated[idx]),
        ])

    output.seek(0)
    filename = f"agents_{job_id}_{int(time.time())}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/runs/{job_id}/agents/{agent_id}", response_model=AgentDossierResponse)
def get_agent_dossier(job_id: str, agent_id: int) -> AgentDossierResponse:
    """Retrieve detailed personal dossier, episodic memory, and decision log for a single agent."""
    pop, cp, memory_store, state_names, storage_dir = resolve_job_population_and_state(job_id)

    matches = np.where(pop.agent_id == agent_id)[0]
    if len(matches) == 0:
        raise HTTPException(status_code=404, detail=f"Agent #{agent_id} not found in run '{job_id}'.")
    idx = int(matches[0])

    states = cp.states if cp is not None else np.zeros(pop.n_agents, dtype=int)
    dwell = cp.dwell_remaining if cp is not None else np.zeros(pop.n_agents, dtype=float)
    st_idx = int(states[idx])
    st_label = state_names[st_idx] if 0 <= st_idx < len(state_names) else "S"
    area_code = pop.int_to_area_id.get(int(pop.area_id[idx]), str(pop.area_id[idx]))

    # Household members lookup
    hh_id = int(pop.household_id[idx])
    hh_indices = np.where(pop.household_id == hh_id)[0]
    members: List[HouseholdMember] = []
    for m_idx in hh_indices:
        m_st_idx = int(states[m_idx]) if m_idx < len(states) else 0
        members.append(
            HouseholdMember(
                agent_id=int(pop.agent_id[m_idx]),
                age=int(pop.age[m_idx]),
                sex="Female" if pop.sex[m_idx] == 1 else "Male",
                role=ROLE_MAP.get(int(pop.household_role[m_idx]), "Member"),
                current_state=state_names[m_st_idx] if 0 <= m_st_idx < len(state_names) else "S",
                ever_infected=bool(m_st_idx != 0),
            )
        )

    # Narrative profile from PopulationSoA
    prof = pop.get_showcase_profile(idx)

    # Episodic memory log extraction
    memory_logs: List[MemoryLogItem] = []
    if memory_store is not None:
        mem_obj = memory_store.get(agent_id) if hasattr(memory_store, "get") else getattr(memory_store, "memories", {}).get(agent_id)
        if mem_obj and mem_obj.events:
            for evt in mem_obj.events:
                memory_logs.append(
                    MemoryLogItem(
                        day=evt.day,
                        event_type=evt.event_type,
                        details=evt.details,
                        summary=evt.to_summary() if hasattr(evt, "to_summary") else str(evt),
                    )
                )

    # Decision logs extraction from disk JSONL files
    decision_logs: List[DecisionLogItem] = []
    decisions_dir = storage_dir / "decisions"
    if (storage_dir / RunDayJournal.FILE_NAME).exists():
        job = job_manager.get_job(job_id)
        journal = RunDayJournal(storage_dir, job_id, job.request.execution_sha256)
        logs = (payload.decode("utf-8") for payload in journal.decisions_through(cp.day))
    else:
        def legacy_logs():
            for path in sorted(decisions_dir.glob("day_*.jsonl")):
                try:
                    yield path.read_text(encoding="utf-8")
                except OSError:
                    continue

        logs = legacy_logs()
    for payload in logs:
        for line in payload.splitlines():
            if f'"agent_id": {agent_id}' in line or f'"agent_id":{agent_id}' in line:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get("agent_id") == agent_id:
                    d_day = int(rec.get("day", 0))
                    d_trig = str(rec.get("trigger", "unspecified"))
                    d_quest = str(rec.get("question", "behavior_decision"))
                    d_hash = str(rec.get("context_hash", ""))
                    d_probs = rec.get("option_probabilities", {})
                    d_act = str(rec.get("sampled_action", ""))
                    d_backend = str(rec.get("backend", "decision_model"))

                    if "decisions" in rec and isinstance(rec["decisions"], dict):
                        for qk, qv in rec["decisions"].items():
                            decision_logs.append(
                                DecisionLogItem(
                                    day=d_day,
                                    trigger=d_trig,
                                    question=qk,
                                    context_hash=d_hash,
                                    option_probabilities={str(qv): 1.0},
                                    sampled_action=str(qv),
                                    backend=d_backend,
                                )
                            )
                    else:
                        decision_logs.append(
                            DecisionLogItem(
                                day=d_day,
                                trigger=d_trig,
                                question=d_quest,
                                context_hash=d_hash,
                                option_probabilities=d_probs,
                                sampled_action=d_act,
                                backend=d_backend,
                            )
                        )

    return AgentDossierResponse(
        agent_id=agent_id,
        job_id=job_id,
        demographics={
            "agent_id": agent_id,
            "age": int(pop.age[idx]),
            "sex": "Female" if pop.sex[idx] == 1 else "Male",
            "area_id": area_code,
            "household_role": ROLE_MAP.get(int(pop.household_role[idx]), "Member"),
        },
        household={
            "household_id": hh_id,
            "size": len(members),
            "members": members,
        },
        routine={
            "workplace_id": int(pop.workplace_id[idx]),
            "school_id": int(pop.school_id[idx]),
            "commute_area": pop.int_to_area_id.get(int(pop.commute_area[idx]), str(pop.commute_area[idx])),
            "routine_template": ROUTINE_MAP.get(int(pop.routine_template[idx]), "General"),
            "wfh_possible": bool(pop.wfh_possible[idx]),
        },
        risk_factors={
            "individual_k": float(cp.individual_k[idx]) if cp is not None else 0.16,
            "susceptibility_mult": float(cp.susceptibility_mult[idx]) if cp is not None else 1.0,
            "severity_odds": float(cp.severity_odds[idx]) if cp is not None else 1.0,
            "caregiver": bool(pop.caregiver[idx]),
            "self_care": float(pop.self_care[idx]),
            "support": float(pop.support[idx]),
            "alt_care_access": float(pop.alt_care_access[idx]),
            "past_bereavement": bool(pop.past_bereavement[idx]),
        },
        traits={
            "income_band": INCOME_MAP.get(int(pop.income_band[idx]), "Middle"),
            "financial_buffer": float(pop.financial_buffer[idx]),
            "compliance": float(pop.compliance[idx]),
            "trust": float(pop.trust[idx]),
            "risk_tolerance": float(pop.risk_tolerance[idx]),
            "rumor_susceptibility": float(pop.rumor_susceptibility[idx]),
        },
        state_history={
            "current_state": st_label,
            "dwell_remaining_days": float(dwell[idx]),
            "ever_infected": bool(st_idx != 0),
            "is_masking": bool(cp.agent_masking[idx]) if cp is not None else False,
            "is_isolating": bool(cp.agent_isolating[idx]) if cp is not None else False,
            "is_vaccinated": bool(cp.agent_vaccinated[idx]) if cp is not None else False,
            "work_avoidance": bool(cp.agent_work_avoid[idx]) if cp is not None else False,
        },
        narrative_bio=prof.get("narrative", ""),
        memory_log=memory_logs,
        decision_log=decision_logs,
    )
