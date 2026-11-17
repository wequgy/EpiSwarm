"""Windows-safe process-parallel execution engine with zero-copy shared memory.

Stage R3.2: Replaces GIL-bound ThreadPoolExecutor with ProcessPoolExecutor,
using multiprocessing.shared_memory for zero-copy immutable population sharing,
hardware probe worker auto-tuning, and strict memory budgeting.
"""

from __future__ import annotations

import os
import math
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from multiprocessing import shared_memory
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import psutil

from episwarm.population.build import PopulationSoA
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.system.hardware import probe_hardware, MAX_MEMORY_BUDGET_BYTES


ARRAY_FIELDS = [
    "agent_id",
    "area_id",
    "household_id",
    "age",
    "sex",
    "occupation_class",
    "workplace_id",
    "school_id",
    "commute_area",
    "wfh_possible",
    "comorbidity_multiplier",
    "compliance",
    "rumor_susceptibility",
    "trust",
    "risk_tolerance",
    "income_band",
    "household_role",
    "caregiver",
    "financial_buffer",
    "past_bereavement",
    "prior_authority_experience",
    "routine_template",
    "pref_market_id",
    "pref_leisure_id",
    "risk_factor_bits",
    "self_care",
    "support",
    "alt_care_access",
    "unserved_days",
]


class SharedPopulationContext:
    """Manages shared memory segments for immutable PopulationSoA arrays."""

    def __init__(self, pop: PopulationSoA):
        self.pop = pop
        self.shm_blocks: Dict[str, shared_memory.SharedMemory] = {}
        self.meta: Dict[str, Any] = {
            "n_agents": pop.n_agents,
            "total_population_represented": getattr(pop, "total_population_represented", pop.n_agents),
            "sampling_ratio": getattr(pop, "sampling_ratio", 1.0),
            "int_to_area_id": pop.int_to_area_id,
            "area_id_to_int": pop.area_id_to_int,
            "arrays": {},
        }
        self._allocate()

    def _allocate(self) -> None:
        prefix = f"epipop_{uuid.uuid4().hex[:8]}"
        for name in ARRAY_FIELDS:
            arr = getattr(self.pop, name, None)
            if arr is not None and isinstance(arr, np.ndarray):
                shm_name = f"{prefix}_{name}"
                shm = shared_memory.SharedMemory(create=True, size=arr.nbytes, name=shm_name)
                dest = np.ndarray(arr.shape, dtype=arr.dtype, buffer=shm.buf)
                dest[:] = arr[:]
                self.shm_blocks[name] = shm
                self.meta["arrays"][name] = {
                    "shm_name": shm_name,
                    "shape": arr.shape,
                    "dtype": str(arr.dtype),
                }

    def close(self) -> None:
        """Close and unlink all shared memory blocks."""
        for shm in self.shm_blocks.values():
            try:
                shm.close()
                shm.unlink()
            except Exception:
                pass
        self.shm_blocks.clear()

    def __enter__(self) -> SharedPopulationContext:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


