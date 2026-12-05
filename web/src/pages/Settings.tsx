import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { PreflightResult } from '../api/types';
import { DarkMetricPanel, FeaturedMetric } from '../components/DarkMetricPanel';
import { Cpu, CheckCircle2, XCircle, RefreshCw, Zap, Loader2 } from 'lucide-react';

export const Settings: React.FC = () => {
  const { data: health, refetch: refetchHealth } = useQuery({ queryKey: ['health'], queryFn: api.getHealth });
  const { data: backends, isLoading, refetch: refetchBackends } = useQuery({ queryKey: ['backends'], queryFn: api.getBackends });
  const [llmTestLoading, setLlmTestLoading] = useState(false);
  const [llmTestResult, setLlmTestResult] = useState<PreflightResult | null>(null);

  const handleRefresh = () => {
    refetchHealth();
    refetchBackends();
  };

  const handleTestLlm = async () => {
    setLlmTestLoading(true);
    try {
      const res = await api.preflightLLM('decision_model', true);
      setLlmTestResult(res);
    } catch (e: any) {
      setLlmTestResult({
        ok: false,
        mode: 'decision_model',
        latency_ms: 0,
        model: '',
        message: e?.message || 'LLM preflight request failed',
        remediation: 'Verify API server and .env credentials.',
        checked_at: new Date().toISOString(),
        key_present: false,
      });
    } finally {
      setLlmTestLoading(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-6 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 pb-5 border-b border-[#E2DFEC]">
        <div>
          <h1 className="text-xl font-light text-[#0F0F0F] tracking-tight">
            System <span className="font-semibold">Infrastructure & Backends</span>
          </h1>
          <p className="text-xs text-[#5C596B] mt-1">
            Simulation compute engines, persistent queues, and LLM reasoning integrations.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={handleTestLlm}
            disabled={llmTestLoading}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-[#BEF54D] hover:bg-[#AEEC35] text-xs font-semibold text-[#0F0F0F] transition-colors disabled:opacity-60"
          >
            {llmTestLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5" />}
            Test LLM connection
          </button>
          <button
            onClick={handleRefresh}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full border border-[#E2DFEC] bg-white/95 text-xs font-medium text-[#0F0F0F] hover:bg-[#EFEFF6] transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5 text-[#5C596B]" /> Refresh Status
          </button>
        </div>
      </div>

      {llmTestResult && (
        <div
          className={`p-4 rounded-xl border text-xs flex items-start justify-between gap-3 ${
            llmTestResult.ok ? 'bg-[#EFEFF6] border-[#DCD8E8] text-[#1E7A60]' : 'bg-[#EFEFF6] border-[#DCD8E8] text-[#C24150]'
          }`}
        >
          <div>
            <div className="font-bold">
              {llmTestResult.ok ? 'LLM Connection Verified' : 'LLM Connection Failed'}{' '}
              {llmTestResult.model ? `(${llmTestResult.model})` : ''} · {llmTestResult.latency_ms} ms
            </div>
            <p className="mt-0.5">{llmTestResult.message}</p>
            {llmTestResult.remediation && <p className="mt-1 opacity-90">{llmTestResult.remediation}</p>}
          </div>
          <button onClick={() => setLlmTestResult(null)} className="text-[11px] font-semibold underline shrink-0">
            Dismiss
          </button>
        </div>
      )}

      {/* Dark Gradient System Readiness Hero */}
      <DarkMetricPanel
        eyebrow="Operational Health & Runtime"
        title={`EpiSwarm API Service: ${health?.status.toUpperCase() || 'OK'}`}
        subtitle={`Service: ${health?.service || 'episwarm'} · Version: ${health?.version || 'v2'}`}
        badge={health?.status ? health.status.toUpperCase() : 'ONLINE'}
        badgeTone="lime"
      >
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-6">
          <FeaturedMetric
            label="Available Backends"
            value={`${backends?.backends.filter((b) => b.status === 'available').length ?? 0} / ${backends?.backends.length ?? 0}`}
            tone="lime"
            sublabel="Engines ready for execution"
          />
          <FeaturedMetric
            label="Configured Integrations"
            value={backends?.backends.filter((b) => b.configured).length ?? 0}
            tone="periwinkle"
            sublabel="Credentials masked per policy"
          />
          <FeaturedMetric
            label="API Timestamp"
            value={health?.timestamp ? new Date(health.timestamp).toLocaleTimeString() : '—'}
            tone="white"
            sublabel="Live health heartbeat"
          />
        </div>
      </DarkMetricPanel>

      {/* Backend Engines Inventory */}
      <div className="surface-panel rounded-2xl overflow-hidden">
        <div className="p-5 border-b border-[#E2DFEC] flex items-center justify-between">
          <h3 className="font-bold text-[#0F0F0F] text-sm flex items-center gap-2">
            <Cpu className="w-4 h-4 text-[#8A8BFE]" />
            Registered Simulation & AI Reasoning Backends
          </h3>
          <span className="text-xs text-[#5C596B]">Credentials masked per security guidelines</span>
        </div>

        <div className="divide-y divide-[#ECEAF3]">
          {isLoading ? (
            <div className="p-8 text-center text-[#777582]">Inspecting backend status...</div>
          ) : backends?.backends.map((b) => (
            <div key={b.name} className="p-5 flex flex-wrap items-center justify-between gap-4 hover:bg-[#F8F7FC]">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-[#0F0F0F] text-sm">{b.name}</span>
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                    b.status === 'available' ? 'bg-[#E6E4F0] text-[#1E7A60]' : (b.configured ? 'bg-[#8A8BFE]/20 text-[#4344B5]' : 'bg-[#EFEFF6] text-[#5C596B]')
                  }`}>
                    {b.status.toUpperCase()}
                  </span>
                </div>
                <div className="text-xs text-[#5C596B]">
                  {b.details?.provider || 'Native Subsystem'} {b.active_model && `· Model: ${b.active_model}`}
                </div>
                {b.details?.reason && (
                  <div className="text-[11px] text-[#9E6A12] bg-[#EFEFF6] border border-[#DCD8E8] rounded px-2 py-1 mt-1">
                    {b.details.reason}
                  </div>
                )}
              </div>

              <div className="flex items-center gap-4 text-xs">
                {b.configured ? (
                  <span className="text-[#1E7A60] flex items-center gap-1 font-semibold">
                    <CheckCircle2 className="w-4 h-4 text-emerald-500" /> Configured
                  </span>
                ) : (
                  <span className="text-[#777582] flex items-center gap-1">
                    <XCircle className="w-4 h-4 text-slate-300" /> Not Provided
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
