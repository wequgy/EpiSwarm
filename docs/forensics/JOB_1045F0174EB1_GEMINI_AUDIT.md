# Gemini Behavioral Decision Audit: `job_1045f0174eb1`

**Audit Date**: 2026-12-06  
**SDK Version Observed**: `google-genai == 3.3.0`  
**Configured Decision Model**: `gemini-decision-1` (`LLMConfig.gemini_decision_model`)  
**Configured Advisor Model**: `gemini-2.5-flash` (`LLMConfig.gemini_model`)  

---

## 1. Decision Counts & Telemetry Reconciliation

Across the 90-day run of `job_1045f0174eb1`, `SimulationSession` evaluated behavioral decisions in **two tiers**:
1. **Individual ("Deep Agent") Pathway** (`llm_deep_agents = 500` sampled agents × `4` behavioral questions = `2,000` individual question evaluations per triggered day).
2. **Cohort Pathway** (remaining `49,500` agents × `4` questions = `198,000` agent-question outcomes per triggered day, grouped by `(area_idx, age_band, risk_band, active_measures_key)` and sampled multinomially from cohort-level `DecisionResult.probabilities`).

### Triggered Days
Behavior evaluation in `SimulationSession._step_one_day` (`src/episwarm/engine/session.py`) only triggers on **Day 0** or when an **area risk band changes** or **active interventions change**. In `job_1045f0174eb1`, behavior triggered on **3 days**:
- **Day 0** (initial state)
- **Day 12** (`school_closure` activated across all 5 areas)
- **Day 16** (`stay_at_home` activated across all 5 areas)

### Count Reconciliation
- **Persisted Decision Audit Logs**:
  - `runs/job_1045f0174eb1/decisions/day_0.jsonl`: `2,000` records (`636,408` bytes)
  - `runs/job_1045f0174eb1/decisions/day_12.jsonl`: `2,000` records (`639,143` bytes)
  - `runs/job_1045f0174eb1/decisions/day_16.jsonl`: `2,000` records (`639,004` bytes)
  - **Total logged deep-agent decisions**: `6,000` (`3 triggered days × 500 deep agents × 4 questions`).
  - **Seed overlap**: None of the `25` Day-0 seed agents (`seed_idx[:5] = [5888, 6607, 9799, 16189, 16824]`) were in `deep_agents`; all 25 seeds were governed by the `llm_cohort` pathway (`seed_rows_in_log = 0` on Days 0, 12, 16).
- **Checkpoint (`latest_checkpoint.pkl`) vs `jobs.db` (`results_summary`)**:
  - `decision_model` (deep-agent individual decisions): `6,000` in both checkpoint and `jobs.db`.
  - `llm_cohort` (cohort-sampled agent-question decisions): `595,552` in both checkpoint and `jobs.db` (`3 × 198,000 = 594,000` regular cohort + `1,552` newly symptomatic / state-triggered cohort updates).
  - `cache_hit`: `15,112` in `latest_checkpoint.pkl` vs `22,668` in `jobs.db` (`results_summary.decision_counts`, where `PackageResults` aggregated across `n_replicates = 3` or included replicate runs).
  - `student`: `0`, `rule`: `0`, `degraded`: `0`.

> **Important Telemetry Limitation**: In `runs/job_1045f0174eb1/decisions/day_{0,12,16}.jsonl`, **all 6,000 records** have `"source": "cache_llm"`, `"backend": "cache:gemini-decision-1"`, and `Frame 0` reports `"llm_latency_ms": 0.0`. Because `job_1045f0174eb1` resolved its deep-agent and cohort queries from the pre-populated disk cache (`runs/decision_cache/`), per-request raw Gemini `usageMetadata` and network latencies are not recorded inside `runs/job_1045f0174eb1/` itself.

---

## 2. Architecture of `GeminiDecisionClient` & Transport Accounting

