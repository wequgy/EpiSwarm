import React, { useState, useEffect, useRef } from 'react';
import { useSearchParams, useNavigate, Link } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { RunCreateRequest, JobRecord, AreaSpatialPoint, LiveDayFrame } from '../api/types';
import { AgentDossierModal } from '../components/AgentDossierModal';
import { TrustBadge } from '../components/TrustBadge';
import ReactECharts from 'echarts-for-react';
import {
  Play,
  Pause,
  SkipForward,
  RotateCcw,
  GitBranch,
  ShieldAlert,
  Hospital,
  Users,
  Activity,
  Layers,
  Info,
  Clock,
  Sparkles,
  X,
  Sliders,
  AlertTriangle,
  CheckCircle2,
  TrendingUp,
  TrendingDown,
  ArrowUpRight,
  ShieldCheck,
  Cpu,
  PlusCircle,
  RefreshCw,
  Loader2,
  Gauge,
  Zap,
  Radio,
  Eye,
  EyeOff,
} from 'lucide-react';

export const SimulateStage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  // Queries for real backend data
  const { data: runsList, refetch: refetchRuns } = useQuery({
    queryKey: ['runsList'],
    queryFn: () => api.listRuns(50),
    refetchInterval: 2500,
  });
  const { data: regions } = useQuery({ queryKey: ['regions'], queryFn: api.getRegions });
  const { data: diseases } = useQuery({ queryKey: ['diseases'], queryFn: api.getDiseases });
  const { data: scenarios } = useQuery({ queryKey: ['scenarios'], queryFn: api.getScenarios });
  const { data: valCard } = useQuery({ queryKey: ['validationCard'], queryFn: api.getValidationCard, staleTime: 60_000 });

  const allJobs = runsList?.jobs || [];
  const completedJobs = allJobs
    .filter((j) => j.status === 'COMPLETED' && !j.is_mock)
    .sort((a, b) => (b.total_days || 0) - (a.total_days || 0) || new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
  const runningJobs = allJobs.filter((j) => j.status === 'RUNNING' || j.status === 'QUEUED');
  const validJobs = [...runningJobs, ...completedJobs];

  const urlJobId = searchParams.get('jobId');
  const initialJobId = urlJobId || runningJobs[0]?.job_id || completedJobs[0]?.job_id || allJobs[0]?.job_id || '';
  const [selectedJobId, setSelectedJobId] = useState<string>(initialJobId);

  // Sync selected job if list loads or URL changes
  useEffect(() => {
    if (urlJobId) {
      setSelectedJobId(urlJobId);
    } else if (!selectedJobId && (runningJobs.length > 0 || completedJobs.length > 0)) {
      setSelectedJobId(runningJobs[0]?.job_id || completedJobs[0]?.job_id);
    }
  }, [urlJobId, runningJobs, completedJobs]);

  const activeJob = allJobs.find((j) => j.job_id === selectedJobId) || runningJobs[0] || completedJobs[0] || allJobs[0];
  const activeJobId = activeJob?.job_id || '';
  const isJobRunning = activeJob?.status === 'RUNNING' || activeJob?.status === 'QUEUED';

  // Run Card Provenance Badge
  const { data: runCard } = useQuery({
    queryKey: ['runCard', activeJobId],
    queryFn: () => api.getRunCard(activeJobId),
    enabled: !!activeJobId,
  });

  // Dual-Mode State: 'live' or 'replay'
  const [stageMode, setStageMode] = useState<'live' | 'replay'>(isJobRunning ? 'live' : 'replay');
  const [wsState, setWsState] = useState<'connecting' | 'open' | 'closed'>('closed');
  const wsRef = useRef<WebSocket | null>(null);

  // Live Frames State (Streamed via WebSocket / Persisted on Disk)
  const [liveFrames, setLiveFrames] = useState<LiveDayFrame[]>([]);
  const [currentDay, setCurrentDay] = useState<number>(0);
  const [maxHorizon, setMaxHorizon] = useState<number>(activeJob?.total_days || 90);
  const [isLiveRunning, setIsLiveRunning] = useState<boolean>(false);
  const [isLiveCompleted, setIsLiveCompleted] = useState<boolean>(false);

  // Honest Run Pacing: 'full' | 1 | 2 | 5 days per second
  const [runPace, setRunPace] = useState<string | number>(2);
  const [throughputAgentDays, setThroughputAgentDays] = useState<number>(0);
  const [throughputDecisions, setThroughputDecisions] = useState<number>(0);
  const [wallTimeSec, setWallTimeSec] = useState<number>(0);
  const [backendStatus, setBackendStatus] = useState<string>('Vectorized Rule Engine');

  // Accessibility: Reduced Motion
  const [reducedMotion, setReducedMotion] = useState<boolean>(() => {
    return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  });

  // Narrative Story Feed & Dynamic Injected Interventions
  const [narrativeFeed, setNarrativeFeed] = useState<Array<{ day: number; severity: string; message: string }>>([]);
  const [injectedInterventions, setInjectedInterventions] = useState<Array<{ day: number; name: string; measure: string }>>([]);
  const [selectedAreaId, setSelectedAreaId] = useState<string | null>(null);
  const [inspectAgentId, setInspectAgentId] = useState<number | null>(null);

  // Modals
  const [launchModalOpen, setLaunchModalOpen] = useState<boolean>(false);
  const [interveneModalOpen, setInterveneModalOpen] = useState<boolean>(false);
  const [branchModalOpen, setBranchModalOpen] = useState<boolean>(false);
  const [branchName, setBranchName] = useState<string>('Targeted Containment Branch');

  // Launch Form State
  const [formRegion, setFormRegion] = useState('');
  const [formDisease, setFormDisease] = useState('respiratory_generic');
  const [formScenario, setFormScenario] = useState('');
  const [formAgents, setFormAgents] = useState(50000);
  const [formHorizon, setFormHorizon] = useState(90);
  const [formBehaviorMode, setFormBehaviorMode] = useState<'none' | 'rule' | 'student' | 'decision_model' | 'full_agent'>('rule');
  const [formAllowDegrade, setFormAllowDegrade] = useState(false);
  const [isLaunching, setIsLaunching] = useState(false);

  // Pre-launch cost & resource estimator query for launch modal
  const { data: resourceEstimate } = useQuery({
    queryKey: ['resourceEstimate', formAgents, formHorizon, formBehaviorMode],
    queryFn: () =>
      fetch(
        `/api/v2/runs/estimate?scale_agents=${formAgents}&horizon_days=${formHorizon}&behavior_mode=${formBehaviorMode}&n_replicates=1`
      ).then((r) => r.json()),
    enabled: launchModalOpen,
  });

  // ============================================================================
  // WebSocket Live Channel Connection (/api/v2/runs/{activeJobId}/live)
  // ============================================================================
  useEffect(() => {
    if (!activeJobId) return;

    // Reset state for new job
    setLiveFrames([]);
    setCurrentDay(0);
    setIsLiveRunning(false);
    setIsLiveCompleted(false);
    setNarrativeFeed([]);

    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/api/v2/runs/${activeJobId}/live`;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;
    setWsState('connecting');

    ws.onopen = () => {
      setWsState('open');
    };

    ws.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);

        if (msg.type === 'connected') {
          if (msg.horizon_days) {
            setMaxHorizon(msg.horizon_days);
          }
          if (msg.current_day >= 0) {
            setCurrentDay(msg.current_day);
          }
          setIsLiveCompleted(Boolean(msg.is_completed));
          setIsLiveRunning(!msg.is_paused && !msg.is_completed && msg.current_day >= 0);
        } else if (msg.type === 'history') {
          if (Array.isArray(msg.frames)) {
            setLiveFrames(msg.frames);
            if (msg.frames.length > 0) {
              const last = msg.frames[msg.frames.length - 1];
              setCurrentDay(last.day);
              setThroughputAgentDays(last.agent_days_per_sec || 0);
              setThroughputDecisions(last.decisions_per_sec || 0);
              setWallTimeSec(last.wall_time_sec || 0);
              setBackendStatus(last.backend_status || 'Vectorized Rule Engine');

              // Aggregate narrative events
              const allEvents: Array<{ day: number; severity: string; message: string }> = [];
              msg.frames.forEach((f: LiveDayFrame) => {
                if (f.narrative_events) {
                  f.narrative_events.forEach((ne) => {
                    allEvents.push({ day: f.day, severity: ne.severity, message: ne.message });
                  });
                }
              });
              setNarrativeFeed(allEvents);
            }
          }
        } else if (msg.type === 'frame') {
          const frame: LiveDayFrame = msg.frame;
          setLiveFrames((prev) => {
            const next = [...prev];
            const idx = next.findIndex((f) => f.day === frame.day);
            if (idx >= 0) {
              next[idx] = frame;
            } else {
              next.push(frame);
            }
            return next;
          });
          setCurrentDay(frame.day);
          setThroughputAgentDays(frame.agent_days_per_sec || 0);
          setThroughputDecisions(frame.decisions_per_sec || 0);
          setWallTimeSec(frame.wall_time_sec || 0);
          setBackendStatus(frame.backend_status || 'Vectorized Rule Engine');

          // Append new narrative events
          if (frame.narrative_events && frame.narrative_events.length > 0) {
            setNarrativeFeed((prev) => [
              ...prev,
              ...frame.narrative_events.map((ne) => ({
                day: frame.day,
                severity: ne.severity,
                message: ne.message,
              })),
            ]);
          }
        } else if (msg.type === 'paused') {
          setIsLiveRunning(false);
          setCurrentDay(msg.current_day);
        } else if (msg.type === 'completed') {
          setIsLiveRunning(false);
          setIsLiveCompleted(true);
          setCurrentDay(msg.current_day);
        } else if (msg.type === 'injected') {
          const rec = msg.record;
          setInjectedInterventions((prev) => [
            ...prev,
            {
              day: rec.injected_at_day,
              name: rec.action.name,
              measure: rec.action.measure_type,
            },
          ]);
          setNarrativeFeed((prev) => [
            ...prev,
            {
              day: rec.injected_at_day,
              severity: 'info',
              message: `Intervention Injected: ${rec.action.name} (Effective Day ${rec.action.start_day})`,
            },
          ]);
        } else if (msg.type === 'branched') {
          alert(`Simulation Branched into new run: ${msg.branch_job_id} at Day ${msg.checkpoint_day}`);
          queryClient.invalidateQueries({ queryKey: ['runsList'] });
          setSelectedJobId(msg.branch_job_id);
          setSearchParams({ jobId: msg.branch_job_id });
        } else if (msg.type === 'error') {
          alert(`Simulation Engine Error: ${msg.message}`);
          setIsLiveRunning(false);
        }
      } catch (e) {
        console.error('Error handling WebSocket message', e);
      }
    };

    ws.onclose = () => {
      setWsState('closed');
      setIsLiveRunning(false);
    };

    return () => {
      ws.close();
    };
  }, [activeJobId, queryClient, setSearchParams]);

  // Launch Simulation Mutation
  const launchMutation = useMutation({
    mutationFn: (req: RunCreateRequest) => api.launchRun(req),
    onSuccess: (job: JobRecord) => {
      queryClient.invalidateQueries({ queryKey: ['runsList'] });
      setSelectedJobId(job.job_id);
      setSearchParams({ jobId: job.job_id });
      setLaunchModalOpen(false);
      setIsLaunching(false);
      setCurrentDay(0);
      setStageMode('live');
    },
    onError: (err: any) => {
      alert(`Simulation launch failed: ${err.message}`);
      setIsLaunching(false);
    },
  });

  const handleLaunchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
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
      allow_degrade: formAllowDegrade,
      n_replicates: 1,
      use_mock: false,
    });
  };

  // ============================================================================
  // Honest WebSocket Controls
  // ============================================================================
  const handlePlayLive = () => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'play', pace: runPace }));
      setIsLiveRunning(true);
      setStageMode('live');
    }
  };

  const handlePauseLive = () => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'pause' }));
      setIsLiveRunning(false);
    }
  };

  const handleStepDays = (nDays: number) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'step', n_days: nDays }));
    }
  };

  const handlePaceChange = (newPace: string | number) => {
    setRunPace(newPace);
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'set_pace', pace: newPace }));
    }
  };

  const handleResetToDay0 = () => {
    setCurrentDay(0);
    if (stageMode === 'live' && isLiveRunning) {
      handlePauseLive();
    }
  };

  const handleInjectIntervention = (actionData: any) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: 'inject', action: actionData }));
    }
    setInterveneModalOpen(false);
  };

  const handleCreateBranch = () => {
    const branchJobId = `branch_${Date.now().toString(36)}`;
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(
        JSON.stringify({
          type: 'branch',
          branch_job_id: branchJobId,
          checkpoint_day: currentDay,
        })
      );
    }
    setBranchModalOpen(false);
  };

  // Current telemetry frame derived from live frames
  const currentFrame: LiveDayFrame | undefined = liveFrames.find((f) => f.day === currentDay) || liveFrames[liveFrames.length - 1];

  // Aggregated series across all computed days
  const computedDays = liveFrames.map((f) => f.day).sort((a, b) => a - b);
  const maxComputedDay = computedDays.length > 0 ? computedDays[computedDays.length - 1] : 0;
  const daysArray = Array.from({ length: maxHorizon }, (_, i) => `D${i}`);

  const activeInfectiousSeries: (number | null)[] = daysArray.map((_, d) => {
    const f = liveFrames.find((fr) => fr.day === d);
    if (!f || d > currentDay) return null;
    return (f.global_counts['I_symp'] || 0) + (f.global_counts['I_asymp'] || 0) + (f.global_counts['I'] || 0);
  });

  const acuteBedSeries: (number | null)[] = daysArray.map((_, d) => {
    const f = liveFrames.find((fr) => fr.day === d);
    if (!f || d > currentDay) return null;
    return f.hospital_status?.['regional_hospitals']?.acute_beds_occupied ?? 0;
  });

  const icuBedSeries: (number | null)[] = daysArray.map((_, d) => {
    const f = liveFrames.find((fr) => fr.day === d);
    if (!f || d > currentDay) return null;
    return f.hospital_status?.['regional_hospitals']?.icu_beds_occupied ?? 0;
  });

  const cumulativeDeathSeries: (number | null)[] = daysArray.map((_, d) => {
    const f = liveFrames.find((fr) => fr.day === d);
    if (!f || d > currentDay) return null;
    return f.cumulative_deaths ?? f.global_counts['D'] ?? 0;
  });

  // Current Frame Telemetry Values
  const curInfectious = currentFrame
    ? (currentFrame.global_counts['I_symp'] || 0) + (currentFrame.global_counts['I_asymp'] || 0) + (currentFrame.global_counts['I'] || 0)
    : 0;
  const curREff = currentFrame?.effective_r ?? 2.8;
  const curAcuteBeds = currentFrame?.hospital_status?.['regional_hospitals']?.acute_beds_occupied ?? 0;
  const acuteCap = currentFrame?.hospital_status?.['regional_hospitals']?.acute_capacity ?? 18400;
  const acuteOccupancyPct = acuteCap > 0 ? Math.round((curAcuteBeds / acuteCap) * 100) : 0;
  const curIcuBeds = currentFrame?.hospital_status?.['regional_hospitals']?.icu_beds_occupied ?? 0;
  const icuCap = currentFrame?.hospital_status?.['regional_hospitals']?.icu_capacity ?? 1120;
  const icuOccupancyPct = icuCap > 0 ? Math.round((curIcuBeds / icuCap) * 100) : 0;
  const isIcuBreached = currentFrame?.hospital_status?.['regional_hospitals']?.is_breached ?? false;
  const icuUnserved = currentFrame?.hospital_status?.['regional_hospitals']?.unserved_today ?? 0;
  const curDeaths = currentFrame?.cumulative_deaths ?? currentFrame?.global_counts['D'] ?? 0;

  // Dynamic Epidemic Milestones (Computed directly from real telemetry)
  let peakInfDay = 0;
  let maxInfCount = 0;
  liveFrames.forEach((f) => {
    const inf = (f.global_counts['I_symp'] || 0) + (f.global_counts['I_asymp'] || 0) + (f.global_counts['I'] || 0);
    if (inf > maxInfCount) {
      maxInfCount = inf;
      peakInfDay = f.day;
    }
  });

  let peakHospDay = 0;
  let maxHospCount = 0;
  liveFrames.forEach((f) => {
    const hosp = f.hospital_status?.['regional_hospitals']?.acute_beds_occupied || 0;
    if (hosp > maxHospCount) {
      maxHospCount = hosp;
      peakHospDay = f.day;
    }
  });

  const firstDetectionDay = liveFrames.findIndex((f) => {
    const inf = (f.global_counts['I_symp'] || 0) + (f.global_counts['I_asymp'] || 0) + (f.global_counts['I'] || 0);
    return inf > 0;
  });

  // Dynamic Epidemic Phase derived strictly from real simulation dynamics
  const getDynamicPhase = () => {
    if (currentDay < (firstDetectionDay >= 0 ? firstDetectionDay : 1)) {
      return { title: 'Pre-Outbreak Baseline', color: 'text-slate-600', bg: 'bg-slate-100', desc: 'No community transmission detected.' };
    }
    if (curREff >= 1.25 && currentDay <= peakInfDay) {
      return { title: 'Exponential Expansion', color: 'text-amber-700', bg: 'bg-amber-100', desc: 'Active rapid case doubling across boroughs.' };
    }
    if (currentDay >= peakInfDay - 3 && currentDay <= peakInfDay + 3) {
      return { title: 'Infection Wave Peak', color: 'text-rose-700', bg: 'bg-rose-100', desc: 'Peak transmission inflection reached.' };
    }
    if (acuteOccupancyPct >= 85 || isIcuBreached) {
      return { title: 'Acute Clinical Strain', color: 'text-purple-700', bg: 'bg-purple-100', desc: 'Intensive hospital and critical care bed saturation.' };
    }
    if (curREff < 1.0 && currentDay > peakInfDay) {
      return { title: 'Post-Peak Suppression', color: 'text-emerald-700', bg: 'bg-emerald-100', desc: 'Epidemic reproductive rate suppressed below 1.0.' };
    }
    return { title: 'Active Epidemic Spread', color: 'text-blue-700', bg: 'bg-blue-100', desc: 'Ongoing transmission monitoring.' };
  };
  const dynamicPhase = getDynamicPhase();

  // ECharts Trajectory Configuration
  const chartOption = {
    backgroundColor: 'transparent',
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#ffffff',
      borderColor: '#cbd5e1',
      textStyle: { color: '#0f172a', fontSize: 12 },
    },
    legend: {
      data: ['Active Infectious', 'Acute Bed Demand', 'ICU Demand', 'Cumulative Deaths', 'ICU Capacity'],
      textStyle: { color: '#475569', fontSize: 11 },
      top: 0,
      icon: 'circle',
    },
    grid: { top: 35, left: 45, right: 25, bottom: 25 },
    xAxis: {
      type: 'category',
      data: daysArray,
      axisLine: { lineStyle: { color: '#cbd5e1' } },
      axisLabel: { color: '#64748b', fontSize: 10, interval: 4 },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      splitLine: { lineStyle: { color: '#f1f5f9' } },
      axisLabel: { color: '#64748b', fontSize: 10 },
    },
    series: [
      {
        name: 'Active Infectious',
        type: 'line',
        smooth: true,
        data: activeInfectiousSeries,
        itemStyle: { color: '#f59e0b' },
        lineStyle: { width: 3 },
        areaStyle: {
          color: {
            type: 'linear',
            x: 0,
            y: 0,
            x2: 0,
            y2: 1,
            colorStops: [
              { offset: 0, color: 'rgba(245, 158, 11, 0.22)' },
              { offset: 1, color: 'rgba(245, 158, 11, 0.0)' },
            ],
          },
        },
      },
      {
        name: 'Acute Bed Demand',
        type: 'line',
        smooth: true,
        data: acuteBedSeries,
        itemStyle: { color: '#2563eb' },
        lineStyle: { width: 2.5 },
      },
      {
        name: 'ICU Demand',
        type: 'line',
        smooth: true,
        data: icuBedSeries,
        itemStyle: { color: '#7c3aed' },
        lineStyle: { width: 2 },
      },
      {
        name: 'Cumulative Deaths',
        type: 'line',
        smooth: true,
        data: cumulativeDeathSeries,
        itemStyle: { color: '#e11d48' },
        lineStyle: { width: 1.5, type: 'dashed' },
      },
      {
        name: 'ICU Capacity',
        type: 'line',
        data: Array(maxHorizon).fill(icuCap),
        itemStyle: { color: '#ef4444' },
        lineStyle: { type: 'dashed', width: 1.5 },
        symbol: 'none',
      },
    ],
  };

  // Sampled Figures for Diorama
  const sampledAgents = currentFrame?.sampled_agents || [];
  const areaMetrics = currentFrame?.area_metrics || {};

  return (
    <div className="flex-1 flex flex-col bg-slate-50 text-slate-900 relative min-h-screen select-none">
      {/* Live Simulation WebSocket Status Banner */}
      <div className="bg-slate-900 text-white px-6 py-2.5 flex items-center justify-between text-xs shadow-md border-b border-slate-800">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <span
              className={`w-2.5 h-2.5 rounded-full ${
                wsState === 'open'
                  ? isLiveRunning
                    ? 'bg-emerald-400 animate-ping'
                    : 'bg-emerald-500'
                  : 'bg-amber-400 animate-pulse'
              }`}
            />
            <span className="font-mono font-bold tracking-wider uppercase text-[11px] text-slate-200">
              {wsState === 'open' ? (isLiveRunning ? 'LIVE ENGINE STREAMING' : 'LIVE ENGINE PAUSED') : 'CONNECTING TO SIMULATION ENGINE'}
            </span>
          </div>
          <span className="text-slate-600">|</span>
          <span className="font-mono text-slate-300">
            Job: <span className="text-blue-400 font-bold">{activeJobId || 'Pending'}</span>
          </span>
          <span className="text-slate-600">&bull;</span>
          <span className="font-mono text-slate-300">
            Day {currentDay} of {maxHorizon} ({Math.round(((currentDay + 1) / maxHorizon) * 100)}%)
          </span>
        </div>

        {/* Real-time Throughput Telemetry Indicators */}
        <div className="flex items-center gap-4 font-mono text-[11px]">
          <div className="flex items-center gap-1.5 text-slate-300" title="Vectorized engine simulation throughput">
            <Zap className="w-3.5 h-3.5 text-amber-400" />
            <span>Throughput:</span>
            <span className="font-bold text-white">
              {throughputAgentDays > 0 ? `${Math.round(throughputAgentDays).toLocaleString()} agent-days/s` : 'Hardware speed'}
            </span>
          </div>

          <div className="flex items-center gap-1.5 text-slate-300" title="Step computation wall time">
            <Clock className="w-3.5 h-3.5 text-blue-400" />
            <span>Wall Time:</span>
            <span className="font-bold text-white">{wallTimeSec > 0 ? `${(wallTimeSec * 1000).toFixed(1)} ms/d` : '< 1 ms'}</span>
          </div>

          <div className="flex items-center gap-1.5 px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-slate-200">
            <Cpu className="w-3 h-3 text-emerald-400" />
            <span>{backendStatus}</span>
          </div>

          {/* Reduced Motion Toggle Button */}
          <button
            onClick={() => setReducedMotion(!reducedMotion)}
            className={`flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-semibold border transition ${
              reducedMotion ? 'bg-amber-500/20 text-amber-300 border-amber-500/50' : 'bg-slate-800 text-slate-400 border-slate-700 hover:text-white'
            }`}
            title="Toggle reduced motion for accessibility"
          >
            {reducedMotion ? <EyeOff className="w-3 h-3" /> : <Eye className="w-3 h-3" />}
            <span>{reducedMotion ? 'Reduced Motion: ON' : 'Motion: ON'}</span>
          </button>
        </div>
      </div>

      {/* Top Deck Controls & HUD */}
      <div className="bg-white border-b border-slate-200/90 px-6 py-3 sticky top-0 z-30 shadow-xs flex flex-wrap items-center justify-between gap-4">
        {/* Left: Job Selector & Live Controls */}
        <div className="flex items-center gap-3">
          {/* Active Job Dropdown */}
          <div className="flex items-center gap-2">
            <span className="text-[11px] text-slate-500 uppercase font-semibold">Active Run:</span>
            <select
              value={activeJobId}
              onChange={(e) => {
                setSelectedJobId(e.target.value);
                setSearchParams({ jobId: e.target.value });
              }}
              className="bg-slate-50 border border-slate-300 rounded-lg px-2.5 py-1 text-xs text-slate-800 font-mono font-semibold focus:ring-1 focus:ring-blue-500"
            >
              {validJobs.map((j) => (
                <option key={j.job_id} value={j.job_id}>
                  {j.job_id} ({j.request?.scenario_id || 'baseline'} • {(j.request?.scale_agents || 50000).toLocaleString()} agents • {j.total_days}d • {j.status})
                </option>
              ))}
            </select>
          </div>

          {/* New Run Button */}
          <button
            onClick={() => setLaunchModalOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs transition"
          >
            <PlusCircle className="w-3.5 h-3.5" />
            <span>New Run</span>
          </button>

          <span className="text-slate-300">|</span>

          {/* Honest Simulation Execution Controls */}
          <div className="flex items-center gap-1.5">
            <button
              onClick={handleResetToDay0}
              className="p-2 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-600 transition"
              title="Reset View to Day 0"
            >
              <RotateCcw className="w-4 h-4" />
            </button>

            {isLiveRunning ? (
              <button
                onClick={handlePauseLive}
                className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-bold shadow-xs transition flex items-center gap-1.5 text-xs"
                title="Pause Live Simulation (Persists Checkpoint)"
              >
                <Pause className="w-4 h-4 fill-white" />
                <span>Pause</span>
              </button>
            ) : (
              <button
                onClick={handlePlayLive}
                className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-bold shadow-xs transition flex items-center gap-1.5 text-xs"
                title="Start / Resume Real Live Simulation"
              >
                <Play className="w-4 h-4 fill-white" />
                <span>{currentDay > 0 ? 'Resume' : 'Start Live Run'}</span>
              </button>
            )}

            <button
              onClick={() => handleStepDays(1)}
              className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs transition"
              title="Step simulation forward by exactly 1 day"
            >
              +1 Day
            </button>

            <button
              onClick={() => handleStepDays(7)}
              className="px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-xs transition"
              title="Step simulation forward by 1 week (7 days)"
            >
              +7 Days
            </button>
          </div>

          {/* Honest Pace Selector */}
          <div className="flex items-center bg-slate-100 p-0.5 rounded-lg border border-slate-200 ml-1">
            <span className="text-[10px] text-slate-400 font-semibold uppercase px-2 select-none">Run Pace:</span>
            {[
              { id: 'full', label: 'Max Speed' },
              { id: 1, label: '1 d/s' },
              { id: 2, label: '2 d/s' },
              { id: 5, label: '5 d/s' },
            ].map((p) => (
              <button
                key={p.id}
                onClick={() => handlePaceChange(p.id)}
                title={`Pace: ${p.label}`}
                className={`px-2 py-1 rounded text-xs font-mono font-medium transition ${
                  runPace === p.id ? 'bg-white text-blue-600 shadow-2xs font-bold' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Right: Dynamic Intervene & Branch Buttons */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => setInterveneModalOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-semibold shadow-xs transition"
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            <span>Inject Intervention</span>
          </button>

          <button
            onClick={() => setBranchModalOpen(true)}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold shadow-xs transition"
          >
            <GitBranch className="w-3.5 h-3.5" />
            <span>Branch Timeline</span>
          </button>

          <Link
            to="/validation"
            title="Inspect empirical validation card and benchmarks"
            className="hover:opacity-85 transition"
          >
            <TrustBadge status={valCard?.status} size="sm" />
          </Link>
        </div>
      </div>

      {/* Main Simulation Viewport */}
      <div className="p-6 space-y-6 max-w-7xl mx-auto w-full">
        {/* Dynamic Epidemic Phase Banner & Milestones (Computed Strictly From Telemetry) */}
        <div className="bg-white border border-slate-200/90 rounded-2xl p-4 shadow-2xs flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className={`px-3 py-1.5 rounded-xl font-bold text-xs uppercase tracking-wider ${dynamicPhase.bg} ${dynamicPhase.color} border border-current/20`}>
              Phase: {dynamicPhase.title}
            </div>
            <p className="text-xs text-slate-600">{dynamicPhase.desc}</p>
          </div>

          <div className="flex items-center gap-6 text-xs font-mono">
            <div>
              <span className="text-slate-400 text-[10px] uppercase font-semibold block">Seed Detection</span>
              <span className="font-bold text-slate-800">Day {firstDetectionDay >= 0 ? firstDetectionDay : 0}</span>
            </div>
            <div>
              <span className="text-slate-400 text-[10px] uppercase font-semibold block">Infection Peak</span>
              <span className="font-bold text-amber-600">Day {peakInfDay} ({maxInfCount.toLocaleString()} cases)</span>
            </div>
            <div>
              <span className="text-slate-400 text-[10px] uppercase font-semibold block">Hospital Strain Peak</span>
              <span className="font-bold text-blue-600">Day {peakHospDay} ({maxHospCount.toLocaleString()} beds)</span>
            </div>
            <div>
              <span className="text-slate-400 text-[10px] uppercase font-semibold block">Cumulative Deaths</span>
              <span className="font-bold text-rose-600">{curDeaths.toLocaleString()}</span>
            </div>
          </div>
        </div>

        {/* Real-time Telemetry Dashboard Gauges */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
          <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Reproduction R_eff</span>
            <div className={`text-xl font-mono font-bold ${curREff > 1.0 ? 'text-rose-600' : 'text-emerald-600'}`}>
              {curREff.toFixed(2)}
            </div>
            <p className="text-[11px] text-slate-500">Live viral transmission velocity</p>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Active Infectious Cases</span>
            <div className="text-xl font-mono font-bold text-amber-600">{curInfectious.toLocaleString()}</div>
            <p className="text-[11px] text-slate-500">Day {currentDay} active community carriers</p>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">Acute General Beds</span>
            <div className={`text-xl font-mono font-bold ${acuteOccupancyPct >= 85 ? 'text-rose-600' : 'text-blue-600'}`}>
              {curAcuteBeds.toLocaleString()} <span className="text-xs text-slate-500 font-normal">/ {acuteCap.toLocaleString()} ({acuteOccupancyPct}%)</span>
            </div>
            <p className="text-[11px] text-slate-500">{acuteOccupancyPct >= 85 ? 'Capacity Warning Threshold' : 'Within normal surge limit'}</p>
          </div>

          <div className="bg-white p-4 rounded-xl border border-slate-200/80 shadow-2xs space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">ICU / Ventilated Beds</span>
            <div className={`text-xl font-mono font-bold ${isIcuBreached ? 'text-rose-600 animate-pulse' : 'text-purple-600'}`}>
              {curIcuBeds.toLocaleString()} <span className="text-xs text-slate-500 font-normal">/ {icuCap.toLocaleString()} ({icuOccupancyPct}%)</span>
            </div>
            <p className="text-[11px] text-slate-500">
              {isIcuBreached ? `CRITICAL BREACH (+${icuUnserved} unserved)` : 'Critical care headroom available'}
            </p>
          </div>
        </div>

        {/* Diorama + Live Trajectory Section */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Main Trajectory Chart */}
          <div className="lg:col-span-2 bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <Activity className="w-3.5 h-3.5 text-amber-500" />
                Live Outbreak Trajectory Curves (Vectorized Telemetry)
              </span>
              <span className="text-[10px] font-mono text-slate-500">
                Simulated: Day {currentDay} / {maxHorizon}
              </span>
            </div>
            <ReactECharts option={chartOption} style={{ height: '320px', width: '100%' }} />

            {/* Timeline Scrubber Bar */}
            <div className="pt-2 flex items-center gap-3">
              <span className="font-mono text-xs text-slate-400 font-semibold">D0</span>
              <input
                type="range"
                min={0}
                max={Math.max(1, maxComputedDay)}
                value={currentDay}
                onChange={(e) => {
                  setCurrentDay(Number(e.target.value));
                  if (isLiveRunning) handlePauseLive();
                }}
                className="flex-1 h-2 bg-slate-200 rounded-lg appearance-none cursor-pointer accent-blue-600"
              />
              <span className="font-mono text-xs text-slate-400 font-semibold">D{maxComputedDay}</span>
            </div>
          </div>

          {/* Visual Diorama / 250 Illustrative Sample Figures */}
          <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-4 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                  <Users className="w-3.5 h-3.5 text-blue-600" />
                  Visual Diorama
                </span>
                <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200">
                  Visual Interpolation: 250 Illustrative Sample Figures
                </span>
              </div>

              <p className="text-[11px] text-slate-500 mt-2">
                Sampled agent mobility across regional sectors. Click any resident dot to inspect their real dossier.
              </p>

              {/* Diorama Animation Canvas / Grid */}
              <div className="mt-4 h-48 bg-slate-900 rounded-xl relative overflow-hidden p-3 border border-slate-800">
                {reducedMotion ? (
                  <div className="h-full flex flex-col justify-center items-center text-center p-4">
                    <p className="text-xs text-slate-300 font-semibold mb-2">Reduced Motion Active</p>
                    <div className="flex gap-3 text-xs font-mono">
                      <span className="text-sky-400">Susceptible: {sampledAgents.filter((a) => a.state === 'S').length}</span>
                      <span className="text-amber-400">Infectious: {sampledAgents.filter((a) => a.state === 'I' || a.state === 'I_symp' || a.state === 'I_asymp').length}</span>
                      <span className="text-emerald-400">Recovered: {sampledAgents.filter((a) => a.state === 'R').length}</span>
                    </div>
                  </div>
                ) : (
                  <div className="w-full h-full relative">
                    {/* Simulated Sample Figure Dots */}
                    {sampledAgents.slice(0, 120).map((ag, idx) => {
                      const isInf = ag.state.startsWith('I');
                      const isRec = ag.state === 'R';
                      const isExp = ag.state === 'E';
                      const color = isInf ? '#ef4444' : isExp ? '#fbbf24' : isRec ? '#10b981' : '#38bdf8';
                      const left = ((idx * 17 + currentDay * 3) % 92) + 4;
                      const top = ((idx * 23 + (isInf ? currentDay * 2 : 0)) % 88) + 6;

                      return (
                        <div
                          key={ag.id}
                          onClick={() => setInspectAgentId(ag.id)}
                          title={`Click to inspect Agent #${ag.id} (State: ${ag.state})`}
                          className="absolute w-2.5 h-2.5 rounded-full transition-all duration-700 cursor-pointer hover:scale-175 z-10 hover:ring-2 hover:ring-white"
                          style={{
                            left: `${left}%`,
                            top: `${top}%`,
                            backgroundColor: color,
                            boxShadow: isInf ? '0 0 8px rgba(239, 68, 68, 0.9)' : 'none',
                          }}
                        />
                      );
                    })}

                    {/* Diorama Legend Overlay */}
                    <div className="absolute bottom-2 left-2 right-2 flex justify-between bg-slate-950/80 px-2 py-1 rounded text-[10px] text-slate-300 backdrop-blur-xs font-mono">
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-sky-400 inline-block" /> S</span>
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-amber-400 inline-block" /> E</span>
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-rose-500 inline-block" /> I</span>
                      <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-emerald-400 inline-block" /> R</span>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Hospital Beds Headroom Gauge */}
            <div className="space-y-2 pt-2 border-t border-slate-100 text-xs">
              <div className="flex justify-between text-slate-600">
                <span>ICU Ventilated Bed Saturation</span>
                <span className="font-mono font-bold text-slate-800">{icuOccupancyPct}%</span>
              </div>
              <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${isIcuBreached ? 'bg-rose-600' : icuOccupancyPct >= 85 ? 'bg-amber-500' : 'bg-purple-600'}`}
                  style={{ width: `${Math.min(100, icuOccupancyPct)}%` }}
                />
              </div>
            </div>
          </div>
        </div>

        {/* Regional Sector Cartogram & Real-time Narrative Story Feed */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Borough / Area Cartogram Grid */}
          <div className="lg:col-span-2 bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-4">
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                  <Layers className="w-3.5 h-3.5 text-indigo-600" />
                  Regional Cartogram & Spatial Prevalence Heat
                </h3>
                <p className="text-[11px] text-slate-500 mt-0.5">
                  Real-time borough transmission telemetry for Day {currentDay} calculated across network contacts.
                </p>
              </div>
              <span className="text-[11px] font-mono text-slate-500 font-semibold">
                {Object.keys(areaMetrics).length} Monitored Sectors
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {Object.entries(areaMetrics).map(([aid, met]) => {
                const prevPct = Math.round(met.prevalence_rate * 100);
                const isSelected = selectedAreaId === aid;
                return (
                  <button
                    key={aid}
                    onClick={() => setSelectedAreaId(isSelected ? null : aid)}
                    className={`p-3 rounded-xl border text-left transition ${
                      isSelected
                        ? 'border-blue-500 bg-blue-50/50 ring-2 ring-blue-500/20'
                        : met.prevalence_rate > 0.05
                        ? 'border-rose-200 bg-rose-50/40 hover:bg-rose-50'
                        : met.prevalence_rate > 0.01
                        ? 'border-amber-200 bg-amber-50/40 hover:bg-amber-50'
                        : 'border-slate-200 bg-slate-50/50 hover:bg-slate-100/60'
                    }`}
                  >
                    <div className="flex justify-between items-center mb-1">
                      <span className="font-mono font-bold text-xs text-slate-800">{aid}</span>
                      <span className={`text-[10px] font-bold px-1.5 py-0.2 rounded ${
                        met.prevalence_rate > 0.05 ? 'bg-rose-100 text-rose-700' : 'bg-slate-200 text-slate-700'
                      }`}>
                        {prevPct}% Prev
                      </span>
                    </div>
                    <div className="text-sm font-bold text-slate-900">{met.active_infections} active</div>
                    <div className="text-[10px] text-slate-500 mt-0.5">
                      +{met.new_infections_today} today &bull; {Math.round(met.mean_compliance * 100)}% comp
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Dynamic Story Feed */}
          <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3 flex flex-col">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-purple-600" />
                Live Dynamic Story Feed
              </span>
              <button
                onClick={() => navigate(`/agents?jobId=${activeJobId}`)}
                className="text-[10px] text-blue-600 hover:text-blue-800 font-semibold hover:underline"
              >
                Inspect All Agents &rarr;
              </button>
            </div>

            <div className="flex-1 max-h-64 overflow-y-auto space-y-2 pr-1 text-xs">
              {narrativeFeed.length > 0 ? (
                narrativeFeed.map((ev, idx) => (
                  <div
                    key={idx}
                    className={`p-2.5 rounded-lg border text-[11px] space-y-0.5 ${
                      ev.severity === 'critical'
                        ? 'bg-rose-50 border-rose-200 text-rose-900'
                        : ev.severity === 'warning'
                        ? 'bg-amber-50 border-amber-200 text-amber-900'
                        : 'bg-slate-50 border-slate-200 text-slate-800'
                    }`}
                  >
                    <div className="flex justify-between font-mono text-[10px] text-slate-500">
                      <span>Day {ev.day}</span>
                      <span className="uppercase font-bold">{ev.severity}</span>
                    </div>
                    <p className="font-medium">{ev.message}</p>
                  </div>
                ))
              ) : (
                <div className="text-center py-8 text-slate-400 text-xs italic">
                  Start or step live simulation to stream real epidemic narrative events.
                </div>
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Launch New Simulation Modal */}
      {launchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 backdrop-blur-sm">
          <div className="w-full max-w-lg bg-white border border-slate-200 rounded-2xl p-6 shadow-2xl text-slate-900 space-y-4">
            <div className="flex justify-between items-center pb-3 border-b border-slate-100">
              <h3 className="text-base font-bold flex items-center gap-2">
                <Play className="w-4 h-4 text-blue-600 fill-blue-600" />
                Launch Vectorized Simulation Job
              </h3>
              <button onClick={() => setLaunchModalOpen(false)} className="text-slate-400 hover:text-slate-700">
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleLaunchSubmit} className="space-y-4 text-xs">
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Region</label>
                  <select
                    value={formRegion}
                    onChange={(e) => setFormRegion(e.target.value)}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800"
                  >
                    {regions?.map((r) => (
                      <option key={r.id} value={r.id}>{r.name}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Disease Pathogen</label>
                  <select
                    value={formDisease}
                    onChange={(e) => setFormDisease(e.target.value)}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800"
                  >
                    {diseases?.map((d) => (
                      <option key={d.id} value={d.id}>{d.name}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Intervention Scenario</label>
                  <select
                    value={formScenario}
                    onChange={(e) => setFormScenario(e.target.value)}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800"
                  >
                    {scenarios?.map((s) => (
                      <option key={s.id} value={s.id}>{s.name}</option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Behavior Mode</label>
                  <select
                    value={formBehaviorMode}
                    onChange={(e) => setFormBehaviorMode(e.target.value as any)}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800"
                  >
                    <option value="rule">Rule-Based Vectorized (Fast / Deterministic)</option>
                    <option value="student">Student Distilled Model</option>
                    <option value="decision_model">Gemini Decision 1 (Closed-Set Probabilities)</option>
                    <option value="full_agent">Full Agent Reasoning (LLM Deliberation)</option>
                    <option value="none">Pure Epidemic (No Behavioral Shift)</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Population Scale</label>
                  <input
                    type="number"
                    min={1000}
                    max={100000}
                    step={1000}
                    value={formAgents}
                    onChange={(e) => setFormAgents(Number(e.target.value))}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800 font-mono"
                  />
                </div>

                <div>
                  <label className="block text-slate-600 font-semibold mb-1">Simulation Horizon (Days)</label>
                  <input
                    type="number"
                    min={10}
                    max={180}
                    value={formHorizon}
                    onChange={(e) => setFormHorizon(Number(e.target.value))}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2 text-slate-800 font-mono"
                  />
                </div>
              </div>

              <div className="flex items-center gap-2 p-2.5 bg-slate-50 border border-slate-200 rounded-lg">
                <input
                  type="checkbox"
                  id="allowDegrade"
                  checked={formAllowDegrade}
                  onChange={(e) => setFormAllowDegrade(e.target.checked)}
                  className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                />
                <label htmlFor="allowDegrade" className="text-xs text-slate-700 cursor-pointer">
                  Allow fallback to Rule Policy if preferred backend is unavailable (unchecked = fail fast)
                </label>
              </div>

              {/* Pre-Launch Resource & Cost Breakdown */}
              {resourceEstimate && (
                <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl space-y-1.5 text-[11px] text-slate-700">
                  <div className="flex justify-between font-semibold text-slate-900 border-b border-slate-200/60 pb-1">
                    <span>Pre-Launch Computational & Cost Estimate</span>
                    <span className="font-mono text-blue-600 font-bold">{resourceEstimate.stability_status}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-[10px] font-mono">
                    <div>
                      <span className="text-slate-500 block">Est. Memory:</span>
                      <span>{resourceEstimate.estimated_memory_mb} MB</span>
                    </div>
                    <div>
                      <span className="text-slate-500 block">Est. Wall Time:</span>
                      <span>{resourceEstimate.estimated_wallclock_seconds}s</span>
                    </div>
                    {(formBehaviorMode === 'decision_model' || formBehaviorMode === 'full_agent') && (
                      <>
                        <div>
                          <span className="text-slate-500 block">Est. Decision Calls:</span>
                          <span className="text-purple-700 font-bold">{resourceEstimate.estimated_api_calls} batches ({resourceEstimate.estimated_decision_queries?.toLocaleString()} queries)</span>
                        </div>
                        <div>
                          <span className="text-slate-500 block">Est. API Cost ($0.10/1M tokens):</span>
                          <span className="text-emerald-700 font-bold">${resourceEstimate.estimated_cost_usd?.toFixed(4)} USD</span>
                        </div>
                      </>
                    )}
                  </div>
                </div>
              )}

              <div className="p-3 bg-blue-50 border border-blue-200 rounded-xl text-blue-700 text-[11px]">
                Executes on the real Python simulation engine (NumPy vectorized transmission + healthcare allocation). Streams live over WebSocket.
              </div>

              <div className="flex justify-end gap-3 pt-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setLaunchModalOpen(false)}
                  className="px-4 py-2 rounded-lg border border-slate-200 text-slate-600 hover:bg-slate-50 text-xs"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isLaunching}
                  className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs flex items-center gap-2 shadow-sm"
                >
                  {isLaunching ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
                  <span>{isLaunching ? 'Launching...' : 'Start Real Simulation'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Intervene Modal */}
      {interveneModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 backdrop-blur-sm">
          <div className="w-full max-w-md bg-white border border-slate-200 rounded-2xl p-6 shadow-2xl text-slate-900 space-y-4">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-semibold">Live Intervention Injection (Day {currentDay})</h3>
              <button onClick={() => setInterveneModalOpen(false)} className="text-slate-400 hover:text-slate-700">
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-slate-500">
              Injects policy counter-measures dynamically into the active simulation run effective Day {currentDay + 1}.
            </p>
            <div className="space-y-3 text-xs">
              <label className="block font-medium text-slate-700">Select Countermeasure:</label>
              <select
                id="interventionSelect"
                className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2.5 text-slate-800"
              >
                <option value="transit">Emergency Transit Circuit Breaker (-65% travel)</option>
                <option value="mask">Mandatory Indoor Mask Promotion (85% Target)</option>
                <option value="icu">Regional ICU Mutual-Aid Surge (+200 ICU beds)</option>
                <option value="rumor">Targeted Misinformation Fact-Checking Campaign</option>
              </select>
            </div>
            <div className="flex justify-end gap-3 pt-4 border-t border-slate-100">
              <button onClick={() => setInterveneModalOpen(false)} className="px-4 py-2 rounded-lg border border-slate-200 text-xs text-slate-600">
                Cancel
              </button>
              <button
                onClick={() => {
                  const sel = (document.getElementById('interventionSelect') as HTMLSelectElement)?.value;
                  const actionData =
                    sel === 'mask'
                      ? {
                          name: 'Mandatory Indoor Mask Promotion',
                          start_day: currentDay + 1,
                          end_day: maxHorizon,
                          target_areas: Object.keys(areaMetrics),
                          measure_type: 'mask_mandate',
                          parameter_overrides: { compliance_target: 0.85 },
                          compliance_target: 0.85,
                        }
                      : sel === 'icu'
                      ? {
                          name: 'Regional ICU Surge Allocation',
                          start_day: currentDay + 1,
                          end_day: maxHorizon,
                          target_areas: Object.keys(areaMetrics),
                          measure_type: 'resource_surge',
                          parameter_overrides: { icu_capacity_surge: 200 },
                          compliance_target: 0.9,
                        }
                      : {
                          name: 'Emergency Transit Circuit Breaker',
                          start_day: currentDay + 1,
                          end_day: maxHorizon,
                          target_areas: Object.keys(areaMetrics),
                          measure_type: 'transit_restriction',
                          parameter_overrides: { contact_rate_multiplier: 0.35 },
                          compliance_target: 0.8,
                        };
                  handleInjectIntervention(actionData);
                }}
                className="px-4 py-2 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-semibold shadow-sm"
              >
                Inject into Live Simulation &rarr;
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Branch Modal */}
      {branchModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/40 backdrop-blur-sm">
          <div className="w-full max-w-md bg-white border border-slate-200 rounded-2xl p-6 shadow-2xl text-slate-900 space-y-4">
            <div className="flex justify-between items-center">
              <h3 className="text-base font-semibold">Branch Counterfactual from Day {currentDay}</h3>
              <button onClick={() => setBranchModalOpen(false)} className="text-slate-400 hover:text-slate-700">
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-xs text-slate-500">
              Forks the exact state at Day {currentDay} into an independent counterfactual run with checkpoint isolation.
            </p>
            <div className="space-y-2 text-xs">
              <label className="block font-medium text-slate-700">Branch Scenario Title:</label>
              <input
                type="text"
                value={branchName}
                onChange={(e) => setBranchName(e.target.value)}
                className="w-full bg-slate-50 border border-slate-300 rounded-lg p-2.5 text-slate-800 text-xs font-medium"
              />
            </div>
            <div className="flex justify-end gap-3 pt-4 border-t border-slate-100">
              <button onClick={() => setBranchModalOpen(false)} className="px-4 py-2 rounded-lg border border-slate-200 text-xs text-slate-600">
                Cancel
              </button>
              <button onClick={handleCreateBranch} className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-sm">
                Fork Run Checkpoint &rarr;
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Resident Dossier Inspection Modal */}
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
