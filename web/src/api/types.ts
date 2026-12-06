/**
 * Typed domain interfaces derived from OpenAPI 3.1.0 specification.
 */

export type JobStatus = 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED';

export interface HealthResponse {
  status: string;
  service: string;
  version: string;
  timestamp: string;
}

export interface BackendItem {
  name: string;
  status: string;
  configured: boolean;
  active_model?: string | null;
  details: Record<string, any>;
}

export interface BackendsResponse {
  backends: BackendItem[];
}

export interface RegionSummary {
  id: string;
  name: string;
  country_iso?: string | null;
  data_year?: number | null;
  data_level?: string | null;
  num_areas?: number | null;
  total_population?: number | null;
  areas_file_exists: boolean;
  contacts_file_exists: boolean;
  commute_file_exists: boolean;
  observed_cases_exists: boolean;
  provenance_status: 'REAL' | 'SYNTHETIC';
  notes?: string | null;
}

export interface DiseaseSummary {
  id: string;
  name: string;
  r0?: number | null;
  incubation_days?: number | null;
  infectious_days?: number | null;
  case_fatality_ratio?: number | null;
  states_count: number;
  has_vulnerability_factors: boolean;
  description?: string | null;
}

export interface ScenarioSummary {
  id: string;
  name: string;
  horizon_days: number;
  behavior_mode: string;
  n_interventions: number;
  description?: string | null;
}

export interface BehaviorSummary {
  id: string;
  name: string;
  context?: string | null;
  rumor_spread_rate?: number | null;
  n_rumor_topics: number;
  n_questions: number;
}

export interface PackValidationResult {
  pack_type: string;
  pack_id: string;
  is_valid: boolean;
  errors: string[];
  warnings: string[];
  details: Record<string, any>;
}

export interface RunCard {
  run_id: string;
  requested_mode: string;
  active_backend: string;
  decision_counts: Record<string, number>;
  cache_hits: number;
  degraded_count: number;
  allow_degrade: boolean;
  estimated_cost_usd: number;
  estimated_latency_ms: number;
  assumed_or_synthetic_inputs: string[];
  replicate_count: number;
  trust_tier: string;
}

export interface RunCreateRequest {
  case_id?: string;
  execution_sha256?: string;
  snapshot_sha256?: string;
  region_id?: string;
  disease_id?: string;
  scenario_id?: string;
  behavior_id?: string;
  scale_agents?: number;
  behavior_mode?: 'none' | 'rule' | 'student' | 'decision_model' | 'full_agent' | 'llm';
  allow_degrade?: boolean;
  enable_rumor?: boolean;
  llm_deep_agents?: number;
  max_llm_calls_per_day?: number | null;
  n_replicates?: number;
  random_seed?: number;
  horizon_days?: number | null;
  pause_at_day?: number | null;
  use_mock?: boolean;
}

export interface LimitsResponse {
  min_agents: number;
  max_agents: number;
  default_agents: number;
  min_horizon: number;
  max_horizon: number;
  default_horizon: number;
  min_replicates: number;
  max_replicates: number;
  default_deep_agents: number;
  max_deep_agents: number;
  checkpoint_interval_days: number;
}

export interface PreflightResult {
  ok: boolean;
  mode: string;
  backend?: string;
  latency_ms: number;
  model: string;
  error_code?: string | null;
  message: string;
  remediation: string;
  checked_at: string;
  key_present: boolean;
  backends?: Record<string, any>;
}

export type RunnerStateName =
  | 'created'
  | 'preflighting'
  | 'preparing'
  | 'running'
  | 'paused'
  | 'interrupted'
  | 'completed'
  | 'failed'
  | 'stopped'
  | 'backend_error';

export interface DecisionSources {
  llm_individual?: number;
  llm_cohort?: number;
  cache_llm?: number;
  rule_explicit?: number;
  degraded?: number;
  backend?: string;
  model?: string;
  llm_latency_ms?: number;
}

export interface RunPopulation {
  represented: number;
  simulated: number;
  areas: number;
  sampling_ratio: number;
  method: 'area_proportional_synthetic_sample';
  outcome_basis: 'simulated_agents';
}

export interface RunnerStatePayload {
  checkpoint_day?: number | null;
  atomic_day_storage?: boolean;
  backend_error_code?: string | null;
  run_population?: RunPopulation | null;
  job_id: string;
  state: RunnerStateName;
  reason: string;
  current_day: number;
  total_days: number;
  progress: number;
  user_paused: boolean;
  error?: string | null;
  decision_sources?: DecisionSources;
  backend: string;
  model?: string;
  region_loaded?: string;
  region_requested?: string;
  pack_status?: string;
  synthetic?: boolean;
  behavior_mode_effective?: string;
  behavior_mode_source?: string;
  created_at?: string;
}

