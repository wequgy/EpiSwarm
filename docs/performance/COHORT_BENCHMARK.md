# EpiSwarm Studio — Cohort Scalability & Runtime Benchmark

Measured on `repair/r4` using `RunRunner` (`example_synthetic`, `scenario_id="baseline"`, `behavior_mode="rule"`, `horizon_days=90`, `seed=42`, isolated temporary storage, zero real Gemini quota consumed).

| Scale (Agents) | Horizon | Prep Time (s) | 90-Day Sim Time (s) | Total Wall Time (s) | Mean Step (ms/day) | Peak Traced Python Mem (MiB) |
|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 90 days | 1.753 | 11.729 | 13.482 | 130.33 | 7.72 |
| 10,000 | 90 days | 2.455 | 10.399 | 12.854 | 115.55 | 11.31 |
| 50,000 | 90 days | 10.059 | 18.340 | 28.399 | 203.78 | 52.64 |

## Notes
- `sim_90d_sec` includes full daily `LiveRun.step(90)` execution and `LiveDayFrame` construction.
- Memory figures reflect Python `tracemalloc` peak traced allocations during session preparation and 90-day stepping.
