# Scalable population representation in EpiSwarm

The recommended supported representation is the existing area-proportional synthetic sample with an independently recorded source denominator. A scalable epidemic execution architecture has not been selected. The measurements here concern population materialization and inspection.

## Existing implementation

The execution review writes a content-addressed manifest and hashes the effective pack files. The runner verifies the configuration before allocating an array-backed synthetic population. The app previously exposed the population contract in Case File review, with no common population view in the run workspaces. The run-state endpoint now reads population metadata from the run's hashed manifest for active and archived jobs. Simulation, Insights and Agents show it through one component keyed by run ID. Old or damaged manifests show unavailable metadata. An archived status query verifies the manifest bytes; full pack verification still happens when loading execution inputs.

```mermaid
flowchart LR
    A[Source register and age marginals] --> B[Case review]
    B --> C[Hashed execution manifest]
    C --> D[Runner verifies execution inputs]
    D --> E[Synthetic population arrays]
    C --> F[Run state population metadata]
    F --> G[Simulation]
    F --> H[Insights]
    F --> I[Agents]
    E --> J[Persisted frame counts]
    J --> G
```

## Representation choices

| Representation | What it supports | Limitation |
|---|---|---|
| Full individual arrays | A distinct computational record per source resident, subject to demographic generation assumptions | Memory grows with records. No linked individual source population is available. |
| Proportional or stratified sample | Small synthetic rosters and reliable area coverage | Marginal population fit alone leaves individual relationships and joint strata uncertain. |
| Household sample | Household composition analysis where reliable household-level marginals exist | The current register uses derived counts and provides no household roster. |
| Aggregate borough-age counts | Compact storage for population and available demographic marginals | Individual records and individual decision histories are outside that representation. |
| Hybrid | Aggregate views alongside sampled synthetic residents for inspection | Aggregates and sample records need independent provenance and semantics. |

Population arrays scale linearly with sample size. The measured retained arrays occupy approximately 83 bytes per record. That excludes temporary allocations, Python and library overhead, exchanges with providers, relationship structures, simulation trajectories and checkpoints. At 9,002,488 records the retained arrays measured 712.59 MiB and process peak measured 1,045.86 MiB during construction. The existing generator executes across the source area table, typically with far fewer areas than sampled records. Existing session contact inputs mix observed and assumed sources. There is no evidence that a larger roster improves contact realism or that every resident is represented independently in behaviour estimates.

## Decision, execution and reporting boundaries

Provider-backed deep and cohort decisions are already supported in the system. Neither population construction nor any benchmark in this report creates a decision session. Propagating a larger representative population through the provider workload requires separate validation of context equivalence, request accounting, token reconciliation and outage recovery. The snapshot's average sampling ratio is a descriptive denominator. Charts must not multiply raw trajectories by it to claim resident-level effects. Public-health preparedness analysis can instead use sourced capacity and externally supplied demand scenarios. Calibration remains UNCALIBRATED and independent validation remains BLOCKED.
