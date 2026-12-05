# Validation Report: Greater London Reference Pack (`regions/reference_london`)

**Computed Status:** **UNVALIDATED / UNCALIBRATED** (`0/4` targets satisfied; Independent Validation: **BLOCKED**)  
**Protocol:** [PROTOCOL_WAVE1_PHASE5.md](PROTOCOL_WAVE1_PHASE5.md) (`SHA-256: a6f26dccfa1747e785120ee2d39980aa0232aa215e02e9cc813792e6c842a539`)  
**Generated At:** `2026-12-05T10:41:32.341088+00:00`

> [!WARNING]
> **Empirical Validation Blocked & Wave 1 Calibration Failed Thresholds:**
> Primary epidemiological calibration (`behavior_mode: none`, `sars_cov_2_ancestral.yaml`, OxCGRT Wave 1 interventions, 15 replicates at `R0 = 2.8434 [2.5638, 2.9838]`, `I0 = 24.0 [20.6, 26.0]`) failed pre-registered Wave 1 thresholds (`peak_day_error = 50 days`, `peak_ratio = 0.514`, `cumulative_error = 55.33%`, `spatial_rho = 0.0854`). Independent validation is **BLOCKED** because Wave 2 is **COMPROMISED** and Wave 3 previously **FAILED**.

| Target Name | Peak Day Error | Peak Height Ratio | Cumulative Error | Computed Status |
|---|---|---|---|---|
| **Registered Deaths (Wave 1, In-Sample)** | 50 days (Day 88 vs 38) | 0.514 (168.0 vs 327.0) | 55.33% (3,721.0 vs 8,330.0) | **FAIL (IN-SAMPLE)** |
| **Spatial Arrival Ordering (Wave 1, 31 Boroughs)** | — | — | `rho = 0.0854` (`p = 0.6477`) | **FAIL** |
| **Healthcare Overflow (Wave 1)** | — | — | — | **UNAVAILABLE** (`0/92` Wave 1 hosp obs; London bed capacity `MISSING`) |
| **Held Out Wave 2 (`2020-09-01`–`2020-11-30`)** | — | — | — | **COMPROMISED** (Audit finding Y4; untouched) |
| **Held Out Wave 3 (`2020-12-01`–`2021-02-28`)** | 33 days | 0.295 | 93.0% | **FAIL** (Untouched historical record) |
| **Independent Validation** | — | — | — | **BLOCKED** (No untouched holdout available) |

## Behavioural Sensitivity Check (Reported Separately, Not Calibrated)
- Running `behavior_mode: rule` (`enable_behavior=True`) at the same `(R0 = 2.8434, I0 = 24)` across 5 replicates yielded `108.0 ± 241.6` cumulative deaths (rapid wave suppression on top of OxCGRT interventions).

## Key Structural Causes of Wave 1 Fit Discrepancy
1. `regions/reference_london/contacts.csv` uses **LSHTM CoMix Period 1 (Lockdown 1)** aggregate contacts rather than pre-lockdown baseline contacts, causing OxCGRT interventions to double-suppress transmission and delay the peak to Day 88.
2. `hospitalized` and `occupied_beds` in `observed_cases.csv` have `0/92` non-null entries during Wave 1, and London NHS baseline bed capacity remains `MISSING`.
3. No untouched external surveillance holdout exists in the repository; obtaining an external unseen dataset (e.g., Greater Manchester or West Midlands Wave 1) is required before any out-of-sample validation claim can be made.
