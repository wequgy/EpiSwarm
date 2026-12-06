# Population materialization benchmarks

Run from the project root with the project's Python dependencies installed.

```powershell
python scripts/benchmark_population.py --region regions/reference_london
```

Windows 10 build 26300, 12 logical CPUs, 15.65 GiB RAM, seed 42. Single sequential process. Peak working set is cumulative up to each row. It includes the interpreter and imported libraries. Array memory is the sum of retained top-level NumPy arrays for the generated population.

| Computational records | Build wall seconds | CPU seconds | Retained arrays MiB | Peak process MiB | Areas |
|---:|---:|---:|---:|---:|---:|
| 50,000 | 0.324 | 0.328 | 3.96 | 101.31 | 33 |
| 100,000 | 0.406 | 0.391 | 7.92 | 108.43 | 33 |
| 250,000 | 0.648 | 0.656 | 19.79 | 128.38 | 33 |
| 500,000 | 1.214 | 1.188 | 39.58 | 156.21 | 33 |
| 1,000,000 | 2.317 | 2.266 | 79.15 | 208.49 | 33 |

A separate process initialized 9,002,488 synthetic records in 32.373 wall seconds and 27.891 CPU seconds. Retained arrays were 712.59 MiB and peak working set was 1,045.86 MiB. All 33 area counts matched their source resident counts exactly. To repeat this separate measurement:

```powershell
python scripts/benchmark_population.py --region regions/reference_london --sizes 9002488
```

Maximum area allocation error was about 0.001125 percentage points at 50,000 and 0.000052 at 1 million. The same 9,002,488-resident denominator applies throughout. This verifies the geographic allocation only. A single run per size cannot determine runtime variability or an operating size for epidemiological simulation. All sizes above the existing public launch limit are direct population-initialization measurements, not supported launch configurations.

No contact processing, disease transitions, longitudinal aggregation, checkpoint I/O or Gemini requests were benchmarked. No 90-day or outcome-convergence results are available. A 50,000-record sample is sufficient to show every area in the existing population explorer at this resolution. Higher counts reduced allocation rounding while increasing memory. No evidence justifies increasing production limits on the basis of these measurements alone.

Verification passed for nine focused Python tests, all 35 frontend tests and the TypeScript/Vite build. The existing HTTP smoke case was omitted from the focused Python run because it previously stalled in this environment. The new run-state regression exercises the handlers directly with a temporary job database. No protected job or provider session was used.
