import React, { useState } from 'react';
import { Sparkles, Send, AlertTriangle, CheckCircle2, Clock, RefreshCw } from 'lucide-react';
import { DarkMetricPanel, FeaturedMetric } from './DarkMetricPanel';

interface AdvisorConsultResponse {
  available: boolean;
  status: string;
  model: string;
  fallback: boolean;
  response: string;
  timestamp?: string;
  context_summary?: Record<string, unknown>;
}

interface AdvisorTurn {
  id: string;
  prompt: string;
  result: AdvisorConsultResponse;
  createdAt: string;
}

interface PolicyAdvisorPanelProps {
  activeRunId: string;
  runLabel?: string;
}

const QUICK_PROMPTS = [
  'Provide a comprehensive situation analysis and top 2 recommended policy interventions.',
  'Assess acute hospital and ICU capacity breach risk and suggest mitigation triggers.',
  'Which demographic cohorts or sectors face disproportionate burden, and why?',
  'Summarize key model caveats, data limitations, and uncertainty bounds for leadership.',
];

function renderFormattedLines(text: string): React.ReactNode {
  const lines = text.split('\n');
  return lines.map((line, idx) => {
    const trimmed = line.trim();
    if (!trimmed) return <div key={idx} className="h-2" />;
    if (trimmed === '---' || trimmed === '***') {
      return <hr key={idx} className="border-[#E2DFEC] my-2" />;
    }
    if (trimmed.startsWith('### ')) {
      return (
        <h4 key={idx} className="text-xs font-bold uppercase tracking-wider text-[#0F0F0F] mt-3 mb-1">
          {trimmed.slice(4)}
        </h4>
      );
    }
    if (trimmed.startsWith('## ')) {
      return (
        <h3 key={idx} className="text-sm font-bold text-[#0F0F0F] mt-3 mb-1">
          {trimmed.slice(3)}
        </h3>
      );
    }
    if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      return (
        <div key={idx} className="flex items-start gap-2 text-xs text-[#1F1E26] leading-relaxed pl-1">
          <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-[#8A8BFE] shrink-0" />
          <span>{renderInlineBold(trimmed.slice(2))}</span>
        </div>
      );
    }
    return (
      <p key={idx} className="text-xs text-[#1F1E26] leading-relaxed">
        {renderInlineBold(trimmed)}
      </p>
    );
  });
}

function renderInlineBold(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g);
  return parts.map((part, i) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return (
        <strong key={i} className="font-semibold text-[#0F0F0F]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={i} className="italic text-[#464454]">
          {part.slice(1, -1)}
        </em>
      );
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code key={i} className="font-mono text-[11px] bg-[#EFEFF6] text-[#1F1E26] px-1 py-0.5 rounded">
          {part.slice(1, -1)}
        </code>
      );
    }
    return <React.Fragment key={i}>{part}</React.Fragment>;
  });
}

