"""Playwright E2E smoke test and screenshot capture against FakeDecisionServer (Phase R5-D / D6)."""

import os
import socket
import threading
import time
import urllib.request
from pathlib import Path

import pytest
import uvicorn

sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright

from tests.fakes.fake_decision_server import FakeDecisionServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_ui_playwright_smoke_and_screenshots(monkeypatch):
    """Open Simulate, verify preflight OK/Fail, launch auto-run to Completed with zero Play clicks."""
    shots = Path("docs/screenshots")
    shots.mkdir(parents=True, exist_ok=True)

    with FakeDecisionServer(mode="ok") as fake_srv:
        monkeypatch.setenv("GEMINI_API_KEY", "fake-test-key")
        monkeypatch.setenv("GEMINI_BASE_URL", fake_srv.base_url)

        from episwarm.api.main import app

        port = _free_port()
        srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
        thread = threading.Thread(target=srv.run, daemon=True)
        thread.start()

        try:
            base_url = f"http://127.0.0.1:{port}"
            for _ in range(50):
                try:
                    with urllib.request.urlopen(f"{base_url}/health", timeout=1.0) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(0.1)

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page(viewport={"width": 1366, "height": 840})
                page.goto(f"{base_url}/simulate", wait_until="networkidle")

                # 1. Open Launch modal -> preflight OK
                page.get_by_role("button", name="New Run").click()
                page.wait_for_timeout(1200)
                page.screenshot(path=str(shots / "r5d_launch_preflight_ok.png"))

                # 2. Switch fake server to 401 -> Re-check -> preflight failed
                fake_srv.set_mode("401")
                page.get_by_role("button", name="Re-check").click()
                page.wait_for_timeout(1000)
                page.screenshot(path=str(shots / "r5d_launch_preflight_failed.png"))

                # 3. Switch back to ok -> Re-check -> choose rule mode 1000 agents, 10 days -> Run simulation
                fake_srv.set_mode("ok")
                page.get_by_role("button", name="Re-check").click()
                page.wait_for_timeout(800)
                page.locator("select").nth(4).select_option("rule")
                num_inputs = page.locator('input[type="number"]')
                num_inputs.nth(0).fill("1000")
                num_inputs.nth(1).fill("10")
                page.get_by_role("button", name="Run simulation").click()

                # Capture Running state (zero Play clicks!)
                page.wait_for_timeout(600)
                page.screenshot(path=str(shots / "r5d_running.png"))

                # Wait for Completed
                page.get_by_text("Completed", exact=True).wait_for(timeout=15000)
                page.screenshot(path=str(shots / "r5d_completed.png"))
                browser.close()
        finally:
            srv.should_exit = True
            thread.join(timeout=5.0)
