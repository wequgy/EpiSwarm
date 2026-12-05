# Phase 5 Calibration Protocol v4: Final Constrained Greater London Wave 1 Calibration

**Status:** `FROZEN PRE-CALIBRATION PROTOCOL v4 — OVERALL VALIDATION STATUS REMAINS UNCALIBRATED`  
**Immutable Predecessors:**  
- [`PROTOCOL_WAVE1_PHASE5.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5.md) (`SHA-256: a6f26dccfa1747e785120ee2d39980aa0232aa215e02e9cc813792e6c842a539`)  
- [`PROTOCOL_WAVE1_PHASE5_v2.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5_v2.md) (`SHA-256: 77de8c5af012ae9a913abadd5931221a4153df9ba4a2b9d20aa482a57a83a4cf`)  
- [`PROTOCOL_WAVE1_PHASE5_v3.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5_v3.md) (`SHA-256: e0987ead6d0e6354af7c5afb97b1040554dfd641f18bee505f0467ad3fee7f7d`)

---

## 1. Justification for Final Constrained v4 Calibration

1. **Empirical Greater London Workplace Mobility:** Acquired `evidence/raw/2020_GB_Region_Mobility_Report.csv` (`fe7d19ba...`) and extracted `evidence/raw/google_mobility_greater_london_wave1.csv` (`501a6a90...`), resolving the v1–v3 defect where `policy_timeline.csv` froze `workplace_reduction` at `0.33` (`C2M=1`) throughout lockdown.
2. **Fractional Observation Scaling Fix:** Resolved `sample_observation_noise(..., "none")` truncation in `src/episwarm/observation/engine.py`, preserving sub-unit agent-scale expected deaths until Greater London scaling.
3. **Identifiability-Constrained 2-Parameter Design:** Fixing `t_warmup = 2020-02-15` (`ASSUMED`) and the Google Mobility workplace schedule eliminates the `(R_0, workplace_reduction)` and `(t_warmup, I_0)` collinear ridges, leaving only `theta = (R_0, I_0)`.

---

## 2. Frozen Inputs & Provenance Checksums

| Input | File | Status | SHA-256 |
| :--- | :--- | :--- | :--- |
| Disease Pack | `diseases/sars_cov_2_ancestral.yaml` | `SOURCED` | `99e3d1fcc36e295ad88e3038b8e0c21d6173a7702f6f99d145d7f98effa50438` |
| Contact Matrix | `evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv` | `DERIVED` | `9c12cffaf1b468ab35fd6d2cf28e9b5ae351f2c06b42f9f274b29d55b4268c1b` |
| Workplace Mobility | `evidence/raw/google_mobility_greater_london_wave1.csv` | `real` (`ASSUMED_PROXY` for contacts) | `501a6a908c6d1508768a6eff9a1722329f065b604ac3b6339f90e8b0f8e31c18` |
| Observed Deaths | `regions/reference_london/observed_cases.csv` | `SOURCED` | `cda83c28965bb13f9e7e7e6d08776df8d490d011739990cfde0aaf1313313cf6` |
| Borough Positives | `regions/reference_london/positives_by_borough.csv` | `SOURCED` | `43d2139dab59e6dab1c92f2271c28e0d2a9462c28334ff0cdaafe56a43f3ae19` |
| Population & OD | `age_structure.csv`, `areas.csv`, `commute_od.csv` | `SOURCED` | `c8b36d60...`, `1240fc0d...`, `824cb24e...` |

---

## 3. Warm-Up, Interventions & Behaviour Configuration

- **Population & Scaling:** Greater London (`33` boroughs), `50,000` representative agents (`1` simulated agent `= 180.04976` real residents; total `9,002,488`).
- **Warm-Up & Evaluation Window (`t_warmup = 2020-02-15`, `ASSUMED`):**
  - `2020-02-15` = Simulation `Day 0` (`I_0` `I_symp` agents seeded uniformly across London, `ASSUMED`).
  - `2020-03-01` = Simulation `Day 15` (Wave 1 observation evaluation window starts: `Day 15..106`, `92` days through `2020-05-31`).
  - Pre-Feb 15 travel-linked cases (including `2020-02-03` positive) are **not** claimed to be reproduced.
- **Behaviour:** `behavior_mode = "none"` (`enable_behavior = False`, `behavior_kappa = 0.0`).
- **Historical Intervention Schedule (`scale_val = 1.0 - stringency`, no OxCGRT C2 double-counting):**

| Measure | Dates | Sim Days | Stringency | Source & Provenance |
| :--- | :--- | :---: | ---: | :--- |
| `workplace_reduction` | `2020-02-15` – `2020-03-15` | `0 – 29` | `0.034` | Google Mobility Greater London (`ASSUMED_PROXY`) |
| `workplace_reduction` | `2020-03-16` – `2020-03-20` | `30 – 34` | `0.336` | Google Mobility Greater London (`ASSUMED_PROXY`) |
| `workplace_reduction` | `2020-03-21` – `2020-03-22` | `35 – 36` | `0.370` | Google Mobility Greater London (`ASSUMED_PROXY`) |
| `workplace_reduction` | `2020-03-23` – `2020-05-12` | `37 – 87` | `0.704` | Google Mobility Greater London (`ASSUMED_PROXY`) |
| `workplace_reduction` | `2020-05-13` – `2020-05-31` | `88 – 106` | `0.601` | Google Mobility Greater London (`ASSUMED_PROXY`) |
| `school_closure` | `2020-03-23` – `2020-05-31` | `37 – 106` | `1.000` | Statutory UK school closure (`OxCGRT C1M=3`, `DIRECT/ASSUMED_ZERO`) |
| `movement_curfew` | `2020-03-23` – `2020-05-31` | `37 – 106` | `0.670` | `ASSUMED_PROXY` (supported contextually by Google retail `-79.7%`, transit `-76.5%`) |

---

## 4. Two-Parameter Calibration, Observation Model & Thresholds

- **Estimated Parameters `theta = (R_0, I_0)`:**
  - `R_0`: bounds `[2.0, 3.8]`, initial `2.80`.
  - `I_0`: `I_symp` agents at `2020-02-15` (`Day 0`), bounds `[5, 500]` (`900 – 90,025` residents), initial `15` (`2,701` residents).
- **Optimizer:** Bounded Nelder-Mead (`max_iter = 45`), `5` common-random-number seeds `[101, 202, 303, 404, 505]` per candidate evaluation.
- **Observation Model & Loss:** `ObservationConfig` (`gamma` mortality registration delay `mean = 4.0`, `std = 2.5`, `completeness = 0.98`, `DayOfWeekEffect`, `reporting_noise = "none"` preserving fractional expected counts until `sampling_ratio` scaling). Loss = `compute_calibration_score` on `Day 15..106` deaths (`8,330` total, peak `327` on `2020-04-08` = eval day `38` / sim day `53`). Admissions/beds unavailable (`92/92` missing).
- **Independent Replicate Evaluation:** `15` disjoint seeds `[1001..1015]` (never used during optimization), evaluated with both fractional expectation (`reporting_noise = "none"`) and stochastic `NegBin(phi=15.0)`.
- **Inherited Acceptance Thresholds (Unchanged):** Peak timing error `<= 7` days; Peak magnitude ratio `[0.75, 1.33]`; Cumulative deaths relative error `<= 20%`; Spatial arrival Spearman `rho >= 0.50` (`p < 0.05`) across `31` individual boroughs.
- **Sensitivity Suite:** Workplace proxy `±15%` (`0.554` / `0.854` in Lockdown 1), `I_0` perturbations (`0.5x` / `2.0x`), POLYMOD vs CoMix P1, and `uniform` vs `single-hub (Westminster)` vs `multi-hub (Central)` seeding.