export interface JobRecord {
  job_id: string;
  status: JobStatus;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
  progress: number;
  current_day: number;
  total_days: number;
  request: RunCreateRequest;
  error?: string | null;
  results_summary?: Record<string, any> | null;
  is_mock: boolean;
  run_card?: RunCard | null;
}

export interface JobListResponse {
  jobs: JobRecord[];
  total: number;
}

export interface JobCancelResponse {
  job_id: string;
  status: JobStatus;
  message: string;
}

export interface MetricBounds {
  mean: number;
  ci_lower?: number | null;
  ci_upper?: number | null;
  std?: number | null;
}

export interface MetricsSummary {
  attack_rate: MetricBounds;
  peak_day: MetricBounds;
  total_deaths: MetricBounds;
  peak_hospital_demand: MetricBounds;
  peak_icu_demand: MetricBounds;
  overflow_deaths?: MetricBounds | null;
}

export interface RunSummary {
  job_id: string;
  region_id: string;
  disease_id: string;
  scenario_id: string;
  behavior_mode: string;
  scale_agents: number;
  n_replicates: number;
  metrics: MetricsSummary;
  validation_status: string;
  validation_card_url: string;
  is_mock: boolean;
  banner?: string | null;
  run_card?: RunCard | null;
}

export interface TimeSeriesData {
  job_id: string;
  horizon_days: number;
  days: number[];
  state_names: string[];
  daily_states: Record<string, number[]>;
  daily_hospital_demand: number[];
  daily_icu_demand: number[];
  daily_deaths: number[];
  daily_mean_compliance?: number[] | null;
  daily_rumor_beliefs?: Record<string, number[]> | null;
  is_mock: boolean;
}

export interface AreaSpatialPoint {
  area_id: string;
  name: string;
  population: number;
  density: number;
  iso_x: number;
  iso_y: number;
  total_infections: number;
  attack_rate: number;
  daily_incident_infections: number[];
  peak_day: number;
}

export interface SpatialOutput {
  job_id: string;
  region_id: string;
  n_areas: number;
  areas: AreaSpatialPoint[];
  layers: Array<{ id: string; name: string; color: string; altitude: number }>;
  is_mock: boolean;
}

export interface CapacityOutput {
  job_id: string;
  hospital_capacity_beds: number;
  icu_capacity_beds: number;
  daily_hospital_demand: number[];
  daily_icu_demand: number[];
  overflow_days_hospital: number;
  overflow_days_icu: number;
  overflow_deaths: number;
  daily_unmet_demand: Record<string, number[]>;
  is_mock: boolean;
}

export interface CompareRequest {
  region_id?: string;
  disease_id?: string;
  scenario_a?: string;
  scenario_b?: string;
  scale_agents?: number;
  n_replicates?: number;
  random_seed?: number;
  behavior_mode?: string;
}

export interface CompareResponse {
  scenario_a: string;
  scenario_b: string;
  n_replicates: number;
  means_a: Record<string, number>;
  delta_means: Record<string, number>;
  delta_ci_95_lower: Record<string, number>;
  delta_ci_95_upper: Record<string, number>;
  comparison: Record<string, number>;
  validation_status: string;
}

export interface AssumptionItem {
  parameter: string;
  value: any;
  source: string;
  status: string;
  notes?: string | null;
}

export interface EvidenceItem {
  id: string;
  url: string;
  retrieved_at: string;
  sha256: string;
  byte_count: number;
  http_status?: number | null;
  content_type: string;
  license: string;
  file_path: string;
  record_status: string;
  notes?: string | null;
  record_type: string;
  parent_ids?: string | null;
  transform_script?: string | null;
  transform_script_sha256?: string | null;
}

export interface ValidationCardResponse {
  status: string;
  region?: string;
  calibration_window?: string;
  calibrated_parameters?: Record<string, any>;
  targets_passed?: string;
  targets?: Record<string, any>;
  ledger_authenticated?: boolean;
  generated_at?: string;
  failed_targets?: Array<{
    target: string;
    status: string;
    reason: string;
    details?: any;
  }>;
  fresh_dataset_guidance?: string;
  [key: string]: any;
}

export interface ValidationReportResponse {
  status: string;
  report_markdown: string;
  assumptions_count: number;
}

export interface ProblemDetail {
  type: string;
  title: string;
  status: number;
  detail: string;
  instance?: string | null;
  error_code?: string | null;
  remediation?: string | null;
  invalid_params?: Array<{ name: string; reason: string; type: string }> | null;
}

