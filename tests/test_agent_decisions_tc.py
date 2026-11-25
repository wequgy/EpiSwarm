"""Stage T-C Contract Tests: Individual Agent Minds, Episodic Memory, Gemini Decision Batching, and Fidelity Ladder."""

import json
import os
import shutil
import time
from pathlib import Path
import numpy as np
import pytest

from episwarm.behavior.memory import AgentMemoryStore, AgentEpisodicMemory, MemoryEvent
from episwarm.ai.gemini_decision import (
    GeminiDecisionClient,
    DecisionResult,
    sample_action,
    log_decision_to_disk,
)
from episwarm.behavior.policy_gemini_decision import GeminiDecisionPolicy
from episwarm.packs.behavior import DecisionQuestion
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population
from episwarm.engine.sim import run_simulation
from episwarm.service.estimator import ResourceEstimator


def test_t_c_agent_episodic_memory_and_persona_summary():
    """Verify that AgentMemoryStore records events and builds structured non-hallucinatory summaries."""
    pop = build_synthetic_population(
        region_dir=Path("regions/example_synthetic"),
        scale_agents=100,
        random_seed=42,
    )
    store = AgentMemoryStore(n_agents=pop.n_agents)

    # 1. Verify persona summary extraction
    persona = store.get_agent_persona_summary(pop, idx=0)
    assert "Resident ID #" in persona
    assert "Role=" in persona
    assert "Routine=" in persona
    assert "financial reserve=" in persona
    assert "Institutional Trust=" in persona

    # 2. Add episodic events
    ag_id = int(pop.agent_id[0])
    store.record_event(ag_id, day=2, event_type="symptom_onset", details={"severity": "mild"})
    store.record_event(ag_id, day=5, event_type="measure_experienced", details={"measure": "transit_curfew"})
    store.record_event(ag_id, day=6, event_type="decision_taken", details={"question": "wear_mask", "action": "yes"})

    mem = store.get_or_create(ag_id)
    summary = mem.build_summary()
    assert "D2: Developed acute symptoms." in summary
    assert "D5: Government enacted transit_curfew." in summary
    assert "D6: Decided wear_mask=yes." in summary


def test_t_c_probabilistic_action_sampling():
    """Verify action sampling samples from categorical distribution and is never argmax."""
    # Given probabilities: opt_a: 0.90, opt_b: 0.10
    probs = {"opt_a": 0.90, "opt_b": 0.10}
    rng = np.random.default_rng(123)

    samples = [sample_action(probs, rng) for _ in range(200)]
    assert "opt_a" in samples
    assert "opt_b" in samples # Argmax would NEVER produce opt_b!
    opt_b_count = samples.count("opt_b")
    # In 200 trials with p=0.10, expected count is 20
    assert 5 <= opt_b_count <= 40


def test_t_c_gemini_decision_fail_fast_when_allow_degrade_false():
    """Verify GeminiDecisionClient raises RuntimeError when client is unkeyed and allow_degrade is False."""
    client = GeminiDecisionClient(
        api_key="",
        allow_degrade=False,
    )
    client._client = None

    q_spec = {
        "q1": {
            "type": "choice",
            "instructions": "Test question",
            "options": ["yes", "no"],
        }
    }
    with pytest.raises(RuntimeError) as exc_info:
        client.make_decisions(input_context="Situation", questions=q_spec, use_cache=False)
    assert "allow_degrade=False" in str(exc_info.value) or "allow_degrade is False" in str(exc_info.value)


def test_t_c_budget_cap_enforcement():
    """Verify GeminiDecisionClient enforces budget cap and stops execution."""
    client = GeminiDecisionClient(
        api_key="mock_key",
        allow_degrade=True,
        budget_cap_usd=0.00001, # extremely small budget cap
    )
    # Questions that would exceed budget cap
    questions = {
        f"q_{i}": {
            "type": "choice",
            "instructions": "A detailed citizen decision context prompt with lots of words " * 20,
            "options": ["yes", "no"],
        }
        for i in range(50)
    }

    with pytest.raises(RuntimeError) as exc_info:
        client.make_decisions(input_context="Outbreak situation " * 30, questions=questions, use_cache=False)
    assert "budget cap exceeded" in str(exc_info.value).lower()


def test_t_c_decision_audit_logging_to_disk(tmp_path):
    """Verify per-agent decision records are logged to runs/{job_id}/decisions/day_{d}.jsonl."""
    log_dir = tmp_path / "test_run_audit"
    record1 = {
        "agent_id": 1042,
        "day": 5,
        "trigger": "symptom_onset",
        "question": "isolate_symptomatic",
        "context_hash": "a1b2c3d4e5f6",
        "option_probabilities": {"yes": 0.85, "no": 0.15},
        "sampled_action": "yes",
        "backend": "gemini-decision-1",
    }
    log_decision_to_disk(log_dir, day=5, record=record1)

    jsonl_file = log_dir / "decisions" / "day_5.jsonl"
    assert jsonl_file.exists()
    with open(jsonl_file, "r", encoding="utf-8") as f:
        line = f.readline()
        data = json.loads(line)
        assert data["agent_id"] == 1042
        assert data["sampled_action"] == "yes"
        assert data["backend"] == "gemini-decision-1"


def test_t_c_pre_launch_resource_and_cost_estimator():
    """Verify pre-launch resource estimator calculates decision queries and cost for L3."""
    est_rule = ResourceEstimator.estimate(scale_agents=5000, horizon_days=30, behavior_mode="rule")
    assert est_rule.estimated_cost_usd == 0.0

    est_l3 = ResourceEstimator.estimate(scale_agents=5000, horizon_days=30, behavior_mode="decision_model")
    assert est_l3.estimated_decision_queries > 0
    assert est_l3.estimated_input_tokens > 0
    assert est_l3.estimated_cost_usd > 0.0
    assert est_l3.estimated_api_calls >= 1


def test_t_c_fidelity_ladder_simulation_run(tmp_path, monkeypatch):
    """Verify real simulation runs across Fidelity Ladder (L1 Rule vs L2 Student) write decision logs (hermetic)."""
    import requests as _req

    class _FakeResp:
        status_code = 200
        def json(self):
            return {"models": [{"name": "llama3.2:1b"}]}

    monkeypatch.setattr(_req, "get", lambda *a, **kw: _FakeResp())
    pop = build_synthetic_population(
        region_dir=Path("regions/example_synthetic"),
        scale_agents=500,
        random_seed=42,
    )
    with open("diseases/respiratory_generic.yaml", "r", encoding="utf-8") as f:
        import yaml
        d_pack = DiseasePack(**yaml.safe_load(f))
    with open("scenarios/targeted_containment.yaml", "r", encoding="utf-8") as f:
        s_pack = ScenarioPack(**yaml.safe_load(f))
    s_pack.horizon_days = 5

    run_dir = tmp_path / "run_l2_student"

    # Execute L2 Student run
    results_student = run_simulation(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_mode="student",
        allow_degrade=True,
        storage_dir=run_dir,
        job_id="job_test_l2",
    )
    assert results_student.manifest["policy_backend"] == "student"
    assert results_student.manifest["decision_counts"]["student"] > 0

    # Verify decision JSONL files were created on disk
    decisions_dir = run_dir / "decisions"
    assert decisions_dir.exists()
    jsonl_files = list(decisions_dir.glob("day_*.jsonl"))
    assert len(jsonl_files) > 0
