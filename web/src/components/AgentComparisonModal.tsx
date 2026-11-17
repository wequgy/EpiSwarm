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
      <div className="relative w-full max-w-4xl max-h-[90vh] bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 bg-slate-50/80 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-purple-600 to-indigo-600 flex items-center justify-center text-white shadow-md shadow-purple-500/20">
              <GitCompare className="w-5 h-5" />
            </div>
            <div>
              <h3 className="font-bold text-slate-900 text-base">
                Side-by-Side Resident Comparison
              </h3>
              <p className="text-xs text-slate-500">
                Comparing Agent <span className="font-mono font-bold text-slate-800">#{agentIdA}</span> vs{' '}
                <span className="font-mono font-bold text-slate-800">#{agentIdB}</span> &bull; Run{' '}
                <span className="font-mono">{jobId}</span>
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

        {/* Content */}
        <div className="flex-1 overflow-y-auto p-6 bg-slate-50/50">
          {isLoading ? (
            <div className="py-20 flex flex-col items-center justify-center text-slate-400 gap-3">
              <div className="w-8 h-8 border-3 border-purple-600 border-t-transparent rounded-full animate-spin" />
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
                <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs space-y-2">
                  <div className="flex items-center gap-2">
                    <User className="w-4 h-4 text-blue-600" />
                    <span className="font-bold text-slate-900 text-sm">Agent #{dosA.agent_id}</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-50 text-blue-700 border border-blue-200">
                      {dosA.state_history.current_state}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 line-clamp-2 italic">&ldquo;{dosA.narrative_bio}&rdquo;</p>
                </div>

                <div className="p-4 bg-white rounded-xl border border-slate-200 shadow-2xs space-y-2">
                  <div className="flex items-center gap-2">
                    <User className="w-4 h-4 text-purple-600" />
                    <span className="font-bold text-slate-900 text-sm">Agent #{dosB.agent_id}</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-50 text-purple-700 border border-purple-200">
                      {dosB.state_history.current_state}
                    </span>
                  </div>
                  <p className="text-xs text-slate-600 line-clamp-2 italic">&ldquo;{dosB.narrative_bio}&rdquo;</p>
                </div>
              </div>

              {/* Comparison Table */}
              <div className="bg-white rounded-xl border border-slate-200 shadow-2xs overflow-hidden">
                <table className="w-full text-xs text-left">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase text-[10px] font-semibold">
                      <th className="py-2.5 px-4 w-1/3">Attribute / Dimension</th>
                      <th className="py-2.5 px-4 w-1/3 text-blue-700 font-bold">Agent #{dosA.agent_id}</th>
                      <th className="py-2.5 px-4 w-1/3 text-purple-700 font-bold">Agent #{dosB.agent_id}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 font-sans">
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Age & Sex</td>
                      <td className="py-2 px-4 font-bold text-slate-800">{dosA.demographics.age}y &bull; {dosA.demographics.sex}</td>
                      <td className="py-2 px-4 font-bold text-slate-800">{dosB.demographics.age}y &bull; {dosB.demographics.sex}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Sector / Area</td>
                      <td className="py-2 px-4 font-mono font-bold text-slate-800">{dosA.demographics.area_id}</td>
                      <td className="py-2 px-4 font-mono font-bold text-slate-800">{dosB.demographics.area_id}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Household Role</td>
                      <td className="py-2 px-4 text-slate-700">{dosA.demographics.household_role}</td>
                      <td className="py-2 px-4 text-slate-700">{dosB.demographics.household_role}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Household Size</td>
                      <td className="py-2 px-4 text-slate-700">{dosA.household.size} co-residents</td>
                      <td className="py-2 px-4 text-slate-700">{dosB.household.size} co-residents</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Routine Template</td>
                      <td className="py-2 px-4 text-slate-700">{dosA.routine.routine_template}</td>
                      <td className="py-2 px-4 text-slate-700">{dosB.routine.routine_template}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">WFH Feasible</td>
                      <td className="py-2 px-4 text-slate-700">{dosA.routine.wfh_possible ? 'Yes' : 'No'}</td>
                      <td className="py-2 px-4 text-slate-700">{dosB.routine.wfh_possible ? 'Yes' : 'No'}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50 bg-slate-50/30">
                      <td className="py-2 px-4 font-semibold text-slate-600">Compliance Propensity</td>
                      <td className="py-2 px-4 font-mono font-bold text-blue-600">{(dosA.traits.compliance * 100).toFixed(1)}%</td>
                      <td className="py-2 px-4 font-mono font-bold text-purple-600">{(dosB.traits.compliance * 100).toFixed(1)}%</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50 bg-slate-50/30">
                      <td className="py-2 px-4 font-semibold text-slate-600">Authority Trust</td>
                      <td className="py-2 px-4 font-mono font-bold text-blue-600">{(dosA.traits.trust * 100).toFixed(1)}%</td>
                      <td className="py-2 px-4 font-mono font-bold text-purple-600">{(dosB.traits.trust * 100).toFixed(1)}%</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50 bg-slate-50/30">
                      <td className="py-2 px-4 font-semibold text-slate-600">Risk Tolerance</td>
                      <td className="py-2 px-4 font-mono font-bold text-blue-600">{(dosA.traits.risk_tolerance * 100).toFixed(1)}%</td>
                      <td className="py-2 px-4 font-mono font-bold text-purple-600">{(dosB.traits.risk_tolerance * 100).toFixed(1)}%</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50 bg-slate-50/30">
                      <td className="py-2 px-4 font-semibold text-slate-600">Rumor Susceptibility</td>
                      <td className="py-2 px-4 font-mono font-bold text-blue-600">{(dosA.traits.rumor_susceptibility * 100).toFixed(1)}%</td>
                      <td className="py-2 px-4 font-mono font-bold text-purple-600">{(dosB.traits.rumor_susceptibility * 100).toFixed(1)}%</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Income Bracket</td>
                      <td className="py-2 px-4 text-slate-700">{dosA.traits.income_band}</td>
                      <td className="py-2 px-4 text-slate-700">{dosB.traits.income_band}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Overdispersion (k)</td>
                      <td className="py-2 px-4 font-mono text-slate-700">{dosA.risk_factors.individual_k.toFixed(3)}</td>
                      <td className="py-2 px-4 font-mono text-slate-700">{dosB.risk_factors.individual_k.toFixed(3)}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Ever Infected</td>
                      <td className="py-2 px-4 font-bold text-slate-800">{dosA.state_history.ever_infected ? 'Yes' : 'No'}</td>
                      <td className="py-2 px-4 font-bold text-slate-800">{dosB.state_history.ever_infected ? 'Yes' : 'No'}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Currently Isolating</td>
                      <td className="py-2 px-4 font-bold text-slate-800">{dosA.state_history.is_isolating ? 'Yes' : 'No'}</td>
                      <td className="py-2 px-4 font-bold text-slate-800">{dosB.state_history.is_isolating ? 'Yes' : 'No'}</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Episodic Memories</td>
                      <td className="py-2 px-4 font-mono text-slate-800">{dosA.memory_log.length} logged</td>
                      <td className="py-2 px-4 font-mono text-slate-800">{dosB.memory_log.length} logged</td>
                    </tr>
                    <tr className="hover:bg-slate-50/50">
                      <td className="py-2 px-4 font-medium text-slate-500">Discrete Decisions</td>
                      <td className="py-2 px-4 font-mono text-slate-800">{dosA.decision_log.length} queries</td>
                      <td className="py-2 px-4 font-mono text-slate-800">{dosB.decision_log.length} queries</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-slate-200 bg-white flex justify-end">
          <button
            onClick={onClose}
            className="px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold rounded-lg transition"
          >
            Close Comparison
          </button>
        </div>
      </div>
    </div>
  );
};
