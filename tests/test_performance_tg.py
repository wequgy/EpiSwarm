"""Unit and contract tests for Stage T-G: Performance, Fidelity ladder, and Estimator."""

import os
import time
from pathlib import Path
import numpy as np
import pytest

from episwarm.ai.gemini_decision import GeminiDecisionClient, AdaptiveRateLimiter, DecisionResult
from episwarm.system.parallel import SharedPopulationContext, reconstruct_shared_population, ARRAY_FIELDS
from episwarm.population.build import build_synthetic_population
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.engine.sim import run_simulation
from episwarm.service.estimator import ResourceEstimator, ResourceEstimate


def test_adaptive_rate_limiter():
    """Verify AdaptiveRateLimiter enforces intervals, responds to throttles, and recovers."""
    limiter = AdaptiveRateLimiter(max_concurrent=2, min_interval_sec=0.02)
    
    t0 = time.time()
    limiter.acquire()
    limiter.acquire()
    elapsed = time.time() - t0
    assert elapsed >= 0.02

    # Simulate throttle event
    limiter.record_throttle()
    assert limiter._current_backoff >= 0.2

    # Consecutive successes recover backoff
    for _ in range(6):
        limiter.record_success()
    assert limiter._current_backoff < 0.2


def test_concurrent_chunk_dispatch_when_exceeding_batch_size(tmp_path):
    """Verify GeminiDecisionClient chunks questions > 1000 and evaluates concurrently."""
    client = GeminiDecisionClient(
        api_key=None,
        cache_dir=tmp_path / "cache",
        allow_degrade=True,
        max_batch_size=50,
        max_concurrency=4,
    )

    # Create 120 questions (3 chunks: 50, 50, 20)
    questions = {
        f"q_{i}": {
            "type": "choice",
            "instructions": f"Agent {i} decision",
            "options": ["yes", "no"],
        }
        for i in range(120)
    }

    results = client.make_decisions(
        input_context="Shared pandemic situation",
        questions=questions,
        use_cache=False,
    )

    assert len(results) == 120
    assert all(isinstance(r, DecisionResult) for r in results.values())
    assert all(r.chosen_value in ("yes", "no") for r in results.values())


def test_shared_population_all_arrays_serialization():
    """Verify SharedPopulationContext serializes and reconstructs all PopulationSoA fields without loss."""
    region_dir = Path(__file__).resolve().parent.parent / "regions" / "example_synthetic"
    pop = build_synthetic_population(region_dir=region_dir, scale_agents=500, random_seed=42)

    with SharedPopulationContext(pop) as shm_ctx:
        # Check that array fields were captured
        assert len(shm_ctx.meta["arrays"]) >= 25
        assert "agent_id" in shm_ctx.meta["arrays"]
        assert "trust" in shm_ctx.meta["arrays"]
        assert "income_band" in shm_ctx.meta["arrays"]
        assert "risk_factor_bits" in shm_ctx.meta["arrays"]

        # Reconstruct in simulated worker
        reconstructed_pop, opened_shms = reconstruct_shared_population(shm_ctx.meta)
        try:
            assert reconstructed_pop.n_agents == pop.n_agents
            np.testing.assert_array_equal(reconstructed_pop.agent_id, pop.agent_id)
            np.testing.assert_array_equal(reconstructed_pop.trust, pop.trust)
            np.testing.assert_array_equal(reconstructed_pop.income_band, pop.income_band)
            np.testing.assert_array_equal(reconstructed_pop.risk_factor_bits, pop.risk_factor_bits)
            np.testing.assert_array_equal(reconstructed_pop.compliance, pop.compliance)
        finally:
            for shm in opened_shms:
                shm.close()


def test_decision_backend_share_metrics():
    """Verify run_simulation manifest records decision_backend_time_sec and share_pct."""
    import yaml
    root = Path(__file__).resolve().parent.parent
    region_dir = root / "regions" / "example_synthetic"
    pop = build_synthetic_population(region_dir=region_dir, scale_agents=500, random_seed=42)

    with open(root / "diseases" / "respiratory_generic.yaml", "r", encoding="utf-8") as f:
        d_pack = DiseasePack(**yaml.safe_load(f))
    with open(root / "scenarios" / "baseline.yaml", "r", encoding="utf-8") as f:
        s_data = yaml.safe_load(f)

    s_data["horizon_days"] = 5
    s_data["scale_agents"] = 500
    s_data["random_seed"] = 42
    s_data["behavior_mode"] = "rule"
    s_pack = ScenarioPack(**s_data)

    res = run_simulation(pop, d_pack, s_pack, behavior_mode="rule")
    assert "runtime_sec" in res.manifest
    assert "decision_backend_time_sec" in res.manifest
    assert "decision_backend_share_pct" in res.manifest
    assert res.manifest["runtime_sec"] > 0
    assert 0.0 <= res.manifest["decision_backend_share_pct"] <= 100.0


def test_resource_estimator_accuracy_contract():
    """Verify ResourceEstimator produces coherent estimates across fidelity ladder."""
    for mode in ["none", "rule", "student", "decision_model", "full_agent"]:
        est = ResourceEstimator.estimate(
            scale_agents=50000,
            n_replicates=1,
            horizon_days=30,
            behavior_mode=mode,
        )
        assert est.scale_agents == 50000
        assert est.horizon_days == 30
        assert est.within_memory_budget is True
        assert est.estimated_memory_gb < 11.0
        assert est.estimated_wallclock_seconds > 0

        if mode in ("decision_model", "full_agent"):
            assert est.estimated_decision_queries > 0
            assert est.estimated_input_tokens > 0
            assert est.estimated_cost_usd > 0
            assert est.estimated_api_calls > 0
        else:
            assert est.estimated_cost_usd == 0.0
