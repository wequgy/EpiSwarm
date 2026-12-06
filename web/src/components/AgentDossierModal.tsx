import React, { useState } from 'react';
import { createPortal } from 'react-dom';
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
  S: { bg: 'bg-[#F1F5F9]', text: 'text-[#265A49]', border: 'border-[#E2E8F0]' },
  E: { bg: 'bg-[#F1F5F9]', text: 'text-[#9E6A12]', border: 'border-[#E2E8F0]' },
  I: { bg: 'bg-[#F1F5F9]', text: 'text-[#C24150]', border: 'border-[#E2E8F0]' },
  I_symp: { bg: 'bg-[#E6E4F0]', text: 'text-[#C24150]', border: 'border-[#E2E8F0]' },
  I_asymp: { bg: 'bg-orange-50', text: 'text-orange-700', border: 'border-orange-200' },
  H: { bg: 'bg-[#34D399]/15', text: 'text-[#1E7A60]', border: 'border-[#34D399]/30' },
  ICU: { bg: 'bg-[#E6E4F0]', text: 'text-[#C24150]', border: 'border-red-400' },
  R: { bg: 'bg-[#F1F5F9]', text: 'text-[#1E7A60]', border: 'border-[#E2E8F0]' },
  D: { bg: 'bg-[#F1F5F9]', text: 'text-[#0F172A]', border: 'border-[#E2E8F0]' },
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

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/50 backdrop-blur-xs p-4 overflow-y-auto">
      <div className="relative w-full max-w-4xl max-h-[85vh] bg-white/95 rounded-2xl shadow-2xl border border-[#E2E8F0] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-6 py-4 border-b border-[#E2E8F0] bg-[#F1F5F9] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-[#0F5C4D] flex items-center justify-center text-white shadow-md ">
              <User className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h3 className="font-bold text-[#0F172A] text-base">Resident Dossier #{agentId}</h3>
                {dossier && (
                  <span
                    className={`text-xs px-2 py-0.5 font-bold rounded-full border ${
                      STATE_COLORS[dossier.state_history.current_state]?.bg || 'bg-[#F1F5F9]'
                    } ${STATE_COLORS[dossier.state_history.current_state]?.text || 'text-[#0F172A]'} ${
                      STATE_COLORS[dossier.state_history.current_state]?.border || 'border-[#E2E8F0]'
                    }`}
                  >
                    State: {dossier.state_history.current_state}
                  </span>
                )}
              </div>
              <p className="text-xs text-[#64748B]">
                Run: <span className="font-mono font-medium">{jobId}</span>
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-[#64748B] hover:text-[#0F172A] hover:bg-[#F1F5F9]/60 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Tab Navigation */}
        <div className="px-6 border-b border-[#E2E8F0] bg-white/95 flex flex-wrap gap-1.5 text-xs font-medium">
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
                    ? 'border-blue-600 text-[#2563EB] font-semibold'
                    : 'border-transparent text-[#64748B] hover:text-[#0F172A] hover:border-[#E2E8F0]'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${active ? 'text-[#2563EB]' : 'text-[#64748B]'}`} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        {/* Body Content */}
        <div className="flex-1 overflow-y-auto p-6 bg-white/95">
          {isLoading ? (
            <div className="py-20 flex flex-col items-center justify-center text-[#64748B] gap-3">
              <div className="w-8 h-8 border-3 border-blue-600 border-t-transparent rounded-full animate-spin" />
              <p className="text-xs font-medium">Retrieving verified agent record from population arrays...</p>
            </div>
          ) : error || !dossier ? (
            <div className="py-16 text-center text-rose-600 space-y-2">
              <AlertTriangle className="w-8 h-8 mx-auto" />
              <p className="font-semibold text-sm">Failed to load agent dossier</p>
              <p className="text-xs text-[#64748B] font-mono">{(error as Error)?.message || 'Record not found'}</p>
            </div>
          ) : (
            <div className="space-y-6">
              {/* TAB 1: OVERVIEW & BIO */}
              {activeTab === 'overview' && (
                <div className="space-y-6">
                  {/* Narrative Bio */}
                  <div className="bg-gradient-to-r from-blue-50/80 to-[#ECF5F2]/80 border border-[#E2E8F0] rounded-xl p-4 space-y-2">
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[#265A49]">
                      <Sparkles className="w-4 h-4 text-[#2563EB]" />
                      Agent Narrative Biography
                    </div>
                    <p className="text-sm text-[#0F172A] leading-relaxed font-sans">
                      {dossier.narrative_bio}
                    </p>
                  </div>

                  {/* High Level Metrics Grid */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="bg-white/95 p-3 rounded-xl border border-[#E2E8F0] shadow-2xs">
                      <span className="text-[11px] font-medium text-[#64748B] block">Age & Sex</span>
                      <span className="text-base font-bold text-[#0F172A]">
                        {dossier.demographics.age}y &bull; {dossier.demographics.sex}
                      </span>
                    </div>
                    <div className="bg-white/95 p-3 rounded-xl border border-[#E2E8F0] shadow-2xs">
                      <span className="text-[11px] font-medium text-[#64748B] block">Area Sector</span>
                      <span className="text-base font-bold text-[#0F172A] font-mono">
                        {dossier.demographics.area_id}
                      </span>
                    </div>
                    <div className="bg-white/95 p-3 rounded-xl border border-[#E2E8F0] shadow-2xs">
                      <span className="text-[11px] font-medium text-[#64748B] block">Household Role</span>
                      <span className="text-sm font-bold text-[#0F172A] truncate block">
                        {dossier.demographics.household_role}
                      </span>
                    </div>
                    <div className="bg-white/95 p-3 rounded-xl border border-[#E2E8F0] shadow-2xs">
                      <span className="text-[11px] font-medium text-[#64748B] block">Household Size</span>
                      <span className="text-base font-bold text-[#0F172A]">
                        {dossier.household.size} residents
                      </span>
                    </div>
                  </div>

                  {/* Active Clinical & Behavioral Status */}
                  <div className="bg-white/95 p-4 rounded-xl border border-[#E2E8F0] shadow-2xs space-y-3">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                      <Activity className="w-3.5 h-3.5 text-[#2563EB]" />
                      Active Infection & Health Status
                    </h4>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                      <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] flex justify-between items-center">
                        <span className="text-[#64748B]">Ever Infected</span>
                        <span className={`font-bold ${dossier.state_history.ever_infected ? 'text-rose-600' : 'text-[#0F172A]'}`}>
                          {dossier.state_history.ever_infected ? 'Yes' : 'No'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] flex justify-between items-center">
                        <span className="text-[#64748B]">Currently Isolating</span>
                        <span className={`font-bold ${dossier.state_history.is_isolating ? 'text-amber-600' : 'text-[#0F172A]'}`}>
                          {dossier.state_history.is_isolating ? 'Active' : 'No'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] flex justify-between items-center">
                        <span className="text-[#64748B]">Mask Adherent</span>
                        <span className={`font-bold ${dossier.state_history.is_masking ? 'text-emerald-600' : 'text-[#0F172A]'}`}>
                          {dossier.state_history.is_masking ? 'Masked' : 'None'}
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0] flex justify-between items-center">
                        <span className="text-[#64748B]">Dwell Remaining</span>
                        <span className="font-mono font-bold text-[#0F172A]">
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
                  <div className="bg-white/95 p-4 rounded-xl border border-[#E2E8F0] shadow-2xs space-y-3">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                        <Users className="w-3.5 h-3.5 text-[#0F5C4D]" />
                        Household Co-residents (HH #{dossier.household.household_id})
                      </h4>
                      <span className="text-xs text-[#64748B] font-medium">
                        {dossier.household.members.length} members sharing residence
                      </span>
                    </div>

                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs border-collapse">
                        <thead>
                          <tr className="border-b border-[#E2E8F0] bg-[#F1F5F9] text-[#64748B] uppercase font-semibold text-[10px]">
                            <th className="py-2 px-3">Agent</th>
                            <th className="py-2 px-3">Age</th>
                            <th className="py-2 px-3">Sex</th>
                            <th className="py-2 px-3">Household Role</th>
                            <th className="py-2 px-3">Current State</th>
                            <th className="py-2 px-3 text-right">Action</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#E5EDE6] font-sans">
                          {dossier.household.members.map((m) => {
                            const isSelf = m.agent_id === dossier.agent_id;
                            const st = STATE_COLORS[m.current_state] || { bg: 'bg-[#F1F5F9]', text: 'text-[#0F172A]', border: 'border-[#E2E8F0]' };
                            return (
                              <tr key={m.agent_id} className={`hover:bg-[#F1F5F9] ${isSelf ? 'bg-[#F1F5F9]' : ''}`}>
                                <td className="py-2.5 px-3 font-mono font-bold text-[#0F172A]">
                                  #{m.agent_id} {isSelf && <span className="text-[10px] text-[#2563EB] font-sans ml-1">(This Agent)</span>}
                                </td>
                                <td className="py-2.5 px-3 text-[#0F172A]">{m.age}</td>
                                <td className="py-2.5 px-3 text-[#0F172A]">{m.sex}</td>
                                <td className="py-2.5 px-3 text-[#0F172A] font-medium">{m.role}</td>
                                <td className="py-2.5 px-3">
                                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${st.bg} ${st.text} ${st.border}`}>
                                    {m.current_state}
                                  </span>
                                </td>
                                <td className="py-2.5 px-3 text-right">
                                  {!isSelf && onSelectAgent && (
                                    <button
                                      onClick={() => onSelectAgent(m.agent_id)}
                                      className="inline-flex items-center gap-1 text-[11px] text-[#2563EB] hover:text-[#265A49] font-medium hover:underline"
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
                  <div className="bg-white/95 p-4 rounded-xl border border-[#E2E8F0] shadow-2xs space-y-3">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                      <Briefcase className="w-3.5 h-3.5 text-[#2563EB]" />
                      Daily Venues & Routine Template
                    </h4>
                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                      <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[11px]">Routine Pattern</span>
                        <span className="font-bold text-[#0F172A] text-sm">{dossier.routine.routine_template}</span>
                      </div>
                      <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[11px]">Workplace ID</span>
                        <span className="font-mono font-bold text-[#0F172A] text-sm">
                          {dossier.routine.workplace_id >= 0 ? `#${dossier.routine.workplace_id}` : 'None'}
                        </span>
                      </div>
                      <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[11px]">School ID</span>
                        <span className="font-mono font-bold text-[#0F172A] text-sm">
                          {dossier.routine.school_id >= 0 ? `#${dossier.routine.school_id}` : 'None'}
                        </span>
                      </div>
                      <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[11px]">Commute Destination</span>
                        <span className="font-mono font-bold text-[#0F172A] text-sm">{dossier.routine.commute_area}</span>
                      </div>
                      <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[11px]">Remote / WFH Capable</span>
                        <span className={`font-bold text-sm ${dossier.routine.wfh_possible ? 'text-[#1E7A60]' : 'text-[#0F172A]'}`}>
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
                  <div className="bg-white/95 p-4 rounded-xl border border-[#E2E8F0] shadow-2xs space-y-4">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                      <HeartPulse className="w-3.5 h-3.5 text-rose-600" />
                      Epidemiological & Transmission Factors
                    </h4>

                    <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 text-xs">
                      <div className="p-3 bg-[#F8FAFC] rounded-xl border border-[#E2E8F0]">
                        <span className="text-[#64748B] text-[11px] block">Overdispersion Factor (k)</span>
                        <span className="text-lg font-mono font-bold text-[#0F172A]">
                          {dossier.risk_factors.individual_k.toFixed(3)}
                        </span>
                        <p className="text-[10px] text-[#64748B] mt-1">Individual transmission multiplier</p>
                      </div>

                      <div className="p-3 bg-[#F8FAFC] rounded-xl border border-[#E2E8F0]">
                        <span className="text-[#64748B] text-[11px] block">Susceptibility Multiplier</span>
                        <span className="text-lg font-mono font-bold text-[#0F172A]">
                          {dossier.risk_factors.susceptibility_mult.toFixed(2)}x
                        </span>
                        <p className="text-[10px] text-[#64748B] mt-1">Age & biological susceptibility</p>
                      </div>

                      <div className="p-3 bg-[#F8FAFC] rounded-xl border border-[#E2E8F0]">
                        <span className="text-[#64748B] text-[11px] block">Hospitalization Severity Odds</span>
                        <span className="text-lg font-mono font-bold text-[#0F172A]">
                          {dossier.risk_factors.severity_odds.toFixed(2)}x
                        </span>
                        <p className="text-[10px] text-[#64748B] mt-1">Clinical progression likelihood</p>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs pt-2 border-t border-[#E2E8F0]">
                      <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[10px]">Caregiver Duty</span>
                        <span className="font-bold text-[#0F172A]">{dossier.risk_factors.caregiver ? 'Yes' : 'No'}</span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[10px]">Self Care Index</span>
                        <span className="font-mono font-bold text-[#0F172A]">
                          {(dossier.risk_factors.self_care * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[10px]">Social Support</span>
                        <span className="font-mono font-bold text-[#0F172A]">
                          {(dossier.risk_factors.support * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="p-2.5 rounded-lg bg-[#F8FAFC] border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[10px]">Alt Care Access</span>
                        <span className="font-mono font-bold text-[#0F172A]">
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
                  <div className="bg-white/95 p-4 rounded-xl border border-[#E2E8F0] shadow-2xs space-y-4">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                      <Brain className="w-3.5 h-3.5 text-[#0F5C4D]" />
                      Behavioral Baseline Traits & Financial Security
                    </h4>

                    {/* Trait Bars */}
                    <div className="space-y-3">
                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-[#0F172A]">Compliance Propensity</span>
                          <span className="font-mono font-bold text-[#2563EB]">
                            {(dossier.traits.compliance * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-[#F1F5F9] rounded-full overflow-hidden">
                          <div
                            className="h-full bg-blue-600 rounded-full"
                            style={{ width: `${Math.round(dossier.traits.compliance * 100)}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-[#0F172A]">Trust in Public Health Authority</span>
                          <span className="font-mono font-bold text-emerald-600">
                            {(dossier.traits.trust * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-[#F1F5F9] rounded-full overflow-hidden">
                          <div
                            className="h-full bg-[#F1F5F9]0 rounded-full"
                            style={{ width: `${Math.round(dossier.traits.trust * 100)}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-[#0F172A]">Risk Tolerance</span>
                          <span className="font-mono font-bold text-amber-600">
                            {(dossier.traits.risk_tolerance * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-[#F1F5F9] rounded-full overflow-hidden">
                          <div
                            className="h-full bg-[#F1F5F9]0 rounded-full"
                            style={{ width: `${Math.round(dossier.traits.risk_tolerance * 100)}%` }}
                          />
                        </div>
                      </div>

                      <div>
                        <div className="flex justify-between text-xs mb-1">
                          <span className="font-medium text-[#0F172A]">Rumor / Misinformation Susceptibility</span>
                          <span className="font-mono font-bold text-rose-600">
                            {(dossier.traits.rumor_susceptibility * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="w-full h-2 bg-[#F1F5F9] rounded-full overflow-hidden">
                          <div
                            className="h-full bg-[#F1F5F9]0 rounded-full"
                            style={{ width: `${Math.round(dossier.traits.rumor_susceptibility * 100)}%` }}
                          />
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3 pt-3 border-t border-[#E2E8F0] text-xs">
                      <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[11px]">Socioeconomic Bracket</span>
                        <span className="font-bold text-[#0F172A] text-sm">{dossier.traits.income_band} Income</span>
                      </div>
                      <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#E2E8F0]">
                        <span className="text-[#64748B] block text-[11px]">Financial Buffer</span>
                        <span className="font-mono font-bold text-[#0F172A] text-sm">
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
                    <h4 className="text-xs font-bold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                      <Clock className="w-3.5 h-3.5 text-[#2563EB]" />
                      Agent Memory Store Timeline
                    </h4>
                    <span className="text-xs text-[#64748B] font-mono">
                      {dossier.memory_log.length} stored memories
                    </span>
                  </div>

                  {dossier.memory_log.length === 0 ? (
                    <div className="bg-white/95 p-8 rounded-xl border border-[#E2E8F0] text-center text-[#64748B] text-xs">
                      No episodic memories recorded for this agent during the simulation horizon.
                    </div>
                  ) : (
                    <div className="space-y-2">
                      {dossier.memory_log.map((m, idx) => (
                        <div
                          key={idx}
                          className="bg-white/95 p-3 rounded-xl border border-[#E2E8F0] shadow-2xs flex items-start gap-3"
                        >
                          <span className="text-[10px] font-mono font-bold px-2 py-0.5 rounded bg-[#F1F5F9] text-[#265A49] border border-[#E2E8F0] shrink-0">
                            Day {m.day}
                          </span>
                          <div className="flex-1 text-xs">
                            <span className="font-bold text-[#0F172A] mr-2 uppercase text-[10px] tracking-wider">
                              {m.event_type}
                            </span>
                            <span className="text-[#64748B]">{m.summary}</span>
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
                    <h4 className="text-xs font-bold uppercase tracking-wider text-[#0F172A] flex items-center gap-1.5">
                      <Activity className="w-3.5 h-3.5 text-[#0F5C4D]" />
                      Discrete Decision Audit Trail (Disk JSONL)
                    </h4>
                    <span className="text-xs text-[#64748B] font-mono">
                      {dossier.decision_log.length} decision queries
                    </span>
                  </div>

                  {dossier.decision_log.length === 0 ? (
                    <div className="bg-white/95 p-8 rounded-xl border border-[#E2E8F0] text-center text-[#64748B] text-xs">
                      No explicit daily decisions triggered for this agent. (Agent operated under standard daily routine or deterministic policies).
                    </div>
                  ) : (
                    <div className="space-y-3">
                      {dossier.decision_log.map((dec, idx) => (
                        <div
                          key={idx}
                          className="bg-white/95 p-4 rounded-xl border border-[#E2E8F0] shadow-2xs space-y-2 text-xs"
                        >
                          <div className="flex justify-between items-center">
                            <div className="flex items-center gap-2">
                              <span className="font-mono font-bold px-2 py-0.5 rounded bg-[#EFF6FF] text-[#1E7A60] border border-[#34D399]/30 text-[10px]">
                                Day {dec.day}
                              </span>
                              <span className="font-semibold text-[#0F172A]">{dec.trigger}</span>
                            </div>
                            <span className="font-mono text-[10px] text-[#64748B]">
                              Backend: <span className="font-bold text-[#0F172A]">{dec.backend}</span>
                            </span>
                          </div>

                          <p className="text-[#0F172A] text-xs italic bg-[#F8FAFC] p-2.5 rounded-lg border border-[#E2E8F0]">
                            &ldquo;{dec.question}&rdquo;
                          </p>

                          <div className="flex items-center justify-between pt-1">
                            <span className="text-[11px] text-[#64748B] font-medium">
                              Chosen Action:
                            </span>
                            <span className="font-bold text-[#1E7A60] px-2 py-0.5 rounded bg-[#34D399]/15 border border-[#34D399]/30">
                              {dec.sampled_action}
                            </span>
                          </div>

                          {dec.option_probabilities && Object.keys(dec.option_probabilities).length > 0 && (
                            <div className="space-y-1 pt-1">
                              <span className="text-[10px] font-semibold text-[#64748B] uppercase tracking-wider">
                                Model Evaluated Probabilities
                              </span>
                              <div className="grid grid-cols-2 gap-2 text-[10px] font-mono">
                                {Object.entries(dec.option_probabilities).map(([opt, prob]) => (
                                  <div
                                    key={opt}
                                    className="flex justify-between items-center bg-[#F8FAFC] px-2 py-1 rounded border border-[#E2E8F0]"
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
        <div className="px-6 py-3 border-t border-[#E2E8F0] bg-white/95 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 bg-[#F1F5F9] hover:bg-[#E2E8F0] text-[#0F172A] text-xs font-semibold rounded-lg transition"
          >
            Close Dossier
          </button>
        </div>
      </div>
    </div>,
    document.body
  );
};