export interface LiveDayFrame {
  job_id: string;
  day: number;
  date_iso?: string | null;
  execution_state: RunnerStateName;
  global_counts: Record<string, number>;
  area_metrics: Record<string, {
    active_infections: number;
    new_infections_today: number;
    prevalence_rate: number;
    incidence_rate?: number;
    mean_compliance: number;
  }>;
  hospital_status?: Record<string, {
    hospital_id: string;
    acute_beds_occupied: number;
    acute_capacity: number;
    icu_beds_occupied: number;
    icu_capacity: number;
    is_breached: boolean;
    unserved_today: number;
  }> | null;
  active_infectious_agents?: number | null;
  exposure_growth_ratio?: number | null;
  exposure_window_days?: number | null;
  effective_r?: number | null;
  effective_r_status?: string;
  cumulative_deaths: number;
  active_measures: string[];
  narrative_events: Array<{ severity: 'info' | 'warning' | 'critical'; message: string }>;
  commuter_flows?: Array<{ from: string; to: string; volume: number; share?: number }>;
  sampled_agents?: Array<{ id: number; home_area: string; work_area: string; state: string }>;
  wall_time_sec: number;
  agent_days_per_sec: number;
  decisions_per_sec: number;
  backend_status: string;
  decision_sources?: DecisionSources;
  region_loaded?: string;
  region_requested?: string;
  pack_status?: string;
  synthetic?: boolean;
}

// Stage T-D: Population and Agent Explorer Types
export interface AgentSummaryItem {
  agent_id: number;
  area_id: string;
  age: number;
  sex: string;
  household_id: number;
  role: string;
  routine: string;
  income_band: string;
  current_state: string;
  compliance: number;
  trust: number;
  risk_tolerance: number;
  rumor_susceptibility: number;
  ever_infected: boolean;
  is_isolating: boolean;
  is_masking: boolean;
  is_vaccinated: boolean;
}

export interface AgentListResponse {
  job_id: string;
  total_population: number;
  filtered_count: number;
  page: number;
  page_size: number;
  total_pages: number;
  agents: AgentSummaryItem[];
}

export interface HouseholdMember {
  agent_id: number;
  age: number;
  sex: string;
  role: string;
  current_state: string;
  ever_infected: boolean;
}

export interface MemoryLogItem {
  day: number;
  event_type: string;
  details: Record<string, any>;
  summary: string;
}

export interface DecisionLogItem {
  day: number;
  trigger: string;
  question: string;
  context_hash: string;
  option_probabilities: Record<string, number>;
  sampled_action: string;
  backend: string;
}

export interface AgentDossierResponse {
  agent_id: number;
  job_id: string;
  demographics: {
    agent_id: number;
    age: number;
    sex: string;
    area_id: string;
    household_role: string;
  };
  household: {
    household_id: number;
    size: number;
    members: HouseholdMember[];
  };
  routine: {
    workplace_id: number;
    school_id: number;
    commute_area: string;
    routine_template: string;
    wfh_possible: boolean;
  };
  risk_factors: {
    individual_k: number;
    susceptibility_mult: number;
    severity_odds: number;
    caregiver: boolean;
    self_care: number;
    support: number;
    alt_care_access: number;
    past_bereavement: boolean;
  };
  traits: {
    income_band: string;
    financial_buffer: number;
    compliance: number;
    trust: number;
    risk_tolerance: number;
    rumor_susceptibility: number;
  };
  state_history: {
    current_state: string;
    dwell_remaining_days: number;
    ever_infected: boolean;
    is_masking: boolean;
    is_isolating: boolean;
    is_vaccinated: boolean;
    work_avoidance: boolean;
  };
  narrative_bio: string;
  memory_log: MemoryLogItem[];
  decision_log: DecisionLogItem[];
}

export interface AgePyramidBracket {
  bracket: string;
  male_count: number;
  female_count: number;
}

export interface PopulationSummaryResponse {
  job_id: string;
  total_agents: number;
  mean_age: number;
  female_percentage: number;
  unique_households: number;
  age_pyramid: AgePyramidBracket[];
  household_sizes: Record<string, number>;
  role_distribution: Record<string, number>;
  routine_distribution: Record<string, number>;
  income_distribution: Record<string, number>;
  trait_distributions: Record<string, number[]>;
}

export interface AgentFilterParams {
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_dir?: 'asc' | 'desc';
  area_id?: string;
  age_min?: number;
  age_max?: number;
  role?: string;
  routine?: string;
  current_state?: string;
  ever_infected?: boolean;
  ever_isolated?: boolean;
  believed_rumor?: boolean;
  trust_min?: number;
  trust_max?: number;
  compliance_min?: number;
  compliance_max?: number;
}

export interface AreaWhereWhenItem {
  area_id: string;
  name: string;
  population: number;
  arrival_day: number;
  peak_day: number;
  peak_incidence: number;
  total_infections: number;
  attack_rate: number;
  hospital_strain_day: number;
  status: string;
}

