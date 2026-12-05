import React, { useState, useEffect } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import ReactECharts from 'echarts-for-react';
import { api } from '../api/client';
import { BASE_LEGEND, BASE_TOOLTIP, BASE_X_AXIS, BASE_Y_AXIS, CHART_PALETTE } from '../lib/chartTheme';
import {
  AgentFilterParams,
  AgentSummaryItem,
  JobRecord,
  PopulationSummaryResponse,
} from '../api/types';
import { AgentDossierModal } from '../components/AgentDossierModal';
import { AgentComparisonModal } from '../components/AgentComparisonModal';
import { DarkMetricPanel, FeaturedMetric } from '../components/DarkMetricPanel';
import { DarkSelect } from '../components/DarkSelect';
import {
  Users,
  Search,
  Filter,
  Download,
  GitCompare,
  ChevronLeft,
  ChevronRight,
  ArrowUpDown,
  Sparkles,
  BarChart2,
  ChevronDown,
  ChevronUp,
  User,
  Shield,
  Activity,
  RotateCcw,
} from 'lucide-react';

const STATE_BADGES: Record<string, { bg: string; text: string; border: string }> = {
  S: { bg: 'bg-[#EFEFF6]', text: 'text-[#4344B5]', border: 'border-[#DCD8E8]' },
  E: { bg: 'bg-[#EFEFF6]', text: 'text-[#9E6A12]', border: 'border-[#DCD8E8]' },
  I: { bg: 'bg-[#EFEFF6]', text: 'text-[#C24150]', border: 'border-[#DCD8E8]' },
  I_symp: { bg: 'bg-[#E6E4F0]', text: 'text-[#C24150]', border: 'border-[#DCD8E8]' },
  I_asymp: { bg: 'bg-orange-50', text: 'text-orange-700', border: 'border-orange-200' },
  H: { bg: 'bg-[#EFEFF6]', text: 'text-[#4344B5]', border: 'border-[#DCD8E8]' },
  ICU: { bg: 'bg-[#E6E4F0]', text: 'text-[#C24150]', border: 'border-red-400' },
  R: { bg: 'bg-[#EFEFF6]', text: 'text-[#1E7A60]', border: 'border-[#DCD8E8]' },
  D: { bg: 'bg-[#EFEFF6]', text: 'text-[#1F1E26]', border: 'border-[#DCD8E8]' },
};

