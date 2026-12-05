# Phase 5 Final Pre-Calibration Readiness Assessment (Greater London Wave 1)

**Status:** `PRE-CALIBRATION READINESS ASSESSMENT — VALIDATION STATUS REMAINS UNCALIBRATED`  
**Recommendation for Final Wave 1 Calibration:** **`CONDITIONAL GO`** (constrained 2-parameter `(R0, i0_seeds)` fit using Greater London Google Mobility + `2020-02-15` warm-up; **`NO-GO`** for unconstrained multi-parameter fitting or Phase 6).

---

## 1. Workplace Mobility & Contact-Reduction Evidence

| Dataset | Geographic & Temporal Coverage | Status & Checksum | Suitability for Workplace Reduction |
| :--- | :--- | :--- | :--- |
| **Google COVID-19 Community Mobility Reports** ([`2020_GB_Region_Mobility_Report.csv`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/evidence/raw/2020_GB_Region_Mobility_Report.csv), extracted [`google_mobility_greater_london_wave1.csv`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/evidence/raw/google_mobility_greater_london_wave1.csv)) | **Greater London** + all **33 boroughs**, daily `2020-02-15` – `2020-05-31` (`107` days, `0` missing) | `real` (raw `fe7d19ba...`, extracted `501a6a90...`) | **USABLE VISITATION PROXY:** Quantifies workplace visit drops vs Jan 3–Feb 6 baseline (`-33.6%` Mar 16–20; `-37.0%` Mar 21–22; **`-70.4%`** Mar 23–May 12; **`-60.1%`** May 13–31). Limitation: visitation != per-worker contact rate. |
| **LSHTM CoMix England** ([`comix_contact_matrices_england.csv`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/evidence/raw/comix_contact_matrices_england.csv)) | England-wide, `all`-setting only | `real` | **NOT SETTING-SPECIFIC:** Contains aggregate all-setting contacts only (`Period 1 = Lockdown 1`); cannot isolate workplace contact reduction separately. |
| **ONS Business Impact (BICS)** | Not present in repository | Unavailable locally | **UNAVAILABLE:** Not acquired; Google Mobility provides higher temporal/London-borough resolution for Feb–May 2020. |

**Greater London Google Mobility Summary (`2020-02-15` to `2020-05-31`):**
- `2020-02-15` – `2020-03-15` (Pre-restriction): `workplaces = -3.4%`, `retail = -3.2%`, `transit = -6.0%`.
- `2020-03-16` – `2020-03-20` (WFH recommended): `workplaces = -33.6%`, `retail = -31.4%`, `transit = -40.6%`.
- `2020-03-21` – `2020-03-22` (Post-Mar 20 venue closures): `workplaces = -37.0%`, `retail = -64.5%`, `transit = -59.5%`.
- `2020-03-23` – `2020-05-12` (Lockdown 1): `workplaces = -70.4%`, `retail = -79.7%`, `transit = -76.5%`.
- `2020-05-13` – `2020-05-31` (May relaxation): `workplaces = -60.1%`, `retail = -73.1%`, `transit = -68.2%`.

---

## 2. Pre-March 1 Initialization & `t0` Semantics

- **Available pre-March 1 surveillance:** `16` confirmed positives and `0` deaths in `2020-01-30` – `2020-02-29` (`observed_cases.csv`), starting `2020-02-03` (`1` positive in Merton `E09000024`), then `2020-02-10..13` (`6` positives), `2020-02-17..29` (`9` positives).
- **Clarified definitions:**
  - `t_intro` (first UK/London imported infection, `<= 2020-02-03`): **not** modeled explicitly as travel importation.
  - `t_warmup` (simulation start date, e.g. `2020-02-15`, `ASSUMED`): community-takeoff warm-up `15` days before `t_obs_start = 2020-03-01`.
  - `t_obs_start` (`2020-03-01`, `Day 0` of `92`-day Wave 1 calibration): start of death-curve loss evaluation (`2020-03-01` – `2020-05-31`).
