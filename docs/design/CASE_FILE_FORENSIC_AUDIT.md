# EpiSwarm Case File and simulation audit

Audit date 6 December 2026. Scientific calibration is **UNCALIBRATED**. Independent validation is **BLOCKED**.

## A. Repository handover

The checkout is repair/r4 at 8ae750e, three commits ahead of its tracked origin/repair/r4. The index was empty. The commits immediately preceding this work cover the Studio redesign, route and HTTP fixes, component research and the Phase 5 preservation checkpoint. The incoming worktree also held edits to Case File manifests, reference-region files, the ledger, backend execution and provider code, UI and tests, plus untracked assets, datasets and archives. Git cannot attribute individual uncommitted hunks reliably. This pass adds a narrow launch guard, chart/readiness corrections, a regression test and this report. The protected job was inspected through the read-only job database and existing JSONL. Its frame hash was 5b8344f81e7bebdb990fe1c9167ba3d7e8d2c89d8ab354994e0b0c66407236e4.

## B. UI handover

The current blue landing page uses the upstream React Bits Star Border and a canvas globe. WorkspaceAtmosphere imports adapted Magic UI GridPattern and DotPattern. The workspace uses Radix controls, a shared run context, and the redesigned five-stage Case File. This pass keeps the layout. The main functional defects were unsupported readiness claims, implicit preflight on entry and differing population bases on the trajectory chart. Existing limitations include branch registration and restart recovery, a Case File URL that does not independently identify the selected case, and evidence panels that require an appropriate selected run for run-specific content.

## C. Execution architecture

```mermaid
flowchart LR
  A[CaseFile form] --> B[Section PUT and Case File JSON]
  B --> C[Case compiler and region file hashes]
  C --> D[POST runs/review and execution digest]
  D --> E[POST runs with reviewed digest]
  E --> P[Provider preflight and period estimates]
  P --> F[SQLite job and RunRunner]
  F --> G[Verify snapshot then build agents and run LiveRun]
  G --> H[Frames JSONL and checkpoint]
  G --> I[Packaged completion results]
  H --> J[Simulation REST and WebSocket]
  I --> K[Insights and Agents by job ID]
```

CaseFile queues section saves. CaseFileService compiles saved sections into area, age, venue and resource files where present. prepare_inputs captures validated effective disease, scenario and behaviour models plus checksums of the local pack files it copied. Create re-resolves and compares the reviewed digest before provider preflight and submit. RunRunner._prepare_session loads and checks the stored execution snapshot. The recent London digest and all seven individual file hashes recomputed successfully. The decision provider and external execution environment are still resolved at runtime. The runner uses one live trajectory. SimulationService.package_results can start additional replicates at completion with a narrower entry point. This is a separate execution path and its parity with live options is unverified.

Review does not certify empirical validity. Readiness is limited by what the compiler consumes. The case schema contains additional behaviour, healthcare, work and disease fields and uploaded evidence that are not fully transformed into engine inputs. Specific gaps in the observed London snapshot include omitted sourced contacts, commute OD, observations and policy timeline. The synthetic region output supplies household counts, age composition and default coordinates where the case does not supply them. Treat those fields as assumptions. Durable job restart and branch links remain unverified.

## D. Population reconciliation

The shipped reference template and the 33-row pack agree at 9,002,488. The region metadata and individual rows identify ONS Mid-2020 Population Estimates and the December 2020 LAD boundary source. The local saved London case and its run snapshot contain five slug-keyed rows totaling 1,470,000. The saved case retains the ONS attribution. The five selected ONS areas total 1,523,163, so the edited numbers cannot be obtained by filtering the source register alone. Inspection established that the five rows existed in the saved Case File and were copied by the compiler. The audit does not establish who entered each estimate or whether a file was involved in an earlier edit. The region dropdown updates the total without replacing the saved area register, explaining how a 9,002,488 label can coexist with a 1,470,000 register. Changing the total to match the five rows satisfies the compiler’s arithmetic check while leaving the provenance problem.

The agents are a synthetic sample. The raw simulator counted 50,000 agents. The compiled subset gives 29.4 configured residents per agent. The reference register would give 180.04976 at that scale. The ratio is descriptive and no validated expansion from raw chart counts has been established.

| Saved area ID | Saved population | ONS reference area | Reference population |
|---|---:|---|---:|
| camden | 270,000 | Camden | 279,516 |
| westminster | 260,000 | Westminster | 269,848 |
| lambeth | 320,000 | Lambeth | 321,813 |
| southwark | 310,000 | Southwark | 320,017 |
| tower_hamlets | 310,000 | Tower Hamlets | 331,969 |

Full reference register follows.

