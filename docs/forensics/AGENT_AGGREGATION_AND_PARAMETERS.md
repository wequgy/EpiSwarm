# Agent Aggregation, Population Representation & Parameter Dictionary

**Scientific Calibration Status**: `UNCALIBRATED`  
**Independent Validation Status**: `BLOCKED`  
**Audit Date**: 2026-12-06  

---

## 1. Synthetic Population Representation (`PopulationSoA`)

In `src/episwarm/population/build.py`, EpiSwarm represents the synthetic population as a **Structure-of-Arrays (SoA)** (`PopulationSoA`) of length $N_{\text{agents}} = \text{scale\_agents}$ (`50,000` in `job_1045f0174eb1`).

### 1.1 Scaling & Sampling Ratio
- `sampling_ratio` = $\frac{\sum_a P_a}{N_{\text{agents}}}$, where $P_a$ is the source population of area $a$ in `region/areas.csv`.
- For `job_1045f0174eb1`:
  - Frozen `region/areas.csv` contains **5 areas** (`camden`: 270,000; `westminster`: 260,000; `lambeth`: 320,000; `southwark`: 310,000; `tower_hamlets`: 310,000) summing to **1,470,000** residents.
  - `scale_agents = 50,000` $\implies$ `sampling_ratio = 29.4` source residents per synthetic agent.
- For the full 33-borough ONS mid-2020 Greater London reference pack (`9,002,488` residents) at `50,000` agents, `sampling_ratio = 180.04976`.
- **Important**: Contact and state-transition computations in `SimulationSession` operate on individual synthetic records (`N = 50,000`) rather than re-weighting internal force-of-infection by `sampling_ratio`.

### 1.2 Agent-Level vs. Cohort-Level Behavioral Aggregation
1. **Deep Agents (`llm_deep_agents = 500`)**:
   - Sampled subset of `500` agents (`ckpt.deep_agents`, length `500`).
   - Each deep agent is evaluated individually via `GeminiDecisionClient.make_decisions(...)` across `4` questions (`workplace_attendance`, `market_visits`, `wear_mask`, `isolate_symptomatic`), logged to `decisions/day_<d>.jsonl`.
2. **Cohort Agents (Remaining `49,500` agents)**:
   - Grouped by `(area_idx, age_band, risk_band, active_measures_key)`.
   - Cohort-level `DecisionResult.probabilities` are queried once per cohort key, optionally distorted by `_distort_probs_by_rumor(...)` (`src/episwarm/engine/session.py:558-595`), and **multinomially sampled** across individual cohort members.
   - All `25` Day-0 seed agents in `job_1045f0174eb1` belonged to the cohort tier (`seed_rows_in_log = 0`).

---

## 2. Force-of-Infection & Transmission Mathematics (`src/episwarm/engine/infection.py`)

### 2.1 Daily State Ordering (`SimulationSession._step_one_day`, `src/episwarm/engine/session.py`)
Each simulated day executes in strict sequential order:
1. **Step A**: Update active scenario interventions (`school_closure`, `stay_at_home`, etc.) and area risk bands.
2. **Step B (Behavioral Decisions)**: On Day 0, or whenever an area's risk band or active interventions change (and for newly symptomatic agents), evaluate behavioral decisions and update `agent_masking`, `agent_isolating`, `agent_work_scale`, `agent_community_scale`.
3. **Step C**: Compute rumor spread (`enable_rumor = True`) and compliance fatigue.
4. **Step D (Dwell Countdown & Progression)**: Decrement `dwell_remaining -= 1.0` for all non-terminal, non-S agents; agents with `dwell_remaining <= 0` transition via `CompiledStateGraph.resolve_next_state`. *(Consequence: Day-0 seeds drawing `dwell <= 1.0` exit `I_symp` to `R` on Day 0 before Step E runs.)*
5. **Step E (Infection)**: Compute layer force-of-infection $\lambda_i$ and sample new `S -> E` transitions.
6. **Step F**: Telemetry & `LiveDayFrame` emission.

