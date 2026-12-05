"""Reproduction tests for Phase R6-A: no silent pack fallbacks, pack completeness, and London demo provenance."""

from fastapi.testclient import TestClient

from episwarm.api.main import app


def test_r6a_unknown_region_returns_422_naming_missing_and_valid_ids():
    client = TestClient(app)
    resp = client.post(
        "/api/v2/runs",
        json={
            "region_id": "does_not_exist",
            "disease_id": "respiratory_generic",
            "scenario_id": "baseline",
            "behavior_mode": "rule",
            "scale_agents": 500,
            "horizon_days": 5,
        },
    )
    assert resp.status_code == 422, f"Expected 422 for unknown region, got {resp.status_code}"
    body = resp.json()
    assert "does_not_exist" in str(body)
    assert "example_synthetic" in str(body)


def test_r6a_unknown_disease_scenario_behavior_return_422():
    client = TestClient(app)
    for bad_payload, missing_tok in [
        ({"region_id": "example_synthetic", "disease_id": "nope_disease", "scenario_id": "baseline", "behavior_mode": "rule"}, "nope_disease"),
        ({"region_id": "example_synthetic", "disease_id": "respiratory_generic", "scenario_id": "nope_scenario", "behavior_mode": "rule"}, "nope_scenario"),
        ({"region_id": "example_synthetic", "disease_id": "respiratory_generic", "scenario_id": "baseline", "behavior_id": "nope_behavior", "behavior_mode": "rule"}, "nope_behavior"),
    ]:
        resp = client.post("/api/v2/runs", json=bad_payload)
        assert resp.status_code == 422, f"Expected 422 for {missing_tok}, got {resp.status_code}"
        assert missing_tok in str(resp.json())


def test_r6a_region_completeness_endpoint_reports_missing_london_files():
    client = TestClient(app)
    resp = client.get("/api/v2/regions/reference_london/completeness")
    assert resp.status_code == 200, f"Expected 200 from completeness endpoint, got {resp.status_code}"
    data = resp.json()
    assert data["region_id"] == "reference_london"
    assert "hospitals.csv" in data["missing_files"]
    assert "capacity.csv" in data["missing_files"]
    assert len(data["degraded_features"]) > 0


def test_r6a_frames_and_london_demo_carry_region_loaded_and_synthetic_flags():
    client = TestClient(app)
    # Launch synthetic run
    r_syn = client.post(
        "/api/v2/runs",
        json={
            "region_id": "example_synthetic",
            "disease_id": "respiratory_generic",
            "scenario_id": "baseline",
            "behavior_mode": "rule",
            "scale_agents": 500,
            "horizon_days": 3,
        },
    )
    assert r_syn.status_code == 201
    jid_syn = r_syn.json()["job_id"]
    import time
    for _ in range(50):
        st = client.get(f"/api/v2/runs/{jid_syn}/state").json()
        if st["state"] == "completed":
            break
        time.sleep(0.1)
    frames = client.get(f"/api/v2/runs/{jid_syn}/frames?since=0").json()
    assert len(frames) >= 1
    assert frames[0]["region_loaded"] == "example_synthetic"
    assert frames[0]["region_requested"] == "example_synthetic"
    assert frames[0]["synthetic"] is True
    assert frames[0]["pack_status"] == "synthetic"

    # Launch London demo (reference_london)
    r_lon = client.post(
        "/api/v2/runs",
        json={
            "region_id": "reference_london",
            "disease_id": "respiratory_generic",
            "scenario_id": "baseline",
            "behavior_mode": "rule",
            "scale_agents": 500,
            "horizon_days": 3,
        },
    )
    assert r_lon.status_code == 201
    jid_lon = r_lon.json()["job_id"]
    for _ in range(50):
        st = client.get(f"/api/v2/runs/{jid_lon}/state").json()
        if st["state"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    frames_lon = client.get(f"/api/v2/runs/{jid_lon}/frames?since=0").json()
    assert len(frames_lon) >= 1
    assert frames_lon[0]["region_loaded"] == "reference_london"
    assert frames_lon[0]["synthetic"] is False
