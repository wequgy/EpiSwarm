from pathlib import Path
import pytest

from episwarm.ai.config import BackendUnavailable
from episwarm.ai.project_quota import ProjectQuota
from episwarm.service import run_inputs
from episwarm.service.case_file import CaseFileService
from episwarm.service.models import RunCreateRequest
from episwarm.service.runner import RunRunner


def test_review_launch_and_replay_tamper(tmp_path, monkeypatch):
    service = CaseFileService(str(tmp_path / "cases"))
    monkeypatch.setattr(run_inputs, "CaseFileService", lambda: service)
    monkeypatch.setattr(run_inputs, "RUNS_DIR", tmp_path)
    req = RunCreateRequest(case_id="case_sandbox", region_id="example_synthetic", scenario_id="baseline",
                           scale_agents=100, horizon_days=3, behavior_mode="none")
    directory, manifest = run_inputs.prepare_inputs(req)
    original_digest = req.execution_sha256
    service.update_section("case_sandbox", "disease", {"target_r0": 1.2})
    assert run_inputs.prepare_inputs(req)[0] == directory
    assert req.execution_sha256 == original_digest
    runner = RunRunner("test_snapshot", req, storage_dir=tmp_path)
    runner._prepare_session()
    assert runner.live_run.disease_pack.transmission.r0 == manifest["case"]["disease_overrides"]["r0"]
    runner.live_run.resume()
    frames = runner.live_run.step(3)
    assert [frame.day for frame in frames] == [0, 1, 2]
    assert all(sum(f.global_counts.values()) == 100 for f in frames)
    assert all(f.active_infectious_agents == sum(f.global_counts[s.name] for s in runner.live_run.disease_pack.states if s.infectious) for f in frames)
    (directory / "region" / "areas.csv").write_bytes(b"tampered")
    with pytest.raises(ValueError, match="integrity"):
        run_inputs.read_inputs(original_digest)


def test_quota_shared_between_workers_and_reconciled(tmp_path):
    a, b = [ProjectQuota(tmp_path / "quota.db", rpm=2, tpm=10, rpd=3) for _ in range(2)]
    first = a.reserve(8, now=1)
    with pytest.raises(BackendUnavailable):
        b.reserve(3, now=2)
    a.reconcile(first, 5)
    b.reserve(5, now=3)
    with pytest.raises(BackendUnavailable):
        a.reserve(1, now=4)
    b.reserve(1, now=64)
    with pytest.raises(BackendUnavailable):
        a.reserve(1, now=125)


def test_quota_wait_window_and_rpd_immediate_fail(tmp_path, monkeypatch):
    import episwarm.ai.project_quota as pq

    clock = [100.0]
    sleeps = []

    def fake_time():
        return clock[0]

    def fake_sleep(sec):
        sleeps.append(sec)
        clock[0] += sec

    monkeypatch.setattr(pq.time, "time", fake_time)
    monkeypatch.setattr(pq.time, "sleep", fake_sleep)

    quota = ProjectQuota(tmp_path / "quota_wait.db", rpm=1, tpm=100, rpd=2)
    quota.reserve(10)  # t=100, consumes 1/1 RPM, 1/2 RPD

    # Second call at t=100 with wait_timeout_sec=65.0 should sleep until t=160.05 and succeed
    clock[0] = 100.0
    quota.reserve(10, wait_timeout_sec=65.0)
    assert len(sleeps) >= 1
    assert clock[0] >= 160.0

    # Third call at t=161.0 hits daily RPD=2 -> fails immediately without sleeping
    sleeps_before = len(sleeps)
    clock[0] = 161.0
    with pytest.raises(BackendUnavailable) as exc:
        quota.reserve(10, wait_timeout_sec=65.0)
    assert exc.value.error_code == "quota_exceeded"
    assert len(sleeps) == sleeps_before


