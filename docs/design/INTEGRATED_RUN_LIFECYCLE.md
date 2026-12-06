# Integrated EpiSwarm lifecycle and Gemini decision operations

This change connects existing components for review, decision diagnostics and checkpoint verification. Scientific calibration remains **UNCALIBRATED** and independent validation remains **BLOCKED**.

## Current execution path

```mermaid
flowchart LR
    A[Case File review] --> M[Content-addressed execution manifest]
    M --> P[Launch and provider preflight]
    P --> J[SQLite job]
    J --> R[RunRunner checks manifest]
    R --> L[LiveRun and SimulationSession]
    L --> D[Gemini Decision adapter]
    D --> Q[Local quota ledger]
    D --> V[Provider transport]
    L --> F[Frame JSONL and checkpoint]
    F --> U[Simulation and result packaging]
    Q --> S[System quota diagnostics]
    H[Advisor and legacy Gemini calls] --> V
```

Review resolves pack defaults and case overrides before estimating. Launch rejects a changed digest and the runner verifies input file checksums before using them. The SQLite job table and the in-memory runner do not yet share an atomic lifecycle transaction. A process restart can mark a job interrupted without reconstructing its runner. Frame JSONL and checkpoint commits are separate. The new guard rejects mismatched persisted days before resuming from incompatible artifacts. It deliberately preserves evidence for diagnosis.

The Decision adapter uses SQLite reservations shared by cooperating processes on this host and an in-process concurrency limit. It coalesces cacheable duplicate requests through the existing in-process lock and disk cache. Other Gemini call sites remain in advisor/agent.py, advisor/llm_client.py and behavior/policy_gemini.py. They can consume provider quota outside this ledger. The quota view distinguishes local configuration from official project limits. A rolling day is a local reservation window. It may differ from a provider's reset schedule.

## Target ownership and decisions

```mermaid
flowchart LR
    A[Case edit] --> M[Versioned immutable run manifest]
    M --> P[Budgeted preflight]
    P --> J[Durable job state and owner]
    J --> L[Runner resumes a committed checkpoint]
    L --> G[Shared provider transport and quota ledger]
    L --> O[Atomic day commit]
    O --> S[Telemetry, replay and final results]
    G --> X[Transport and cache diagnostics]
    O --> L
```

| Decision | Implemented boundary | Remaining boundary |
|---|---|---|
| Use the existing quota ledger | Persist reservation outcomes and available token reconciliation. Expose rolling counters without issuing a provider call. | Route every existing Gemini client through the same budget accounting. Queue fairness and cross-process request deduplication are unverified. |
| Account for attempts rather than answers | Cache reuse consumes no reservation in the tested adapter. Rejected dispatches stop on local quota. Preflight allows one application-level dispatch attempt per probe. | Provider and SDK retry behavior is unverified. Returned transport responses can still fail decision validation. |
| Make public diagnostics safe to display | The quota endpoint returns only counts and configured limits. Decision errors use classified messages without raw exception payloads. Simulation displays structured backend errors and the checkpoint day for an active runner. | No run-tagged durable request journal or provider-side token split. Legacy transports still need a logging review. |
| Guard recovery at the persistence boundary | Reopening verifies frame identity and day continuity. An unfinished frame log needs a checkpoint and the checkpoint must match the last persisted day. | Add an atomic checkpoint and frame commit marker and durable job ownership before automatic recovery. This pass adds no automatic restart. |

Relevant states in the current runner are created, preparing, running, paused, backend_error, completed, failed and stopped. SQLite additionally marks interrupted jobs. On backend_error the active runner is paused and retry stays with the configured provider. A finished archived frame log can be viewed without resuming the simulation. Unfinished storage needs a coherent checkpoint before a caller can safely reopen it.

## Data contracts and diagnostics

