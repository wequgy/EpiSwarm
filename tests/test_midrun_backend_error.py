"""Mid-run LLM failure test: drop_mid_run -> backend_error -> Retry / Continue in rule mode (Phase R5-C / C5)."""

import time
from fastapi.testclient import TestClient

from episwarm.api.main import app
from episwarm.service.runner import runner_registry
from tests.fakes.fake_decision_server import FakeDecisionServer


def test_c5_midrun_drop_pauses_in_backend_error_and_recovers_on_retry(tmp_path, monkeypatch):
    """Fake server drops after initial preflight+day0 -> runner enters backend_error -> Retry resumes to completion."""
    from episwarm.ai.gemini_decision import GeminiDecisionClient
    from episwarm.behavior.cache import DecisionCache

    orig_gdc_init = GeminiDecisionClient.__init__
    orig_dc_init = DecisionCache.__init__

    def isolated_gdc_init(self, *args, **kwargs):
        kwargs.setdefault("cache_dir", tmp_path / "disk_cache")
        return orig_gdc_init(self, *args, **kwargs)

    def isolated_dc_init(self, *args, **kwargs):
        kwargs.setdefault("db_path", tmp_path / "sqlite_cache.db")
        return orig_dc_init(self, *args, **kwargs)

    monkeypatch.setattr(GeminiDecisionClient, "__init__", isolated_gdc_init)
    monkeypatch.setattr(DecisionCache, "__init__", isolated_dc_init)

    with FakeDecisionServer(mode="ok", drop_after=2) as srv:
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        monkeypatch.setenv("GEMINI_BASE_URL", srv.base_url)

        client = TestClient(app)

        # Preflight passes (request #1), then switch to drop_mid_run (drops after request #2)
        resp = client.post(
            "/api/v2/runs",
            json={
                "region_id": "example_synthetic",
                "disease_id": "respiratory_generic",
                "scenario_id": "targeted_containment",
                "scale_agents": 1000,
                "horizon_days": 3,
                "behavior_mode": "decision_model",
                "llm_deep_agents": 10,
                "random_seed": 42,
            },
        )
        assert resp.status_code == 201
        job_id = resp.json()["job_id"]

        # Switch server to fail after 1 more request
        srv.set_mode("drop_mid_run", drop_after=1)

        # Poll state until backend_error (up to 45s for SDK internal retry window)
        state_data = None
        for _ in range(225):
            st_resp = client.get(f"/api/v2/runs/{job_id}/state")
            state_data = st_resp.json()
            if state_data["state"] in ("backend_error", "completed", "failed"):
                break
            time.sleep(0.2)

        assert state_data is not None
        assert state_data["state"] == "backend_error", f"Expected backend_error, got {state_data}"
        assert state_data["decision_sources"].get("degraded", 0) == 0

        # Restore server to ok and Retry
        srv.set_mode("ok")
        retry_resp = client.post(f"/api/v2/runs/{job_id}/retry")
        assert retry_resp.status_code == 200

        for _ in range(450):
            st_resp = client.get(f"/api/v2/runs/{job_id}/state")
            state_data = st_resp.json()
            if state_data["state"] in ("completed", "failed"):
                break
            time.sleep(0.2)

        assert state_data["state"] == "completed", f"Expected completed after retry, got {state_data}"
        assert state_data["current_day"] == 2
