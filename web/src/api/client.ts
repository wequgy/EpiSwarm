import {
  BackendsResponse,
  CapacityOutput,
  CompareRequest,
  CompareResponse,
  DiseaseSummary,
  EvidenceItem,
  HealthResponse,
  JobCancelResponse,
  JobListResponse,
  JobRecord,
  LiveDayFrame,
  LimitsResponse,
  PackValidationResult,
  PreflightResult,
  ProblemDetail,
  RegionSummary,
  RunCreateRequest,
  RunCard,
  RunnerStatePayload,
  RunSummary,
  ScenarioSummary,
  SpatialOutput,
  TimeSeriesData,
  ValidationCardResponse,
  ValidationReportResponse,
  AssumptionItem,
  BehaviorSummary,
  AgentFilterParams,
  AgentListResponse,
  AgentDossierResponse,
  PopulationSummaryResponse,
  WhereWhenResponse,
  HealthSystemResponse,
  MeasuresResponse,
  EquityResponse,
  WhyResponse,
  HowSureResponse,
  InsightsOverviewResponse,
} from './types';

const API_BASE = '/api/v1';

export class ApiError extends Error {
  public problem?: ProblemDetail;
  public statusCode: number;

  constructor(message: string, statusCode: number, problem?: ProblemDetail) {
    super(message);
    this.name = 'ApiError';
    this.statusCode = statusCode;
    this.problem = problem;
  }
}

async function request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  const url = `${API_BASE}${endpoint}`;
  const headers = new Headers(options.headers || {});
  if (!headers.has('Content-Type') && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(url, { ...options, headers });
  if (!response.ok) {
    let problem: ProblemDetail | undefined;
    try {
      const data = await response.json();
      if (data && typeof data === 'object' && 'title' in data && 'status' in data) {
        problem = data as ProblemDetail;
      }
    } catch {
      // not JSON
    }
    const message = problem?.detail || `HTTP ${response.status}: ${response.statusText}`;
    throw new ApiError(message, response.status, problem);
  }

  return response.json();
}