- **Run identity.** The job stores its execution digest and UI routes carry the job ID. The digest identifies effective inputs, not eventual provider outputs.
- **Decision quota.** GET /api/v2/llm/quota returns configured RPM, TPM and RPD, rolling 60-second requests and tokens, rolling 24-hour requests, and counts of returned, failed and unresolved reservations. Tokens remain reserved for failed attempts. Older rows without outcomes remain unresolved until they age out. Status reads cannot create the database.
- **Recovery.** Runtime telemetry exposes checkpoint_day and backend_error_code for an active runner. Existing archived jobs omit fields where the server cannot establish them.
- **Resource estimate.** The estimated request count now uses the same configured maximum batch size as the gateway. The estimate does not measure varying context sizes, retry amplification, cache hits or project capacity.

## Measured checks

A temporary local SQLite file processed 200 sequential reservation and outcome pairs in 6.7653 seconds. One hundred read-only quota snapshots took 0.2029 seconds. This includes Python, connection setup and local disk transactions. It is a single-process sample. It does not measure cloud latency, concurrent throughput or 90-day performance.

The no-network SDK fixture dispatches one response, resolves a repeat from cache, then rejects a separate failing transport without exposing exception content. The checkpoint integration test reopens a coherent local checkpoint and rejects it after an extra frame is appended. The 17 focused Python tests exclude the previously stalled HTTP review smoke and the JEV local socket case. The 35 frontend tests and production build passed. No live provider preflight, full London run or activity-to-epidemic benchmark was performed. For population-only timings see [the benchmark report](POPULATION_SIMULATION_BENCHMARKS.md).

## Files and verification

- Provider and estimates: ai/config.py, ai/gemini_decision.py, ai/project_quota.py, service/estimator.py and service/llm_preflight.py under src/episwarm.
- Lifecycle and API: service/live.py, service/runner.py and api/v2/live.py under src/episwarm.
- UI: web/src/api/client.ts, web/src/api/types.ts and the Settings and SimulateStage pages.
- Regressions: tests/test_execution_review.py and tests/test_pause_resume_history.py.

From the existing project root:

```powershell
python -c "from pathlib import Path; import tempfile,pytest; from episwarm.service.jobs import JobManager; JobManager.DEFAULT_DB_PATH=Path(tempfile.mkdtemp())/'test-jobs.db'; raise SystemExit(pytest.main(['-q','-k','not api_v2_runs_review_post_contract and not jev_policy','tests/test_execution_review.py','tests/test_pause_resume_history.py','tests/test_r6e_telemetry_honesty.py','tests/test_llm_no_silent_fallback.py']))"
npm.cmd --prefix web test
npm.cmd --prefix web run build
```

The next lifecycle task is to put the checkpoint pointer and frame boundary in one durable day commit, then test kill-and-reopen at each persistence step against an isolated job database and a provider fixture. A separate live provider check requires a verified project budget and explicit authorization. No change was staged, committed or pushed.

## Atomic day commits and explicit restart

The sections above describe the prior implementation and design decision. Snapshot-backed live runs now create a per-run committed_days.sqlite journal before the job row can become visible. Existing JSONL and pickle runs stay on their legacy read path. The journal starts at day -1.

Each successful day atomically writes a frame, serialized checkpoint including RNG state, decision audit bytes, artifact SHA-256 values, predecessor, state version, writer generation, and timestamp. The same SQLite transaction advances the committed-day pointer. Run identity and execution digest are fixed in the journal header. Exact artifact replays are idempotent. A conflicting replay, skipped predecessor, wrong manifest, or stale generation is rejected. The transaction uses synchronous FULL. This is a per-run transaction, with jobs.db retained as the job catalogue and final-result store. Job progress is projected from the committed-day pointer even when its separate progress callback never arrived. Completion is reported after result packaging succeeds.

Each journal-backed runner processes one day at a time. Decision audit logs remain in a private temporary directory until the engine returns a valid checkpoint for that day. Published reads use the journal. The Agents and equity readers rebuild the population from the verified frozen inputs and use the committed checkpoint. Opening a WebSocket can read existing state and frames. It does not start a worker. An interrupted job with a journal can be resumed explicitly from Simulation. A new owner generation fences previous commits. Legacy jobs without a journal have no new resume path. Live intervention injection on a journal-backed run returns a conflict until changes can be captured in a durable, versioned run input.

