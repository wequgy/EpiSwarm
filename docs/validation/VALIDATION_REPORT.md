# Validation Report: Greater London Reference Pack (regions/reference_london)

**Computed Status**: **UNVALIDATED** (0/2 targets satisfied)

> [!WARNING]
> **Empirical Validation Failed**: Honest status is **UNVALIDATED** (0/2 out-of-sample targets satisfied).
> Wave 1 targets were calibrated in-sample and cannot validate the model. The only out-of-sample evaluations failed (Wave 3 peak ratio 0.295 vs [0.70, 1.30], timing error 33 days; Wave 2 compromised per audit Y4).

| Target Name | Peak Day Error | Peak Height Ratio | Cumulative Error | Computed Status |
|---|---|---|---|---|
| **Registered Deaths** | 0 days | 1.0 | 0.37% | **IN-SAMPLE (Calibration Fit)** |
| **Healthcare Overflow** | - | 1.033 | - | **IN-SAMPLE (Calibration Fit)** |
| **Held Out Wave2** | - | - | - | **COMPROMISED** |
| **Held Out Wave3** | 33 days | 0.295 | 93.0% | **FAIL** |
| **Spatial Arrival Ordering** | - | - | - | **IN-SAMPLE (Calibration Fit)** |

## Failed Validation Targets (Out-of-Sample)

- **held_out_wave2** [COMPROMISED]: Auditor finding Y4: Prior evaluations accessed local held-out dataset without hash chaining or counter increments; dataset compromised for v3.0.0.
- **held_out_wave3** [FAIL]: Peak ratio 0.295 outside [0.70, 1.30], timing error 33 days outside <= 10 days, cumulative error 93.0%

## Fresh Held-Out Dataset Instructions

> [!IMPORTANT]
> **Do NOT re-tune on Wave 3.**
> To establish empirical validation without data snooping or overfitting:
> 1. Obtain an unseen external UKHSA / NHS surveillance dataset from a city or region outside the repository (e.g., Greater Manchester Wave 1, Birmingham & West Midlands Wave 1, or Scottish NHS Health Boards).
> 2. Store the dataset externally outside the repository (e.g., `../held_out_surveillance/`).
> 3. Evaluate using the hash-chained gate in `episwarm.evidence.held_out_gate.HeldOutEvaluationGate`.

## Assumptions Register (Evidence Class C)

| Parameter | Nominal Value | Evidence Class | Uncertainty Bound / Notes |
|---|---|---|---|
| **London Baseline ICU Capacity** | 800 beds | Class C (Assumed) | [700, 950] beds; nominal pre-surge baseline without Nightingale capacity |
| **ICU Admission Fraction** | 0.18 | Class C (Assumed) | [0.12, 0.22] of acute respiratory hospital admissions |
| **ICU Length of Stay** | Gamma(mean=13.0d, shape=2.0, scale=6.5) | Class C (Assumed) | [10.0, 16.0] days duration parameterization |
| **Borough Centroid Coordinates** | OpenStreetMap Nominatim place coordinates | Class C (Assumed) | ODbL place-name geocoder proxy for administrative polygon centroids |
| **Hierarchical Behavior Compliance** | beta_compliance = 1.65, beta_fatigue = 0.45 | Class C (Assumed) | Assumed baseline archetype coefficients for social distancing adherence |

---
*Report rendered automatically from machine-readable ValidationCard.*