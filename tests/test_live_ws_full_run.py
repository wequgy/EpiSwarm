"""Reproduction test R-1: WebSocket play loop dies after day 0 (Phase R5-A)."""

import asyncio
import json
import socket
import threading
import time
import urllib.request

import pytest
import uvicorn
import websockets

from episwarm.api.main import app


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_r1_ws_play_loop_runs_all_15_days_to_completion():
    """Start real uvicorn server, launch 2,000-agent 15-day rule run, send play, expect days 0..14 + completed."""
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    try:
        # Wait for server ready
        base_http = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"{base_http}/health", timeout=1.0) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.1)

        # Launch 2,000-agent, 15-day run in rule mode
        req_body = json.dumps({
            "region_id": "example_synthetic",
            "disease_id": "respiratory_generic",
            "scenario_id": "targeted_containment",
            "scale_agents": 2000,
            "horizon_days": 15,
            "behavior_mode": "rule",
            "n_replicates": 1,
            "use_mock": False,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{base_http}/api/v1/runs",
            data=req_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            job = json.loads(resp.read().decode("utf-8"))
        job_id = job["job_id"]

        async def _drive_ws():
            ws_url = f"ws://127.0.0.1:{port}/api/v2/runs/{job_id}/live"
            received_days = []
            completed = False
            async with websockets.connect(ws_url, open_timeout=10) as ws:
                await ws.send(json.dumps({"type": "play", "pace": "full"}))
                deadline = time.monotonic() + 10.0
                while time.monotonic() < deadline:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=1.5)
                    except asyncio.TimeoutError:
                        break
                    msg = json.loads(raw)
                    mtype = msg.get("type")
                    if mtype == "frame":
                        received_days.append(msg["frame"]["day"])
                    elif mtype == "history":
                        for f in msg.get("frames", []):
                            if f["day"] not in received_days:
                                received_days.append(f["day"])
                    elif mtype == "completed":
                        completed = True
                        break
            return received_days, completed

        received_days, completed = asyncio.run(_drive_ws())
        assert completed is True, f"Run never sent completed; received days={received_days}"
        assert sorted(set(received_days)) == list(range(15)), (
            f"Expected days 0..14, got {sorted(set(received_days))}"
        )
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
