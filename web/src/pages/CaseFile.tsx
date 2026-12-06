import React, { useEffect, useMemo, useRef, useState } from 'react';
import { CasePopulationRegister } from '../components/CasePopulationRegister';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import * as Tabs from '@radix-ui/react-tabs';
import { api } from '../api/client';
import { DarkSelect } from '../components/DarkSelect';
import { EpiButton } from '../components/ui/EpiButton';
import { RegionNetworkMotif } from '../components/ui/RegionNetworkMotif';
import {
  Activity,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  Copy,
  Download,
  Hospital,
  Loader2,
  Lock,
  MapPin,
  Play,
  Plus,
  ShieldCheck,
  Sliders,
  Sparkles,
  Upload,
  Users,
} from 'lucide-react';

const STAGE_SECTION_KEYS = ['area_population', 'disease', 'behavior', 'measures', 'review'] as const;

type StageKey = (typeof STAGE_SECTION_KEYS)[number];
type SaveSectionKey =
  | 'area_population'
  | 'work_schools'
  | 'health_system'
  | 'disease'
  | 'behavior'
  | 'measures'
  | 'run_settings'
  | 'review';

const STAGES: Array<{
  key: StageKey;
  title: string;
  shortTitle: string;
  desc: string;
  icon: React.FC<{ className?: string }>;
}> = [
  {
    key: 'area_population',
    title: 'Geography & Population',
    shortTitle: '1. Geography',
    desc: 'Region pack, population scale, and optional venue/commute data',
    icon: MapPin,
  },
  {
    key: 'disease',
    title: 'Pathogen & Clinical Capacity',
    shortTitle: '2. Pathogen & Beds',
    desc: 'Disease preset, R0, incubation period, and acute/ICU beds',
    icon: Activity,
  },
  {
    key: 'behavior',
    title: 'People & Decision Mode',
    shortTitle: '3. Behavior',
    desc: 'Behavioral pack, Gemini/Rule decision mode, and adherence',
    icon: Users,
  },
  {
    key: 'measures',
    title: 'Interventions & Run Budget',
    shortTitle: '4. Interventions & Run',
    desc: 'Scheduled NPIs, synthetic agent count, replicates, and horizon',
    icon: Sliders,
  },
  {
    key: 'review',
    title: 'Compile & Launch',
    shortTitle: '5. Review & Launch',
    desc: 'Verify compiled snapshot integrity, readiness checks, and launch',
    icon: Lock,
  },
];

