# Forensic Audit Report: Simulation Job `job_1045f0174eb1`

**Scientific Calibration Status**: `UNCALIBRATED`  
**Independent Validation Status**: `BLOCKED`  
**Audit Date**: 2026-12-06  
**Repository / Branch**: `EpiSwarm` (`repair/r4`, HEAD `8ae750e`)  

---

## 1. Executive Summary

Simulation job `job_1045f0174eb1` completed all 90 simulated days (`day 0` through `day 89`) in 321.9 seconds (`2026-12-06T10:49:51.175672+00:00` to `2026-12-06T10:55:13.088200+00:00`) with `status = "COMPLETED"`, `allow_degrade = false`, and zero degraded decisions.

Despite `effective.disease` specifying SARS-CoV-2 ancestral parameters with target $R_0 = 2.5$ (`calibrated_beta = 0.26119747462454707`, `empirical_r0 = 2.3635`), the epidemic went **completely extinct by Day 22**, producing only **8 secondary infections** across 50,000 synthetic agents (**33 total cumulative infections** including the 25 Day-0 seeds; attack rate `0.00066` in the primary run, `0.000993` 3-replicate mean).

**Root Cause (Verified via Persisted Artifacts + Deterministic Ablations):**
The early extinction is **not** a pathogen calibration failure in isolation, nor is it caused by API degradation. It is the combined result of four interacting code and configuration mechanisms:

1. **Immediate Day-0 Behavioral Suppression of Seeds (`seeds_exempt_from_behavior = false`):**
   - `effective.scenario.seeding` injected `n_seed = 25` `I_symp` agents with `seeds_exempt_from_behavior: false`.
   - In `SimulationSession._step_one_day` (`src/episwarm/engine/session.py`), **Step B (Behavioral Decisions)** executes *before* **Step E (Infection)**. On Day 0, all 25 symptomatic seeds were evaluated through the cohort behavioral pathway (`llm_cohort` / `cache_llm`), immediately adopting protective behaviors before transmitting:
     - `12 / 25` (48.0%) adopted masks (`mask_outward_efficacy = 0.5`, halving outward infectious load).
     - Mean `agent_work_scale` dropped to `0.42` and mean `agent_community_scale` dropped to `0.44` on Day 0.
     - `25 / 25` (100%) had `ever_isolates = True` by checkpoint, and `day_0.jsonl` recorded `71.8%` (`359 / 500`) symptomatic isolation probability in the `decision_model` log.
   - Simultaneously, all 49,975 susceptibles received `compliance_acquisition_reduction = 0.3 * compliance` (~`0.21` mean reduction) on Day 0.
   - `calibrate_beta_expectation` (`src/episwarm/engine/sim.py`) solves $\beta$ against **baseline pure-epidemic contacts** (including only `compliance_acquisition_reduction`, *excluding* masking, isolation, `work_scale`, `community_scale`, and `overdispersion_k`). Thus, Day-0 behavioral scaling pushed $R_{\text{eff}}(0) < 1.0$ immediately at launch.
2. **Day-0 Dwell Countdown Before Day-0 Transmission:**
   - In `_step_one_day`, **Step D (Dwell Countdown & State Progression)** executes *before* **Step E (Infection)**.
   - The 25 `I_symp` seeds sampled their `I_symp -> H/R` dwell time from `Gamma(mean=4.5, sd=2.5)`. Any seed drawing `dwell <= 1.0` transitioned to `R` on Day 0 *before* Step E ran (`Day 0` closed with `I_symp = 24, R = 1`; `Day 1` closed with `I_symp = 16, R = 9`).
3. **High Individual Offspring Overdispersion (`overdispersion_k = 0.16`):**
   - Superspreading skews transmission into a tiny tail of `individual_k` multipliers. Once Day-0 behavioral suppression reduced mean secondary transmissions per seed below 1, stochastic extinction was rapid.
4. **Case-File-Overridden Early Interventions (`school_closure` Day 12, `stay_at_home` Day 16):**
   - Although `scenario_id` is `"baseline"`, `effective.scenario.interventions` in the immutable execution manifest (`c1773dca158d7c08b1aff4a35b32da4e4f96aca62252ef89667f91451c3a5cf9`) injected `school_closure` (Day 12–90, stringency `0.9`) and `stay_at_home` (Day 16–90, stringency `0.85`). By Day 12 only `2` active infectious agents remained, and by Day 16 only `3` remained.

