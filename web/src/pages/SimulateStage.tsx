import React, { useEffect, useMemo, useState } from 'react';
import { RunPopulationSummary } from '../components/RunPopulationSummary';
import { runLink } from '../components/runNavigation';
import { EmptyStateCard } from '../components/ui/EmptyStateCard';
import { EpiButton } from '../components/ui/EpiButton';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import ReactECharts from 'echarts-for-react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Clock,
  Cpu,
  Eye,
  EyeOff,
  GitBranch,
  Layers,
  Loader2,
  Pause,
  Play,
  PlusCircle,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  Square,
  Users,
  X,
  Zap,
} from 'lucide-react';
import { api, ApiError } from '../api/client';
import { LiveDayFrame, PreflightResult, RunCreateRequest } from '../api/types';
import { AgentDossierModal } from '../components/AgentDossierModal';
import { SampledAgentsCanvas } from '../components/SampledAgentsCanvas';
import { DarkSelect } from '../components/DarkSelect';
import { DarkMetricPanel, FeaturedMetric } from '../components/DarkMetricPanel';
import { TrustBadge } from '../components/TrustBadge';
import { useLiveRun } from '../hooks/useLiveRun';
import { BASE_LEGEND, BASE_TOOLTIP, BASE_X_AXIS, BASE_Y_AXIS, CHART_PALETTE } from '../lib/chartTheme';

// Archived frames predate semantic totals. Recognize only the complete historical state graph.
function infectiousAgents(frame?: LiveDayFrame | null): number | null {
  if (!frame) return null;
  if (frame.active_infectious_agents != null) return frame.active_infectious_agents;
  const counts = frame.global_counts;
  const legacyStates = ['S', 'E', 'I_symp', 'I_asymp', 'H', 'ICU', 'R', 'D'];
  if (Object.keys(counts).length !== legacyStates.length || !legacyStates.every(key => key in counts)) return null;
  return counts.I_symp + counts.I_asymp + counts.H + counts.ICU;
}

function sumHospitalStatus(hospitalStatus?: Record<string, any> | null): {
  acute_beds_occupied: number;
  icu_beds_occupied: number;
  acute_capacity: number | null;
  icu_capacity: number | null;
  unserved_today: number;
  is_breached: boolean;
} | null {
  if (!hospitalStatus || typeof hospitalStatus !== 'object') return null;
  const entries = Object.values(hospitalStatus).filter((v) => v && typeof v === 'object');
  if (entries.length === 0) return null;
  let acuteOcc = 0;
  let icuOcc = 0;
  let acuteCap = 0;
  let hasAcuteCap = false;
  let icuCap = 0;
  let hasIcuCap = false;
  let unserved = 0;
  let breached = false;
  for (const h of entries) {
    acuteOcc += Number(h.acute_beds_occupied || 0);
    icuOcc += Number(h.icu_beds_occupied || 0);
    if (typeof h.acute_capacity === 'number') {
      acuteCap += h.acute_capacity;
      hasAcuteCap = true;
    }
    if (typeof h.icu_capacity === 'number') {
      icuCap += h.icu_capacity;
      hasIcuCap = true;
    }
    unserved += Number(h.unserved_today || 0);
    if (h.is_breached) breached = true;
  }
  return {
    acute_beds_occupied: acuteOcc,
    icu_beds_occupied: icuOcc,
    acute_capacity: hasAcuteCap ? acuteCap : null,
    icu_capacity: hasIcuCap ? icuCap : null,
    unserved_today: unserved,
    is_breached: breached,
  };
}

