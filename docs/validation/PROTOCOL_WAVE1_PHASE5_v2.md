# Phase 5 Calibration Protocol Amendment v2: Contact-Baseline & Structural Diagnostics (Greater London Wave 1)

**Status:** `DRAFT PROTOCOL AMENDMENT — OVERALL VALIDATION STATUS REMAINS UNCALIBRATED`  
**Parent Protocol (Immutable):** [`PROTOCOL_WAVE1_PHASE5.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5.md) (`SHA-256: a6f26dccfa1747e785120ee2d39980aa0232aa215e02e9cc813792e6c842a539`)  
**Scope:** Protocol amendment and exploratory diagnostic design only. **No Wave 1 recalibration has been executed under v2.**

> [!CAUTION]
> **Immutability & Honest Reporting Guarantee:**  
> `PROTOCOL_WAVE1_PHASE5.md`, `VALIDATION_CARD.json`, `VALIDATION_REPORT.md`, `HELD_OUT_LOG.jsonl`, and `regions/reference_london/contacts.csv` remain completely untouched. Wave 1 remains **`UNCALIBRATED`** (`0/4` pre-registered targets passed; independent validation **`BLOCKED`**).

---

## 1. Amendment Rationale (Why v1 Failed)

Under v1 (`PROTOCOL_WAVE1_PHASE5.md`), Wave 1 calibration failed all four pre-registered acceptance targets (`0/4` passed: optimizer not converged, peak timing error `50` days, peak ratio `0.514`, cumulative deaths error `55.33%`, spatial arrival Spearman `rho = 0.0854`, `p = 0.648`).

Post-failure audit identified three structural confounds in the v1 model setup:
1. **Lockdown-era contact baseline (double-suppression confound):** `regions/reference_london/contacts.csv` (`SHA-256: 7651fbfb646098bb946cec01d8d045a73fd80bc3281e4a92adb0362a9f79008e`) contains **CoMix Period 1** contacts collected during the **March 2020 UK lockdown** (`mean ~1.06` contacts/day, `layer=all`). Applying OxCGRT lockdown interventions (`school_closure = 1.00`, `movement_curfew = 0.67`, `workplace_reduction = 0.33`) on top of an already-suppressed contact matrix created structural double-suppression and ungrounded layer attribution.
2. **March 1 (`Day 0`) seeding deficit & near-unit post-lockdown `Rt`:** Seeding `24` symptomatic individuals on `2020-03-01` under-represents pre-existing late-February transmission in London, while OxCGRT policy stringency alone yields post-lockdown `Rt ≈ 1.00–1.03` rather than `Rt < 0.8`.
3. **Uniform spatial seeding (`ASSUMED`):** Uniform seeding across all 33 London boroughs washed out commuting-driven spatial spread, whereas historical `positives_by_borough.csv` shows strong correlation between commuting inflow and arrival day (`rho = -0.6173`, `p = 0.0002`).

---

## 2. Contact-Baseline Amendment: Mossong et al. (2008) POLYMOD Great Britain

To replace the CoMix Period 1 lockdown baseline in v2 diagnostics and future recalibration, a pre-pandemic setting-specific contact baseline was extracted from **Mossong et al. (2008) POLYMOD Great Britain** (Zenodo `3874557`, contact diaries collected `2005–2006`).

### 2.1 Source Artifacts & Checksums

| File | Role | SHA-256 |
| :--- | :--- | :--- |
| `evidence/raw/polymod/2008_Mossong_POLYMOD_hh_common.csv` | POLYMOD household table | `d3799cb076826a95e00a508169df59a9c448970536e87c3d4af1d818cdf56759` |
| `evidence/raw/polymod/2008_Mossong_POLYMOD_participant_common.csv` | POLYMOD participant diaries | `cccca443c96bd0f2d5768a5b4ab489d85265a4cb9e9cbc51f32b38d45dc6ae1a` |
| `evidence/raw/polymod/2008_Mossong_POLYMOD_contact_common.csv` | POLYMOD contact records | `79a3f0db3fd5dca1c698a26260fb263e061711e82d99a3d26dd999191b0445a6` |
| `evidence/raw/polymod/polymod_gb_contacts_by_layer.csv` | Extracted 4-band x 4-layer matrix | `a7a9040a5ba2114c6b945cf82ab8a89268d952d26479651317a610e2e5d3b341` |

### 2.2 Sampling, Age Bands, Setting Mapping & No-Double-Counting Verification

- **Great Britain sample size:** `1,012` GB participants (`0-4: 95`, `5-17: 269`, `18-64: 591`, `65+: 57`) and `11,876` recorded contacts (`2005–2006`).
- **Age-group aggregation:** Participant (`part_age`) and contact ages aggregated into EpiSwarm's four age bands: `0-4`, `5-17`, `18-64`, `65+`.
- **Source setting columns:** `cnt_home`, `cnt_school`, `cnt_work`, `cnt_transport`, `cnt_leisure`, `cnt_otherplace`.
- **Layer mapping & derived transformation:**
  - `home` (`cnt_home`), `school` (`cnt_school`), `work` (`cnt_work`): **direct** source mapping.
  - `community`: **derived mapping** defined as `~cnt_home & ~cnt_school & ~cnt_work` (capturing `cnt_transport`, `cnt_leisure`, `cnt_otherplace`, and unflagged non-home/school/work contacts). `cnt_otherplace` alone is **not** equated with EpiSwarm's `community` layer.
- **No-double-counting verification:** In the raw POLYMOD GB contact table, `134` of `11,876` contacts have `>1` of `{cnt_home, cnt_school, cnt_work}` flagged simultaneously (raw independent flag sums: `Home=4,005`, `School=2,454`, `Work=1,850`, `Derived Community=3,705`, sum `= 12,014 > 11,876`). In `polymod_gb_contacts_by_layer.csv`, each contact was assigned to a **single mutually exclusive layer** (no double counting), so extracted row totals match raw all-contact participant means (`0-4: 8.874` vs `8.874`; `5-17: 15.249` vs `15.249`; `18-64: 10.922` vs `10.924`; `65+: 8.279` vs `8.333`, with the `0.002` and `0.054` differences reflecting contacts missing `cnt_age_exact` / `cnt_age_est`).

### 2.3 Reconciliation with All-Setting Contact Totals & Reciprocity Audit

| Age Band `i` | `home` | `school` | `work` | `community` (derived) | **Extracted Total** | **Raw GB All-Contact Mean** |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| `0-4` | `4.358` | `2.011` | `0.000` | `2.505` | **`8.874`** | `8.874` |
| `5-17` | `4.703` | `6.866` | `0.290` | `3.390` | **`15.249`** | `15.249` |
| `18-64` | `3.624` | `0.514` | `2.906` | `3.878` | **`10.922`** | `10.924` |
| `65+` | `3.227` | `0.175` | `0.298` | `4.579` | **`8.279`** | `8.333` |

**Population-Weighted Contact Reciprocity Check (Raw Matrix):**  
`polymod_gb_contacts_by_layer.csv` stores raw GB participant-weighted contact rates `C_{ij}` without post-hoc London population-weighted symmetrization. Evaluated against sourced ONS Mid-2020 Greater London age shares (`0-4: 0.066182`, `5-17: 0.161266`, `18-64: 0.650536`, `65+: 0.122017`; total `9,002,489.6`), off-diagonal contact flux `N_i C_{ij}` exhibits relative asymmetry `|N_i C_{ij} - N_j C_{ji}| / max(N_i C_{ij}, N_j C_{ji})` of `mean = 0.3289`, `max = 0.6245` combined (and `0.3803`/`0.7335` in `home`, `0.7219`/`1.0000` in `school`, `0.5729`/`1.0000` in `work`, `0.2392`/`0.5585` in `community`).

### 2.4 London Population-Weighted Reciprocity Correction (`DERIVED` Baseline)

To satisfy `N_i C'_{ij} = N_j C'_{ji}` for Greater London without overwriting the raw source-derived matrix, a separate derived dataset was generated via [`scripts/derive_polymod_london_reciprocal.py`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/scripts/derive_polymod_london_reciprocal.py):

- **Derived CSV (`status = "derived"`):** [`polymod_gb_contacts_by_layer_london_reciprocal.csv`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv) (`SHA-256: 9c12cffaf1b468ab35fd6d2cf28e9b5ae351f2c06b42f9f274b29d55b4268c1b`)
- **Provenance & Audit Metadata:** [`polymod_gb_contacts_by_layer_london_reciprocal_metadata.json`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal_metadata.json)
- **Method (Standard Arithmetic Flux Averaging):** `C'_{ij} = (N_i C_{ij} + N_j C_{ji}) / (2 N_i)`, applied independently to each setting `home`, `school`, `work`, `community` (guaranteeing exact linearity for the combined matrix and preserving total population-weighted contact volume and non-negativity).
- **Proposed Matrix for Future v2 Calibration:** **`polymod_gb_contacts_by_layer_london_reciprocal.csv` (`DERIVED`)** is proposed as the Greater London contact baseline for any future v2 calibration; the raw `polymod_gb_contacts_by_layer.csv` (`real`) remains preserved as the immutable GB survey extraction (used in Section 3 exploratory diagnostics).

| Setting | Before Row Sums (`0-4`, `5-17`, `18-64`, `65+`) | After Row Sums (`0-4`, `5-17`, `18-64`, `65+`) | After Max Abs Flux Residual | After Max Rel Flux Residual |
| :--- | :--- | :--- | ---: | ---: |
| `home` | `4.358, 4.703, 3.624, 3.227` | `4.224, 5.591, 3.525, 2.655` | `3.19e-09` | `1.82e-08` |
| `school` | `2.011, 6.866, 0.514, 0.175` | `1.736, 6.431, 0.662, 0.112` | `2.32e-09` | `2.58e-07` |
| `work` | `0.000, 0.290, 2.906, 0.298` | `0.231, 0.735, 2.723, 0.562` | `2.14e-09` | `9.27e-07` |
| `community` | `2.505, 3.390, 3.878, 4.579` | `2.031, 3.387, 4.103, 3.640` | `2.64e-09` | `6.17e-08` |
| **Combined (`all`)** | **`8.874, 15.249, 10.922, 8.279`** | **`8.222, 16.144, 11.012, 6.968`** | **`6.82e-09`** | **`2.93e-08`** |

- **Documented Structural Consequence:** In raw `work`, `18-64` participants reported `0.047` work contacts with `0-4` children (childcare/workplace-parent contacts) while `0-4` diaries recorded `0.000`; reciprocity enforcement allocates the symmetric counterpart `0.231` to `0-4 -> 18-64` in `work`. Similarly, `65+` total contacts decrease from `8.279` to `6.968` (`-15.8%`) because `65+` diaries reported `3.333` community contacts with `18-64` vs `0.276` reported by `18-64` with `65+`. Full entry-level relative changes are recorded in `entry_changes` in the metadata JSON.

---

## 3. Four-Arm Diagnostics: Ensemble & Per-Seed Uncertainty (Exploratory)

All 4 arms were run over `5` paired random seeds (`42, 819, 1596, 2373, 3150`, i.e. `42 + rep * 777`), `scale_agents = 50,000` (`sampling_ratio ≈ 180.04`), `r0 = 2.8434`, `horizon_days = 92` (`Day 0 = 2020-03-01` through `Day 91 = 2020-05-31`, 92nd day), `seeding = 24 I_symp` uniform, `behavior_mode = "none"`, `ObservationConfig` gamma mortality registration delay (`mean = 4.0`, `std = 2.5` days, `reporting_completeness = 0.98`, `DayOfWeekEffect`, `reporting_noise = "negbin"`, `phi = 15.0`).

> [!NOTE]
> **Exploratory vs. Robust Conclusions:** With `n = 5` replicates at `50,000` agents, per-seed variance in low-count lockdown arms (Arms B & C) is large. Findings below are **exploratory structural diagnostics**, not statistically powered validation estimates.

### 3.1 Original 5-Seed Ensemble-Mean Summary (`phase5_late_peak_diagnostics.png`)

| Diagnostic Arm | `calibrated_beta` | `empirical_r0` | Mean-Series Inf. Peak Day (Val) | Mean-Series Latent Death Peak Day | Mean-Series Obs. Death Peak Day | Mean-Series Det. Delayed Peak Day | Early `Rt` (d10–20) | Post-Lockdown `Rt` (d25–45) | Final `S` (%) | Cum. Obs. Deaths (d92) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Arm A:** CoMix P1 + NoInt | `1.61657` | `2.768` | `58` (`191,032.8`) | `79` | `81` | `82` | `1.801` | `1.631` | `18.32%` | `38,638.1` |
| **Arm B:** CoMix P1 + OxCGRT | `1.61657` | `2.768` | `72` (`17,356.8`) | `82` | `50` | `85` | `1.759` | `1.030` | `87.49%` | `6,012.3` |
| **Arm C:** POLYMOD GB + OxCGRT | `0.08846` | `2.812` | `19` (`14,007.9`) | `67` | `54` | `90` | `1.784` | `0.979` | `90.58%` | `5,040.3` |
| **Arm D:** POLYMOD GB + NoInt | `0.08846` | `2.812` | `60` (`222,793.6`) | `83` | `83` | `85` | `1.802` | `1.626` | `12.40%` | `51,998.2` |

### 3.2 Per-Seed Uncertainty & Day 92 (`2020-05-31`) Horizon Check (`mean ± SD [min, max]`)

| Arm | Inf. Peak Day | Latent Death Peak Day | Det. Delayed Peak Day | Noisy Obs. Death Peak Day | Day 92 Latent Deaths | Day 92 Obs. Deaths | Post-Lockdown `Rt` (d25–45) | Peaked Before Horizon End? |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Arm A** | `57.6 ± 6.43` `[48, 64]` | `80.4 ± 3.21` `[78, 86]` | `85.2 ± 4.49` `[81, 91]` | `85.0 ± 4.18` `[81, 91]` | `1224.32 ± 390.34` `[720.2, 1800.5]` | `1620.42 ± 661.53` `[1080.3, 2340.6]` | `1.62 ± 0.10` `[1.52, 1.75]` | Latent: Yes (`5/5` seeds `< Day 91`); Obs: `4/5` `< Day 91` (`seed 1596` at `91`) |
| **Arm B** | `61.6 ± 21.27` `[34, 88]` | `58.4 ± 13.83` `[47, 82]` | `76.8 ± 15.51` `[58, 91]` | `65.8 ± 16.95` `[50, 84]` | `180.04 ± 254.61` `[0.0, 540.1]` | `144.02 ± 150.63` `[0.0, 360.1]` | `1.03 ± 0.07` `[0.93, 1.12]` | Flat near-unit-`Rt` plateau; `seed 3150` Day 92 latent equals peak (`540.1`) |
| **Arm C** | `30.4 ± 23.28` `[19, 72]` | `59.0 ± 18.83` `[39, 86]` | `68.4 ± 17.53` `[45, 88]` | `61.0 ± 18.37` `[36, 81]` | `72.00 ± 98.59` `[0.0, 180.0]` | `180.02 ± 127.31` `[0.0, 360.1]` | `1.00 ± 0.11` `[0.87, 1.18]` | `4/5` seeds peak infections Days `19–21`, then plateau; `mean_obs_d[-1] >= mean_obs_d[-5]` noisy tail |
| **Arm D** | `58.2 ± 3.83` `[53, 63]` | `81.4 ± 2.61` `[79, 85]` | `85.4 ± 3.78` `[81, 91]` | `83.2 ± 5.31` `[76, 91]` | `1080.28 ± 685.60` `[360.1, 1800.5]` | `2592.70 ± 1198.36` `[1080.3, 3781.0]` | `1.66 ± 0.14` `[1.53, 1.89]` | Latent: Yes (`5/5` seeds `< Day 91`); Obs: `4/5` `< Day 91` (`seed 3150` at `91`) |

---

## 4. Observation-Model Peak-Ordering Diagnostic

Inspection of `episwarm/observation/engine.py` and `episwarm/observation/config.py` verified:
- **No bug in delay convolution, indexing, or time origin:** `DelayDistribution.to_pmf()` discretizes the `gamma` registration delay (`mean = 4.0`, `std = 2.5`, `max_days = 30`) via `cdf(days + 0.5)` differences; `convolve_delay()` performs causal convolution `np.convolve(events, pmf)[:len(events)]`; both `true_daily_deaths` and `reported_deaths` share `day = 0`.
- **Deterministic convolution preserves temporal ordering:** Applying `convolve_delay` to the 5-seed mean latent death series shifts every arm's peak **later**: Arm A `79 -> 82`, Arm B `82 -> 85`, Arm C `67 -> 90`, Arm D `83 -> 85`.
- **Why Arms B and C showed earlier noisy `obs_dth_peak_day` (`50` and `54`):** At `scale_agents = 50,000` (`1` unscaled death `= 180.04` scaled deaths), Arms B and C sit on a flat low-count plateau (`~0.3–1.0` unscaled deaths/day across Days `30–91`). Applying `DayOfWeekEffect` (`[1.10, 1.10, 1.05, 1.00, 0.95, 0.90, 0.90]`) and integer `NegBin(phi=15.0)` sampling (`sample_observation_noise`) causes `argmax` over 5 seeds to pick random discrete count spikes on Mondays/Tuesdays (`Day 50`, `Day 54`).
- **Verification test:** `tests/test_observation_delay_ordering.py` (`2 passed`) confirms with synthetic unimodal (`Day 30 -> Day 33–35`) and fixed (`Day 20 -> Day 25`) death peaks that `generate_observations` preserves temporal ordering and `day = 0` origin. Delay parameters were **not** altered.

---

## 5. Spatial Seeding Sensitivity Findings (`ASSUMED`, Not Independent Validation)

Three spatial seeding scenarios were evaluated under POLYMOD GB + OxCGRT (`5` seeds each, `n = 31` individual boroughs excluding merged `cases_hackney_city`). All three are **`ASSUMED`** sensitivity configurations; none uses empirical March 1 importation data.

| Scenario (`ASSUMED`) | Seeding Specification | 5-Seed-Mean Arrival `rho` (`p`) | Per-Seed `rho` `mean ± SD` | Per-Seed `rho` `[min, max]` | Seeds with `p < 0.05` |
| :--- | :--- | ---: | ---: | :---: | :---: |
| `S1_Uniform_ASSUMED` | `24` `I_symp` uniform | `0.2831` (`0.1228`) | `0.1299 ± 0.2673` | `[-0.1186, 0.5123]` | `1 / 5` |
| `S2_SingleHub_Westminster_ASSUMED` | `24` `I_symp` in `E09000033` | `0.4490` (`0.0113`) | `0.2492 ± 0.1363` | `[0.0220, 0.3658]` | `1 / 5` |
| `S3_MultiHub_Central_ASSUMED` | `10` `E09000033`, `7` `E09000020`, `7` `E09000028` | `0.4807` (`0.0062`) | `0.2987 ± 0.1281` | `[0.1427, 0.4579]` | `1 / 5` |

**Integrity & Sample-Size Limitations:**
- Averaging arrival days across 5 seeds smooths stochastic jitter and inflates `rho` (`0.2987 -> 0.4807`), masking high seed-to-seed variance (`SD = 0.13–0.27`).
- Selecting `S3_MultiHub_Central_ASSUMED` because it correlates better with `positives_by_borough.csv` would be **in-sample selection**, not independent validation. `S1–S3` remain sensitivity baselines only.

---

## 6. Historical Countermeasure Audit (`policy_timeline.csv`)

`regions/reference_london/policy_timeline.csv` (`SHA-256: fb5d285ea1980463cfe7e10ae27d8c274704c630f5e2cf56c6ccb04cf1a76ec2`) defines three active government interventions during Wave 1 (`Day 0 = 2020-03-01` through `Day 91 = 2020-05-31`). Confirmed in `src/episwarm/engine/session.py:620-640` that `scenario_pack.interventions` are **always applied** when `behavior_mode = "none"` (`enable_behavior = False` disables only endogenous compliance/rumor feedback):

| Measure | Source | Historical Dates | Sim Days | Stringency | Model Parameter Modified | Direct vs. Proxy |
| :--- | :--- | :--- | :---: | ---: | :--- | :--- |
| `workplace_reduction` | OxCGRT Subnational (`SHA-256: d242cf3b...`) | `2020-03-16` – `2020-12-31` | `15 – 91` | `0.33` | `layer_scalings["work"] = 0.67` | **ASSUMED PROXY:** OxCGRT ordinal `C2=1` mapped 1:1 to `33%` contact reduction (note: UK `C2=2/3` escalation on `2020-03-23` is absent in `policy_timeline.csv`). |
| `school_closure` | OxCGRT Subnational (`SHA-256: d242cf3b...`) | `2020-03-23` – `2020-12-31` | `22 – 91` | `1.00` | `layer_scalings["school"] = 0.00` | **DIRECT POLICY / ASSUMED ZERO:** Statutory UK school closure mapped to `0%` school contacts. |
| `movement_curfew` | OxCGRT Subnational (`SHA-256: d242cf3b...`) | `2020-03-23` – `2020-06-15` | `22 – 91` | `0.67` | `layer_scalings["community"] = 0.33` | **ASSUMED PROXY:** OxCGRT stay-at-home index mapped 1:1 to `67%` community contact reduction; `home` remains `1.00`. |

---

## 7. Frozen v2 Calibration Protocol Specification (Pre-Execution)

**Part B3 Contact-Baseline Decision:** **ACCEPT WITH DOCUMENTED LIMITATIONS** `polymod_gb_contacts_by_layer_london_reciprocal.csv` (`DERIVED`, `SHA-256: 9c12cffaf1b468ab35fd6d2cf28e9b5ae351f2c06b42f9f274b29d55b4268c1b`) as the primary Greater London pre-pandemic baseline proxy (`11.161769` total pop-weighted contacts conserved; `65+` `-15.8%` shift explained by `n=57` GB sample vs `2020` London age ratio; `0.231` work contacts allocated to `0-4`).

### 7.1 Fixed (`SOURCED`) vs. Estimated vs. Assumed Parameters

| Parameter | Status | Value / Bounds | Source / Prior / Identifiability |
| :--- | :--- | :--- | :--- |
| Synthetic Population | `SOURCED` | `33` boroughs, `50,000` agents (`scale = 180.04976`) | ONS Mid-2020 (`age_structure.csv`: `c8b36d60...`, `areas.csv`: `1240fc0d...`, `commute_od.csv`: `824cb24e...`). |
| Clinical Progression & Severity | `SOURCED` | Fixed | `diseases/sars_cov_2_ancestral.yaml` (`SHA-256: 99e3d1fc...`). Not tuned. |
| Contact Matrix | `DERIVED` | Fixed | `polymod_gb_contacts_by_layer_london_reciprocal.csv` (`SHA-256: 9c12cffa...`). |
| Interventions & Behavior | `SOURCED` / `FIXED` | OxCGRT timeline, `behavior_mode = "none"` | `policy_timeline.csv` (`SHA-256: fb5d285e...`), `behavior_kappa = 0.0`. |
| Observation Mortality Delay | `SOURCED` / `ASSUMED` | Gamma `mean=4.0, std=2.5`, `completeness=0.98`, `NegBin(phi=15)` | `ObservationConfig` (`observed_cases.csv`: `cda83c28...`, `92/92` admissions/beds missing -> **deaths-only loss**). |
| `r0` (Transmission intensity) | `ESTIMATED` | `[2.0, 3.8]`, init `2.80` | Informed by early death growth rate; partially confounded with `i0_seeds` on timing. |
| `i0_seeds` (`2020-03-01` `I_symp`) | `ESTIMATED` | `[20, 1500]` agents (`3,601–270,075` pop), init `250` | Informed by Day `0–38` death takeoff; uniform spatial distribution (`ASSUMED`). |

### 7.2 Optimization, Replicate Evaluation & Inherited Thresholds

- **Calibration Period:** `2020-03-01` to `2020-05-31` (`92` days; `8,330` observed deaths; peak `327` on `Day 38` = `2020-04-08`).
- **Optimizer:** Bounded Nelder-Mead (`episwarm.calibrate.engine.run_regional_calibration`), `replicates_per_eval = 5` (paired seeds `42 + rep * 101`), `max_iter = 45`.
- **Independent Final Evaluation:** `n_final_reps = 15` (paired seeds `42 + rep * 777`, disjoint from optimization seeds `42 + rep * 101` except `rep=0` seed `42` — reported both with and without seed `42`).
- **Sensitivity Suite (Part H):** Raw POLYMOD GB, CoMix P1 reference, `i0_seeds` / `t0` shifts, `S1_Uniform_ASSUMED` vs `S3_MultiHub_Central_ASSUMED`, OxCGRT workplace stringency (`0.33` vs `0.67`), and observation noise (`none` vs `negbin`).
- **Inherited Acceptance Thresholds (Unchanged from v1):**
  1. Peak timing error `<= 7` days (vs historical `Day 38`).
  2. Peak magnitude ratio within `[0.75, 1.33]`.
  3. Cumulative deaths relative error `<= 20%`.
  4. Spatial arrival Spearman `rho >= 0.50` (`p < 0.05`) across `31` individual boroughs.
