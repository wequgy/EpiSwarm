import React, { useEffect, useMemo, useState } from 'react';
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
import { TrustBadge } from '../components/TrustBadge';
import { useLiveRun } from '../hooks/useLiveRun';

export const SimulateStage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const urlJobId = searchParams.get('jobId') || '';

  // Server-driven live run hook (WebSocket + reconnect + polling fallback)
  const { state: runnerState, frames: liveFrames, currentDay: liveDay, error: hookError, connection, etaSec, refreshState } =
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

  const validJobs = useMemo(() => {
    const all = (runsList?.jobs || []).filter((j) => !j.is_mock);
    return [...all].sort(
      (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    );
  }, [runsList?.jobs]);

  // Only select initial job if URL has no jobId and list has loaded
  useEffect(() => {
    if (!urlJobId && validJobs.length > 0) {
      setSearchParams({ jobId: validJobs[0].job_id }, { replace: true });
    }
  }, [urlJobId, validJobs, setSearchParams]);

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
  const [preflightLoading, setPreflightLoading] = useState<boolean>(false);
  const [isLaunching, setIsLaunching] = useState<boolean>(false);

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

  // On modal open: pick best preflight-verified backend (D-3)
  useEffect(() => {
    if (!launchModalOpen) return;
    let cancelled = false;
    (async () => {
      const res = await runPreflightCheck('decision_model', false);
      if (cancelled) return;
      if (res && !res.ok) {
        setFormBehaviorMode('rule');
        setPreflight({
          ok: true,
          mode: 'rule',
          latency_ms: 0,
          model: 'rule',
          message: `Defaulted to Rule-based (no LLM). (${res.message})`,
          remediation: res.remediation,
          checked_at: res.checked_at,
          key_present: res.key_present,
        });
      } else {
        setFormBehaviorMode('decision_model');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [launchModalOpen]);

  const handleBehaviorModeChange = (nextMode: 'rule' | 'student' | 'decision_model' | 'full_agent' | 'none') => {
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
  const handlePause = async () => {
    if (!activeJobId) return;
    await api.pauseLiveRun(activeJobId);
    await refreshState();
  };
  const handleResume = async () => {
    if (!activeJobId) return;
    await api.resumeLiveRun(activeJobId);
    await refreshState();
  };
  const handleStop = async () => {
    if (!activeJobId) return;
    await api.stopLiveRun(activeJobId);
    await refreshState();
  };
  const handleStep = async (nDays: number) => {
    if (!activeJobId) return;
    await api.stepLiveRun(activeJobId, nDays);
    await refreshState();
  };
  const handleRetry = async () => {
    if (!activeJobId) return;
    await api.retryLiveRun(activeJobId);
    await refreshState();
    showToast('info', 'Retrying LLM backend...');
  };
  const handleContinueRule = async () => {
    if (!activeJobId) return;
    await api.continueRuleLiveRun(activeJobId);
    await refreshState();
    showToast('info', `Continued in explicit rule mode from Day ${displayDay} (frames marked degraded).`);
  };

  const handleInjectIntervention = async (actionData: any) => {
    if (!activeJobId) return;
    await api.injectLiveIntervention(activeJobId, actionData);
    setInterveneModalOpen(false);
    showToast('success', `Injected ${actionData.name} for Day ${actionData.start_day}.`);
  };

  const handleCreateBranch = async () => {
    if (!activeJobId) return;
    const branchId = `branch_${Date.now().toString(36)}`;
    await api.branchLiveRun(activeJobId, {
      branch_job_id: branchId,
      checkpoint_day: displayDay,
      overrides: { name: branchName },
    });
    setBranchModalOpen(false);
    setSearchParams({ jobId: branchId });
    showToast('success', `Branched counterfactual run ${branchId} from Day ${displayDay}.`);
  };

  // Derived Telemetry (strictly from frames, NO fake fallbacks)
  const currentFrame: LiveDayFrame | undefined = useMemo(
    () => liveFrames.find((f) => f.day === displayDay) || liveFrames[liveFrames.length - 1],
    [liveFrames, displayDay]
  );

  const narrativeFeed = useMemo(() => {
    const events: Array<{ day: number; severity: string; message: string }> = [];
    for (const f of liveFrames) {
      if (f.day <= displayDay && f.narrative_events) {
        for (const ne of f.narrative_events) {
          events.push({ day: f.day, severity: ne.severity, message: ne.message });
        }
      }
    }
    return events;
  }, [liveFrames, displayDay]);

  const maxComputedDay = liveFrames.length > 0 ? liveFrames[liveFrames.length - 1].day : 0;

  const { activeInfectiousSeries, acuteBedSeries, icuBedSeries, cumulativeDeathSeries, daysArray } = useMemo(() => {
    const dArr = Array.from({ length: maxHorizon }, (_, i) => `D${i}`);
    const byDay = new Map<number, LiveDayFrame>();
    for (const f of liveFrames) byDay.set(f.day, f);

    const infS: (number | null)[] = [];
    const acuteS: (number | null)[] = [];
    const icuS: (number | null)[] = [];
    const deathS: (number | null)[] = [];

    for (let d = 0; d < maxHorizon; d++) {
      const f = byDay.get(d);
      if (!f || d > displayDay) {
        infS.push(null);
        acuteS.push(null);
        icuS.push(null);
        deathS.push(null);
      } else {
        infS.push((f.global_counts['I_symp'] || 0) + (f.global_counts['I_asymp'] || 0) + (f.global_counts['I'] || 0));
        acuteS.push(f.hospital_status?.regional_hospitals?.acute_beds_occupied ?? null);
        icuS.push(f.hospital_status?.regional_hospitals?.icu_beds_occupied ?? null);
        deathS.push(f.cumulative_deaths ?? f.global_counts['D'] ?? 0);
      }
    }
    return {
      activeInfectiousSeries: infS,
      acuteBedSeries: acuteS,
      icuBedSeries: icuS,
      cumulativeDeathSeries: deathS,
      daysArray: dArr,
    };
  }, [liveFrames, maxHorizon, displayDay]);

  const curInfectious = currentFrame
    ? (currentFrame.global_counts['I_symp'] || 0) + (currentFrame.global_counts['I_asymp'] || 0) + (currentFrame.global_counts['I'] || 0)
    : 0;
  const curREff = currentFrame?.effective_r ?? null;
  const hospReg = currentFrame?.hospital_status?.regional_hospitals ?? null;
  const hasCapacity = hospReg !== null;
  const curAcuteBeds = hospReg?.acute_beds_occupied ?? 0;
  const acuteCap = hospReg?.acute_capacity ?? null;
  const acuteOccupancyPct = acuteCap && acuteCap > 0 ? Math.round((curAcuteBeds / acuteCap) * 100) : null;
  const curIcuBeds = hospReg?.icu_beds_occupied ?? 0;
  const icuCap = hospReg?.icu_capacity ?? null;
  const icuOccupancyPct = icuCap && icuCap > 0 ? Math.round((curIcuBeds / icuCap) * 100) : null;
  const isIcuBreached = hospReg?.is_breached ?? false;
  const icuUnserved = hospReg?.unserved_today ?? 0;
  const curDeaths = currentFrame?.cumulative_deaths ?? currentFrame?.global_counts['D'] ?? 0;

  // Backend chip & decision source breakdown (D4)
  const ds = currentFrame?.decision_sources || runnerState?.decision_sources || {};
  const dsInd = ds.llm_individual || 0;
  const dsCoh = ds.llm_cohort || 0;
  const dsCache = ds.cache_llm || 0;
  const dsRule = ds.rule_explicit || 0;
  const dsDeg = ds.degraded || 0;
  const dsTotal = Math.max(1, dsInd + dsCoh + dsCache + dsRule + dsDeg);

  let backendChip = { label: 'Rule, explicit', cls: 'bg-slate-700 text-slate-200 border-slate-600' };
  if (dsDeg > 0) {
    backendChip = { label: `Degraded (${dsDeg.toLocaleString()})`, cls: 'bg-amber-500/20 text-amber-300 border-amber-500/50' };
  } else if (dsCache > 0 && dsInd + dsCoh > 0) {
    backendChip = { label: `LLM + Cache (${ds.model || 'Gemini'})`, cls: 'bg-blue-500/20 text-blue-300 border-blue-500/50' };
  } else if (dsInd + dsCoh > 0 || (runnerState?.backend && !['rule', 'none'].includes(runnerState.backend))) {
    backendChip = { label: `LLM Live (${ds.model || runnerState?.backend})`, cls: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/50' };
  }

  // State pill (D4)
  const getStatePill = () => {
    if (connection === 'reconnecting' || connection === 'polling') {
      return { label: connection === 'polling' ? 'Polling' : 'Reconnecting', cls: 'bg-amber-500 text-slate-950' };
    }
    const st = runnerState?.state || (activeJob?.status.toLowerCase() ?? 'idle');
    if (st === 'preparing' || st === 'preflighting') return { label: 'Preparing', cls: 'bg-blue-500 text-white' };
    if (st === 'running') return { label: 'Running', cls: 'bg-emerald-500 text-slate-950' };
    if (st === 'paused') return { label: 'Paused', cls: 'bg-amber-400 text-slate-950' };
    if (st === 'completed') return { label: 'Completed', cls: 'bg-indigo-500 text-white' };
    if (st === 'backend_error' || st === 'failed') return { label: 'Error', cls: 'bg-rose-600 text-white' };
    if (st === 'stopped') return { label: 'Stopped', cls: 'bg-slate-500 text-white' };
    return { label: 'Idle', cls: 'bg-slate-600 text-slate-200' };
  };
  const statePill = getStatePill();

  const chartSeries: any[] = [
    {
      name: 'Active Infectious',
      type: 'line',
      smooth: true,
      data: activeInfectiousSeries,
      itemStyle: { color: '#f59e0b' },
      lineStyle: { width: 3 },
    },
    {
      name: 'Cumulative Deaths',
      type: 'line',
      smooth: true,
      data: cumulativeDeathSeries,
      itemStyle: { color: '#e11d48' },
      lineStyle: { width: 1.5, type: 'dashed' },
    },
  ];
  if (hasCapacity) {
    chartSeries.push(
      { name: 'Acute Bed Demand', type: 'line', smooth: true, data: acuteBedSeries, itemStyle: { color: '#2563eb' }, lineStyle: { width: 2 } },
      { name: 'ICU Demand', type: 'line', smooth: true, data: icuBedSeries, itemStyle: { color: '#7c3aed' }, lineStyle: { width: 2 } }
    );
    if (icuCap !== null) {
      chartSeries.push({
        name: 'ICU Capacity',
        type: 'line',
        data: Array(maxHorizon).fill(icuCap),
        itemStyle: { color: '#ef4444' },
        lineStyle: { type: 'dashed', width: 1.5 },
        symbol: 'none',
      });
    }
  }

  const chartOption = {
    tooltip: { trigger: 'axis', backgroundColor: '#0f172a', borderColor: '#334155', textStyle: { color: '#f8fafc', fontSize: 12 } },
    legend: { top: 0, textStyle: { color: '#475569', fontSize: 11 } },
    grid: { left: 48, right: 20, top: 36, bottom: 26 },
    xAxis: { type: 'category', data: daysArray, axisLabel: { color: '#64748b', fontSize: 10 } },
    yAxis: { type: 'value', axisLabel: { color: '#64748b', fontSize: 10 }, splitLine: { lineStyle: { color: '#f1f5f9' } } },
    series: chartSeries,
  };

  const sampledAgents = currentFrame?.sampled_agents || [];
  const areaMetrics = currentFrame?.area_metrics || {};
  const isPausedState = runnerState?.state === 'paused';
  const isRunningState = runnerState?.state === 'running';
  const isPreparingState = runnerState?.state === 'preparing' || runnerState?.state === 'preflighting';
  const isBackendError = runnerState?.state === 'backend_error';
  const preflightPasses = formBehaviorMode === 'rule' || formBehaviorMode === 'none' || Boolean(preflight?.ok);

  return (
    <div className="flex-1 flex flex-col bg-slate-50 text-slate-900 relative min-h-screen select-none">
      {/* Toast Banner */}
      {toast && (
        <div
          className={`fixed bottom-5 right-5 z-50 px-4 py-3 rounded-xl shadow-lg border text-xs font-medium flex items-center gap-3 max-w-md ${
            toast.kind === 'error'
              ? 'bg-rose-950 text-rose-100 border-rose-700'
              : toast.kind === 'success'
              ? 'bg-emerald-950 text-emerald-100 border-emerald-700'
              : 'bg-slate-900 text-slate-100 border-slate-700'
          }`}
        >
          <span>{toast.message}</span>
          <button onClick={() => setToast(null)} className="text-slate-400 hover:text-white">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Server-Driven Status Header */}
      <div className="bg-slate-900 text-white px-6 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs shadow-md border-b border-slate-800">
        <div className="flex items-center gap-3">
          <span className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wider ${statePill.cls}`}>
            {statePill.label}
          </span>
          <span className="font-mono text-slate-300">
            Job: <span className="text-blue-400 font-bold">{activeJobId || 'None'}</span>
          </span>
          <span className="text-slate-600">&bull;</span>
          <span className="font-mono text-slate-200 font-semibold">
            Day {displayDay} / {maxHorizon}
          </span>
          {currentFrame?.date_iso && (
            <span className="font-mono text-slate-400">({currentFrame.date_iso})</span>
          )}
          {etaSec !== null && isRunningState && (
            <span className="font-mono text-slate-400">ETA {etaSec.toFixed(1)}s</span>
          )}
        </div>

        <div className="flex items-center gap-4 font-mono text-[11px]">
          <div className="flex items-center gap-1.5 text-slate-300">
            <Clock className="w-3.5 h-3.5 text-blue-400" />
            <span>{currentFrame?.wall_time_sec ? `${(currentFrame.wall_time_sec * 1000).toFixed(1)} ms/d` : '—'}</span>
          </div>

          {(ds.llm_latency_ms || 0) > 0 && (
            <div className="flex items-center gap-1.5 text-slate-300">
              <Zap className="w-3.5 h-3.5 text-amber-400" />
              <span>LLM {ds.llm_latency_ms} ms • {currentFrame?.decisions_per_sec?.toFixed(1) || 0} dec/s</span>
            </div>
          )}

          <div className={`flex items-center gap-1.5 px-2.5 py-0.5 rounded border text-[11px] font-semibold ${backendChip.cls}`}>
            <Cpu className="w-3 h-3" />
            <span>{backendChip.label}</span>
          </div>

          <button
            onClick={() => setReducedMotion(!reducedMotion)}
            className={`flex items-center gap-1 px-2 py-0.5 rounded text-[11px] border transition ${
              reducedMotion ? 'bg-amber-500/20 text-amber-300 border-amber-500/50' : 'bg-slate-800 text-slate-400 border-slate-700 hover:text-white'
            }`}
          >
            {reducedMotion ? <EyeOff className="w-3 h-3" /> : <Eye className="w-3 h-3" />}
            <span>{reducedMotion ? 'Reduced Motion' : 'Motion: ON'}</span>
          </button>
        </div>
      </div>

      {/* Progress Bar & Thin Decision-Source Bar */}
      <div className="bg-slate-950 px-6 py-1.5 space-y-1">
        <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
          <div
            className="h-full bg-blue-500 transition-all duration-300"
            style={{ width: `${Math.min(100, Math.round(((displayDay + 1) / Math.max(1, maxHorizon)) * 100))}%` }}
          />
        </div>
        {(dsInd + dsCoh + dsCache + dsRule + dsDeg > 0) && (
          <div className="w-full h-1 bg-slate-800 rounded-full overflow-hidden flex" title={`LLM Ind: ${dsInd}, Cohort: ${dsCoh}, Cache: ${dsCache}, Rule: ${dsRule}, Degraded: ${dsDeg}`}>
            <div className="bg-emerald-500 h-full" style={{ width: `${(dsInd / dsTotal) * 100}%` }} />
            <div className="bg-teal-400 h-full" style={{ width: `${(dsCoh / dsTotal) * 100}%` }} />
            <div className="bg-blue-500 h-full" style={{ width: `${(dsCache / dsTotal) * 100}%` }} />
            <div className="bg-slate-500 h-full" style={{ width: `${(dsRule / dsTotal) * 100}%` }} />
            <div className="bg-amber-500 h-full" style={{ width: `${(dsDeg / dsTotal) * 100}%` }} />
          </div>
        )}
      </div>

      {/* Top Controls Bar */}
      <div className="bg-white border-b border-slate-200 px-6 py-3 sticky top-0 z-30 shadow-xs flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3 flex-wrap">
          <div className="flex items-center gap-2">
            <span className="text-[11px] text-slate-500 uppercase font-semibold">Active Run:</span>
            <select
              value={activeJobId}
              onChange={(e) => setSearchParams({ jobId: e.target.value })}
              className="bg-slate-50 border border-slate-300 rounded-lg px-2.5 py-1 text-xs text-slate-800 font-mono font-semibold"
            >
              {validJobs.map((j) => (
                <option key={j.job_id} value={j.job_id}>
                  {j.job_id} ({j.request?.scenario_id || 'scenario'} • {(j.request?.scale_agents || 0).toLocaleString()} agents • {j.total_days}d • {j.status})
                </option>
              ))}
            </select>
          </div>

          <button
            onClick={() => setLaunchModalOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs transition"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            <span>New Run</span>
          </button>

          <span className="text-slate-300">|</span>

          {isRunningState && (
            <button
              onClick={handlePause}
              className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-bold text-xs flex items-center gap-1.5"
            >
              <Pause className="w-3.5 h-3.5" />
              <span>Pause</span>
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
                className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs"
              >
                +1 Day
              </button>
              <button
                onClick={() => handleStep(7)}
                className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs"
              >
                +7 Days
              </button>
            </>
          )}

          {(isRunningState || isPausedState || isBackendError) && (
            <button
              onClick={handleStop}
              className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold text-xs flex items-center gap-1.5"
            >
              <Square className="w-3 h-3" />
              <span>Stop</span>
            </button>
          )}

          {/* Post-completion Replay Playback Controls */}
          {isCompleted && liveFrames.length > 0 && (
            <div className="flex items-center gap-2 bg-slate-100 px-2.5 py-1 rounded-lg border border-slate-200">
              <button
                onClick={() => {
                  if (replayDay === null || replayDay >= maxComputedDay) setReplayDay(0);
                  setIsReplaying(!isReplaying);
                }}
                className="text-xs font-semibold text-blue-700 flex items-center gap-1"
              >
                {isReplaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                <span>{isReplaying ? 'Pause Playback' : 'Replay'}</span>
              </button>
              <span className="text-[10px] text-slate-500 uppercase font-semibold">playback of recorded run:</span>
              {[1, 2, 5].map((spd) => (
                <button
                  key={spd}
                  onClick={() => setReplaySpeed(spd)}
                  className={`px-1.5 py-0.5 rounded text-[11px] font-mono ${
                    replaySpeed === spd ? 'bg-white text-blue-600 font-bold shadow-2xs' : 'text-slate-600'
                  }`}
                >
                  {spd} d/s
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setInterveneModalOpen(true)}
            disabled={!isRunningState && !isPausedState}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 disabled:opacity-40 text-white text-xs font-semibold"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            <span>Inject Intervention</span>
          </button>
          <button
            onClick={() => setBranchModalOpen(true)}
            disabled={liveFrames.length === 0}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 disabled:opacity-40 text-white text-xs font-semibold"
          >
            <GitBranch className="w-3.5 h-3.5" />
            <span>Branch Timeline</span>
          </button>
          <Link to="/validation">
            <TrustBadge status={valCard?.status} size="sm" />
          </Link>
        </div>
      </div>

      {/* Main Content */}
      <div className="p-6 space-y-6 max-w-7xl mx-auto w-full">
        {/* Preparing Population Banner */}
        {isPreparingState && (
          <div className="bg-blue-50 border border-blue-200 rounded-2xl p-4 flex items-center gap-3 text-blue-900 text-xs font-medium">
            <Loader2 className="w-4 h-4 animate-spin text-blue-600" />
            <span>{runnerState?.reason || 'Preparing population...'}</span>
          </div>
        )}

        {/* Inline Backend Error Card (D5) */}
        {(isBackendError || runnerState?.state === 'failed') && (
          <div className="bg-rose-50 border border-rose-300 rounded-2xl p-5 space-y-3 text-rose-950 shadow-sm">
            <div className="flex items-start gap-3">
              <AlertTriangle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
              <div className="space-y-1 flex-1">
                <h4 className="text-sm font-bold">
                  {isBackendError ? `LLM Backend Error at Day ${displayDay}` : 'Simulation Failed'}
                </h4>
                <p className="text-xs text-rose-800 font-mono">{runnerState?.reason || hookError}</p>
                {preflight?.remediation && (
                  <p className="text-xs text-rose-700">Remediation: {preflight.remediation}</p>
                )}
              </div>
            </div>
            {isBackendError && (
              <div className="flex flex-wrap gap-2 pt-1">
                <button
                  onClick={handleRetry}
                  className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold"
                >
                  Retry
                </button>
                <button
                  onClick={handleContinueRule}
                  className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-semibold"
                >
                  Continue in rule mode from Day {displayDay} (marks degraded)
                </button>
                <button
                  onClick={handleStop}
                  className="px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-800 text-white text-xs font-semibold"
                >
                  Stop
                </button>
              </div>
            )}
          </div>
        )}

        {/* Telemetry Gauges */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Reproduction R_eff (estimated)</span>
            <div className={`text-xl font-mono font-bold ${curREff === null ? 'text-slate-400' : curREff > 1.0 ? 'text-rose-600' : 'text-emerald-600'}`}>
              {curREff !== null ? curREff.toFixed(2) : '—'}
            </div>
            <p className="text-[11px] text-slate-500">
              {curREff !== null ? 'Estimated over generation interval' : 'Insufficient days for estimate'}
            </p>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Active Infectious Cases</span>
            <div className="text-xl font-mono font-bold text-amber-600">{curInfectious.toLocaleString()}</div>
            <p className="text-[11px] text-slate-500">Day {displayDay} cumulative deaths: {curDeaths.toLocaleString()}</p>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Acute General Beds</span>
            {hasCapacity && acuteCap !== null ? (
              <>
                <div className={`text-xl font-mono font-bold ${(acuteOccupancyPct ?? 0) >= 85 ? 'text-rose-600' : 'text-blue-600'}`}>
                  {curAcuteBeds.toLocaleString()}{' '}
                  <span className="text-xs text-slate-500 font-normal">/ {acuteCap.toLocaleString()} ({acuteOccupancyPct}%)</span>
                </div>
                <p className="text-[11px] text-slate-500">{(acuteOccupancyPct ?? 0) >= 85 ? 'High utilization' : 'Within pack capacity'}</p>
              </>
            ) : (
              <>
                <div className="text-sm font-mono font-semibold text-slate-400">Capacity not provided</div>
                <p className="text-[11px] text-slate-400">Region pack omits bed capacity</p>
              </>
            )}
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">ICU / Critical Care</span>
            {hasCapacity && icuCap !== null ? (
              <>
                <div className={`text-xl font-mono font-bold ${isIcuBreached ? 'text-rose-600' : 'text-purple-600'}`}>
                  {curIcuBeds.toLocaleString()}{' '}
                  <span className="text-xs text-slate-500 font-normal">/ {icuCap.toLocaleString()} ({icuOccupancyPct}%)</span>
                </div>
                <p className="text-[11px] text-slate-500">
                  {isIcuBreached ? `CRITICAL BREACH (+${icuUnserved} unserved)` : 'Critical care headroom available'}
                </p>
              </>
            ) : (
              <>
                <div className="text-sm font-mono font-semibold text-slate-400">Capacity not provided</div>
                <p className="text-[11px] text-slate-400">Region pack omits ICU capacity</p>
              </>
            )}
          </div>
        </div>

        {/* Trajectory Chart + Diorama */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-amber-500" />
                Outbreak Trajectory Curves
              </span>
              <span className="text-[10px] font-mono text-slate-500">Day {displayDay} / {maxHorizon}</span>
            </div>
            <ReactECharts option={chartOption} style={{ height: '300px', width: '100%' }} />

            {isCompleted && liveFrames.length > 0 && (
              <div className="pt-2 flex items-center gap-3">
                <span className="font-mono text-xs text-slate-400 font-semibold">D0</span>
                <input
                  type="range"
                  min={0}
                  max={Math.max(1, maxComputedDay)}
                  value={displayDay}
                  onChange={(e) => {
                    setIsReplaying(false);
                    setReplayDay(Number(e.target.value));
                  }}
                  className="flex-1 h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
                />
                <span className="font-mono text-xs text-slate-400 font-semibold">D{maxComputedDay}</span>
              </div>
            )}
          </div>

          {/* Sampled Agents Diorama */}
          <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                  <Users className="w-3.5 h-3.5 text-blue-600" />
                  Sampled Agents (n={sampledAgents.length})
                </span>
              </div>
              <div className="mt-3 h-48 bg-slate-900 rounded-xl relative overflow-hidden p-3 border border-slate-800">
                {reducedMotion ? (
                  <div className="h-full flex flex-col justify-center items-center text-center p-4">
                    <p className="text-xs text-slate-300 font-semibold mb-2">Reduced Motion Active</p>
                    <div className="flex gap-3 text-xs font-mono">
                      <span className="text-sky-400">S: {sampledAgents.filter((a) => a.state === 'S').length}</span>
                      <span className="text-amber-400">I: {sampledAgents.filter((a) => a.state.startsWith('I')).length}</span>
                      <span className="text-emerald-400">R: {sampledAgents.filter((a) => a.state === 'R').length}</span>
                    </div>
                  </div>
                ) : (
                  <div className="w-full h-full relative">
                    {sampledAgents.slice(0, 120).map((ag, idx) => {
                      const isInf = ag.state.startsWith('I');
                      const isRec = ag.state === 'R';
                      const isExp = ag.state === 'E';
                      const color = isInf ? '#ef4444' : isExp ? '#fbbf24' : isRec ? '#10b981' : '#38bdf8';
                      const left = ((idx * 17 + displayDay * 3) % 92) + 4;
                      const top = ((idx * 23 + (isInf ? displayDay * 2 : 0)) % 88) + 6;
                      return (
                        <div
                          key={ag.id}
                          onClick={() => setInspectAgentId(ag.id)}
                          title={`Agent #${ag.id} (${ag.home_area} -> ${ag.work_area}) State: ${ag.state}`}
                          className="absolute w-2.5 h-2.5 rounded-full transition-all duration-500 cursor-pointer hover:scale-150"
                          style={{ left: `${left}%`, top: `${top}%`, backgroundColor: color }}
                        />
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Regional Area Grid & Narrative Feed */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <Layers className="w-3.5 h-3.5 text-indigo-600" />
                Area Telemetry (Day {displayDay})
              </h3>
              <span className="text-[11px] font-mono text-slate-500">{Object.keys(areaMetrics).length} Areas</span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {Object.entries(areaMetrics).map(([aid, met]) => (
                <button
                  key={aid}
                  onClick={() => setSelectedAreaId(selectedAreaId === aid ? null : aid)}
                  className={`p-3 rounded-xl border text-left transition ${
                    selectedAreaId === aid ? 'border-blue-500 bg-blue-50/50' : 'border-slate-200 bg-slate-50/50 hover:bg-slate-100'
                  }`}
                >
                  <div className="flex justify-between items-center mb-1">
                    <span className="font-mono font-bold text-xs text-slate-800">{aid}</span>
                    <span className="text-[10px] font-bold px-1.5 rounded bg-slate-200 text-slate-700">
                      {(met.prevalence_rate * 100).toFixed(1)}% Prev
                    </span>
                  </div>
                  <div className="text-sm font-bold text-slate-900">{met.active_infections} active</div>
                  <div className="text-[10px] text-slate-500 mt-0.5">
                    +{met.new_infections_today} new • {Math.round(met.mean_compliance * 100)}% comp
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3 flex flex-col">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-purple-600" />
                Event Feed
              </span>
              {activeJobId && (
                <button onClick={() => navigate(`/agents?jobId=${activeJobId}`)} className="text-[10px] text-blue-600 font-semibold hover:underline">
                  Inspect Agents &rarr;
                </button>
              )}
            </div>
            <div className="flex-1 max-h-64 overflow-y-auto space-y-2 pr-1 text-xs">
              {narrativeFeed.map((ev, idx) => (
                <div key={idx} className="p-2.5 rounded-lg border border-slate-200 bg-slate-50 text-[11px] space-y-0.5">
                  <div className="flex justify-between font-mono text-[10px] text-slate-500">
                    <span>Day {ev.day}</span>
                    <span className="uppercase font-bold">{ev.severity}</span>
                  </div>
                  <p className="font-medium text-slate-800">{ev.message}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Launch Modal (D1: One Flow + Preflight + Limits) */}
      {launchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 backdrop-blur-sm">
          <div className="w-full max-w-lg bg-white border border-slate-200 rounded-2xl p-6 shadow-2xl text-slate-900 space-y-4">
            <div className="flex justify-between items-center pb-3 border-b border-slate-100">
              <h3 className="text-base font-bold flex items-center gap-2">
                <Play className="w-4 h-4 text-blue-600 fill-blue-600" />
                Run Simulation
              </h3>
              <button onClick={() => setLaunchModalOpen(false)} className="text-slate-400 hover:text-slate-700">
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleLaunchSubmit} className="space-y-4 text-xs">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Region</label>
                  <select value={formRegion} onChange={(e) => setFormRegion(e.target.value)} className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2">
                    {regions?.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Disease Pathogen</label>
                  <select value={formDisease} onChange={(e) => setFormDisease(e.target.value)} className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2">
                    {diseases?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Scenario</label>
                  <select value={formScenario} onChange={(e) => setFormScenario(e.target.value)} className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2">
                    {scenarios?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                  </select>
                </div>
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Behavior Mode</label>
                  <select
                    value={formBehaviorMode}
                    onChange={(e) => handleBehaviorModeChange(e.target.value as any)}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2"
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
                className={`p-3 rounded-xl border text-[11px] flex items-center justify-between gap-2 ${
                  preflightLoading
                    ? 'bg-slate-50 border-slate-200 text-slate-600'
                    : preflight?.ok
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-rose-50 border-rose-200 text-rose-800'
                }`}
              >
                <div className="flex items-start gap-2">
                  {preflightLoading ? (
                    <Loader2 className="w-4 h-4 animate-spin shrink-0" />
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
                {formBehaviorMode !== 'rule' && formBehaviorMode !== 'none' && (
                  <button
                    type="button"
                    onClick={() => runPreflightCheck(formBehaviorMode, true)}
                    className="px-2.5 py-1 rounded bg-white border border-slate-300 text-slate-700 font-semibold hover:bg-slate-100 shrink-0"
                  >
                    Re-check
                  </button>
                )}
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Population</label>
                  <input
                    type="number"
                    min={limits?.min_agents ?? 100}
                    max={limits?.max_agents ?? 100000}
                    step={1000}
                    value={formAgents}
                    onChange={(e) => setFormAgents(Number(e.target.value))}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Horizon (Days)</label>
                  <input
                    type="number"
                    min={limits?.min_horizon ?? 1}
                    max={limits?.max_horizon ?? 365}
                    value={formHorizon}
                    onChange={(e) => setFormHorizon(Number(e.target.value))}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 font-mono"
                  />
                </div>
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Deep LLM Agents</label>
                  <input
                    type="number"
                    min={0}
                    max={limits?.max_deep_agents ?? 5000}
                    value={formDeepAgents}
                    onChange={(e) => setFormDeepAgents(Number(e.target.value))}
                    disabled={formBehaviorMode === 'rule' || formBehaviorMode === 'none'}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 font-mono disabled:opacity-50"
                  />
                </div>
              </div>

              {resourceEstimate && (
                <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl text-[11px] grid grid-cols-3 gap-2 font-mono">
                  <div><span className="text-slate-500 block">Memory</span>{resourceEstimate.estimated_memory_mb} MB</div>
                  <div><span className="text-slate-500 block">Est. Time</span>{resourceEstimate.estimated_wallclock_seconds}s</div>
                  <div><span className="text-slate-500 block">Est. Cost</span>${(resourceEstimate.estimated_cost_usd || 0).toFixed(4)}</div>
                </div>
              )}

              <div className="flex justify-end gap-3 pt-3 border-t border-slate-100">
                <button type="button" onClick={() => setLaunchModalOpen(false)} className="px-4 py-2 rounded-lg border border-slate-200 text-slate-600">
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isLaunching || preflightLoading || !preflightPasses}
                  className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:opacity-40 text-white font-semibold flex items-center gap-2"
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
          <div className="w-full max-w-md bg-white border border-slate-200 rounded-2xl p-6 shadow-2xl space-y-4">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-semibold">Inject Intervention (Day {displayDay})</h3>
              <button onClick={() => setInterveneModalOpen(false)}><X className="w-4 h-4" /></button>
            </div>
            <select id="interventionSelect" className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2.5 text-xs">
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
                className="px-4 py-2 rounded-lg bg-amber-500 text-white text-xs font-semibold"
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
          <div className="w-full max-w-md bg-white border border-slate-200 rounded-2xl p-6 shadow-2xl space-y-4">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-semibold">Branch from Day {displayDay}</h3>
              <button onClick={() => setBranchModalOpen(false)}><X className="w-4 h-4" /></button>
            </div>
            <input
              type="text"
              value={branchName}
              onChange={(e) => setBranchName(e.target.value)}
              className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2.5 text-xs"
            />
            <div className="flex justify-end gap-3">
              <button onClick={() => setBranchModalOpen(false)} className="px-4 py-2 rounded-lg border text-xs">Cancel</button>
              <button onClick={handleCreateBranch} className="px-4 py-2 rounded-lg bg-blue-600 text-white text-xs font-semibold">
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
