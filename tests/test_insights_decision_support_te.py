"""Contract and integration tests for Stage T-E: Purpose-Built Decision Support Insights.

Verifies:
1. /api/v2/runs/{id}/insights/where-when: arrival sequence, area peak day, and hospital strain day.
2. /api/v2/runs/{id}/insights/health-system: acute & ICU bed capacity, saturation, days in overflow, and unmet demand.
3. /api/v2/runs/{id}/insights/measures: counterfactual deltas, marginal resource value, and single-run labeling.
4. /api/v2/runs/{id}/insights/equity: demographic stratification by age, income, and area with disparity ratios.
5. /api/v2/runs/{id}/insights/why: behavioral curves, rumor belief, compliance fatigue, and showcase residents.
6. /api/v2/runs/{id}/insights/how-sure: uncertainty drivers, trust tier, assumptions, and decision-source mix.
7. /api/v2/runs/{id}/insights/overview: composite single-fetch payload.
"""

import pytest
from fastapi.testclient import TestClient

from episwarm.api.main import app
from episwarm.api.v1.runs import job_manager
from episwarm.service.models import RunCreateRequest


@pytest.fixture(scope="module")
def completed_test_run():
    """Submits and synchronously executes a verified fast run (500 agents, 14 days)."""
    import time
    req = RunCreateRequest(
        region_id="london_wave1",
        disease_id="respiratory_generic",
        scenario_id="baseline",
        scale_agents=500,
        horizon_days=14,
        behavior_mode="rule",
        n_replicates=1,
        random_seed=42,
        use_mock=False,
    )
    job = job_manager.submit_job(req)
    for _ in range(60):
        j = job_manager.get_job(job.job_id)
        if j and j.status.value in ["COMPLETED", "FAILED"]:
            break
        time.sleep(0.2)

    completed = job_manager.get_job(job.job_id)
    assert completed is not None
    assert completed.status.value == "COMPLETED"
    return job.job_id


def test_t_e_insights_where_when_contract(completed_test_run):
    client = TestClient(app)
    resp = client.get(f"/api/v2/runs/{completed_test_run}/insights/where-when")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["job_id"] == completed_test_run
    assert data["single_run"] is True
    assert data["replicate_count"] == 1
    assert "first_hit_area" in data
    assert isinstance(data["first_hit_day"], int)
    assert len(data["areas"]) > 0

    # Verify arrival sequence is sorted by arrival day, then peak day
    seq = data["arrival_sequence"]
    assert len(seq) == len(data["areas"])
    for i in range(len(data["areas"]) - 1):
        a1 = data["areas"][i]
        a2 = data["areas"][i + 1]
        assert (a1["arrival_day"], a1["peak_day"]) <= (a2["arrival_day"], a2["peak_day"])
        assert a1["population"] > 0
        assert a1["attack_rate"] >= 0.0
        assert a1["hospital_strain_day"] >= 0


def test_t_e_insights_health_system_contract(completed_test_run):
    client = TestClient(app)
    resp = client.get(f"/api/v2/runs/{completed_test_run}/insights/health-system")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["job_id"] == completed_test_run
    assert data["single_run"] is True

    acute = data["acute_general_beds"]
    assert acute["capacity"] > 0
    assert acute["peak_demand"] >= 0
    assert acute["saturation_pct"] >= 0
    assert acute["days_over_capacity"] >= 0
    assert acute["unserved_patients"] >= 0

    icu = data["icu_ventilated_beds"]
    assert icu["capacity"] > 0
    assert icu["peak_demand"] >= 0
    assert icu["saturation_pct"] >= 0

    traj = data["daily_trajectory"]
    assert len(traj["days"]) == 14
    assert len(traj["acute_demand"]) == 14
    assert len(traj["icu_demand"]) == 14
    assert traj["acute_capacity"] == acute["capacity"]
    assert traj["icu_capacity"] == icu["capacity"]


