"""Local controllable HTTP fake decision server for hermetic testing (Phase R5-A).

Mimics decision endpoints (Gemini Decisions and Jev/SystemOne) in controllable modes:
  - ok: returns calibrated probabilities with source=TEST_FAKE
  - slow: sleeps longer than client timeout before responding
  - 401: returns HTTP 401 Unauthorized (auth_failed)
  - 404: returns HTTP 404 Not Found (model_not_found)
  - 429: returns HTTP 429 Too Many Requests (rate_limited)
  - 500: returns HTTP 500 Internal Server Error
  - malformed: returns HTTP 200 with invalid JSON / missing answers
  - drop_mid_run: returns OK for the first `drop_after` requests, then HTTP 500

Must ONLY be used in tests and sandbox verification; never selectable in UI.
"""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional


class FakeDecisionServer:
    """Thread-backed local HTTP server simulating LLM decision backends."""

    def __init__(self, mode: str = "ok", slow_sec: float = 12.0, drop_after: int = 2):
        self.mode = mode
        self.slow_sec = slow_sec
        self.drop_after = drop_after
        self.request_count = 0
        self._lock = threading.Lock()
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self.port: int = 0

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def set_mode(self, mode: str, drop_after: Optional[int] = None) -> None:
        with self._lock:
            self.mode = mode
            if drop_after is not None:
                self.drop_after = drop_after
                self.request_count = 0

    def start(self) -> "FakeDecisionServer":
        parent = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return  # Silence stdout spam during pytest

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length", "0"))
                raw_body = self.rfile.read(length) if length > 0 else b"{}"
                try:
                    payload = json.loads(raw_body.decode("utf-8"))
                except Exception:
                    payload = {}

                with parent._lock:
                    parent.request_count += 1
                    req_num = parent.request_count
                    mode = parent.mode
                    drop_after = parent.drop_after
                    slow_sec = parent.slow_sec

                if mode == "drop_mid_run" and req_num > drop_after:
                    mode = "500"

                if mode == "slow":
                    time.sleep(slow_sec)

                if mode in ("401", "404", "429", "500"):
                    code = int(mode)
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(json.dumps({
                        "error": {"code": code, "message": f"Fake server simulated HTTP {code}"}
                    }).encode("utf-8"))
                    return

                if mode == "malformed":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b"{not_valid_json_or_missing_answers")
                    return

                # Mode OK: inspect payload shape (Jev vs Gemini Decisions)
                if "options" in payload and "question" in payload:
                    # Jev / SystemOne shape
                    opts = payload.get("options", ["yes", "no"])
                    w = 1.0 / max(1, len(opts))
                    probs = {str(o): w for o in opts}
                    resp_obj = {
                        "probabilities": probs,
                        "source": "TEST_FAKE",
                        "model": payload.get("model", "jev-test-fake"),
                    }
                else:
                    # Gemini Decisions shape: { "questions": { qid: { "criteria": {opt: desc}, ... } } }
                    questions = payload.get("questions", {})
                    answers: Dict[str, Any] = {}
                    for qid, q_spec in questions.items():
                        criteria = q_spec.get("criteria", {"yes": "yes", "no": "no"})
                        if isinstance(criteria, dict) and criteria:
                            opts = list(criteria.keys())
                        elif isinstance(criteria, list) and criteria:
                            opts = [str(x) for x in criteria]
                        else:
                            opts = ["yes", "no"]
                        # Deterministic skewed distribution summing to 1.0
                        if len(opts) == 1:
                            probs = {opts[0]: 1.0}
                        else:
                            first_p = 0.72
                            rem_p = (1.0 - first_p) / (len(opts) - 1)
                            probs = {opts[0]: first_p}
                            for o in opts[1:]:
                                probs[o] = rem_p
                        answers[qid] = {
                            "choice": opts[0],
                            "confidence": probs[opts[0]],
                            "probabilities": probs,
                        }
                    resp_obj = {
                        "answers": answers,
                        "source": "TEST_FAKE",
                    }

                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps(resp_obj).encode("utf-8"))

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None

    def __enter__(self) -> "FakeDecisionServer":
        return self.start()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.stop()