| Failure boundary | Recovery |
|---|---|
| No day artifacts | Resume from the committed pointer, including day -1 for a new run. |
| During staged decisions or computation | Temporary outputs are invisible. Retry from the previous committed checkpoint. |
| Before inserting the day, after inserting it, or after updating the pointer but before COMMIT | SQLite rolls back the transaction. The previous frame and checkpoint remain authoritative. |
| After COMMIT and before acknowledgement or jobs.db progress write | Read the newly committed day. Exact replay is a no-op and resume advances to its successor. |
| A newer worker claims the run | Old generations cannot insert days or replay commits. The fence does not cancel calls already in flight. |
| Corrupt checkpoint, decision audit bytes or frame | Integrity checks reject the artifact on recovery or read. The system does not truncate or replace valid history. |

### Provider accounting

Advisor tool calls, the legacy Gemini REST policy, the Decision adapter and preflight dispatch now use the shared reservation boundary for configured provider calls. The remaining raw transport invocations sit behind that boundary, except the Decision adapter's explicitly loopback-only fixture path. REST requests use the API key header. The gateway records transport returns or failures and reconciles reported tokens where available. Cached Decision results are validated and flushed before atomic replacement. The journal binds day-level decision audit bytes, not a complete requirement-by-requirement plan. A loss between provider receipt and durable validated-result persistence can still cause repeat work. No cross-process in-flight request deduplication, provider-side retry audit, fair queue or cancellation of dispatched calls was added.

Two independently started processes shared a temporary quota database and both attempted reservations. With a budget of 20 tokens and 10 tokens per request, exactly two dispatches were admitted. Reservations from exited workers continued to count until the minute window expired. Fixture SDK and REST paths shared reservations and reconciled to 135 tokens.

### Verification

The Python suite includes real subprocess exits before day insertion, before pointer update, before COMMIT and after COMMIT. A separate worker exits after a complete day commits and before its jobs.db progress callback, then a fresh JobManager resumes it and verifies unique days and final result publication. Tests also cover fencing, conflicting replays, wrong manifest and checksum corruption. These checks use temporary storage and a small local fixture, with no real provider calls. There is no crash-at-OS-power-loss benchmark, large London run, or live Gemini integration claim.

Changed backend files for this milestone are service/day_journal.py, service/committed_run.py, service/live.py, service/runner.py, service/jobs.py, api/v2/live.py, api/v2/agents.py, api/v2/insights.py, ai/gemini_transport.py, ai/gemini_decision.py, advisor/agent.py, advisor/llm_client.py, and behavior/policy_gemini.py. Frontend changes are web/src/api/types.ts and the Settings and SimulateStage pages. Tests are tests/test_day_journal.py and tests/test_pause_resume_history.py.

The next milestone is a durable decision-intent journal keyed by execution digest, day and request fingerprint, with explicit attempt and validated-result references in each commit. Test process death after a transport returns and immediately before and after the validated-result write. Durable worker leases, terminal job/result atomicity across stores, retention limits for daily checkpoints, and an upgrade path for legacy runs remain open.

Verification for this milestone passed 27 focused Python tests, 35 frontend tests and the production TypeScript/Vite build. The focused suite excludes the existing HTTP TestClient smoke and JEV local-socket test. The isolated journal suite was also run directly. A fresh subprocess read a validated Decision cache entry without submitting a second request.

Reproduce from the project root:

```powershell
python -c "from pathlib import Path; import tempfile,pytest; from episwarm.service.jobs import JobManager; JobManager.DEFAULT_DB_PATH=Path(tempfile.mkdtemp())/'test-jobs.db'; raise SystemExit(pytest.main(['-q','-k','not api_v2_runs_review_post_contract and not jev_policy','tests/test_day_journal.py','tests/test_execution_review.py','tests/test_pause_resume_history.py','tests/test_r6e_telemetry_honesty.py','tests/test_llm_no_silent_fallback.py']))"
npm.cmd --prefix web test
npm.cmd --prefix web run build
```
