# EpiSwarm system architecture

Calibration is **UNCALIBRATED**. Independent validation is **BLOCKED**.

The authority workflow now accepts an aggregate area register into the existing Case File. It validates source control totals, records missing dimensions, and creates a persistent area-only sample. The existing reference workflow retains its source data and execution entry points.

```mermaid
flowchart LR
  A[Authority aggregate CSV] --> B[Case File population intake]
  B --> C[Verified register and provenance]
  C --> D[Sample manifest and area ID ranges]
  C --> E[Case review and readiness]
  R[Existing reference region packs] --> E
  E -->|Supported complete inputs| F[Hashed execution manifest]
  F --> G[RunRunner and LiveRun]
  G --> H[Atomic day journal]
  G --> I[Gemini transport and quota]
  H --> J[Simulation, Insights and Agents]
```

## Audit and decisions

| Component | Existing capability | Boundary |
|---|---|---|
| Upload and mapping | Generic upload attachments and a mapping helper | Attachment alone did not bind a canonical register. The dedicated aggregate intake now requires explicit columns and checks controls. |
| Population | Array-backed region-pack generator, demographic helpers and area apportionment | Pack generation can synthesize assumptions. Authority intake keeps missing attributes explicit and creates area assignments only. |
| Case and run identity | Case compiler, hashed execution snapshots and provider preflight | The Case File names a specific normalized authority register. Incomplete registers are rejected during run review. |
| Activity and mobility | Demographic trait and venue assignment in the existing population builder | A census total cannot establish household relationships, workplaces or daily schedules. The new dataset contract does not supply these attributes. |
| Results | Atomic day journal for eligible runs, archived telemetry and final results | Full decision-intent journaling and terminal publication across stores remain open. |
| Application | Case File, Simulation, Insights, Agents and Settings | Authority sample inspection lives in Case File. Simulation, Insights and Agents retain their run-based identities. |

The authority register is a local, aggregate-only data product. New data adapters should emit the same explicit controls and provenance contract. Optional category inputs can be validated independently, with their own denominators, geographic keys and reference periods. A future readiness review will need to identify exactly which assumptions or dependencies are required for the selected use case.

Refer to [Population data intake](POPULATION_DATA_PLATFORM.md), [Population sampling methodology](POPULATION_SAMPLING_METHODOLOGY.md), [Society and mobility assessment](SYNTHETIC_SOCIETY_AND_MOBILITY.md), [Run lifecycle and Gemini transport](INTEGRATED_RUN_LIFECYCLE.md), and [Validation and benchmarks](EPISWARM_VALIDATION_AND_BENCHMARKS.md) for the current contracts.