| ONS area ID | Area | Mid-2020 population |
|---|---|---:|
| E09000007 | Camden | 279,516 |
| E09000001 | City of London | 10,938 |
| E09000012 | Hackney | 280,941 |
| E09000013 | Hammersmith and Fulham | 183,544 |
| E09000014 | Haringey | 266,357 |
| E09000019 | Islington | 248,115 |
| E09000020 | Kensington and Chelsea | 156,864 |
| E09000022 | Lambeth | 321,813 |
| E09000023 | Lewisham | 305,309 |
| E09000025 | Newham | 355,266 |
| E09000028 | Southwark | 320,017 |
| E09000030 | Tower Hamlets | 331,969 |
| E09000032 | Wandsworth | 329,735 |
| E09000033 | Westminster | 269,848 |
| E09000002 | Barking and Dagenham | 214,107 |
| E09000003 | Barnet | 399,007 |
| E09000004 | Bexley | 249,301 |
| E09000005 | Brent | 327,753 |
| E09000006 | Bromley | 332,752 |
| E09000008 | Croydon | 388,563 |
| E09000009 | Ealing | 340,341 |
| E09000010 | Enfield | 333,587 |
| E09000011 | Greenwich | 289,034 |
| E09000015 | Harrow | 252,338 |
| E09000016 | Havering | 260,651 |
| E09000017 | Hillingdon | 309,014 |
| E09000018 | Hounslow | 271,767 |
| E09000021 | Kingston upon Thames | 179,142 |
| E09000024 | Merton | 206,453 |
| E09000026 | Redbridge | 305,658 |
| E09000027 | Richmond upon Thames | 198,141 |
| E09000029 | Sutton | 207,707 |
| E09000031 | Waltham Forest | 276,940 |

## E. Effective configuration for job_f4fa0ac39950

| Parameter | Saved case | Reviewed and compiled | Preflight | Job request | Runner evidence | Manifest |
|---|---|---|---|---|---|---|
| Identity | case_london_wave1 | Case digest 66f44b93291c73952b4241afb6b673bbe6ff22293568a061e477392715c1b73a | Reads reviewed mode | Same case and case digest | Region recorded as case-derived | Execution digest c1773dca158d7c08b1aff4a35b32da4e4f96aca62252ef89667f91451c3a5cf9 |
| Geography | reference_london label and five saved areas | Five areas, 1,470,000 | No independent geography check | reference_london identifier | Uses compiled area CSV | Verified area checksum |
| Disease | sars_cov_2_ancestral, R0 2.5, incubation 5.1, infectious duration 4.5 | Normalized disease with overrides | No disease assessment | Pack ID only | Verified effective snapshot input path | Disease model in inputs.json |
| Behaviour | Decision model | decision_model and default behaviour pack | Provider check, historical response absent | 500 deep agents, degradation false | Gemini source labels on frames | Request plus behaviour model, exact provider response count absent |
| Run scale | 50,000, 90 days, 3 replicates | 50,000 and 90 days | Estimate reads reviewed scale, horizon and requested replicates | Same values | One observed live trajectory | Three requested, no packaged output for this job |
| Initial conditions | Scenario selection baseline | Regional baseline strategy, seed 42 | No scientific assessment | baseline, seed 42 | Day 0 post-step has 24 infectious agents | Effective scenario recorded |
| Interventions | School closure and stay-at-home | Days 12 and 16 respectively, ending day 90 | No policy assessment | Referenced by snapshot | School closure appears on day 12 | Effective scenario recorded |
| Capacity and contacts | Configured hospital records | 2,440 acute, 226 ICU configured beds and generated venue CSV; sourced contacts and OD absent | No unit assessment | Referenced by snapshot | Bed values in frame metadata | File checksums |

The older job_acdf03722598 had no case ID or execution snapshot. Its archived figures cannot verify the newer 2.5 configuration. There is no final result manifest for the current London job. Parameter values above come from the verified input manifest. They do not constitute empirical estimates.

## F. Persisted simulation observations

No screenshot or browser URL established the selected run. The newest local London job matching the handover is job_f4fa0ac39950. SQLite recorded RUNNING at day 15. The last frame was also running and there was no packaged summary. A running row alone cannot prove a worker is alive. The 16 consecutive days 0–15 each account for exactly 50,000 agents. Raw infectious totals were 24, 16, 14, 10, 9, 9, 9, 8, 8, 6, 5, 2, 2, 2, 2, 3. Day 15 recorded 49,967 susceptible, 30 recovered, two symptomatic and one hospitalized. Zero deaths were recorded across those frames. The run had not reached extinction. The day-12 school closure appears in the frames. The day-16 measure lies outside the observation window. Session code applies scheduled measures on inclusive day bounds, recomputes layer controls daily, and takes the minimum scaling for overlapping measures on the same layer. Stringency is a model input.

The last London frame records 4,000 individual, 397,456 cohort and 4,513 cached decisions, with zero explicit rule and zero degraded. These are cumulative classifications of decisions. The logs and frame schema give no reliable distinct provider-call count or latency from the reported zero. The model string shown in the frame is the backend label. The separate protected older run has days 0–89, reconciles to 50,000, and reached zero exposed and infectious on day 40. Its final state was 71 recovered and one death. There is no basis to attribute that outcome causally to an intervention.

## G. Chart correctness

