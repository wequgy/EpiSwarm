"""Stage T-A Verification Tests: Truth, Agency, and Plumbing (Fixes T1, T5, T6, T9).

Verifies:
1. T1: Fail-fast behavior for unavailable backends unless allow_degrade=True.
2. T1: Explicit behavior modes (none, rule, student, decision_model, full_agent).
3. T6: Deletion of fixed multipliers (* 0.9, * 1.1, etc.).
4. T6: Single runs and n < 30 return ci_lower=None, ci_upper=None.
5. RunCard schema and backend provenance tracking.
6. T5: Absence of hardcoded job IDs.
"""

import os
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from episwarm.behavior.factory import create_decision_policy, VALID_BEHAVIOR_MODES
from episwarm.service.models import RunCreateRequest, RunCard, JobStatus
from episwarm.service.simulation import SimulationService
from episwarm.service.jobs import JobManager
from episwarm.api.main import app

client = TestClient(app)


def test_t1_fail_fast_when_credentials_missing(monkeypatch):
    """T1: create_decision_policy must raise RuntimeError when backend is unreachable and allow_degrade is False."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="allow_degrade is False"):
        create_decision_policy("decision_model", allow_degrade=False)


def test_t1_allow_degrade_tracks_degradation(monkeypatch):
    """T1: create_decision_policy returns 'rule (degraded)' when allow_degrade is True."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)

    policy, backend_name = create_decision_policy("decision_model", allow_degrade=True)
    assert backend_name == "rule (degraded)"
    assert policy.fallback_count == 1


def test_t1_explicit_behavior_modes():
    """T1: Validates explicit behavior modes and rejects arbitrary strings."""
    assert "rule" in VALID_BEHAVIOR_MODES
    assert "none" in VALID_BEHAVIOR_MODES
    assert "student" in VALID_BEHAVIOR_MODES
    assert "decision_model" in VALID_BEHAVIOR_MODES
    assert "full_agent" in VALID_BEHAVIOR_MODES

    # Invalid mode raises ValueError
    with pytest.raises(ValueError, match="Invalid behavior mode"):
        create_decision_policy("magical_ai_oracle")


def test_t6_single_replicate_null_confidence_intervals():
    """T6: Single stochastic run (n_replicates=1) must return ci_lower=None and ci_upper=None."""
    sim_service = SimulationService()
    req = RunCreateRequest(
        region_id="example_synthetic",
        disease_id="respiratory_generic",
        scenario_id="targeted_containment",
        scale_agents=500,
        horizon_days=5,
        behavior_mode="rule",
        n_replicates=1,
        use_mock=False,
    )
    summary, ts, sp, cap = sim_service.execute_run(req, job_id="test_t6_single_rep")

    # Metrics must NOT have fixed multipliers (* 0.95, * 1.05)
    for m_name in ["attack_rate", "peak_day", "total_deaths", "peak_hospital_demand", "peak_icu_demand"]:
        bounds = getattr(summary.metrics, m_name)
        assert bounds.ci_lower is None, f"{m_name}.ci_lower should be None for n=1, got {bounds.ci_lower}"
        assert bounds.ci_upper is None, f"{m_name}.ci_upper should be None for n=1, got {bounds.ci_upper}"
        assert bounds.std is None, f"{m_name}.std should be None for n=1, got {bounds.std}"
        assert bounds.mean is not None


def test_t6_replicates_under_30_null_confidence_intervals():
    """T6: Replicate count under 30 (n=2) reports empirical std but NO asymptotic confidence intervals."""
    sim_service = SimulationService()
    req = RunCreateRequest(
        region_id="example_synthetic",
        disease_id="respiratory_generic",
        scenario_id="targeted_containment",
        scale_agents=300,
        horizon_days=4,
        behavior_mode="rule",
        n_replicates=2,
        use_mock=False,
    )
    summary, _, _, _ = sim_service.execute_run(req, job_id="test_t6_small_rep")

    for m_name in ["attack_rate", "total_deaths", "peak_hospital_demand", "peak_icu_demand"]:
        bounds = getattr(summary.metrics, m_name)
        assert bounds.ci_lower is None, f"{m_name}.ci_lower should be None for n=2, got {bounds.ci_lower}"
        assert bounds.ci_upper is None, f"{m_name}.ci_upper should be None for n=2, got {bounds.ci_upper}"
        assert bounds.std is not None, f"{m_name}.std should be computed for n=2"


def test_runcard_schema_and_provenance():
    """T1/T6: RunCard is attached to summary and records execution provenance."""
    sim_service = SimulationService()
    req = RunCreateRequest(
        region_id="example_synthetic",
        disease_id="respiratory_generic",
        scenario_id="targeted_containment",
        scale_agents=500,
        horizon_days=5,
        behavior_mode="rule",
        n_replicates=1,
        allow_degrade=False,
        use_mock=False,
    )
    summary, _, _, _ = sim_service.execute_run(req, job_id="test_runcard_job")

    assert summary.run_card is not None
    card = summary.run_card
    assert card.run_id == "test_runcard_job"
    assert card.requested_mode == "rule"
    assert card.active_backend == "rule"
    assert card.degraded_count == 0
    assert card.allow_degrade is False
    assert card.replicate_count == 1
    assert "rule" in card.decision_counts


def test_api_v1_run_card_endpoint():
    """Task 2: GET /api/v1/runs/{id}/card returns valid RunCard."""
    jm = JobManager()
    req = RunCreateRequest(
        region_id="example_synthetic",
        disease_id="respiratory_generic",
        scenario_id="targeted_containment",
        scale_agents=1000,
        horizon_days=10,
        behavior_mode="rule",
        use_mock=True,
    )
    job = jm.submit_job(req)
    resp = client.get(f"/api/v1/runs/{job.job_id}/card")
    assert resp.status_code == 200
    card_data = resp.json()
    assert card_data["run_id"] == job.job_id
    assert "requested_mode" in card_data
    assert "active_backend" in card_data
    assert "decision_counts" in card_data


def test_t5_no_hardcoded_job_ids_in_web_source():
    """T5: Ensure hardcoded job IDs are completely eradicated from frontend code."""
    root = Path(__file__).resolve().parent.parent
    web_src = root / "web" / "src"
    assert web_src.exists()

    forbidden_ids = ["job_4cd06fe860e6", "job_944328648e56"]
    for f_path in web_src.rglob("*.*"):
        if "test" in f_path.name.lower() or "test" in f_path.parts:
            continue
        if f_path.suffix in (".ts", ".tsx", ".js", ".jsx"):
            content = f_path.read_text(encoding="utf-8")
            for f_id in forbidden_ids:
                assert f_id not in content, f"Forbidden hardcoded job ID '{f_id}' found in {f_path}"