### 2.1 Client & SDK Call Path (`src/episwarm/ai/gemini_decision.py`)
- **SDK**: `google.genai.Client(api_key=..., http_options={"api_version": "v1beta", ...})` (`google-genai 3.3.0`).
- **Endpoint Method**: `self._client.decisions.create(model=self.model, input=input_context, questions=api_questions)` (`_call_live_api`).
- **Batching**: `DEFAULT_GEMINI_BATCH_SIZE = 80` (`src/episwarm/ai/config.py:19`, configurable via `GEMINI_MAX_BATCH_SIZE`). Requests exceeding `max_batch_size` are split into chunks of up to 80 questions and executed via `ThreadPoolExecutor(max_workers=min(max_concurrency, len(chunks)))` (`max_concurrency = 2`).
- **Rate Limiter (`AdaptiveRateLimiter`)**:
  - Live endpoint: `max_concurrent = 2`, `min_interval_sec = 0.25`, `tpm_limit = 40000`.
  - Local loopback (`127.0.0.1`): `min_interval_sec = 0.0`, `tpm_limit = 0`.
- **Quota Ledger (`runs/decision_quota.sqlite` via `ProjectQuota`)**:
  - Across `runs/decision_quota.sqlite`, `316` historical reservations were recorded totaling `3,125,617` tokens across timestamps `1796529276.02`–`1796554993.96`.
  - Cache hits (`use_cache=True`) bypass `ProjectQuota` reservations and consume `0` live API quota.
  - Other Gemini surfaces (`advisor/agent.py`, `advisor/llm_client.py`, `behavior/policy_gemini.py`, `service/llm_preflight.py`) route through `gemini_transport.py` / `ProjectQuota` reservations.

### 2.2 Cache Keying & Disk Cache (`runs/decision_cache/`)
- **Hash Function (`GeminiDecisionClient._hash_request`, lines 187–192)**:
  ```python
  payload = json.dumps(
      {
          "model": self.model,
          "endpoint": self.base_url or "google",
          "prompt_version": "v3",
          "source": "llm",
          "input": input_text,
          "questions": questions,
      },
      sort_keys=True,
  )
  sha256_hex = hashlib.sha256(payload.encode("utf-8")).hexdigest()
  ```
- **Disk Cache Contents**: `runs/decision_cache/` contains `2,438` JSON files (`104,648` cached question entries total):
  - `102,963` entries tagged `"source": "llm_individual"`, `"provenance": "gemini-decision-1"`, `"fallback": false`.
  - `1,685` entries tagged `"source": "TEST_FAKE"` (residual test fixture entries written to the default cache directory during earlier test runs).

---

## 3. Exact Redacted Input & Output Schemas

### 3.1 Input Context & Question Payload (Sent to `client.decisions.create`)
Each `make_decisions(input_context, questions)` call passes:
- `input_context`: Structured demographic/epidemic context string (agent or cohort profile: area, age band, risk band, active interventions, epidemic state, rumor/trust/fatigue context).
- `questions`: Dictionary mapping question keys (`ag_<id>_<question_id>_<hash>` for deep agents, or cohort question keys) to closed-set choice schemas:
  - `workplace_attendance`: options `["usual", "reduced", "avoid"]`
  - `market_visits`: options `["usual", "essential_only", "avoid"]`
  - `wear_mask`: options `["yes", "no"]`
  - `isolate_symptomatic`: options `["yes", "no"]`

### 3.2 Redacted Cached Decision Entry (`runs/decision_cache/*.json`)
```json
{
  "ag_28475_workplace_attendance_ed6975dd868796a5": {
    "decision_type": "choice",
    "chosen_value": "reduced",
    "confidence": 0.703036490318772,
    "probabilities": {
      "usual": 0.16398105414650482,
      "avoid": 0.13298245553472302,
      "reduced": 0.703036490318772
    },
    "provenance": "gemini-decision-1",
    "source": "llm_individual",
    "fallback": false
  }
}
```

### 3.3 Day-0 Decision Distribution in `decisions/day_0.jsonl`
- `2,000` deep-agent records (`500` agents × `4` questions), all `"source": "cache_llm"`, `"backend": "cache:gemini-decision-1"`.
- For `isolate_symptomatic`: `359` `"yes"` (`71.8%`) / `141` `"no"` (`28.2%`).
- Note: `day_0.jsonl` records `models: {None: 2000}` because cached entries store `"provenance": "gemini-decision-1"` rather than a separate `"model"` field.
