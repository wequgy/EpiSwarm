import React, { useState, useEffect } from 'react';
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

const TAB_MAPPING: Record<string, string> = {
  trajectories: 'health-system',
  spatial: 'where-when',
  capacity: 'health-system',
  behavior: 'why',
  behaviors: 'why',
  equity: 'equity',
  compare: 'measures',
  pareto: 'measures',
  advisor: 'how-sure',
  calibration: 'how-sure',
};

export const Insights: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const rawTab = searchParams.get('tab') || 'where-when';
  const effectiveTab = TAB_MAPPING[rawTab] || rawTab;
  const [activeTab, setActiveTab] = useState<string>(effectiveTab);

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

  const defaultRunId = searchParams.get('jobId') || completedRuns[0]?.job_id || '';
  const [selectedRunId, setSelectedRunId] = useState<string>(defaultRunId);
  const activeRunId = selectedRunId || defaultRunId;

  useEffect(() => {
    if (!selectedRunId && completedRuns.length > 0) {
      setSelectedRunId(completedRuns[0].job_id);
    }
  }, [completedRuns, selectedRunId]);

  const activeJob = completedRuns.find((j) => j.job_id === activeRunId) || completedRuns[0];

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
  ];

  return (
    <div className="min-h-screen bg-slate-50/60 pb-20">
      {/* Top Header & Run Selector */}
      <div className="bg-white border-b border-slate-200/80 sticky top-16 z-30 px-6 py-4">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-bold text-slate-900 tracking-tight">
                Decision-Support Insights & Policy Ledger
              </h1>
              <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
                Official Audit Suite
              </span>
            </div>
            <p className="text-xs text-slate-500">
              Clear, policy-grounded answers to the 6 core operational questions during epidemic response.
            </p>
          </div>

          <div className="flex items-center gap-3">
            {/* Run Selector */}
            <div className="flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs">
              <span className="text-slate-500 font-medium">Run:</span>
              <select
                value={activeRunId}
                onChange={(e) => setSelectedRunId(e.target.value)}
                className="bg-transparent font-mono font-bold text-slate-800 outline-none cursor-pointer"
              >
                {completedRuns.map((j) => (
                  <option key={j.job_id} value={j.job_id}>
                    {j.job_id} ({j.request?.scenario_id || 'baseline'} &bull; {(j.request?.scale_agents || 50000).toLocaleString()} agents &bull; {j.total_days}d)
                  </option>
                ))}
              </select>
            </div>

            {/* Single Run / Replicate Badge */}
            {isSingleRun ? (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-amber-50 text-amber-800 border border-amber-300">
                <span className="w-2 h-2 rounded-full bg-amber-500" />
                Single Run &mdash; Replicates needed for confidence intervals
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold bg-blue-50 text-blue-700 border border-blue-200">
                <span className="w-2 h-2 rounded-full bg-blue-600" />
                {activeJob?.request?.n_replicates} Replicates &bull; 95% Bootstrap Intervals
              </span>
            )}

            {/* Jump to Agents Button */}
            <button
              onClick={() => navigate(`/agents?jobId=${activeRunId}`)}
              className="flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-medium bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-200 transition cursor-pointer"
            >
              <Users className="w-3.5 h-3.5 text-slate-600" />
              <span>Census Explorer &rarr;</span>
            </button>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-6 py-6 space-y-6">
        {/* Navigation Tabs Bar */}
        <div className="flex border-b border-slate-200 bg-white rounded-2xl p-1.5 shadow-2xs gap-1 overflow-x-auto">
          {decisionTabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => {
                  setActiveTab(tab.id);
                  setSearchParams({ tab: tab.id, jobId: activeRunId });
                }}
                className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-medium transition cursor-pointer whitespace-nowrap ${
                  active
                    ? 'bg-blue-600 text-white shadow-xs font-semibold'
                    : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100'
                }`}
              >
                <Icon className={`w-4 h-4 ${active ? 'text-white' : 'text-slate-400'}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* =========================================================================
            TAB 1: WHERE AND WHEN
           ========================================================================= */}
        {activeTab === 'where-when' && whereWhenData && (
          <div className="space-y-6">
            {/* Guidance & Raw Link Card */}
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                    <MapPin className="w-5 h-5 text-blue-600" />
                    Where and When: Spatial Arrival Sequence & Clinical Strain
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Which sectors are hit first, in what sequence transmission propagates, and when local hospitals strain.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/where-when`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-blue-600 hover:text-blue-800 bg-blue-50 px-2.5 py-1 rounded-lg border border-blue-200"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('where-when')}
                    className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['where-when'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['where-when'] && (
                <div className="p-3.5 rounded-xl bg-blue-50/60 border border-blue-100 text-xs text-blue-900 space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-blue-950">Decision Guide for Incident Command:</p>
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

            {/* Quick Metrics Bar */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-xs text-slate-500 block">Outbreak Seed Origin</span>
                <span className="text-base font-bold text-slate-900 font-mono">
                  Sector {whereWhenData.first_hit_area}
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">Day {whereWhenData.first_hit_day} detection</span>
              </div>
              <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-xs text-slate-500 block">Monitored Sectors</span>
                <span className="text-base font-bold text-slate-900">
                  {whereWhenData.areas.length} Boroughs
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">Full spatial cartogram</span>
              </div>
              <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-xs text-slate-500 block">First Peak Transmission</span>
                <span className="text-base font-bold text-slate-900">
                  Day {whereWhenData.areas[0]?.peak_day || 0}
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">First wave climax</span>
              </div>
              <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-xs text-slate-500 block">Earliest Hospital Strain</span>
                <span className="text-base font-bold text-rose-600 font-mono">
                  Day {whereWhenData.areas[0]?.hospital_strain_day || 0}
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">Clinical surge onset</span>
              </div>
            </div>

            {/* Arrival Sequence & Timing Table */}
            <div className="bg-white border border-slate-200/80 rounded-2xl shadow-xs overflow-hidden">
              <div className="px-6 py-3.5 bg-slate-50/70 border-b border-slate-200/70 flex justify-between items-center text-xs">
                <span className="font-bold text-slate-700 uppercase tracking-wider">
                  Chronological Sector Arrival Sequence & Attack Rates
                </span>
                <span className="font-mono text-slate-500">Sorted by Arrival Day</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50/40 text-slate-500 uppercase font-semibold text-[10px]">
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
                  <tbody className="divide-y divide-slate-100 font-sans">
                    {whereWhenData.areas.map((a, idx) => (
                      <tr key={a.area_id} className="hover:bg-slate-50/80 transition">
                        <td className="py-2.5 px-4 font-mono font-bold text-slate-400">#{idx + 1}</td>
                        <td className="py-2.5 px-4 font-bold text-slate-900">
                          {a.name} <span className="text-slate-400 font-mono text-[10px]">({a.area_id})</span>
                        </td>
                        <td className="py-2.5 px-4 font-mono text-slate-700">{a.population.toLocaleString()}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-blue-600">Day {a.arrival_day}</td>
                        <td className="py-2.5 px-4 font-mono text-slate-700">Day {a.peak_day}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-rose-600">Day {a.hospital_strain_day}</td>
                        <td className="py-2.5 px-4">
                          <span className="font-mono font-bold text-slate-800">{(a.attack_rate * 100).toFixed(1)}%</span>
                        </td>
                        <td className="py-2.5 px-4">
                          <span
                            className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                              a.status === 'Hit First'
                                ? 'bg-rose-50 text-rose-700 border-rose-200'
                                : a.status === 'Secondary Wave'
                                ? 'bg-amber-50 text-amber-700 border-amber-200'
                                : 'bg-slate-50 text-slate-700 border-slate-200'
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
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                    <Hospital className="w-5 h-5 text-rose-600" />
                    Health System: Clinical Capacity Strain & Unmet Demand
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Bed saturation against baseline hospital ceilings, unserved patients, and duration of capacity breach.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/health-system`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-blue-600 hover:text-blue-800 bg-blue-50 px-2.5 py-1 rounded-lg border border-blue-200"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('health-system')}
                    className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['health-system'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['health-system'] && (
                <div className="p-3.5 rounded-xl bg-blue-50/60 border border-blue-100 text-xs text-blue-900 space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-blue-950">Decision Guide for Hospital Logistics:</p>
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

            {/* Acute & ICU Headroom Cards */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Acute Beds */}
              <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-4">
                <div className="flex justify-between items-center">
                  <div className="flex items-center gap-2">
                    <Hospital className="w-4 h-4 text-blue-600" />
                    <h3 className="font-bold text-slate-800 text-xs uppercase tracking-wider">Acute General Beds</h3>
                  </div>
                  <span
                    className={`text-xs font-bold px-2 py-0.5 rounded border ${
                      healthData.acute_general_beds.saturation_pct > 100
                        ? 'bg-rose-50 text-rose-700 border-rose-200'
                        : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    }`}
                  >
                    {healthData.acute_general_beds.saturation_pct}% Saturation
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-100">
                    <span className="text-[10px] text-slate-400 block">Bed Capacity</span>
                    <span className="font-bold font-mono text-slate-800 text-sm">{healthData.acute_general_beds.capacity.toFixed(0)}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-100">
                    <span className="text-[10px] text-slate-400 block">Peak Demand</span>
                    <span className="font-bold font-mono text-slate-800 text-sm">{healthData.acute_general_beds.peak_demand.toFixed(0)}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-100">
                    <span className="text-[10px] text-slate-400 block">Days Over Capacity</span>
                    <span className="font-bold font-mono text-rose-600 text-sm">{healthData.acute_general_beds.days_over_capacity}d</span>
                  </div>
                </div>
              </div>

              {/* ICU Beds */}
              <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-4">
                <div className="flex justify-between items-center">
                  <div className="flex items-center gap-2">
                    <Activity className="w-4 h-4 text-purple-600" />
                    <h3 className="font-bold text-slate-800 text-xs uppercase tracking-wider">ICU / Ventilated Beds</h3>
                  </div>
                  <span
                    className={`text-xs font-bold px-2 py-0.5 rounded border ${
                      healthData.icu_ventilated_beds.saturation_pct > 100
                        ? 'bg-rose-50 text-rose-700 border-rose-200'
                        : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                    }`}
                  >
                    {healthData.icu_ventilated_beds.saturation_pct}% Saturation
                  </span>
                </div>

                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-100">
                    <span className="text-[10px] text-slate-400 block">ICU Capacity</span>
                    <span className="font-bold font-mono text-slate-800 text-sm">{healthData.icu_ventilated_beds.capacity.toFixed(0)}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-100">
                    <span className="text-[10px] text-slate-400 block">Peak Demand</span>
                    <span className="font-bold font-mono text-slate-800 text-sm">{healthData.icu_ventilated_beds.peak_demand.toFixed(0)}</span>
                  </div>
                  <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-100">
                    <span className="text-[10px] text-slate-400 block">Days Over Capacity</span>
                    <span className="font-bold font-mono text-rose-600 text-sm">{healthData.icu_ventilated_beds.days_over_capacity}d</span>
                  </div>
                </div>
              </div>
            </div>

            {/* Trajectory Chart */}
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700 block">
                Daily Bed Demand Against Hospital Ceiling
              </span>
              <div className="h-64">
                <ReactECharts
                  option={{
                    tooltip: { trigger: 'axis' },
                    legend: { data: ['Acute Bed Demand', 'Acute Capacity Limit', 'ICU Demand', 'ICU Capacity Limit'] },
                    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
                    xAxis: { type: 'category', data: healthData.daily_trajectory.days.map((d: number) => `Day ${d}`) },
                    yAxis: { type: 'value', name: 'Beds' },
                    series: [
                      {
                        name: 'Acute Bed Demand',
                        type: 'line',
                        data: healthData.daily_trajectory.acute_demand,
                        itemStyle: { color: '#3b82f6' },
                        smooth: true,
                      },
                      {
                        name: 'Acute Capacity Limit',
                        type: 'line',
                        data: healthData.daily_trajectory.days.map(() => healthData.acute_general_beds.capacity),
                        itemStyle: { color: '#ef4444' },
                        lineStyle: { type: 'dashed' },
                      },
                      {
                        name: 'ICU Demand',
                        type: 'line',
                        data: healthData.daily_trajectory.icu_demand,
                        itemStyle: { color: '#8b5cf6' },
                        smooth: true,
                      },
                      {
                        name: 'ICU Capacity Limit',
                        type: 'line',
                        data: healthData.daily_trajectory.days.map(() => healthData.icu_ventilated_beds.capacity),
                        itemStyle: { color: '#dc2626' },
                        lineStyle: { type: 'dotted' },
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
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                    <GitCompare className="w-5 h-5 text-indigo-600" />
                    What the Measures Do: Paired Counterfactual Deltas
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Quantified clinical and epidemiological benefits of active interventions relative to the baseline scenario.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/measures`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-blue-600 hover:text-blue-800 bg-blue-50 px-2.5 py-1 rounded-lg border border-blue-200"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('measures')}
                    className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['measures'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['measures'] && (
                <div className="p-3.5 rounded-xl bg-blue-50/60 border border-blue-100 text-xs text-blue-900 space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-blue-950">Decision Guide for Policy Evaluation:</p>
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
              <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-[10px] text-slate-400 uppercase font-semibold block">Lives Preserved</span>
                <span className="text-xl font-bold font-mono text-emerald-600">
                  +{measuresData.deltas.lives_saved.toFixed(0)}
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">Fewer fatalities</span>
              </div>
              <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-[10px] text-slate-400 uppercase font-semibold block">Infections Averted</span>
                <span className="text-xl font-bold font-mono text-blue-600">
                  +{measuresData.deltas.infections_averted.toLocaleString()}
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">Transmission cuts</span>
              </div>
              <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-[10px] text-slate-400 uppercase font-semibold block">Attack Rate Cut</span>
                <span className="text-xl font-bold font-mono text-indigo-600">
                  -{measuresData.deltas.attack_rate_reduction_pct.toFixed(1)}%
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">Overall prevalence</span>
              </div>
              <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-[10px] text-slate-400 uppercase font-semibold block">Acute Beds Saved</span>
                <span className="text-xl font-bold font-mono text-purple-600">
                  +{measuresData.deltas.peak_hospital_beds_saved.toFixed(0)}
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">At peak surge</span>
              </div>
              <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-[10px] text-slate-400 uppercase font-semibold block">ICU Beds Saved</span>
                <span className="text-xl font-bold font-mono text-purple-600">
                  +{measuresData.deltas.peak_icu_beds_saved.toFixed(0)}
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">At peak surge</span>
              </div>
              <div className="bg-white p-3.5 rounded-xl border border-slate-200 shadow-2xs">
                <span className="text-[10px] text-slate-400 uppercase font-semibold block">Overflow Days Saved</span>
                <span className="text-xl font-bold font-mono text-amber-600">
                  +{measuresData.deltas.days_in_overflow_averted}d
                </span>
                <span className="text-[10px] text-slate-400 block mt-0.5">Crisis days spared</span>
              </div>
            </div>

            {/* Marginal Resource Value Cards */}
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-4">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700 block">
                Marginal Resource Tradeoff Analysis
              </span>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                {measuresData.marginal_resource_value.map((m, idx) => (
                  <div key={idx} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-2">
                    <div className="flex justify-between items-center">
                      <span className="font-bold text-slate-800">{m.resource}</span>
                      <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-blue-100 text-blue-800 font-bold">
                        {m.unit}
                      </span>
                    </div>
                    <p className="text-slate-600 text-xs leading-relaxed">{m.impact}</p>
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
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                    <Scale className="w-5 h-5 text-purple-600" />
                    Who Is Hit Hardest: Demographic & Socioeconomic Equity
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Disparity analysis evaluating disproportionate disease and mortality burdens across age brackets, income bands, and geography.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/equity`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-blue-600 hover:text-blue-800 bg-blue-50 px-2.5 py-1 rounded-lg border border-blue-200"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('equity')}
                    className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['equity'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['equity'] && (
                <div className="p-3.5 rounded-xl bg-blue-50/60 border border-blue-100 text-xs text-blue-900 space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-blue-950">Decision Guide for Equitable Protection:</p>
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
              <div className="p-4 rounded-xl bg-rose-50/80 border border-rose-200 text-rose-900 space-y-1">
                <span className="font-bold text-[11px] uppercase tracking-wider block text-rose-800">
                  Highest Disparity Burden
                </span>
                <p className="text-sm font-semibold">{equityData.highest_risk_group}</p>
                <p className="text-[11px] text-rose-700">Highest severe hospitalization and mortality odds.</p>
              </div>

              <div className="p-4 rounded-xl bg-emerald-50/80 border border-emerald-200 text-emerald-900 space-y-1">
                <span className="font-bold text-[11px] uppercase tracking-wider block text-emerald-800">
                  Lowest Disparity Burden
                </span>
                <p className="text-sm font-semibold">{equityData.lowest_risk_group}</p>
                <p className="text-[11px] text-emerald-700">Higher work-from-home feasibility and milder pediatric presentation.</p>
              </div>
            </div>

            {/* Age Equity Table */}
            <div className="bg-white border border-slate-200/80 rounded-2xl shadow-xs overflow-hidden">
              <div className="px-6 py-3.5 bg-slate-50/70 border-b border-slate-200/70 flex justify-between items-center text-xs">
                <span className="font-bold text-slate-700 uppercase tracking-wider">
                  Outcomes Stratified by Age Bracket
                </span>
                <span className="font-mono text-slate-500">6 Demographic Cohorts</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50/40 text-slate-500 uppercase font-semibold text-[10px]">
                      <th className="py-2.5 px-4">Age Bracket</th>
                      <th className="py-2.5 px-4">Population</th>
                      <th className="py-2.5 px-4">Attack Rate</th>
                      <th className="py-2.5 px-4">Hospitalized</th>
                      <th className="py-2.5 px-4">Hosp Rate</th>
                      <th className="py-2.5 px-4">Mortality</th>
                      <th className="py-2.5 px-4">Disparity Ratio</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-sans">
                    {equityData.age_equity.map((item) => (
                      <tr key={item.category} className="hover:bg-slate-50/80 transition">
                        <td className="py-2.5 px-4 font-bold text-slate-900 font-mono">{item.category}</td>
                        <td className="py-2.5 px-4 text-slate-700 font-mono">{item.population.toLocaleString()}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-blue-600">{(item.attack_rate * 100).toFixed(1)}%</td>
                        <td className="py-2.5 px-4 text-slate-700 font-mono">{item.hospitalized_count}</td>
                        <td className="py-2.5 px-4 text-slate-700 font-mono">{(item.hospitalization_rate * 100).toFixed(2)}%</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-rose-600">{item.mortality_count}</td>
                        <td className="py-2.5 px-4">
                          <span
                            className={`font-mono font-bold px-1.5 py-0.5 rounded text-[11px] ${
                              item.disparity_ratio > 1.1 ? 'bg-rose-100 text-rose-800' : 'bg-slate-100 text-slate-700'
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
            <div className="bg-white border border-slate-200/80 rounded-2xl shadow-xs overflow-hidden">
              <div className="px-6 py-3.5 bg-slate-50/70 border-b border-slate-200/70 flex justify-between items-center text-xs">
                <span className="font-bold text-slate-700 uppercase tracking-wider">
                  Outcomes Stratified by Socioeconomic Bracket
                </span>
                <span className="font-mono text-slate-500">Income Disparities</span>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="border-b border-slate-200 bg-slate-50/40 text-slate-500 uppercase font-semibold text-[10px]">
                      <th className="py-2.5 px-4">Socioeconomic Tier</th>
                      <th className="py-2.5 px-4">Population</th>
                      <th className="py-2.5 px-4">Attack Rate</th>
                      <th className="py-2.5 px-4">Hospitalization Rate</th>
                      <th className="py-2.5 px-4">Mortality Count</th>
                      <th className="py-2.5 px-4">Disparity Ratio</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-sans">
                    {equityData.income_equity.map((item) => (
                      <tr key={item.category} className="hover:bg-slate-50/80 transition">
                        <td className="py-2.5 px-4 font-bold text-slate-900">{item.category}</td>
                        <td className="py-2.5 px-4 text-slate-700 font-mono">{item.population.toLocaleString()}</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-blue-600">{(item.attack_rate * 100).toFixed(1)}%</td>
                        <td className="py-2.5 px-4 text-slate-700 font-mono">{(item.hospitalization_rate * 100).toFixed(2)}%</td>
                        <td className="py-2.5 px-4 font-mono font-bold text-rose-600">{item.mortality_count}</td>
                        <td className="py-2.5 px-4">
                          <span
                            className={`font-mono font-bold px-1.5 py-0.5 rounded text-[11px] ${
                              item.disparity_ratio > 1.1 ? 'bg-rose-100 text-rose-800' : 'bg-slate-100 text-slate-700'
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
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                    <Brain className="w-5 h-5 text-indigo-600" />
                    Why: Decision Analytics, Rumor Dynamics & Fatigue
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    How masking, isolation, trust, and viral misinformation evolved, accompanied by real resident narrative stories.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/why`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-blue-600 hover:text-blue-800 bg-blue-50 px-2.5 py-1 rounded-lg border border-blue-200"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('why')}
                    className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['why'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['why'] && (
                <div className="p-3.5 rounded-xl bg-blue-50/60 border border-blue-100 text-xs text-blue-900 space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-blue-950">Decision Guide for Public Health Communication:</p>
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
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700 block">
                Temporal Evolution of Protective Behaviors & Authority Trust
              </span>
              <div className="h-64">
                <ReactECharts
                  option={{
                    tooltip: { trigger: 'axis' },
                    legend: { data: ['Mask Adherence', 'Home Isolation', 'Work Avoidance', 'Authority Trust'] },
                    grid: { left: '3%', right: '4%', bottom: '3%', containLabel: true },
                    xAxis: { type: 'category', data: whyData.behavior_trajectories.days.map((d: number) => `Day ${d}`) },
                    yAxis: { type: 'value', min: 0, max: 1, name: 'Adherence Rate' },
                    series: [
                      {
                        name: 'Mask Adherence',
                        type: 'line',
                        data: whyData.behavior_trajectories.masking_rate,
                        itemStyle: { color: '#3b82f6' },
                        smooth: true,
                      },
                      {
                        name: 'Home Isolation',
                        type: 'line',
                        data: whyData.behavior_trajectories.isolation_rate,
                        itemStyle: { color: '#f59e0b' },
                        smooth: true,
                      },
                      {
                        name: 'Work Avoidance',
                        type: 'line',
                        data: whyData.behavior_trajectories.work_avoidance_rate,
                        itemStyle: { color: '#8b5cf6' },
                        smooth: true,
                      },
                      {
                        name: 'Authority Trust',
                        type: 'line',
                        data: whyData.behavior_trajectories.mean_trust,
                        itemStyle: { color: '#10b981' },
                        smooth: true,
                      },
                    ],
                  }}
                  style={{ height: '100%', width: '100%' }}
                />
              </div>
            </div>

            {/* Real Resident Stories Showcase */}
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-4">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700 block">
                Representative Resident Decisions Drawn from Real Dossiers
              </span>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                {whyData.showcase_residents.map((res) => (
                  <div key={res.agent_id} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3 flex flex-col justify-between">
                    <div className="space-y-1.5">
                      <div className="flex justify-between items-center">
                        <span className="font-mono font-bold text-slate-900">Agent #{res.agent_id}</span>
                        <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-blue-100 text-blue-800">
                          State: {res.current_state}
                        </span>
                      </div>
                      <span className="text-[11px] text-slate-500 font-medium block">
                        {res.age}y {res.sex} &bull; {res.role} in {res.area_id}
                      </span>
                      <p className="text-slate-700 italic text-[11px] bg-white p-2.5 rounded-lg border border-slate-100">
                        &ldquo;{res.key_decision}&rdquo;
                      </p>
                      <p className="text-slate-600 text-[11px] leading-relaxed">{res.story_summary}</p>
                    </div>

                    <button
                      onClick={() => setInspectAgentId(res.agent_id)}
                      className="inline-flex items-center justify-center gap-1.5 w-full py-1.5 px-3 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-semibold text-xs shadow-2xs transition cursor-pointer"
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
            <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-3">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                    <ShieldCheck className="w-5 h-5 text-emerald-600" />
                    How Sure: Uncertainty Drivers, Trust Tier & Decision Mix
                  </h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Variance sources, calibration trust provenance, model assumptions, and decision policy composition.
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={`/api/v2/runs/${activeRunId}/insights/how-sure`}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 text-[11px] font-mono text-blue-600 hover:text-blue-800 bg-blue-50 px-2.5 py-1 rounded-lg border border-blue-200"
                  >
                    <span>Raw API Data</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                  <button
                    onClick={() => toggleGuide('how-sure')}
                    className="text-xs text-slate-500 hover:text-slate-800 flex items-center gap-1 cursor-pointer font-medium"
                  >
                    <Info className="w-3.5 h-3.5 text-blue-500" />
                    <span>How to read this</span>
                    {expandedGuides['how-sure'] ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>

              {expandedGuides['how-sure'] && (
                <div className="p-3.5 rounded-xl bg-blue-50/60 border border-blue-100 text-xs text-blue-900 space-y-1.5 leading-relaxed">
                  <p className="font-semibold text-blue-950">Decision Guide for Scientific Trust & Bounds:</p>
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
              <div className="p-5 rounded-xl bg-rose-50 border border-rose-200 space-y-3 text-xs">
                <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-rose-600 flex items-center justify-center text-white shrink-0">
                      <ShieldAlert className="w-5 h-5" />
                    </div>
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-bold text-rose-950 text-sm">{howSureData.trust_tier}</span>
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-rose-100 text-rose-800 font-bold">
                          Status: UNVALIDATED
                        </span>
                      </div>
                      <p className="text-rose-800 text-[11px] mt-0.5">
                        Model parameters were fitted in-sample on Wave 1. Empirical held-out validation on Wave 3 failed; Wave 2 is compromised.
                      </p>
                    </div>
                  </div>

                  <a
                    href={howSureData.validation_card_url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-700 hover:bg-rose-800 text-white font-semibold text-xs shadow-2xs transition"
                  >
                    <span>Inspect Validation Card</span>
                    <ExternalLink className="w-3 h-3" />
                  </a>
                </div>

                {howSureData.failed_targets && howSureData.failed_targets.length > 0 && (
                  <div className="bg-white/90 rounded-lg p-3 border border-rose-200 space-y-1 text-slate-800">
                    <div className="font-bold text-rose-950 text-[11px]">Failed Target Evaluations:</div>
                    <ul className="list-disc list-inside space-y-0.5 text-[11px]">
                      {howSureData.failed_targets.map((ft, fIdx) => (
                        <li key={fIdx}>
                          <strong>{ft.target}</strong> [{ft.status}]: {ft.reason}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="bg-amber-50 rounded-lg p-3 border border-amber-200 text-amber-900 text-[11px] space-y-1">
                  <div className="font-bold text-amber-950 flex items-center gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                    Fresh Held-Out Dataset Required (Do NOT re-tune on Wave 3)
                  </div>
                  <p>
                    To establish genuine validation, provide an external surveillance dataset outside this repository (e.g. <strong>Greater Manchester Wave 1</strong> or <strong>Birmingham & West Midlands Wave 1</strong>) evaluated via HeldOutEvaluationGate.
                  </p>
                </div>
              </div>
            ) : (
              <div className="p-4 rounded-xl bg-emerald-50/60 border border-emerald-200 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 text-xs">
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-lg bg-emerald-600 flex items-center justify-center text-white shrink-0">
                    <ShieldCheck className="w-5 h-5" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-emerald-950 text-sm">{howSureData.trust_tier}</span>
                      <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 font-bold">
                        Status: {howSureData.validation_status}
                      </span>
                    </div>
                    <p className="text-emerald-800 text-[11px] mt-0.5">
                      Pre-registered validation targets and parameter provenance recorded in the validation ledger.
                    </p>
                  </div>
                </div>

                <a
                  href={howSureData.validation_card_url}
                  target="_blank"
                  rel="noreferrer"
                  className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-white font-semibold text-xs shadow-2xs transition"
                >
                  <span>View Validation Card</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
              </div>
            )}

            {/* Uncertainty Drivers & Decision Source Breakdown */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Uncertainty Drivers */}
              <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-4">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-700 block">
                  Primary Drivers of Stochastic Variance
                </span>
                <div className="space-y-3 text-xs">
                  {howSureData.uncertainty_drivers.map((drv, idx) => (
                    <div key={idx} className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                      <div className="flex justify-between items-center">
                        <span className="font-bold text-slate-900">{drv.name}</span>
                        <span
                          className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                            drv.importance === 'High' ? 'bg-rose-100 text-rose-800' : 'bg-blue-100 text-blue-800'
                          }`}
                        >
                          {drv.importance} Impact
                        </span>
                      </div>
                      <span className="text-[10px] font-mono text-slate-500 block">{drv.parameter}</span>
                      <p className="text-slate-600 text-[11px] leading-relaxed">{drv.explanation}</p>
                    </div>
                  ))}
                </div>
              </div>

              {/* Decision Mix & Assumptions */}
              <div className="bg-white p-5 rounded-2xl border border-slate-200 shadow-xs space-y-4">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-700 block">
                  Decision Source Mix (% of Actions)
                </span>
                <div className="space-y-2 text-xs">
                  {Object.entries(howSureData.decision_source_breakdown).map(([k, v]) => (
                    <div key={k} className="space-y-1">
                      <div className="flex justify-between font-mono text-slate-700 text-[11px]">
                        <span className="capitalize">{k.replace('_pct', '')} Policy</span>
                        <span className="font-bold">{v}%</span>
                      </div>
                      <div className="h-1.5 w-full bg-slate-100 rounded-full overflow-hidden">
                        <div className="h-full bg-blue-600 rounded-full" style={{ width: `${v}%` }} />
                      </div>
                    </div>
                  ))}
                </div>

                <div className="pt-3 border-t border-slate-100 space-y-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-700 block">
                    Scenario Boundary Assumptions
                  </span>
                  <ul className="list-disc pl-4 space-y-1 text-slate-600 text-xs">
                    {howSureData.assumptions.map((ass, idx) => (
                      <li key={idx}>{ass}</li>
                    ))}
                  </ul>
                </div>
              </div>
            </div>
          </div>
        )}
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