def reconstruct_shared_population(meta: Dict[str, Any]) -> Tuple[PopulationSoA, List[shared_memory.SharedMemory]]:
    """Reconstruct a PopulationSoA object from shared memory views in a child process."""
    opened_shms: List[shared_memory.SharedMemory] = []
    arrays: Dict[str, np.ndarray] = {}

    for name, arr_info in meta["arrays"].items():
        shm = shared_memory.SharedMemory(name=arr_info["shm_name"])
        opened_shms.append(shm)
        arr = np.ndarray(arr_info["shape"], dtype=np.dtype(arr_info["dtype"]), buffer=shm.buf)
        arrays[name] = arr

    n = meta["n_agents"]
    pop = PopulationSoA(
        n_agents=n,
        total_population_represented=meta.get("total_population_represented", n),
        sampling_ratio=meta.get("sampling_ratio", 1.0),
        agent_id=arrays.get("agent_id", np.arange(n, dtype=np.int32)),
        area_id=arrays.get("area_id", np.zeros(n, dtype=np.int16)),
        household_id=arrays.get("household_id", np.zeros(n, dtype=np.int32)),
        age=arrays.get("age", np.zeros(n, dtype=np.int8)),
        sex=arrays.get("sex", np.zeros(n, dtype=np.int8)),
        occupation_class=arrays.get("occupation_class", np.zeros(n, dtype=np.int8)),
        workplace_id=arrays.get("workplace_id", np.full(n, -1, dtype=np.int32)),
        school_id=arrays.get("school_id", np.full(n, -1, dtype=np.int32)),
        commute_area=arrays.get("commute_area", np.zeros(n, dtype=np.int16)),
        wfh_possible=arrays.get("wfh_possible", np.zeros(n, dtype=bool)),
        comorbidity_multiplier=arrays.get("comorbidity_multiplier", np.ones(n, dtype=np.float32)),
        compliance=arrays.get("compliance", np.full(n, 0.7, dtype=np.float32)),
        rumor_susceptibility=arrays.get("rumor_susceptibility", np.full(n, 0.5, dtype=np.float32)),
        trust=arrays.get("trust", np.full(n, 0.6, dtype=np.float32)),
        risk_tolerance=arrays.get("risk_tolerance", np.full(n, 0.5, dtype=np.float32)),
        income_band=arrays.get("income_band", np.ones(n, dtype=np.int8)),
        household_role=arrays.get("household_role", np.ones(n, dtype=np.int8)),
        caregiver=arrays.get("caregiver", np.zeros(n, dtype=bool)),
        financial_buffer=arrays.get("financial_buffer", np.full(n, 0.5, dtype=np.float32)),
        past_bereavement=arrays.get("past_bereavement", np.zeros(n, dtype=bool)),
        prior_authority_experience=arrays.get("prior_authority_experience", np.full(n, 0.5, dtype=np.float32)),
        routine_template=arrays.get("routine_template", np.ones(n, dtype=np.int8)),
        pref_market_id=arrays.get("pref_market_id", np.zeros(n, dtype=np.int32)),
        pref_leisure_id=arrays.get("pref_leisure_id", np.zeros(n, dtype=np.int32)),
        risk_factor_bits=arrays.get("risk_factor_bits", np.zeros(n, dtype=np.uint32)),
        self_care=arrays.get("self_care", np.full(n, 0.8, dtype=np.float32)),
        support=arrays.get("support", np.full(n, 0.7, dtype=np.float32)),
        alt_care_access=arrays.get("alt_care_access", np.full(n, 0.5, dtype=np.float32)),
        unserved_days=arrays.get("unserved_days", np.zeros(n, dtype=np.int16)),
        int_to_area_id=meta["int_to_area_id"],
        area_id_to_int=meta["area_id_to_int"],
    )
    return pop, opened_shms


def worker_simulate_replicate_shm(
    meta: Dict[str, Any],
    disease_dict: Dict[str, Any],
    scenario_dict: Dict[str, Any],
    seed: int,
    behavior_mode: Optional[str] = None,
) -> Dict[str, Any]:
    """Top-level picklable child worker for process execution."""
    from episwarm.engine.sim import run_simulation

    pop, opened_shms = reconstruct_shared_population(meta)
    try:
        disease_pack = DiseasePack(**disease_dict)
        scenario_pack = ScenarioPack(**scenario_dict)
        scenario_pack.random_seed = seed
        if behavior_mode:
            scenario_pack.behavior_mode = behavior_mode

        res = run_simulation(pop, disease_pack, scenario_pack, behavior_mode=behavior_mode)

        inf_indices = [i for i, s in enumerate(disease_pack.states) if s.infectious]
        inf_c = res.daily_state_counts[:, inf_indices].sum(axis=1) if inf_indices else np.zeros(scenario_pack.horizon_days)
        peak_d = int(np.argmax(inf_c))
        peak_inf = int(inf_c[peak_d])

        return {
            "seed": seed,
            "attack_rate": float(res.attack_rate),
            "peak_day": peak_d,
            "peak_infections": peak_inf,
            "total_deaths": int(res.total_deaths),
            "overflow_deaths": int(res.overflow_deaths),
            "peak_hospital_demand": int(np.max(res.daily_hospital_demand)),
            "peak_icu_demand": int(np.max(res.daily_icu_demand)),
            "runtime_sec": float(res.manifest.get("runtime_sec", 0.0)),
        }
    finally:
        for shm in opened_shms:
            try:
                shm.close()
            except Exception:
                pass


def compute_safe_worker_count(n_tasks: int, scale_agents: int) -> int:
    """Determine the optimal worker count constrained by physical cores and memory budget."""
    hw = probe_hardware()
    rec_workers = hw["recommendations"]["recommended_workers"]
    vm = psutil.virtual_memory()

    # Budget guard: estimate per-worker overhead (~60 MB + 10 KB per agent)
    per_worker_mb = 60.0 + (scale_agents * 10.0) / (1024.0)
    avail_budget_mb = min(MAX_MEMORY_BUDGET_BYTES, vm.available) / (1024.0 * 1024.0)

    max_by_ram = max(1, int(avail_budget_mb * 0.80 / per_worker_mb))
    workers = min(n_tasks, rec_workers, max_by_ram)
    return max(1, workers)
