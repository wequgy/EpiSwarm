# EpiSwarm Studio Live Run Protocol (R5)

## 1. Unified Server-Driven Lifecycle (`RunRunner`)
Every simulation run is executed by a single authoritative server-side `RunRunner` (`src/episwarm/service/runner.py`) wrapping a persistent `SimulationSession` (`src/episwarm/engine/session.py`).

### State Machine
```
created -> preflighting -> preparing -> running <-> paused -> completed | failed | stopped
                                                └-> backend_error (paused, recoverable)
```
- `user_paused` is tracked independently of engine internal pause flags.
- WebSocket and SSE clients are passive viewers: **disconnecting never pauses or stops the run**.

## 2. REST Endpoints (`/api/v2/...`)
- `GET /api/v2/limits`: Unified min/max/default limits for agents, horizon, replicates, and `llm_deep_agents`.
- `GET /api/v2/llm/preflight?mode=...&refresh=bool`: Executes a minimal real call through production LLM clients (`use_cache=False`, `allow_degrade=False`, 8s timeout), returning `{ok, latency_ms, model, error_code, message, remediation, checked_at, key_present}` (cached 60s).
- `POST /api/v2/runs`: Runs preflight when LLM mode is requested; returns RFC 7807 `409 application/problem+json` without creating a job if preflight fails. Otherwise creates the `RunRunner` and auto-starts execution.
- `GET /api/v2/runs/{id}/state`: Authoritative runner state (`state`, `reason`, `current_day`, `total_days`, `progress`, `decision_sources`, `backend`, `model`).
- `GET /api/v2/runs/{id}/frames?since=N`: Returns frames with `day >= N`.
- `POST /api/v2/runs/{id}/{pause,resume,stop,step,retry,continue-rule}`: Explicit lifecycle controls.

## 3. WebSocket Protocol (`WS /api/v2/runs/{id}/live?since=N`)
- **On connect:** Server sends `{"type": "state", ...}` followed by `{"type": "history", "frames": [...]}` for frames with `day >= since`.
- **Streaming:** Server emits `frame`, `progress` (`day`, `total_days`, `eta_sec`, `decision_sources`), `state`, and `error` messages, plus `{"type": "ping"}` every 15s (client replies `{"type": "pong"}`).
- **Live pacing:** Live runs advance at full backend speed (no artificial server sleep); post-completion replay speed is strictly client-side (*"playback of recorded run"*).

## 4. Persistence (`runs/<job_id>/`)
- `frames.jsonl` + `frames_index.json`: Append-only daily frame stream.
- `latest_checkpoint.pkl`: Saved every `checkpoint_interval_days` (default 5) and on pause, stop, `backend_error`, and completion.
