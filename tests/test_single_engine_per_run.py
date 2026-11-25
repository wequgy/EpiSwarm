"""Reproduction test R-2: Two engines created per run (Phase R5-A)."""

import asyncio
import json
import socket
import threading
import time
import urllib.request

import uvicorn
import websockets

from episwarm.api.main import app
from episwarm.api.v1.runs import job_manager
from episwarm.api.v2 import live as api_v2_live


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_r2_single_engine_per_run(monkeypatch):
    """Launching a run and opening live WS must result in exactly 1 SimulationSession for that run_id."""
    from episwarm.engine.session import SimulationSession

    sessions_for_job = {}
    orig_session_init = SimulationSession.__init__

    def tracked_session_init(self, *args, **kwargs):
        jid = kwargs.get("job_id")
        if jid:
            sessions_for_job.setdefault(jid, []).append("SimulationSession")
        return orig_session_init(self, *args, **kwargs)

    monkeypatch.setattr(SimulationSession, "__init__", tracked_session_init)

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    try:
        base_http = f"http://127.0.0.1:{port}"
        for _ in range(50):
            try:
                with urllib.request.urlopen(f"{base_http}/health", timeout=1.0) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.1)

        req_body = json.dumps({
            "region_id": "example_synthetic",
            "disease_id": "respiratory_generic",
            "scenario_id": "targeted_containment",
            "scale_agents": 1000,
            "horizon_days": 5,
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

        async def _connect_ws():
            ws_url = f"ws://127.0.0.1:{port}/api/v2/runs/{job_id}/live"
            async with websockets.connect(ws_url, open_timeout=10) as ws:
                deadline = time.monotonic() + 15.0
                while time.monotonic() < deadline:
                    raw = await asyncio.wait_for(ws.recv(), timeout=5.0)
                    msg = json.loads(raw)
                    if msg.get("type") in ("frame", "completed"):
                        break

        asyncio.run(_connect_ws())

        engines = sessions_for_job.get(job_id, [])
        assert len(engines) == 1, f"Expected exactly 1 engine execution for {job_id}, got {len(engines)}: {engines}"
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
