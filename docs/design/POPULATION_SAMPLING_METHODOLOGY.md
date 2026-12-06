# Population sampling methodology

The source register is the original ONS mid-2020 workbook as reconciled in [the population preflight](GREATER_LONDON_POPULATION_PREFLIGHT.md). It contains 9,002,488 residents across 33 areas. The source geography, used input register and computational sample are separately inspectable. A saved case can represent a different set of rows and still reference the same base pack identifier. Run views use only the population fields retained in that run's manifest.

The simulation generator allocates records proportionally to the area register and uses the largest-remainder method to reach the exact requested sample count. It draws ages from available area-age marginal distributions. The London simulation table contains four age bands with sex combined. Household counts in the register are derived, while the simulation generator synthesizes household records. Its average ratio is the sum of residents divided by the number of synthetic records and gives no justification for expanding case counts or care demand.

The separate authority pathway can allocate an inspectable demographic register using explicit area-age or area-age-sex counts. The [reconstruction methodology](POPULATION_RECONSTRUCTION_METHODOLOGY.md) describes its source controls and validation.

Population benchmarks report the number of covered areas, source totals and the maximum absolute difference between source and sample area shares. These measure coverage and apportionment quality. They cannot establish household, contact or behavioural fidelity. Regression tests check manifest integrity, active and archived population metadata agreement, and unavailable metadata after manifest tampering.
