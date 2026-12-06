# EpiSwarm validation and benchmarks

**UNCALIBRATED** and independent validation **BLOCKED** remain the scientific statuses. Authority intake tests use synthetic aggregate data. They cover column mapping, duplicate identifiers, integer counts, discrepancies with declared totals, malformed rows, rejected writes, immutable dataset revisions, sample allocation and readiness. The lifecycle and regional verification reports remain responsible for their respective claims.

A local read-only reference check used the same 33-area Greater London CSV and a declared total of 9,002,488. The new intake accepted all 33 rows and reconciled the total. Timing used medians of 100 validations and 20 allocations. Persistence used temporary local storage. The allocator timings exclude disk writes.

| Operation | Median | Stored allocation |
|---|---:|---:|
| Normalize and reconcile 33 areas | 0.734 ms | Not measured |
| Allocate 50,000 area-only identifiers | 0.042 ms | 2,271 bytes |
| Allocate 9,002,488 area-only identifiers | 0.023 ms | 2,409 bytes |

The representation stores one range per area, so its size is driven by the number of areas, with small variation from integer formatting. These numbers do not measure full individual materialization, households, activity, interactions, provider usage or simulation. The existing generator benchmarks cover materialization separately. [Population initialization benchmarks](POPULATION_SIMULATION_BENCHMARKS.md) · [Source verification](GREATER_LONDON_POPULATION_PREFLIGHT.md)

The attempted in-process HTTP test stalled in the host test environment. An isolated localhost HTTP server using the real Case File router and a temporary case directory subsequently returned 200 for multipart upload, sample creation, and sample retrieval. The stored result reconciled 1,000 source residents and allocated 17 synthetic IDs as seven and ten across the two areas. The focused Python suite passed 22 checks with two older HTTP tests deselected. All 35 frontend tests and the production TypeScript/Vite build passed. Browser submission through the production server, additional demographic categories, and a bounded provider-backed simulation remain unverified.
