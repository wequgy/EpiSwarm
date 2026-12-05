# Phase 5 Frozen Wave 1 Calibration & Validation Protocol

**Protocol Status:** FROZEN PRIOR TO FITTING  
**Target Region:** `regions/reference_london` (33 ONS London boroughs, 9,002,488 population)  
**Disease Prior:** `diseases/sars_cov_2_ancestral.yaml` (clinical durations, severity, and overdispersion frozen at literature priors)  
**Calibration Window:** `2020-03-01` to `2020-05-31` (92 days)

---

## 1. Observed Datasets & Limitations
- **Daily Deaths (`observed_cases.csv`, column `deaths`):** 92/92 non-null, London-wide vital statistics, total `8,330`, peak `327`. Primary likelihood target.
- **Daily Reported Positives (`observed_cases.csv`, column `positives`):** 92/92 non-null, total `32,224`, peak `1,063`. Descriptive only during Wave 1 due to severe Pillar 1 testing under-ascertainment.
- **Hospital Admissions & Occupied Beds (`hospitalized`, `occupied_beds`):** **0/92 non-null** during Wave 1 (`2020-03-01`–`2020-05-31`). Explicitly excluded from Wave 1 likelihood fitting; never imputed with zeros.
- **Borough Positive Tests (`positives_by_borough.csv`):** 32 areas (`cases_hackney_city` merges `E09000001`+`E09000012`). Used for spatial arrival rank-order evaluation only (not clinical validation).
- **Healthcare Bed Capacity:** **MISSING** for London (`capacity_status: unavailable`). Overflow calibration is explicitly excluded.

## 2. Primary Epidemiological Calibration Specification
- **Behavioural Assumption (Separated):** Primary calibration uses **`behavior_mode: none`** (`enable_behavior=False`) with historical OxCGRT interventions (`policy_timeline.csv`) explicitly applied (`Day 15: workplace_reduction 0.33`, `Day 22: school_closure 1.0 + movement_curfew 0.67`).
- **Eligible Parameters & Bounds:**
  - $R_0 \in [2.0, 3.8]$ (initial guess `2.80`)
  - $I_0 \in [20, 1500]$ simulated seeds on Day 0 (initial guess `250`)
- **Fixed Parameters:** `sars_cov_2_ancestral.yaml` clinical transitions, `overdispersion_k = 0.16`, `ObservationConfig` (`registration_delay` + `reporting_completeness`), and `contacts.csv` (`ASSUMED` `0.35/0.25/0.25/0.15` layer split).
- **Objective Function:** Normalized MSE on `reported_deaths * sampling_ratio` vs `observed_cases.csv` `deaths` (`3.0 * loss_dth`).
- **Replicates & Seeds:** `50,000` agents, `3` replicates per evaluation (`max_iter = 20`), followed by `15` replicates at best-fit parameters (`random_seed = 42 + rep * 777`). A separate `behavior_mode: rule` sensitivity check is run without claiming behavioural validation.

## 3. Acceptance Thresholds & Holdout Integrity
- **In-Sample Wave 1 Fit Thresholds (Descriptive Only):** Peak death timing error $\le 5$ days; peak death ratio $\in [0.75, 1.25]$; cumulative death error $\le 20\%$; spatial arrival Spearman $\rho \ge 0.60$.
- **Independent Validation Status:** `London_Wave2` (`COMPROMISED`) and `London_Wave3` (`FAIL`, 3 prior evals) are preserved untouched in `HELD_OUT_LOG.jsonl`. Because no fresh untouched external holdout dataset exists in the repository, independent validation is explicitly **`BLOCKED`**, and overall validation status remains **`UNCALIBRATED` / `UNVALIDATED`**.