The chart reads persisted LiveDayFrame records. The infectious line uses the disease pack flags via active_infectious_agents, with an explicit eight-state compatibility path for old frames. Cumulative deaths use persisted cumulative deaths with a legacy death-state fallback. Both are raw counts, deaths on the right axis. Acute and ICU occupancy read hospital_status and are raw simulated counts on the left. Day 15 London occupancy is one acute and zero ICU. Missing days are null and smoothing is disabled. The chart previously drew the selected frame ICU capacity across all 90 days against raw agent counts and hardcoded a 50k axis label. Capacity now stays in separate labelled cards with no displayed occupancy percentages. The regional reference has no empirical capacity CSV. The five-row case produced its own resource CSV. The engine consumes configured resources, so scientific evaluation of resource capacity and the implied population basis remains open. Historical Insights capacity/utilization labels require a separate audit.

## H. Ranked causes

- Critical. The named London demo can compile a different area register from the historical template while retaining the original provenance. Launch now checks the saved compiled register against the reference.
- High. Review covers one live trajectory while multi-replicate packaging takes another path. The reviewed Case File launch now limits the demo to one replicate.
- High. Case compilation omits several inputs, including sourced contacts and observed outcomes for the inspected London job. The snapshot can faithfully freeze incomplete inputs.
- High. Chart previously compared nominal configured capacity with raw simulated occupancy. The display now names each quantity separately.
- Medium. Opening the Case File and the pack launch modal could trigger provider checks. The case now checks on launch and the pack modal supports user-initiated checks.
- Medium. Persisted RUNNING and the last frame can outlive the worker. No durable worker heartbeat or restart reconciliation for this particular job was verified.
- Low. Vite reports a large ECharts bundle. This is outside the pre-demo repair scope.

## I. Demo readiness

| Workflow | Status | Evidence |
|---|---|---|
| Sandbox Mini-City recorded replay | PASS | job_60dc5314de84, 14 persisted frames with 1,000 agents, completed in SQLite |
| New reviewed Sandbox launch | UNKNOWN | Input compiler and runner verified in temporary tests. A new UI launch was outside the audit boundary. |
| London historical demonstration | BLOCKED | Five edited borough rows, missing input provenance and no final output |
| Live Gemini demonstration | BLOCKED | Requires explicit quota authorization and an operator-triggered connection test |
| Independent validation and forecasting | BLOCKED | Phase 5 v4 evidence |

For the recorded replay, open Simulate, select job_60dc5314de84, scrub days 0–13, then use the same job ID in Insights or Agents. State explicitly that this is a synthetic demonstration with the run's original explicit Rule mode. Gemini mode is a separate provider-backed workflow. For a fresh operator-launched synthetic case, select Sandbox Mini-City, baseline, respiratory_generic, explicit None for a provider-free run, one replicate, 1,000 agents and 14 days. Check the review shows 10,000 configured residents across two areas, 10 residents per agent, a new digest and no launch blockers. Show the compiled timing and policy assumptions and nominal 80 acute and 16 ICU beds. Check completion and confirm the run identifier before presenting metrics. Exact counts from the existing Rule-mode replay apply only to that run.

## J. Minimal repairs and follow-up

| Files and function | Modification and test | Risk or dependency |
|---|---|---|
| run_inputs.py prepare_inputs and api/v2/live.py create_and_start_run | Report the represented population and check the named London demo register and one-trajectory scope before provider calls and submit. Regression test uses temporary case and input storage. | Existing saved snapshots retain their original hashes. A new review is required after schema or source changes. |
| CaseFile.tsx review and launch controls | Show the three population quantities and block both launch controls on server readiness errors. Provider check follows operator launch. Build and frontend suite verify integration. | Population-source repair and upload mapping require product and data decisions. |
| SimulateStage.tsx series and bed cards | Remove capacity overlay and occupancy ratios. Retain raw series and label configured capacities separately. Frontend suite and build cover chart compilation. | Historical capacity basis and Insights utilization remain unresolved. |
| runner.py and simulation.py | Follow-up must give additional replicates the exact live snapshot and independently tracked completion. Exercise with local provider tests before allowing reviewed multi-replicate cases. | Existing pack-mode replicates use a different runner path. |
| CaseFileService compiler and LiveRun resource loading | Follow-up should compare compiled resource and mobility file contracts to effective simulation inputs and document unknown values. | Requires approved source evidence. Never replace missing historical inputs with asserted observations. |

### Verification

The focused Python run passed 10 tests using a temporary job database. It covered the new London and replicate launch rejection, execution digest integrity, quota accounting, telemetry and checkpoint behavior. The existing HTTP TestClient review smoke test stalled in this environment. The direct handler regression passed. All 35 frontend tests passed and the production TypeScript/Vite build passed with the ECharts chunk-size warning. The six immutable predecessor hashes and the Phase 5 v4 protocol hash match the v4 validation card. No live Gemini preflight or newly submitted job was used for this audit. No files were staged.

For local startup from the project root, use python -m pip install -e ., npm.cmd --prefix web ci, npm.cmd --prefix web run build, and python -m uvicorn episwarm.api.main:app --host 127.0.0.1 --port 8000. Reuse the running instance when inspecting recorded jobs. JobManager startup can mark outstanding job rows interrupted, so starting a second instance against its database is unsuitable for rehearsal while a job is active.
