"""Preflight verification tests against FakeDecisionServer failure modes (Phase R5-C)."""

import pytest
from fastapi.testclient import TestClient

from episwarm.api.main import app
from tests.fakes.fake_decision_server import FakeDecisionServer


def test_r5_preflight_endpoint_reports_structured_status(monkeypatch):
    """GET /api/v2/llm/preflight returns ok, latency_ms, model, error_code, message, remediation."""
    with FakeDecisionServer(mode="ok") as srv:
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        monkeypatch.setenv("GEMINI_BASE_URL", srv.base_url)
        client = TestClient(app)
        resp = client.get("/api/v2/llm/preflight?mode=decision_model&refresh=true")
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert data["model"] == "gemini-decision-1"
        assert data["latency_ms"] >= 0
        assert data["key_present"] is True
        assert "backends" in data


@pytest.mark.parametrize(
    "server_mode,expected_code",
    [
        ("401", "auth_failed"),
        ("404", "model_not_found"),
        ("429", "rate_limited"),
        ("500", "network"),
        ("malformed", "unexpected_response"),
    ],
)
def test_r5_preflight_failure_modes_and_409_blocks_run_creation(monkeypatch, server_mode, expected_code):
    """Preflight failure returns structured error_code + remediation, and POST /api/v2/runs returns 409 without creating a job."""
    with FakeDecisionServer(mode=server_mode) as srv:
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        monkeypatch.setenv("GEMINI_BASE_URL", srv.base_url)
        client = TestClient(app)

        pf_resp = client.get("/api/v2/llm/preflight?mode=decision_model&refresh=true")
        assert pf_resp.status_code == 200
        pf = pf_resp.json()
        assert pf["ok"] is False
        assert pf["error_code"] == expected_code
        assert len(pf["message"]) > 5
        assert len(pf["remediation"]) > 5

        run_resp = client.post(
            "/api/v2/runs",
            json={
                "region_id": "example_synthetic",
                "disease_id": "respiratory_generic",
                "scenario_id": "targeted_containment",
                "scale_agents": 1000,
                "horizon_days": 5,
                "behavior_mode": "decision_model",
            },
        )
        assert run_resp.status_code == 409
        prob = run_resp.json()
        assert prob["status"] == 409
        assert prob["error_code"] == expected_code


def test_r5_preflight_missing_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    client = TestClient(app)
    resp = client.get("/api/v2/llm/preflight?mode=decision_model&refresh=true")
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert data["error_code"] == "missing_key"
    assert data["key_present"] is False
    assert "setup_keys.py" in data["remediation"]