export const AgentExplorer: React.FC = () => {
  const { runId: pathRunId } = useParams<{ runId?: string }>();
  const [searchParams, setSearchParams] = useSearchParams();

  // Active Job State
  const [selectedJobId, setSelectedJobId] = useState<string>(
    pathRunId || searchParams.get('jobId') || ''
  );

  // Filter & Pagination State
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(50);
  const [sortBy, setSortBy] = useState<string>('agent_id');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');

  const [areaId, setAreaId] = useState<string>('');
  const [ageMin, setAgeMin] = useState<string>('');
  const [ageMax, setAgeMax] = useState<string>('');
  const [role, setRole] = useState<string>('');
  const [routine, setRoutine] = useState<string>('');
  const [currentState, setCurrentState] = useState<string>('');
  const [everInfected, setEverInfected] = useState<string>('all');
  const [everIsolated, setEverIsolated] = useState<string>('all');
  const [believedRumor, setBelievedRumor] = useState<string>('all');

  // Comparison & Dossier Modals
  const [selectedAgentIds, setSelectedAgentIds] = useState<number[]>([]);
  const [inspectAgentId, setInspectAgentId] = useState<number | null>(
    searchParams.get('agentId') ? Number(searchParams.get('agentId')) : null
  );
  const [isCompareOpen, setIsCompareOpen] = useState<boolean>(false);
  const [showSummary, setShowSummary] = useState<boolean>(true);

  // Fetch Jobs List
  const { data: runsList } = useQuery<{ jobs: JobRecord[]; total: number }>({
    queryKey: ['runsList'],
    queryFn: () => api.listRuns(50),
    refetchInterval: 10000,
  });

  const jobs = runsList?.jobs || [];

  // Default to first job if none selected
  useEffect(() => {
    if (!selectedJobId && jobs.length > 0) {
      setSelectedJobId(jobs[0].job_id);
    }
  }, [jobs, selectedJobId]);

  // Construct Query Filters
  const filterParams: AgentFilterParams = {
    page,
    page_size: pageSize,
    sort_by: sortBy,
    sort_dir: sortDir,
    area_id: areaId || undefined,
    age_min: ageMin ? Number(ageMin) : undefined,
    age_max: ageMax ? Number(ageMax) : undefined,
    role: role || undefined,
    routine: routine || undefined,
    current_state: currentState || undefined,
    ever_infected: everInfected === 'yes' ? true : everInfected === 'no' ? false : undefined,
    ever_isolated: everIsolated === 'yes' ? true : everIsolated === 'no' ? false : undefined,
    believed_rumor: believedRumor === 'yes' ? true : believedRumor === 'no' ? false : undefined,
  };

  // Fetch Agents Data
  const { data: agentData, isLoading: isLoadingAgents, isFetching: isFetchingAgents } = useQuery({
    queryKey: ['agentsList', selectedJobId, filterParams],
    queryFn: () => api.getAgents(selectedJobId, filterParams),
    enabled: !!selectedJobId,
    placeholderData: (prev) => prev,
  });

  // Fetch Population Summary
  const { data: popSummary, isLoading: isLoadingSummary } = useQuery<PopulationSummaryResponse>({
    queryKey: ['popSummary', selectedJobId],
    queryFn: () => api.getPopulationSummary(selectedJobId),
    enabled: !!selectedJobId,
  });

  // Handle Sort Change
  const handleSort = (field: string) => {
    if (sortBy === field) {
      setSortDir(sortDir === 'asc' ? 'desc' : 'asc');
    } else {
      setSortBy(field);
      setSortDir('asc');
    }
    setPage(1);
  };

  // Handle Checkbox Selection for Compare
  const handleToggleSelect = (id: number) => {
    if (selectedAgentIds.includes(id)) {
      setSelectedAgentIds(selectedAgentIds.filter((x) => x !== id));
    } else {
      if (selectedAgentIds.length >= 2) {
        setSelectedAgentIds([selectedAgentIds[1], id]);
      } else {
        setSelectedAgentIds([...selectedAgentIds, id]);
      }
    }
  };

  // Reset Filters
  const handleResetFilters = () => {
    setAreaId('');
    setAgeMin('');
    setAgeMax('');
    setRole('');
    setRoutine('');
    setCurrentState('');
    setEverInfected('all');
    setEverIsolated('all');
    setBelievedRumor('all');
    setPage(1);
  };

  const exportUrl = selectedJobId ? api.getAgentExportUrl(selectedJobId, filterParams) : '#';

  return (
    <div className="min-h-screen bg-transparent pb-16">
      {/* Top Header Bar */}
      <div className="bg-white/95 border-b border-[#E2DFEC] px-6 py-5">
        <div className="max-w-[1440px] mx-auto flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-light text-[#0F0F0F] tracking-tight">
                Population &amp; <span className="font-semibold">Agent Explorer</span>
              </h1>
              <span className="text-[10px] font-mono uppercase font-semibold tracking-wider px-2.5 py-0.5 rounded-full bg-[#8A8BFE]/15 text-[#0F0F0F] border border-[#8A8BFE]/30">
                Census Audit
              </span>
            </div>
            <p className="text-xs text-[#5C596B] mt-0.5">
              Inspect synthetic residents, household co-residents, episodic memories, and decision logs.
            </p>
          </div>

          {/* Active Job Selector & Export CSV Button */}
          <div className="flex items-center gap-2.5 flex-wrap">
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-[#5C596B] uppercase tracking-wider font-medium">Run</span>
              <DarkSelect
                ariaLabel="Select Simulation Run"
                value={selectedJobId}
                onValueChange={(val) => {
                  setSelectedJobId(val);
                  setPage(1);
                  setSelectedAgentIds([]);
                }}
                className="max-w-[340px] h-8 rounded-full"
                options={jobs.map((j) => ({
                  value: j.job_id,
                  label: `${j.job_id} · ${j.request?.scenario_id || 'baseline'}`,
                  description: `${(j.request?.scale_agents || 50000).toLocaleString()} pop`,
                }))}
              />
            </div>

            {/* Compare Button */}
            <button
              onClick={() => setIsCompareOpen(true)}
              disabled={selectedAgentIds.length !== 2}
              className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold transition ${
                selectedAgentIds.length === 2
                  ? 'bg-[#BEF54D] hover:bg-[#AEEC35] text-[#0F0F0F] cursor-pointer'
                  : 'bg-[#EFEFF6] text-[#5C596B] cursor-not-allowed border border-[#E2DFEC]'
              }`}
            >
              <GitCompare className="w-4 h-4" />
              <span>Compare ({selectedAgentIds.length}/2)</span>
            </button>

            {/* Export CSV Button */}
            <a
              href={exportUrl}
              download
              className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-blue-600 hover:bg-blue-700 text-[#0F0F0F] shadow-xs transition cursor-pointer"
            >
              <Download className="w-4 h-4" />
              <span>Export CSV</span>
            </a>
          </div>
        </div>
      </div>

      <div className="max-w-[1440px] mx-auto px-6 py-6 space-y-6">
        {/* SECTION 1: DARK GRADIENT POPULATION HERO + DEMOGRAPHIC BREAKDOWN */}
        {popSummary && (
          <div className="space-y-5">
            {(() => {
              const compPct = popSummary.trait_distributions?.compliance
                ? (popSummary.trait_distributions.compliance.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                    popSummary.total_agents) *
                  100
                : 65.0;
              const trustPct = popSummary.trait_distributions?.trust
                ? (popSummary.trait_distributions.trust.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                    popSummary.total_agents) *
                  100
                : 70.0;
              const rumorPct = popSummary.trait_distributions?.rumor_susceptibility
                ? (popSummary.trait_distributions.rumor_susceptibility.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                    popSummary.total_agents) *
                  100
                : 20.0;
              return (
                <DarkMetricPanel
                  eyebrow="Synthetic Population Intelligence"
                  title={`${popSummary.total_agents.toLocaleString()} Synthetic Residents`}
                  subtitle="Age-sex stratification, household structure, and behavioral trait baselines."
                  badge={showSummary ? 'Demographics Expanded' : 'Demographics Collapsed'}
                  badgeTone="periwinkle"
                  rightSlot={
                    <button
                      onClick={() => setShowSummary(!showSummary)}
                      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EFEFF6] hover:bg-[#EFEFF6] text-xs text-[#0F0F0F] transition-colors"
                    >
                      {showSummary ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                      <span>{showSummary ? 'Hide Charts' : 'Show Charts'}</span>
                    </button>
                  }
                >
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-5">
                    <FeaturedMetric label="Mean Compliance" value={`${compPct.toFixed(1)}%`} tone="lime" sublabel="Guideline adherence" />
                    <FeaturedMetric label="Authority Trust" value={`${trustPct.toFixed(1)}%`} tone="periwinkle" sublabel="Institutional credibility" />
                    <FeaturedMetric label="Rumor Susceptibility" value={`${rumorPct.toFixed(1)}%`} tone="danger" sublabel="Misinformation adoption" />
                    <FeaturedMetric label="Age Cohorts" value={popSummary.age_pyramid.length} tone="white" sublabel="Stratified brackets" />
                  </div>
                </DarkMetricPanel>
              );
            })()}

            {showSummary && (
              <div className="surface-panel rounded-2xl p-6 grid grid-cols-1 lg:grid-cols-12 gap-6 items-stretch">
                {/* 1. ECharts Age & Sex Pyramid */}
                <div className="lg:col-span-5 bg-white/95 border border-[#E2DFEC] rounded-2xl p-4 flex flex-col justify-between">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#0F0F0F]">
                      Age &amp; Sex Structure
                    </span>
                    <span className="text-[10px] font-mono text-[#5C596B]">{popSummary.age_pyramid.length} cohorts</span>
                  </div>
                  <ReactECharts
                    style={{ height: '230px', width: '100%' }}
                    option={{
                      tooltip: { ...BASE_TOOLTIP, trigger: 'axis', axisPointer: { type: 'shadow' } },
                      legend: { ...BASE_LEGEND, top: 0, right: 0 },
                      grid: { left: 48, right: 16, top: 30, bottom: 22 },
                      xAxis: { ...BASE_X_AXIS, type: 'value' },
                      yAxis: {
                        ...BASE_Y_AXIS,
                        type: 'category',
                        data: popSummary.age_pyramid.map((b) => b.bracket),
                        splitLine: { show: false },
                      },
                      series: [
                        {
                          name: 'Male',
                          type: 'bar',
                          stack: 'pop',
                          data: popSummary.age_pyramid.map((b) => b.male_count),
                          itemStyle: { color: CHART_PALETTE.periwinkle, borderRadius: [0, 0, 0, 0] },
                        },
                        {
                          name: 'Female',
                          type: 'bar',
                          stack: 'pop',
                          data: popSummary.age_pyramid.map((b) => b.female_count),
                          itemStyle: { color: CHART_PALETTE.limeFill, borderRadius: [0, 4, 4, 0] },
                        },
                      ],
                    }}
                  />
                </div>

                {/* 2. Household Composition */}
                <div className="lg:col-span-4 space-y-4 flex flex-col justify-between">
                  <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#0F0F0F] block mb-2.5">
                      Household Size Distribution
                    </span>
                    <div className="grid grid-cols-5 gap-2 text-center text-xs">
                      {Object.entries(popSummary.household_sizes).map(([sz, cnt]) => (
                        <div key={sz} className="p-2.5 rounded-xl bg-[#EFEFF6] border border-[#E2DFEC]">
                          <span className="text-[10px] font-mono text-[#5C596B] block">{sz}p</span>
                          <span className="font-semibold text-[#0F0F0F] font-mono tabular-nums text-xs">
                            {cnt.toLocaleString()}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#0F0F0F] block mb-2.5">
                      Household Roles Breakdown
                    </span>
                    <div className="space-y-2 text-[11px]">
                      {Object.entries(popSummary.role_distribution).map(([r, cnt]) => {
                        const pct = Math.round((cnt / Math.max(1, popSummary.total_agents)) * 100);
                        return (
                          <div key={r} className="bg-white/95 px-3 py-2 rounded-xl border border-[#E2DFEC] space-y-1">
                            <div className="flex justify-between items-center">
                              <span className="text-[#0F0F0F] font-medium">{r}</span>
                              <span className="font-mono font-semibold tabular-nums text-[#0F0F0F]">
                                {cnt.toLocaleString()} <span className="text-[#5C596B] font-normal">({pct}%)</span>
                              </span>
                            </div>
                            <div className="h-1 bg-[#EFEFF6] rounded-full overflow-hidden">
                              <div className="h-full bg-[#8A8BFE] rounded-full" style={{ width: `${pct}%` }} />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>

                {/* 3. Trait Baselines */}
                <div className="lg:col-span-3 space-y-3 flex flex-col justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-[#0F0F0F] block">
                    Mean Trait Baselines
                  </span>
                  <div className="space-y-3 text-xs flex-1 flex flex-col justify-between">
                    {(() => {
                      const compPct = popSummary.trait_distributions?.compliance
                        ? (popSummary.trait_distributions.compliance.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                            popSummary.total_agents) *
                          100
                        : 65.0;
                      const trustPct = popSummary.trait_distributions?.trust
                        ? (popSummary.trait_distributions.trust.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                            popSummary.total_agents) *
                          100
                        : 70.0;
                      const rumorPct = popSummary.trait_distributions?.rumor_susceptibility
                        ? (popSummary.trait_distributions.rumor_susceptibility.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                            popSummary.total_agents) *
                          100
                        : 20.0;
                      return (
                        <>
                          <div className="p-3.5 rounded-2xl bg-[#8A8BFE]/15 border border-[#8A8BFE]/30 space-y-2">
                            <div className="flex justify-between items-baseline">
                              <span className="text-[#0F0F0F] font-medium">Compliance</span>
                              <span className="font-semibold text-[#0F0F0F] font-mono tabular-nums text-base">
                                {compPct.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-1.5 bg-white/95 rounded-full overflow-hidden">
                              <div className="h-full bg-[#8A8BFE] rounded-full" style={{ width: `${Math.min(100, compPct)}%` }} />
                            </div>
                            <p className="text-[10px] text-[#5C596B]">Propensity to follow health guidance</p>
                          </div>

                          <div className="p-3.5 rounded-2xl bg-[#34D399]/15 border border-[#34D399]/30 space-y-2">
                            <div className="flex justify-between items-baseline">
                              <span className="text-[#0F0F0F] font-medium">Authority Trust</span>
                              <span className="font-semibold text-[#25866C] font-mono tabular-nums text-base">
                                {trustPct.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-1.5 bg-white/95 rounded-full overflow-hidden">
                              <div className="h-full bg-[#25866C] rounded-full" style={{ width: `${Math.min(100, trustPct)}%` }} />
                            </div>
                            <p className="text-[10px] text-[#5C596B]">Institutional credibility baseline</p>
                          </div>

                          <div className="p-3.5 rounded-2xl bg-[#F28B95]/15 border border-[#F28B95]/30 space-y-2">
                            <div className="flex justify-between items-baseline">
                              <span className="text-[#0F0F0F] font-medium">Rumor Susceptibility</span>
                              <span className="font-semibold text-[#B83B47] font-mono tabular-nums text-base">
                                {rumorPct.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-1.5 bg-white/95 rounded-full overflow-hidden">
                              <div className="h-full bg-[#D65C68] rounded-full" style={{ width: `${Math.min(100, rumorPct)}%` }} />
                            </div>
                            <p className="text-[10px] text-[#5C596B]">Misinformation adoption propensity</p>
                          </div>
                        </>
                      );
                    })()}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* SECTION 2: MULTI-DIMENSIONAL FILTER WORKSPACE */}
        <div className="surface-lavender rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Filter className="w-4 h-4 text-[#0F0F0F]" />
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#0F0F0F]">
                Multi-Dimensional Agent Filters
              </h3>
            </div>
            <button
              onClick={handleResetFilters}
              className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#EFEFF6] border border-[#E2DFEC] text-xs text-[#5C596B] hover:text-[#0F0F0F] transition font-medium"
            >
              <RotateCcw className="w-3 h-3" />
              <span>Reset Filters</span>
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3 text-xs">
            {/* Area Filter */}
            <div>
              <label className="text-[11px] font-medium text-[#5C596B] block mb-1">Area Sector</label>
              <input
                type="text"
                placeholder="e.g. Area ID"
                value={areaId}
                onChange={(e) => {
                  setAreaId(e.target.value.trim());
                  setPage(1);
                }}
                className="w-full epi-input font-mono text-xs h-9"
              />
            </div>

            {/* Age Range */}
            <div>
              <label className="text-[11px] font-medium text-[#5C596B] block mb-1">Age Range</label>
              <div className="flex items-center gap-1">
                <input
                  type="number"
                  placeholder="Min"
                  value={ageMin}
                  onChange={(e) => {
                    setAgeMin(e.target.value);
                    setPage(1);
                  }}
                  className="w-1/2 epi-input text-xs h-9"
                />
                <span className="text-[#777582]">-</span>
                <input
                  type="number"
                  placeholder="Max"
                  value={ageMax}
                  onChange={(e) => {
                    setAgeMax(e.target.value);
                    setPage(1);
                  }}
                  className="w-1/2 epi-input text-xs h-9"
                />
              </div>
            </div>

            {/* Role Filter */}
            <div>
              <label className="text-[11px] font-medium text-[#5C596B] block mb-1">Household Role</label>
              <select
                value={role}
                onChange={(e) => {
                  setRole(e.target.value);
                  setPage(1);
                }}
                className="w-full epi-input text-xs h-9"
              >
                <option value="">All Roles</option>
                <option value="Primary Earner">Primary Earner</option>
                <option value="Caregiver Adult">Caregiver Adult</option>
                <option value="Child/Dependent">Child/Dependent</option>
                <option value="Elder Resident">Elder Resident</option>
              </select>
            </div>

            {/* Routine Filter */}
            <div>
              <label className="text-[11px] font-medium text-[#5C596B] block mb-1">Routine Template</label>
              <select
                value={routine}
                onChange={(e) => {
                  setRoutine(e.target.value);
                  setPage(1);
                }}
                className="w-full epi-input text-xs h-9"
              >
                <option value="">All Routines</option>
                <option value="Student / Youth">Student / Youth</option>
                <option value="Office / Commercial">Office / Commercial</option>
                <option value="Service / Retail">Service / Retail</option>
                <option value="Essential / Healthcare">Essential / Healthcare</option>
                <option value="Homemaker / Remote">Homemaker / Remote</option>
                <option value="Retired / Homebound">Retired / Homebound</option>
              </select>
            </div>

            {/* Clinical State Filter */}
            <div>
              <label className="text-[11px] font-medium text-[#5C596B] block mb-1">Current State</label>
              <select
                value={currentState}
                onChange={(e) => {
                  setCurrentState(e.target.value);
                  setPage(1);
                }}
                className="w-full epi-input text-xs h-9"
              >
                <option value="">All States</option>
                <option value="S">S (Susceptible)</option>
                <option value="E">E (Exposed)</option>
                <option value="I_symp">I_symp (Symptomatic)</option>
                <option value="I_asymp">I_asymp (Asymptomatic)</option>
                <option value="H">H (Hospitalized)</option>
                <option value="ICU">ICU (Intensive Care)</option>
                <option value="R">R (Recovered)</option>
                <option value="D">D (Deceased)</option>
              </select>
            </div>

            {/* Ever Infected Status */}
            <div>
              <label className="text-[11px] font-medium text-[#5C596B] block mb-1">Infection History</label>
              <select
                value={everInfected}
                onChange={(e) => {
                  setEverInfected(e.target.value);
                  setPage(1);
                }}
                className="w-full epi-input text-xs h-9"
              >
                <option value="all">Any Status</option>
                <option value="yes">Ever Infected: Yes</option>
                <option value="no">Ever Infected: No</option>
              </select>
            </div>
          </div>
        </div>

        {/* SECTION 3: AGENTS TABLE & PAGINATION */}
        <div className="bg-white/95 border border-[#E2DFEC] rounded-2xl shadow-xs overflow-hidden">
          {/* Table Header Controls */}
          <div className="px-6 py-4 border-b border-[#E2DFEC] flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white/95">
            <div className="flex items-center gap-3">
              <span className="text-xs font-bold uppercase tracking-wider text-[#1F1E26]">
                Residents Roster
              </span>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-[#EFEFF6] text-[#4344B5] border border-[#DCD8E8] font-mono font-semibold">
                {agentData ? agentData.filtered_count.toLocaleString() : '...'} matching
              </span>
              {isFetchingAgents && (
                <div className="w-3.5 h-3.5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
              )}
            </div>

            {/* Pagination Controls */}
            <div className="flex items-center gap-3 text-xs">
              <div className="flex items-center gap-1.5 text-[#5C596B]">
                <span>Page</span>
                <span className="font-mono font-bold text-[#0F0F0F]">{page}</span>
                <span>of</span>
                <span className="font-mono font-bold text-[#0F0F0F]">{agentData?.total_pages || 1}</span>
              </div>

              <div className="flex items-center gap-1">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page <= 1}
                  className="p-1 rounded-lg border border-[#E2DFEC] bg-white/95 text-[#5C596B] hover:bg-[#F8F7FC] disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  onClick={() => setPage((p) => Math.min(agentData?.total_pages || 1, p + 1))}
                  disabled={!agentData || page >= agentData.total_pages}
                  className="p-1 rounded-lg border border-[#E2DFEC] bg-white/95 text-[#5C596B] hover:bg-[#F8F7FC] disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>

              <label className="flex items-center gap-1 text-[#5C596B]">
                <span>Go to</span>
                <input
                  type="number"
                  min={1}
                  max={agentData?.total_pages || 1}
                  value={page}
                  onChange={(e) => {
                    const v = Number(e.target.value);
                    if (!Number.isNaN(v) && v >= 1) {
                      setPage(Math.min(agentData?.total_pages || 1, Math.floor(v)));
                    }
                  }}
                  aria-label="Jump to page"
                  className="w-14 px-1.5 py-0.5 rounded border border-[#E2DFEC] bg-white/95 text-xs font-mono text-[#0F0F0F]"
                />
              </label>

              <select
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
                className="px-2 py-1 rounded-lg border border-[#E2DFEC] bg-white/95 text-xs font-mono outline-none"
              >
                <option value={25}>25 / page</option>
                <option value={50}>50 / page</option>
                <option value={100}>100 / page</option>
              </select>
            </div>
          </div>

          {/* Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b border-[#E2DFEC] bg-[#EFEFF6] text-[#5C596B] uppercase font-semibold text-[10px]">
                  <th className="py-3 px-4 w-10 text-center">Sel</th>
                  <th
                    onClick={() => handleSort('agent_id')}
                    className="py-3 px-4 cursor-pointer hover:text-[#0F0F0F] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Agent ID</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('area_id')}
                    className="py-3 px-4 cursor-pointer hover:text-[#0F0F0F] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Area</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('age')}
                    className="py-3 px-4 cursor-pointer hover:text-[#0F0F0F] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Age / Sex</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('household_id')}
                    className="py-3 px-4 cursor-pointer hover:text-[#0F0F0F] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Household</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th className="py-3 px-4">Role</th>
                  <th className="py-3 px-4">Routine Template</th>
                  <th className="py-3 px-4">Current State</th>
                  <th
                    onClick={() => handleSort('compliance')}
                    className="py-3 px-4 cursor-pointer hover:text-[#0F0F0F] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Compliance</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('trust')}
                    className="py-3 px-4 cursor-pointer hover:text-[#0F0F0F] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Trust</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#ECEAF3] font-sans">
                {isLoadingAgents ? (
                  <tr>
                    <td colSpan={11} className="py-12 text-center text-[#777582]">
                      <div className="flex flex-col items-center gap-2">
                        <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
                        <span>Scanning population registry...</span>
                      </div>
                    </td>
                  </tr>
                ) : !agentData || agentData.agents.length === 0 ? (
                  <tr>
                    <td colSpan={11} className="py-12 text-center text-[#777582] italic">
                      No synthetic agents match the selected filters.
                    </td>
                  </tr>
                ) : (
                  agentData.agents.map((ag: AgentSummaryItem) => {
                    const isSelected = selectedAgentIds.includes(ag.agent_id);
                    const st = STATE_BADGES[ag.current_state] || {
                      bg: 'bg-[#EFEFF6]',
                      text: 'text-[#1F1E26]',
                      border: 'border-[#E2DFEC]',
                    };

                    return (
                      <tr
                        key={ag.agent_id}
                        className={`hover:bg-[#EFEFF6] transition ${isSelected ? 'bg-[#8A8BFE]/10' : ''}`}
                      >
                        <td className="py-2.5 px-4 text-center">
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => handleToggleSelect(ag.agent_id)}
                            className="rounded text-purple-600 focus:ring-purple-500 cursor-pointer"
                          />
                        </td>
                        <td className="py-2.5 px-4 font-mono font-bold text-[#0F0F0F]">
                          #{ag.agent_id}
                        </td>
                        <td className="py-2.5 px-4 font-mono text-[#1F1E26]">
                          {ag.area_id}
                        </td>
                        <td className="py-2.5 px-4 text-[#1F1E26]">
                          {ag.age}y &bull; {ag.sex}
                        </td>
                        <td className="py-2.5 px-4 font-mono text-[#1F1E26]">
                          HH #{ag.household_id}
                        </td>
                        <td className="py-2.5 px-4 text-[#1F1E26] font-medium">
                          {ag.role}
                        </td>
                        <td className="py-2.5 px-4 text-[#5C596B] truncate max-w-xs">
                          {ag.routine}
                        </td>
                        <td className="py-2.5 px-4">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${st.bg} ${st.text} ${st.border}`}>
                            {ag.current_state}
                          </span>
                        </td>
                        <td className="py-2.5 px-4">
                          <div className="flex items-center gap-2">
                            <div className="w-16 h-1.5 bg-[#EFEFF6] rounded-full overflow-hidden">
                              <div
                                className="h-full bg-[#8A8BFE] rounded-full"
                                style={{ width: `${Math.round(ag.compliance * 100)}%` }}
                              />
                            </div>
                            <span className="font-mono text-[10px] tabular-nums text-[#5C596B]">
                              {(ag.compliance * 100).toFixed(0)}%
                            </span>
                          </div>
                        </td>
                        <td className="py-2.5 px-4">
                          <div className="flex items-center gap-2">
                            <div className="w-16 h-1.5 bg-[#EFEFF6] rounded-full overflow-hidden">
                              <div
                                className="h-full bg-[#25866C] rounded-full"
                                style={{ width: `${Math.round(ag.trust * 100)}%` }}
                              />
                            </div>
                            <span className="font-mono text-[10px] tabular-nums text-[#5C596B]">
                              {(ag.trust * 100).toFixed(0)}%
                            </span>
                          </div>
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          <button
                            onClick={() => setInspectAgentId(ag.agent_id)}
                            className="px-3 py-1 rounded-full bg-[#EFEFF6] text-[#0F0F0F] hover:bg-[#BEF54D] hover:text-[#0F0F0F] border border-[#E2DFEC] font-medium text-[11px] transition cursor-pointer"
                          >
                            Inspect Dossier
                          </button>
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Inspect Dossier Modal */}
      {inspectAgentId !== null && selectedJobId && (
        <AgentDossierModal
          jobId={selectedJobId}
          agentId={inspectAgentId}
          onClose={() => setInspectAgentId(null)}
          onSelectAgent={(newId) => setInspectAgentId(newId)}
        />
      )}

      {/* Side-by-Side Comparison Modal */}
      {isCompareOpen && selectedAgentIds.length === 2 && selectedJobId && (
        <AgentComparisonModal
          jobId={selectedJobId}
          agentIdA={selectedAgentIds[0]}
          agentIdB={selectedAgentIds[1]}
          onClose={() => setIsCompareOpen(false)}
        />
      )}
    </div>
  );
};