export interface WhereWhenResponse {
  job_id: string;
  single_run: boolean;
  replicate_count: number;
  first_hit_area: string;
  first_hit_day: number;
  arrival_sequence: string[];
  areas: AreaWhereWhenItem[];
}

export interface ResourceBedMetric {
  capacity: number;
  peak_demand: number;
  peak_day: number;
  saturation_pct: number;
  days_over_capacity: number;
  unserved_patients: number;
}

export interface HealthSystemResponse {
  job_id: string;
  single_run: boolean;
  replicate_count: number;
  acute_general_beds: ResourceBedMetric;
  icu_ventilated_beds: ResourceBedMetric;
  total_overflow_deaths: number;
  daily_trajectory: {
    days: number[];
    acute_demand: number[];
    icu_demand: number[];
    acute_capacity: number;
    icu_capacity: number;
    unserved_acute: number[];
    unserved_icu: number[];
  };
  confidence_intervals?: Record<string, any> | null;
}

export interface MeasureDeltas {
  lives_saved: number;
  infections_averted: number;
  attack_rate_reduction_pct: number;
  peak_hospital_beds_saved: number;
  peak_icu_beds_saved: number;
  days_in_overflow_averted: number;
}

export interface MeasuresResponse {
  job_id: string;
  scenario_id: string;
  baseline_scenario_id: string;
  single_run: boolean;
  replicate_count: number;
  has_counterfactual: boolean;
  deltas: MeasureDeltas;
  marginal_resource_value: Array<{
    resource: string;
    unit: string;
    impact: string;
  }>;
}

export interface EquityItem {
  category: string;
  population: number;
  infected_count: number;
  attack_rate: number;
  hospitalized_count: number;
  hospitalization_rate: number;
  mortality_count: number;
  mortality_rate: number;
  disparity_ratio: number;
}

export interface EquityResponse {
  job_id: string;
  single_run: boolean;
  replicate_count: number;
  age_equity: EquityItem[];
  income_equity: EquityItem[];
  area_equity: EquityItem[];
  highest_risk_group: string;
  lowest_risk_group: string;
}

export interface ShowcaseResidentItem {
  agent_id: number;
  age: number;
  sex: string;
  role: string;
  area_id: string;
  current_state: string;
  narrative_bio: string;
  key_decision: string;
  story_summary: string;
}

export interface WhyResponse {
  job_id: string;
  single_run: boolean;
  replicate_count: number;
  behavior_trajectories: {
    days: number[];
    mean_compliance: number[];
    masking_rate: number[];
    isolation_rate: number[];
    work_avoidance_rate: number[];
    mean_trust: number[];
  };
  rumor_trajectories: {
    rumors: Record<string, number[]>;
    peak_rumor_belief: number;
    most_believed_rumor: string;
  };
  fatigue_metric: {
    initial_compliance: number;
    final_compliance: number;
    fatigue_decay_pct: number;
    fatigue_onset_day: number;
  };
  showcase_residents: ShowcaseResidentItem[];
}

export interface HowSureResponse {
  job_id: string;
  single_run: boolean;
  replicate_count: number;
  trust_tier: string;
  validation_status: string;
  uncertainty_drivers: Array<{
    name: string;
    parameter: string;
    importance: string;
    explanation: string;
  }>;
  assumptions: string[];
  decision_source_breakdown: Record<string, number>;
  validation_card_url: string;
  failed_targets?: Array<{
    target: string;
    status: string;
    reason: string;
    details?: any;
  }>;
  fresh_dataset_guidance?: string;
}

export interface InsightsOverviewResponse {
  job_id: string;
  scenario_id: string;
  scale_agents: number;
  total_days: number;
  single_run: boolean;
  replicate_count: number;
  where_when: WhereWhenResponse;
  health_system: HealthSystemResponse;
  measures: MeasuresResponse;
  equity: EquityResponse;
  why: WhyResponse;
  how_sure: HowSureResponse;
}


export interface AuthorityPopulationRegister {
  dataset_sha256: string;
  source_population: number;
  areas: { id: string; name: string; population: number }[];
  missing_dimensions: string[];
  demographic_cells?: { area_id: string; age_band: string; sex?: string; population: number }[];
  demographic_provenance?: { source: string; reference_date: string; source_sha256: string };
  provenance: { source: string; reference_date: string; source_sha256: string };
}

export interface AuthorityPopulationSample {
  sample_sha256: string;
  dataset_sha256: string;
  computational_records: number;
  positive_cells_without_records?: number;
  ranges: { area_id: string; first_id: number; count: number; age_band?: string; sex?: string }[];
}