---

## 2. Job Metadata, Immutable Inputs & Provenance Discrepancy

### 2.1 Persisted Job Record (`logs/jobs.db` & `runs/job_1045f0174eb1/`)

| Field | Value | Source |
|---|---|---|
| `job_id` | `job_1045f0174eb1` | `JobManager.get_job` |
| `status` | `COMPLETED` | `logs/jobs.db` |
| `created_at` | `2026-12-06T10:49:51.175672+00:00` | `logs/jobs.db` |
| `completed_at` | `2026-12-06T10:55:13.088200+00:00` | `logs/jobs.db` |
| `current_day` / `total_days` | `90` / `90` (`frames_index.json`: `count=90, last_day=89`) | `logs/jobs.db`, `frames_index.json` |
| `case_id` | `case_london_wave1` | `logs/jobs.db` |
| `region_id` / `disease_id` / `scenario_id` / `behavior_id` | `reference_london` / `sars_cov_2_ancestral` / `baseline` / `default` | `logs/jobs.db` |
| `scale_agents` / `n_replicates` / `random_seed` | `50000` / `3` / `42` | `logs/jobs.db` |
| `behavior_mode` / `allow_degrade` / `enable_rumor` | `decision_model` / `false` / `true` | `logs/jobs.db` |
| `llm_deep_agents` | `500` | `logs/jobs.db` |
| `execution_sha256` | `c1773dca158d7c08b1aff4a35b32da4e4f96aca62252ef89667f91451c3a5cf9` | `logs/jobs.db` |
| `snapshot_sha256` | `66f44b93291c73952b4241afb6b673bbe6ff22293568a061e477392715c1b73a` | `logs/jobs.db` |

### 2.2 Frozen Input Geography (`runs/_inputs/c1773dca.../region/areas.csv`)
Although `region_id` is `"reference_london"`, the case-compiled input snapshot contains **only 5 inner-London boroughs** totaling **1,470,000** residents (not the 33-borough 9,002,488 ONS reference pack):
- `camden`: `270,000`
- `westminster`: `260,000`
- `lambeth`: `320,000`
- `southwark`: `310,000`
- `tower_hamlets`: `310,000`
- **Sampling ratio**: `1,470,000 / 50,000 = 29.4` source residents per synthetic agent.

### 2.3 Provenance Reporting Contradiction (`jobs.db` vs `frames.jsonl`)
- **`frames.jsonl` (Frame 0)** accurately records:
  - `region_loaded = "case:case_london_wave1"`, `pack_status = "user_supplied"`, `synthetic = true`.
- **`jobs.db` (`results_summary_json`)** contradicts Frame 0 with:
  - `region_loaded = "region"`, `pack_status = "sourced"`, `synthetic = false`.
- **Code cause**: `SimulationService.package_results` (`src/episwarm/service/simulation.py:240-269`) sets `region_loaded = region_dir.name` (which is `"region"` for `runs/_inputs/<sha256>/region`) and calls `get_region_status(region_dir)` instead of preserving the runner's `region_loaded`, `pack_status`, and `synthetic` flags.

---

## 3. Reconstructed Day-by-Day Epidemic Trajectory (Days 0–35 & Terminal State)

Data below is extracted verbatim from `runs/job_1045f0174eb1/frames.jsonl` (90 frames, Days 0–89):