export const PolicyAdvisorPanel: React.FC<PolicyAdvisorPanelProps> = ({ activeRunId, runLabel }) => {
  const [prompt, setPrompt] = useState(QUICK_PROMPTS[0]);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [turns, setTurns] = useState<AdvisorTurn[]>([]);

  const latestTurn = turns[0]?.result;

  const handleConsult = async (customPrompt?: string) => {
    const queryText = (customPrompt ?? prompt).trim();
    if (!queryText || !activeRunId || isLoading) return;

    setIsLoading(true);
    setErrorMsg(null);

    try {
      const res = await fetch('/api/advisor/consult', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          job_id: activeRunId,
          prompt: queryText,
        }),
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      }
      const data: AdvisorConsultResponse = await res.json();
      setTurns((prev) => [
        {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
          prompt: queryText,
          result: data,
          createdAt: new Date().toLocaleTimeString(),
        },
        ...prev,
      ]);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to reach Policy Advisor endpoint.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Card */}
      <div className="bg-white/95 border border-[#E2DFEC] rounded-2xl p-5 shadow-xs space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#0F0F0F] flex items-center gap-2">
              <Sparkles className="w-5 h-5 text-[#8A8BFE]" />
              Policy Advisor: Telemetry-Grounded Consultation
            </h2>
            <p className="text-xs text-[#5C596B] mt-0.5">
              Consult the server-side Policy Advisor (<code className="font-mono text-[11px] bg-[#EFEFF6] px-1.5 py-0.5 rounded">POST /api/advisor/consult</code>) using live telemetry from the selected simulation run.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-[11px] font-mono bg-[#EFEFF6] text-[#1F1E26] border border-[#DCD8E8] self-start sm:self-auto">
            <span className="w-1.5 h-1.5 rounded-full bg-[#BEF54D]" />
            {runLabel || activeRunId || 'No run selected'}
          </span>
        </div>
      </div>

      {/* Dark Hero Status Strip */}
      <DarkMetricPanel>
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <FeaturedMetric
            label="Target Simulation"
            value={activeRunId ? activeRunId.slice(0, 14) : 'None'}
            sublabel="Server-side telemetry source"
            tone="periwinkle"
          />
          <FeaturedMetric
            label="Advisor Model"
            value={latestTurn?.model && latestTurn.model !== 'none' ? latestTurn.model : 'Gemini Runtime'}
            sublabel="LLMAgentRuntime"
            tone="lime"
          />
          <FeaturedMetric
            label="Availability"
            value={
              latestTurn
                ? latestTurn.available
                  ? 'Connected'
                  : 'Unavailable'
                : 'Ready'
            }
            sublabel={latestTurn?.fallback ? 'LLM fallback / unconfigured' : 'No canned fallback'}
            tone={latestTurn && !latestTurn.available ? 'danger' : 'white'}
          />
          <FeaturedMetric
            label="Consultations"
            value={`${turns.length}`}
            sublabel="Current session briefs"
            tone="white"
          />
        </div>
      </DarkMetricPanel>

      {/* Prompt Composer */}
      <div className="surface-panel p-5 space-y-4">
        <div className="flex flex-wrap gap-2">
          {QUICK_PROMPTS.map((q, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setPrompt(q)}
              className={`px-3 py-1.5 rounded-full text-[11px] font-medium border transition cursor-pointer ${
                prompt === q
                  ? 'bg-[#EDF9D4] text-[#0F0F0F] border-[#B7E56A]'
                  : 'bg-[#F8F7FC] text-[#5C596B] border-[#E2DFEC] hover:text-[#0F0F0F] hover:bg-[#EFEFF6]'
              }`}
            >
              {q.length > 56 ? `${q.slice(0, 56)}…` : q}
            </button>
          ))}
        </div>

        <div className="space-y-2">
          <label className="epi-label" htmlFor="advisor-prompt-input">
            Authority Inquiry
          </label>
          <textarea
            id="advisor-prompt-input"
            rows={3}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ask the Policy Advisor about outbreak trajectory, capacity breaches, or intervention trade-offs..."
            className="epi-input w-full block resize-y min-h-[88px]"
          />
        </div>

        <div className="flex items-center justify-between gap-3">
          <span className="text-[11px] text-[#5C596B]">
            Grounded strictly in server-side run metrics &amp; validation caveats.
          </span>
          <button
            type="button"
            disabled={!activeRunId || !prompt.trim() || isLoading}
            onClick={() => handleConsult()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold bg-[#BEF54D] hover:bg-[#b2eb3b] text-[#0F0F0F] shadow-xs disabled:opacity-50 disabled:cursor-not-allowed transition cursor-pointer"
          >
            {isLoading ? (
              <>
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                <span>Consulting Advisor…</span>
              </>
            ) : (
              <>
                <Send className="w-3.5 h-3.5" />
                <span>Consult Policy Advisor</span>
              </>
            )}
          </button>
        </div>

        {errorMsg && (
          <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}
      </div>

      {/* Responses */}
      {turns.length === 0 ? (
        <div className="surface-lavender p-8 text-center space-y-2">
          <Sparkles className="w-6 h-6 text-[#8A8BFE] mx-auto" />
          <div className="text-sm font-semibold text-[#0F0F0F]">No Policy Briefs Generated Yet</div>
          <p className="text-xs text-[#5C596B] max-w-md mx-auto">
            Select a quick inquiry above or enter a custom question, then click <strong>Consult Policy Advisor</strong> to generate a telemetry-grounded brief.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {turns.map((turn) => (
            <div key={turn.id} className="surface-panel p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-[#E2DFEC]">
                <div className="text-xs font-semibold text-[#0F0F0F]">{turn.prompt}</div>
                <div className="flex items-center gap-2 text-[11px] font-mono text-[#5C596B]">
                  {turn.result.available ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#EDF9D4] text-[#0F0F0F] border border-[#B7E56A]">
                      <CheckCircle2 className="w-3 h-3" />
                      {turn.result.model}
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#FFF6E5] text-[#9E6A12] border border-[#FBBF24]/30">
                      <AlertTriangle className="w-3 h-3" />
                      {turn.result.status}
                    </span>
                  )}
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-3 h-3" />
                    {turn.createdAt}
                  </span>
                </div>
              </div>
              <div className="space-y-1">{renderFormattedLines(turn.result.response)}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
