import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { AgentDossierResponse } from '../api/types';
import {
  X,
  User,
  Users,
  Home,
  Briefcase,
  HeartPulse,
  Brain,
  ShieldAlert,
  Sparkles,
  Clock,
  CheckCircle2,
  AlertTriangle,
  ExternalLink,
  Activity,
  Layers,
} from 'lucide-react';

interface AgentDossierModalProps {
  jobId: string;
  agentId: number | null;
  onClose: () => void;
  onSelectAgent?: (id: number) => void;
}

const STATE_COLORS: Record<string, { bg: string; text: string; border: string }> = {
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

export const AgentDossierModal: React.FC<AgentDossierModalProps> = ({
  jobId,
  agentId,
  onClose,
  onSelectAgent,
}) => {
  const [activeTab, setActiveTab] = useState<'overview' | 'household' | 'risks' | 'behavior' | 'memories' | 'decisions'>('overview');

  const { data: dossier, isLoading, error } = useQuery<AgentDossierResponse>({
    queryKey: ['agentDossier', jobId, agentId],
    queryFn: () => {
      if (agentId === null) throw new Error('No agent selected');
      return api.getAgentDossier(jobId, agentId);
    },
    enabled: agentId !== null && !!jobId,
  });

  if (agentId === null) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 backdrop-blur-xs p-4 overflow-y-auto">
      <div className="relative w-full max-w-4xl max-h-[90vh] bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 bg-slate-50/80 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-blue-500/20">
              <User className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-bold text-slate-900 text-base">Resident Dossier #{agentId}</h3>
                {dossier && (
                  <span
                    className={`text-xs px-2 py-0.5 font-bold rounded-full border ${
                      STATE_COLORS[dossier.state_history.current_state]?.bg || 'bg-slate-100'
                    } ${STATE_COLORS[dossier.state_history.current_state]?.text || 'text-slate-700'} ${
                      STATE_COLORS[dossier.state_history.current_state]?.border || 'border-slate-200'
                    }`}
                  >
                    State: {dossier.state_history.current_state}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500">
                Run: <span className="font-mono font-medium">{jobId}</span>
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-200/60 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tab Navigation */}
        <div className="px-6 border-b border-slate-200 bg-white flex gap-2 overflow-x-auto text-xs font-medium">
          {[
            { id: 'overview', label: 'Overview & Bio', icon: Sparkles },
            { id: 'household', label: 'Demographics & Household', icon: Home },
            { id: 'risks', label: 'Clinical & Risk Profile', icon: HeartPulse },
            { id: 'behavior', label: 'Behavioral Mind', icon: Brain },
            {
              id: 'memories',
              label: `Episodic Memories (${dossier?.memory_log?.length || 0})`,
              icon: Clock,
            },
            {
              id: 'decisions',
              label: `Decision Log (${dossier?.decision_log?.length || 0})`,
              icon: Activity,
            },
          ].map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`flex items-center gap-1.5 py-3 px-3 border-b-2 transition whitespace-nowrap ${
                  active
                    ? 'border-blue-600 text-blue-600 font-semibold'
                    : 'border-transparent text-slate-600 hover:text-slate-900 hover:border-slate-300'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${active ? 'text-blue-600' : 'text-slate-400'}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* Body Content */}
        <div className="flex-1 overflow-y-auto p-6 bg-slate-50/50">
          {isLoading ? (
            <div className="py-20 flex flex-col items-center justify-center text-slate-400 gap-3">
              <div className="w-8 h-8 border-3 border-blue-600 border-t-transparent rounded-full animate-spin" />
              <p className="text-xs font-medium">Retrieving verified agent record from population arrays...</p>
            </div>
          ) : error || !dossier ? (
            <div className="py-16 text-center text-rose-600 space-y-2">
              <AlertTriangle className="w-8 h-8 mx-auto" />
              <p className="font-semibold text-sm">Failed to load agent dossier</p>
              <p className="text-xs text-slate-500 font-mono">{(error as Error)?.message || 'Record not found'}</p>
            </div>
          ) : (
            <div className="space-y-6">
              {/* TAB 1: OVERVIEW & BIO */}
              {activeTab === 'overview' && (
                <div className="space-y-6">
                  {/* Narrative Bio */}
                  <div className="bg-gradient-to-r from-blue-50/80 to-indigo-50/80 border border-blue-200/80 rounded-xl p-4 space-y-2">
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-blue-800">
                      <Sparkles className="w-4 h-4 text-blue-600" />
                      Agent Narrative Biography
                    </div>
                    <p className="text-sm text-slate-800 leading-relaxed font-sans">
                      {dossier.narrative_bio}
                    </p>
                  </div>

                  {/* High Level Metrics Grid */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs">
                      <span className="text-[11px] font-medium text-slate-500 block">Age & Sex</span>
                      <span className="text-base font-bold text-slate-900">
                        {dossier.demographics.age}y &bull; {dossier.demographics.sex}
                      </span>
                    </div>
                    <div className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs">
                      <span className="text-[11px] font-medium text-slate-500 block">Area Sector</span>
                      <span className="text-base font-bold text-slate-900 font-mono">
                        {dossier.demographics.area_id}
                      </span>
                    </div>
                    <div className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs">
                      <span className="text-[11px] font-medium text-slate-500 block">Household Role</span>
                      <span className="text-sm font-bold text-slate-900 truncate block">
                        {dossier.demographics.household_role}
                      </span>
                    </div>
                    <div className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs">
                      <span className="text-[11px] font-medium text-slate-500 block">Household Size</span>
                      <span className="text-base font-bold text-slate-900">
                        {dossier.household.size} residents
                      </span>
                    </div>
                  </div>

                  {/* Active Clinical & Behavioral Status */}
                  <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-3">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                      <Activity className="w-3.5 h-3.5 text-blue-600" />
                      Active Infection & Health Status
                    </h4>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 flex justify-between items-center">
                        <span className="text-slate-600">Ever Infected</span>
                        <span className={`font-bold ${dossier.state_history.ever_infected ? 'text-rose-600' : 'text-slate-700'}`}>
                          {dossier.state_history.ever_infected ? 'Yes' : 'No'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 flex justify-between items-center">
                        <span className="text-slate-600">Currently Isolating</span>
                        <span className={`font-bold ${dossier.state_history.is_isolating ? 'text-amber-600' : 'text-slate-700'}`}>
                          {dossier.state_history.is_isolating ? 'Active' : 'No'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 flex justify-between items-center">
                        <span className="text-slate-600">Mask Adherent</span>
                        <span className={`font-bold ${dossier.state_history.is_masking ? 'text-emerald-600' : 'text-slate-700'}`}>
                          {dossier.state_history.is_masking ? 'Masked' : 'None'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100 flex justify-between items-center">
                        <span className="text-slate-600">Dwell Remaining</span>
                        <span className="font-mono font-bold text-slate-800">
                          {dossier.state_history.dwell_remaining_days} days
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 2: HOUSEHOLD & DEMOGRAPHICS */}
              {activeTab === 'household' && (
                <div className="space-y-6">
                  {/* Household Co-residents Table */}
                  <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-3">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                        <Users className="w-3.5 h-3.5 text-indigo-600" />
                        Household Co-residents (HH #{dossier.household.household_id})
                      </h4>
                      <span className="text-xs text-slate-500 font-medium">
                        {dossier.household.members.length} members sharing residence
                      </span>
                    </div>

                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs border-collapse">
                        <thead>
                          <tr className="border-b border-slate-200 bg-slate-50/80 text-slate-500 uppercase font-semibold text-[10px]">
                            <th className="py-2 px-3">Agent</th>
                            <th className="py-2 px-3">Age</th>
                            <th className="py-2 px-3">Sex</th>
                            <th className="py-2 px-3">Household Role</th>
                            <th className="py-2 px-3">Current State</th>
                            <th className="py-2 px-3 text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 font-sans">
                          {dossier.household.members.map((m) => {
                            const isSelf = m.agent_id === dossier.agent_id;
                            const st = STATE_COLORS[m.current_state] || { bg: 'bg-slate-100', text: 'text-slate-700', border: 'border-slate-200' };
                            return (
                              <tr key={m.agent_id} className={`hover:bg-slate-50/80 ${isSelf ? 'bg-blue-50/30' : ''}`}>
                                <td className="py-2.5 px-3 font-mono font-bold text-slate-800">
                                  #{m.agent_id} {isSelf && <span className="text-[10px] text-blue-600 font-sans ml-1">(This Agent)</span>}
                                </td>
                                <td className="py-2.5 px-3 text-slate-700">{m.age}</td>
                                <td className="py-2.5 px-3 text-slate-700">{m.sex}</td>
                                <td className="py-2.5 px-3 text-slate-700 font-medium">{m.role}</td>
                                <td className="py-2.5 px-3">
                                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${st.bg} ${st.text} ${st.border}`}>
                                    {m.current_state}
                                  </span>
                                </td>
                                <td className="py-2.5 px-3 text-right">
                                  {!isSelf && onSelectAgent && (
                                    <button
                                      onClick={() => onSelectAgent(m.agent_id)}
                                      className="inline-flex items-center gap-1 text-[11px] text-blue-600 hover:text-blue-800 font-medium hover:underline"
                                    >
                                      Inspect <ExternalLink className="w-3 h-3" />
                                    </button>
                                  )}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Routine & Venues */}
                  <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-3">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                      <Briefcase className="w-3.5 h-3.5 text-blue-600" />
                      Daily Venues & Routine Template
                    </h4>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                      <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                        <span className="text-slate-500 block text-[11px]">Routine Pattern</span>
                        <span className="font-bold text-slate-800 text-sm">{dossier.routine.routine_template}</span>
                      </div>
                      <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                        <span className="text-slate-500 block text-[11px]">Workplace ID</span>
                        <span className="font-mono font-bold text-slate-800 text-sm">
                          {dossier.routine.workplace_id >= 0 ? `#${dossier.routine.workplace_id}` : 'None'}
                        </span>
                      </div>
                      <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                        <span className="text-slate-500 block text-[11px]">School ID</span>
                        <span className="font-mono font-bold text-slate-800 text-sm">
                          {dossier.routine.school_id >= 0 ? `#${dossier.routine.school_id}` : 'None'}
                        </span>
                      </div>
                      <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                        <span className="text-slate-500 block text-[11px]">Commute Destination</span>
                        <span className="font-mono font-bold text-slate-800 text-sm">{dossier.routine.commute_area}</span>
                      </div>
                      <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                        <span className="text-slate-500 block text-[11px]">Remote / WFH Capable</span>
                        <span className={`font-bold text-sm ${dossier.routine.wfh_possible ? 'text-emerald-700' : 'text-slate-700'}`}>
                          {dossier.routine.wfh_possible ? 'Yes (Can WFH)' : 'No (In-person)'}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 3: CLINICAL & RISK PROFILE */}
              {activeTab === 'risks' && (
                <div className="space-y-6">
                  <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-4">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                      <HeartPulse className="w-3.5 h-3.5 text-rose-600" />
                      Epidemiological & Transmission Factors
                    </h4>

                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs">
                      <div className="p-3 bg-slate-50 rounded-xl border border-slate-100">
                        <span className="text-slate-500 text-[11px] block">Overdispersion Factor (k)</span>
                        <span className="text-lg font-mono font-bold text-slate-900">
                          {dossier.risk_factors.individual_k.toFixed(3)}
                        </span>
                        <p className="text-[10px] text-slate-400 mt-1">Individual transmission multiplier</p>
                      </div>

                      <div className="p-3 bg-slate-50 rounded-xl border border-slate-100">
                        <span className="text-slate-500 text-[11px] block">Susceptibility Multiplier</span>
                        <span className="text-lg font-mono font-bold text-slate-900">
                          {dossier.risk_factors.susceptibility_mult.toFixed(2)}x
                        </span>
                        <p className="text-[10px] text-slate-400 mt-1">Age & biological susceptibility</p>
                      </div>

                      <div className="p-3 bg-slate-50 rounded-xl border border-slate-100">
                        <span className="text-slate-500 text-[11px] block">Hospitalization Severity Odds</span>
                        <span className="text-lg font-mono font-bold text-slate-900">
                          {dossier.risk_factors.severity_odds.toFixed(2)}x
                        </span>
                        <p className="text-[10px] text-slate-400 mt-1">Clinical progression likelihood</p>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs pt-2 border-t border-slate-100">
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-slate-500 block text-[10px]">Caregiver Duty</span>
                        <span className="font-bold text-slate-800">{dossier.risk_factors.caregiver ? 'Yes' : 'No'}</span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-slate-500 block text-[10px]">Self Care Index</span>
                        <span className="font-mono font-bold text-slate-800">
                          {(dossier.risk_factors.self_care * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-slate-500 block text-[10px]">Social Support</span>
                        <span className="font-mono font-bold text-slate-800">
                          {(dossier.risk_factors.support * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-slate-500 block text-[10px]">Alt Care Access</span>
                        <span className="font-mono font-bold text-slate-800">
                          {(dossier.risk_factors.alt_care_access * 100).toFixed(0)}%
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 4: BEHAVIORAL MIND */}
              {activeTab === 'behavior' && (
                <div className="space-y-6">
                  <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-4">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                      <Brain className="w-3.5 h-3.5 text-purple-600" />
                      Behavioral Baseline Traits & Financial Security
                    </h4>

                    {/* Trait Bars */}
                    <div className="space-y-3">
                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-slate-700">Compliance Propensity</span>
                          <span className="font-mono font-bold text-blue-600">
                            {(dossier.traits.compliance * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-blue-600 rounded-full"
                            style={{ width: `${Math.round(dossier.traits.compliance * 100)}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-slate-700">Trust in Public Health Authority</span>
                          <span className="font-mono font-bold text-emerald-600">
                            {(dossier.traits.trust * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-emerald-500 rounded-full"
                            style={{ width: `${Math.round(dossier.traits.trust * 100)}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-slate-700">Risk Tolerance</span>
                          <span className="font-mono font-bold text-amber-600">
                            {(dossier.traits.risk_tolerance * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-amber-500 rounded-full"
                            style={{ width: `${Math.round(dossier.traits.risk_tolerance * 100)}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-slate-700">Rumor / Misinformation Susceptibility</span>
                          <span className="font-mono font-bold text-rose-600">
                            {(dossier.traits.rumor_susceptibility * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
                          <div
                            className="h-full bg-rose-500 rounded-full"
                            style={{ width: `${Math.round(dossier.traits.rumor_susceptibility * 100)}%` }}
                          />
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3 pt-3 border-t border-slate-100 text-xs">
                      <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                        <span className="text-slate-500 block text-[11px]">Socioeconomic Bracket</span>
                        <span className="font-bold text-slate-800 text-sm">{dossier.traits.income_band} Income</span>
                      </div>
                      <div className="p-3 bg-slate-50 rounded-lg border border-slate-100">
                        <span className="text-slate-500 block text-[11px]">Financial Buffer</span>
                        <span className="font-mono font-bold text-slate-800 text-sm">
                          {(dossier.traits.financial_buffer * 100).toFixed(0)}% cushion
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 5: EPISODIC MEMORIES */}
              {activeTab === 'memories' && (
                <div className="space-y-4">
                  <div className="flex justify-between items-center">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5 text-blue-600" />
                      Agent Memory Store Timeline
                    </h4>
                    <span className="text-xs text-slate-400 font-mono">
                      {dossier.memory_log.length} stored memories
                    </span>
                  </div>

                  {dossier.memory_log.length === 0 ? (
                    <div className="bg-white p-8 rounded-xl border border-slate-200 text-center text-slate-400 text-xs">
                      No episodic memories recorded for this agent during the simulation horizon.
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {dossier.memory_log.map((m, idx) => (
                        <div
                          key={idx}
                          className="bg-white p-3 rounded-xl border border-slate-200 shadow-2xs flex items-start gap-3"
                        >
                          <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-blue-50 text-blue-700 border border-blue-200 shrink-0">
                            Day {m.day}
                          </span>
                          <div className="flex-1 text-xs">
                            <span className="font-bold text-slate-800 mr-2 uppercase text-[10px] tracking-wider">
                              {m.event_type}
                            </span>
                            <span className="text-slate-600">{m.summary}</span>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* TAB 6: DECISION LOG */}
              {activeTab === 'decisions' && (
                <div className="space-y-4">
                  <div className="flex justify-between items-center">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
                      <Activity className="w-3.5 h-3.5 text-purple-600" />
                      Discrete Decision Audit Trail (Disk JSONL)
                    </h4>
                    <span className="text-xs text-slate-400 font-mono">
                      {dossier.decision_log.length} decision queries
                    </span>
                  </div>

                  {dossier.decision_log.length === 0 ? (
                    <div className="bg-white p-8 rounded-xl border border-slate-200 text-center text-slate-400 text-xs">
                      No explicit daily decisions triggered for this agent. (Agent operated under standard daily routine or deterministic policies).
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {dossier.decision_log.map((dec, idx) => (
                        <div
                          key={idx}
                          className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-2 text-xs"
                        >
                          <div className="flex justify-between items-center">
                            <div className="flex items-center gap-2">
                              <span className="font-mono font-bold px-2 py-0.5 rounded bg-purple-50 text-purple-700 border border-purple-200 text-[10px]">
                                Day {dec.day}
                              </span>
                              <span className="font-semibold text-slate-800">{dec.trigger}</span>
                            </div>
                            <span className="font-mono text-[10px] text-slate-400">
                              Backend: <span className="font-bold text-slate-700">{dec.backend}</span>
                            </span>
                          </div>

                          <p className="text-slate-700 text-xs italic bg-slate-50 p-2.5 rounded-lg border border-slate-100">
                            &ldquo;{dec.question}&rdquo;
                          </p>

                          <div className="flex items-center justify-between pt-1">
                            <span className="text-[11px] text-slate-500 font-medium">
                              Chosen Action:
                            </span>
                            <span className="font-bold text-indigo-700 px-2 py-0.5 rounded bg-indigo-50 border border-indigo-200">
                              {dec.sampled_action}
                            </span>
                          </div>

                          {dec.option_probabilities && Object.keys(dec.option_probabilities).length > 0 && (
                            <div className="space-y-1 pt-1">
                              <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
                                Model Evaluated Probabilities
                              </span>
                              <div className="grid grid-cols-2 gap-2 text-[10px] font-mono">
                                {Object.entries(dec.option_probabilities).map(([opt, prob]) => (
                                  <div
                                    key={opt}
                                    className="flex justify-between items-center bg-slate-50 px-2 py-1 rounded border border-slate-100"
                                  >
                                    <span className="truncate mr-2">{opt}</span>
                                    <span className="font-bold">{((prob as number) * 100).toFixed(1)}%</span>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-slate-200 bg-white flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg transition"
          >
            Close Dossier
          </button>
        </div>
      </div>
    </div>
  );
};
