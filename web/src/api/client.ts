import type { AuthorityPopulationRegister, AuthorityPopulationSample } from './types';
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
  return readJson<T>(response);
}

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const message = typeof body?.detail === 'string'
      ? body.detail
      : `HTTP ${response.status}: ${response.statusText}`;
    const problem = body?.title && body?.status ? body as ProblemDetail : undefined;
    throw new ApiError(message, response.status, problem);
  }
  return response.json();
}

export const api = {
  // System & Health
  getHealth: () => request<HealthResponse>('/health'),
  getBackends: () => request<BackendsResponse>('/backends'),
  getSystemHardware: () => request<Record<string, any>>('/system'),

  // Validation & Provenance
  getValidationCard: () => request<ValidationCardResponse>('/validation/card'),
  getValidationReport: () => request<ValidationReportResponse>('/validation/report'),
  getAssumptions: () => request<AssumptionItem[]>('/validation/assumptions'),
  getEvidence: () => request<EvidenceItem[]>('/validation/evidence'),

  // Packs
  getRegions: () => request<RegionSummary[]>('/packs/regions'),
  getRegion: (id: string) => request<{
    id: string;
    manifest?: { meta?: { data_year?: number } };
    areas: { id: string; name: string; population: number; source: string | null }[];
    source_population: number | null;
    area_register_error: string | null;
  }>(`/packs/regions/${encodeURIComponent(id)}`),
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
  getDecisionQuota: async () => {
    const response = await fetch('/api/v2/llm/quota');
    if (!response.ok) throw new Error('Unable to read the local Gemini quota ledger');
    return response.json() as Promise<{
      configured_limits: { rpm: number; tpm: number; rpd: number };
      requests_last_minute: number;
      tokens_last_minute: number;
      requests_last_day: number;
      succeeded_last_day: number;
      failed_last_day: number;
      unresolved_last_day: number;
    }>;
  },
  preflightLLM: (mode: string, refresh = false) =>
    fetch(`/api/v2/llm/preflight?mode=${encodeURIComponent(mode)}&refresh=${refresh}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Preflight request failed`);
      return r.json() as Promise<PreflightResult>;
    }),
  reviewRun: async (request: RunCreateRequest) => {
    const response = await fetch('/api/v2/runs/review', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(request),
    });
    if (!response.ok) throw new Error((await response.json()).detail || 'Case review failed');
    return response.json() as Promise<Record<string, any>>;
  },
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
    }).then(readJson),
  pauseLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/pause`, { method: 'POST' }).then(readJson<RunnerStatePayload>),
  resumeLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/resume`, { method: 'POST' }).then(readJson<RunnerStatePayload>),
  stopLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/stop`, { method: 'POST' }).then(readJson<RunnerStatePayload>),
  retryLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/retry`, { method: 'POST' }).then(readJson<RunnerStatePayload>),
  continueRuleLiveRun: (jobId: string) =>
    fetch(`/api/v2/runs/${jobId}/continue-rule`, { method: 'POST' }).then(readJson<RunnerStatePayload>),
  injectLiveIntervention: (jobId: string, action: any) =>
    fetch(`/api/v2/runs/${jobId}/inject`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action }),
    }).then(readJson),
  branchLiveRun: (jobId: string, req: { branch_job_id: string; checkpoint_day?: number; overrides?: any }) =>
    fetch(`/api/v2/runs/${jobId}/branch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    }).then(readJson),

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

  // v2 Parameter Schema & Case Files
  getParametersSchema: () =>
    fetch('/api/v2/parameters/schema').then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch parameter schema`);
      return r.json() as Promise<Array<Record<string, any>>>;
    }),
  getRegionCompleteness: (regionId: string) =>
    fetch(`/api/v2/regions/${encodeURIComponent(regionId)}/completeness`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch region completeness`);
      return r.json() as Promise<Record<string, any>>;
    }),
  listCaseFiles: () =>
    fetch('/api/v2/case-files').then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to list case files`);
      return r.json() as Promise<Array<Record<string, any>>>;
    }),
  getAuthorityPopulation: async (caseId: string) => {
    const response = await fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}/population-register`);
    if (!response.ok) throw new Error((await response.json()).detail);
    return response.json() as Promise<AuthorityPopulationRegister>;
  },
  registerAuthorityPopulation: async (caseId: string, data: FormData) => {
    const response = await fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}/population-register`, {
      method: 'POST', body: data,
    });
    if (!response.ok) {
      const problem = await response.json();
      throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Check the mapping, source date and resident total.');
    }
    return response.json() as Promise<AuthorityPopulationRegister>;
  },
  buildAuthorityPopulationSample: async (caseId: string, size: number) => {
    const response = await fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}/population-register/sample`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ size }),
    });
    if (!response.ok) {
      const problem = await response.json();
      throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Enter a valid synthetic sample size.');
    }
    return response.json() as Promise<AuthorityPopulationSample>;
  },
  getAuthoritySampleResident: async (caseId: string, sampleId: string, syntheticId: number) => {
    const response = await fetch(
      `/api/v2/case-files/${encodeURIComponent(caseId)}/population-register/sample/${encodeURIComponent(sampleId)}/residents/${syntheticId}`,
    );
    if (!response.ok) throw new Error('Synthetic record unavailable');
    return response.json() as Promise<{
      sample_sha256: string;
      synthetic_id: number;
      area_id: string;
      age_band: string | null;
      sex: string | null;
    }>;
  },
  getCaseFile: (caseId: string) =>
    fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}`).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to fetch case file`);
      return r.json() as Promise<Record<string, any>>;
    }),
  createCaseFile: (req: { title: string; description?: string; author?: string }) =>
    fetch('/api/v2/case-files', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(req),
    }).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to create case file`);
      return r.json() as Promise<Record<string, any>>;
    }),
  duplicateCaseFile: (caseId: string, newTitle: string) =>
    fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}/duplicate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ new_title: newTitle }),
    }).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to duplicate case file`);
      return r.json() as Promise<Record<string, any>>;
    }),
  updateCaseSection: (caseId: string, sectionKey: string, data: Record<string, any>, user = 'health_authority_officer') =>
    fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}/sections/${encodeURIComponent(sectionKey)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ data, user }),
    }).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to save section`);
      return r.json() as Promise<Record<string, any>>;
    }),
  lockCaseFile: (caseId: string, runId: string) =>
    fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}/lock`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ run_id: runId }),
    }).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to lock case file`);
      return r.json() as Promise<Record<string, any>>;
    }),
  compileCaseFile: (caseId: string) =>
    fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}/compile`, {
      method: 'POST',
    }).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to compile case file`);
      return r.json() as Promise<Record<string, any>>;
    }),
  uploadCaseData: async (caseId: string, sectionKey: string, file: File, columnMapping: Record<string, string> = {}) => {
    const fd = new FormData();
    fd.append('section_key', sectionKey);
    fd.append('column_mapping', JSON.stringify(columnMapping));
    fd.append('file', file);
    const r = await fetch(`/api/v2/case-files/${encodeURIComponent(caseId)}/upload`, {
      method: 'POST',
      body: fd,
    });
    if (!r.ok) {
      let detail = `HTTP ${r.status}: Upload failed`;
      try {
        const d = await r.json();
        if (d?.detail) detail = d.detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }
    return r.json() as Promise<Record<string, any>>;
  },
  estimateCaseParameters: (regionName: string, population: number) =>
    fetch(
      `/api/v2/case-files/estimate?region_name=${encodeURIComponent(regionName)}&population=${encodeURIComponent(String(population))}`
    ).then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}: Failed to estimate case parameters`);
      return r.json() as Promise<Record<string, any>>;
    }),
};