export const CaseFile: React.FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const { data: caseList = [], isLoading: loadingCases } = useQuery({
    queryKey: ['caseFiles'],
    queryFn: api.listCaseFiles,
  });
  const { data: regions = [] } = useQuery({ queryKey: ['regions'], queryFn: api.getRegions, staleTime: 60_000 });
  const { data: diseases = [] } = useQuery({ queryKey: ['diseases'], queryFn: api.getDiseases, staleTime: 60_000 });
  const { data: scenarios = [] } = useQuery({ queryKey: ['scenarios'], queryFn: api.getScenarios, staleTime: 60_000 });
  const { data: behaviors = [] } = useQuery({ queryKey: ['behaviors'], queryFn: api.getBehaviors, staleTime: 60_000 });
  const { data: limits } = useQuery({ queryKey: ['limits'], queryFn: api.getLimits, staleTime: 60_000 });
  const { data: paramSchema = [] } = useQuery({
    queryKey: ['parametersSchema'],
    queryFn: api.getParametersSchema,
    staleTime: 60_000,
  });

  const [selectedCaseId, setSelectedCaseId] = useState<string>('');
  const [showDevFixtures, setShowDevFixtures] = useState<boolean>(false);
  const [activeStage, setActiveStage] = useState<StageKey>('area_population');

  const mainCases = useMemo(() => caseList.filter((c: any) => !c.is_dev_fixture), [caseList]);
  const devCases = useMemo(() => caseList.filter((c: any) => Boolean(c.is_dev_fixture)), [caseList]);
  const visibleCases = useMemo(() => {
    if (showDevFixtures || devCases.some((c: any) => c.id === selectedCaseId)) {
      return caseList;
    }
    return mainCases.length > 0 ? mainCases : caseList;
  }, [caseList, mainCases, devCases, showDevFixtures, selectedCaseId]);

  useEffect(() => {
    if (!selectedCaseId && visibleCases.length > 0) {
      setSelectedCaseId(String(visibleCases[0].id));
    }
  }, [visibleCases, selectedCaseId]);

  const { data: activeCase } = useQuery({
    queryKey: ['caseFile', selectedCaseId],
    queryFn: () => api.getCaseFile(selectedCaseId),
    enabled: !!selectedCaseId,
  });

  const makeDefaultFormData = (defaultAgents = 20000) => ({
    regionId: '',
    diseaseId: 'respiratory_generic',
    scenarioId: 'baseline',
    behaviorId: 'default',
    behaviorMode: 'rule' as 'none' | 'rule' | 'student' | 'decision_model' | 'full_agent',
    regionName: '',
    country: '',
    adminLevel: '',
    totalPopulation: 0,
    acuteBeds: 0,
    icuBeds: 0,
    r0: 2.5,
    incubationDays: 4.5,
    initialCompliance: 70,
    rumorAdoption: 0.05,
    agentCount: defaultAgents,
    replicates: 1,
    horizonDays: 60,
    randomSeed: 42,
  });

  const [formData, setFormData] = useState(() => makeDefaultFormData());

  useEffect(() => {
    if (limits) {
      setFormData((prev) => ({
        ...prev,
        agentCount: prev.agentCount || limits.default_agents,
      }));
    }
  }, [limits]);

  useEffect(() => {
    if (!formData.regionId && regions.length > 0) {
      const r0 = regions[0];
      setFormData((prev) => ({
        ...prev,
        regionId: r0.id,
        regionName: prev.regionName || r0.name,
        country: prev.country || r0.country_iso || '',
        totalPopulation: prev.totalPopulation || r0.total_population || 0,
      }));
    }
  }, [regions, formData.regionId]);

  const hydratedCaseRef = useRef<string>('');
  useEffect(() => {
    if (!activeCase || hydratedCaseRef.current === activeCase.id) return;
    hydratedCaseRef.current = activeCase.id;
    const base = makeDefaultFormData(limits?.default_agents ?? 20000);
    const s = activeCase.sections || {};
    const ap = s.area_population || {};
    const hs = s.health_system || {};
    const dis = s.disease || {};
    const beh = s.behavior || {};
    const rs = s.run_settings || {};
    setLaunchError(null);
    setFormData({
      ...base,
      regionId: ap.region_id || (activeCase.id === 'case_london_wave1' ? 'reference_london' : 'example_synthetic'),
      regionName: ap.region_name ?? '',
      country: ap.country ?? '',
      adminLevel: ap.admin_level_name ?? '',
      totalPopulation: Number(ap.total_population ?? 0),
      acuteBeds: Number(hs.total_acute_beds ?? 0),
      icuBeds: Number(hs.total_icu_beds ?? 0),
      diseaseId: dis.preset_id || base.diseaseId,
      scenarioId: rs.scenario_id || 'baseline',
      r0: Number(dis.target_r0 ?? base.r0),
      incubationDays: Number(dis.incubation_mean_days ?? base.incubationDays),
      behaviorId: beh.behavior_id || base.behaviorId,
      behaviorMode: (beh.behavior_mode || base.behaviorMode) as typeof base.behaviorMode,
      initialCompliance: Number(beh.initial_compliance_pct ?? base.initialCompliance),
      rumorAdoption: Number(beh.rumor_adoption_rate ?? base.rumorAdoption),
      agentCount: Number(rs.scale_agents ?? limits?.default_agents ?? base.agentCount),
      replicates: Number(rs.replicates ?? base.replicates),
      horizonDays: Number(rs.horizon_days ?? base.horizonDays),
      randomSeed: Number(rs.seed ?? base.randomSeed),
    });
  }, [activeCase, limits]);

  const { data: scenarioDetail } = useQuery({
    queryKey: ['scenarioDetail', formData.scenarioId],
    queryFn: () => api.getScenario(formData.scenarioId),
    enabled: !!formData.scenarioId,
  });

  const schemaByPath = useMemo(() => {
    const m: Record<string, Record<string, any>> = {};
    for (const p of paramSchema) {
      if (p.path) m[p.path] = p;
    }
    return m;
  }, [paramSchema]);

  const r0Meta = schemaByPath['/disease/transmission/r0'];
  const rumorMeta = schemaByPath['/behavior/rumor/spread_rate'];

  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [saveError, setSaveError] = useState<string | null>(null);
  const saveQueue = useRef(Promise.resolve());
  const pendingSaves = useRef(0);
  const failedSections = useRef(new Map<string, string>());

  const scheduleSectionSave = (sectionKey: SaveSectionKey, payload: Record<string, any>) => {
    if (!selectedCaseId) return;
    const caseId = selectedCaseId;
    const key = caseId + '/' + sectionKey;
    pendingSaves.current++;
    setSaveState('saving');
    saveQueue.current = saveQueue.current.then(async () => {
      try {
        await api.updateCaseSection(caseId, sectionKey, payload);
        failedSections.current.delete(key);
        await queryClient.invalidateQueries({ queryKey: ['caseFile', caseId] });
        await queryClient.invalidateQueries({ queryKey: ['caseFiles'] });
        await queryClient.invalidateQueries({ queryKey: ['compiledCase', caseId] });
      } catch (err) {
        failedSections.current.set(key, err instanceof Error ? err.message : 'Failed to save section');
      } finally {
        pendingSaves.current--;
        if (!pendingSaves.current) {
          const error = [...failedSections.current.values()][0];
          setSaveError(error ?? null);
          setSaveState(error ? 'error' : 'saved');
        }
      }
    });
  };

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadStatus, setUploadStatus] = useState<{ ok: boolean; msg: string } | null>(null);
  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedCaseId) return;
    setUploadStatus(null);
    try {
      const res = await api.uploadCaseData(selectedCaseId, 'work_schools', file, {});
      setUploadStatus({
        ok: true,
        msg: `Uploaded ${res.filename} (SHA-256: ${String(res.sha256 || '').slice(0, 12)}…, class: ${res.evidence_class})`,
      });
      queryClient.invalidateQueries({ queryKey: ['caseFile', selectedCaseId] });
      queryClient.invalidateQueries({ queryKey: ['compiledCase', selectedCaseId] });
    } catch (err: any) {
      setUploadStatus({ ok: false, msg: err?.message || 'Upload failed' });
    } finally {
      e.target.value = '';
    }
  };

  const [estimateLoading, setEstimateLoading] = useState(false);
  const handleProposeEstimates = async () => {
    setEstimateLoading(true);
    try {
      const est = await api.estimateCaseParameters(formData.regionName || 'Region', formData.totalPopulation || 500000);
      if (est && typeof est === 'object') {
        const hs = (est as any).health_system;
        const beh = (est as any).behavior;
        const nextAcute = hs?.estimated_acute_beds ?? formData.acuteBeds;
        const nextIcu = hs?.estimated_icu_beds ?? formData.icuBeds;
        setFormData((prev) => ({
          ...prev,
          acuteBeds: nextAcute,
          icuBeds: nextIcu,
          initialCompliance: beh?.initial_compliance ?? prev.initialCompliance,
        }));
        scheduleSectionSave('health_system', {
          total_acute_beds: nextAcute,
          total_icu_beds: nextIcu,
          is_complete: true,
        });
      }
    } catch {
      // non-fatal
    } finally {
      setEstimateLoading(false);
    }
  };

  const [isLaunching, setIsLaunching] = useState(false);
  const [launchError, setLaunchError] = useState<string | null>(null);

  const handleCreateCase = async () => {
    const created = await api.createCaseFile({ title: `New Authority Case (${new Date().toLocaleDateString()})` });
    await queryClient.invalidateQueries({ queryKey: ['caseFiles'] });
    hydratedCaseRef.current = '';
    setSelectedCaseId(created.id);
  };

  const handleDuplicateCase = async () => {
    if (!selectedCaseId) return;
    const dup = await api.duplicateCaseFile(selectedCaseId, `${activeCase?.title || selectedCaseId} (Copy)`);
    await queryClient.invalidateQueries({ queryKey: ['caseFiles'] });
    hydratedCaseRef.current = '';
    setSelectedCaseId(dup.id);
  };

  const hasAuthorityRegister = Boolean(activeCase?.sections?.area_population?.population_register_sha256);
  const sourceRegion = useQuery({
    queryKey: ['regionDetail', formData.regionId],
    queryFn: () => api.getRegion(formData.regionId),
    enabled: Boolean(formData.regionId) && !hasAuthorityRegister,
  });

  const runRequest = {
    case_id: selectedCaseId,
    region_id: formData.regionId || 'example_synthetic',
    disease_id: formData.diseaseId,
    scenario_id: formData.scenarioId,
    behavior_id: formData.behaviorId,
    scale_agents: formData.agentCount || limits?.default_agents || 20000,
    horizon_days: formData.horizonDays || 60,
    random_seed: formData.randomSeed,
    behavior_mode: formData.behaviorMode,
    allow_degrade: false,
    n_replicates: formData.replicates || 1,
    use_mock: false,
  };

  // Continuously compile active case so readiness reflects real backend validation, not form completeness
  const compiled = useQuery({
    queryKey: ['compiledCase', selectedCaseId, activeCase, formData],
    queryFn: () => api.reviewRun(runRequest),
    enabled:
      !!selectedCaseId &&
      !!activeCase &&
      activeCase.id === selectedCaseId &&
      !['saving', 'error'].includes(saveState),
    retry: false,
  });

  const isLlmBehavior = formData.behaviorMode === 'decision_model' || formData.behaviorMode === 'full_agent' || formData.behaviorMode === 'student';
  const compilationErrors: string[] = compiled.data?.case?.errors || [];
  const missingFields: string[] = compiled.data?.case?.missing_fields || [];
  const compiledReady = Boolean(compiled.data?.case?.ready_to_launch) && compilationErrors.length === 0 && missingFields.length === 0;
  const represented = compiled.data?.population;
  const launchBlockers: string[] = compiled.data?.launch_blockers ?? [];
  const readyToLaunch = compiledReady && !compiled.isFetching && launchBlockers.length === 0 && saveState !== 'saving' && saveState !== 'error';

  const readinessLabel = compiled.isFetching
    ? 'Compiling…'
    : compiled.error
      ? 'Compilation Failed'
      : readyToLaunch
        ? 'Ready to Launch'
        : 'Review required';

  const handleLaunchSimulation = async () => {
    setIsLaunching(true);
    setLaunchError(null);
    try {
      if (!readyToLaunch || !compiled.data) {
        throw new Error('Resolve compilation issues before launching.');
      }
      const job = await api.launchV2Run({
        ...runRequest,
        snapshot_sha256: compiled.data.request.snapshot_sha256,
        execution_sha256: compiled.data.execution_sha256,
      });
      navigate(`/simulate?jobId=${job.job_id}`);
    } catch (err: any) {
      setLaunchError(err?.message || 'Unable to start simulation');
      setIsLaunching(false);
    }
  };

  const activeStageIndex = STAGES.findIndex((s) => s.key === activeStage);
  const currentStageMeta = STAGES[Math.max(0, activeStageIndex)];
  const realInterventions: Array<Record<string, any>> = compiled.data?.effective?.scenario?.interventions ?? scenarioDetail?.interventions ?? [];

  return (
    <div className="workspace-page pb-16">
      <input ref={fileInputRef} type="file" accept=".csv,.xlsx,.xls" className="hidden" onChange={handleFileChange} />

      <div className="max-w-[1380px] mx-auto px-4 sm:px-6 lg:px-8 pt-6 space-y-6">
        {/* Clean Single-Hierarchy Workspace Header (Reference 2 composition) */}
        <header className="flex flex-col xl:flex-row xl:items-center justify-between gap-4 pb-5 border-b border-[#D8E3EE]">
          <div className="space-y-1 min-w-[280px] flex-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl sm:text-[1.75rem] font-semibold tracking-tight text-[#0F2236] truncate">
                {activeCase?.title || 'Scenario Builder'}
              </h1>
              <span
                className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-medium border ${
                  saveState === 'error'
                    ? 'bg-rose-50 text-rose-700 border-rose-200'
                    : saveState === 'saving'
                      ? 'bg-blue-50 text-[#2563EB] border-blue-200'
                      : 'bg-white text-[#526A82] border-[#D8E3EE]'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    saveState === 'error' ? 'bg-rose-500' : saveState === 'saving' ? 'bg-[#2563EB] animate-pulse' : 'bg-emerald-500'
                  }`}
                />
                {saveState === 'saving' ? 'Saving…' : saveState === 'error' ? 'Save error' : 'Synced'}
              </span>
            </div>
            <p className="text-sm text-[#526A82] max-w-2xl">
              {activeCase?.description || 'Construct region geography, pathogen kinetics, behavioral mode, and intervention timeline.'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <div className="min-w-[210px]">
              <DarkSelect
                ariaLabel="Select Case File"
                value={selectedCaseId}
                onValueChange={(val) => {
                  hydratedCaseRef.current = '';
                  setLaunchError(null);
                  setSelectedCaseId(val);
                }}
                className="h-9 rounded-full"
                options={
                  loadingCases
                    ? [{ value: '', label: 'Loading cases…' }]
                    : visibleCases.map((c: any) => ({
                        value: c.id,
                        label: c.is_duplicate_title
                          ? `${c.title} (${String(c.id).slice(0, 14)})`
                          : c.is_dev_fixture
                            ? `[Dev] ${c.title}`
                            : c.title,
                      }))
                }
              />
            </div>

            {devCases.length > 0 && (
              <EpiButton
                type="button"
                variant="secondaryLight"
                size="md"
                onClick={() => setShowDevFixtures((prev) => !prev)}
                title="Toggle Sandbox and development test fixtures"
              >
                <span>{showDevFixtures ? 'Hide Dev Fixtures' : `Dev Fixtures (${devCases.length})`}</span>
              </EpiButton>
            )}

            <EpiButton type="button" variant="secondaryLight" size="md" onClick={handleCreateCase}>
              <Plus className="w-3.5 h-3.5 text-[#2563EB]" />
              <span>New</span>
            </EpiButton>

            <EpiButton
              type="button"
              variant="secondaryLight"
              size="md"
              onClick={handleDuplicateCase}
              disabled={!selectedCaseId}
              title="Duplicate selected case"
              className="w-9 px-0"
            >
              <Copy className="w-3.5 h-3.5 text-[#526A82]" />
            </EpiButton>

            <EpiButton
              type="button"
              variant="secondaryLight"
              size="md"
              onClick={() => selectedCaseId && window.open(`/api/v2/case-files/${selectedCaseId}/export`, '_blank')}
              disabled={!selectedCaseId}
              title="Export Case Bundle (.zip)"
            >
              <Download className="w-3.5 h-3.5 text-[#2563EB]" />
              <span className="hidden sm:inline">Export</span>
            </EpiButton>

            {launchBlockers.length > 0 && (
                  <ul role="alert" className="text-sm text-rose-800">
                    {launchBlockers.map(blocker => <li key={blocker}>{blocker}</li>)}
                  </ul>
                )}
                <EpiButton
              type="button"
              variant="primary"
              size="md"
              loading={isLaunching}
              onClick={handleLaunchSimulation}
              disabled={!readyToLaunch || isLaunching}
            >
              {!isLaunching && <Play className="w-3.5 h-3.5" />}
              <span>{isLaunching ? 'Launching…' : 'Launch Simulation'}</span>
            </EpiButton>
          </div>
        </header>

        {/* Horizontal 5-Stage Guided Builder (Radix Tabs) */}
        <Tabs.Root value={activeStage} onValueChange={(v) => setActiveStage(v as StageKey)} className="space-y-6">
          <Tabs.List
            aria-label="Simulation construction stages"
            className="flex items-center gap-2 p-1.5 rounded-2xl bg-white border border-[#D8E3EE] shadow-xs overflow-x-auto"
          >
            {STAGES.map((stage) => {
              const Icon = stage.icon;
              const isActive = activeStage === stage.key;
              return (
                <Tabs.Trigger
                  key={stage.key}
                  value={stage.key}
                  className={`flex-1 min-w-[140px] flex items-center justify-center gap-2 px-3.5 py-2.5 rounded-xl text-xs font-medium transition-all whitespace-nowrap ${
                    isActive
                      ? 'bg-[#264867] text-white font-semibold shadow-xs'
                      : 'text-[#526A82] hover:text-[#0F2236] hover:bg-[#F3F7FB]'
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 shrink-0 ${isActive ? 'text-[#CCF381]' : 'text-[#526A82]'}`} />
                  <span>{stage.shortTitle}</span>
                </Tabs.Trigger>
              );
            })}
          </Tabs.List>

          {/* Reference 2 Spacious 2-Column Workspace */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left Column: Contextual Simulation Summary & Real Readiness */}
            <aside className="lg:col-span-4 space-y-4">
              <div className="surface-hero-dark p-5 space-y-5">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-[10px] uppercase tracking-[0.14em] text-[#CCF381] font-semibold">
                    Simulation Blueprint
                  </span>
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[10px] font-mono font-semibold border ${
                      readyToLaunch
                        ? 'bg-[#CCF381]/15 text-[#CCF381] border-[#CCF381]/35'
                        : 'bg-amber-400/15 text-amber-200 border-amber-300/35'
                    }`}
                  >
                    {readinessLabel}
                  </span>
                </div>

                <div className="flex items-center justify-center py-1">
                  <RegionNetworkMotif
                    mode="region"
                    nodeCount={14}
                    activeRatio={readyToLaunch ? 0.65 : 0.22}
                    metricLabel="Target Cohort"
                    metricValue={`${(formData.agentCount || 0).toLocaleString()} agents`}
                  />
                </div>

                <dl className="grid grid-cols-2 gap-3 pt-4 border-t border-white/15 text-xs">
                  <div>
                    <dt className="text-[10px] uppercase tracking-wider text-slate-300/75">Region</dt>
                    <dd className="font-mono font-medium text-white truncate mt-0.5" title={formData.regionId}>
                      {formData.regionId || '—'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] uppercase tracking-wider text-slate-300/75">Population</dt>
                    <dd className="font-mono font-medium text-white tabular-nums mt-0.5">
                      {formData.totalPopulation ? formData.totalPopulation.toLocaleString() : '—'}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] uppercase tracking-wider text-slate-300/75">Pathogen · R0</dt>
                    <dd className="font-mono font-medium text-white truncate mt-0.5">
                      {formData.diseaseId} · {formData.r0}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] uppercase tracking-wider text-slate-300/75">Behavior · Horizon</dt>
                    <dd className="font-mono font-medium text-white truncate mt-0.5">
                      {formData.behaviorMode} · {formData.horizonDays}d
                    </dd>
                  </div>
                </dl>
              </div>

              {represented && (
                <p className="text-sm text-slate-700">
                  Compiled area register: {represented.represented.toLocaleString()} residents in {represented.areas} areas.
                  {' '}{represented.simulated.toLocaleString()} simulated agents.
                  {' '}{represented.sampling_ratio.toLocaleString(undefined, { maximumFractionDigits: 4 })} residents per agent on average. This ratio describes sample size.
                </p>
              )}
              {/* Real Compilation & Preflight Readiness Panel */}
              <div className="surface-panel p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-[#0F2236]">Validation & Readiness</span>
                  {compiled.isFetching && <Loader2 className="w-3.5 h-3.5 animate-spin text-[#2563EB]" />}
                </div>

                {readyToLaunch ? (
                  <div className="flex items-start gap-2.5 p-3 rounded-xl bg-emerald-50/80 border border-emerald-200 text-xs text-emerald-900">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                    <div>
                      <div className="font-semibold">Compiled inputs available</div>
                      <div className="text-[11px] text-emerald-800/80 font-mono mt-0.5">
                        SHA: {compiled.data?.execution_sha256?.slice(0, 14) || 'pending'}…
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-2">
                    {compiled.error && (
                      <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-start gap-2">
                        <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                        <span>{String(compiled.error)}</span>
                      </div>
                    )}
                    {[...compilationErrors, ...missingFields].map((issue, idx) => (
                      <div
                        key={idx}
                        className="p-2.5 rounded-xl bg-amber-50/90 border border-amber-200 text-xs text-amber-900 flex items-start gap-2"
                      >
                        <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0 mt-0.5" />
                        <span>{issue}</span>
                      </div>
                    ))}

                  </div>
                )}

                {uploadStatus && (
                  <div
                    className={`p-2.5 rounded-xl border text-xs flex items-start gap-2 ${
                      uploadStatus.ok
                        ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                        : 'bg-rose-50 border-rose-200 text-rose-800'
                    }`}
                  >
                    {uploadStatus.ok ? (
                      <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                    ) : (
                      <AlertCircle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                    )}
                    <span>{uploadStatus.msg}</span>
                  </div>
                )}
              </div>
            </aside>

            {/* Right Column: Central Configuration Workspace */}
            <div className="lg:col-span-8 surface-panel p-6 sm:p-7 space-y-6">
              <div className="flex flex-wrap items-start justify-between gap-4 pb-4 border-b border-[#D8E3EE]">
                <div>
                  <div className="text-[11px] font-mono uppercase tracking-wider text-[#2563EB] font-semibold">
                    Stage {activeStageIndex + 1} of {STAGES.length}
                  </div>
                  <h2 className="text-lg font-semibold text-[#0F2236] mt-0.5">{currentStageMeta.title}</h2>
                  <p className="text-xs text-[#526A82] mt-0.5">{currentStageMeta.desc}</p>
                </div>

                {activeStage === 'disease' && (
                  <button
                    type="button"
                    onClick={handleProposeEstimates}
                    disabled={estimateLoading}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-amber-50 hover:bg-amber-100 text-amber-900 border border-amber-200 text-xs font-medium transition-colors"
                  >
                    <Sparkles className="w-3.5 h-3.5 text-amber-600" />
                    {estimateLoading ? 'Estimating…' : 'Propose Assumed Beds'}
                  </button>
                )}
              </div>

              {/* STAGE 1: Geography & Population */}
              <Tabs.Content value="area_population" className="space-y-6 focus:outline-none">
                {activeCase && !activeCase.is_demo && (
                  <CasePopulationRegister key={activeCase.id} caseId={activeCase.id}
                    hasRegister={hasAuthorityRegister} />
                )}
                {!hasAuthorityRegister && <>
                <details className="surface-panel rounded-xl p-4">
                  <summary className="cursor-pointer font-semibold text-sm">Source area register</summary>
                  {sourceRegion.isFetching && <p className="mt-2 text-sm">Loading source register…</p>}
                  {sourceRegion.error && <p role="alert" className="mt-2 text-sm">{sourceRegion.error.message}</p>}
                  {sourceRegion.data?.area_register_error && (
                    <p role="alert" className="mt-2 text-sm">{sourceRegion.data.area_register_error}</p>
                  )}
                  {sourceRegion.data && typeof sourceRegion.data.source_population === 'number' && Array.isArray(sourceRegion.data.areas) && (
                    <>
                      <p className="my-3 text-sm text-slate-700">
                        {sourceRegion.data.source_population.toLocaleString()} source residents across{' '}
                        {sourceRegion.data.areas.length} areas
                        {sourceRegion.data.manifest?.meta?.data_year ? ` · ${sourceRegion.data.manifest.meta.data_year} reference` : ''}.
                        {' '}Case overrides and agent counts are shown separately in run review.
                      </p>
                      <div className="max-h-80 overflow-auto" tabIndex={0} aria-label="Source population by area">
                        <table className="w-full text-left text-sm">
                          <thead>
                            <tr><th scope="col">Area</th><th scope="col">Identifier</th><th scope="col" className="text-right">Residents</th></tr>
                          </thead>
                          <tbody>
                            {sourceRegion.data.areas.map(area => (
                              <tr key={area.id} className="border-t border-slate-200">
                                <th scope="row" className="py-2 font-medium">{area.name}</th>
                                <td className="py-2 font-mono text-xs">{area.id}</td>
                                <td className="py-2 text-right tabular-nums">{typeof area.population === 'number' ? area.population.toLocaleString() : '—'}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      {sourceRegion.data.areas.every(area => area.source === sourceRegion.data.areas[0]?.source)
                        && sourceRegion.data.areas[0]?.source && (
                          <p className="mt-3 text-xs text-slate-600">{sourceRegion.data.areas[0].source}</p>
                      )}
                    </>
                  )}
                </details>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                  <div>
                    <label className="epi-label">Region Pack</label>
                    <DarkSelect
                      ariaLabel="Region Pack"
                      value={formData.regionId}
                      onValueChange={(val) => {
                        const r = regions.find((x) => x.id === val);
                        const next = {
                          ...formData,
                          regionId: val,
                          regionName: r?.name || formData.regionName,
                          country: r?.country_iso || formData.country,
                          totalPopulation: r?.total_population || formData.totalPopulation,
                        };
                        setFormData(next);
                        scheduleSectionSave('area_population', {
                          region_id: next.regionId,
                          region_name: next.regionName,
                          country: next.country,
                          admin_level_name: next.adminLevel,
                          total_population: next.totalPopulation,
                          is_complete: true,
                        });
                      }}
                      className="w-full h-10"
                      options={regions.map((r) => ({
                        value: r.id,
                        label: `${r.name} (${r.id})`,
                      }))}
                    />
                  </div>

                  <div>
                    <label className="epi-label">Region Name</label>
                    <input
                      type="text"
                      value={formData.regionName}
                      onChange={(e) => {
                        const next = { ...formData, regionName: e.target.value };
                        setFormData(next);
                        scheduleSectionSave('area_population', {
                          region_id: next.regionId,
                          region_name: next.regionName,
                          country: next.country,
                          admin_level_name: next.adminLevel,
                          total_population: next.totalPopulation,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    />
                  </div>

                  <div>
                    <label className="epi-label">Country / ISO</label>
                    <input
                      type="text"
                      value={formData.country}
                      onChange={(e) => {
                        const next = { ...formData, country: e.target.value };
                        setFormData(next);
                        scheduleSectionSave('area_population', {
                          region_id: next.regionId,
                          region_name: next.regionName,
                          country: next.country,
                          admin_level_name: next.adminLevel,
                          total_population: next.totalPopulation,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    />
                  </div>

                  <div>
                    <label className="epi-label">Total Population</label>
                    <input
                      type="number"
                      value={formData.totalPopulation}
                      onChange={(e) => {
                        const next = { ...formData, totalPopulation: Number(e.target.value) };
                        setFormData(next);
                        scheduleSectionSave('area_population', {
                          region_id: next.regionId,
                          region_name: next.regionName,
                          country: next.country,
                          admin_level_name: next.adminLevel,
                          total_population: next.totalPopulation,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    />
                  </div>
                </div>
                </>}

                {/* Progressive disclosure for custom venues & commute CSVs */}
                <details className="rounded-xl border border-[#D8E3EE] bg-[#F3F7FB] p-4">
                  <summary className="cursor-pointer text-xs font-semibold text-[#0F2236] select-none">
                    Optional: Custom Workplaces, Schools & Commute Matrix (CSV / Excel)
                  </summary>
                  <div className="mt-3 space-y-3">
                    <p className="text-xs text-[#526A82]">
                      Upload custom area definitions or origin-destination commute flows, or download starter templates.
                    </p>
                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                        className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-xs font-medium"
                      >
                        <Upload className="w-3.5 h-3.5" />
                        Upload CSV / Excel
                      </button>
                      <button
                        type="button"
                        onClick={() => window.open('/api/v2/case-files/templates/commute_matrix.csv', '_blank')}
                        className="text-xs font-medium text-[#2563EB] hover:underline"
                      >
                        Commute Template CSV
                      </button>
                      <button
                        type="button"
                        onClick={() => window.open('/api/v2/case-files/templates/areas.csv', '_blank')}
                        className="text-xs font-medium text-[#2563EB] hover:underline"
                      >
                        Areas Template CSV
                      </button>
                    </div>
                  </div>
                </details>
              </Tabs.Content>

              {/* STAGE 2: Pathogen & Clinical Capacity */}
              <Tabs.Content value="disease" className="space-y-6 focus:outline-none">
                <div className="space-y-4">
                  <div>
                    <label className="epi-label">Disease / Pathogen Pack</label>
                    <select
                      value={formData.diseaseId}
                      onChange={(e) => {
                        const chosen = diseases.find((d) => d.id === e.target.value);
                        const next = {
                          ...formData,
                          diseaseId: e.target.value,
                          r0: chosen?.r0 ?? formData.r0,
                          incubationDays: chosen?.incubation_days ?? formData.incubationDays,
                        };
                        setFormData(next);
                        scheduleSectionSave('disease', {
                          preset_id: next.diseaseId,
                          target_r0: next.r0,
                          incubation_mean_days: next.incubationDays,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    >
                      {diseases.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name} ({d.id})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                    <div>
                      <label className="epi-label">
                        {r0Meta?.label || 'Basic Reproduction Number (R0)'} {r0Meta?.unit ? `(${r0Meta.unit})` : ''}
                      </label>
                      <input
                        type="number"
                        min={r0Meta?.bounds?.min ?? 0.5}
                        max={r0Meta?.bounds?.max ?? 12}
                        step={r0Meta?.bounds?.step ?? 0.05}
                        value={formData.r0}
                        onChange={(e) => {
                          const next = { ...formData, r0: Number(e.target.value) };
                          setFormData(next);
                          scheduleSectionSave('disease', {
                            preset_id: next.diseaseId,
                            target_r0: next.r0,
                            incubation_mean_days: next.incubationDays,
                            is_complete: true,
                          });
                        }}
                        className="w-full epi-input"
                      />
                      {r0Meta?.description && <span className="text-[11px] text-[#526A82] mt-1 block">{r0Meta.description}</span>}
                    </div>

                    <div>
                      <label className="epi-label">Incubation Mean (days)</label>
                      <input
                        type="number"
                        step="0.1"
                        min={0.5}
                        value={formData.incubationDays}
                        onChange={(e) => {
                          const next = { ...formData, incubationDays: Number(e.target.value) };
                          setFormData(next);
                          scheduleSectionSave('disease', {
                            preset_id: next.diseaseId,
                            target_r0: next.r0,
                            incubation_mean_days: next.incubationDays,
                            is_complete: true,
                          });
                        }}
                        className="w-full epi-input"
                      />
                    </div>
                  </div>
                </div>

                <div className="pt-4 border-t border-[#D8E3EE] space-y-3">
                  <div className="flex items-center gap-2 text-xs font-semibold text-[#0F2236]">
                    <Hospital className="w-4 h-4 text-[#2563EB]" />
                    <span>Health System Capacity</span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                    <div>
                      <label className="epi-label">Total Acute Hospital Beds</label>
                      <input
                        type="number"
                        min={0}
                        value={formData.acuteBeds}
                        onChange={(e) => {
                          const next = { ...formData, acuteBeds: Number(e.target.value) };
                          setFormData(next);
                          scheduleSectionSave('health_system', {
                            total_acute_beds: next.acuteBeds,
                            total_icu_beds: next.icuBeds,
                            is_complete: true,
                          });
                        }}
                        className="w-full epi-input"
                      />
                    </div>
                    <div>
                      <label className="epi-label">Total ICU / Ventilated Beds</label>
                      <input
                        type="number"
                        min={0}
                        value={formData.icuBeds}
                        onChange={(e) => {
                          const next = { ...formData, icuBeds: Number(e.target.value) };
                          setFormData(next);
                          scheduleSectionSave('health_system', {
                            total_acute_beds: next.acuteBeds,
                            total_icu_beds: next.icuBeds,
                            is_complete: true,
                          });
                        }}
                        className="w-full epi-input"
                      />
                    </div>
                  </div>
                </div>
              </Tabs.Content>

              {/* STAGE 3: People & Behavior */}
              <Tabs.Content value="behavior" className="space-y-5 focus:outline-none">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-5">
                  <div>
                    <label className="epi-label">Behavior Pack</label>
                    <select
                      value={formData.behaviorId}
                      onChange={(e) => {
                        const next = { ...formData, behaviorId: e.target.value };
                        setFormData(next);
                        scheduleSectionSave('behavior', {
                          behavior_id: next.behaviorId,
                          behavior_mode: next.behaviorMode,
                          initial_compliance_pct: next.initialCompliance,
                          rumor_adoption_rate: next.rumorAdoption,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    >
                      {behaviors.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.name} ({b.id})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="epi-label">Behavior Decision Mode</label>
                    <select
                      value={formData.behaviorMode}
                      onChange={(e) => {
                        const next = { ...formData, behaviorMode: e.target.value as typeof formData.behaviorMode };
                        setFormData(next);
                        scheduleSectionSave('behavior', {
                          behavior_id: next.behaviorId,
                          behavior_mode: next.behaviorMode,
                          initial_compliance_pct: next.initialCompliance,
                          rumor_adoption_rate: next.rumorAdoption,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    >
                      <option value="none">Pure Epidemic (none)</option>
                      <option value="rule">Rule-Based (explicit)</option>
                      <option value="student">Empirical Student (CoMix)</option>
                      <option value="decision_model">Gemini Decision Model (LLM)</option>
                      <option value="full_agent">Full Agent Reasoning (LLM)</option>
                    </select>
                  </div>

                  <div>
                    <label className="epi-label">Initial Compliance (%)</label>
                    <input
                      type="number"
                      min={0}
                      max={100}
                      value={formData.initialCompliance}
                      onChange={(e) => {
                        const next = { ...formData, initialCompliance: Number(e.target.value) };
                        setFormData(next);
                        scheduleSectionSave('behavior', {
                          behavior_id: next.behaviorId,
                          behavior_mode: next.behaviorMode,
                          initial_compliance_pct: next.initialCompliance,
                          rumor_adoption_rate: next.rumorAdoption,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    />
                  </div>

                  <div>
                    <label className="epi-label">{rumorMeta?.label || 'Rumor / Misinformation Spread Rate'}</label>
                    <input
                      type="number"
                      min={rumorMeta?.bounds?.min ?? 0}
                      max={rumorMeta?.bounds?.max ?? 1}
                      step={rumorMeta?.bounds?.step ?? 0.005}
                      value={formData.rumorAdoption}
                      onChange={(e) => {
                        const next = { ...formData, rumorAdoption: Number(e.target.value) };
                        setFormData(next);
                        scheduleSectionSave('behavior', {
                          behavior_id: next.behaviorId,
                          behavior_mode: next.behaviorMode,
                          initial_compliance_pct: next.initialCompliance,
                          rumor_adoption_rate: next.rumorAdoption,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    />
                  </div>
                </div>

                {isLlmBehavior && (
                  <div className="epi-callout">
                    <div className="font-semibold text-[#0F2236]">LLM Decision Infrastructure</div>
                    <p className="text-xs text-[#526A82]">
                      The configured decision provider is checked when you launch.
                    </p>
                  </div>
                )}
              </Tabs.Content>

              {/* STAGE 4: Interventions & Run Budget */}
              <Tabs.Content value="measures" className="space-y-6 focus:outline-none">
                <div className="space-y-3">
                  <div>
                    <label className="epi-label">Intervention Scenario Pack</label>
                    <select
                      value={formData.scenarioId}
                      onChange={(e) => setFormData({ ...formData, scenarioId: e.target.value })}
                      className="w-full epi-input"
                    >
                      {scenarios.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name} ({s.id})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="flex items-center gap-2 text-xs font-semibold text-[#0F2236] pt-1">
                    <ShieldCheck className="w-4 h-4 text-[#2563EB]" />
                    <span>Scheduled Interventions ({realInterventions.length})</span>
                  </div>

                  {realInterventions.length === 0 ? (
                    <div className="p-4 rounded-xl border border-[#D8E3EE] bg-[#F3F7FB] text-xs text-[#526A82]">
                      No scheduled interventions in <code>{formData.scenarioId}</code> (unmitigated baseline).
                    </div>
                  ) : (
                    <div className="border border-[#D8E3EE] rounded-xl overflow-hidden">
                      <table className="min-w-full text-xs divide-y divide-[#D8E3EE]">
                        <thead className="bg-[#F3F7FB] text-[#526A82] font-semibold">
                          <tr>
                            <th className="p-2.5 text-left">Window</th>
                            <th className="p-2.5 text-left">Measure</th>
                            <th className="p-2.5 text-left">Area</th>
                            <th className="p-2.5 text-left">Stringency</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#E6EEF6] bg-white">
                          {realInterventions.map((iv, idx) => (
                            <tr key={idx}>
                              <td className="p-2.5 font-mono">
                                Day {iv.start_day}–{iv.end_day}
                              </td>
                              <td className="p-2.5 font-medium text-[#0F2236]">{iv.measure_type || iv.name}</td>
                              <td className="p-2.5 text-[#526A82]">{iv.area_id || 'ALL'}</td>
                              <td className="p-2.5 font-mono">{Math.round(Number(iv.stringency ?? 1) * 100)}%</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                <div className="pt-4 border-t border-[#D8E3EE] grid grid-cols-1 sm:grid-cols-3 gap-5">
                  <div>
                    <label className="epi-label">Synthetic Agents</label>
                    <input
                      type="number"
                      min={limits?.min_agents ?? 100}
                      max={limits?.max_agents ?? 100000}
                      value={formData.agentCount}
                      onChange={(e) => {
                        const next = { ...formData, agentCount: Number(e.target.value) };
                        setFormData(next);
                        scheduleSectionSave('run_settings', {
                          scale_agents: next.agentCount,
                          replicates: next.replicates,
                          horizon_days: next.horizonDays,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    />
                  </div>
                  <div>
                    <label className="epi-label">Stochastic Replicates</label>
                    <input
                      type="number"
                      min={1}
                      max={50}
                      value={formData.replicates}
                      onChange={(e) => {
                        const next = { ...formData, replicates: Number(e.target.value) };
                        setFormData(next);
                        scheduleSectionSave('run_settings', {
                          scale_agents: next.agentCount,
                          replicates: next.replicates,
                          horizon_days: next.horizonDays,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    />
                  </div>
                  <div>
                    <label className="epi-label">Horizon (Days)</label>
                    <input
                      type="number"
                      min={1}
                      max={365}
                      value={formData.horizonDays}
                      onChange={(e) => {
                        const next = { ...formData, horizonDays: Number(e.target.value) };
                        setFormData(next);
                        scheduleSectionSave('run_settings', {
                          scale_agents: next.agentCount,
                          replicates: next.replicates,
                          horizon_days: next.horizonDays,
                          is_complete: true,
                        });
                      }}
                      className="w-full epi-input"
                    />
                  </div>
                </div>
              </Tabs.Content>

              {/* STAGE 5: Review & Launch */}
              <Tabs.Content value="review" className="space-y-4 focus:outline-none">
                <div className="p-4 rounded-xl border border-[#D8E3EE] bg-[#F3F7FB] flex items-start gap-3 text-xs text-[#0F2236]">
                  {readyToLaunch ? (
                    <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
                  ) : (
                    <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
                  )}
                  <div className="space-y-2 min-w-0 flex-1">
                    <div className="font-semibold">
                      {compiled.isFetching
                        ? 'Compiling saved sections…'
                        : compiled.error
                          ? String(compiled.error)
                          : compiled.data
                            ? `Case ${compiled.data.case.case_id} · Snapshot ${compiled.data.execution_sha256.slice(0, 16)} · ${
                                readyToLaunch
                                  ? 'Ready to launch'
                                  : [...compilationErrors, ...missingFields].join(', ')
                              }`
                            : 'Waiting for saved case inputs.'}
                    </div>
                    <p className="text-[#526A82]">
                      Launch runs {formData.agentCount.toLocaleString()} simulated agents over {formData.horizonDays} days in{' '}
                      <code className="font-mono text-[#0F2236]">{formData.behaviorMode}</code> mode.
                    </p>
                    {compiled.data && (
                      <details className="pt-1">
                        <summary className="cursor-pointer font-medium text-[#2563EB]">
                          Inspect effective compiled run manifest
                        </summary>
                        <pre className="mt-2 p-3 rounded-lg bg-white border border-[#D8E3EE] text-[11px] overflow-x-auto whitespace-pre-wrap">
                          {JSON.stringify(
                            {
                              packs: compiled.data.effective,
                              regionFiles: compiled.data.files,
                              run: compiled.data.request,
                              estimate: compiled.data.estimate,
                            },
                            null,
                            2
                          )}
                        </pre>
                      </details>
                    )}
                  </div>
                </div>

                {launchError && (
                  <div className="p-3 rounded-xl border border-rose-200 bg-rose-50 text-xs text-rose-800 flex items-center gap-2">
                    <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                    <span>{launchError}</span>
                  </div>
                )}

                <div className="flex justify-end">
                  <EpiButton
                    type="button"
                    variant="primary"
                    size="lg"
                    loading={isLaunching}
                    onClick={handleLaunchSimulation}
                    disabled={!readyToLaunch || isLaunching}
                  >
                    {!isLaunching && <Play className="w-4 h-4" />}
                    <span>{isLaunching ? 'Launching…' : 'Launch reviewed case'}</span>
                  </EpiButton>
                </div>
              </Tabs.Content>

              {/* Persistent Stage Navigation Footer */}
              <div className="flex items-center justify-between pt-4 border-t border-[#D8E3EE]">
                <EpiButton
                  type="button"
                  variant="secondaryLight"
                  size="md"
                  onClick={() => setActiveStage(STAGES[Math.max(0, activeStageIndex - 1)].key)}
                  disabled={activeStageIndex <= 0}
                >
                  Previous Stage
                </EpiButton>
                <EpiButton
                  type="button"
                  variant="secondary"
                  size="md"
                  onClick={() => setActiveStage(STAGES[Math.min(STAGES.length - 1, activeStageIndex + 1)].key)}
                  disabled={activeStageIndex >= STAGES.length - 1}
                >
                  <span>Next Stage</span>
                  <ChevronRight className="w-3.5 h-3.5" />
                </EpiButton>
              </div>
            </div>
          </div>
        </Tabs.Root>
      </div>
    </div>
  );
};
