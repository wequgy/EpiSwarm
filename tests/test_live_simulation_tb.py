"""Stage T-B / R5 Contract Tests: Server-Driven WebSocket, Stepping, Checkpoints, Injection, and Branching."""

import pickle
import time
from pathlib import Path
import pytest
from starlette.testclient import TestClient

from episwarm.api.main import app
from episwarm.service.models import RunCreateRequest
from episwarm.service.runner import RunRunner, runner_registry


def _create_paused_runner(job_id: str, horizon_days: int = 10) -> RunRunner:
    req = RunCreateRequest(
        region_id="example_synthetic",
        disease_id="respiratory_generic",
        scenario_id="targeted_containment",
        scale_agents=500,
        horizon_days=horizon_days,
        behavior_mode="rule",
        random_seed=42,
    )
    runner = RunRunner(job_id=job_id, req=req)
    runner_registry.register(runner)
    runner.start(auto_play=False)
    for _ in range(100):
        if runner.live_run is not None:
            break
        time.sleep(0.05)
    assert runner.live_run is not None
    return runner


@pytest.fixture
def client():
    return TestClient(app)


def test_t_b_websocket_handshake_and_step(client):
    """Verify WebSocket state handshake and stepping with honest throughput metrics."""
    job_id = f"test_live_ws_{int(time.time())}"
    _create_paused_runner(job_id)

    with client.websocket_connect(f"/api/v2/runs/{job_id}/live") as ws:
        init_msg = ws.receive_json()
        assert init_msg["type"] == "state"
        assert init_msg["job_id"] == job_id
        assert init_msg["current_day"] == -1

        ws.send_json({"type": "step", "n_days": 2})
        frame1 = ws.receive_json()
        assert frame1["type"] == "frame"
        assert frame1["frame"]["day"] == 0
        assert "wall_time_sec" in frame1["frame"]
        assert frame1["frame"]["agent_days_per_sec"] >= 0.0

        frame2 = ws.receive_json()
        assert frame2["type"] == "frame"
        assert frame2["frame"]["day"] == 1

        ws.send_json({"type": "pause"})
        msg = ws.receive_json()
        if msg["type"] == "state":
            msg = ws.receive_json()
        assert msg["type"] == "paused"
        assert msg["current_day"] == 1


def test_t_b_checkpoint_persistence_across_restart(tmp_path):
    """Verify pausing serializes latest_checkpoint.pkl and reloads state cleanly."""
    job_id = f"test_cp_restart_{int(time.time())}"
    runner = _create_paused_runner(job_id)

    with TestClient(app) as client:
        with client.websocket_connect(f"/api/v2/runs/{job_id}/live") as ws:
            ws.receive_json()  # state
            ws.send_json({"type": "step", "n_days": 3})
            ws.receive_json()  # day 0
            ws.receive_json()  # day 1
            ws.receive_json()  # day 2
            ws.send_json({"type": "pause"})
            ws.receive_json()

    cp_file = Path("runs") / job_id / "latest_checkpoint.pkl"
    assert cp_file.exists(), f"Checkpoint file {cp_file} must exist on disk"

    with open(cp_file, "rb") as f:
        cp = pickle.load(f)
        assert cp.day == 2

    # Simulate reconnect
    with TestClient(app) as client2:
        with client2.websocket_connect(f"/api/v2/runs/{job_id}/live?since=3") as ws2:
            init_msg = ws2.receive_json()
            assert init_msg["type"] == "state"
            assert init_msg["current_day"] == 2
            ws2.send_json({"type": "step", "n_days": 1})
            res = ws2.receive_json()
            assert res["type"] == "frame"
            assert res["frame"]["day"] == 3


def test_t_b_intervention_injection_via_websocket(client):
    """Verify injecting an intervention dynamically modifies scenario pack for subsequent days."""
    job_id = f"test_inject_ws_{int(time.time())}"
    _create_paused_runner(job_id)

    with client.websocket_connect(f"/api/v2/runs/{job_id}/live") as ws:
        ws.receive_json()  # state
        ws.send_json({"type": "step", "n_days": 2})
        ws.receive_json()  # d0
        ws.receive_json()  # d1

        action_payload = {
            "name": "Live Emergency Transit Reduction",
            "start_day": 2,
            "end_day": 30,
            "area_id": "ALL",
            "measure_type": "transit_restriction",
            "stringency": 0.5,
        }
        ws.send_json({"type": "inject", "action": action_payload})
        inj_res = ws.receive_json()
        assert inj_res["type"] == "injected"
        assert inj_res["record"]["action"]["name"] == "Live Emergency Transit Reduction"

        ws.send_json({"type": "step", "n_days": 1})
        frame_msg = ws.receive_json()
        assert frame_msg["type"] == "frame"
        assert frame_msg["frame"]["day"] == 2
        assert "transit_restriction" in frame_msg["frame"]["active_measures"]


def test_t_b_branching_from_checkpoint(client):
    """Verify branching creates an independent run forked from an active checkpoint."""
    source_id = f"test_branch_src_{int(time.time())}"
    branch_id = f"test_branch_fork_{int(time.time())}"
    _create_paused_runner(source_id)

    with client.websocket_connect(f"/api/v2/runs/{source_id}/live") as ws:
        ws.receive_json()
        ws.send_json({"type": "step", "n_days": 3})
        ws.receive_json()
        ws.receive_json()
        ws.receive_json()
        ws.send_json({"type": "pause"})
        ws.receive_json()

    resp = client.post(
        f"/api/v2/runs/{source_id}/branch",
        json={"branch_job_id": branch_id, "checkpoint_day": 2},
    )
    assert resp.status_code == 200
    b_data = resp.json()
    assert b_data["branch_job_id"] == branch_id
    assert b_data["checkpoint_day"] == 2
