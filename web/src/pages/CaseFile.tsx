import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';
import { DarkMetricPanel, FeaturedMetric } from '../components/DarkMetricPanel';
import { DarkSelect } from '../components/DarkSelect';
import {
  FileText,
  Upload,
  Download,
  Sparkles,
  Lock,
  Copy,
  CheckCircle2,
  AlertCircle,
  ChevronRight,
  Users,
  Building,
  Hospital,
  Activity,
  ShieldCheck,
  Play,
  Sliders,
  Loader2,
  Plus,
  AlertTriangle,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react';

const SECTION_KEYS = [
  'area_population',
  'work_schools',
  'health_system',
  'disease',
  'behavior',
  'measures',
  'run_settings',
  'review',
] as const;

type SectionKey = (typeof SECTION_KEYS)[number];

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
  const [activeSection, setActiveSection] = useState<number>(0);
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(() => {
    try {
      return typeof window !== 'undefined' && localStorage.getItem('episwarm.cases.sidebarCollapsed') === 'true';
    } catch {
      return false;
    }
  });
  const toggleSidebar = () => {
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        localStorage.setItem('episwarm.cases.sidebarCollapsed', String(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  useEffect(() => {
    if (!selectedCaseId && caseList.length > 0) {
      setSelectedCaseId(String(caseList[0].id));
    }
  }, [caseList, selectedCaseId]);

  const { data: activeCase } = useQuery({
    queryKey: ['caseFile', selectedCaseId],
    queryFn: () => api.getCaseFile(selectedCaseId),
    enabled: !!selectedCaseId,
  });

  const [formData, setFormData] = useState({
    regionId: '',
    diseaseId: 'respiratory_generic',
    scenarioId: 'targeted_containment',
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
    agentCount: 20000,
    replicates: 1,
    horizonDays: 60,
  });

  // Sync defaults from limits
  useEffect(() => {
    if (limits) {
      setFormData((prev) => ({
        ...prev,
        agentCount: prev.agentCount || limits.default_agents,
      }));
    }
  }, [limits]);

  // Sync region default when regions load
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

  // Hydrate from server CaseFileManifest when activeCase changes
  const hydratedCaseRef = useRef<string>('');
  useEffect(() => {
    if (!activeCase || hydratedCaseRef.current === activeCase.id) return;
    hydratedCaseRef.current = activeCase.id;
    const s = activeCase.sections || {};
    const ap = s.area_population || {};
    const hs = s.health_system || {};
    const dis = s.disease || {};
    const beh = s.behavior || {};
    const rs = s.run_settings || {};
    setFormData((prev) => ({
      ...prev,
      regionId: ap.region_id || (activeCase.id === 'case_london_wave1' ? 'reference_london' : prev.regionId || 'example_synthetic'),
      regionName: ap.region_name ?? prev.regionName,
      country: ap.country ?? prev.country,
      adminLevel: ap.admin_level_name ?? prev.adminLevel,
      totalPopulation: Number(ap.total_population ?? prev.totalPopulation),
      acuteBeds: Number(hs.total_acute_beds ?? prev.acuteBeds),
      icuBeds: Number(hs.total_icu_beds ?? prev.icuBeds),
      diseaseId: dis.preset_id || prev.diseaseId,
      r0: Number(dis.target_r0 ?? prev.r0),
      incubationDays: Number(dis.incubation_mean_days ?? prev.incubationDays),
      behaviorId: beh.behavior_id || prev.behaviorId,
      behaviorMode: (beh.behavior_mode || prev.behaviorMode) as typeof prev.behaviorMode,
      initialCompliance: Number(beh.initial_compliance_pct ?? prev.initialCompliance),
      rumorAdoption: Number(beh.rumor_adoption_rate ?? prev.rumorAdoption),
      agentCount: Number(rs.scale_agents ?? limits?.default_agents ?? prev.agentCount),
      replicates: Number(rs.replicates ?? prev.replicates),
      horizonDays: Number(rs.horizon_days ?? prev.horizonDays),
    }));
  }, [activeCase, limits]);

  // Fetch selected scenario details for real intervention timeline
  const { data: scenarioDetail } = useQuery({
    queryKey: ['scenarioDetail', formData.scenarioId],
    queryFn: () => api.getScenario(formData.scenarioId),
    enabled: !!formData.scenarioId,
  });

  // Lookup helper for /api/v2/parameters/schema
  const schemaByPath = useMemo(() => {
    const m: Record<string, Record<string, any>> = {};
    for (const p of paramSchema) {
      if (p.path) m[p.path] = p;
    }
    return m;
  }, [paramSchema]);

  const r0Meta = schemaByPath['/disease/transmission/r0'];
  const rumorMeta = schemaByPath['/behavior/rumor/spread_rate'];

  // Debounced section autosave via PUT /api/v2/case-files/{id}/sections/{key}
  const [saveState, setSaveState] = useState<'idle' | 'saving' | 'saved' | 'error'>('idle');
  const [saveError, setSaveError] = useState<string | null>(null);
  const saveTimerRef = useRef<number | null>(null);

  const scheduleSectionSave = (sectionKey: SectionKey, payload: Record<string, any>) => {
    if (!selectedCaseId) return;
    setSaveState('saving');
    setSaveError(null);
    if (saveTimerRef.current) window.clearTimeout(saveTimerRef.current);
    saveTimerRef.current = window.setTimeout(async () => {
      try {
        await api.updateCaseSection(selectedCaseId, sectionKey, payload);
        setSaveState('saved');
        queryClient.invalidateQueries({ queryKey: ['caseFiles'] });
        queryClient.invalidateQueries({ queryKey: ['caseFile', selectedCaseId] });
      } catch (err: any) {
        setSaveState('error');
        setSaveError(err?.message || 'Failed to save section');
      }
    }, 500);
  };

  // Upload CSV
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [uploadStatus, setUploadStatus] = useState<{ ok: boolean; msg: string } | null>(null);
  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedCaseId) return;
    setUploadStatus(null);
    try {
      const res = await api.uploadCaseData(selectedCaseId, SECTION_KEYS[activeSection], file, {});
      setUploadStatus({
        ok: true,
        msg: `Uploaded ${res.filename} (SHA-256: ${String(res.sha256 || '').slice(0, 12)}…, class: ${res.evidence_class})`,
      });
      queryClient.invalidateQueries({ queryKey: ['caseFile', selectedCaseId] });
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
        setFormData((prev) => ({
          ...prev,
          acuteBeds: hs?.estimated_acute_beds ?? prev.acuteBeds,
          icuBeds: hs?.estimated_icu_beds ?? prev.icuBeds,
          initialCompliance: beh?.initial_compliance ?? prev.initialCompliance,
        }));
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

  const handleLaunchSimulation = async () => {
    setIsLaunching(true);
    setLaunchError(null);
    try {
      const job = await api.launchV2Run({
        region_id: formData.regionId || 'example_synthetic',
        disease_id: formData.diseaseId,
        scenario_id: formData.scenarioId,
        behavior_id: formData.behaviorId,
        scale_agents: formData.agentCount || limits?.default_agents || 20000,
        horizon_days: formData.horizonDays || 60,
        behavior_mode: formData.behaviorMode,
        allow_degrade: false,
        n_replicates: formData.replicates || 1,
        use_mock: false,
      });
      try {
        if (selectedCaseId) await api.lockCaseFile(selectedCaseId, job.job_id);
      } catch {
        // non-blocking
      }
      navigate(`/simulate?jobId=${job.job_id}`);
    } catch (err: any) {
      setLaunchError(err?.message || 'Unable to start simulation');
      setIsLaunching(false);
    }
  };

  const sections = [
    { title: 'Area & Population', icon: Users, desc: 'Region pack, population total, and admin level' },
    { title: 'Work, Schools & Venues', icon: Building, desc: 'Upload CSV data or download templates for venues & commute' },
    { title: 'Health System & Beds', icon: Hospital, desc: 'Acute & ICU bed counts saved to case file' },
    { title: 'Pathogen & State Graph', icon: Activity, desc: 'Disease pack, R0, and incubation period' },
    { title: 'People & Behavior', icon: Sliders, desc: 'Behavior pack, decision mode, compliance, and rumor rate' },
    { title: 'Intervention Timeline', icon: ShieldCheck, desc: 'Selected scenario pack and its scheduled interventions' },
    { title: 'Run Settings & Budget', icon: Play, desc: 'Agent count, stochastic replicates, and horizon days' },
    { title: 'Review & Launch', icon: Lock, desc: 'Inspect pack overrides vs saved case inputs before launch' },
  ];

  const completenessPct = Math.round(((activeCase?.completeness as number) ?? 0) * 100);
  const realInterventions: Array<Record<string, any>> = scenarioDetail?.interventions || [];

  return (
    <div className="flex-1 flex bg-transparent overflow-hidden">
      <input ref={fileInputRef} type="file" accept=".csv,.xlsx,.xls" className="hidden" onChange={handleFileChange} />

      {/* Left Column: Collapsible Contextual Sidebar */}
      <aside
        className={`bg-[#EAE7F2]/90 backdrop-blur-md border-r border-[#DFDCE8] flex flex-col shrink-0 transition-all duration-300 ${sidebarCollapsed ? 'w-16' : 'w-80'
          }`}
      >
        <div className={`p-3 border-b border-[#DFDCE8] ${sidebarCollapsed ? 'flex flex-col items-center gap-2' : 'space-y-2.5'}`}>
          <div className="flex items-center justify-between gap-2 w-full">
            {!sidebarCollapsed && (
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-[#5E5C6B] truncate">
                Authority Case Files
              </h2>
            )}
            <div className="flex items-center gap-1 ml-auto">
              {!sidebarCollapsed && (
                <>
                  <button
                    onClick={handleCreateCase}
                    className="text-xs font-semibold text-[#0F0F0F] bg-[#B7E56A] hover:bg-[#BEF54D] flex items-center gap-1 px-2.5 py-1 rounded-full transition-colors"
                  >
                    <Plus className="w-3 h-3" /> New
                  </button>
                  <button
                    onClick={handleDuplicateCase}
                    disabled={!selectedCaseId}
                    className="text-xs font-medium text-[#5E5C6B] hover:text-[#0F0F0F] flex items-center gap-1 px-2 py-1 rounded-full hover:bg-white/10 disabled:opacity-40"
                    title="Duplicate selected case"
                  >
                    <Copy className="w-3 h-3" />
                  </button>
                </>
              )}
              <button
                onClick={toggleSidebar}
                className="p-1.5 rounded-lg text-[#5E5C6B] hover:text-[#0F0F0F] hover:bg-white/10 transition-colors"
                title={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                aria-label={sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              >
                {sidebarCollapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
              </button>
            </div>
          </div>

          {!sidebarCollapsed && (
            loadingCases ? (
              <div className="text-xs text-[#777582] flex items-center gap-1.5 py-2">
                <Loader2 className="w-3.5 h-3.5 animate-spin" /> Loading case files…
              </div>
            ) : (
              <div className="space-y-1.5 max-h-52 overflow-y-auto">
                {caseList.map((c: any) => {
                  const isSelected = c.id === selectedCaseId;
                  const pct = Math.round(((c.completeness as number) ?? 0) * 100);
                  return (
                    <button
                      key={c.id}
                      onClick={() => {
                        hydratedCaseRef.current = '';
                        setSelectedCaseId(c.id);
                      }}
                      className={`w-full text-left p-2.5 rounded-xl border transition-all ${isSelected
                        ? 'bg-[#8A8BFE]/15 border-[#8A8BFE]/45 text-[#0F0F0F]'
                        : 'bg-white/75 border-[#DFDCE8] hover:border-white/20 text-[#2B2936]'
                        }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1.5">
                        <span className="text-xs font-semibold truncate text-[#0F0F0F]">
                          {c.title}
                        </span>
                        {c.is_demo && (
                          <span className="text-[10px] font-mono font-semibold px-1.5 py-0.5 rounded-full bg-[#FBBF24]/15 text-[#9E6A12] border border-[#FBBF24]/30 shrink-0">
                            DEMO
                          </span>
                        )}
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-1.5 bg-white/10 rounded-full overflow-hidden">
                          <div className="h-full bg-[#8A8BFE] rounded-full" style={{ width: `${pct}%` }} />
                        </div>
                        <span className="text-[10px] font-mono text-[#5E5C6B]">{pct}%</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )
          )}

          {sidebarCollapsed && (
            <button
              onClick={handleCreateCase}
              title="New Case File"
              className="p-2 rounded-xl bg-[#B7E56A] hover:bg-[#BEF54D] text-[#0F0F0F] transition-colors"
            >
              <Plus className="w-4 h-4" />
            </button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto p-2.5 space-y-1">
          {!sidebarCollapsed && (
            <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-[#5E5C6B]">
              8-Section Intake
            </div>
          )}
          {sections.map((sec, idx) => {
            const Icon = sec.icon;
            const isActive = activeSection === idx;
            const secDone = Boolean(activeCase?.sections?.[SECTION_KEYS[idx]]?.is_complete);
            return (
              <button
                key={idx}
                onClick={() => setActiveSection(idx)}
                title={`${idx + 1}. ${sec.title} — ${sec.desc}`}
                className={`w-full flex items-center ${sidebarCollapsed ? 'justify-center p-2.5' : 'justify-between p-2.5'} rounded-xl text-left transition-all border ${isActive
                  ? 'bg-[#EDF9D4] text-[#0F0F0F] border-[#B7E56A]'
                  : 'border-transparent text-[#1F1E26] hover:text-[#0F0F0F] hover:bg-white/70'
                  }`}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-[#0F0F0F]' : 'text-[#5E5C6B]'}`} />
                  {!sidebarCollapsed && (
                    <div className="truncate">
                      <div className={`text-xs font-semibold leading-tight truncate ${isActive ? 'text-[#0F0F0F]' : ''}`}>
                        {idx + 1}. {sec.title}
                      </div>
                      <div className="text-[10px] truncate text-[#5E5C6B]">
                        {sec.desc}
                      </div>
                    </div>
                  )}
                </div>
                {!sidebarCollapsed && (
                  secDone ? (
                    <CheckCircle2 className={`w-3.5 h-3.5 shrink-0 ${isActive ? 'text-[#0F0F0F]' : 'text-[#34D399]'}`} />
                  ) : (
                    <ChevronRight className={`w-3.5 h-3.5 shrink-0 ${isActive ? 'text-[#0F0F0F]' : 'text-[#777582]'}`} />
                  )
                )}
              </button>
            );
          })}
        </div>

        <div className="p-3 border-t border-[#DFDCE8] bg-white/[0.02]">
          <button
            onClick={() => selectedCaseId && window.open(`/api/v2/case-files/${selectedCaseId}/export`, '_blank')}
            disabled={!selectedCaseId}
            title="Export Case Bundle (.zip)"
            className="w-full flex items-center justify-center gap-2 py-2 px-3 rounded-xl border border-[#D4D0E0] bg-[#EFEDF5]/80 text-[#2B2936] hover:text-[#0F0F0F] hover:bg-white/[0.08] text-xs font-medium disabled:opacity-40 transition-colors"
          >
            <Download className="w-3.5 h-3.5 text-[#8A8BFE] shrink-0" />
            {!sidebarCollapsed && <span>Export Case Bundle (.zip)</span>}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col overflow-y-auto p-5 lg:p-6 max-w-6xl mx-auto w-full space-y-4">
        {/* Compact Dark Hero Summary (~115px) */}
        <section className="surface-hero-dark rounded-2xl px-5 py-4 text-white flex flex-col lg:flex-row lg:items-center justify-between gap-4">
          <div className="min-w-0 space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded-full bg-white/10 text-[#D0CDDB] border border-white/15">
                Step {activeSection + 1} / {sections.length}
              </span>
              <span className="text-[11px] text-[#D0CDDB]/80">
                {saveState === 'saving'
                  ? 'Saving…'
                  : saveState === 'saved'
                    ? 'Synced'
                    : saveState === 'error'
                      ? `Save failed: ${saveError}`
                      : 'Authority Case File'}
              </span>
            </div>
            <h1 className="text-lg font-medium text-white tracking-tight truncate" title={activeCase?.title || 'Authority Case File'}>
              {activeCase?.title || 'Authority Case File'}
            </h1>
            <p className="text-xs text-[#D0CDDB]/80 truncate max-w-2xl" title={activeCase?.description}>
              {activeCase?.description || 'Configure outbreak parameters and upload regional data.'}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-4 shrink-0">
            <div className="flex items-center gap-4 text-xs border-r border-white/10 pr-4">
              <div>
                <span className="text-[10px] uppercase tracking-wider text-[#D0CDDB]/75 block">Completeness</span>
                <span className="font-mono font-semibold text-[#BEF54D] tabular-nums">{completenessPct}%</span>
              </div>
              <div>
                <span className="text-[10px] uppercase tracking-wider text-[#D0CDDB]/75 block">Region</span>
                <span className="font-mono font-medium text-[#B4B5FF] max-w-[130px] truncate block" title={formData.regionId}>
                  {formData.regionId || '—'}
                </span>
              </div>
              <div className="hidden sm:block">
                <span className="text-[10px] uppercase tracking-wider text-[#D0CDDB]/75 block">Population</span>
                <span className="font-mono font-medium text-white tabular-nums">
                  {formData.totalPopulation ? formData.totalPopulation.toLocaleString() : '—'}
                </span>
              </div>
              <div className="hidden xl:block">
                <span className="text-[10px] uppercase tracking-wider text-[#D0CDDB]/75 block">Pathogen</span>
                <span className="font-mono font-medium text-white max-w-[150px] truncate block" title={formData.diseaseId}>
                  {formData.diseaseId || '—'}
                </span>
              </div>
            </div>
            <button
              onClick={() => fileInputRef.current?.click()}
              disabled={!selectedCaseId}
              className="flex items-center gap-1.5 px-3.5 py-2 rounded-full bg-[#BEF54D] hover:bg-[#AEEC35] text-[#0F0F0F] text-xs font-semibold transition-colors disabled:opacity-40"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>Import CSV / Excel</span>
            </button>
          </div>
        </section>

        {uploadStatus && (
          <div
            className={`p-3 rounded-xl border text-xs flex items-center gap-2 ${uploadStatus.ok ? 'bg-[#ECF7F3] border-[#BEE3D8] text-[#1E7A60]' : 'bg-[#FDEEEF] border-[#F2BCC1] text-[#C24150]'
              }`}
          >
            {uploadStatus.ok ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertCircle className="w-4 h-4 shrink-0" />}
            <span>{uploadStatus.msg}</span>
          </div>
        )}

        <div className="surface-panel rounded-2xl p-5 space-y-5">
          <div className="flex items-center justify-between border-b border-[#E2DFEC] pb-4">
            <div>
              <h3 className="text-base font-semibold text-[#0F0F0F]">
                Section {activeSection + 1}: {sections[activeSection].title}
              </h3>
              <p className="text-xs text-[#5E5C6B] mt-0.5">{sections[activeSection].desc}</p>
            </div>
            {activeSection === 2 && (
              <button
                onClick={handleProposeEstimates}
                disabled={estimateLoading}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 text-xs font-medium"
              >
                <Sparkles className="w-3.5 h-3.5 text-amber-600" />
                {estimateLoading ? 'Estimating…' : 'Propose Assumed Estimates'}
              </button>
            )}
          </div>

          {activeSection === 0 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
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
                  className="w-full h-9"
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
          )}

          {activeSection === 1 && (
            <div className="p-4 rounded-lg bg-[#F7F6FA] border border-[#DFDCE8] space-y-3">
              <p className="text-xs text-[#5E5C6B]">
                Upload a CSV for venues or origin-destination commute flows, or download a template.
              </p>
              <div className="flex flex-wrap gap-3">
                <button
                  onClick={() => fileInputRef.current?.click()}
                  className="px-3 py-1.5 rounded-lg bg-blue-600 text-[#0F0F0F] text-xs font-medium hover:bg-blue-700"
                >
                  Upload CSV
                </button>
                <button
                  onClick={() => window.open('/api/v2/case-files/templates/commute_matrix.csv', '_blank')}
                  className="text-xs text-blue-600 hover:underline"
                >
                  Download Commute Template CSV
                </button>
                <button
                  onClick={() => window.open('/api/v2/case-files/templates/areas.csv', '_blank')}
                  className="text-xs text-blue-600 hover:underline"
                >
                  Download Areas Template CSV
                </button>
              </div>
            </div>
          )}

          {activeSection === 2 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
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
          )}

          {activeSection === 3 && (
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
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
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
                  {r0Meta?.description && <span className="text-[11px] text-[#777582] mt-1 block">{r0Meta.description}</span>}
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
          )}

          {activeSection === 4 && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-6">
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
                  <option value="decision_model">LLM Decision Model</option>
                  <option value="full_agent">LLM Full Agent</option>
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
                <label className="epi-label">
                  {rumorMeta?.label || 'Rumor / Misinformation Spread Rate'}
                </label>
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
          )}

          {activeSection === 5 && (
            <div className="space-y-4">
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
              <h4 className="text-xs font-semibold text-[#2B2936] uppercase tracking-wider">
                Scenario Interventions ({realInterventions.length})
              </h4>
              {realInterventions.length === 0 ? (
                <div className="p-4 rounded-lg border border-[#DFDCE8] bg-[#F7F6FA] text-xs text-[#5E5C6B]">
                  No scheduled interventions in <code>{formData.scenarioId}</code> (unmitigated baseline).
                </div>
              ) : (
                <div className="border border-[#DFDCE8] rounded-lg overflow-hidden">
                  <table className="min-w-full text-xs divide-y divide-slate-200">
                    <thead className="bg-[#F7F6FA] text-[#5E5C6B] font-semibold">
                      <tr>
                        <th className="p-2.5 text-left">Window</th>
                        <th className="p-2.5 text-left">Measure</th>
                        <th className="p-2.5 text-left">Area</th>
                        <th className="p-2.5 text-left">Stringency</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#ECEAF3]">
                      {realInterventions.map((iv, idx) => (
                        <tr key={idx}>
                          <td className="p-2.5 font-mono">
                            Day {iv.start_day}–{iv.end_day}
                          </td>
                          <td className="p-2.5 font-medium text-[#0F0F0F]">{iv.measure_type || iv.name}</td>
                          <td className="p-2.5 text-[#5E5C6B]">{iv.area_id || 'ALL'}</td>
                          <td className="p-2.5 font-mono">{Math.round(Number(iv.stringency ?? 1) * 100)}%</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {activeSection === 6 && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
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
          )}

          {activeSection === 7 && (
            <div className="space-y-4">
              <div className="p-4 rounded-xl border border-amber-200 bg-amber-50 flex items-start gap-3 text-xs text-[#0F0F0F]">
                <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
                <div>
                  <div className="font-semibold">Case File vs. Run Pack Scope</div>
                  <p className="mt-1 leading-relaxed">
                    These values are saved to the case file, but <code>POST /api/v2/runs</code> uses pack defaults for:{' '}
                    <strong>
                      population, acute/ICU beds, R0, incubation, initial compliance, and rumor adoption
                    </strong>{' '}
                    (unless compiled via backend <code>case_id</code>). Launching below runs pack{' '}
                    <code>{formData.regionId}</code> / <code>{formData.diseaseId}</code> / <code>{formData.scenarioId}</code>.
                  </p>
                </div>
              </div>

              {launchError && (
                <div className="p-3 rounded-xl border border-rose-200 bg-rose-50 text-xs text-rose-800 flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                  <span>{launchError}</span>
                </div>
              )}

              <div className="flex justify-end">
                <button
                  onClick={handleLaunchSimulation}
                  disabled={isLaunching}
                  className="flex items-center gap-2 px-6 py-2.5 rounded-full bg-[#BEF54D] hover:bg-[#AEEC35] disabled:opacity-50 text-[#0F0F0F] font-semibold text-sm transition-colors"
                >
                  {isLaunching ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
                  {isLaunching ? 'Launching…' : 'Lock & Launch Simulation'}
                </button>
              </div>
            </div>
          )}

          <div className="flex items-center justify-between pt-4 border-t border-[#DFDCE8]">
            <button
              onClick={() => setActiveSection((prev) => Math.max(0, prev - 1))}
              disabled={activeSection === 0}
              className="px-4 py-2 rounded-full border border-[#DFDCE8] bg-white/90 text-xs font-medium text-[#0F0F0F] hover:bg-[#EFEDF5]/80 disabled:opacity-40"
            >
              Previous
            </button>
            <button
              onClick={() => setActiveSection((prev) => Math.min(sections.length - 1, prev + 1))}
              disabled={activeSection === sections.length - 1}
              className="px-5 py-2 rounded-full bg-[#0F0F0F] hover:bg-[#262626] text-white text-xs font-medium disabled:opacity-40"
            >
              Next Section
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
