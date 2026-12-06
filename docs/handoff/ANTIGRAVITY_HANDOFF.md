# EpiSwarm development handoff

The authority population workflow now imports and validates an area CSV and optional aggregate age or age-by-sex CSV together. Case File can inspect supported demographics by synthetic resident ID. Results are bound to the content-addressed register version. The existing launch gate remains in effect for incomplete authority registers. See the [London inventory](../design/LONDON_DATA_INVENTORY.md) and [reconstruction methodology](../design/POPULATION_RECONSTRUCTION_METHODOLOGY.md).

The local ONS 2020 workbook reconciled to 9,002,488 residents, 33 areas, 132 area-age cells and 264 area-age-sex cells. The full-size demographic allocation matched every control and had a 26,325-byte serialized JSON representation in the audit. Checks at 50,000 and 1,000,000 IDs covered every positive cell. An in-memory Nomis Census 2021 archive inspection separately identified 8,799,728 usual residents in the same 33 codes. Neither download nor later reference date entered the active population register.

Verification included 29 focused Python tests, 35 frontend tests, the TypeScript and Vite production build, and HTTP smoke checks for upload, sampling and resident lookup. Two Python cases outside the selected focus were deselected. No epidemic run or live Gemini call was performed. Scientific status remains `UNCALIBRATED` and independent validation `BLOCKED`.

Open demographic work includes reviewing published household and communal-establishment controls, validating population universes and geography, and determining whether the evidence can support a separately versioned Census 2021 aggregate register. No historical evidence or Git index changes were needed for this milestone.

---

## Carried-Forward Codex Work Ledger & Forensic Audit Summary (2026-12-06)

Following the forensic audit of `job_1045f0174eb1` (see [Forensic Report](../forensics/JOB_1045F0174EB1_FORENSIC_REPORT.md), [Gemini Audit](../forensics/JOB_1045F0174EB1_GEMINI_AUDIT.md), and [Aggregation & Parameters](../forensics/AGENT_AGGREGATION_AND_PARAMETERS.md)), the remaining work across `repair/r4` is prioritized below:

### Completed in Codex Handover (Verified in Code)
- **Authority Aggregate Register & Demographic Controls**: `src/episwarm/service/population_register.py` (`normalize_register`, `add_demographic_controls`), Case File `/population-register` upload/sample/resident-lookup endpoints.
- **Immutable Execution Manifests**: `src/episwarm/service/run_inputs.py` (`prepare_inputs`, `read_inputs`) writing content-addressed `runs/_inputs/<execution_sha256>/manifest.json`.
- **Atomic Day Journal (`RunDayJournal`)**: `src/episwarm/service/day_journal.py` (`committed_days.sqlite`) for snapshot-backed runs, atomic per-day frame + checkpoint + decision audit SHA-256 commits.
- **Shared Gemini Quota Ledger**: `src/episwarm/ai/project_quota.py` (`decision_quota.sqlite`), `src/episwarm/ai/gemini_decision.py` (`AdaptiveRateLimiter`, `use_cache=True` bypassing quota), and `src/episwarm/ai/gemini_transport.py`.

### Completed in Antigravity Handover & Verification (2026-12-06)
- **Priority 1 — Provenance Preservation (`simulation.py` / `jobs.py`)**: `SimulationService.package_results` now accepts and preserves `region_loaded`, `pack_status`, and `synthetic` from `RunRunner`, and populates `RunSummary.region_id` from `req.region_id` instead of `"region"` on snapshot-backed case runs (`tests/test_package_results_provenance.py`).
- **Priority 3 — Decision Cache Hygiene (`gemini_decision.py` / `runs/decision_cache/`)**: `GeminiDecisionClient._evaluate_batch` and `_save_cache` now reject `DecisionSource.TEST_FAKE` on both load and write, and `787` `TEST_FAKE`-only files were pruned from `runs/decision_cache/` (`1,677` cache files preserved).

### Remaining Open Roadmap (Requires Explicit Policy / External Data / Live Quota)
1. **Day-0 Behavioral & Dwell-Time Ordering (`session.py` / `sim.py`)**:
   - `Step D` (dwell decrement) executes before `Step E` (infection) on Day 0, causing `I_symp` seeds drawing `dwell <= 1.0` to transition to `R` before transmitting.
   - `calibrate_beta_expectation` vs behavioral suppression gap (`seeds_exempt_from_behavior=False` + Day-0 `masking`/`isolating`/`work_scale`/`comm_scale` driving $R_{\text{eff}}(0) < 1$ despite $R_0 = 2.5$). Left unmodified so epidemic dynamics are not altered without explicit scientific sign-off.
2. **Authority Population Household & Communal Controls**:
   - Review published ONS/Nomis Census 2021 household and communal-establishment controls and determine whether a separately versioned 2021 aggregate register is supported.
3. **Decision-Intent Journaling & Cross-Process Request Deduplication**:
   - Complete per-request token/latency journaling for live Gemini calls and cross-process in-flight deduplication as noted in `docs/design/INTEGRATED_RUN_LIFECYCLE.md`.
4. **Scientific Calibration & Independent Validation**:
   - Remains `UNCALIBRATED` and `BLOCKED` pending sourced London hospital/ICU capacity denominators and held-out epidemiological calibration.
