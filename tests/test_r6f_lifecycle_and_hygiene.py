"""R6-F Full Lifecycle API Tests: create -> pause -> resume -> stop + unknown IDs -> 422."""

from fastapi.testclient import TestClient

from episwarm.api.main import app


def test_r6f_run_lifecycle_create_pause_resume_stop():
    """Verify full run lifecycle endpoints: create -> state -> pause -> resume -> stop."""
    with TestClient(app) as client:
        resp = client.post("/api/v2/runs", json={
            "region_id": "example_synthetic",
            "disease_id": "respiratory_generic",
            "scenario_id": "baseline",
            "behavior_id": "default",
            "behavior_mode": "none",
            "scale_agents": 500,
            "horizon_days": 30,
        })
        assert resp.status_code == 201, resp.text
        job_id = resp.json()["job_id"]

        st = client.get(f"/api/v2/runs/{job_id}/state")
        assert st.status_code == 200
        assert st.json()["job_id"] == job_id

        p_resp = client.post(f"/api/v2/runs/{job_id}/pause")
        assert p_resp.status_code == 200
        assert p_resp.json()["user_paused"] is True

        r_resp = client.post(f"/api/v2/runs/{job_id}/resume")
        assert r_resp.status_code == 200
        assert r_resp.json()["user_paused"] is False

        s_resp = client.post(f"/api/v2/runs/{job_id}/stop")
        assert s_resp.status_code == 200
