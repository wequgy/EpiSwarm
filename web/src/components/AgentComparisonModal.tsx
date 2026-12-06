import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { AgentDossierResponse } from '../api/types';
import { X, GitCompare, User, AlertTriangle } from 'lucide-react';

interface AgentComparisonModalProps {
  jobId: string;
  agentIdA: number;
  agentIdB: number;
  onClose: () => void;
}

export const AgentComparisonModal: React.FC<AgentComparisonModalProps> = ({
  jobId,
  agentIdA,
  agentIdB,
  onClose,
}) => {
  const queryA = useQuery<AgentDossierResponse>({
    queryKey: ['agentDossier', jobId, agentIdA],
    queryFn: () => api.getAgentDossier(jobId, agentIdA),
  });

  const queryB = useQuery<AgentDossierResponse>({
    queryKey: ['agentDossier', jobId, agentIdB],
    queryFn: () => api.getAgentDossier(jobId, agentIdB),
  });

  const isLoading = queryA.isLoading || queryB.isLoading;
  const isError = queryA.isError || queryB.isError;
  const dosA = queryA.data;
  const dosB = queryB.data;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 backdrop-blur-xs p-4 overflow-y-auto">
      <div className="relative w-full max-w-4xl max-h-[90vh] bg-white/95 rounded-2xl shadow-2xl border border-[#E2E8F0] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-6 py-4 border-b border-[#E2E8F0] bg-[#F1F5F9] flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-[#0F5C4D] to-[#0F5C4D] flex items-center justify-center text-[#0F172A] shadow-md shadow-[#0F5C4D]/20">
              <GitCompare className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-bold text-[#0F172A] text-base">
                Side-by-Side Resident Comparison
              </h3>
              <p className="text-xs text-[#64748B]">
                Comparing Agent <span className="font-mono font-bold text-[#0F172A]">#{agentIdA}</span> vs{' '}
                <span className="font-mono font-bold text-[#0F172A]">#{agentIdB}</span> &bull; Run{' '}
                <span className="font-mono">{jobId}</span>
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

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6 bg-white/95">
          {isLoading ? (
            <div className="py-20 flex flex-col items-center justify-center text-[#64748B] gap-3">
              <div className="w-8 h-8 border-3 border-[#0F5C4D] border-t-transparent rounded-full animate-spin" />
              <p className="text-xs font-medium">Loading both resident records...</p>
            </div>
          ) : isError || !dosA || !dosB ? (
            <div className="py-16 text-center text-rose-600 space-y-2">
              <AlertTriangle className="w-8 h-8 mx-auto" />
              <p className="font-semibold text-sm">Failed to retrieve dossiers for comparison</p>
            </div>
          ) : (
            <div className="space-y-6">
              {/* Cards Header */}
              <div className="grid grid-cols-2 gap-4">
                <div className="p-4 bg-white/95 rounded-xl border border-[#E2E8F0] shadow-2xs space-y-2">
                  <div className="flex items-center gap-2">
                    <User className="w-4 h-4 text-[#2563EB]" />
                    <span className="font-bold text-[#0F172A] text-sm">Agent #{dosA.agent_id}</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-[#F1F5F9] text-[#265A49] border border-[#E2E8F0]">
                      {dosA.state_history.current_state}
                    </span>
                  </div>
                  <p className="text-xs text-[#64748B] line-clamp-2 italic">&ldquo;{dosA.narrative_bio}&rdquo;</p>
                </div>

                <div className="p-4 bg-white/95 rounded-xl border border-[#E2E8F0] shadow-2xs space-y-2">
                  <div className="flex items-center gap-2">
                    <User className="w-4 h-4 text-[#0F5C4D]" />
                    <span className="font-bold text-[#0F172A] text-sm">Agent #{dosB.agent_id}</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-[#EFF6FF] text-[#1E7A60] border border-[#34D399]/30">
                      {dosB.state_history.current_state}
                    </span>
                  </div>
                  <p className="text-xs text-[#64748B] line-clamp-2 italic">&ldquo;{dosB.narrative_bio}&rdquo;</p>
                </div>
              </div>

              {/* Comparison Table */}
              <div className="bg-white/95 rounded-xl border border-[#E2E8F0] shadow-2xs overflow-hidden">
                <table className="w-full text-xs text-left">
                  <thead>
                    <tr className="bg-[#F8FAFC] border-b border-[#E2E8F0] text-[#64748B] uppercase text-[10px] font-semibold">
                      <th className="py-2.5 px-4 w-1/3">Attribute / Dimension</th>
                      <th className="py-2.5 px-4 w-1/3 text-[#265A49] font-bold">Agent #{dosA.agent_id}</th>
                      <th className="py-2.5 px-4 w-1/3 text-[#1E7A60] font-bold">Agent #{dosB.agent_id}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#E5EDE6] font-sans">
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Age & Sex</td>
                      <td className="py-2 px-4 font-bold text-[#0F172A]">{dosA.demographics.age}y &bull; {dosA.demographics.sex}</td>
                      <td className="py-2 px-4 font-bold text-[#0F172A]">{dosB.demographics.age}y &bull; {dosB.demographics.sex}</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Sector / Area</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#0F172A]">{dosA.demographics.area_id}</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#0F172A]">{dosB.demographics.area_id}</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Household Role</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosA.demographics.household_role}</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosB.demographics.household_role}</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Household Size</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosA.household.size} co-residents</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosB.household.size} co-residents</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Routine Template</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosA.routine.routine_template}</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosB.routine.routine_template}</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">WFH Feasible</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosA.routine.wfh_possible ? 'Yes' : 'No'}</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosB.routine.wfh_possible ? 'Yes' : 'No'}</td>
                    </tr>
                    <tr className="hover:bg-white/95 bg-[#F8FAFC]/30">
                      <td className="py-2 px-4 font-semibold text-[#64748B]">Compliance Propensity</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#2563EB]">{(dosA.traits.compliance * 100).toFixed(1)}%</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#0F5C4D]">{(dosB.traits.compliance * 100).toFixed(1)}%</td>
                    </tr>
                    <tr className="hover:bg-white/95 bg-[#F8FAFC]/30">
                      <td className="py-2 px-4 font-semibold text-[#64748B]">Authority Trust</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#2563EB]">{(dosA.traits.trust * 100).toFixed(1)}%</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#0F5C4D]">{(dosB.traits.trust * 100).toFixed(1)}%</td>
                    </tr>
                    <tr className="hover:bg-white/95 bg-[#F8FAFC]/30">
                      <td className="py-2 px-4 font-semibold text-[#64748B]">Risk Tolerance</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#2563EB]">{(dosA.traits.risk_tolerance * 100).toFixed(1)}%</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#0F5C4D]">{(dosB.traits.risk_tolerance * 100).toFixed(1)}%</td>
                    </tr>
                    <tr className="hover:bg-white/95 bg-[#F8FAFC]/30">
                      <td className="py-2 px-4 font-semibold text-[#64748B]">Rumor Susceptibility</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#2563EB]">{(dosA.traits.rumor_susceptibility * 100).toFixed(1)}%</td>
                      <td className="py-2 px-4 font-mono font-bold text-[#0F5C4D]">{(dosB.traits.rumor_susceptibility * 100).toFixed(1)}%</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Income Bracket</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosA.traits.income_band}</td>
                      <td className="py-2 px-4 text-[#0F172A]">{dosB.traits.income_band}</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Overdispersion (k)</td>
                      <td className="py-2 px-4 font-mono text-[#0F172A]">{dosA.risk_factors.individual_k.toFixed(3)}</td>
                      <td className="py-2 px-4 font-mono text-[#0F172A]">{dosB.risk_factors.individual_k.toFixed(3)}</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Ever Infected</td>
                      <td className="py-2 px-4 font-bold text-[#0F172A]">{dosA.state_history.ever_infected ? 'Yes' : 'No'}</td>
                      <td className="py-2 px-4 font-bold text-[#0F172A]">{dosB.state_history.ever_infected ? 'Yes' : 'No'}</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Currently Isolating</td>
                      <td className="py-2 px-4 font-bold text-[#0F172A]">{dosA.state_history.is_isolating ? 'Yes' : 'No'}</td>
                      <td className="py-2 px-4 font-bold text-[#0F172A]">{dosB.state_history.is_isolating ? 'Yes' : 'No'}</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Episodic Memories</td>
                      <td className="py-2 px-4 font-mono text-[#0F172A]">{dosA.memory_log.length} logged</td>
                      <td className="py-2 px-4 font-mono text-[#0F172A]">{dosB.memory_log.length} logged</td>
                    </tr>
                    <tr className="hover:bg-white/95">
                      <td className="py-2 px-4 font-medium text-[#64748B]">Discrete Decisions</td>
                      <td className="py-2 px-4 font-mono text-[#0F172A]">{dosA.decision_log.length} queries</td>
                      <td className="py-2 px-4 font-mono text-[#0F172A]">{dosB.decision_log.length} queries</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-[#E2E8F0] bg-white/95 flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 bg-[#F1F5F9] hover:bg-[#F1F5F9] text-[#0F172A] text-xs font-semibold rounded-lg transition"
          >
            Close Comparison
          </button>
        </div>
      </div>
    </div>
  );
};
