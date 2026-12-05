# EpiSwarm Phase 5 v2 Validation & Scientific Readiness Report (Greater London Wave 1)

**Overall Status:** `UNCALIBRATED` (`Outcome 2 — Calibration unsuccessful`: `1 / 4` pre-registered targets passed)  
**Independent Validation:** `BLOCKED` (Wave 2 remains `COMPROMISED`; Wave 3 remains `FAIL`; no untouched external holdout exists)  
**Phase 6 Readiness Recommendation:** **`NO-GO`**  
**Frozen Protocol:** [`PROTOCOL_WAVE1_PHASE5_v2.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5_v2.md) (`SHA-256: 77de8c5af012ae9a913abadd5931221a4153df9ba4a2b9d20aa482a57a83a4cf`)

> [!CAUTION]
> Historical v1 records ([`PROTOCOL_WAVE1_PHASE5.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5.md), [`VALIDATION_CARD.json`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/VALIDATION_CARD.json), [`VALIDATION_REPORT.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/VALIDATION_REPORT.md), [`HELD_OUT_LOG.jsonl`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/HELD_OUT_LOG.jsonl)) and [`contacts.csv`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/regions/reference_london/contacts.csv) remain untouched.

---

## 1. Wave 1 Calibration Results (Part G)

Executed via [`scripts/run_phase5_v2_calibration.py`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/scripts/run_phase5_v2_calibration.py) (`docs/validation/phase5_v2_calibration_results.json`):
- **Optimization (`replicates_per_eval = 5`, seeds `42 + rep * 101`):**
  - **Converged:** `True` (`30` iterations, `75` evaluations, `loss = 0.4527`).
  - **Estimated parameters:** `r0 = 2.0000` (pinned at lower bound `[2.0, 3.8]`, `95% CI [2.0, 2.0]`), `i0_seeds = 39` (`95% CI [20.0, 77.9]`, bounds `[20, 1500]`), `behavior_kappa = 0.0` (fixed `behavior_mode = "none"`).
- **15-Seed Evaluation (`42 + rep * 777`; disjoint `14` seeds `rep = 1..14` reported separately):**

| Acceptance Criterion | Threshold | 15-Seed Ensemble | Disjoint-14 Mean ± SD | Status |
| :--- | :--- | :---: | :---: | :---: |
| Peak timing error | `<= 7` days (vs Day `38`) | **`1` day** (`Day 39`) | `14.07 ± 13.05` d | **PASS** (ensemble) |
| Peak magnitude ratio | `[0.75, 1.33]` (vs `327`) | **`0.294`** (`96.0`) | `1.141 ± 0.339` (per-seed noisy spikes) | **FAIL** |
| Cumulative deaths error | `<= 20%` (vs `8,330`) | **`72.48%`** (`2,292.6`) | `72.06 ± 14.81%` (`2,327.8 ± 1,234.3`) | **FAIL** |
| Spatial arrival Spearman `rho` | `>= 0.50` (`p < 0.05`) | **`0.092 ± 0.187`** (all 15) | `0.088 ± 0.193` | **FAIL** |

- **Diagnostic Telemetry (15-seed summary):** `early_rt_d10_20 = 1.485 ± 0.193`, `post_lockdown_rt_d25_45 = 0.877 ± 0.083`, `final_s_pct = 96.76 ± 1.42%`.
- **Failure Mechanism:** Because `policy_timeline.csv` keeps `workplace_reduction = 0.33` throughout Wave 1 (`2020-03-16` onward, omitting UK `C2=2/3` escalation on `2020-03-23`), ancestral `R_0 ≈ 2.8` yields `post_lockdown_rt ≈ 1.00` (non-peaking plateau). To match the `Day 38` peak timing, Nelder-Mead pinned `r0` at its lower bound `2.0`, pushing `post_lockdown_rt` to `0.877` (`1` day peak error) at the cost of a `72.48%` cumulative death under-prediction.

---

## 2. Sensitivity & Robustness Suite (Part H)

Executed via [`scripts/run_phase5_v2_sensitivity.py`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/scripts/run_phase5_v2_sensitivity.py) (`5` paired seeds per arm, `docs/validation/phase5_v2_sensitivity_results.json`):

| Sensitivity Arm | Peak Day (Err) | Peak Ratio | Cum. Deaths (Rel Err) | Post-Lockdown `Rt` | Spatial `rho` (`mean ± SD`) |
| :--- | :---: | ---: | ---: | ---: | :---: |
| `H1_Calibrated_RecipPOLYMOD` (`r0=2.0, i0=39`) | `39` (`1d`) | `0.440` | `2,880.8` (`65.42%`) | `0.897` | `0.0809 ± 0.2034` |
| `H2_RawPOLYMOD_GB` | `70` (`32d`) | `0.551` | `2,376.7` (`71.47%`) | `0.860` | `0.0925 ± 0.2657` |
| `H3_CoMixP1_LockdownRef` | `46` (`8d`) | `0.551` | `3,493.0` (`58.07%`) | `1.004` | `0.1272 ± 0.1289` |
| `H4_InitSeeds_100` | `44` (`6d`) | `0.551` | `4,573.3` (`45.10%`) | `0.863` | `0.0476 ± 0.0834` |
| `H5_EarlierIntro_7dShift` | `62` (`24d`) | `0.771` | `3,961.1` (`52.45%`) | `1.001` | `0.0809 ± 0.2034` |
| `H6_MultiHub_Central_ASSUMED` | `65` (`27d`) | `0.881` | `3,204.9` (`61.53%`) | `0.854` | `0.1700 ± 0.1190` |
| `H7_AncestralR0_WorkC2_067` (`r0=2.8434, work=0.67`) | `73` (`35d`) | **`1.211`** | **`8,678.4` (`4.18%`)** | `0.952` | `0.1263 ± 0.1976` |
| `H8_ObsNoise_None` | `56` (`18d`) | `0.220` | `900.2` (`89.19%`) | `0.897` | `0.0809 ± 0.2034` |

- **Key Sensitivity Findings:**
  1. `H7` (`r0 = 2.8434` + `workplace_reduction = 0.67` from Day `22`) hits cumulative deaths (`8,678.4`, `4.18%` error) and peak magnitude (`1.211x`), confirming that `policy_timeline.csv`'s static `0.33` workplace stringency is a primary driver of the `R_0` vs magnitude tradeoff — though `H7` still peaks late (`Day 73`) due to `2020-03-01` seeding timing.
  2. `H8` (`reporting_noise = "none"`) reveals an observation-model scaling artifact: `sample_observation_noise(..., "none")` uses `np.round(means).astype(np.int64)` (`observation/engine.py:68`), which rounds sub-unit unscaled daily deaths (`< 0.5/day` at `50,000` agents) down to `0`, losing ~`69%` of expected deaths (`900.2` vs `2,880.8`).

---

## 3. Final Scientific Readiness Decision & Phase 6 Recommendation

- **Decision:** **`Outcome 2 — Calibration unsuccessful` (`UNCALIBRATED`)**, **`independent_validation_status = BLOCKED`**.
- **Phase 6 Recommendation:** **`NO-GO`**. Proceeding to Phase 6 (scenario/policy optimization or decision-support claims) on an uncalibrated model with a `72.48%` cumulative death error, boundary-pinned `r0 = 2.0`, and `rho = 0.092` spatial correlation is not scientifically defensible.
- **Most Important Remaining Blockers:**
  1. **Intervention stringency fidelity:** Reconcile `policy_timeline.csv` (`workplace_reduction = 0.33`) with documented UK `2020-03-23` workplace closure (`C2 = 2/3`) or empirical Google Mobility / CoMix reductions.
  2. **Pre-March 1 seeding (`t0` back-shift):** Allow explicit pre-March 1 epidemic start (`e.g. mid-February 2020`) rather than forcing `2020-03-01` (`Day 0`) takeoff.
  3. **Agent-scale rounding in noise-free observation mode:** Avoid `np.round` truncation on sub-unit agent-scale rates (`50,000` agents) or run calibration at higher agent scale (`>= 200,000`).
