# Greater London population and preparedness preflight

**Dataset audit passed. Weighted outcome estimates remain unverified.** Calibration is **UNCALIBRATED** and independent validation is **BLOCKED**. This report concerns the full reference geography and the population generator. No epidemic or live-provider run was submitted.

## Source population

The local ONS workbook, sheet MYE2 – Persons, contains 33 Greater London local authorities, including the City of London. All 33 area identifiers, names and all-age resident estimates match the loaded reference register. The workbook and pack each sum to 9,002,488 residents. These are mid-2020 estimates. The workbook's SHA-256 is fa1e002320e8aa93957f989c2c39b649b27e46b45e24c10c506779f88aaa77c7. The comparison read the workbook and the existing reference CSVs directly. [ONS mid-2020 release](https://www.ons.gov.uk/releases/populationestimatesfortheukenglandandwalesscotlandandnorthernirelandmid2020)

The source workbook also reconciles with all 132 records in age_structure.csv. There are four age bands per area and the maximum difference in a share is about 0.00000050, consistent with rounding to six decimal places. Every row in that table is labelled sex=all. Sex-specific or joint household, occupation and age distributions have not been established from this pack. The pack metadata identifies household totals as derived and venue data as missing. The earlier five-area saved London case remains separate.

The **Source area register** in Case File → Geography & Population shows all area names, IDs and counts, the total and reference year, and the shared source citation where present. The review panel continues to display the compiled case population and the synthetic sample separately. The API returns an unavailable register with no numeric total when input is unreadable, empty, malformed or has duplicate IDs.

## Population representation

A single local population-only check built 50,000 synthetic records covering all 33 areas. The smallest area received 61 records and the largest 2,216. Runtime for construction was approximately 0.77 seconds elapsed and 0.55 CPU seconds on this machine. This excludes all simulation stepping and provider work.

The generator apportions agents to areas in proportion to the reference population, then samples age within each area. Citywide there are 180.04976 source residents per synthetic record on average. After rounding, the arithmetic area population-to-sample ratios ranged from 179.31 to 180.12. These are descriptive ratios. No outcome or care-demand totals were expanded by them. The engine has one population sampling ratio and its contact and state computations operate on individual synthetic records. Distinct weights with evidence-backed joint strata and reconciled outcome accounting have not been demonstrated. New population-level estimates would require separately verified denominators, representation error and invariance checks. The reference age table by itself cannot support precise estimation by occupation, household composition or sex.

## Preparedness and verification readiness

| Item | Finding |
|---|---|
| Full 33-area register | Passed against the local ONS workbook row by row. |
| 50,000-record population build | Passed with all areas represented. This validates geographic sample coverage. |
| Weighted outcome accounting | Unverified. The project-wide sampling ratio is insufficient evidence. |
| Empirical London hospital and ICU capacity | Missing from the reference pack. Historical admissions or occupancy records describe activity. A capacity comparison needs sourced staffed-bed supply from a compatible time period and geography, with consistent denominators. |
| Case and pack parity | The named historical case remains blocked when its saved register differs from the pack. The compiler does not currently retain all reference files. |
| Decision provider and actual quota | Unmeasured. The gateway has local quota reservations and usage reconciliation where metadata is available. The estimator assumes 1,000 questions per request, while the observed client default splits at 80. Request totals depend on actual batching, context reuse, retries and tokens. Existing estimate fields should not serve as an approval budget. |
| Forecasting | Phase 5 evidence continues to indicate insufficient calibration and blocked independent validation. |

The existing controls for pause, recovery and pinned execution inputs remain relevant to an independently configured provider test. Verified operational readiness would require measured provider telemetry and reproducible restarts. Public-health readiness work can assess bed demand and intervention logistics against externally supplied aggregate scenarios without identifying effective real-world pathogen seeding or optimizing spread.