### 2.2 Per-Agent Outward Infectious Load & Susceptibility
For an infectious agent $j$:
- Base relative infectiousness from `CompiledStateGraph` (`I_asymp = 0.55`, `I_symp = 1.0`).
- Outward mask attenuation: multiplied by `(1 - mask_outward_efficacy)` when `agent_masking[j] == True` (`mask_outward_efficacy = 0.5`).
- Overdispersion multiplier: multiplied by `individual_k[j]` drawn from $\text{Gamma}(\text{shape}=k, \text{scale}=1/k)$ with `overdispersion_k = 0.16` (so $\mathbb{E}[\text{individual\_k}] = 1.0$, $\text{Var} = 1/0.16 = 6.25$).
- Isolation & layer scales:
  - If `agent_isolating[j] == True`: workplace and community infectiousness are zeroed/attenuated while household infectiousness remains active.
  - Otherwise scaled by `agent_work_scale[j]` and `agent_community_scale[j]`.

For a susceptible agent $i$:
- `compliance_acquisition_reduction = 0.3 * compliance[i]` (where `compliance[i]` is drawn from `BehaviorPack` baseline).
- Daily infection probability (`evaluate_daily_infections`):
  $$P_i(\text{S} \to \text{E}) = 1 - \exp(-\lambda_{\text{eff}, i})$$
  where $\lambda_{\text{eff}, i} = \beta \cdot \text{susceptibility\_mult}_i \cdot (1 - \text{compliance\_acq\_red}_i) \cdot \sum_{\ell \in \{\text{home, work, school, community}\}} w_\ell \cdot \lambda_{\ell, i}$.

### 2.3 $\beta$ Calibration (`calibrate_beta_expectation`, `src/episwarm/engine/sim.py`)
- `calibrate_beta_expectation` uses Brent's method + a 2,000-trial Monte Carlo validation to solve $\beta$ such that `empirical_r0` matches `target_r0` (`2.5` $\to$ `calibrated_beta = 0.26119747462454707`, `empirical_r0 = 2.3635`).
- **Critical Structural Mismatch**: The calibration routine includes `compliance_acquisition_reduction`, but **excludes** behavioral masking (`mask_outward_efficacy = 0.5`), symptomatic isolation (`agent_isolating`), `agent_work_scale`, `agent_community_scale`, and `overdispersion_k`. Consequently, when behavior is active on Day 0 (`seeds_exempt_from_behavior = false`), effective $R_0$ drops immediately below `1.0`.

---

## 3. Disease & Scenario Parameter Dictionary (`job_1045f0174eb1`)

All parameters verified from `runs/_inputs/c1773dca158d7c08b1aff4a35b32da4e4f96aca62252ef89667f91451c3a5cf9/manifest.json`:

| Parameter | Value in `job_1045f0174eb1` | Source |
|---|---|---|
| `disease_id` | `sars_cov_2_ancestral` | `effective.disease` |
| `r0` | `2.5` | `effective.disease.transmission.r0` |
| `overdispersion_k` | `0.16` | `effective.disease.transmission.overdispersion_k` |
| `E -> I_asymp / I_symp` | `0.25 / 0.75`, `Gamma(mean=5.1d, sd=2.3d)` | `effective.disease` |
| `I_asymp -> R` | `Gamma(mean=4.5d, sd=2.0d)`, `rel_inf=0.55` | `effective.disease` |
| `I_symp -> H / R` | `0.045 / 0.955`, `Gamma(mean=4.5d, sd=2.5d)`, `rel_inf=1.0` | `effective.disease` |
| `H -> ICU / R / D` | `0.17 / 0.75 / 0.08` | `effective.disease` |
| `ICU -> D / R` | `0.42 / 0.58` | `effective.disease` |
| `seeding.initial_cases_per_area` | `25` total (`seeded_state = "I_symp"`) | `effective.scenario.seeding` |
| `seeding.seeds_exempt_from_behavior` | `false` | `effective.scenario.seeding` |
| `interventions[0]` | `school_closure`, target `ALL`, Days `12–90`, stringency `0.9` | `effective.scenario.interventions` |
| `interventions[1]` | `stay_at_home`, target `ALL`, Days `16–90`, stringency `0.85` | `effective.scenario.interventions` |
| `scale_agents` / `horizon_days` | `50,000` / `90` | `effective.scenario` |
| `n_replicates` / `random_seed` | `3` / `42` | `JobRecord` |
