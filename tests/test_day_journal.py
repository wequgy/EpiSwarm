"""Filesystem and process failure coverage for the day journal and quota coordinator."""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from episwarm.ai.project_quota import ProjectQuota
from episwarm.service.day_journal import DayCommitError, RunDayJournal, StaleRunWriter


def frame(day):
    return json.dumps({"job_id": "job_test", "day": day}).encode()


@pytest.mark.parametrize(("stage", "expected"), [("insert", 0), ("pointer", 0), ("commit", 0), ("ack", 1)])
def test_killing_writer_cannot_publish_a_partial_day(tmp_path, stage, expected):
    journal = RunDayJournal(tmp_path, "job_test", "manifest")
    generation = journal.claim()
    journal.commit(generation, 0, frame(0), b"checkpoint-0", b"decisions-0")
    worker = r"""
import os,sys,json
from pathlib import Path
from episwarm.service.day_journal import RunDayJournal
stage=sys.argv[2]
class WorkerJournal(RunDayJournal):
    def _connect(self, read_only=False):
        conn=super()._connect(read_only)
        def crash(sql):
            sql=sql.strip()
            if ((stage=='insert' and sql.startswith('INSERT INTO days')) or
                (stage=='pointer' and sql.startswith('UPDATE run SET committed_day')) or
                (stage=='commit' and sql=='COMMIT')):
                os._exit(70)
        conn.set_trace_callback(crash)
        return conn
journal=WorkerJournal(Path(sys.argv[1]),'job_test','manifest')
journal.commit(int(sys.argv[3]),1,json.dumps({'job_id':'job_test','day':1}).encode(),b'checkpoint-1',b'decisions-1')
os._exit(70)
"""
    result = subprocess.run([sys.executable, "-c", worker, str(tmp_path), stage, str(generation)], timeout=30)
    assert result.returncode == 70
    assert journal.head() == expected
    frames, checkpoint = journal.recover()
    assert [json.loads(payload)["day"] for payload in frames] == list(range(expected + 1))
    assert checkpoint == f"checkpoint-{expected}".encode()
    assert list(journal.decisions_through(expected)) == [f"decisions-{day}".encode() for day in range(expected + 1)]
    replacement = journal.claim()
    if expected == 0:
        journal.commit(replacement, 1, frame(1), b"checkpoint-1", b"decisions-1")
    journal.commit(replacement, 1, frame(1), b"checkpoint-1", b"decisions-1")
    assert len(journal.frame_bytes()) == 2


def test_worker_fencing_and_integrity(tmp_path):
    writer = RunDayJournal(tmp_path, "job_test", "manifest")
    old_generation = writer.claim()
    new_generation = RunDayJournal(tmp_path, "job_test", "manifest").claim()
    with pytest.raises(StaleRunWriter):
        writer.commit(old_generation, 0, frame(0), b"a", b"")
    with pytest.raises(DayCommitError, match="predecessor"):
        writer.commit(new_generation, 1, frame(1), b"a", b"")
    writer.commit(new_generation, 0, frame(0), b"a", b"decision")
    with pytest.raises(DayCommitError, match="Conflicting replay"):
        writer.commit(new_generation, 0, frame(0), b"b", b"")
    with pytest.raises(DayCommitError, match="identity"):
        RunDayJournal(tmp_path, "job_test", "wrong-manifest").recover()
    with sqlite3.connect(writer.path) as conn:
        conn.execute("UPDATE days SET checkpoint=?", (b"corrupted",))
    with pytest.raises(DayCommitError, match="Checksum mismatch"):
        writer.recover()


def test_two_processes_share_the_same_quota_and_dead_workers_still_count(tmp_path):
    path = tmp_path / "quota.sqlite"
    script = r"""
import os,sys
from pathlib import Path
from episwarm.ai.project_quota import ProjectQuota
from episwarm.ai.config import BackendUnavailable
quota=ProjectQuota(Path(sys.argv[1]),rpm=3,tpm=20,rpd=10)
allowed=0
for _ in range(3):
    try:
        quota.reserve(10,now=100)
        allowed+=1
    except BackendUnavailable:
        pass
print(allowed,flush=True)
os._exit(0)
"""
    workers = [subprocess.Popen([sys.executable, "-c", script, str(path)],
                                text=True, stdout=subprocess.PIPE) for _ in range(2)]
    for worker in workers:
        assert worker.wait(timeout=30) == 0
    assert sum(int(worker.stdout.read().strip()) for worker in workers) == 2
    for worker in workers:
        worker.stdout.close()
    quota = ProjectQuota(path, rpm=3, tpm=20, rpd=10)
    assert quota.status(now=101)["unresolved_last_day"] == 2
    assert quota.status(now=101)["tokens_last_minute"] == 20
    assert quota.status(now=161)["tokens_last_minute"] == 0
    assert quota.reserve(10, now=161)

