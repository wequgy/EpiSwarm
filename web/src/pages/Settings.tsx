import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { PreflightResult } from '../api/types';
import { DarkMetricPanel, FeaturedMetric } from '../components/DarkMetricPanel';
import { EpiButton } from '../components/ui/EpiButton';
import { Cpu, CheckCircle2, XCircle, RefreshCw, Zap } from 'lucide-react';

export const Settings: React.FC = () => {
  const { data: health, refetch: refetchHealth } = useQuery({ queryKey: ['health'], queryFn: api.getHealth });
  const { data: backends, isLoading, refetch: refetchBackends } = useQuery({ queryKey: ['backends'], queryFn: api.getBackends });
  const quota = useQuery({ queryKey: ['decisionQuota'], queryFn: api.getDecisionQuota });
  const [llmTestLoading, setLlmTestLoading] = useState(false);
  const [llmTestResult, setLlmTestResult] = useState<PreflightResult | null>(null);

  const handleRefresh = () => {
    refetchHealth();
    refetchBackends();
    quota.refetch();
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
      quota.refetch();
    }
  };

  return (
    <div className="workspace-page pb-16">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 pt-6 space-y-6">
        <header className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-5 border-b border-[#D8E3EE]">
          <div>
            <h1 className="text-2xl sm:text-[1.75rem] font-semibold tracking-tight text-[#0F2236]">System &amp; Backends</h1>
            <p className="text-sm text-[#526A82] mt-0.5">
              Simulation compute engines, persistent queues, and LLM reasoning integrations.
            </p>
          </div>
          <div className="flex items-center gap-2.5 shrink-0">
            <EpiButton
              variant="primary"
              size="md"
              loading={llmTestLoading}
              onClick={handleTestLlm}
            >
              {!llmTestLoading && <Zap className="w-3.5 h-3.5" />}
              <span>Test LLM connection</span>
            </EpiButton>
            <EpiButton variant="secondaryLight" size="md" onClick={handleRefresh}>
              <RefreshCw className="w-3.5 h-3.5 text-[#2563EB]" />
              <span>Refresh Status</span>
            </EpiButton>
          </div>
        </header>

      <section className="surface-panel rounded-xl p-4 text-sm text-[var(--color-ink)]">
        <h2 className="font-semibold">Gemini quota ledger</h2>
        <p className="mt-1 text-xs text-[var(--color-muted)]">
          Local reservations against configured limits. Provider limits and usage outside this gateway are unavailable here.
        </p>
        {quota.data ? (
          <dl className="mt-3 grid grid-cols-2 gap-3 tabular-nums lg:grid-cols-4">
            <div><dt>Requests · 1 min</dt><dd>{quota.data.requests_last_minute} / {quota.data.configured_limits.rpm}</dd></div>
            <div><dt>Reserved or reported tokens · 1 min</dt><dd>{quota.data.tokens_last_minute} / {quota.data.configured_limits.tpm}</dd></div>
            <div><dt>Requests · 24 hours</dt><dd>{quota.data.requests_last_day} / {quota.data.configured_limits.rpd}</dd></div>
            <div><dt>Transport outcomes · 24 hours</dt><dd>{quota.data.succeeded_last_day} returned · {quota.data.failed_last_day} failed · {quota.data.unresolved_last_day} unresolved</dd></div>
          </dl>
        ) : (
          <p className="mt-2">{quota.isError ? 'Quota ledger unavailable.' : 'Loading quota ledger…'}</p>
        )}
      </section>

      {llmTestResult && (
        <div
          className={`p-4 rounded-xl border text-xs flex items-start justify-between gap-3 ${
            llmTestResult.ok ? 'bg-[#F1F5F9] border-[#E2E8F0] text-[#1E7A60]' : 'bg-[#F1F5F9] border-[#E2E8F0] text-[#C24150]'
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
        title={`EpiSwarm API Service: ${health?.status.toUpperCase() || 'Unavailable'}`}
        subtitle={`Service: ${health?.service || 'episwarm'} · Version: ${health?.version || 'v2'}`}
        badge={health?.status ? health.status.toUpperCase() : 'Unavailable'}
        badgeTone={health?.status === 'ok' ? 'lime' : 'neutral'}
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
        <div className="p-5 border-b border-[#E2E8F0] flex items-center justify-between">
          <h3 className="font-bold text-[#0F172A] text-sm flex items-center gap-2">
            <Cpu className="w-4 h-4 text-[#2563EB]" />
            Registered Simulation & AI Reasoning Backends
          </h3>
          <span className="text-xs text-[#64748B]">Credentials masked per security guidelines</span>
        </div>

        <div className="divide-y divide-[#E5EDE6]">
          {isLoading ? (
            <div className="p-8 text-center text-[#64748B]">Inspecting backend status...</div>
          ) : backends?.backends.map((b) => (
            <div key={b.name} className="p-5 flex flex-wrap items-center justify-between gap-4 hover:bg-[#F8FAFC]">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="font-bold text-[#0F172A] text-sm">{b.name}</span>
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded ${
                    b.status === 'available' ? 'bg-[#E6E4F0] text-[#1E7A60]' : (b.configured ? 'bg-[#2563EB]/20 text-[#265A49]' : 'bg-[#F1F5F9] text-[#64748B]')
                  }`}>
                    {b.status.toUpperCase()}
                  </span>
                </div>
                <div className="text-xs text-[#64748B]">
                  {b.details?.provider || 'Native Subsystem'} {b.active_model && `· Model: ${b.active_model}`}
                </div>
                {b.details?.reason && (
                  <div className="text-[11px] text-[#9E6A12] bg-[#F1F5F9] border border-[#E2E8F0] rounded px-2 py-1 mt-1">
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
                  <span className="text-[#64748B] flex items-center gap-1">
                    <XCircle className="w-4 h-4 text-slate-300" /> Not Provided
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      </div>
      </div>
    </div>
  );
};
