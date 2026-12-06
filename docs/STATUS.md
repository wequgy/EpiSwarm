# EpiSwarm Studio: Audit & Status (`docs/STATUS.md`)

This audit records the factual implementation status of all requirements across the framework specification, user additions, and roadmap phases. In adherence to our **Evidence Before Claims** rule, every status is grounded in reproducible command outputs.

---

## 1. Explicit Status of Key Requested Capabilities

| Capability | Status | Current Code Location | Test Coverage | Evidence & Audit Assessment |
|---|---|---|---|---|
| **1. Outbreak Takeoff & Calibration (D1, D2)** | **VERIFIED** | `src/episwarm/engine/sim.py` | `tests/test_final_size_phase15.py` | Brent root-finding analytical expectation calibration agrees within 8.8% across 5k-100k; empirical R0 matches target 2.50 within ±0.05. Monotonic attack rates (0.8 -> 5.3%, 2.5 -> 80.0%, 3.0 -> 85.2%). Final size on homogeneous SIR: 89.5% (target 89±3%). |
| **2. Age-Structured Prem Mixing (D5)** | **VERIFIED** | `src/episwarm/engine/infection.py`, `src/episwarm/engine/contacts.py` | `tests/test_final_size_phase15.py` | Vectorized `np.bincount` on `(venue_id * n_bands + age_band)`. Symmetrized Prem contact matrices distribute expected daily contacts by age. |
| **3. Paired Replicate Cross-Validation (D8)** | **VERIFIED** | `tests/test_meta_crossval_phase13.py` | `tests/test_meta_crossval_phase13.py` | 30 paired replicates with common random seeds directly comparing micro-agent engine and meta engine peak day, peak height, and attack rate with 95% CIs. |
| **4. Valid Scale Benchmark (D9, D10)** | **VERIFIED** | `scripts/benchmark.py` | `scripts/benchmark.py` | Evaluated on real epidemics that take off (attack rates 54.1% - 82.3%). Dependencies (`psutil`, `igraph`, `leidenalg`) declared in `pyproject.toml`. Prompts moved to `docs/prompts/`. |
| **5. Rumor & Misinformation Layer (D3)** | **VERIFIED (Phase 16)** | `src/episwarm/behavior/network.py`, `src/episwarm/behavior/rumor.py` | `tests/test_rumor_compliance_phase11.py`, `tests/test_behavior_phase16.py` | Behavioral distortion network and rumor updates wired directly into agent simulation loop; verified belief-to-compliance distortion and counterfactual reach analysis. |
| **6. Dynamic Compliance Model (D3)** | **VERIFIED (Phase 16)** | `src/episwarm/behavior/compliance.py` | `tests/test_rumor_compliance_phase11.py`, `tests/test_behavior_phase16.py` | Dynamic compliance calculation and individual logit decision model (`hierarchical.py`) operational with trait monotonicity and financial buffer effects. |
| **7. Area-Targeted Interventions (D4)** | **VERIFIED (Phase 16)** | `src/episwarm/engine/sim.py` | `tests/test_behavior_phase16.py` | Multi-tier area-targeted and venue-specific layer scalings verified in simulation loop. |
| **8. Healthcare Overflow Accounting (D6)** | **VERIFIED (Phase 16)** | `src/episwarm/engine/resources.py` | `tests/test_behavior_phase16.py` | Paired counterfactual run and state transition counting replaces static heuristics; attributable excess mortality accurately accounted. |
| **9. LLM Advisor Agent (D7)** | **VERIFIED (Phase 16)** | `src/episwarm/advisor/agent.py` | `tests/test_advisor_optimizer_phase6.py`, `tests/test_behavior_phase16.py` | Gemini function calling with deterministic NSGA-II search fallback active and verified. |
| **10. Sanitation & Environment Inputs** | **IMPLEMENTED** | `src/episwarm/engine/infection.py`, `regions/example_synthetic/environment.csv` | `tests/test_core_model_phase10.py` | `environment.csv` schema and `environment_modifiers` implemented. Household transmission scales with `persons_per_room` crowding. Verified in Phase 10 suite. |
| **11. Disease-Specific Vulnerability Factors** | **IMPLEMENTED** | `src/episwarm/packs/disease.py`, `src/episwarm/population/build.py` | `tests/test_core_model_phase10.py` | `VulnerabilityFactor` schemas, `risk_factors.csv` contract, uint32 bitmasks, and logit-scale odds ratios ($	ext{logit}(p') = 	ext{logit}(p) + \log(	ext{OR})$) fully operational. |
| **12. Individual-Factor Outcomes for Unserved Patients** | **IMPLEMENTED** | `src/episwarm/engine/resources.py` | `tests/test_core_model_phase10.py` | Spec 6.3 multi-factor formula ($	heta_0, 	heta_{	ext{sev}}, 	heta_{	ext{care}}, 	heta_{	ext{sup}}, 	heta_{	ext{alt}}, 	heta_{	ext{delay}}$) verified: $	heta_0 = 0 \implies$ unserved equals served. |
| **13. Per-Agent Life Histories & Routines** | **IMPLEMENTED** | `src/episwarm/population/build.py` | `tests/test_core_model_phase10.py` | `PopulationSoA` stores structured facts (`income_band`, `household_role`, `caregiver`, `financial_buffer`, `past_bereavement`, `routine_template`, `pref_market_id`, `pref_leisure_id`, `self_care`, `support`). Showcase biographies generated with `[GENERATED NARRATIVE - SYNTHETIC DATA ONLY]`. |
| **14. Resource What-If & Generic Resources** | **IMPLEMENTED** | `src/episwarm/engine/resources.py`, `src/episwarm/analysis/resource_whatif.py`, `src/episwarm/analysis/marginal_value.py` | `tests/test_resource_whatif_phase12.py` | Zero instances of "oxygen" in `src/`. `resources.csv` contract, `ResourceAddAction` with `upper_cap_of_extra` bounds, paired-seed delta reports with 95% CI, diminishing returns curves. |
| **15. Social-Space Venues** | **IMPLEMENTED** | `src/episwarm/population/venues.py` | `tests/test_core_model_phase10.py` | Instantiates discrete school, workplace, market, leisure, and worship venues. Assigns persistent preferred market and leisure venues per agent for tie stability across days. |
| **16. Libin Metapopulation Engine (`engine_meta`)** | **IMPLEMENTED** | `src/episwarm/engine/meta.py` | `tests/test_meta_crossval_phase13.py` | Spec 11 & Libin et al. (2020) age-structured SEIR with Binomial chain intra-patch and non-homogeneous Poisson arrival inter-patch via Algorithm 2 time-scale transformation. Dynamically fits $\mu = \log(R_0) \cdot s$. |
| **17. Leiden / Commuting Communities** | **IMPLEMENTED** | `src/episwarm/analysis/communities.py` | `tests/test_meta_crossval_phase13.py` | Modularity clustering over commuting flux graph with NetworkX modularity fallback. Evaluates bootstrap robustness ($ARI \ge 0.70$) and clusters areas into $\le 10$ policy groups. |
| **18. Exhaustive Policy Ground Truth Search** | **IMPLEMENTED** | `src/episwarm/optimize/ground_truth.py` | `tests/test_meta_crossval_phase13.py` | Spec 12.2: Enumerates all $2^W$ binary schedules on deterministic meta engine to discover exact global optima; benchmarks Heuristic Advisor and Optuna NSGA-II/TPE arms against it. |
| **19. Empirical Validation & Real Regional Data** | **STAGE A1 VERIFIED (UNCALIBRATED)** | `regions/reference_london/`, `docs/validation/CONVERGENCE_REPORT.md` | `tests/test_validation_coherence.py`, `tests/test_reference_london_phase27.py` | Multi-scale convergence study completed (5k to 200k agents, min stable resolution 50k). Verified data-driven inputs (`policy_timeline.csv`, `policy_mapping.yaml`, empirical borough seeding). Status strictly computed from targets (`UNCALIBRATED` with 0/3 targets passed). |
| **20. Automated Integrity Scanner** | **VERIFIED (Phase 25)** | `scripts/integrity_scan.py` | `tests/test_integrity_scan.py` | Scans for unverified `status: real` records, fabricated logic/random generators in validation scripts, and report verdict contradictions. Wired into CI. |

---

## 2. Core Framework Requirements Matrix

| Requirement | Status | Implementation File | Verification Test | Real Command Evidence & Result |
|---|---|---|---|---|
| **Pydantic Pack Schemas** | **IMPLEMENTED** | `src/episwarm/packs/*.py` | `tests/test_packs_phase0.py` | `pytest tests/test_packs_phase0.py` -> 9 passed |
| **Generality Rule (No place/disease names in src/)** | **IMPLEMENTED** | `tests/test_core_model_phase10.py` | `test_grep_no_forbidden_resource_or_disease_names_in_src` | `pytest tests/test_core_model_phase10.py` -> PASSED (0 hardcoded strings) |
| **Structure-of-Arrays (NumPy)** | **IMPLEMENTED** | `src/episwarm/population/build.py` | `tests/test_population_phase1.py` | 500,000 agents in 21.5 MB array memory |
| **Iterative Proportional Fitting (IPF)** | **IMPLEMENTED** | `src/episwarm/population/ipf.py` | `test_ipf_convergence_2d` | `pytest tests/test_population_phase1.py` -> PASSED (tol < 1e-5) |
| **Household Adult Guarantee** | **IMPLEMENTED** | `src/episwarm/population/households.py` | `test_household_adult_invariant` | 100% households have $\ge 1$ adult |
| **Next-Gen Matrix Spectral Radius Υ(M)** | **IMPLEMENTED** | `src/episwarm/engine/contacts.py` | `test_spectral_radius_and_beta_analytical` | $R_0 = \frac{\beta}{\gamma}\Upsilon(M)$ verified |
| **Layered Infection (`numpy.bincount`)** | **IMPLEMENTED** | `src/episwarm/engine/infection.py` | `test_population_conservation_invariant` | Vectorized age-structured Prem mixing in venues |
| **Spatial Gravity Commute Flux** | **IMPLEMENTED** | `src/episwarm/population/venues.py` | `tests/test_population_phase1.py` | Libin et al. (2020) gravity impedance $T_{ij} \propto P_j / d_{ij}^\alpha$ |
| **Spatial Spread Matrix** | **IMPLEMENTED** | `src/episwarm/analysis/spread_matrix.py` | `test_spread_matrix_computation` | Mean arrival days & hit order computed |
| **Demographic & Geographic Equity** | **IMPLEMENTED** | `src/episwarm/analysis/equity.py` | `test_equity_evaluation` | Area and age attack rate disparity gaps |
| **Decision Cache (SQLite)** | **IMPLEMENTED** | `src/episwarm/behavior/cache.py` | `test_decision_cache_persistence` | Keyed by (bucket, situation, question) |
| **Free Local Logprob Policy** | **IMPLEMENTED** | `src/episwarm/behavior/policy_local.py` | `tests/test_policy_local.py` | Top logprobs over single-token labels with order-shuffling |
| **Advisor Agent** | **IMPLEMENTED** | `src/episwarm/advisor/agent.py` | `test_advisor_toolkit_and_agent` | Generates Pydantic `Recommendation` with fallback |
| **NSGA-II Multi-Objective Search** | **IMPLEMENTED** | `src/episwarm/optimize/search.py` | `test_optuna_nsga2_search` | Optuna Pareto front (deaths vs cost) |
| **Three-Arm Comparison** | **IMPLEMENTED** | `src/episwarm/optimize/comparison.py` | `test_three_arm_comparison` | Advisor vs Search vs Combined vs Brute Force |
| **Streamlit Studio App** | **IMPLEMENTED** | `src/episwarm/app/streamlit_app.py` | `test_streamlit_studio_all_steps_headless` | `pytest tests/test_app_headless.py` -> PASSED (AppTest 0 errors) |
| **Observed Data Calibration** | **IMPLEMENTED** | `src/episwarm/analysis/calibration.py` | `test_calibration_honesty_rule` | Enforces UNCALIBRATED label without empirical data |
| **Sensitivity Analysis** | **IMPLEMENTED** | `src/episwarm/analysis/sensitivity.py` | `test_mu_calibration_fit`, `test_resource_whatif_phase12.py` | OAT sensitivity sweeps over $R_0, \theta_{\text{care}}, \theta_{\text{delay}}$, rumor credibility |
| **Validation Coherence & Status** | **IMPLEMENTED** | `src/episwarm/evidence/validation_controls.py` | `tests/test_validation_coherence.py` | Status strictly computed from targets (0 passed -> UNCALIBRATED) |

---

## 3. Real Test & Benchmark Evidence

### 3.1 Test Suite Summary Line
- **Test Files**: 69 test files (`test_adversarial_audit_phase34.py`, `test_advisor_optimizer_phase6.py`, `test_advisor_v3.py`, `test_agent_decisions_tc.py`, `test_ai_gemini_decision.py`, `test_analysis_phase5.py`, `test_api_phase24.py`, `test_api_v1_contract.py`, `test_app_calibration_phase7_8.py`, `test_bayesian_calibration_phase3.py`, `test_behavior_comix_phase30.py`, `test_behavior_hierarchical_phase23.py`, `test_behavior_phase16.py`, `test_behavior_phase4.py`, `test_behavior_v3.py`, `test_benchmark_regression.py`, `test_case_file_s2.py`, `test_core_model_phase10.py`, `test_engine_phase2.py`, `test_evidence_infrastructure_phase26.py`, `test_final_size_phase15.py`, `test_generality_phase17.py`, `test_healthcare_phase3.py`, `test_healthcare_validation_phase31.py`, `test_held_out_wave2_phase32.py`, `test_held_out_wave3_phase6.py`, `test_insights_decision_support_te.py`, `test_insights_no_fabrication.py`, `test_integrity_scan.py`, `test_integrity_scan_r3.py`, `test_live_frame_truthfulness.py`, `test_live_run_s1.py`, `test_live_simulation_tb.py`, `test_live_ws_full_run.py`, `test_llm_no_silent_fallback.py`, `test_meta_crossval_phase13.py`, `test_midrun_backend_error.py`, `test_network_and_generality_phase2.py`, `test_no_hardcoded_telemetry.py`, `test_observation_phase18.py`, `test_packs_phase0.py`, `test_parallel_scaling.py`, `test_pause_resume_history.py`, `test_performance_tg.py`, `test_phase3b_healthcare_correctness.py`, `test_phase5_case_file_compiler.py`, `test_phase8_engine_truth.py`, `test_policy_local.py`, `test_population_agent_explorer_td.py`, `test_population_fidelity.py`, `test_population_phase1.py`, `test_preflight.py`, `test_r6a_no_silent_pack_fallback.py`, `test_r6b_behavior_effects_and_rumors.py`, `test_r6c_explicit_behavior_and_seeding.py`, `test_r6d_llm_stratification_and_errors.py`, `test_r6e_telemetry_honesty.py`, `test_r6f_lifecycle_and_hygiene.py`, `test_reference_london_phase27.py`, `test_resource_whatif_phase12.py`, `test_rumor_compliance_phase11.py`, `test_single_engine_per_run.py`, `test_spatial_validation_phase29.py`, `test_step_equals_batch.py`, `test_system_hardware.py`, `test_truth_and_plumbing_ta.py`, `test_ui_playwright_smoke.py`, `test_validation_coherence.py`, `test_validation_honesty_tf.py`).
- **Results**: **283 passed**, 0 failed, 0 errors in 409.79s.
- **Integrity Status**: Automated scanner reports **0 violations** in active tree; 32 violations quarantined.

### 3.2 Live Scale & Execution Benchmarks
All runs executed live using `scenarios/baseline.yaml` (`behavior_mode: none`), epidemic take-off guaranteed ($R_0 = 2.50$, overdispersion $k = 1000.0$):

| scale | horizon | attack_rate | t_pop_sec | t_sim_sec | total_sec | ms_per_day | peak_ram_mb |
|---|---|---|---|---|---|---|---|
| 5,000 | 45 | 79.66% | 0.06 | 0.21 | 0.28 | 4.7 | 131.9 |
| 50,000 | 45 | 74.14% | 0.1 | 1.17 | 1.26 | 25.9 | 147.6 |
| 100,000 | 45 | 78.06% | 0.15 | 2.38 | 2.53 | 52.9 | 165.0 |
| 500,000 | 45 | 76.46% | 0.7 | 11.72 | 12.42 | 260.4 | 286.2 |

---

## 4. Phase 25 Integrity & Quarantine Log

Per the Third Independent Audit (November 2026), the following integrity rectifications were enacted:
1. **Quarantine of Fabricated Artifacts**: Moved `regions/london/`, `docs/validation/VALIDATION_REPORT.md`, `VALIDATION_CARD.json`, `HELD_OUT_LOG.jsonl`, `BEHAVIOR_MODEL_REPORT.md`, `ABLATION_REPORT.md`, `scripts/build_london_pack.py`, `scripts/run_validation_protocol.py`, and `tests/test_london_pack_phase20.py` to `quarantine/`.
2. **Honest Default Status**: Replaced all claims of `PARTIALLY_VALIDATED` or `VALIDATED` with `UNCALIBRATED`.
3. **Automated Scanner in CI**: Added `scripts/integrity_scan.py` and `tests/test_integrity_scan.py`, integrated into `.github/workflows/ci.yml`.
4. **Declared Dependencies**: Added `fastapi`, `uvicorn`, `httpx` to `pyproject.toml`.
5. **Coefficient Provenance**: Marked `HierarchicalCoefficients` in `src/episwarm/behavior/hierarchical.py` as `status: assumed` placeholder prior.
