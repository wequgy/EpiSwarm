"""Stage T-B Contract Tests: Real Live Simulation WebSocket, Pacing, Checkpoints, and Branching."""

import json
import pickle
import time
from pathlib import Path
import pytest
from starlette.testclient import TestClient

from episwarm.api.main import app
from episwarm.service.live import LiveDayFrame, LiveRun
from episwarm.packs.scenario import InterventionAction
from episwarm.service.jobs import JobManager
from episwarm.service.models import RunCreateRequest


@pytest.fixture
def client():
    return TestClient(app)


def test_t_b_websocket_handshake_and_step(client):
    """Verify WebSocket handshake, connected message, and stepping with honest throughput metrics."""
    job_id = f"test_live_ws_{int(time.time())}"

    with client.websocket_connect(f"/api/v2/runs/{job_id}/live") as ws:
        # 1. Handshake response
        init_msg = ws.receive_json()
        assert init_msg["type"] == "connected"
        assert init_msg["job_id"] == job_id
        assert "horizon_days" in init_msg
        assert init_msg["current_day"] == -1

        # 2. Step 2 days
        ws.send_json({"type": "step", "n_days": 2})
        frame1 = ws.receive_json()
        assert frame1["type"] == "frame"
        f1_data = frame1["frame"]
        assert f1_data["day"] == 0
        assert "wall_time_sec" in f1_data
        assert "agent_days_per_sec" in f1_data
        assert f1_data["agent_days_per_sec"] >= 0.0
        assert "backend_status" in f1_data

        frame2 = ws.receive_json()
        assert frame2["type"] == "frame"
        f2_data = frame2["frame"]
        assert f2_data["day"] == 1

        # 3. Pause
        ws.send_json({"type": "pause"})
        paused_msg = ws.receive_json()
        assert paused_msg["type"] == "paused"
        assert paused_msg["current_day"] == 1


def test_t_b_checkpoint_persistence_across_restart(tmp_path):
    """Verify pausing serializes latest_checkpoint.pkl and restarting reloads state cleanly."""
    job_id = f"test_cp_restart_{int(time.time())}"
    storage_dir = tmp_path / "runs"

    # Step simulation 3 days and pause
    with TestClient(app) as client:
        with client.websocket_connect(f"/api/v2/runs/{job_id}/live") as ws:
            ws.receive_json() # connected
            ws.send_json({"type": "step", "n_days": 3})
            ws.receive_json() # day 0
            ws.receive_json() # day 1
            ws.receive_json() # day 2
            ws.send_json({"type": "pause"})
            ws.receive_json() # paused

    # Verify checkpoint file exists on disk
    cp_file = Path("runs") / job_id / "latest_checkpoint.pkl"
    assert cp_file.exists(), f"Checkpoint file {cp_file} must exist on disk"

    with open(cp_file, "rb") as f:
        cp = pickle.load(f)
        assert cp.day == 2

    # Simulate server restart by reconnecting to new websocket session
    with TestClient(app) as client2:
        with client2.websocket_connect(f"/api/v2/runs/{job_id}/live") as ws2:
            init_msg = ws2.receive_json()
            assert init_msg["type"] == "connected"
            assert init_msg["current_day"] == 2

            # Step 1 more day from reloaded checkpoint
            ws2.send_json({"type": "step", "n_days": 1})
            res = ws2.receive_json()
            # If history was sent, look for frame
            if res.get("type") == "history":
                res = ws2.receive_json()
            assert res["type"] == "frame"
            assert res["frame"]["day"] == 3


def test_t_b_intervention_injection_via_websocket(client):
    """Verify injecting an intervention dynamically modifies scenario pack for subsequent days."""
    job_id = f"test_inject_ws_{int(time.time())}"

    with client.websocket_connect(f"/api/v2/runs/{job_id}/live") as ws:
        ws.receive_json() # connected
        # Step 2 days
        ws.send_json({"type": "step", "n_days": 2})
        ws.receive_json() # d0
        ws.receive_json() # d1

        # Inject intervention
        action_payload = {
            "name": "Live Emergency Transit Reduction",
            "start_day": 2,
            "end_day": 30,
            "target_areas": ["A01"],
            "measure_type": "transit_restriction",
            "parameter_overrides": {"contact_rate_multiplier": 0.5},
            "compliance_target": 0.85,
        }
        ws.send_json({"type": "inject", "action": action_payload})
        inj_res = ws.receive_json()
        assert inj_res["type"] == "injected"
        assert inj_res["record"]["action"]["name"] == "Live Emergency Transit Reduction"

        # Step day 2 and verify active_measures contains transit_restriction
        ws.send_json({"type": "step", "n_days": 1})
        frame_msg = ws.receive_json()
        assert frame_msg["type"] == "frame"
        f_data = frame_msg["frame"]
        assert f_data["day"] == 2
        assert "transit_restriction" in f_data["active_measures"]


def test_t_b_branching_from_checkpoint(client):
    """Verify branching creates an independent run forked from an active checkpoint."""
    source_id = f"test_branch_src_{int(time.time())}"
    branch_id = f"test_branch_fork_{int(time.time())}"

    # Step source run 3 days
    with client.websocket_connect(f"/api/v2/runs/{source_id}/live") as ws:
        ws.receive_json()
        ws.send_json({"type": "step", "n_days": 3})
        ws.receive_json()
        ws.receive_json()
        ws.receive_json()
        ws.send_json({"type": "pause"})
        ws.receive_json()

    # Call branch endpoint
    resp = client.post(
        f"/api/v2/runs/{source_id}/branch",
        json={"branch_job_id": branch_id, "checkpoint_day": 2},
    )
    assert resp.status_code == 200
    b_data = resp.json()
    assert b_data["branch_job_id"] == branch_id
    assert b_data["checkpoint_day"] == 2

    # Verify branch run resumes from day 2
    with client.websocket_connect(f"/api/v2/runs/{branch_id}/live") as ws_branch:
        init_b = ws_branch.receive_json()
        assert init_b["type"] == "connected"
        assert init_b["current_day"] == 2
        ws_branch.send_json({"type": "step", "n_days": 1})
        # Handle history if sent
        f_msg = ws_branch.receive_json()
        if f_msg.get("type") == "history":
            f_msg = ws_branch.receive_json()
        assert f_msg["type"] == "frame"
        assert f_msg["frame"]["day"] == 3
