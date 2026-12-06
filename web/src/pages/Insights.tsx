import React, { useState, useEffect } from 'react';
import { RunPopulationSummary } from '../components/RunPopulationSummary';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import ReactECharts from 'echarts-for-react';
import {
  MapPin,
  Hospital,
  Scale,
  GitCompare,
  Sliders,
  Sparkles,
  Download,
  AlertTriangle,
  Activity,
  Layers,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  ShieldCheck,
  ShieldAlert,
  Info,
  Clock,
  User,
  Users,
  Brain,
  HelpCircle,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { AgentDossierModal } from '../components/AgentDossierModal';
import { SpatialDioramaCanvas } from '../components/SpatialDioramaCanvas';
import { DarkMetricPanel, FeaturedMetric } from '../components/DarkMetricPanel';
import { DarkSelect } from '../components/DarkSelect';
import { PolicyAdvisorPanel } from '../components/PolicyAdvisorPanel';
import { EmptyStateCard } from '../components/ui/EmptyStateCard';
import { EpiButton } from '../components/ui/EpiButton';
import { BarChart3, Play } from 'lucide-react';
import { BASE_LEGEND, BASE_TOOLTIP, BASE_X_AXIS, BASE_Y_AXIS, CHART_PALETTE } from '../lib/chartTheme';

const TAB_MAPPING: Record<string, string> = {
  trajectories: 'health-system',
  spatial: 'where-when',
  capacity: 'health-system',
  behavior: 'why',
  behaviors: 'why',
  equity: 'equity',
  compare: 'measures',
  pareto: 'measures',
  advisor: 'advisor',
  calibration: 'how-sure',
};

export const Insights: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const rawTab = searchParams.get('tab') || 'where-when';
  const activeTab = TAB_MAPPING[rawTab] || rawTab;

  // Inspector modal state
  const [inspectAgentId, setInspectAgentId] = useState<number | null>(null);

  // "How to read this" accordion states per tab
  const [expandedGuides, setExpandedGuides] = useState<Record<string, boolean>>({
    'where-when': true,
    'health-system': true,
    measures: true,
    equity: true,
    why: true,
    'how-sure': true,
  });

  const toggleGuide = (tabKey: string) => {
    setExpandedGuides((prev) => ({ ...prev, [tabKey]: !prev[tabKey] }));
  };

  // Completed Runs Query
  const { data: runsList } = useQuery({
    queryKey: ['runsList'],
    queryFn: () => api.listRuns(50),
    refetchInterval: 10000,
  });

  const completedRuns = (runsList?.jobs || [])
    .filter((j) => j.status === 'COMPLETED' && !j.is_mock)
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());

  const selectedJobId = searchParams.get('jobId');
  const activeRunId = selectedJobId || '';

  const activeJob = completedRuns.find((job) => job.job_id === activeRunId);
  const selectedAnyJob = (runsList?.jobs || []).find((job) => job.job_id === activeRunId);

  // Specific 6 Decision-Support Queries
  const { data: whereWhenData, isLoading: loadingWhereWhen } = useQuery({
    queryKey: ['insightsWhereWhen', activeRunId],
    queryFn: () => api.getInsightsWhereWhen(activeRunId),
    enabled: !!activeRunId,
  });

  const { data: healthData, isLoading: loadingHealth } = useQuery({
    queryKey: ['insightsHealthSystem', activeRunId],
    queryFn: () => api.getInsightsHealthSystem(activeRunId),
    enabled: !!activeRunId,
  });

  const { data: measuresData, isLoading: loadingMeasures } = useQuery({
    queryKey: ['insightsMeasures', activeRunId],
    queryFn: () => api.getInsightsMeasures(activeRunId),
    enabled: !!activeRunId,
  });

  const { data: equityData, isLoading: loadingEquity } = useQuery({
    queryKey: ['insightsEquity', activeRunId],
    queryFn: () => api.getInsightsEquity(activeRunId),
    enabled: !!activeRunId,
  });

  const { data: whyData, isLoading: loadingWhy } = useQuery({
    queryKey: ['insightsWhy', activeRunId],
    queryFn: () => api.getInsightsWhy(activeRunId),
    enabled: !!activeRunId,
  });

  const { data: howSureData, isLoading: loadingHowSure } = useQuery({
    queryKey: ['insightsHowSure', activeRunId],
    queryFn: () => api.getInsightsHowSure(activeRunId),
    enabled: !!activeRunId,
  });

  const isSingleRun = activeJob ? activeJob.request?.n_replicates === 1 : true;

  const decisionTabs = [
    { id: 'where-when', label: '1. Where & When', icon: MapPin, desc: 'Spatial arrival & hospital strain' },
    { id: 'health-system', label: '2. Health System', icon: Hospital, desc: 'Beds, saturation & unmet demand' },
    { id: 'measures', label: '3. What Measures Do', icon: GitCompare, desc: 'Counterfactual deltas & marginal value' },
    { id: 'equity', label: '4. Who Is Hit Hardest', icon: Scale, desc: 'Disparities by age, income & borough' },
    { id: 'why', label: '5. Why: Behavior & Rumors', icon: Brain, desc: 'Adherence, misinformation & stories' },
    { id: 'how-sure', label: '6. How Sure: Trust & Bounds', icon: ShieldCheck, desc: 'Uncertainty drivers & assumptions' },
    { id: 'advisor', label: '7. Policy Advisor', icon: Sparkles, desc: 'Gemini consultation & policy briefs' },
  ];

  return (
    <div className="workspace-page pb-20">
      <div className="max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-8 pt-6 space-y-6">
        <header className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-5 border-b border-[#D8E3EE]">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl sm:text-[1.75rem] font-semibold tracking-tight text-[#0F2236]">
                Analysis &amp; Insights
              </h1>
              <span
                className={`text-[10px] uppercase font-semibold tracking-wider px-2.5 py-0.5 rounded-full border ${
                  howSureData?.validation_status === 'VALIDATED'
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    : 'bg-amber-50 text-amber-800 border-amber-200'
                }`}
              >
                {howSureData?.validation_status || 'UNCALIBRATED'}
              </span>
            </div>
            <p className="text-sm text-[#526A82]">
              Policy-grounded answers across spatial propagation, capacity strain, counterfactuals, equity, and behavioral dynamics.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-[#526A82] uppercase tracking-wider font-semibold">Run</span>
              <DarkSelect
                ariaLabel="Select Completed Run"
                value={activeRunId}
                onValueChange={(jobId) => {
                  const next = new URLSearchParams(searchParams);
                  next.set('jobId', jobId);
                  setSearchParams(next);
                }}
                className="min-w-[260px] max-w-[340px] h-9 rounded-full"
                options={completedRuns.map((j) => ({
                  value: j.job_id,
                  label: `${j.job_id} · ${j.request?.scenario_id || 'baseline'}`,
                  description: `${(j.request?.scale_agents || 50000).toLocaleString()} agents · ${j.total_days}d`,
                }))}
              />
            </div>

            {!activeJob ? null : isSingleRun ? (
              <span className="inline-flex items-center gap-1.5 px-3 h-9 rounded-full text-xs font-medium bg-amber-50 text-amber-800 border border-amber-200">
                <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                Single Run &mdash; CIs omitted
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-3 h-9 rounded-full text-xs font-medium bg-blue-50 text-[#2563EB] border border-blue-200">
                <span className="w-1.5 h-1.5 rounded-full bg-[#2563EB]" />
                {(activeJob?.request?.n_replicates || 1) >= 30
                  ? `${activeJob?.request?.n_replicates} Replicates · 95% CIs`
                  : `${activeJob?.request?.n_replicates} Replicates (<30 — CIs omitted)`}
              </span>
            )}

            <EpiButton
              variant="secondaryLight"
              size="md"
              onClick={() => navigate(activeRunId ? `/agents?jobId=${encodeURIComponent(activeRunId)}` : '/agents')}
            >
              <Users className="w-3.5 h-3.5 text-[#2563EB]" />
              <span>Census Explorer</span>
            </EpiButton>
          </div>
        </header>
        <RunPopulationSummary jobId={activeRunId} />

        <div className="flex flex-col lg:flex-row gap-6 items-start">
        {/* Contextual Ocean-Slate Sidebar (Desktop) / Pill Strip (Mobile) */}
        <aside className="w-full lg:w-64 shrink-0 bg-white/95 backdrop-blur-md border border-[#D8E3EE] rounded-2xl p-2 flex lg:flex-col gap-1 overflow-x-auto lg:sticky lg:top-20 shadow-xs">
          <div className="hidden lg:block px-3 py-2 text-[10px] font-semibold uppercase tracking-wider text-[#526A82]">
            Analytical Lenses
          </div>
          {decisionTabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => {
                  setSearchParams({ tab: tab.id, jobId: activeRunId });
                }}
                className={`flex items-center gap-2.5 px-3.5 py-2.5 rounded-xl text-left text-xs transition cursor-pointer whitespace-nowrap lg:whitespace-normal border ${
                  active
                    ? 'bg-[#264867] text-white border-[#1E3B56] font-semibold shadow-xs'
                    : 'border-transparent text-[#526A82] hover:text-[#0F2236] hover:bg-[#F3F7FB] font-medium'
                }`}
              >
                <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-[#CCF381]' : 'text-[#526A82]'}`} strokeWidth={1.75} />
                <div className="min-w-0">
                  <div className={`leading-tight ${active ? 'text-white' : ''}`}>{tab.label}</div>
                  <div className={`hidden lg:block text-[10px] mt-0.5 ${active ? 'text-slate-200/80' : 'text-[#526A82]'}`}>
                    {tab.desc}
                  </div>
                </div>
              </button>
            );
          })}
        </aside>

        <div className="w-full min-w-0 space-y-6 lg:flex-1">
          {!activeRunId ? (
            <EmptyStateCard
              icon={BarChart3}
              eyebrow="Completed Run Required"
              title="Select a completed simulation to view insights"
              description={
                completedRuns.length > 0
                  ? 'Spatial arrival, hospital capacity strain, counterfactual deltas, equity breakdowns, and behavioral analyses require a completed simulation run. Choose one from the Run selector above.'
                  : 'No completed simulation runs are available yet. Configure a Case File and run a simulation to completion first.'
              }
              actions={
                <>
                  <EpiButton variant="primary" size="lg" onClick={() => navigate('/simulate')}>
                    <Play className="w-3.5 h-3.5" />
                    <span>Open Simulation Control</span>
                  </EpiButton>
                  <EpiButton variant="secondaryLight" size="lg" onClick={() => navigate('/case-file')}>
                    <span>Configure Case File</span>
                  </EpiButton>
                </>
              }
            />
          ) : selectedAnyJob && selectedAnyJob.status !== 'COMPLETED' ? (
            <EmptyStateCard
              icon={Activity}
              tone="warning"
              eyebrow={`Run Status: ${selectedAnyJob.status}`}
              title={`Run ${activeRunId} is not completed yet`}
              description="Post-run analytical lenses (spatial arrival, counterfactuals, equity, and uncertainty bounds) require a completed run. You can monitor live progress in Simulation Control or inspect persisted agents."
              actions={
                <>
                  <EpiButton
                    variant="primary"
                    size="lg"
                    onClick={() => navigate(`/simulate?jobId=${encodeURIComponent(activeRunId)}`)}
                  >
                    <Play className="w-3.5 h-3.5" />
                    <span>Monitor Run in Simulation</span>
                  </EpiButton>
                  <EpiButton
                    variant="secondaryLight"
                    size="lg"
                    onClick={() => navigate(`/agents?jobId=${encodeURIComponent(activeRunId)}`)}
                  >
                    <span>Inspect Agents</span>
                  </EpiButton>
                </>
              }
            />
          ) : null}

        {/* =========================================================================
            TAB 1: WHERE AND WHEN
           ========================================================================= */}
        {activeTab === 'where-when' && whereWhenData && (
          <div className="space-y-6">
            {/* Guidance & Raw Link Card */}
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-[#0F172A] flex items-center gap-2">
                    <MapPin className="w-5 h-5 text-[#2563EB]" />
                    Where and When: Spatial Arrival Sequence & Clinical Strain
                  </h2>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Which sectors are hit first, in what sequence transmission propagates, and when local hospitals strain.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/where-when`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-[#265A49] hover:text-[#0F172A] bg-[#2563EB]/15 px-3 py-1 rounded-full border border-[#2563EB]/30"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('where-when')}
                    className="text-xs text-[#64748B] hover:text-[#0F172A] flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['where-when'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['where-when'] && (
                <div className="p-3.5 rounded-xl epi-callout space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-[#0F172A]">Decision Guide for Incident Command:</p>
                  <p>
                    &bull; <strong>Arrival Day:</strong> The simulation day when local transmission first established in that borough (&ge; 1 incident infection).
                  </p>
                  <p>
                    &bull; <strong>Hospital Strain Day:</strong> Estimated day when local acute demand crosses 70% of surge thresholds, indicating when triage protocols must activate.
                  </p>
                  <p>
                    &bull; <strong>Resource Staging:</strong> Prioritize prepositioning mobile testing units and PPE supplies to sectors listed early in the transmission arrival sequence.
                  </p>
                </div>
              )}
            </div>

            {/* Dark Gradient Spatial Arrival Command Panel */}
            <DarkMetricPanel
              eyebrow="Spatial Arrival & Propagation"
              title={`Origin: Sector ${whereWhenData.first_hit_area}`}
              subtitle="First-hit detection, monitored areas, and earliest clinical surge onset."
              badge={`Day ${whereWhenData.first_hit_day} Detection`}
              badgeTone="lime"
            >
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-5">
                <FeaturedMetric
                  label="Outbreak Seed Origin"
                  value={`Sector ${whereWhenData.first_hit_area}`}
                  sublabel={`Day ${whereWhenData.first_hit_day} detection`}
                  tone="lime"
                />
                <FeaturedMetric
                  label="Monitored Areas"
                  value={`${whereWhenData.areas.length} Areas`}
                  sublabel="Ordered by arrival day"
                  tone="periwinkle"
                />
                <FeaturedMetric
                  label="First Peak Transmission"
                  value={`Day ${whereWhenData.areas[0]?.peak_day || 0}`}
                  sublabel="First wave climax"
                  tone="white"
                />
                <FeaturedMetric
                  label="Earliest Hospital Strain"
                  value={`Day ${whereWhenData.areas[0]?.hospital_strain_day || 0}`}
                  sublabel="Clinical surge onset"
                  tone="danger"
                />
              </div>
            </DarkMetricPanel>

            {/* Signature Spatial City Diorama */}
            <SpatialDioramaCanvas
              areas={whereWhenData.areas}
              firstHitArea={whereWhenData.first_hit_area}
              firstHitDay={whereWhenData.first_hit_day}
            />

            {/* Arrival Sequence & Timing Table */}
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl shadow-xs overflow-hidden">
              <div className="px-6 py-3.5 bg-[#F1F5F9] border-b border-[#E2E8F0] flex justify-between items-center text-xs">
                <span className="font-bold text-[#0F172A] uppercase tracking-wider">
                  Chronological Sector Arrival Sequence & Attack Rates
                </span>
                <span className="font-mono text-[#64748B]">Sorted by Arrival Day</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] bg-white/95 text-[#64748B] uppercase font-semibold text-[10px]">
                      <th className="py-2.5 px-4">Order</th>
                      <th className="py-2.5 px-4">Sector / Area</th>
                      <th className="py-2.5 px-4">Population</th>
                      <th className="py-2.5 px-4">Arrival Day</th>
                      <th className="py-2.5 px-4">Peak Day</th>
                      <th className="py-2.5 px-4">Hospital Strain Day</th>
                      <th className="py-2.5 px-4">Attack Rate</th>
                      <th className="py-2.5 px-4">Status Phase</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5EDE6] font-sans">
                    {whereWhenData.areas.map((a, idx) => (
                      <tr key={a.area_id} className="hover:bg-[#F1F5F9] transition">
                        <td className="py-2.5 px-4 font-mono font-bold text-[#64748B]">#{idx + 1}</td>
                        <td className="py-2.5 px-4 font-bold text-[#0F172A]">
                          {a.name} <span className="text-[#64748B] font-mono text-[10px]">({a.area_id})</span>
                        </td>
                        <td className="py-2.5 px-4 font-mono text-[#0F172A]">{a.population.toLocaleString()}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-[#2563EB]">Day {a.arrival_day}</td>
                        <td className="py-2.5 px-4 font-mono text-[#0F172A]">Day {a.peak_day}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-[#C24150]">
                          {a.hospital_strain_day != null ? `Day ${a.hospital_strain_day}` : '—'}
                        </td>
                        <td className="py-2.5 px-4">
                          <span className="font-mono font-bold text-[#0F172A]">{(a.attack_rate * 100).toFixed(1)}%</span>
                        </td>
                        <td className="py-2.5 px-4">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                              a.status === 'Hit First'
                                ? 'bg-[#FDEEEF] text-[#C24150] border-[#F28B95]/30'
                                : a.status === 'Secondary Wave'
                                ? 'bg-[#FFF6E5] text-[#9E6A12] border-[#FBBF24]/30'
                                : 'bg-[#F8FAFC] text-[#0F172A] border-[#E2E8F0]'
                            }`}
                          >
                            {a.status}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* =========================================================================
            TAB 2: HEALTH SYSTEM
           ========================================================================= */}
        {activeTab === 'health-system' && healthData && (
          <div className="space-y-6">
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-[#0F172A] flex items-center gap-2">
                    <Hospital className="w-5 h-5 text-rose-600" />
                    Health System: Clinical Capacity Strain & Unmet Demand
                  </h2>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Bed saturation against baseline hospital ceilings, unserved patients, and duration of capacity breach.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/health-system`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-[#265A49] hover:text-[#0F172A] bg-[#2563EB]/15 px-3 py-1 rounded-full border border-[#2563EB]/30"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('health-system')}
                    className="text-xs text-[#64748B] hover:text-[#0F172A] flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['health-system'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['health-system'] && (
                <div className="p-3.5 rounded-xl epi-callout space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-[#0F172A]">Decision Guide for Hospital Logistics:</p>
                  <p>
                    &bull; <strong>Saturation &gt; 100%:</strong> Occurs when acute or ICU bed demand exceeds budgeted capacity. During breach, triage must ration admission.
                  </p>
                  <p>
                    &bull; <strong>Unserved Patients:</strong> Number of patients requiring acute or ICU care who could not be accommodated on that day due to saturation.
                  </p>
                  <p>
                    &bull; <strong>Overflow Mortality:</strong> Excess fatalities attributable specifically to unserved hospital demand (clinical system failure).
                  </p>
                </div>
              )}
            </div>

            {/* Dark Gradient Capacity Strain Hero */}
            <DarkMetricPanel
              eyebrow="Clinical Capacity & Unmet Demand"
              title="Acute & ICU Saturation Telemetry"
              subtitle="Peak hospital demand vs. physical bed ceilings across the simulation horizon."
              badge={
                healthData.icu_ventilated_beds.saturation_pct > 100 || healthData.acute_general_beds.saturation_pct > 100
                  ? 'CAPACITY BREACH'
                  : 'WITHIN CAPACITY'
              }
              badgeTone={
                healthData.icu_ventilated_beds.saturation_pct > 100 || healthData.acute_general_beds.saturation_pct > 100
                  ? 'danger'
                  : 'lime'
              }
            >
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-5">
                <FeaturedMetric
                  label="Acute Saturation"
                  value={`${healthData.acute_general_beds.saturation_pct.toFixed(1)}%`}
                  sublabel={`Peak ${healthData.acute_general_beds.peak_demand.toFixed(0)} / ${healthData.acute_general_beds.capacity.toFixed(0)} beds`}
                  tone={healthData.acute_general_beds.saturation_pct > 100 ? 'danger' : 'lime'}
                />
                <FeaturedMetric
                  label="ICU Saturation"
                  value={`${healthData.icu_ventilated_beds.saturation_pct.toFixed(1)}%`}
                  sublabel={`Peak ${healthData.icu_ventilated_beds.peak_demand.toFixed(0)} / ${healthData.icu_ventilated_beds.capacity.toFixed(0)} ICU`}
                  tone={healthData.icu_ventilated_beds.saturation_pct > 100 ? 'danger' : 'periwinkle'}
                />
                <FeaturedMetric
                  label="Unserved Patients"
                  value={(healthData.acute_general_beds.unserved_patients ?? 0).toLocaleString()}
                  sublabel={`${healthData.acute_general_beds.days_over_capacity}d acute breach`}
                  tone="white"
                />
                <FeaturedMetric
                  label="Overflow Mortality"
                  value={(healthData.total_overflow_deaths ?? 0).toLocaleString()}
                  sublabel={`${healthData.icu_ventilated_beds.days_over_capacity}d ICU breach`}
                  tone="danger"
                />
              </div>
            </DarkMetricPanel>

            {/* Acute & ICU Headroom Cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Acute Beds */}
              <div className="bg-white/95 p-5 rounded-2xl border border-[#E2E8F0] shadow-xs space-y-4">
                <div className="flex justify-between items-center">
                  <div className="flex items-center gap-2">
                    <Hospital className="w-4 h-4 text-[#2563EB]" />
                    <h3 className="font-bold text-[#0F172A] text-xs uppercase tracking-wider">Acute General Beds</h3>
                  </div>
                  <span
                    className={`text-xs font-bold px-2 py-0.5 rounded border ${
                      healthData.acute_general_beds.saturation_pct > 100
                        ? 'bg-[#FDEEEF] text-[#C24150] border-[#F28B95]/30'
                        : 'bg-[#34D399]/15 text-[#2563EB] border-[#34D399]/30'
                    }`}
                  >
                    {healthData.acute_general_beds.saturation_pct}% Saturation
                  </span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center text-xs">
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Bed Capacity</span>
                    <span className="font-bold font-mono text-[#0F172A] text-sm">{healthData.acute_general_beds.capacity.toFixed(0)}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Peak Demand</span>
                    <span className="font-bold font-mono text-[#0F172A] text-sm">{healthData.acute_general_beds.peak_demand.toFixed(0)}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Days Over Capacity</span>
                    <span className="font-bold font-mono text-rose-600 text-sm">{healthData.acute_general_beds.days_over_capacity}d</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Unserved Patients</span>
                    <span className="font-bold font-mono text-[#C24150] text-sm">{healthData.acute_general_beds.unserved_patients.toLocaleString()}</span>
                  </div>
                </div>
              </div>

              {/* ICU Beds */}
              <div className="bg-white/95 p-5 rounded-2xl border border-[#E2E8F0] shadow-xs space-y-4">
                <div className="flex justify-between items-center">
                  <div className="flex items-center gap-2">
                    <Activity className="w-4 h-4 text-[#0F5C4D]" />
                    <h3 className="font-bold text-[#0F172A] text-xs uppercase tracking-wider">ICU / Ventilated Beds</h3>
                  </div>
                  <span
                    className={`text-xs font-bold px-2 py-0.5 rounded border ${
                      healthData.icu_ventilated_beds.saturation_pct > 100
                        ? 'bg-[#FDEEEF] text-[#C24150] border-[#F28B95]/30'
                        : 'bg-[#34D399]/15 text-[#2563EB] border-[#34D399]/30'
                    }`}
                  >
                    {healthData.icu_ventilated_beds.saturation_pct}% Saturation
                  </span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-center text-xs">
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">ICU Capacity</span>
                    <span className="font-bold font-mono text-[#0F172A] text-sm">{healthData.icu_ventilated_beds.capacity.toFixed(0)}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Peak Demand</span>
                    <span className="font-bold font-mono text-[#0F172A] text-sm">{healthData.icu_ventilated_beds.peak_demand.toFixed(0)}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Days Over Capacity</span>
                    <span className="font-bold font-mono text-rose-600 text-sm">{healthData.icu_ventilated_beds.days_over_capacity}d</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Overflow Deaths</span>
                    <span className="font-bold font-mono text-[#C24150] text-sm">{healthData.total_overflow_deaths.toLocaleString()}</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Trajectory Chart */}
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
              <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A] block">
                Daily Bed Demand Against Hospital Ceiling
              </span>
              <div className="h-64">
                <ReactECharts
                  key={`health-${activeRunId}`}
                  notMerge={true}
                  option={{
                    tooltip: BASE_TOOLTIP,
                    legend: { ...BASE_LEGEND, left: 0, right: 'auto', top: 0, data: ['Acute Bed Demand', 'Acute Capacity Limit', 'ICU Demand', 'ICU Capacity Limit'] },
                    grid: { left: 52, right: 56, bottom: 24, top: 46, containLabel: true },
                    xAxis: { ...BASE_X_AXIS, type: 'category', data: healthData.daily_trajectory.days.map((d: number) => `Day ${d}`) },
                    yAxis: [
                      { ...BASE_Y_AXIS, type: 'value', name: 'Acute Beds' },
                      { ...BASE_Y_AXIS, type: 'value', name: 'ICU Beds', splitLine: { show: false } },
                    ],
                    series: [
                      {
                        name: 'Acute Bed Demand',
                        type: 'line',
                        yAxisIndex: 0,
                        data: healthData.daily_trajectory.acute_demand,
                        itemStyle: { color: CHART_PALETTE.periwinkle },
                        lineStyle: { width: 2.5 },
                        smooth: false,
                        showSymbol: false,
                      },
                      {
                        name: 'Acute Capacity Limit',
                        type: 'line',
                        yAxisIndex: 0,
                        data: healthData.daily_trajectory.days.map(() => healthData.acute_general_beds.capacity),
                        itemStyle: { color: CHART_PALETTE.danger },
                        lineStyle: { type: 'dashed', width: 1.5 },
                        symbol: 'none',
                      },
                      {
                        name: 'ICU Demand',
                        type: 'line',
                        yAxisIndex: 1,
                        data: healthData.daily_trajectory.icu_demand,
                        itemStyle: { color: CHART_PALETTE.lime },
                        lineStyle: { width: 2.5 },
                        smooth: false,
                        showSymbol: false,
                      },
                      {
                        name: 'ICU Capacity Limit',
                        type: 'line',
                        yAxisIndex: 1,
                        data: healthData.daily_trajectory.days.map(() => healthData.icu_ventilated_beds.capacity),
                        itemStyle: { color: CHART_PALETTE.warning },
                        lineStyle: { type: 'dashed', width: 1.5 },
                        symbol: 'none',
                      },
                    ],
                  }}
                  style={{ height: '100%', width: '100%' }}
                />
              </div>
            </div>
          </div>
        )}

        {/* =========================================================================
            TAB 3: WHAT THE MEASURES DO
           ========================================================================= */}
        {activeTab === 'measures' && measuresData && (
          <div className="space-y-6">
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-[#0F172A] flex items-center gap-2">
                    <GitCompare className="w-5 h-5 text-[#0F5C4D]" />
                    What the Measures Do: Paired Counterfactual Deltas
                  </h2>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Quantified clinical and epidemiological benefits of active interventions relative to the baseline scenario.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/measures`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-[#265A49] hover:text-[#0F172A] bg-[#2563EB]/15 px-3 py-1 rounded-full border border-[#2563EB]/30"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('measures')}
                    className="text-xs text-[#64748B] hover:text-[#0F172A] flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['measures'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['measures'] && (
                <div className="p-3.5 rounded-xl epi-callout space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-[#0F172A]">Decision Guide for Policy Evaluation:</p>
                  <p>
                    &bull; <strong>Deltas:</strong> Display the net lives, beds, and infections saved by implementing this policy package instead of the baseline policy.
                  </p>
                  <p>
                    &bull; <strong>Marginal Value:</strong> Estimates the return on investment (lives saved or beds preserved) per unit of intervention applied.
                  </p>
                </div>
              )}
            </div>

            {/* Deltas Grid */}
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-6 gap-3 text-center">
              <div className="bg-white/95 p-3.5 rounded-xl border border-[#E2E8F0] shadow-2xs">
                <span className="text-[10px] text-[#64748B] uppercase font-semibold block">Lives Preserved</span>
                <span className="text-xl font-bold font-mono text-emerald-600">
                  +{measuresData.deltas.lives_saved.toFixed(0)}
                </span>
                <span className="text-[10px] text-[#64748B] block mt-0.5">Fewer fatalities</span>
              </div>
              <div className="bg-white/95 p-3.5 rounded-xl border border-[#E2E8F0] shadow-2xs">
                <span className="text-[10px] text-[#64748B] uppercase font-semibold block">Infections Averted</span>
                <span className="text-xl font-bold font-mono text-[#2563EB]">
                  +{measuresData.deltas.infections_averted.toLocaleString()}
                </span>
                <span className="text-[10px] text-[#64748B] block mt-0.5">Transmission cuts</span>
              </div>
              <div className="bg-white/95 p-3.5 rounded-xl border border-[#E2E8F0] shadow-2xs">
                <span className="text-[10px] text-[#64748B] uppercase font-semibold block">Attack Rate Cut</span>
                <span className="text-xl font-bold font-mono text-[#0F5C4D]">
                  -{measuresData.deltas.attack_rate_reduction_pct.toFixed(1)}%
                </span>
                <span className="text-[10px] text-[#64748B] block mt-0.5">Overall prevalence</span>
              </div>
              <div className="bg-white/95 p-3.5 rounded-xl border border-[#E2E8F0] shadow-2xs">
                <span className="text-[10px] text-[#64748B] uppercase font-semibold block">Acute Beds Saved</span>
                <span className="text-xl font-bold font-mono text-[#0F5C4D]">
                  +{measuresData.deltas.peak_hospital_beds_saved.toFixed(0)}
                </span>
                <span className="text-[10px] text-[#64748B] block mt-0.5">At peak surge</span>
              </div>
              <div className="bg-white/95 p-3.5 rounded-xl border border-[#E2E8F0] shadow-2xs">
                <span className="text-[10px] text-[#64748B] uppercase font-semibold block">ICU Beds Saved</span>
                <span className="text-xl font-bold font-mono text-[#0F5C4D]">
                  +{measuresData.deltas.peak_icu_beds_saved.toFixed(0)}
                </span>
                <span className="text-[10px] text-[#64748B] block mt-0.5">At peak surge</span>
              </div>
              <div className="bg-white/95 p-3.5 rounded-xl border border-[#E2E8F0] shadow-2xs">
                <span className="text-[10px] text-[#64748B] uppercase font-semibold block">Overflow Days Saved</span>
                <span className="text-xl font-bold font-mono text-amber-600">
                  +{measuresData.deltas.days_in_overflow_averted}d
                </span>
                <span className="text-[10px] text-[#64748B] block mt-0.5">Crisis days spared</span>
              </div>
            </div>

            {/* Marginal Resource Value Cards */}
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-4">
              <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A] block">
                Marginal Resource Tradeoff Analysis
              </span>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                {measuresData.marginal_resource_value.map((m, idx) => (
                  <div key={idx} className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-2">
                    <div className="flex justify-between items-center">
                      <span className="font-bold text-[#0F172A]">{m.resource}</span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#2563EB]/20 text-[#265A49] font-bold">
                        {m.unit}
                      </span>
                    </div>
                    <p className="text-[#64748B] text-xs leading-relaxed">{m.impact}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* =========================================================================
            TAB 4: WHO IS HIT HARDEST (EQUITY)
           ========================================================================= */}
        {activeTab === 'equity' && equityData && (
          <div className="space-y-6">
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-[#0F172A] flex items-center gap-2">
                    <Scale className="w-5 h-5 text-[#0F5C4D]" />
                    Who Is Hit Hardest: Demographic & Socioeconomic Equity
                  </h2>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Disparity analysis evaluating disproportionate disease and mortality burdens across age brackets, income bands, and geography.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/equity`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-[#265A49] hover:text-[#0F172A] bg-[#2563EB]/15 px-3 py-1 rounded-full border border-[#2563EB]/30"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('equity')}
                    className="text-xs text-[#64748B] hover:text-[#0F172A] flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['equity'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['equity'] && (
                <div className="p-3.5 rounded-xl epi-callout space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-[#0F172A]">Decision Guide for Equitable Protection:</p>
                  <p>
                    &bull; <strong>Disparity Ratio &gt; 1.0x:</strong> Means this demographic group experienced higher infection or hospitalization rates than the community average.
                  </p>
                  <p>
                    &bull; <strong>Income Disparity:</strong> Low-income residents typically face higher transmission due to in-person essential employment and higher household density.
                  </p>
                </div>
              )}
            </div>

            {/* Disparity Summary Callouts */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
              <div className="p-4 rounded-xl bg-[#F1F5F9] border border-[#E2E8F0] text-[#C24150] space-y-1">
                <span className="font-bold text-[11px] uppercase tracking-wider block text-[#C24150]">
                  Highest Disparity Burden
                </span>
                <p className="text-sm font-semibold">{equityData.highest_risk_group}</p>
              </div>

              <div className="p-4 rounded-xl bg-[#F1F5F9] border border-[#E2E8F0] text-[#1E7A60] space-y-1">
                <span className="font-bold text-[11px] uppercase tracking-wider block text-[#1E7A60]">
                  Lowest Disparity Burden
                </span>
                <p className="text-sm font-semibold">{equityData.lowest_risk_group}</p>
              </div>
            </div>

            {/* Age Equity Table */}
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl shadow-xs overflow-hidden">
              <div className="px-6 py-3.5 bg-[#F1F5F9] border-b border-[#E2E8F0] flex justify-between items-center text-xs">
                <span className="font-bold text-[#0F172A] uppercase tracking-wider">
                  Outcomes Stratified by Age Bracket
                </span>
                <span className="font-mono text-[#64748B]">6 Demographic Cohorts</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] bg-white/95 text-[#64748B] uppercase font-semibold text-[10px]">
                      <th className="py-2.5 px-4">Age Bracket</th>
                      <th className="py-2.5 px-4">Population</th>
                      <th className="py-2.5 px-4">Attack Rate</th>
                      <th className="py-2.5 px-4">Hospitalized</th>
                      <th className="py-2.5 px-4">Hosp Rate</th>
                      <th className="py-2.5 px-4">Mortality</th>
                      <th className="py-2.5 px-4">Disparity Ratio</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5EDE6] font-sans">
                    {equityData.age_equity.map((item) => (
                      <tr key={item.category} className="hover:bg-[#F1F5F9] transition">
                        <td className="py-2.5 px-4 font-bold text-[#0F172A] font-mono">{item.category}</td>
                        <td className="py-2.5 px-4 text-[#0F172A] font-mono">{item.population.toLocaleString()}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-[#2563EB]">{(item.attack_rate * 100).toFixed(1)}%</td>
                        <td className="py-2.5 px-4 text-[#0F172A] font-mono">{item.hospitalized_count}</td>
                        <td className="py-2.5 px-4 text-[#0F172A] font-mono">{(item.hospitalization_rate * 100).toFixed(2)}%</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-rose-600">{item.mortality_count}</td>
                        <td className="py-2.5 px-4">
                          <span
                            className={`font-mono font-bold px-1.5 py-0.5 rounded text-[11px] ${
                              item.disparity_ratio > 1.1 ? 'bg-[#E6E4F0] text-[#C24150]' : 'bg-[#F1F5F9] text-[#0F172A]'
                            }`}
                          >
                            {item.disparity_ratio.toFixed(2)}x
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Income Equity Table */}
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl shadow-xs overflow-hidden">
              <div className="px-6 py-3.5 bg-[#F1F5F9] border-b border-[#E2E8F0] flex justify-between items-center text-xs">
                <span className="font-bold text-[#0F172A] uppercase tracking-wider">
                  Outcomes Stratified by Socioeconomic Bracket
                </span>
                <span className="font-mono text-[#64748B]">Income Disparities</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-[#E2E8F0] bg-white/95 text-[#64748B] uppercase font-semibold text-[10px]">
                      <th className="py-2.5 px-4">Socioeconomic Tier</th>
                      <th className="py-2.5 px-4">Population</th>
                      <th className="py-2.5 px-4">Attack Rate</th>
                      <th className="py-2.5 px-4">Hospitalization Rate</th>
                      <th className="py-2.5 px-4">Mortality Count</th>
                      <th className="py-2.5 px-4">Disparity Ratio</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5EDE6] font-sans">
                    {equityData.income_equity.map((item) => (
                      <tr key={item.category} className="hover:bg-[#F1F5F9] transition">
                        <td className="py-2.5 px-4 font-bold text-[#0F172A]">{item.category}</td>
                        <td className="py-2.5 px-4 text-[#0F172A] font-mono">{item.population.toLocaleString()}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-[#2563EB]">{(item.attack_rate * 100).toFixed(1)}%</td>
                        <td className="py-2.5 px-4 text-[#0F172A] font-mono">{(item.hospitalization_rate * 100).toFixed(2)}%</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-rose-600">{item.mortality_count}</td>
                        <td className="py-2.5 px-4">
                          <span
                            className={`font-mono font-bold px-1.5 py-0.5 rounded text-[11px] ${
                              item.disparity_ratio > 1.1 ? 'bg-[#E6E4F0] text-[#C24150]' : 'bg-[#F1F5F9] text-[#0F172A]'
                            }`}
                          >
                            {item.disparity_ratio.toFixed(2)}x
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        )}

        {/* =========================================================================
            TAB 5: WHY: BEHAVIOR & RUMORS
           ========================================================================= */}
        {activeTab === 'why' && whyData && (
          <div className="space-y-6">
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-[#0F172A] flex items-center gap-2">
                    <Brain className="w-5 h-5 text-[#0F5C4D]" />
                    Why: Decision Analytics, Rumor Dynamics & Fatigue
                  </h2>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    How masking, isolation, trust, and viral misinformation evolved, accompanied by real resident narrative stories.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/why`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-[#265A49] hover:text-[#0F172A] bg-[#2563EB]/15 px-3 py-1 rounded-full border border-[#2563EB]/30"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('why')}
                    className="text-xs text-[#64748B] hover:text-[#0F172A] flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['why'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['why'] && (
                <div className="p-3.5 rounded-xl epi-callout space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-[#0F172A]">Decision Guide for Public Health Communication:</p>
                  <p>
                    &bull; <strong>Fatigue Decay:</strong> Quantifies how compliance drops over prolonged lockdowns, highlighting when communication refreshes are needed.
                  </p>
                  <p>
                    &bull; <strong>Rumor Belief:</strong> Tracks the percentage of residents who adopted specific unverified claims, informing targeted debunking campaigns.
                  </p>
                  <p>
                    &bull; <strong>Real Resident Stories:</strong> Curated directly from agent episodic memories and calibrated decision models on disk. Click to inspect their full dossier.
                  </p>
                </div>
              )}
            </div>

            {/* Behavioral Evolution Charts */}
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
              <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A] block">
                Temporal Evolution of Compliance
              </span>
              <div className="h-64">
                <ReactECharts
                  key={`health-${activeRunId}`}
                  notMerge={true}
                  option={{
                    tooltip: { trigger: 'axis' },
                    legend: { data: ['Mean Compliance'] },
                    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
                    xAxis: { type: 'category', data: (whyData.behavior_trajectories?.days || []).map((d: number) => `Day ${d}`) },
                    yAxis: { type: 'value', min: 0, max: 1, name: 'Adherence Rate' },
                    series: [
                      {
                        name: 'Mean Compliance',
                        type: 'line',
                        data: whyData.behavior_trajectories?.mean_compliance || [],
                        itemStyle: { color: '#3b82f6' },
                        smooth: false,
                      },
                    ],
                  }}
                  style={{ height: '100%', width: '100%' }}
                />
              </div>
            </div>

            {/* Fatigue & Rumor Belief Cards + Chart */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
              <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3 text-xs">
                <span className="font-bold uppercase tracking-wider text-[#0F172A] block">Compliance Fatigue</span>
                <div className="grid grid-cols-2 gap-3">
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Fatigue Decay</span>
                    <span className="font-mono font-bold text-[#0F172A] text-sm">
                      {whyData.fatigue_metric?.fatigue_decay_pct !== undefined ? `${whyData.fatigue_metric.fatigue_decay_pct}%` : '—'}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                    <span className="text-[10px] text-[#64748B] block">Onset Day (≥5% drop)</span>
                    <span className="font-mono font-bold text-[#0F172A] text-sm">
                      {whyData.fatigue_metric?.fatigue_onset_day != null ? `Day ${whyData.fatigue_metric.fatigue_onset_day}` : 'None'}
                    </span>
                  </div>
                </div>
                <div className="p-2.5 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
                  <span className="text-[10px] text-[#64748B] block">Peak Rumor Belief</span>
                  <span className="font-mono font-bold text-[#9E6A12] text-sm">
                    {((whyData.rumor_trajectories?.peak_rumor_belief || 0) * 100).toFixed(1)}%
                  </span>
                  <span className="text-[11px] text-[#64748B] block mt-0.5">
                    Top topic: {whyData.rumor_trajectories?.most_believed_rumor || 'None recorded'}
                  </span>
                </div>
              </div>

              <div className="lg:col-span-2 bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
                <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A] block">
                  Rumor Belief Trajectories
                </span>
                {Object.keys(whyData.rumor_trajectories?.rumors || {}).length === 0 ? (
                  <p className="text-xs text-[#64748B] py-8 text-center">No rumor belief trajectories recorded for this run.</p>
                ) : (
                  <div className="h-52">
                    <ReactECharts
                      option={{
                        tooltip: { trigger: 'axis' },
                        legend: { data: Object.keys(whyData.rumor_trajectories?.rumors || {}) },
                        grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
                        xAxis: { type: 'category', data: (whyData.behavior_trajectories?.days || []).map((d: number) => `Day ${d}`) },
                        yAxis: { type: 'value', min: 0, max: 1, name: 'Mean Belief' },
                        series: Object.entries(whyData.rumor_trajectories?.rumors || {}).map(([name, vals]) => ({
                          name,
                          type: 'line',
                          data: vals,
                          smooth: false,
                        })),
                      }}
                      style={{ height: '100%', width: '100%' }}
                    />
                  </div>
                )}
              </div>
            </div>

            {/* Real Resident Stories Showcase */}
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-4">
              <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A] block">
                Representative Resident Decisions Drawn from Real Dossiers
              </span>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                {whyData.showcase_residents.map((res) => (
                  <div key={res.agent_id} className="p-4 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-3 flex flex-col justify-between">
                    <div className="space-y-1.5">
                      <div className="flex justify-between items-center">
                        <span className="font-mono font-bold text-[#0F172A]">Agent #{res.agent_id}</span>
                        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-[#2563EB]/20 text-[#265A49]">
                          State: {res.current_state}
                        </span>
                      </div>
                      <span className="text-[11px] text-[#64748B] font-medium block">
                        {res.age}y {res.sex} &bull; {res.role} in {res.area_id}
                      </span>
                      <p className="text-[#0F172A] italic text-[11px] bg-white/95 p-2.5 rounded-lg border border-[#E2E8F0]">
                        &ldquo;{res.key_decision}&rdquo;
                      </p>
                      <p className="text-[#64748B] text-[11px] leading-relaxed">{res.story_summary}</p>
                    </div>

                    <button
                      onClick={() => setInspectAgentId(res.agent_id)}
                      className="inline-flex items-center justify-center gap-1.5 w-full py-1.5 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-[#0F172A] font-semibold text-xs shadow-2xs transition cursor-pointer"
                    >
                      <span>Inspect Resident Dossier</span>
                      <ExternalLink className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* =========================================================================
            TAB 6: HOW SURE (UNCERTAINTY & TRUST)
           ========================================================================= */}
        {activeTab === 'how-sure' && howSureData && (
          <div className="space-y-6">
            <div className="bg-white/95 border border-[#E2E8F0] rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-[#0F172A] flex items-center gap-2">
                    <ShieldCheck className="w-5 h-5 text-emerald-600" />
                    How Sure: Uncertainty Drivers, Trust Tier & Decision Mix
                  </h2>
                  <p className="text-xs text-[#64748B] mt-0.5">
                    Variance sources, calibration trust provenance, model assumptions, and decision policy composition.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/how-sure`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-[#265A49] hover:text-[#0F172A] bg-[#2563EB]/15 px-3 py-1 rounded-full border border-[#2563EB]/30"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('how-sure')}
                    className="text-xs text-[#64748B] hover:text-[#0F172A] flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['how-sure'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['how-sure'] && (
                <div className="p-3.5 rounded-xl epi-callout space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-[#0F172A]">Decision Guide for Scientific Trust & Bounds:</p>
                  <p>
                    &bull; <strong>Trust Tier:</strong> Demonstrates whether the simulation was fitted against empirical historical ground truth or is an uncalibrated scenario.
                  </p>
                  <p>
                    &bull; <strong>Uncertainty Drivers:</strong> Parameters that induce the widest confidence intervals between stochastic replicates.
                  </p>
                </div>
              )}
            </div>

            {/* Trust Tier & Provenance Banner */}
            {howSureData.validation_status === 'UNVALIDATED' ? (
              <div className="p-5 rounded-xl bg-[#F1F5F9] border border-[#E2E8F0] space-y-3 text-xs">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-rose-600 flex items-center justify-center text-white shrink-0">
                      <ShieldAlert className="w-5 h-5" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-[#C24150] text-sm">{howSureData.trust_tier}</span>
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#E6E4F0] text-[#C24150] font-bold">
                          Status: UNVALIDATED
                        </span>
                      </div>
                      <p className="text-[#C24150] text-[11px] mt-0.5">
                        Model parameters were fitted in-sample on Wave 1. Empirical held-out validation on Wave 3 failed; Wave 2 is compromised.
                      </p>
                    </div>
                  </div>

                  <a
                    href={howSureData.validation_card_url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-700 hover:bg-rose-800 text-[#0F172A] font-semibold text-xs shadow-2xs transition"
                  >
                    <span>Inspect Validation Card</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </div>

                {howSureData.failed_targets && howSureData.failed_targets.length > 0 && (
                  <div className="bg-white/95 rounded-lg p-3 border border-[#E2E8F0] space-y-1 text-[#0F172A]">
                    <div className="font-bold text-[#C24150] text-[11px]">Failed Target Evaluations:</div>
                    <ul className="list-disc list-inside space-y-0.5 text-[11px]">
                      {howSureData.failed_targets.map((ft, fIdx) => (
                        <li key={fIdx}>
                          <strong>{ft.target}</strong> [{ft.status}]: {ft.reason}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="bg-[#F1F5F9] rounded-lg p-3 border border-[#E2E8F0] text-[#9E6A12] text-[11px] space-y-1">
                  <div className="font-bold text-[#0F172A] flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                    Fresh Held-Out Dataset Required (Do NOT re-tune on Wave 3)
                  </div>
                  <p>
                    To establish genuine validation, provide an external surveillance dataset outside this repository (e.g. <strong>Greater Manchester Wave 1</strong> or <strong>Birmingham & West Midlands Wave 1</strong>) evaluated via HeldOutEvaluationGate.
                  </p>
                </div>
              </div>
            ) : (
              <div className="p-4 rounded-xl bg-[#F1F5F9] border border-[#E2E8F0] flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-lg bg-emerald-600 flex items-center justify-center text-white shrink-0">
                    <ShieldCheck className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-[#0F172A] text-sm">{howSureData.trust_tier}</span>
                      <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#E6E4F0] text-[#1E7A60] font-bold">
                        Status: {howSureData.validation_status}
                      </span>
                    </div>
                    <p className="text-[#1E7A60] text-[11px] mt-0.5">
                      Pre-registered validation targets and parameter provenance recorded in the validation ledger.
                    </p>
                  </div>
                </div>

                <a
                  href={howSureData.validation_card_url}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-[#0F172A] font-semibold text-xs shadow-2xs transition"
                >
                  <span>View Validation Card</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            )}

            {/* Uncertainty Drivers & Decision Source Breakdown */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Uncertainty Drivers */}
              <div className="bg-white/95 p-5 rounded-2xl border border-[#E2E8F0] shadow-xs space-y-4">
                <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A] block">
                  Primary Drivers of Stochastic Variance
                </span>
                <div className="space-y-3 text-xs">
                  {howSureData.uncertainty_drivers.map((drv, idx) => (
                    <div key={idx} className="p-3 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0] space-y-1">
                      <div className="flex justify-between items-center">
                        <span className="font-bold text-[#0F172A]">{drv.name}</span>
                        <span
                          className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                            drv.importance === 'High' ? 'bg-[#E6E4F0] text-[#C24150]' : 'bg-[#2563EB]/20 text-[#265A49]'
                          }`}
                        >
                          {drv.importance} Impact
                        </span>
                      </div>
                      <span className="text-[10px] font-mono text-[#64748B] block">{drv.parameter}</span>
                      <p className="text-[#64748B] text-[11px] leading-relaxed">{drv.explanation}</p>
                    </div>
                  ))}
                </div>
              </div>

              {/* Decision Mix & Assumptions */}
              <div className="bg-white/95 p-5 rounded-2xl border border-[#E2E8F0] shadow-xs space-y-4">
                <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A] block">
                  Decision Source Mix (% of Actions)
                </span>
                <div className="space-y-2 text-xs">
                  {(() => {
                    const entries = Object.entries(howSureData.decision_source_breakdown || {});
                    const total = entries.reduce((acc, [, val]) => acc + Number(val || 0), 0);
                    const labels: Record<string, string> = {
                      rule_pct: 'Rule Policy',
                      rule_explicit: 'Rule Policy',
                      student_pct: 'Empirical Student (CoMix)',
                      decision_model_pct: 'LLM Decision Model',
                      cache_pct: 'LLM Cache',
                      degraded_pct: 'Degraded Fallback',
                    };
                    return entries.map(([k, v]) => {
                      const pct = total > 0 ? Math.round((Number(v || 0) / total) * 1000) / 10 : 0;
                      return (
                        <div key={k} className="space-y-1">
                          <div className="flex justify-between font-mono text-[#0F172A] text-[11px]">
                            <span>{labels[k] || k.replace('_pct', '').replace(/_/g, ' ')}</span>
                            <span className="font-bold">{pct}%</span>
                          </div>
                          <div className="h-1.5 w-full bg-[#F1F5F9] rounded-full overflow-hidden">
                            <div className="h-full bg-blue-600 rounded-full" style={{ width: `${pct}%` }} />
                          </div>
                        </div>
                      );
                    });
                  })()}
                </div>

                <div className="pt-3 border-t border-[#E2E8F0] space-y-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A] block">
                    Scenario Boundary Assumptions
                  </span>
                  <ul className="list-disc pl-4 space-y-1 text-[#64748B] text-xs">
                    {howSureData.assumptions.map((ass, idx) => (
                      <li key={idx}>{ass}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* =========================================================================
            TAB 7: POLICY ADVISOR
           ========================================================================= */}
        {activeTab === 'advisor' && activeRunId && (
          <PolicyAdvisorPanel
            activeRunId={activeRunId}
            runLabel={activeJob?.request?.scenario_id}
          />
        )}
        </div>
      </div>
      </div>

      {/* Resident Dossier Inspection Modal */}
      {inspectAgentId !== null && activeRunId && (
        <AgentDossierModal
          jobId={activeRunId}
          agentId={inspectAgentId}
          onClose={() => setInspectAgentId(null)}
          onSelectAgent={(newId) => setInspectAgentId(newId)}
        />
      )}
    </div>
  );
};