export const SimulateStage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const urlJobId = searchParams.get('jobId') || '';

  // Server-driven live run hook (WebSocket + reconnect + polling fallback)
  const { state: runnerState, frames: liveFrames, currentDay: liveDay, error: hookError, connection, delayedPolling, etaSec, refreshState } =
    useLiveRun(urlJobId || null);

  const isActiveLive =
    runnerState?.state === 'preparing' ||
    runnerState?.state === 'running' ||
    runnerState?.state === 'paused' ||
    runnerState?.state === 'backend_error';

  // Fetch selected run by ID; pause list polling while live
  const { data: activeJob } = useQuery({
    queryKey: ['run', urlJobId],
    queryFn: () => api.getRun(urlJobId),
    enabled: !!urlJobId,
  });

  const { data: runsList } = useQuery({
    queryKey: ['runsList'],
    queryFn: () => api.listRuns(50),
    refetchInterval: isActiveLive ? false : 2500,
  });

  const { data: limits } = useQuery({ queryKey: ['limits'], queryFn: api.getLimits, staleTime: 60_000 });
  const { data: regions } = useQuery({ queryKey: ['regions'], queryFn: api.getRegions, staleTime: 60_000 });
  const { data: diseases } = useQuery({ queryKey: ['diseases'], queryFn: api.getDiseases, staleTime: 60_000 });
  const { data: scenarios } = useQuery({ queryKey: ['scenarios'], queryFn: api.getScenarios, staleTime: 60_000 });
  const { data: valCard } = useQuery({ queryKey: ['validationCard'], queryFn: api.getValidationCard, staleTime: 60_000 });

  const activeRegionId = activeJob?.request?.region_id || (runnerState as any)?.region_id || '';
  const { data: activeRegionDetail } = useQuery({
    queryKey: ['regionDetail', activeRegionId],
    queryFn: () => api.getRegion(activeRegionId),
    enabled: Boolean(activeRegionId),
    staleTime: 300_000,
  });
  const areaNameMap = useMemo(() => {
    const m = new Map<string, string>();
    const areas = (activeRegionDetail as any)?.areas || [];
    for (const a of areas) {
      if (a?.id && a?.name) m.set(String(a.id), String(a.name));
    }
    return m;
  }, [activeRegionDetail]);

  const validJobs = useMemo(() => {
    const all = (runsList?.jobs || []).filter((j) => !j.is_mock);
    return [...all].sort(
      (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    );
  }, [runsList?.jobs]);

  const activeJobId = urlJobId;
  const maxHorizon = runnerState?.total_days || activeJob?.total_days || 60;

  // Replay scrubber (only active after completion)
  const [replayDay, setReplayDay] = useState<number | null>(null);
  const [isReplaying, setIsReplaying] = useState<boolean>(false);
  const [replaySpeed, setReplaySpeed] = useState<number>(2);

  useEffect(() => {
    setReplayDay(null);
    setIsReplaying(false);
  }, [activeJobId]);

  const isCompleted = runnerState?.state === 'completed';
  const displayDay = isCompleted && replayDay !== null ? replayDay : liveDay;

  useEffect(() => {
    if (!isCompleted || !isReplaying || liveFrames.length === 0) return;
    const maxD = liveFrames[liveFrames.length - 1].day;
    const timer = setInterval(() => {
      setReplayDay((prev) => {
        const cur = prev ?? 0;
        if (cur >= maxD) {
          setIsReplaying(false);
          return maxD;
        }
        return cur + 1;
      });
    }, Math.max(100, Math.round(1000 / replaySpeed)));
    return () => clearInterval(timer);
  }, [isCompleted, isReplaying, replaySpeed, liveFrames]);

  // Toast banner (replaces alert())
  const [toast, setToast] = useState<{ kind: 'info' | 'error' | 'success'; message: string } | null>(null);
  const showToast = (kind: 'info' | 'error' | 'success', message: string) => {
    setToast({ kind, message });
    setTimeout(() => setToast((prev) => (prev?.message === message ? null : prev)), 6000);
  };

  // Accessibility: Reduced Motion
  const [reducedMotion, setReducedMotion] = useState<boolean>(() => {
    return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  });

  // Modals & UI state
  const [selectedAreaId, setSelectedAreaId] = useState<string | null>(null);
  const [inspectAgentId, setInspectAgentId] = useState<number | null>(null);
  const [launchModalOpen, setLaunchModalOpen] = useState<boolean>(false);
  const [interveneModalOpen, setInterveneModalOpen] = useState<boolean>(false);
  const [branchModalOpen, setBranchModalOpen] = useState<boolean>(false);
  const [branchName, setBranchName] = useState<string>('Targeted Containment Branch');

  // Launch Form State
  const [formRegion, setFormRegion] = useState('');
  const [formDisease, setFormDisease] = useState('respiratory_generic');
  const [formScenario, setFormScenario] = useState('');
  const [formAgents, setFormAgents] = useState(20000);
  const [formHorizon, setFormHorizon] = useState(60);
  const [formBehaviorMode, setFormBehaviorMode] = useState<'rule' | 'student' | 'decision_model' | 'full_agent' | 'none'>('decision_model');
  const [formDeepAgents, setFormDeepAgents] = useState(500);
  const [preflight, setPreflight] = useState<PreflightResult | null>(null);
  const [preflightFallbackWarning, setPreflightFallbackWarning] = useState<boolean>(false);
  const [preflightLoading, setPreflightLoading] = useState<boolean>(false);
  const [isLaunching, setIsLaunching] = useState<boolean>(false);
  const [eventSeverityFilter, setEventSeverityFilter] = useState<'all' | 'critical' | 'warning' | 'info'>('all');

  // Sync defaults from /api/v2/limits
  useEffect(() => {
    if (limits) {
      setFormAgents((prev) => Math.min(limits.max_agents, Math.max(limits.min_agents, prev || limits.default_agents)));
      setFormDeepAgents((prev) => Math.min(limits.max_deep_agents, prev || limits.default_deep_agents));
    }
  }, [limits]);

  const runPreflightCheck = async (mode: string, refresh = false): Promise<PreflightResult | null> => {
    if (mode === 'rule' || mode === 'none') {
      const okRule: PreflightResult = {
        ok: true,
        mode,
        latency_ms: 0,
        model: mode,
        message: 'Rule-based mode requires no LLM connection.',
        remediation: '',
        checked_at: new Date().toISOString(),
        key_present: false,
      };
      setPreflight(okRule);
      return okRule;
    }
    setPreflightLoading(true);
    try {
      const res = await api.preflightLLM(mode, refresh);
      setPreflight(res);
      return res;
    } catch (e: any) {
      const failRes: PreflightResult = {
        ok: false,
        mode,
        latency_ms: 0,
        model: mode,
        error_code: 'network',
        message: e?.message || 'Preflight request failed.',
        remediation: 'Verify the backend server is running and click Re-check.',
        checked_at: new Date().toISOString(),
        key_present: false,
      };
      setPreflight(failRes);
      return failRes;
    } finally {
      setPreflightLoading(false);
    }
  };

  const handleBehaviorModeChange = (nextMode: 'rule' | 'student' | 'decision_model' | 'full_agent' | 'none') => {
    setPreflightFallbackWarning(false);
    setFormBehaviorMode(nextMode);
    runPreflightCheck(nextMode, false);
  };

  // Pre-launch cost & resource estimator query
  const { data: resourceEstimate } = useQuery({
    queryKey: ['resourceEstimate', formAgents, formHorizon, formBehaviorMode, formDeepAgents],
    queryFn: () =>
      fetch(
        `/api/v2/runs/estimate?scale_agents=${formAgents}&horizon_days=${formHorizon}&behavior_mode=${formBehaviorMode}&llm_deep_agents=${formDeepAgents}&n_replicates=1`
      ).then((r) => r.json()),
    enabled: launchModalOpen,
  });

  // Launch Simulation Mutation -> POST /api/v2/runs (auto-starts immediately!)
  const launchMutation = useMutation({
    mutationFn: (req: RunCreateRequest) => api.launchV2Run(req),
    onSuccess: (job) => {
      queryClient.invalidateQueries({ queryKey: ['runsList'] });
      setSearchParams({ jobId: job.job_id });
      setLaunchModalOpen(false);
      setIsLaunching(false);
      showToast('success', `Run ${job.job_id} started automatically.`);
    },
    onError: (err: any) => {
      const detail = err instanceof ApiError && err.problem ? `${err.problem.detail} ${err.problem.remediation || ''}` : err.message;
      showToast('error', `Launch blocked: ${detail}`);
      setIsLaunching(false);
    },
  });

  const handleLaunchSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (formBehaviorMode !== 'rule' && formBehaviorMode !== 'none') {
      const check = await runPreflightCheck(formBehaviorMode, true);
      if (!check?.ok) {
        showToast('error', check?.message || 'LLM preflight failed.');
        return;
      }
    }
    const effectiveRegion = formRegion || regions?.[0]?.id || 'example_synthetic';
    const effectiveScenario = formScenario || scenarios?.[0]?.id || 'targeted_containment';
    setIsLaunching(true);
    launchMutation.mutate({
      region_id: effectiveRegion,
      disease_id: formDisease,
      scenario_id: effectiveScenario,
      scale_agents: formAgents,
      horizon_days: formHorizon,
      behavior_mode: formBehaviorMode,
      llm_deep_agents: formDeepAgents,
      n_replicates: 1,
      use_mock: false,
    });
  };

  // Server-driven control actions
  const runControl = async (action: (jobId: string) => Promise<void>) => {
    if (!activeJobId) return;
    try {
      await action(activeJobId);
    } catch (error) {
      showToast('error', error instanceof Error ? error.message : 'Run control failed.');
    }
  };
  const handlePause = () => runControl(async (jobId) => {
    await api.pauseLiveRun(jobId);
    await refreshState();
  });
  const handleResume = () => runControl(async (jobId) => {
    await api.resumeLiveRun(jobId);
    await refreshState();
  });
  const handleStop = () => runControl(async (jobId) => {
    await api.stopLiveRun(jobId);
    await refreshState();
  });
  const handleStep = (nDays: number) => runControl(async (jobId) => {
    await api.stepLiveRun(jobId, nDays);
    await refreshState();
  });
  const handleRetry = () => runControl(async (jobId) => {
    await api.retryLiveRun(jobId);
    await refreshState();
    showToast('info', 'Retrying LLM backend...');
  });
  const handleInjectIntervention = (actionData: any) => runControl(async (jobId) => {
    await api.injectLiveIntervention(jobId, actionData);
    setInterveneModalOpen(false);
    showToast('success', `Injected ${actionData.name} for Day ${actionData.start_day}.`);
  });

  const handleCreateBranch = () => runControl(async (jobId) => {
    const branchId = `branch_${Date.now().toString(36)}`;
    await api.branchLiveRun(jobId, {
      branch_job_id: branchId,
      checkpoint_day: displayDay,
      overrides: { name: branchName },
    });
    setBranchModalOpen(false);
    setSearchParams({ jobId: branchId });
    showToast('success', `Branched counterfactual run ${branchId} from Day ${displayDay}.`);
  });

  // Derived Telemetry (strictly from frames matching activeJobId, NO fake fallbacks)
  const verifiedFrames = useMemo(
    () => (activeJobId ? liveFrames.filter((f) => f.job_id === activeJobId) : []),
    [liveFrames, activeJobId]
  );

  const currentFrame: LiveDayFrame | undefined = useMemo(
    () => verifiedFrames.find((f) => f.day === displayDay) || verifiedFrames[verifiedFrames.length - 1],
    [verifiedFrames, displayDay]
  );

  const narrativeFeed = useMemo(() => {
    const events: Array<{ day: number; severity: string; message: string }> = [];
    for (const f of verifiedFrames) {
      if (f.day <= displayDay && f.narrative_events) {
        for (const ne of f.narrative_events) {
          const sev = (ne.severity || 'info').toLowerCase();
          if (
            eventSeverityFilter === 'all' ||
            (eventSeverityFilter === 'critical' && (sev === 'critical' || sev === 'high' || sev === 'error')) ||
            (eventSeverityFilter === 'warning' && sev === 'warning') ||
            (eventSeverityFilter === 'info' && sev === 'info')
          ) {
            events.push({ day: f.day, severity: ne.severity, message: ne.message });
          }
        }
      }
    }
    return events.reverse().slice(0, 50);
  }, [liveFrames, displayDay, eventSeverityFilter]);

  const maxComputedDay = verifiedFrames.length > 0 ? verifiedFrames[verifiedFrames.length - 1].day : 0;

  const { activeInfectiousSeries, activeExposedSeries, newDailySeries, acuteBedSeries, icuBedSeries, cumulativeDeathSeries, daysArray } = useMemo(() => {
    const dArr = Array.from({ length: maxHorizon }, (_, i) => `D${i}`);
    const byDay = new Map<number, LiveDayFrame>();
    for (const f of verifiedFrames) byDay.set(f.day, f);

    const infS: (number | null)[] = [];
    const expS: (number | null)[] = [];
    const newS: (number | null)[] = [];
    const acuteS: (number | null)[] = [];
    const icuS: (number | null)[] = [];
    const deathS: (number | null)[] = [];

    for (let d = 0; d < maxHorizon; d++) {
      const f = byDay.get(d);
      if (!f || d > displayDay) {
        infS.push(null);
        expS.push(null);
        newS.push(null);
        acuteS.push(null);
        icuS.push(null);
        deathS.push(null);
      } else {
        infS.push(infectiousAgents(f));
        expS.push(f.global_counts?.['E'] ?? null);
        const dailyNew = f.area_metrics
          ? Object.values(f.area_metrics).reduce((acc, m) => acc + Number(m?.new_infections_today || 0), 0)
          : null;
        newS.push(dailyNew);
        const hSum = sumHospitalStatus(f.hospital_status);
        acuteS.push(hSum ? hSum.acute_beds_occupied : null);
        icuS.push(hSum ? hSum.icu_beds_occupied : null);
        deathS.push(f.cumulative_deaths ?? f.global_counts['D'] ?? null);
      }
    }
    return {
      activeInfectiousSeries: infS,
      activeExposedSeries: expS,
      newDailySeries: newS,
      acuteBedSeries: acuteS,
      icuBedSeries: icuS,
      cumulativeDeathSeries: deathS,
      daysArray: dArr,
    };
  }, [verifiedFrames, maxHorizon, displayDay]);

  const curInfectious = infectiousAgents(currentFrame);
  const growthRatio = currentFrame?.exposure_growth_ratio ?? null;
  const hospReg = sumHospitalStatus(currentFrame?.hospital_status);
  const hasCapacity = hospReg !== null;
  const curAcuteBeds = hospReg?.acute_beds_occupied ?? 0;
  const acuteCap = hospReg?.acute_capacity ?? null;
  const curIcuBeds = hospReg?.icu_beds_occupied ?? 0;
  const icuCap = hospReg?.icu_capacity ?? null;
  const curDeaths = currentFrame?.cumulative_deaths ?? currentFrame?.global_counts['D'] ?? null;

  // Backend chip & decision source breakdown (D4)
  const ds = currentFrame?.decision_sources || runnerState?.decision_sources || {};
  const dsInd = ds.llm_individual || 0;
  const dsCoh = ds.llm_cohort || 0;
  const dsCache = ds.cache_llm || 0;
  const dsRule = ds.rule_explicit || 0;
  const dsDeg = ds.degraded || 0;
  const dsTotal = Math.max(1, dsInd + dsCoh + dsCache + dsRule + dsDeg);

  const effBm = runnerState?.behavior_mode_effective || runnerState?.backend || activeJob?.request?.behavior_mode || 'none';
  let backendChip =
    effBm === 'none'
      ? { label: 'Pure Epidemic (none)', cls: 'bg-slate-700 text-slate-200 border-slate-600' }
      : { label: 'Rule, explicit', cls: 'bg-slate-700 text-slate-200 border-slate-600' };
  if (dsDeg > 0) {
    backendChip = { label: `Degraded (${dsDeg.toLocaleString()})`, cls: 'bg-[#F1F5F9]0/20 text-amber-300 border-amber-500/50' };
  } else if (dsCache > 0 && dsInd + dsCoh > 0) {
    backendChip = { label: `LLM + Cache (${ds.model || 'Gemini'})`, cls: 'bg-[#F1F5F9]0/20 text-blue-300 border-blue-500/50' };
  } else if (dsInd + dsCoh > 0 || (effBm && !['rule', 'none'].includes(effBm))) {
    backendChip = { label: `LLM Live (${ds.model || effBm})`, cls: 'bg-[#F1F5F9]0/20 text-emerald-300 border-emerald-500/50' };
  }

  // State pill (D4)
  const getStatePill = () => {
    if (delayedPolling) {
      return { label: 'Live feed delayed, using polling', cls: 'bg-[#FFF6E5] text-[#9E6A12] border border-[#FBBF24]/30' };
    }
    if (connection === 'reconnecting' || connection === 'polling') {
      return { label: connection === 'polling' ? 'Polling' : 'Reconnecting', cls: 'bg-[#FFF6E5] text-[#9E6A12] border border-[#FBBF24]/30' };
    }
    const st = runnerState?.state || (activeJob?.status.toLowerCase() ?? 'idle');
    if (st === 'preparing' || st === 'preflighting') return { label: 'Preparing', cls: 'bg-[#2563EB]/15 text-[#0F172A] border border-[#2563EB]/30' };
    if (st === 'running') return { label: 'Running', cls: 'bg-[#DBEAFE] text-[#0F172A] border border-[#A6E22E]' };
    if (st === 'paused') return { label: 'Paused', cls: 'bg-[#FFF6E5] text-[#9E6A12] border border-[#FBBF24]/30' };
    if (st === 'completed') return { label: 'Completed', cls: 'bg-[#34D399]/15 text-[#2563EB] border border-[#34D399]/30' };
    if (st === 'backend_error' || st === 'failed') return { label: 'Error', cls: 'bg-[#F28B95]/15 text-[#B83B47] border border-[#F28B95]/30' };
    if (st === 'interrupted') return { label: 'Interrupted', cls: 'bg-amber-50 text-amber-800 border border-amber-200' };
    if (st === 'stopped') return { label: 'Stopped', cls: 'bg-[#F1F5F9] text-[#64748B] border border-[#94A3B8]' };
    return { label: 'Idle', cls: 'bg-[#F1F5F9] text-[#64748B] border border-[#E2E8F0]' };
  };
  const statePill = getStatePill();

  const chartSeries: any[] = [
    {
      name: 'Active infectious (raw)',
      type: 'line',
      smooth: false,
      showSymbol: false,
      data: activeInfectiousSeries,
      itemStyle: { color: CHART_PALETTE.periwinkle },
      lineStyle: { width: 3 },
      areaStyle: {
        color: {
          type: 'linear',
          x: 0,
          y: 0,
          x2: 0,
          y2: 1,
          colorStops: [
            { offset: 0, color: 'rgba(138, 139, 254, 0.22)' },
            { offset: 1, color: 'rgba(138, 139, 254, 0.01)' },
          ],
        },
      },
    },
    {
      name: 'Active exposed (E)',
      type: 'line',
      smooth: false,
      showSymbol: false,
      data: activeExposedSeries,
      itemStyle: { color: '#38BDF8' },
      lineStyle: { width: 1.75 },
    },
    {
      name: 'New daily infections',
      type: 'bar',
      data: newDailySeries,
      itemStyle: { color: 'rgba(37, 99, 235, 0.35)' },
    },
    {
      name: 'Cumulative Deaths',
      type: 'line',
      yAxisIndex: 1,
      smooth: false,
      showSymbol: false,
      data: cumulativeDeathSeries,
      itemStyle: { color: CHART_PALETTE.danger },
      lineStyle: { width: 2, type: 'dashed' },
    },
  ];
  if (hasCapacity) {
    chartSeries.push(
      { name: 'Simulated acute occupancy', type: 'line', yAxisIndex: 0, smooth: false, showSymbol: false, data: acuteBedSeries, itemStyle: { color: CHART_PALETTE.lime }, lineStyle: { width: 2 } },
      { name: 'Simulated ICU occupancy', type: 'line', yAxisIndex: 0, smooth: false, showSymbol: false, data: icuBedSeries, itemStyle: { color: CHART_PALETTE.warning }, lineStyle: { width: 2 } }
    );

  }

  const chartOption = {
    tooltip: BASE_TOOLTIP,
    legend: { ...BASE_LEGEND, left: 0, right: 'auto', top: 0 },
    grid: { left: 52, right: 56, top: 48, bottom: 26 },
    xAxis: { ...BASE_X_AXIS, type: 'category', data: daysArray },
    yAxis: [
      { ...BASE_Y_AXIS, type: 'value', name: 'Simulated agents' },
      { ...BASE_Y_AXIS, type: 'value', name: 'Deaths (raw)', nameTextStyle: { color: CHART_PALETTE.danger, fontSize: 10 }, axisLabel: { color: CHART_PALETTE.danger, fontSize: 10 }, splitLine: { show: false } },
    ],
    series: chartSeries,
  };

  const sampledAgents = currentFrame?.sampled_agents || [];
  const areaMetrics = currentFrame?.area_metrics || {};
  const canRecover = runnerState?.state === 'interrupted' && runnerState.atomic_day_storage;
  const isPausedState = runnerState?.state === 'paused';
  const isRunningState = runnerState?.state === 'running';
  const isPreparingState = runnerState?.state === 'preparing' || runnerState?.state === 'preflighting';
  const isBackendError = runnerState?.state === 'backend_error';
  const preflightPasses = formBehaviorMode === 'rule' || formBehaviorMode === 'none' || Boolean(preflight?.ok);

  return (
    <div className="workspace-page relative pb-10">
      {/* Toast Banner */}
      {toast && (
        <div
          role={toast.kind === 'error' ? 'alert' : 'status'}
          className={`fixed bottom-5 right-5 z-50 px-4 py-3 rounded-2xl shadow-lg border text-xs font-medium flex items-center gap-3 max-w-md ${toast.kind === 'error'
            ? 'bg-[#F28B95]/15 text-[#B83B47] border-[#F28B95]/30'
            : toast.kind === 'success'
              ? 'bg-[#34D399]/15 text-[#2563EB] border-[#34D399]/30'
              : 'bg-white/95 text-[#0F172A] border-[#E2E8F0]'
            }`}
        >
          <span>{toast.message}</span>
          <button onClick={() => setToast(null)} className="text-[#64748B] hover:text-[#0F172A]">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      <div className="max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-8 pt-6 space-y-6">
        <header className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-5 border-b border-[#D8E3EE]">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl sm:text-[1.75rem] font-semibold tracking-tight text-[#0F2236]">
                Simulation Control Center
              </h1>
              {activeJobId && (
                <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wider ${statePill.cls}`}>
                  {statePill.label}
                </span>
              )}
            </div>
            <p className="text-sm text-[#526A82]">
              Monitor live regional spread, inspect sampled agent trajectories, and manage real-time interventions.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-[#526A82] uppercase tracking-wider font-semibold">Run</span>
              <DarkSelect
                ariaLabel="Active Run"
                value={activeJobId}
                onValueChange={(val) => setSearchParams({ jobId: val })}
                className="min-w-[260px] max-w-[340px] h-9 rounded-full"
                options={validJobs.map((j) => ({
                  value: j.job_id,
                  label: `${j.job_id} · ${j.request?.scenario_id || 'scenario'} (${j.status})`,
                  description: `${(j.request?.scale_agents || 0).toLocaleString()} agents · ${j.total_days}d`,
                }))}
              />
            </div>

            <EpiButton variant="primary" size="md" onClick={() => setLaunchModalOpen(true)}>
              <Play className="w-3.5 h-3.5" />
              <span>New Run</span>
            </EpiButton>

            <EpiButton variant="secondaryLight" size="md" onClick={() => navigate('/case-file')}>
              <span>Case File</span>
            </EpiButton>
          </div>
        </header>

        {!activeJobId ? (
          <EmptyStateCard
            icon={Activity}
            eyebrow="No Simulation Selected"
            title="Select an existing run or start a new simulation"
            description="No simulation run is currently active in the URL context. Choose a run from the Run selector above, launch a new simulation directly, or return to Case File to configure and compile a scenario."
            actions={
              <>
                <EpiButton variant="primary" size="lg" onClick={() => setLaunchModalOpen(true)}>
                  <Play className="w-3.5 h-3.5" />
                  <span>New Simulation Run</span>
                </EpiButton>
                <EpiButton variant="secondaryLight" size="lg" onClick={() => navigate('/case-file')}>
                  <span>Return to Case File</span>
                </EpiButton>
              </>
            }
          />
        ) : (
          <>
      {/* Server-Driven Status Header (Light Reference 2 Cockpit Strip) */}
      <div className="bg-white text-[#0F172A] px-4 sm:px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs border border-[#D8E3EE] rounded-2xl">
        <div className="flex flex-wrap items-center gap-3 min-w-0">
          <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold uppercase tracking-wider ${statePill.cls}`}>
            {statePill.label}
          </span>
          <span className="font-mono text-[#64748B]">
            Job <span className="text-[#0F172A] font-semibold">{activeJobId}</span>
          </span>
          <span className="text-[#CBD5E1]">/</span>
          <span className="font-mono text-[#0F172A] font-semibold tabular-nums">
            {runnerState && runnerState.current_day >= 0
              ? `Last committed day ${runnerState.current_day}`
              : 'No committed day yet'}
          </span>
          {currentFrame?.date_iso && (
            <span className="font-mono text-[#64748B]">({currentFrame.date_iso})</span>
          )}
          {etaSec !== null && isRunningState && (
            <span className="font-mono text-[#64748B] tabular-nums">ETA {etaSec.toFixed(1)}s</span>
          )}
        </div>

        <div className="flex items-center gap-4 font-mono text-[11px]">
          <div className="flex items-center gap-1.5 text-[#64748B]" title="Wall time per simulation day">
            <Clock className="w-3.5 h-3.5 text-[#2563EB]" strokeWidth={1.75} />
            <span className="tabular-nums text-[#0F172A]">{currentFrame?.wall_time_sec ? `${(currentFrame.wall_time_sec * 1000).toFixed(1)} ms wall time / sim day` : '—'}</span>
            {runnerState?.checkpoint_day != null && (
              <span className="tabular-nums">Checkpoint day {runnerState.checkpoint_day}</span>
            )}
            {runnerState?.backend_error_code && (
              <span role="status">Provider status · {runnerState.backend_error_code.replace(/_/g, ' ')}</span>
            )}
          </div>

          {(ds.llm_latency_ms || 0) > 0 && (
            <div className="flex items-center gap-1.5 text-[#64748B] tabular-nums">
              <Zap className="w-3.5 h-3.5 text-[#D97706]" strokeWidth={1.75} />
              <span>LLM {ds.llm_latency_ms} ms · {currentFrame?.decisions_per_sec?.toFixed(1) || 0} dec/s</span>
            </div>
          )}

          <div className="flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white border border-[#E2E8F0] text-[11px] font-medium text-[#0F172A]">
            <Cpu className="w-3 h-3 text-[#2563EB]" strokeWidth={1.75} />
            <span>{backendChip.label}</span>
          </div>

          <button
            onClick={() => setReducedMotion(!reducedMotion)}
            className={`flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] border transition ${reducedMotion ? 'bg-[#FEF3C7] text-[#92400E] border-[#F59E0B]/30' : 'bg-white text-[#64748B] border-[#E2E8F0] hover:text-[#0F172A]'
              }`}
          >
            {reducedMotion ? <EyeOff className="w-3 h-3" /> : <Eye className="w-3 h-3" />}
            <span>{reducedMotion ? 'Reduced Motion' : 'Motion: ON'}</span>
          </button>
        </div>
      </div>

      {/* Single Clean Continuous Progress Indicator */}
      {(() => {
        const pct = Math.round((runnerState?.progress ?? 0) * 100);
        const isErr = isBackendError || runnerState?.state === 'failed';
        const barBg = isErr
          ? 'bg-[#DC2626]'
          : isCompleted
            ? 'bg-[#059669]'
            : 'bg-gradient-to-r from-[#2563EB] to-[#60A5FA]';
        return (
          <div className="bg-[#F8FAFC] px-6 py-2 border-b border-[#E2E8F0] flex items-center gap-4">
            <div className="flex-1 h-1.5 bg-[#E2E8F0] rounded-full overflow-hidden">
              <div className={`h-full rounded-full transition-all duration-300 ${barBg}`} style={{ width: `${pct}%` }} />
            </div>
            <span className="text-[11px] font-mono tabular-nums text-[#475569] shrink-0">
              {pct}%{runnerState && runnerState.current_day >= 0 ? ` · Day ${runnerState.current_day} committed` : ''}
            </span>
          </div>
        );
      })()}

      {/* Scientific Execution Toolbar (Grouped by Purpose) */}
      <div className="bg-white border-b border-[#E2E8F0] px-6 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          {/* Group 1: Run Management */}
          <div className="flex flex-wrap items-center gap-2 min-w-0">
            <span className="text-[10px] text-[#64748B] uppercase font-semibold tracking-wider shrink-0">Run</span>
            <DarkSelect
              ariaLabel="Active Run"
              value={activeJobId}
              onValueChange={(val) => setSearchParams({ jobId: val })}
              className="max-w-[min(340px,74vw)] h-8 rounded-full"
              options={validJobs.map((j) => ({
                value: j.job_id,
                label: `${j.job_id} · ${j.request?.scenario_id || 'scenario'} (${j.status})`,
                description: `${(j.request?.scale_agents || 0).toLocaleString()} agents · ${j.total_days}d`,
              }))}
            />
            <button
              onClick={() => setLaunchModalOpen(true)}
              className="h-8 inline-flex items-center gap-1.5 px-4 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-xs font-semibold shadow-sm transition-colors shrink-0"
            >
              <PlusCircle className="w-3.5 h-3.5" />
              <span>New Run</span>
            </button>
          </div>

          {(isRunningState || isPausedState || isBackendError || (isCompleted && liveFrames.length > 0)) && (
            <span className="hidden sm:inline-block h-5 w-px bg-[#F1F5F9]" />
          )}

          {/* Group 2: Execution */}
          {isRunningState && (
            <button
              onClick={handlePause}
              className="h-8 px-3 rounded-full bg-[#FBBF24]/15 hover:bg-[#FBBF24]/25 text-[#9E6A12] border border-[#FBBF24]/30 font-medium text-xs inline-flex items-center gap-1.5 transition-colors"
            >
              <Pause className="w-3.5 h-3.5" />
              <span>Pause</span>
            </button>
          )}

          {canRecover && (
            <button onClick={handleResume} className="epi-button">
              Resume from committed day
            </button>
          )}
          {isPausedState && (
            <>
              <button
                onClick={handleResume}
                className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs flex items-center gap-1.5"
              >
                <Play className="w-3.5 h-3.5" />
                <span>Resume</span>
              </button>
              <button
                onClick={() => handleStep(1)}
                className="px-2.5 py-1.5 rounded-lg bg-[#F1F5F9] hover:bg-[#F1F5F9] text-[#0F172A] font-semibold text-xs"
              >
                +1 Day
              </button>
              <button
                onClick={() => handleStep(7)}
                className="px-2.5 py-1.5 rounded-lg bg-[#F1F5F9] hover:bg-[#F1F5F9] text-[#0F172A] font-semibold text-xs"
              >
                +7 Days
              </button>
            </>
          )}

          {(isRunningState || isPausedState || isBackendError) && (
            <button
              onClick={handleStop}
              className="h-8 px-3 rounded-full bg-[#D65C68]/15 hover:bg-[#D65C68]/25 text-[#C24150] border border-[#D65C68]/35 font-medium text-xs inline-flex items-center gap-1.5 transition-colors"
            >
              <Square className="w-3 h-3" />
              <span>Stop</span>
            </button>
          )}

          {/* Post-completion Replay Playback Controls */}
          {isCompleted && liveFrames.length > 0 && (
            <div className="h-8 flex items-center gap-2 bg-[#F1F5F9] px-3 rounded-full border border-[#E2E8F0]">
              <button
                onClick={() => {
                  if (replayDay === null || replayDay >= maxComputedDay) setReplayDay(0);
                  setIsReplaying(!isReplaying);
                }}
                className="text-xs font-semibold text-[#0F172A] flex items-center gap-1"
              >
                {isReplaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                <span>{isReplaying ? 'Pause' : 'Replay'}</span>
              </button>
              <span className="text-[10px] text-[#64748B] uppercase font-medium hidden md:inline">playback:</span>
              {[1, 2, 5].map((spd) => (
                <button
                  key={spd}
                  onClick={() => setReplaySpeed(spd)}
                  className={`px-2 py-0.5 rounded-full text-[11px] font-mono transition-colors ${replaySpeed === spd ? 'bg-[#2563EB] text-white font-semibold' : 'text-[#64748B] hover:text-[#0F172A]'
                    }`}
                >
                  {spd} d/s
                </button>
              ))}
            </div>
          )}
        </div>

        {/* Group 3 & 4: Intervention, Exploration & Status */}
        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={() => setInterveneModalOpen(true)}
            disabled={!!runnerState?.atomic_day_storage || (!isRunningState && !isPausedState)}
            title={runnerState?.atomic_day_storage ? 'Change interventions in a newly reviewed case' : undefined}
            className="h-8 inline-flex items-center gap-1.5 px-3 rounded-full bg-amber-50 hover:bg-amber-100 border border-amber-200 disabled:opacity-40 text-amber-800 text-xs font-medium transition-colors"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            <span>Inject Intervention</span>
          </button>
          <button
            onClick={() => setBranchModalOpen(true)}
            disabled={liveFrames.length === 0}
            className="h-8 inline-flex items-center gap-1.5 px-3 rounded-full bg-[#F8FAFC] hover:bg-[#F1F5F9] border border-[#E2E8F0] disabled:opacity-40 text-[#0F172A] text-xs font-medium transition-colors"
          >
            <GitBranch className="w-3.5 h-3.5 text-[#2563EB]" />
            <span>Branch Timeline</span>
          </button>
          <span className="hidden sm:inline-block h-5 w-px bg-[#E2E8F0]" />
          <Link to={runLink('/validation', activeJobId)}>
            <TrustBadge status={valCard?.status} size="sm" />
          </Link>
        </div>
      </div>

      {/* Main Content */}
      <div className="p-4 sm:p-6 space-y-6 max-w-7xl mx-auto w-full">
        {/* R6-A/E: Persistent SYNTHETIC DATA & DEMO MODE Banners */}
        {(runnerState?.synthetic || currentFrame?.synthetic || runnerState?.region_loaded === 'reference_london') && (
          <div className="flex flex-wrap items-center justify-between gap-3 bg-amber-50/80 border border-amber-200 rounded-2xl px-4 py-3 text-amber-900 text-xs">
            <div className="flex items-center gap-2.5">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
              <span className="font-semibold uppercase tracking-wider">
                {runnerState?.synthetic || currentFrame?.synthetic ? 'SYNTHETIC DATA' : 'DEMO MODE'}
              </span>
              <span className="text-[#334155]">
                Region loaded: <code className="font-mono font-semibold text-[#0F172A]">{runnerState?.region_loaded || currentFrame?.region_loaded || 'unknown'}</code>
                {' · '}Pack status: <code className="font-mono text-[#0F172A]">{runnerState?.pack_status || currentFrame?.pack_status || 'synthetic'}</code>
                {runnerState?.behavior_mode_effective && (
                  <>
                    {' · '}Behavior: <code className="font-mono font-semibold text-[#0F172A]">{runnerState.behavior_mode_effective}</code>
                    <span className="text-[#64748B]"> ({runnerState.behavior_mode_source || 'scenario'})</span>
                  </>
                )}
              </span>
            </div>
            {runnerState?.region_loaded === 'reference_london' && (
              <span className="px-2.5 py-0.5 rounded-full bg-amber-100 border border-amber-200 text-amber-900 font-medium text-[11px]">
                Partial Pack (capacity/venues missing)
              </span>
            )}
          </div>
        )}

        {/* R6-E: Extinguished Outbreak Banner */}
        {isCompleted && curInfectious === 0 && currentFrame?.global_counts?.E === 0 && (
          <div className="bg-emerald-50/70 border border-emerald-200 rounded-2xl px-4 py-3 flex items-center gap-3 text-emerald-800 text-xs font-medium">
            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
            <span>
              <strong className="text-[#0F172A]">Outbreak Extinguished:</strong> Zero active infectious or exposed cases remain at Day {displayDay}.
            </span>
          </div>
        )}

        {/* Preparing Population Banner */}
        {isPreparingState && (
          <div className="bg-blue-50 border border-blue-200 rounded-2xl p-4 flex items-center gap-3 text-blue-800 text-xs font-medium">
            <Loader2 className="w-4 h-4 animate-spin text-[#2563EB]" />
            <span>{runnerState?.reason || 'Preparing population...'}</span>
          </div>
        )}

        {/* Inline Backend Error Card (D5) */}
        {(isBackendError || runnerState?.state === 'failed') && (
          <div className="bg-[#F28B95]/15 border border-[#F28B95]/30 rounded-2xl p-5 space-y-3 text-[#7A1F29]">
            <div className="flex items-start gap-3">
              <AlertTriangle className="w-5 h-5 text-[#C24150] shrink-0 mt-0.5" />
              <div className="space-y-1 flex-1 min-w-0">
                <h4 className="text-sm font-semibold text-[#C24150]">
                  {isBackendError ? `LLM Backend Error at Day ${displayDay}` : 'Simulation Failed'}
                </h4>
                <p className="text-xs text-[#0F172A] font-mono break-words">{runnerState?.reason || hookError}</p>
                {preflight?.remediation && (
                  <p className="text-xs text-[#64748B]">Remediation: {preflight.remediation}</p>
                )}
              </div>
            </div>
            {isBackendError && (
              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  onClick={handleRetry}
                  className="px-3.5 py-1.5 rounded-full bg-[#DBEAFE] hover:bg-[#DBEAFE] text-[#0F172A] text-xs font-semibold transition-colors"
                >
                  Retry
                </button>

                <button
                  onClick={handleStop}
                  className="px-3.5 py-1.5 rounded-full bg-[#F1F5F9] hover:bg-[#E6E4F0] text-[#0F172A] border border-[#E2E8F0] text-xs font-medium transition-colors"
                >
                  Stop
                </button>
              </div>
            )}
          </div>
        )}

        <RunPopulationSummary jobId={activeJobId} />
        {/* Reference 2: Asymmetric Telemetry & Clinical Capacity Row */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Primary Epidemiological Command Card (compact dark focus card per Reference 2) */}
          <DarkMetricPanel
            className="lg:col-span-5 flex flex-col justify-between"
            eyebrow="Exposure growth · adjacent 5-day windows"
            badge={`Day ${displayDay}`}
            badgeTone="periwinkle"
          >
            <div className="space-y-4">
              <div className="flex items-baseline gap-3">
                <span
                  className={`text-4xl font-light font-mono tabular-nums tracking-tight ${
                    growthRatio === null ? 'text-slate-400' : growthRatio > 1.0 ? 'text-rose-300' : 'text-[#CCF381]'
                  }`}
                >
                  {growthRatio !== null ? growthRatio.toFixed(2) : '—'}
                </span>
                <span className="text-xs text-slate-300">
                  {growthRatio !== null ? (growthRatio > 1.0 ? 'More exposures' : 'Stable or fewer exposures') : 'Unavailable'}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-4 pt-4 border-t border-white/10">
                <FeaturedMetric
                  label="Infectious agents (raw)"
                  value={curInfectious?.toLocaleString() ?? '—'}
                  tone="periwinkle"
                />
                <FeaturedMetric
                  label="Cumulative Deaths"
                  value={curDeaths?.toLocaleString() ?? '—'}
                  tone="white"
                />
              </div>
            </div>
          </DarkMetricPanel>

          {/* Clinical Capacity Cluster */}
          <div className="lg:col-span-7 grid grid-cols-1 sm:grid-cols-2 gap-5">
            <div className="surface-panel p-5 rounded-2xl flex flex-col justify-between space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] uppercase font-semibold text-[#64748B] tracking-wider">Acute General Beds</span>
              </div>
              <p className="text-sm">{hasCapacity ? curAcuteBeds.toLocaleString() : 'Unavailable'} simulated occupants</p>
              <p className="text-xs text-slate-600">Configured beds in source data: {acuteCap?.toLocaleString() ?? 'unavailable'}</p>

            </div>

            <div className="surface-panel p-5 rounded-2xl flex flex-col justify-between space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-[11px] uppercase font-semibold text-[#64748B] tracking-wider">ICU / Critical Care</span>
              </div>
              <p className="text-sm">{hasCapacity ? curIcuBeds.toLocaleString() : 'Unavailable'} simulated occupants</p>
              <p className="text-xs text-slate-600">Configured beds in source data: {icuCap?.toLocaleString() ?? 'unavailable'}</p>

            </div>
          </div>
        </div>

        {/* Trajectory Chart + Sampled Agents (Reference 2 asymmetric workspace split) */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Sampled Agents Spatial Field */}
          <div className="lg:col-span-5 surface-panel rounded-2xl p-5 space-y-3 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between pb-2.5 border-b border-[#E2E8F0]">
                <span className="text-xs font-semibold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                  <Users className="w-3.5 h-3.5 text-[#2563EB]" />
                  Sampled Agents (n={sampledAgents.length})
                </span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-blue-50 text-[#2563EB]">
                  Day {displayDay}
                </span>
              </div>
              <div className="mt-3">
                <SampledAgentsCanvas
                  agents={sampledAgents}
                  areaNameMap={areaNameMap}
                  reducedMotion={reducedMotion}
                  onSelectAgent={(id) => setInspectAgentId(id)}
                />
              </div>
            </div>
          </div>

          <div className="lg:col-span-7 surface-panel rounded-2xl p-6 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-[#0F172A] flex items-center gap-2">
                <Activity className="w-4 h-4 text-[#2563EB]" />
                Outbreak Trajectory Curves
              </span>
              <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#F1F5F9] text-[#64748B]">
                Day {displayDay} / {maxHorizon}
              </span>
            </div>
            {verifiedFrames.length === 0 ? (
              <div className="h-[310px] flex items-center justify-center rounded-xl border border-dashed border-[#CBD5E1] bg-[#F8FAFC] text-xs text-[#64748B]">
                {connection === 'connecting' || connection === 'open' || isPreparingState || isRunningState
                  ? `Loading persisted frames for ${activeJobId}…`
                  : `No persisted frames available for ${activeJobId}.`}
              </div>
            ) : (
              <ReactECharts
                key={activeJobId}
                notMerge={true}
                lazyUpdate={false}
                option={chartOption}
                style={{ height: '310px', width: '100%' }}
              />
            )}

            {isCompleted && liveFrames.length > 0 && (
              <div className="pt-2 flex items-center gap-3">
                <span className="font-mono text-xs text-[#64748B] font-semibold">D0</span>
                <input
                  type="range"
                  min={0}
                  max={Math.max(1, maxComputedDay)}
                  value={displayDay}
                  onChange={(e) => {
                    setIsReplaying(false);
                    setReplayDay(Number(e.target.value));
                  }}
                  className="flex-1 h-2 bg-[#F1F5F9] rounded-lg appearance-none cursor-pointer accent-[#2563EB]"
                />
                <span className="font-mono text-xs text-[#64748B] font-semibold">D{maxComputedDay}</span>
              </div>
            )}
          </div>
        </div>

        {/* Regional Area Grid & Narrative Feed */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 surface-panel rounded-2xl p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#0F172A] flex items-center gap-2">
                <Layers className="w-3.5 h-3.5 text-[#2563EB]" />
                Area Telemetry (Day {displayDay})
              </h3>
              <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#F1F5F9] text-[#64748B]">
                {Object.keys(areaMetrics).length} Areas
              </span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {Object.entries(areaMetrics).map(([aid, met]) => {
                const areaLabel = areaNameMap.get(aid) || aid;
                const isSelected = selectedAreaId === aid;
                return (
                  <button
                    key={aid}
                    onClick={() => setSelectedAreaId(isSelected ? null : aid)}
                    className={`p-3 rounded-xl border text-left transition-all ${isSelected
                      ? 'border-[#2563EB] bg-blue-50/70 shadow-xs'
                      : 'border-[#E2E8F0] bg-[#F8FAFC] hover:bg-[#F1F5F9] hover:border-slate-300'
                      }`}
                  >
                    <div className="flex justify-between items-center gap-1 mb-1">
                      <span className="font-semibold text-xs text-[#0F172A] truncate" title={areaLabel !== aid ? `${areaLabel} (${aid})` : aid}>
                        {areaLabel}
                      </span>
                      <span className="text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded-full bg-blue-50 text-[#2563EB] shrink-0">
                        {(met.prevalence_rate * 100).toFixed(1)}%
                      </span>
                    </div>
                    {areaLabel !== aid && (
                      <div className="text-[10px] font-mono text-[#64748B] truncate mb-0.5">{aid}</div>
                    )}
                    <div className="text-sm font-semibold font-mono tabular-nums text-[#0F172A]">{met.active_infections} active</div>
                    <div className="text-[10px] font-mono text-[#64748B] mt-0.5">
                      +{met.new_infections_today} new · {Math.round(met.mean_compliance * 100)}% comp
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="surface-panel rounded-2xl p-6 space-y-3 flex flex-col">
            <div className="flex items-center justify-between pb-2.5 border-b border-[#E2E8F0]">
              <span className="text-xs font-semibold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-[#2563EB]" />
                Event Feed
              </span>
              <div className="flex items-center gap-2">
                <select
                  aria-label="Filter event severity"
                  value={eventSeverityFilter}
                  onChange={(e) => setEventSeverityFilter(e.target.value as any)}
                  className="text-[10px] bg-transparent border border-[#E2E8F0] rounded-full px-2 py-0.5 text-[#0F172A]"
                >
                  <option value="all">All</option>
                  <option value="critical">Critical</option>
                  <option value="warning">Warning</option>
                  <option value="info">Info</option>
                </select>
                {activeJobId && (
                  <button onClick={() => navigate(`/agents?jobId=${activeJobId}`)} className="text-[10px] text-white bg-[#2563EB] px-2.5 py-0.5 rounded-full font-semibold hover:bg-[#1D4ED8]">
                    Agents
                  </button>
                )}
              </div>
            </div>
            <div className="flex-1 max-h-64 overflow-y-auto space-y-2.5 pr-1 text-xs">
              {narrativeFeed.length === 0 ? (
                <div className="text-[11px] text-[#64748B] italic py-4 text-center">No events matching filter</div>
              ) : (
                narrativeFeed.map((ev, idx) => (
                  <div key={`${ev.day}-${idx}`} className="p-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] text-[11px] space-y-1">
                    <div className="flex justify-between items-center font-mono text-[10px] text-[#64748B]">
                      <span className="inline-flex items-center gap-1.5">
                        <span className="w-1.5 h-1.5 rounded-full bg-[#2563EB]" />
                        Day {ev.day}
                      </span>
                      <span className="uppercase font-semibold px-1.5 py-0.2 rounded bg-white border border-[#E2E8F0] text-[#0F172A]">
                        {ev.severity}
                      </span>
                    </div>
                    <p className="font-medium text-[#0F172A]">{ev.message}</p>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
          </>
        )}
      </div>

      {/* Launch Modal (D1: One Flow + Preflight + Limits) */}
      {launchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 backdrop-blur-sm">
          <div className="control-dialog w-full max-w-lg bg-white/95 border border-[#E2E8F0] rounded-2xl p-6 shadow-2xl text-[#0F172A] space-y-4">
            <div className="flex justify-between items-center pb-3 border-b border-[#E2E8F0]">
              <h3 className="text-base font-bold flex items-center gap-2">
                <Play className="w-4 h-4 text-[#2563EB] fill-blue-600" />
                Run Simulation
              </h3>
              <button onClick={() => setLaunchModalOpen(false)} className="text-[#64748B] hover:text-[#0F172A]">
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleLaunchSubmit} className="space-y-4 text-xs">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-[#64748B] font-semibold mb-1">Region</label>
                  <select value={formRegion} onChange={(e) => setFormRegion(e.target.value)} className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2">
                    {regions?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-[#64748B] font-semibold mb-1">Disease Pathogen</label>
                  <select value={formDisease} onChange={(e) => setFormDisease(e.target.value)} className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2">
                    {diseases?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-[#64748B] font-semibold mb-1">Scenario</label>
                  <select value={formScenario} onChange={(e) => setFormScenario(e.target.value)} className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2">
                    {scenarios?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-[#64748B] font-semibold mb-1">Behavior Mode</label>
                  <select
                    value={formBehaviorMode}
                    onChange={(e) => handleBehaviorModeChange(e.target.value as any)}
                    className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2"
                  >
                    <option value="decision_model">Gemini Decision 1 (LLM Probabilities)</option>
                    <option value="full_agent">Full Agent Reasoning (LLM Deliberation)</option>
                    <option value="student">Student Local LLM (Ollama)</option>
                    <option value="rule">Rule-based (no LLM)</option>
                    <option value="none">Pure Epidemic (No Behavior)</option>
                  </select>
                </div>
              </div>

              {/* Preflight Status Line */}
              <div
                className={`p-3 rounded-xl border text-[11px] flex items-center justify-between gap-2 ${preflightLoading
                  ? 'bg-[#F8FAFC] border-[#E2E8F0] text-[#64748B]'
                  : preflightFallbackWarning
                    ? 'bg-[#F1F5F9] border-[#E2E8F0] text-[#9E6A12]'
                    : preflight?.ok
                      ? 'bg-[#F1F5F9] border-[#E2E8F0] text-[#1E7A60]'
                      : 'bg-[#F1F5F9] border-[#E2E8F0] text-[#C24150]'
                  }`}
              >
                <div className="flex items-start gap-2">
                  {preflightLoading ? (
                    <Loader2 className="w-4 h-4 animate-spin shrink-0" />
                  ) : preflightFallbackWarning ? (
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  ) : preflight?.ok ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                  ) : (
                    <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                  )}
                  <div>
                    <div className="font-semibold">
                      {preflightLoading ? 'Checking LLM connectivity...' : preflight?.message || 'Select mode to check connectivity'}
                    </div>
                    {!preflightLoading && preflight?.remediation && (
                      <div className="text-[10px] opacity-90 mt-0.5">{preflight.remediation}</div>
                    )}
                  </div>
                </div>
                {(formBehaviorMode !== 'rule' && formBehaviorMode !== 'none') || preflightFallbackWarning ? (
                  <button
                    type="button"
                    onClick={() => {
                      if (preflightFallbackWarning) {
                        handleBehaviorModeChange('decision_model');
                      } else {
                        runPreflightCheck(formBehaviorMode, true);
                      }
                    }}
                    className="px-2.5 py-1 rounded bg-white/95 border border-[#E2E8F0] text-[#0F172A] font-semibold hover:bg-[#F1F5F9] shrink-0"
                  >
                    {preflightFallbackWarning ? 'Retry LLM' : 'Re-check'}
                  </button>
                ) : null}
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-[#64748B] font-semibold mb-1">Population</label>
                  <input
                    type="number"
                    min={limits?.min_agents ?? 100}
                    max={limits?.max_agents ?? 100000}
                    step={1000}
                    value={formAgents}
                    onChange={(e) => setFormAgents(Number(e.target.value))}
                    className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[#64748B] font-semibold mb-1">Horizon (Days)</label>
                  <input
                    type="number"
                    min={limits?.min_horizon ?? 1}
                    max={limits?.max_horizon ?? 365}
                    value={formHorizon}
                    onChange={(e) => setFormHorizon(Number(e.target.value))}
                    className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[#64748B] font-semibold mb-1">Deep LLM Agents</label>
                  <input
                    type="number"
                    min={0}
                    max={limits?.max_deep_agents ?? 5000}
                    value={formDeepAgents}
                    onChange={(e) => setFormDeepAgents(Number(e.target.value))}
                    disabled={formBehaviorMode === 'rule' || formBehaviorMode === 'none'}
                    className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2 font-mono disabled:opacity-50"
                  />
                </div>
              </div>

              {resourceEstimate && (
                <div className="p-3 bg-[#F8FAFC] border border-[#E2E8F0] rounded-xl text-[11px] grid grid-cols-3 gap-2 font-mono">
                  <div><span className="text-[#64748B] block">Memory</span>{resourceEstimate.estimated_memory_mb} MB</div>
                  <div><span className="text-[#64748B] block">Est. Time</span>{resourceEstimate.estimated_wallclock_seconds}s</div>
                  <div><span className="text-[#64748B] block">Est. Cost</span>${(resourceEstimate.estimated_cost_usd || 0).toFixed(4)}</div>
                </div>
              )}

              <div className="flex justify-end gap-3 pt-3 border-t border-[#E2E8F0]">
                <button type="button" onClick={() => setLaunchModalOpen(false)} className="px-4 py-2 rounded-lg border border-[#E2E8F0] text-[#64748B]">
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isLaunching || preflightLoading || !preflightPasses}
                  className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-40 text-[#0F172A] font-semibold flex items-center gap-2"
                >
                  {isLaunching ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                  <span>{isLaunching ? 'Starting...' : 'Run simulation'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Intervene Modal */}
      {interveneModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 backdrop-blur-sm">
          <div className="control-dialog w-full max-w-md bg-white/95 border border-[#E2E8F0] rounded-2xl p-6 shadow-2xl space-y-4">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-semibold">Inject Intervention (Day {displayDay})</h3>
              <button onClick={() => setInterveneModalOpen(false)}><X className="w-4 h-4" /></button>
            </div>
            <select id="interventionSelect" className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2.5 text-xs">
              <option value="transit">Emergency Transit Circuit Breaker (-65% travel)</option>
              <option value="mask">Mandatory Indoor Mask Promotion</option>
              <option value="icu">Regional ICU Surge Allocation</option>
            </select>
            <div className="flex justify-end gap-3">
              <button onClick={() => setInterveneModalOpen(false)} className="px-4 py-2 rounded-lg border text-xs">Cancel</button>
              <button
                onClick={() => {
                  const sel = (document.getElementById('interventionSelect') as HTMLSelectElement)?.value;
                  handleInjectIntervention({
                    name: sel === 'mask' ? 'Mandatory Indoor Mask Promotion' : sel === 'icu' ? 'Regional ICU Surge' : 'Transit Circuit Breaker',
                    start_day: displayDay + 1,
                    end_day: maxHorizon,
                    area_id: 'ALL',
                    measure_type: sel === 'mask' ? 'mask_mandate' : 'curfew',
                    stringency: 0.7,
                  });
                }}
                className="px-4 py-2 rounded-lg bg-[#F1F5F9]0 text-[#0F172A] text-xs font-semibold"
              >
                Inject
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Branch Modal */}
      {branchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 backdrop-blur-sm">
          <div className="control-dialog w-full max-w-md bg-white/95 border border-[#E2E8F0] rounded-2xl p-6 shadow-2xl space-y-4">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-semibold">Branch from Day {displayDay}</h3>
              <button onClick={() => setBranchModalOpen(false)}><X className="w-4 h-4" /></button>
            </div>
            <input
              type="text"
              value={branchName}
              onChange={(e) => setBranchName(e.target.value)}
              className="w-full bg-[#F8FAFC] border border-[#E2E8F0] rounded-lg p-2.5 text-xs"
            />
            <div className="flex justify-end gap-3">
              <button onClick={() => setBranchModalOpen(false)} className="px-4 py-2 rounded-lg border text-xs">Cancel</button>
              <button onClick={handleCreateBranch} className="px-4 py-2 rounded-lg bg-blue-600 text-[#0F172A] text-xs font-semibold">
                Fork Run
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Agent Dossier Modal */}
      {inspectAgentId !== null && activeJobId && (
        <AgentDossierModal
          jobId={activeJobId}
          agentId={inspectAgentId}
          onClose={() => setInspectAgentId(null)}
          onSelectAgent={(newId) => setInspectAgentId(newId)}
        />
      )}
    </div>
  );
};