| Day | `S` | `E` | `I_symp` | `I_asymp` | `H` | `ICU` | `R` | `D` | Active Inf | New Inf (`E`) | Cum Secondary Inf |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 49,972 | 3 | 24 | 0 | 0 | 0 | 1 | 0 | 24 | 3 | 3 |
| 1 | 49,971 | 4 | 16 | 0 | 0 | 0 | 9 | 0 | 16 | 1 | 4 |
| 2 | 49,970 | 5 | 14 | 0 | 0 | 0 | 11 | 0 | 14 | 1 | 5 |
| 3 | 49,969 | 6 | 10 | 0 | 0 | 0 | 15 | 0 | 10 | 1 | 6 |
| 4 | 49,969 | 6 | 9 | 0 | 0 | 0 | 16 | 0 | 9 | 0 | 6 |
| 5 | 49,969 | 5 | 9 | 0 | 0 | 0 | 17 | 0 | 9 | 0 | 6 |
| 6 | 49,969 | 1 | 7 | 2 | 0 | 0 | 21 | 0 | 9 | 0 | 6 |
| 7 | 49,969 | 1 | 6 | 2 | 0 | 0 | 22 | 0 | 8 | 0 | 6 |
| 8 | 49,968 | 2 | 6 | 2 | 0 | 0 | 22 | 0 | 8 | 1 | 7 |
| 9 | 49,967 | 3 | 5 | 1 | 0 | 0 | 24 | 0 | 6 | 1 | 8 |
| 10 | 49,967 | 2 | 3 | 1 | 1 | 0 | 26 | 0 | 5 | 0 | 8 |
| 11 | 49,967 | 2 | 1 | 0 | 1 | 0 | 29 | 0 | 2 | 0 | 8 |
| 12 | 49,967 | 2 | 1 | 0 | 1 | 0 | 29 | 0 | 2 | 0 | 8 |
| 15 | 49,967 | 0 | 2 | 0 | 1 | 0 | 30 | 0 | 3 | 0 | 8 |
| 18 | 49,967 | 0 | 1 | 0 | 1 | 0 | 31 | 0 | 2 | 0 | 8 |
| 19 | 49,967 | 0 | 1 | 0 | 0 | 0 | 32 | 0 | 1 | 0 | 8 |
| 21 | 49,967 | 0 | 1 | 0 | 0 | 0 | 32 | 0 | 1 | 0 | 8 |
| 22–89 | 49,967 | 0 | 0 | 0 | 0 | 0 | 33 | 0 | 0 | 0 | 8 |

- **Area infection totals** (`latest_checkpoint.pkl` `daily_area_infections.sum(axis=0)`): `[3, 2, 1, 1, 1]` across the 5 areas (total `8` secondary infections).
- **Zero-case persistence**: From Day 22 through Day 89, `S = 49,967`, `R = 33`, `D = 0`, `active_infectious_agents = 0`.

---

## 4. Counterfactual Ablation Proof (Deterministic, Zero LLM Calls)

Using the exact frozen inputs from `runs/_inputs/c1773dca158d7c08b1aff4a35b32da4e4f96aca62252ef89667f91451c3a5cf9/` (`scale_agents = 50,000`, `random_seed = 42`, `n_seed = 25`), five deterministic ablations were executed via `run_simulation`:

| Ablation Configuration | `calibrated_beta` | `empirical_r0` | Total Infections | Attack Rate | Peak Day (Active Inf) | Day-30 Active | Total Deaths |
|---|---:|---:|---:|---:|---:|---:|---:|
| `pure_epidemic_k0.16_no_iv` (no behavior, no interventions) | `0.2612` | `2.36` | `37,283` | `74.57%` | Day `71` (`5,513`) | `182` | `403` |
| `pure_epidemic_k0.16_with_iv` (no behavior, Day 12/16 IVs) | `0.2612` | `2.36` | `8,709` | `17.42%` | Day `87` (`944`) | `98` | `59` |
| `pure_epidemic_k100_no_iv` (no behavior, no IV, low dispersion) | `0.2612` | `2.36` | `42,207` | `84.41%` | Day `57` (`6,925`) | `611` | `591` |
| `rule_beh_exempt_true` (`rule` behavior, `seeds_exempt=True`, IVs) | `0.2612` | `2.36` | `118` | `0.24%` | Day `12` (`29`) | `4` | `1` |
| `rule_beh_exempt_false` (`rule` behavior, `seeds_exempt=False`, IVs) | `0.2612` | `2.36` | `43` | `0.09%` | Day `0` (`24`) | `0` | `1` |

### Interpretation
1. The pathogen physics and $\beta = 0.2612$ calibration produce a full epidemic (`74.57%` attack rate without interventions, `17.42%` even with Day 12 `school_closure` 0.9 and Day 16 `stay_at_home` 0.85) when behavioral self-suppression is disabled.
2. Enabling behavioral compliance collapses the outbreak to `43` total infections (`rule_beh_exempt_false`) and `33` in `job_1045f0174eb1` (`decision_model`), driving `Day 30 active = 0`.
3. Even when seeds are exempted (`rule_beh_exempt_true`), Day-0/1 susceptible `compliance_acquisition_reduction` plus immediate behavioral response of secondary cases still suppresses the outbreak to `118` infections (`0.24%` attack rate).