def test_api_v2_runs_review_post_contract(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from episwarm.api.main import app

    service = CaseFileService(str(tmp_path / "cases"))
    monkeypatch.setattr(run_inputs, "CaseFileService", lambda: service)
    monkeypatch.setattr(run_inputs, "RUNS_DIR", tmp_path)

    client = TestClient(app)
    res = client.post(
        "/api/v2/runs/review",
        json={
            "case_id": "case_sandbox",
            "region_id": "example_synthetic",
            "scenario_id": "baseline",
            "scale_agents": 100,
            "horizon_days": 3,
            "behavior_mode": "none",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["execution_sha256"]
    assert body["case"]["ready_to_launch"] is True

def test_london_register_mismatch_and_replicates_block_before_preflight(tmp_path, monkeypatch):
    from fastapi import HTTPException
    from episwarm.api.v2 import live

    service = CaseFileService(str(tmp_path / "cases"))
    original = service.get_case_file("case_london_wave1")
    original.sections["area_population"].update(total_population=1470000, areas=[
        {"id": code, "population": population} for code, population in (
            ("camden", 270000), ("westminster", 260000), ("lambeth", 320000),
            ("southwark", 310000), ("tower_hamlets", 310000)
        )
    ])
    service._save_case_file(original)
    monkeypatch.setattr(run_inputs, "CaseFileService", lambda: service)
    monkeypatch.setattr(run_inputs, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(live.job_manager, "submit_job", lambda *a, **k: pytest.fail("Unexpected launch"))
    req = RunCreateRequest(case_id="case_london_wave1", region_id="reference_london",
                           scenario_id="baseline", disease_id="respiratory_generic",
                           scale_agents=50000, behavior_mode="decision_model", n_replicates=3)
    result = live.review_execution_inputs(req)
    assert result["population"] == {"represented": 1470000, "areas": 5,
                                    "simulated": 50000, "sampling_ratio": 29.4}
    assert len(result["launch_blockers"]) == 2
    with pytest.raises(HTTPException, match="historical reference register") as error:
        live.create_and_start_run(req)
    assert error.value.status_code == 422

def test_population_state_uses_frozen_run_metadata(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from episwarm.api.v2 import live

    monkeypatch.setattr(run_inputs, "RUNS_DIR", tmp_path)
    req = RunCreateRequest(region_id="example_synthetic", scenario_id="baseline", scale_agents=200)
    snapshot, record = run_inputs.prepare_inputs(req)
    runner = SimpleNamespace(req=req, get_state_payload=lambda: {"job_id": "job_demo", "state": "running"})
    monkeypatch.setattr(live.runner_registry, "get", lambda _: runner)
    state = live.get_run_state("job_demo")
    assert state["run_population"]["simulated"] == 200
    assert state["run_population"]["represented"] == record["population"]["represented"]
    assert state["run_population"]["outcome_basis"] == "simulated_agents"

    monkeypatch.setattr(live.runner_registry, "get", lambda _: None)
    job = SimpleNamespace(job_id="job_demo", request=req, status=SimpleNamespace(value="COMPLETED"),
                          error=None, current_day=10, total_days=10, progress=1.0, created_at="")
    monkeypatch.setattr(live.job_manager, "get_job", lambda _: job)
    assert live.get_run_state("job_demo")["run_population"] == state["run_population"]

    (snapshot / "inputs.json").write_text("{}", encoding="utf-8")
    assert live.get_run_state("job_demo")["run_population"] is None

def test_decision_quota_reports_transport_outcomes(tmp_path):
    import sqlite3

    path = tmp_path / "quota.sqlite"
    quota = ProjectQuota(path, rpm=10, tpm=100, rpd=100)
    assert quota.status()["requests_last_day"] == 0
    assert not path.exists()

    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE reservations(id INTEGER PRIMARY KEY, moment REAL, tokens INTEGER)")
        db.execute("INSERT INTO reservations(moment,tokens) VALUES (20, 7)")
    assert quota.status(now=30)["unresolved_last_day"] == 1
    sent = quota.reserve(30, now=31)
    failed = quota.reserve(15, now=32)
    quota.finish(sent, succeeded=True, actual=25)
    quota.finish(failed, succeeded=False)
    status = ProjectQuota(path, rpm=10, tpm=100, rpd=100).status(now=33)
    assert (status["requests_last_minute"], status["tokens_last_minute"]) == (3, 47)
    assert (status["succeeded_last_day"], status["failed_last_day"], status["unresolved_last_day"]) == (1, 1, 1)
    assert quota.status(now=95)["requests_last_minute"] == 0


def test_estimator_uses_gateway_batch_limit(monkeypatch):
    from math import ceil
    from episwarm.service.estimator import ResourceEstimator

    monkeypatch.setenv("GEMINI_MAX_BATCH_SIZE", "12")
    estimate = ResourceEstimator.estimate(1000, behavior_mode="decision_model")
    assert estimate.estimated_api_calls == ceil(estimate.estimated_decision_queries / 12)

def test_fixture_dispatch_records_provider_attempts_and_reuses_cached_answer(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from episwarm.ai.gemini_decision import AdaptiveRateLimiter, GeminiDecisionClient

    quota = ProjectQuota(tmp_path / "decisions.db", rpm=10, tpm=1000, rpd=20)
    client = GeminiDecisionClient(api_key=None, cache_dir=tmp_path / "cache", max_attempts=1)
    client.project_quota = quota
    client.rate_limiter = AdaptiveRateLimiter(min_interval_sec=0, tpm_limit=0)
    calls = []

    def create(**kwargs):
        calls.append(kwargs["model"])
        if len(calls) > 1:
            raise RuntimeError("503 fixture failure with private payload")
        answer = SimpleNamespace(choice="a", confidence=1.0, probabilities={"a": 1.0, "b": 0.0})
        return SimpleNamespace(answers={"q1": answer}, usage_metadata=SimpleNamespace(total_token_count=31))

    client._client = SimpleNamespace(decisions=SimpleNamespace(create=create))
    question = {"q1": {"type": "choice", "options": ["a", "b"], "instructions": "Select a fixture value"}}
    assert client.make_decisions("sample", question)["q1"].chosen_value == "a"
    assert client.make_decisions("sample", question)["q1"].source.value == "cache_llm"
    with pytest.raises(BackendUnavailable, match="request failed") as error:
        client.make_decisions("different sample", question)
    assert "private payload" not in str(error.value)
    assert len(calls) == 2
    status = quota.status()
    assert (status["succeeded_last_day"], status["failed_last_day"]) == (1, 1)
    assert status["tokens_last_minute"] > 31