def test_process_restart_resumes_published_day_when_job_progress_write_is_lost(tmp_path, monkeypatch):
    import time

    from episwarm.service import jobs, run_inputs, runner
    from episwarm.service.models import JobStatus

    worker = r"""
import os,sys,time
from pathlib import Path
from episwarm.service import jobs,run_inputs,runner
from episwarm.service.models import RunCreateRequest
root=Path(sys.argv[1])
jobs.RUNS_DIR=run_inputs.RUNS_DIR=runner.RUNS_DIR=root
manager=jobs.JobManager(root/'jobs.sqlite')
manager._update_job_progress=lambda *args:os._exit(81)
request=RunCreateRequest(region_id='example_synthetic',scenario_id='baseline',scale_agents=100,
                         horizon_days=3,behavior_mode='none')
run_inputs.prepare_inputs(request)
manager.submit_job(request)
time.sleep(25)
"""
    result = subprocess.run([sys.executable, "-c", worker, str(tmp_path)], timeout=45)
    assert result.returncode == 81
    monkeypatch.setattr(jobs, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(run_inputs, "RUNS_DIR", tmp_path)
    monkeypatch.setattr(runner, "RUNS_DIR", tmp_path)
    manager = jobs.JobManager(tmp_path / "jobs.sqlite")
    interrupted = manager.list_jobs().jobs[0]
    assert interrupted.status is JobStatus.INTERRUPTED
    assert interrupted.current_day == 0
    assert interrupted.progress == pytest.approx(1 / 3)
    resumed = manager.resume_interrupted(interrupted.job_id)
    deadline = time.monotonic() + 20
    while manager.get_job(interrupted.job_id).status is JobStatus.RUNNING and time.monotonic() < deadline:
        time.sleep(0.05)
    assert manager.get_job(interrupted.job_id).status is JobStatus.COMPLETED
    assert [frame.day for frame in resumed.get_frames_since(0)] == [0, 1, 2]
    assert manager.get_job(interrupted.job_id).current_day == 2


def test_all_provider_transports_share_reservations_and_reconcile_returned_usage(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from episwarm.ai.gemini_transport import dispatch, generate_content
    from episwarm.ai.config import BackendUnavailable

    project = ProjectQuota(tmp_path / "provider.sqlite", rpm=2, tpm=10_000, rpd=5)
    monkeypatch.setattr(ProjectQuota, "configured", lambda: project)
    sdk = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kwargs: SimpleNamespace(
        usage_metadata=SimpleNamespace(total_token_count=123)
    )))
    generate_content(sdk, contents=["fixture"])
    rest = SimpleNamespace(status_code=200, json=lambda: {"usageMetadata": {"totalTokenCount": 12}})
    assert dispatch(project, 20, lambda: rest) is rest
    with pytest.raises(BackendUnavailable):
        dispatch(project, 1, lambda: pytest.fail("Quota rejection must happen before dispatch"))
    status = project.status()
    assert status["tokens_last_minute"] == 135
    assert status["succeeded_last_day"] == 2

def test_validated_decision_is_reused_in_a_fresh_process(tmp_path):
    from types import SimpleNamespace
    from episwarm.ai.gemini_decision import AdaptiveRateLimiter, GeminiDecisionClient

    client = GeminiDecisionClient(api_key=None, base_url="http://127.0.0.1", cache_dir=tmp_path)
    client.rate_limiter = AdaptiveRateLimiter(min_interval_sec=0, tpm_limit=0)
    answer = SimpleNamespace(choice="yes", confidence=1.0, probabilities={"yes": 1.0})
    client._client = SimpleNamespace(decisions=SimpleNamespace(create=lambda **kwargs: SimpleNamespace(answers={"q": answer})))
    question = {"q": {"type": "choice", "options": ["yes", "no"], "instructions": "Fixture"}}
    client.make_decisions("recovery-fixture", question)

    worker = r"""
from pathlib import Path
import sys
from episwarm.ai.gemini_decision import GeminiDecisionClient
client=GeminiDecisionClient(api_key=None,base_url="http://127.0.0.1",cache_dir=Path(sys.argv[1]))
def forbidden(*args):
    raise AssertionError("Unexpected second transport call")
client._call_live_api=forbidden
question={"q":{"type":"choice","options":["yes","no"],"instructions":"Fixture"}}
answer=client.make_decisions("recovery-fixture",question)["q"]
assert answer.chosen_value=="yes" and answer.source.value=="cache_llm"
"""
    result = subprocess.run([sys.executable, "-c", worker, str(tmp_path)], timeout=30)
    assert result.returncode == 0
