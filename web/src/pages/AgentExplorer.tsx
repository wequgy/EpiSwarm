import React, { useState } from 'react';
import { RunPopulationSummary } from '../components/RunPopulationSummary';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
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
import { EmptyStateCard } from '../components/ui/EmptyStateCard';
import { EpiButton, epiButtonClasses } from '../components/ui/EpiButton';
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
  AlertTriangle,
  Play,
} from 'lucide-react';

const STATE_BADGES: Record<string, { bg: string; text: string; border: string }> = {
  S: { bg: 'bg-[#edf2f6]', text: 'text-[#2a536c]', border: 'border-[#d2dee6]' },
  E: { bg: 'bg-[#edf2f6]', text: 'text-[#9E6A12]', border: 'border-[#d2dee6]' },
  I: { bg: 'bg-[#edf2f6]', text: 'text-[#C24150]', border: 'border-[#d2dee6]' },
  I_symp: { bg: 'bg-[#E6E4F0]', text: 'text-[#C24150]', border: 'border-[#d2dee6]' },
  I_asymp: { bg: 'bg-orange-50', text: 'text-orange-700', border: 'border-orange-200' },
  H: { bg: 'bg-[#edf2f6]', text: 'text-[#2a536c]', border: 'border-[#d2dee6]' },
  ICU: { bg: 'bg-[#E6E4F0]', text: 'text-[#C24150]', border: 'border-red-400' },
  R: { bg: 'bg-[#edf2f6]', text: 'text-[#1E7A60]', border: 'border-[#d2dee6]' },
  D: { bg: 'bg-[#edf2f6]', text: 'text-[#0F172A]', border: 'border-[#d2dee6]' },
};

export const AgentExplorer: React.FC = () => {
  const { runId: pathRunId } = useParams<{ runId?: string }>();
  const [searchParams] = useSearchParams();
  const runId = pathRunId || searchParams.get('jobId') || '';
  return <RunAgents key={runId} selectedJobId={runId} />;
};