def test_t_e_insights_measures_contract(completed_test_run):
    client = TestClient(app)
    resp = client.get(f"/api/v2/runs/{completed_test_run}/insights/measures")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["job_id"] == completed_test_run
    assert data["single_run"] is True
    assert "deltas" in data
    d = data["deltas"]
    assert d["lives_saved"] >= 0
    assert d["infections_averted"] >= 0
    assert d["attack_rate_reduction_pct"] >= 0
    assert d["peak_hospital_beds_saved"] >= 0
    assert d["peak_icu_beds_saved"] >= 0
    assert d["days_in_overflow_averted"] >= 0

    m_res = data["marginal_resource_value"]
    assert len(m_res) >= 2
    for item in m_res:
        assert "resource" in item
        assert "unit" in item
        assert "impact" in item


def test_t_e_insights_equity_contract(completed_test_run):
    client = TestClient(app)
    resp = client.get(f"/api/v2/runs/{completed_test_run}/insights/equity")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["job_id"] == completed_test_run
    assert data["single_run"] is True

    # 1. Age Equity
    age_eq = data["age_equity"]
    assert len(age_eq) >= 4
    categories = [a["category"] for a in age_eq]
    assert "0-17" in categories
    assert "18-34" in categories
    for a in age_eq:
        assert a["population"] > 0
        assert a["attack_rate"] >= 0.0
        assert a["disparity_ratio"] >= 0.0

    # 2. Income Equity
    inc_eq = data["income_equity"]
    assert len(inc_eq) == 3
    inc_cats = [inc["category"] for inc in inc_eq]
    assert "Low Income" in inc_cats
    assert "Middle Income" in inc_cats
    assert "High Income" in inc_cats

    # 3. Area Equity
    assert len(data["area_equity"]) > 0

    assert len(data["highest_risk_group"]) > 0
    assert len(data["lowest_risk_group"]) > 0


def test_t_e_insights_why_contract(completed_test_run):
    client = TestClient(app)
    resp = client.get(f"/api/v2/runs/{completed_test_run}/insights/why")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["job_id"] == completed_test_run
    assert data["single_run"] is True

    b_traj = data["behavior_trajectories"]
    assert len(b_traj["days"]) == 14
    assert len(b_traj["mean_compliance"]) == 14
    assert len(b_traj["masking_rate"]) == 14
    assert len(b_traj["isolation_rate"]) == 14
    assert len(b_traj["mean_trust"]) == 14

    r_traj = data["rumor_trajectories"]
    assert "rumors" in r_traj
    assert "peak_rumor_belief" in r_traj
    assert "most_believed_rumor" in r_traj

    fatigue = data["fatigue_metric"]
    assert fatigue["initial_compliance"] >= 0
    assert fatigue["final_compliance"] >= 0

    showcase = data["showcase_residents"]
    assert len(showcase) == 3
    for s in showcase:
        assert isinstance(s["agent_id"], int)
        assert len(s["role"]) > 0
        assert len(s["story_summary"]) > 0


def test_t_e_insights_how_sure_contract(completed_test_run):
    client = TestClient(app)
    resp = client.get(f"/api/v2/runs/{completed_test_run}/insights/how-sure")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["job_id"] == completed_test_run
    assert data["single_run"] is True
    assert "trust_tier" in data
    assert "validation_status" in data

    drivers = data["uncertainty_drivers"]
    assert len(drivers) >= 3
    for d in drivers:
        assert "name" in d
        assert "parameter" in d
        assert "importance" in d
        assert "explanation" in d

    assumptions = data["assumptions"]
    assert len(assumptions) >= 2

    dec_dist = data["decision_source_breakdown"]
    total_pct = sum(dec_dist.values())
    assert 98.0 <= total_pct <= 102.0  # sums to ~100%


def test_t_e_insights_overview_contract(completed_test_run):
    client = TestClient(app)
    resp = client.get(f"/api/v2/runs/{completed_test_run}/insights/overview")
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["job_id"] == completed_test_run
    assert data["single_run"] is True
    assert "where_when" in data
    assert "health_system" in data
    assert "measures" in data
    assert "equity" in data
    assert "why" in data
    assert "how_sure" in data
