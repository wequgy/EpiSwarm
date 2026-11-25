import React, { useState, useEffect } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import {
  AgentFilterParams,
  AgentSummaryItem,
  JobRecord,
  PopulationSummaryResponse,
} from '../api/types';
import { AgentDossierModal } from '../components/AgentDossierModal';
import { AgentComparisonModal } from '../components/AgentComparisonModal';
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
  S: { bg: 'bg-sky-50', text: 'text-sky-700', border: 'border-sky-200' },
  E: { bg: 'bg-amber-50', text: 'text-amber-700', border: 'border-amber-200' },
  I: { bg: 'bg-rose-50', text: 'text-rose-700', border: 'border-rose-200' },
  I_symp: { bg: 'bg-rose-100', text: 'text-rose-800', border: 'border-rose-300' },
  I_asymp: { bg: 'bg-orange-50', text: 'text-orange-700', border: 'border-orange-200' },
  H: { bg: 'bg-purple-50', text: 'text-purple-700', border: 'border-purple-200' },
  ICU: { bg: 'bg-red-100', text: 'text-red-900', border: 'border-red-400' },
  R: { bg: 'bg-emerald-50', text: 'text-emerald-700', border: 'border-emerald-200' },
  D: { bg: 'bg-slate-100', text: 'text-slate-700', border: 'border-slate-300' },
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
    <div className="min-h-screen bg-slate-50/60 pb-16">
      {/* Top Header Bar */}
      <div className="bg-white border-b border-slate-200/80 sticky top-16 z-30 px-6 py-4">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-blue-500/20">
              <Users className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-lg font-bold text-slate-900 tracking-tight">Population & Agent Explorer</h1>
                <span className="text-[10px] uppercase font-bold tracking-wider px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200">
                  Full Census Audit
                </span>
              </div>
              <p className="text-xs text-slate-500">
                Explore every synthetic resident, household co-residents, episodic memories, and calibrated decision logs.
              </p>
            </div>
          </div>

          {/* Active Job Selector & Export CSV Button */}
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs">
              <span className="text-slate-500 font-medium">Run:</span>
              <select
                value={selectedJobId}
                onChange={(e) => {
                  setSelectedJobId(e.target.value);
                  setPage(1);
                  setSelectedAgentIds([]);
                }}
                className="bg-transparent font-mono font-bold text-slate-800 outline-none cursor-pointer"
              >
                {jobs.map((j) => (
                  <option key={j.job_id} value={j.job_id}>
                    {j.job_id} ({j.request?.scenario_id || 'baseline'} • {(j.request?.scale_agents || 50000).toLocaleString()} pop)
                  </option>
                ))}
              </select>
            </div>

            {/* Compare Button */}
            <button
              onClick={() => setIsCompareOpen(true)}
              disabled={selectedAgentIds.length !== 2}
              className={`flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold shadow-xs transition ${
                selectedAgentIds.length === 2
                  ? 'bg-purple-600 hover:bg-purple-700 text-white cursor-pointer'
                  : 'bg-slate-100 text-slate-400 cursor-not-allowed border border-slate-200'
              }`}
            >
              <GitCompare className="w-4 h-4" />
              <span>Compare ({selectedAgentIds.length}/2)</span>
            </button>

            {/* Export CSV Button */}
            <a
              href={exportUrl}
              download
              className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold bg-blue-600 hover:bg-blue-700 text-white shadow-xs transition cursor-pointer"
            >
              <Download className="w-4 h-4" />
              <span>Export CSV</span>
            </a>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto px-6 py-6 space-y-6">
        {/* SECTION 1: POPULATION DEMOGRAPHICS & SUMMARY BANNER */}
        {popSummary && (
          <div className="bg-white border border-slate-200/80 rounded-2xl shadow-xs overflow-hidden transition-all">
            <div
              onClick={() => setShowSummary(!showSummary)}
              className="px-6 py-3.5 bg-slate-50/60 border-b border-slate-200/60 flex items-center justify-between cursor-pointer hover:bg-slate-50 transition"
            >
              <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-700">
                <BarChart2 className="w-4 h-4 text-blue-600" />
                <span>Synthetic Population Census Demographics</span>
                <span className="text-slate-400 font-normal lowercase font-sans">
                  ({popSummary.total_agents.toLocaleString()} synthetic residents)
                </span>
              </div>
              <button className="text-slate-400 hover:text-slate-600">
                {showSummary ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>
            </div>

            {showSummary && (
              <div className="p-6 grid grid-cols-1 md:grid-cols-3 gap-6">
                {/* 1. Age Pyramid */}
                <div className="space-y-3">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-600 block">
                    Age & Sex Pyramid
                  </span>
                  <div className="space-y-2 text-[11px]">
                    {popSummary.age_pyramid.map((br) => {
                      const total = br.male_count + br.female_count;
                      const malePct = total > 0 ? (br.male_count / total) * 100 : 50;
                      return (
                        <div key={br.bracket} className="space-y-1">
                          <div className="flex justify-between text-slate-600 font-mono text-[10px]">
                            <span>{br.bracket}</span>
                            <span>M: {br.male_count.toLocaleString()} &bull; F: {br.female_count.toLocaleString()}</span>
                          </div>
                          <div className="h-2 w-full bg-slate-100 rounded-full flex overflow-hidden">
                            <div className="bg-sky-500 h-full" style={{ width: `${malePct}%` }} title={`Male: ${br.male_count}`} />
                            <div className="bg-pink-400 h-full" style={{ width: `${100 - malePct}%` }} title={`Female: ${br.female_count}`} />
                          </div>
                        </div>
                      );
                    })}
                  </div>
                  <div className="flex justify-center gap-4 text-[10px] text-slate-500 pt-1 font-medium">
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-sky-500" /> Male</span>
                    <span className="flex items-center gap-1"><span className="w-2 h-2 rounded-full bg-pink-400" /> Female</span>
                  </div>
                </div>

                {/* 2. Household Sizes & Roles */}
                <div className="space-y-4">
                  <div>
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-600 block mb-2">
                      Household Size Distribution
                    </span>
                    <div className="grid grid-cols-5 gap-2 text-center text-xs">
                      {Object.entries(popSummary.household_sizes).map(([sz, cnt]) => (
                        <div key={sz} className="p-2 rounded-xl bg-slate-50 border border-slate-100">
                          <span className="text-[10px] text-slate-400 block">{sz}p</span>
                          <span className="font-bold text-slate-800 font-mono text-xs">{cnt.toLocaleString()}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div>
                    <span className="text-xs font-bold uppercase tracking-wider text-slate-600 block mb-2">
                      Household Roles Breakdown
                    </span>
                    <div className="space-y-1.5 text-[11px]">
                      {Object.entries(popSummary.role_distribution).map(([r, cnt]) => (
                        <div key={r} className="flex justify-between items-center bg-slate-50 px-2.5 py-1.5 rounded-lg border border-slate-100">
                          <span className="text-slate-700 font-medium">{r}</span>
                          <span className="font-mono font-bold text-slate-900">{cnt.toLocaleString()}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* 3. Trait Density Gauges */}
                <div className="space-y-3">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-600 block">
                    Mean Population Trait Baselines
                  </span>
                  <div className="space-y-3 text-xs">
                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                      <div className="flex justify-between">
                        <span className="text-slate-600 font-medium">Average Compliance</span>
                        <span className="font-bold text-blue-600 font-mono">
                          {popSummary.trait_distributions?.compliance
                            ? `${(
                                (popSummary.trait_distributions.compliance.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                                  popSummary.total_agents) *
                                100
                              ).toFixed(1)}%`
                            : '65.0%'}
                        </span>
                      </div>
                      <p className="text-[10px] text-slate-400">Propensity to adhere to public health guidelines</p>
                    </div>

                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                      <div className="flex justify-between">
                        <span className="text-slate-600 font-medium">Average Authority Trust</span>
                        <span className="font-bold text-emerald-600 font-mono">
                          {popSummary.trait_distributions?.trust
                            ? `${(
                                (popSummary.trait_distributions.trust.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                                  popSummary.total_agents) *
                                100
                              ).toFixed(1)}%`
                            : '70.0%'}
                        </span>
                      </div>
                      <p className="text-[10px] text-slate-400">Institutional credibility score in synthetic community</p>
                    </div>

                    <div className="p-3 rounded-xl bg-slate-50 border border-slate-100 space-y-1">
                      <div className="flex justify-between">
                        <span className="text-slate-600 font-medium">Rumor Susceptibility</span>
                        <span className="font-bold text-rose-600 font-mono">
                          {popSummary.trait_distributions?.rumor_susceptibility
                            ? `${(
                                (popSummary.trait_distributions.rumor_susceptibility.reduce((a, b, idx) => a + (idx + 0.5) * 0.1 * b, 0) /
                                  popSummary.total_agents) *
                                100
                              ).toFixed(1)}%`
                            : '20.0%'}
                        </span>
                      </div>
                      <p className="text-[10px] text-slate-400">Susceptibility to viral misinformation & panic</p>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* SECTION 2: MULTI-DIMENSIONAL FILTER TOOLBAR */}
        <div className="bg-white border border-slate-200/80 rounded-2xl p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Filter className="w-4 h-4 text-blue-600" />
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-800">
                Multi-Dimensional Agent Filters
              </h3>
            </div>
            <button
              onClick={handleResetFilters}
              className="flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800 transition font-medium"
            >
              <RotateCcw className="w-3 h-3" />
              <span>Reset Filters</span>
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3 text-xs">
            {/* Area Filter */}
            <div>
              <label className="text-[11px] font-medium text-slate-500 block mb-1">Area Sector</label>
              <input
                type="text"
                placeholder="e.g. Area ID"
                value={areaId}
                onChange={(e) => {
                  setAreaId(e.target.value.trim());
                  setPage(1);
                }}
                className="w-full px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50/50 font-mono text-xs focus:bg-white focus:border-blue-500 outline-none"
              />
            </div>

            {/* Age Range */}
            <div>
              <label className="text-[11px] font-medium text-slate-500 block mb-1">Age Range</label>
              <div className="flex items-center gap-1">
                <input
                  type="number"
                  placeholder="Min"
                  value={ageMin}
                  onChange={(e) => {
                    setAgeMin(e.target.value);
                    setPage(1);
                  }}
                  className="w-1/2 px-2 py-1.5 rounded-lg border border-slate-200 bg-slate-50/50 text-xs focus:bg-white focus:border-blue-500 outline-none"
                />
                <span className="text-slate-400">-</span>
                <input
                  type="number"
                  placeholder="Max"
                  value={ageMax}
                  onChange={(e) => {
                    setAgeMax(e.target.value);
                    setPage(1);
                  }}
                  className="w-1/2 px-2 py-1.5 rounded-lg border border-slate-200 bg-slate-50/50 text-xs focus:bg-white focus:border-blue-500 outline-none"
                />
              </div>
            </div>

            {/* Role Filter */}
            <div>
              <label className="text-[11px] font-medium text-slate-500 block mb-1">Household Role</label>
              <select
                value={role}
                onChange={(e) => {
                  setRole(e.target.value);
                  setPage(1);
                }}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50/50 text-xs focus:bg-white focus:border-blue-500 outline-none"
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
              <label className="text-[11px] font-medium text-slate-500 block mb-1">Routine Template</label>
              <select
                value={routine}
                onChange={(e) => {
                  setRoutine(e.target.value);
                  setPage(1);
                }}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50/50 text-xs focus:bg-white focus:border-blue-500 outline-none"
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
              <label className="text-[11px] font-medium text-slate-500 block mb-1">Current State</label>
              <select
                value={currentState}
                onChange={(e) => {
                  setCurrentState(e.target.value);
                  setPage(1);
                }}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50/50 text-xs focus:bg-white focus:border-blue-500 outline-none"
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
              <label className="text-[11px] font-medium text-slate-500 block mb-1">Infection History</label>
              <select
                value={everInfected}
                onChange={(e) => {
                  setEverInfected(e.target.value);
                  setPage(1);
                }}
                className="w-full px-2.5 py-1.5 rounded-lg border border-slate-200 bg-slate-50/50 text-xs focus:bg-white focus:border-blue-500 outline-none"
              >
                <option value="all">Any Status</option>
                <option value="yes">Ever Infected: Yes</option>
                <option value="no">Ever Infected: No</option>
              </select>
            </div>
          </div>
        </div>

        {/* SECTION 3: AGENTS TABLE & PAGINATION */}
        <div className="bg-white border border-slate-200/80 rounded-2xl shadow-xs overflow-hidden">
          {/* Table Header Controls */}
          <div className="px-6 py-4 border-b border-slate-200/80 flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-50/40">
            <div className="flex items-center gap-3">
              <span className="text-xs font-bold uppercase tracking-wider text-slate-700">
                Residents Roster
              </span>
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200 font-mono font-semibold">
                {agentData ? agentData.filtered_count.toLocaleString() : '...'} matching
              </span>
              {isFetchingAgents && (
                <div className="w-3.5 h-3.5 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
              )}
            </div>

            {/* Pagination Controls */}
            <div className="flex items-center gap-3 text-xs">
              <div className="flex items-center gap-1.5 text-slate-600">
                <span>Page</span>
                <span className="font-mono font-bold text-slate-900">{page}</span>
                <span>of</span>
                <span className="font-mono font-bold text-slate-900">{agentData?.total_pages || 1}</span>
              </div>

              <div className="flex items-center gap-1">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page <= 1}
                  className="p-1 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>
                <button
                  onClick={() => setPage((p) => Math.min(agentData?.total_pages || 1, p + 1))}
                  disabled={!agentData || page >= agentData.total_pages}
                  className="p-1 rounded-lg border border-slate-200 bg-white text-slate-600 hover:bg-slate-50 disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
              </div>

              <select
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
                className="px-2 py-1 rounded-lg border border-slate-200 bg-white text-xs font-mono outline-none"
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
                <tr className="border-b border-slate-200 bg-slate-50/80 text-slate-500 uppercase font-semibold text-[10px]">
                  <th className="py-3 px-4 w-10 text-center">Sel</th>
                  <th
                    onClick={() => handleSort('agent_id')}
                    className="py-3 px-4 cursor-pointer hover:text-slate-900 transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Agent ID</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('area_id')}
                    className="py-3 px-4 cursor-pointer hover:text-slate-900 transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Area</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('age')}
                    className="py-3 px-4 cursor-pointer hover:text-slate-900 transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Age / Sex</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('household_id')}
                    className="py-3 px-4 cursor-pointer hover:text-slate-900 transition"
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
                    className="py-3 px-4 cursor-pointer hover:text-slate-900 transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Compliance</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th
                    onClick={() => handleSort('trust')}
                    className="py-3 px-4 cursor-pointer hover:text-slate-900 transition"
                  >
                    <div className="flex items-center gap-1">
                      <span>Trust</span>
                      <ArrowUpDown className="w-3 h-3" />
                    </div>
                  </th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 font-sans">
                {isLoadingAgents ? (
                  <tr>
                    <td colSpan={11} className="py-12 text-center text-slate-400">
                      <div className="flex flex-col items-center gap-2">
                        <div className="w-6 h-6 border-2 border-blue-600 border-t-transparent rounded-full animate-spin" />
                        <span>Scanning population registry...</span>
                      </div>
                    </td>
                  </tr>
                ) : !agentData || agentData.agents.length === 0 ? (
                  <tr>
                    <td colSpan={11} className="py-12 text-center text-slate-400 italic">
                      No synthetic agents match the selected filters.
                    </td>
                  </tr>
                ) : (
                  agentData.agents.map((ag: AgentSummaryItem) => {
                    const isSelected = selectedAgentIds.includes(ag.agent_id);
                    const st = STATE_BADGES[ag.current_state] || {
                      bg: 'bg-slate-100',
                      text: 'text-slate-700',
                      border: 'border-slate-200',
                    };

                    return (
                      <tr
                        key={ag.agent_id}
                        className={`hover:bg-slate-50/80 transition ${isSelected ? 'bg-purple-50/40' : ''}`}
                      >
                        <td className="py-2.5 px-4 text-center">
                          <input
                            type="checkbox"
                            checked={isSelected}
                            onChange={() => handleToggleSelect(ag.agent_id)}
                            className="rounded text-purple-600 focus:ring-purple-500 cursor-pointer"
                          />
                        </td>
                        <td className="py-2.5 px-4 font-mono font-bold text-slate-900">
                          #{ag.agent_id}
                        </td>
                        <td className="py-2.5 px-4 font-mono text-slate-700">
                          {ag.area_id}
                        </td>
                        <td className="py-2.5 px-4 text-slate-700">
                          {ag.age}y &bull; {ag.sex}
                        </td>
                        <td className="py-2.5 px-4 font-mono text-slate-700">
                          HH #{ag.household_id}
                        </td>
                        <td className="py-2.5 px-4 text-slate-700 font-medium">
                          {ag.role}
                        </td>
                        <td className="py-2.5 px-4 text-slate-600 truncate max-w-xs">
                          {ag.routine}
                        </td>
                        <td className="py-2.5 px-4">
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${st.bg} ${st.text} ${st.border}`}>
                            {ag.current_state}
                          </span>
                        </td>
                        <td className="py-2.5 px-4">
                          <div className="flex items-center gap-2">
                            <div className="w-16 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                              <div
                                className="h-full bg-blue-600 rounded-full"
                                style={{ width: `${Math.round(ag.compliance * 100)}%` }}
                              />
                            </div>
                            <span className="font-mono text-[10px] text-slate-600">
                              {(ag.compliance * 100).toFixed(0)}%
                            </span>
                          </div>
                        </td>
                        <td className="py-2.5 px-4">
                          <div className="flex items-center gap-2">
                            <div className="w-16 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                              <div
                                className="h-full bg-emerald-500 rounded-full"
                                style={{ width: `${Math.round(ag.trust * 100)}%` }}
                              />
                            </div>
                            <span className="font-mono text-[10px] text-slate-600">
                              {(ag.trust * 100).toFixed(0)}%
                            </span>
                          </div>
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          <button
                            onClick={() => setInspectAgentId(ag.agent_id)}
                            className="px-2.5 py-1 rounded-lg bg-blue-50 text-blue-700 hover:bg-blue-100 border border-blue-200/60 font-semibold text-[11px] transition cursor-pointer"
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
