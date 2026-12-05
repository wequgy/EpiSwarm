# EpiSwarm Phase 5 v4 Final Constrained Calibration Report (Greater London Wave 1)

**Outcome:** **`Outcome B — Calibration fails`** (`0 / 4` pre-registered acceptance targets passed on `15` disjoint evaluation seeds)  
**Overall Validation Status:** **`UNCALIBRATED`**  
**Independent Validation Status:** **`BLOCKED`** (Wave 2 `COMPROMISED`; Wave 3 `FAIL`; no untouched external holdout)  
**Phase 6 Readiness Recommendation:** **`NO-GO`**  
**Frozen Protocol:** [`PROTOCOL_WAVE1_PHASE5_v4.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5_v4.md) (`SHA-256: e1b277720deb47b983c24f1fddf4a59a2cf394ff12caa77cebf566fb93f710f6`)

---

## 1. Optimization Convergence & Parameter Estimates (Part 5–6)

Executed via [`scripts/run_phase5_v4_calibration.py`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/scripts/run_phase5_v4_calibration.py) (`docs/validation/phase5_v4_calibration_results.json`, `50,000` agents, `sampling_ratio = 180.04976` residents/agent, `5` CRN optimization seeds `[101..505]`):
- **Optimizer Convergence:** Bounded Nelder-Mead **genuinely converged** (`converged = True`, `"Optimization terminated successfully."`, `24` iterations, `62` evaluations, `loss = 0.1844`).
- **Fitted Parameters:**
  - `R_0 = 2.4341` (`95% CI [2.3889, 2.4447]`, bounds `[2.0, 3.8]` — **not** pinned at boundary).
  - `I_0 = 18` `I_symp` agents on `2020-02-15` (`3,240.9` real residents, bounds `[5, 500]`).
  - `behavior_kappa = 0.0` (`behavior_mode = "none"`), `t_warmup = 2020-02-15` fixed (`ASSUMED`).

---

## 2. Independent 15-Seed Evaluation & Four-Target Acceptance Report (Part 7)

Evaluated on `15` disjoint seeds (`1001..1015`), preserving fractional expected counts (`reporting_noise = "none"`) and cross-checked with `NegBin(phi=15.0)`:

| Acceptance Target | Threshold | 15-Seed Ensemble (Fractional) | Per-Seed `mean ± SD` `[95% Interval]` | Status |
| :--- | :--- | :---: | :---: | :---: |
| Peak timing error | `<= 7` d (vs Day `38`) | **`17` d** (`Day 55`) | `19.13 ± 11.07` d `[6.35, 41.25]` | **FAIL** |
| Peak magnitude ratio | `[0.75, 1.33]` (vs `327`) | **`0.506`** (`165.5`) | `0.676 ± 0.239` `[0.317, 1.022]` | **FAIL** |
| Cumulative deaths error | `<= 20%` (vs `8,330`) | **`22.16%`** (`6,484.1` det; `6,901.9` NB) | `36.65 ± 18.84%` `[6.10, 68.96]` | **FAIL** |
| Spatial arrival Spearman `rho` | `>= 0.50` (`p < 0.05`) | — | **`0.163 ± 0.092`** `[0.029, 0.359]` | **FAIL** |

- **Additional Epidemiological Telemetry (15-seed summary):**
  - `cum_infections_total`: `857,049 ± 335,648` (`final_s_pct = 90.48 ± 3.73%`).
  - `early_rt_mar1_15`: `1.664 ± 0.215`.
  - `post_lockdown_rt_mar26_apr15`: `0.839 ± 0.030`.
  - `cum_lat_dth_w1` (ensemble): `6,805.9` (`obs_cum = 8,330`).
- **Observed vs. Simulated Curve:** [`phase5_v4_obs_vs_sim.png`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/phase5_v4_obs_vs_sim.png).

---

## 3. Why v4 Failed Despite Genuine Convergence (Mechanistic Diagnosis)

1. **Temporal shape mismatch (`Day 55` vs `Day 38` peak):** Historical London Wave 1 deaths peaked on `2020-04-08` (`Day 38`), only `16` days after Lockdown 1 (`2020-03-23`, `Day 22`). In EpiSwarm, even with `R_0 = 2.434`, `t_warmup = 2020-02-15`, and Google Mobility workplace drops (`-70.4%`), `post_lockdown_rt` stays at `0.839` and the combined progression + registration delay places the simulated death peak at `Day 55` (`33` days post-Lockdown 1) with half the observed peak height (`165.5` vs `327`).
2. **Spatial arrival correlation (`rho = 0.163`):** Uniform seeding at `2020-02-15` fails to reproduce empirical borough arrival order (`positives_by_borough.csv`, `rho = 0.163 ± 0.092`).

---

## 4. Sensitivity Analysis (Part 8, `5` Paired Seeds `1001..1005`)

Executed via [`scripts/run_phase5_v4_sensitivity.py`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/scripts/run_phase5_v4_sensitivity.py) (`docs/validation/phase5_v4_sensitivity_results.json`):

| Sensitivity Arm | Peak Day (Err) | Peak Ratio | Cum. Deaths (Rel Err) | Post-Lockdown `Rt` | Spatial `rho` |
| :--- | :---: | ---: | ---: | ---: | :---: |
| `S0_Primary_v4_Baseline` | `55` (`17d`) | `0.670` | `7,527.9` (`9.63%`) | `0.834` | `0.1302 ± 0.0998` |
| `S1_WorkProxy_Minus15pct` (`0.554`) | `56` (`18d`) | `0.742` | `8,812.1` (`5.79%`) | `0.855` | `0.1302 ± 0.0998` |
| `S2_WorkProxy_Plus15pct` (`0.854`) | `56` (`18d`) | `0.625` | `6,955.0` (`16.51%`) | `0.813` | `0.1302 ± 0.0998` |
| `S3_I0_Half_9` | `70` (`32d`) | `0.172` | `1,954.9` (`76.53%`) | `0.898` | `-0.0361 ± 0.0731` |
| `S4_I0_Double_36` | `55` (`17d`) | `1.063` | `13,878.4` (`66.61%`) | `0.831` | `-0.0009 ± 0.1061` |
| `S5_RawPOLYMOD_GB` | `55` (`17d`) | `0.651` | `7,957.7` (`4.47%`) | `0.840` | `0.1334 ± 0.1483` |
| `S6_CoMixP1_Reference` | `55` (`17d`) | `0.563` | `6,700.0` (`19.57%`) | `0.863` | `0.2188 ± 0.1296` |
| `S7_SingleHub_Westminster_ASSUMED` | `48` (`10d`) | `0.517` | `7,244.8` (`13.03%`) | `0.832` | `0.1806 ± 0.2194` |
| `S8_MultiHub_Central_ASSUMED` | `56` (`18d`) | `0.863` | `11,518.5` (`38.28%`) | `0.815` | `0.1535 ± 0.2323` |

---

## 5. Final GO / NO-GO Recommendation for Phase 6

- **`NO-GO` for Phase 6.** Under a genuinely converged, identifiability-constrained 2-parameter calibration with empirical Greater London Google Mobility and a reciprocal POLYMOD baseline, the model misses all four pre-registered Wave 1 acceptance criteria (`peak_day = 55` vs `38`, `peak_ratio = 0.506`, `cum_err = 22.16%`, `spatial_rho = 0.163`) and independent validation remains **`BLOCKED`**.
