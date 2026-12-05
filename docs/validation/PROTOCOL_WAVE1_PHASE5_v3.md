# Phase 5 Calibration Protocol Amendment v3: Intervention Coding, Fractional Observation Scaling & Pre-March 1 Warm-Up

**Status:** `DRAFT PROTOCOL v3 — OVERALL VALIDATION STATUS REMAINS UNCALIBRATED`  
**Immutable Predecessors:**  
- [`PROTOCOL_WAVE1_PHASE5.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5.md) (`SHA-256: a6f26dccfa1747e785120ee2d39980aa0232aa215e02e9cc813792e6c842a539`)  
- [`PROTOCOL_WAVE1_PHASE5_v2.md`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/docs/validation/PROTOCOL_WAVE1_PHASE5_v2.md) (`SHA-256: 77de8c5af012ae9a913abadd5931221a4153df9ba4a2b9d20aa482a57a83a4cf`)  
**Scope:** Protocol & observation-model remediation only. **No new Wave 1 calibration has been executed under v3.**

---

## 1. Historical Intervention Provenance & Mapping Audit (`OxCGRT C1M/C2M/C6M/C7M`)

Inspection of `evidence/raw/oxcgrt_compact_subnational_v1.csv` (England subnational series) and [`scripts/build_reference_pack.py`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/scripts/build_reference_pack.py#L312-L343) revealed why `regions/reference_london/policy_timeline.csv` froze `workplace_reduction` at `0.33`:

- **Builder bug:** `build_policy_timeline()` only recorded transitions `0 -> >0` and `>0 -> 0` (`if val > 0 and current_val == 0`), **ignoring all `>0 -> >0` escalations and relaxations** and omitting `C7M_Restrictions.on.internal.movement`.
- **Actual OxCGRT England transitions (1 March – 31 May 2020):**

| Date | `C1M` (School) | `C2M` (Workplace) | `C6M` (Stay-at-home) | `C7M` (Internal Mvmt) | Historical UK Policy Context |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `2020-03-01` | `0` | `0` | `0` | `0` | Baseline (pre-restriction) |
| `2020-03-16` | `0` | `1` | `0` | `0` | Recommended work from home |
| `2020-03-21` | `0` | `3` | `0` | `0` | Following March 20 closure of pubs, restaurants, gyms & leisure venues |
| `2020-03-22` | `0` | `3` | `0` | `1` | Recommended restriction on internal movement |
| `2020-03-23` | `3` | `3` | `2` | `2` | Statutory UK national lockdown & school closure |
| `2020-05-13` | `3` | `2` | `1` | `0` | May relaxation (return to work if unable to WFH) |

### Ordinal Policy Levels vs. Empirical Contact Reductions
- **Why `workplace_reduction = 0.33` is NOT defensible post-March 21:** `0.33` reflects `C2M = 1` ("recommend closing / WFH") on `2020-03-16`, whereas UK policy escalated to `C2M = 3` ("require closing all-but-essential workplaces") on `2020-03-21`.
- **Why `C2M / 3.0 = 1.00` (or arbitrary `0.67`) is ALSO NOT directly defensible as a contact multiplier:** OxCGRT `C1M/C2M/C6M/C7M` are **ordinal policy-stringency codes** (`0..3`), not percentage reductions in workplace attendance or contacts (essential workers, NHS, logistics, and food retail remained open). Selecting `0.67` merely because it improved `H7` cumulative deaths is **prohibited**.
- **Evidence required for v3+ calibration:** Empirical **Google Community Mobility Reports** (workplaces, retail/recreation, transit % change for Greater London), **CoMix** workplace/other contact ratios, or **ONS Business Impact** remote-working shares.

---

## 2. Observation-Model Fractional-Count Handling & Reconciliation

- **Root cause identified:** In [`src/episwarm/observation/engine.py`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/src/episwarm/observation/engine.py#L59-L83), `sample_observation_noise(..., noise_type="none", ...)` previously executed `np.round(means).astype(np.int64)` at **agent scale** (`50,000` agents, `1` agent `= 180.04976` Londoners). When expected daily deaths were `< 0.5` agents/day, `np.round` truncated every day to `0`.
- **Fix applied:** `sample_observation_noise` now returns `means` (`np.float64`) unchanged when `noise_type == "none"`, preserving fractional expected counts until population scaling (`obs.reported_deaths * sampling_ratio`). Stochastic `poisson` and `negbin` modes remain unbiased integer samplers (`E[X] = means`, `Var(X * scale) = scale^2 * Var(X)`).
- **Discrepancy reconciled (`H8` vs `H1` at `r0 = 2.0, i0 = 39`, 5 paired seeds):**
  - Before fix: `H8` (`reporting_noise="none"`) = `900.2` vs `H1` (`negbin`) = `2,880.8`.
  - After fix: `H8` (`reporting_noise="none"`) = **`2,629.9`** vs `H1` (`negbin`) = **`2,880.8`** (consistent within 5-seed NegBin Monte Carlo variance).
- **Regression tests:** [`tests/test_observation_fractional_scaling.py`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/tests/test_observation_fractional_scaling.py) (`2 passed`).

---

## 3. Pre-March 1 Initialization & Parameter Identifiability

- **Available pre-March 1 surveillance (`2020-01-30` to `2020-02-29`, `31` days):**
  - [`observed_cases.csv`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/regions/reference_london/observed_cases.csv): **`16` confirmed positives**, **`0` deaths** (first positive `2020-02-03`; `2020-02-10` `1`; `2020-02-11` `4`; `2020-02-13` `1`; `2020-02-17` `1`; `2020-02-21` `1`; `2020-02-23` `3`; `2020-02-24..29` `4`).
  - [`positives_by_borough.csv`](file:///c:/Users/Goutham%20Sankar/Documents/Projects/EpiSwarm/regions/reference_london/positives_by_borough.csv): Sparse early Pillar 1 / travel-linked detections (`E09000024`, `E09000033`, `E09000003`, `E09000009`, `E09000023`, `E09000028`, etc.).
- **Pre-calibration warm-up defensibility:** A **mid-February warm-up window** (e.g. `t0 = 2020-02-15`, `15` days before `2020-03-01`) is **scientifically defensible** as an `ASSUMED` initialization period consistent with `16` February positives and `0` February deaths.
- **Identifiability & anti-leakage rules:**
  1. **Collinearity:** With deaths-only calibration (`0` deaths before March), `(t0, I0)` are confounded along `I(Mar 1) ≈ I0 * exp(r * (Mar 1 - t0))`. Future v3 calibration must fix one (e.g., fix `t0 = 2020-02-15` `ASSUMED`, estimate `I0` or fix `I0` and estimate `t0`), while `R0` governs growth rate `r` and post-lockdown `R_t`.
  2. **Spatial integrity:** Early February borough positives reflect non-uniform Pillar 1 testing, not true importation shares. Introduction locations and dates must remain **`ASSUMED`**, and must **never** be optimized against `positives_by_borough.csv` before evaluating spatial arrival correlation.

---

## 4. Inherited Acceptance Thresholds & Immutability

All four acceptance thresholds from `PROTOCOL_WAVE1_PHASE5.md` remain **unchanged** (`<= 7` d peak error, `[0.75, 1.33]` peak ratio, `<= 20%` cumulative deaths error, Spearman `rho >= 0.50`, `p < 0.05`). Historical v1/v2 records remain immutable, and `overall_status` remains **`UNCALIBRATED`**.