- **Why `t_warmup = 2020-02-15` (`i0 >= 5` agents) is chosen over `2020-02-03` (`i0 = 2`):** At `50,000` agents (`1` agent `= 180.05` people), `i0 = 2` on `2020-02-03` suffers stochastic fade-out (`cum_deaths = 88.6` in grid test), and we explicitly do **not** claim to reproduce `2020-02-03` – `2020-02-13` travel-linked cases. All introduction dates and spatial seeding (`uniform` primary, `multi-hub` sensitivity) remain **`ASSUMED`**.

---

## 3. Parameter Identifiability Grid (`scripts/run_identifiability_grid.py`)

Evaluated `14` controlled grid points (`50,000` agents, `2` paired seeds `42, 819`, noise-free fractional `ObservationConfig`, [`phase5_identifiability_grid.json`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/phase5_identifiability_grid.json)):

1. **`R0` vs. `work_str` (`t_warmup = 2020-02-15`, `i0 = 10`):**
   - `r0 = 2.4`: `loss = 0.3234` (`work=0.33`), `0.2964` (`0.55`), `0.2682` (`0.70`, `cum_deaths = 4,956.2`, `peak_day = 55.0`).
   - `r0 = 2.8`: `loss = 2.0412` (`0.33`), `1.2679` (`0.55`), `0.7846` (`0.70`, `cum_deaths = 15,175.5`, `peak_day = 70.5`).
   - `r0 = 3.2`: `loss = 2.6881` (`0.33`), `1.5716` (`0.55`), `1.3839` (`0.70`, `cum_deaths = 20,872.7`, `peak_day = 45.0`).
   - **Finding:** `R0` and `work_str` are **confounded** on cumulative deaths; `work_str` must be **fixed** from Greater London Google Mobility (`0.34 -> 0.70 -> 0.60`), not jointly fitted.
2. **`t_warmup` vs. `i0` (`r0 = 2.8`, `work_str = 0.70`):**
   - `("2020-02-03", i0=2)`: `loss = 0.4541`, `cum_deaths = 88.6` (stochastic fade-out).
   - `("2020-02-15", i0=5)`: `loss = 0.3022`, `cum_deaths = 6,465.8`, `peak_day = 46.5`.
   - `("2020-02-22", i0=25)`: `loss = 0.2960`, `cum_deaths = 9,045.8`, `peak_day = 70.0`.
   - `("2020-03-01", i0=39)`: `loss = 0.3076`, `cum_deaths = 4,305.6`, `peak_day = 56.0`.
   - **Finding:** `(t_warmup, i0)` form a **collinear ridge** (`loss ≈ 0.296–0.308`); `t_warmup` must be **fixed** (`2020-02-15`, `ASSUMED`) while estimating only `(R0, i0_seeds)`.

---

## 4. Final Pre-Calibration Decision (`GO / NO-GO`)

- **Empirically supported:** London synthetic population, ancestral SARS-CoV-2 clinical parameters, POLYMOD London-reciprocal baseline proxy, statutory school closure (`1.00`), Greater London Google Mobility workplace/community time series (`-33.6% -> -70.4% -> -60.1%`), and `observed_cases.csv` daily deaths (`8,330`).
- **Remains assumed:** Mobility-drop-to-contact-rate 1:1 mapping, `home` scaling (`1.00`), `t_warmup = 2020-02-15`, spatial seeding (`uniform`), and `behavior_mode = "none"`.
- **Calibration Recommendation:** **`CONDITIONAL GO`** for a final **constrained 2-parameter `(R0, i0_seeds)` Wave 1 calibration** using the Greater London Google Mobility intervention schedule and `t_warmup = 2020-02-15` (with `independent_validation_status` remaining **`BLOCKED`** regardless of Wave 1 fit, and Phase 6 gated on passing all 4 Wave 1 targets). **`NO-GO`** for unconstrained multi-parameter optimization or Phase 6.