export const api = {
  // System & Health
  getHealth: () => request<HealthResponse>('/health'),
  getBackends: () => request<BackendsResponse>('/backends'),

  // Validation & Provenance
  getValidationCard: () => request<ValidationCardResponse>('/validation/card'),
  getValidationReport: () => request<ValidationReportResponse>('/validation/report'),
  getAssumptions: () => request<AssumptionItem[]>('/validation/assumptions'),
  getEvidence: () => request<EvidenceItem[]>('/validation/evidence'),

  // Packs
  getRegions: () => request<RegionSummary[]>('/packs/regions'),
  getRegion: (id: string) => request<Record<string, any>>(`/packs/regions/${id}`),
  validateRegion: (id: string) => request<PackValidationResult>(`/packs/regions/${id}/validate`, { method: 'POST' }),

  getDiseases: () => request<DiseaseSummary[]>('/packs/diseases'),
  getDisease: (id: string) => request<Record<string, any>>(`/packs/diseases/${id}`),
  validateDisease: (id: string) => request<PackValidationResult>(`/packs/diseases/${id}/validate`, { method: 'POST' }),

  getScenarios: () => request<ScenarioSummary[]>('/packs/scenarios'),
  getScenario: (id: string) => request<Record<string, any>>(`/packs/scenarios/${id}`),
  validateScenario: (id: string) => request<PackValidationResult>(`/packs/scenarios/${id}/validate`, { method: 'POST' }),

  getBehaviors: () => request<BehaviorSummary[]>('/packs/behaviors'),
  getBehavior: (id: string) => request<Record<string, any>>(`/packs/behaviors/${id}`),
  validateBehavior: (id: string) => request<PackValidationResult>(`/packs/behaviors/${id}/validate`, { method: 'POST' }),

  // Runs & Jobs
  launchRun: (req: RunCreateRequest) =>
    request<JobRecord>('/runs', { method: 'POST', body: JSON.stringify(req) }),
  listRuns: (limit = 50, offset = 0) =>
    request<JobListResponse>(`/runs?limit=${limit}&offset=${offset}`),
  getRun: (id: string) => request<JobRecord>(`/runs/${id}`),
  cancelRun: (id: string) => request<JobCancelResponse>(`/runs/${id}/cancel`, { method: 'POST' }),

  getRunSummary: (id: string) => request<RunSummary>(`/runs/${id}/summary`),
  getRunCard: (id: string) => request<RunCard>(`/runs/${id}/card`),
  getRunTimeseries: (id: string) => request<TimeSeriesData>(`/runs/${id}/timeseries`),
  getRunSpatial: (id: string) => request<SpatialOutput>(`/runs/${id}/spatial`),
  getRunCapacity: (id: string) => request<CapacityOutput>(`/runs/${id}/capacity`),

  // Compare & What-If
  compareScenarios: (req: CompareRequest) =>
    request<CompareResponse>('/compare', { method: 'POST', body: JSON.stringify(req) }),
  whatIfAnalysis: (req: CompareRequest) =>
    request<CompareResponse>('/what-if', { method: 'POST', body: JSON.stringify(req) }),

  // v2 Unified Live Simulation & Preflight Endpoints (Phase R5-D)
  getLimits: () =>
    fetch('/api/v2/limits').then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch limits`);
      return r.json() as Promise<LimitsResponse>;
    }),
  preflightLLM: (mode: string, refresh = false) =>
    fetch(`/api/v2/llm/preflight?mode=${encodeURIComponent(mode)}&refresh=${refresh}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Preflight request failed`);
      return r.json() as Promise<PreflightResult>;
    }),
  launchV2Run: async (req: RunCreateRequest): Promise<JobRecord> => {
    const response = await fetch('/api/v2/runs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    });
    if (!response.ok) {
      let problem: any;
      try {
        problem = await response.json();
      } catch {
        // not JSON
      }
      const message = problem?.detail || `HTTP ${response.status}: ${response.statusText}`;
      throw new ApiError(message, response.status, problem);
    }
    return response.json();
  },
  getRunState: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/state`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch run state`);
      return r.json() as Promise<RunnerStatePayload>;
    }),
  getLiveFrames: (jobId: string, since = 0) =>
    fetch(`/api/v2/runs/${jobId}/frames?since=${since}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch frames`);
      return r.json() as Promise<LiveDayFrame[]>;
    }),
  stepLiveRun: (jobId: string, nDays = 1) =>
    fetch(`/api/v2/runs/${jobId}/step`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ n_days: nDays }),
    }).then((r) => r.json()),
  pauseLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/pause`, { method: 'POST' }).then((r) => r.json() as Promise<RunnerStatePayload>),
  resumeLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/resume`, { method: 'POST' }).then((r) => r.json() as Promise<RunnerStatePayload>),
  stopLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/stop`, { method: 'POST' }).then((r) => r.json() as Promise<RunnerStatePayload>),
  retryLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/retry`, { method: 'POST' }).then((r) => r.json() as Promise<RunnerStatePayload>),
  continueRuleLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/continue-rule`, { method: 'POST' }).then((r) => r.json() as Promise<RunnerStatePayload>),
  injectLiveIntervention: (jobId: string, action: any) =>
    fetch(`/api/v2/runs/${jobId}/inject`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }),
    }).then((r) => r.json()),
  branchLiveRun: (jobId: string, req: { branch_job_id: string; checkpoint_day?: number; overrides?: any }) =>
    fetch(`/api/v2/runs/${jobId}/branch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    }).then((r) => r.json()),

  // v2 Population & Agent Explorer Endpoints (Stage T-D)
  getAgents: (jobId: string, params: AgentFilterParams = {}) => {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        search.append(k, String(v));
      }
    });
    const qs = search.toString() ? `?${search.toString()}` : '';
    return fetch(`/api/v2/runs/${jobId}/agents${qs}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch agents`);
      return r.json() as Promise<AgentListResponse>;
    });
  },

  getAgentDossier: (jobId: string, agentId: number) =>
    fetch(`/api/v2/runs/${jobId}/agents/${agentId}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch agent dossier`);
      return r.json() as Promise<AgentDossierResponse>;
    }),

  getPopulationSummary: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/population/summary`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch population summary`);
      return r.json() as Promise<PopulationSummaryResponse>;
    }),

  getAgentExportUrl: (jobId: string, params: AgentFilterParams = {}) => {
    const search = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') {
        search.append(k, String(v));
      }
    });
    const qs = search.toString() ? `?${search.toString()}` : '';
    return `/api/v2/runs/${jobId}/agents/export${qs}`;
  },

  getInsightsWhereWhen: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/insights/where-when`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch Where & When insights`);
      return r.json() as Promise<WhereWhenResponse>;
    }),

  getInsightsHealthSystem: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/insights/health-system`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch Health System insights`);
      return r.json() as Promise<HealthSystemResponse>;
    }),

  getInsightsMeasures: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/insights/measures`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch Measures insights`);
      return r.json() as Promise<MeasuresResponse>;
    }),

  getInsightsEquity: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/insights/equity`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch Equity insights`);
      return r.json() as Promise<EquityResponse>;
    }),

  getInsightsWhy: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/insights/why`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch Why insights`);
      return r.json() as Promise<WhyResponse>;
    }),

  getInsightsHowSure: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/insights/how-sure`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch How Sure insights`);
      return r.json() as Promise<HowSureResponse>;
    }),

  getInsightsOverview: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/insights/overview`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch Insights Overview`);
      return r.json() as Promise<InsightsOverviewResponse>;
    }),
};