function RunAgents({ selectedJobId }: { selectedJobId: string }) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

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
  const selectedJob = jobs.find((j) => j.job_id === selectedJobId);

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
  const {
    data: agentData,
    isLoading: isLoadingAgents,
    isFetching: isFetchingAgents,
    isError: agentsError,
    error: agentsErrorObj,
    refetch: refetchAgents,
  } = useQuery({
    queryKey: ['agentsList', selectedJobId, filterParams],
    queryFn: () => api.getAgents(selectedJobId, filterParams),
    enabled: !!selectedJobId,
    retry: false,
  });

  // Fetch Population Summary
  const { data: popSummary, isLoading: isLoadingSummary } = useQuery<PopulationSummaryResponse>({
    queryKey: ['popSummary', selectedJobId],
    queryFn: () => api.getPopulationSummary(selectedJobId),
    enabled: !!selectedJobId,
    retry: false,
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
    <div className="workspace-page pb-16">
      <div className="max-w-[1400px] mx-auto px-4 sm:px-6 lg:px-8 pt-6 space-y-6">
        <header className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-5 border-b border-[#D8E3EE]">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2.5">
              <h1 className="text-2xl sm:text-[1.75rem] font-semibold tracking-tight text-[#0F2236]">
                Population Explorer
              </h1>
              {selectedJobId && (
                <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-blue-50 text-[#2563EB] border border-blue-200 font-semibold">
                  {selectedJobId}
                </span>
              )}
            </div>
            <p className="text-sm text-[#526A82]">
              Inspect synthetic residents, household co-residents, episodic memories, and decision logs.
            </p>
          </div>

          <div className="flex items-center gap-2.5 flex-wrap shrink-0">
            <div className="flex items-center gap-2">
              <span className="text-[11px] text-[#526A82] uppercase tracking-wider font-semibold">Run</span>
              <DarkSelect
                ariaLabel="Select Simulation Run"
                value={selectedJobId}
                onValueChange={(val) => {
                  navigate(`/agents?jobId=${encodeURIComponent(val)}`);
                }}
                className="min-w-[260px] max-w-[340px] h-9 rounded-full"
                options={jobs.map((j) => ({
                  value: j.job_id,
                  label: `${j.job_id} · ${j.request?.scenario_id || 'baseline'}`,
                  description: `${(j.request?.scale_agents || 50000).toLocaleString()} pop`,
                }))}
              />
            </div>

            <EpiButton
              variant={selectedJobId && selectedAgentIds.length === 2 ? 'primary' : 'secondaryLight'}
              size="md"
              onClick={() => setIsCompareOpen(true)}
              disabled={!selectedJobId || selectedAgentIds.length !== 2}
            >
              <GitCompare className="w-4 h-4" />
              <span>Compare ({selectedAgentIds.length}/2)</span>
            </EpiButton>

            <a
              href={exportUrl}
              download
              aria-disabled={!selectedJobId}
              onClick={(e) => {
                if (!selectedJobId) e.preventDefault();
              }}
              className={epiButtonClasses({
                variant: 'secondaryLight',
                size: 'md',
                className: !selectedJobId ? 'opacity-45 pointer-events-none' : '',
              })}
            >
              <Download className="w-3.5 h-3.5 text-[#2563EB]" />
              <span>Export CSV</span>
            </a>
          </div>
        </header>
        <RunPopulationSummary jobId={selectedJobId} />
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
                      className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#edf2f6] hover:bg-[#edf2f6] text-xs text-[#172a38] transition-colors"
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
                <div className="lg:col-span-5 bg-white/95 border border-[#d2dee6] rounded-2xl p-4 flex flex-col justify-between">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#172a38]">
                      Age &amp; Sex Structure
                    </span>
                    <span className="text-[10px] font-mono text-[#4a6072]">{popSummary.age_pyramid.length} cohorts</span>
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
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#172a38] block mb-2.5">
                      Household Size Distribution
                    </span>
                    <div className="grid grid-cols-5 gap-2 text-center text-xs">
                      {Object.entries(popSummary.household_sizes).map(([sz, cnt]) => (
                        <div key={sz} className="p-2.5 rounded-xl bg-[#edf2f6] border border-[#d2dee6]">
                          <span className="text-[10px] font-mono text-[#4a6072] block">{sz}p</span>
                          <span className="font-semibold text-[#172a38] font-mono tabular-nums text-xs">
                            {cnt.toLocaleString()}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <span className="text-xs font-semibold uppercase tracking-wider text-[#172a38] block mb-2.5">
                      Household Roles Breakdown
                    </span>
                    <div className="space-y-2 text-[11px]">
                      {Object.entries(popSummary.role_distribution).map(([r, cnt]) => {
                        const pct = Math.round((cnt / Math.max(1, popSummary.total_agents)) * 100);
                        return (
                          <div key={r} className="bg-white/95 px-3 py-2 rounded-xl border border-[#d2dee6] space-y-1">
                            <div className="flex justify-between items-center">
                              <span className="text-[#172a38] font-medium">{r}</span>
                              <span className="font-mono font-semibold tabular-nums text-[#172a38]">
                                {cnt.toLocaleString()} <span className="text-[#4a6072] font-normal">({pct}%)</span>
                              </span>
                            </div>
                            <div className="h-1 bg-[#edf2f6] rounded-full overflow-hidden">
                              <div className="h-full bg-[#35688d] rounded-full" style={{ width: `${pct}%` }} />
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                </div>

                {/* 3. Trait Baselines */}
                <div className="lg:col-span-3 space-y-3 flex flex-col justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-[#172a38] block">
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
                          <div className="p-3.5 rounded-2xl bg-[#35688d]/15 border border-[#35688d]/30 space-y-2">
                            <div className="flex justify-between items-baseline">
                              <span className="text-[#172a38] font-medium">Compliance</span>
                              <span className="font-semibold text-[#172a38] font-mono tabular-nums text-base">
                                {compPct.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-1.5 bg-white/95 rounded-full overflow-hidden">
                              <div className="h-full bg-[#35688d] rounded-full" style={{ width: `${Math.min(100, compPct)}%` }} />
                            </div>
                            <p className="text-[10px] text-[#4a6072]">Propensity to follow health guidance</p>
                          </div>

                          <div className="p-3.5 rounded-2xl bg-[#34D399]/15 border border-[#34D399]/30 space-y-2">
                            <div className="flex justify-between items-baseline">
                              <span className="text-[#172a38] font-medium">Authority Trust</span>
                              <span className="font-semibold text-[#2563EB] font-mono tabular-nums text-base">
                                {trustPct.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-1.5 bg-white/95 rounded-full overflow-hidden">
                              <div className="h-full bg-[#2563EB] rounded-full" style={{ width: `${Math.min(100, trustPct)}%` }} />
                            </div>
                            <p className="text-[10px] text-[#4a6072]">Institutional credibility baseline</p>
                          </div>

                          <div className="p-3.5 rounded-2xl bg-[#F28B95]/15 border border-[#F28B95]/30 space-y-2">
                            <div className="flex justify-between items-baseline">
                              <span className="text-[#172a38] font-medium">Rumor Susceptibility</span>
                              <span className="font-semibold text-[#B83B47] font-mono tabular-nums text-base">
                                {rumorPct.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-1.5 bg-white/95 rounded-full overflow-hidden">
                              <div className="h-full bg-[#D65C68] rounded-full" style={{ width: `${Math.min(100, rumorPct)}%` }} />
                            </div>
                            <p className="text-[10px] text-[#4a6072]">Misinformation adoption propensity</p>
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

        {!selectedJobId ? (
          <EmptyStateCard
            icon={Users}
            eyebrow="No Simulation Selected"
            title="Select a simulation run to explore residents"
            description="Agent dossiers, household co-residents, compliance traits, and decision logs are scoped to a specific simulation run. Choose an existing run above or launch a new one from Case File."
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
        ) : agentsError ? (
          <EmptyStateCard
            icon={AlertTriangle}
            tone="danger"
            eyebrow="Population Request Failed"
            title={`Unable to load residents for ${selectedJobId}`}
            description={agentsErrorObj instanceof Error ? agentsErrorObj.message : 'The backend failed to return population records for this run.'}
            actions={
              <button
                onClick={() => refetchAgents()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-xs font-semibold transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>Retry Request</span>
              </button>
            }
          />
        ) : isLoadingAgents && !agentData ? (
          <div className="surface-panel p-10 text-center text-sm text-[#526A82]">
            Loading population records for <code className="font-mono font-semibold text-[#0F2236]">{selectedJobId}</code>…
          </div>
        ) : selectedJob && ['queued', 'initializing', 'preparing'].includes(selectedJob.status) && !agentData?.agents?.length ? (
          <EmptyStateCard
            icon={Activity}
            eyebrow={`Run Status: ${selectedJob.status.toUpperCase()}`}
            title="Synthetic population is still initializing"
            description={`Run ${selectedJobId} has not finished materializing its synthetic residents yet. Return to Simulation Control or refresh shortly.`}
            actions={
              <button
                onClick={() => navigate(`/simulate?jobId=${encodeURIComponent(selectedJobId)}`)}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-xs font-semibold transition-colors"
              >
                <Play className="w-3.5 h-3.5" />
                <span>Monitor Run</span>
              </button>
            }
          />
        ) : agentData && agentData.total_population === 0 ? (
          <EmptyStateCard
            icon={Users}
            tone="warning"
            eyebrow="Population Unavailable"
            title={`No persisted agent records found for ${selectedJobId}`}
            description="This simulation run completed or stopped without persisted agent-level records available for inspection."
          />
        ) : (
          <>
        {/* SECTION 2: MULTI-DIMENSIONAL FILTER WORKSPACE */}
        <div className="surface-lavender rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Filter className="w-4 h-4 text-[#172a38]" />
              <h3 className="text-xs font-semibold uppercase tracking-wider text-[#172a38]">
                Multi-Dimensional Agent Filters
              </h3>
            </div>
            <button
              onClick={handleResetFilters}
              className="flex items-center gap-1.5 px-3 py-1 rounded-full bg-[#edf2f6] border border-[#d2dee6] text-xs text-[#4a6072] hover:text-[#172a38] transition font-medium"
            >
              <RotateCcw className="w-3 h-3" />
              <span>Reset Filters</span>
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3 text-xs">
            {/* Area Filter */}
            <div>
              <label className="text-[11px] font-medium text-[#4a6072] block mb-1">Area Sector</label>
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
              <label className="text-[11px] font-medium text-[#4a6072] block mb-1">Age Range</label>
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
                <span className="text-[#64748B]">-</span>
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
              <label className="text-[11px] font-medium text-[#4a6072] block mb-1">Household Role</label>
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
              <label className="text-[11px] font-medium text-[#4a6072] block mb-1">Routine Template</label>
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
              <label className="text-[11px] font-medium text-[#4a6072] block mb-1">Current State</label>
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
              <label className="text-[11px] font-medium text-[#4a6072] block mb-1">Infection History</label>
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
        <div className="bg-white/95 border border-[#d2dee6] rounded-2xl shadow-xs overflow-hidden">
          {/* Table Header Controls */}
          <div className="px-6 py-4 border-b border-[#d2dee6] flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-white/95">
            <div className="flex items-center gap-3">
              <span className="text-xs font-bold uppercase tracking-wider text-[#0F172A]">
                Residents Roster
              </span>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-[#edf2f6] text-[#2a536c] border border-[#d2dee6] font-mono font-semibold">
                {agentData ? agentData.filtered_count.toLocaleString() : '...'} matching
              </span>
              {isFetchingAgents && (
                <div className="w-3.5 h-3.5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
              )}
            </div>

            {/* Pagination Controls */}
            <div className="flex items-center gap-3 text-xs">
              <div className="flex items-center gap-1.5 text-[#4a6072]">
                <span>Page</span>
                <span className="font-mono font-bold text-[#172a38]">{page}</span>
                <span>of</span>
                <span className="font-mono font-bold text-[#172a38]">{agentData?.total_pages || 1}</span>
              </div>

              <div className="flex items-center gap-1">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page <= 1}
                  className="p-1 rounded-lg border border-[#d2dee6] bg-white/95 text-[#4a6072] hover:bg-[#F8FAFC] disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  onClick={() => setPage((p) => Math.min(agentData?.total_pages || 1, p + 1))}
                  disabled={!agentData || page >= agentData.total_pages}
                  className="p-1 rounded-lg border border-[#d2dee6] bg-white/95 text-[#4a6072] hover:bg-[#F8FAFC] disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>

              <label className="flex items-center gap-1 text-[#4a6072]">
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
                  className="w-14 px-1.5 py-0.5 rounded border border-[#d2dee6] bg-white/95 text-xs font-mono text-[#172a38]"
                />
              </label>

              <select
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
                className="px-2 py-1 rounded-lg border border-[#d2dee6] bg-white/95 text-xs font-mono outline-none"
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
                <tr className="border-b border-[#d2dee6] bg-[#edf2f6] text-[#4a6072] uppercase font-semibold text-[10px]">
                  <th className="py-3 px-4 w-10 text-center">Sel</th>
                  <th
                    onClick={() => handleSort('agent_id')}
                    className="py-3 px-4 cursor-pointer hover:text-[#172a38] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Agent ID</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('area_id')}
                    className="py-3 px-4 cursor-pointer hover:text-[#172a38] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Area</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('age')}
                    className="py-3 px-4 cursor-pointer hover:text-[#172a38] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Age / Sex</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('household_id')}
                    className="py-3 px-4 cursor-pointer hover:text-[#172a38] transition"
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
                    className="py-3 px-4 cursor-pointer hover:text-[#172a38] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Compliance</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('trust')}
                    className="py-3 px-4 cursor-pointer hover:text-[#172a38] transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Trust</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E5EDE6] font-sans">
                {isLoadingAgents ? (
                  <tr>
                    <td colSpan={11} className="py-12 text-center text-[#64748B]">
                      <div className="flex flex-col items-center gap-2">
                        <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
                        <span>Scanning population registry...</span>
                      </div>
                    </td>
                  </tr>
                ) : !agentData || agentData.agents.length === 0 ? (
                  <tr>
                    <td colSpan={11} className="py-12 text-center text-[#64748B] italic">
                      No synthetic agents match the selected filters.
                    </td>
                  </tr>
                ) : (
                  agentData.agents.map((ag: AgentSummaryItem) => {
                    const isSelected = selectedAgentIds.includes(ag.agent_id);
                    const st = STATE_BADGES[ag.current_state] || {
                      bg: 'bg-[#edf2f6]',
                      text: 'text-[#0F172A]',
                      border: 'border-[#d2dee6]',
                    };

                    return (
                      <tr
                        key={ag.agent_id}
                        className={`hover:bg-[#edf2f6] transition ${isSelected ? 'bg-[#35688d]/10' : ''}`}
                      >
                        <td className="py-2.5 px-4 text-center">
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => handleToggleSelect(ag.agent_id)}
                            className="rounded text-purple-600 focus:ring-purple-500 cursor-pointer"
                          />
                        </td>
                        <td className="py-2.5 px-4 font-mono font-bold text-[#172a38]">
                          #{ag.agent_id}
                        </td>
                        <td className="py-2.5 px-4 font-mono text-[#0F172A]">
                          {ag.area_id}
                        </td>
                        <td className="py-2.5 px-4 text-[#0F172A]">
                          {ag.age}y &bull; {ag.sex}
                        </td>
                        <td className="py-2.5 px-4 font-mono text-[#0F172A]">
                          HH #{ag.household_id}
                        </td>
                        <td className="py-2.5 px-4 text-[#0F172A] font-medium">
                          {ag.role}
                        </td>
                        <td className="py-2.5 px-4 text-[#4a6072] truncate max-w-xs">
                          {ag.routine}
                        </td>
                        <td className="py-2.5 px-4">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${st.bg} ${st.text} ${st.border}`}>
                            {ag.current_state}
                          </span>
                        </td>
                        <td className="py-2.5 px-4">
                          <div className="flex items-center gap-2">
                            <div className="w-16 h-1.5 bg-[#edf2f6] rounded-full overflow-hidden">
                              <div
                                className="h-full bg-[#35688d] rounded-full"
                                style={{ width: `${Math.round(ag.compliance * 100)}%` }}
                              />
                            </div>
                            <span className="font-mono text-[10px] tabular-nums text-[#4a6072]">
                              {(ag.compliance * 100).toFixed(0)}%
                            </span>
                          </div>
                        </td>
                        <td className="py-2.5 px-4">
                          <div className="flex items-center gap-2">
                            <div className="w-16 h-1.5 bg-[#edf2f6] rounded-full overflow-hidden">
                              <div
                                className="h-full bg-[#2563EB] rounded-full"
                                style={{ width: `${Math.round(ag.trust * 100)}%` }}
                              />
                            </div>
                            <span className="font-mono text-[10px] tabular-nums text-[#4a6072]">
                              {(ag.trust * 100).toFixed(0)}%
                            </span>
                          </div>
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          <button
                            onClick={() => setInspectAgentId(ag.agent_id)}
                            className="px-3 py-1 rounded-full bg-[#edf2f6] text-[#172a38] hover:bg-[#DBEAFE] hover:text-[#172a38] border border-[#d2dee6] font-medium text-[11px] transition cursor-pointer"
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
          </>
        )}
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
