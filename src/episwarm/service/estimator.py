"""Simulation hardware and computational resource estimator (Phase S1)."""

from typing import Dict, Any, Optional
import numpy as np
from pydantic import BaseModel, Field

from episwarm.ai.config import gemini_batch_size


class ResourceEstimate(BaseModel):
    """Estimated memory, wallclock time, and stability recommendations."""
    scale_agents: int = Field(..., description="Targeted agent population size")
    n_replicates: int = Field(..., description="Stochastic replicate count")
    horizon_days: int = Field(..., description="Simulation duration in days")
    behavior_mode: str = Field(default="rule", description="Fidelity ladder behavior mode")
    estimated_memory_mb: float = Field(..., description="Estimated peak memory in MB")
    estimated_memory_gb: float = Field(..., description="Estimated peak memory in GB")
    estimated_wallclock_seconds: float = Field(..., description="Estimated total runtime in seconds")
    throughput_agent_days_per_sec: float = Field(..., description="Throughput rate in agent-days/sec")
    recommended_min_agents: int = Field(default=50000, description="Minimum recommended resolution for numerical stability")
    stability_status: str = Field(..., description="STABLE | SUB_CONVERGENT | HIGH_RESOLUTION")
    within_memory_budget: bool = Field(default=True, description="Whether execution fits within 11GB budget")
    estimated_decision_queries: int = Field(default=0, description="Estimated total individual decision queries")
    estimated_input_tokens: int = Field(default=0, description="Estimated Gemini Decision input tokens")
    estimated_cost_usd: float = Field(default=0.0, description="Estimated total decision cost in USD ($0.10/1M tokens)")
    estimated_api_calls: int = Field(default=0, description="Estimated batched decision API calls")


class ResourceEstimator:
    """Estimates computational footprint from agent scale and time horizon."""

    BASE_SYSTEM_OVERHEAD_MB = 130.0
    DEFAULT_THROUGHPUT = 1700000.0

    # Calibrated throughput from measured Stage T-G hardware benchmarks:
    THROUGHPUT_MAP: Dict[str, float] = {
        "none": 1750000.0,
        "rule": 1700000.0,
        "student": 85000.0,
        "decision_model": 21000.0,
        "full_agent": 25000.0,
    }

    # Calibrated memory per agent by fidelity level:
    BYTES_PER_AGENT_MAP: Dict[str, int] = {
        "none": 450,
        "rule": 500,
        "student": 1200,
        "decision_model": 8500,
        "full_agent": 8500,
    }

    @classmethod
    def estimate(
        cls,
        scale_agents: int,
        n_replicates: int = 1,
        horizon_days: int = 60,
        behavior_mode: str = "rule",
        llm_deep_agents: int = 500,
        preflight_latency_ms: Optional[float] = None,
    ) -> ResourceEstimate:
        """Compute memory, runtime, and API cost estimates for simulation execution."""
        total_agent_days = float(scale_agents) * float(horizon_days) * float(n_replicates)
        b_mode = behavior_mode if behavior_mode in cls.THROUGHPUT_MAP else "rule"
        thp = cls.THROUGHPUT_MAP.get(b_mode, cls.DEFAULT_THROUGHPUT)
        bytes_per_ag = cls.BYTES_PER_AGENT_MAP.get(b_mode, 500)

        # Memory calculation (primary replicate population + network + telemetry buffers)
        mem_mb = cls.BASE_SYSTEM_OVERHEAD_MB + (scale_agents * bytes_per_ag) / (1024 * 1024)
        mem_gb = mem_mb / 1024.0

        # Runtime calculation from calibrated throughput
        base_wallclock_sec = max(0.2, round(total_agent_days / thp, 2))

        # Decision model queries and cost estimation (D-1: deep agents + cohort cache)
        est_queries = 0
        est_tokens = 0
        est_cost = 0.0
        est_api_calls = 0

        if behavior_mode in ("decision_model", "full_agent"):
            eff_deep = min(scale_agents, max(0, llm_deep_agents))
            est_deep_triggers = int(eff_deep * min(0.5, 0.1 + 0.005 * horizon_days))
            est_cohort_unique = min(120, max(12, int(horizon_days * 1.5)))
            est_queries = (est_deep_triggers + est_cohort_unique) * 4 * n_replicates
            est_api_calls = max(1, int(np.ceil(est_queries / gemini_batch_size())))
            est_tokens = est_queries * 65 + est_api_calls * 150
            est_cost = round((est_tokens / 1_000_000.0) * 0.10, 4)
            per_call_sec = (preflight_latency_ms / 1000.0) if preflight_latency_ms else 0.25
            api_latency_sec = est_api_calls * per_call_sec
            total_wallclock_sec = round(base_wallclock_sec + api_latency_sec, 2)
        elif behavior_mode == "student":
            est_queries = int(scale_agents * 0.25 * 3 * n_replicates)
            total_wallclock_sec = base_wallclock_sec * 1.3
        else:
            total_wallclock_sec = base_wallclock_sec

        # Stability recommendation from convergence study (A1 benchmark)
        if scale_agents < 20000:
            status = "SUB_CONVERGENT"
        elif scale_agents <= 50000:
            status = "STABLE"
        else:
            status = "HIGH_RESOLUTION"

        return ResourceEstimate(
            scale_agents=scale_agents,
            n_replicates=n_replicates,
            horizon_days=horizon_days,
            behavior_mode=behavior_mode,
            estimated_memory_mb=round(mem_mb, 2),
            estimated_memory_gb=round(mem_gb, 3),
            estimated_wallclock_seconds=round(total_wallclock_sec, 2),
            throughput_agent_days_per_sec=cls.DEFAULT_THROUGHPUT,
            recommended_min_agents=50000,
            stability_status=status,
            within_memory_budget=(mem_gb < 11.0),
            estimated_decision_queries=est_queries,
            estimated_input_tokens=est_tokens,
            estimated_cost_usd=est_cost,
            estimated_api_calls=est_api_calls,
        )

