import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';
import { TrustBadge } from '../components/TrustBadge';
import { FileCheck2, ShieldAlert, CheckCircle2, XCircle, AlertTriangle, FileCode } from 'lucide-react';

export const Validation: React.FC = () => {
  const { data: card } = useQuery({ queryKey: ['validationCard'], queryFn: api.getValidationCard });
  const { data: report } = useQuery({ queryKey: ['validationReport'], queryFn: api.getValidationReport });
  const { data: assumptions } = useQuery({ queryKey: ['assumptions'], queryFn: api.getAssumptions });

  return (
    <div className="max-w-6xl mx-auto space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-slate-900 tracking-tight">Empirical Validation & Benchmark Transparency</h1>
          <p className="text-sm text-slate-500 mt-1">
            Pre-registered benchmark target compliance, audit trail findings, and assumptions register.
          </p>
        </div>
        <TrustBadge status={card?.status} size="lg" />
      </div>

      {/* Honest Validation Banner */}
      {card?.status === 'UNVALIDATED' && (
        <div className="bg-rose-50 border border-rose-200 rounded-2xl p-6 space-y-3">
          <div className="flex items-center gap-3">
            <ShieldAlert className="w-6 h-6 text-rose-600 flex-shrink-0" />
            <div>
              <h3 className="font-bold text-rose-950 text-base">
                Empirical Validation Status: UNVALIDATED ({card.targets_passed} satisfied)
              </h3>
              <p className="text-xs text-rose-800 mt-0.5">
                Wave 1 targets (registered deaths, ICU overflow, spatial arrival ordering) were used for calibration fitting and are strictly <strong>IN-SAMPLE</strong>. Under Rule 6, only out-of-sample evaluations count toward validation.
              </p>
            </div>
          </div>
          <div className="bg-white/80 rounded-xl p-4 border border-rose-200 text-xs text-rose-900 space-y-1.5">
            <div className="font-semibold text-rose-950">Failed Out-of-Sample Evaluations:</div>
            <ul className="list-disc list-inside space-y-1 text-slate-700">
              <li>
                <strong>held_out_wave3 (FAIL)</strong>: Peak bed ratio was 0.295 (acceptable bound [0.70, 1.30]), peak timing was 33 days late (acceptable bound &le; 10 days), cumulative error 93.0%.
              </li>
              <li>
                <strong>held_out_wave2 (COMPROMISED)</strong>: Quarantined per audit finding Y4 (pre-evaluation access breach without cryptographic hash chaining).
              </li>
            </ul>
          </div>
        </div>
      )}

      {/* Fresh Held-Out Dataset Instructions */}
      <div className="bg-amber-50 border border-amber-200 rounded-2xl p-6 space-y-3">
        <div className="flex items-center gap-2 text-amber-900 font-bold text-sm">
          <AlertTriangle className="w-4 h-4 text-amber-600" />
          Instructions for Fresh Held-Out Dataset (Honest Science Protocol)
        </div>
        <div className="text-xs text-amber-900/90 space-y-2 leading-relaxed">
          <p className="font-semibold text-amber-950">
            Rule: Do NOT re-tune on Wave 3.
          </p>
          <p>
            Tuning model mechanics against a failed out-of-sample evaluation dataset destroys its independence and overfits parameters to specific historical anomalies. To establish genuine validation:
          </p>
          <ol className="list-decimal list-inside space-y-1 text-amber-950 font-medium ml-1">
            <li>Obtain an unseen external UKHSA / NHS surveillance dataset from a region never seen by this model (e.g. <strong>Greater Manchester Wave 1</strong>, <strong>Birmingham & West Midlands Wave 1</strong>, or <strong>Scottish NHS Health Boards</strong>).</li>
            <li>Store the dataset strictly outside this repository (e.g. <code className="bg-amber-100 px-1.5 py-0.5 rounded text-amber-900">../held_out_surveillance/</code>).</li>
            <li>Evaluate through the cryptographic hash-chained gate in <code className="bg-amber-100 px-1.5 py-0.5 rounded text-amber-900">HeldOutEvaluationGate</code>.</li>
          </ol>
        </div>
      </div>

      {/* Dynamic Target Compliance Summary from Machine Card */}
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-slate-900 text-sm flex items-center gap-2">
            <FileCheck2 className="w-4 h-4 text-blue-600" />
            Empirical Target Compliance ({card?.targets_passed || '0/0'} Out-of-Sample Satisfied)
          </h3>
          <span className="text-xs text-slate-400">Total Targets: {Object.keys(card?.targets || {}).length}</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {Object.entries(card?.targets || {}).map(([tId, tData]: [string, any], idx) => {
            const isInSample = tData.in_sample || tData.status === 'IN-SAMPLE';
            const isCompromised = tData.status === 'COMPROMISED';
            const isPass = tData.passed && !isInSample;
            const isFail = !tData.passed && !isInSample && !isCompromised;

            return (
              <div key={tId} className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-bold uppercase text-slate-400">Target #{idx + 1}</span>
                  {isInSample ? (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-blue-100 text-blue-800">
                      IN-SAMPLE (FIT)
                    </span>
                  ) : isCompromised ? (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-purple-100 text-purple-800">
                      COMPROMISED
                    </span>
                  ) : isPass ? (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-100 text-emerald-800">
                      PASS
                    </span>
                  ) : (
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-rose-100 text-rose-800">
                      FAIL
                    </span>
                  )}
                </div>

                <h4 className="font-bold text-slate-900 text-sm capitalize">
                  {tId.replace(/_/g, ' ')}
                </h4>

                <div className="text-xs text-slate-600 space-y-1">
                  {tData.peak_ratio !== undefined && (
                    <div>Peak Ratio: <strong>{tData.peak_ratio}</strong> {tData.thresholds ? `(${tData.thresholds})` : ''}</div>
                  )}
                  {tData.peak_day_error && (
                    <div>Peak Timing Error: <strong>{tData.peak_day_error}</strong></div>
                  )}
                  {tData.spearman_rho !== undefined && (
                    <div>Spearman &rho;: <strong>{tData.spearman_rho}</strong> (threshold {tData.threshold || '&ge; 0.60'})</div>
                  )}
                  {tData.cumulative_error && (
                    <div>Cumulative Error: <strong>{tData.cumulative_error}</strong></div>
                  )}
                  {tData.reason && (
                    <p className="text-[11px] text-slate-500 italic mt-1">{tData.reason}</p>
                  )}
                </div>

                <div className="pt-1 text-[11px] font-semibold flex items-center gap-1.5">
                  {isInSample ? (
                    <span className="text-blue-700 flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" /> In-Sample Calibration Fit
                    </span>
                  ) : isCompromised ? (
                    <span className="text-purple-700 flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5" /> Quarantined Audit
                    </span>
                  ) : isPass ? (
                    <span className="text-emerald-600 flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" /> Verified Benchmark Pass
                    </span>
                  ) : (
                    <span className="text-rose-600 flex items-center gap-1">
                      <XCircle className="w-3.5 h-3.5" /> Out-of-Sample Failure
                    </span>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Assumptions Register Table */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="font-bold text-slate-900 text-sm flex items-center gap-2">
            <ShieldAlert className="w-4 h-4 text-amber-600" />
            Active Assumptions Register (Evidence Class C)
          </h3>
          <span className="text-xs text-slate-400">Total: {assumptions?.length || 0} Assumed Defaults</span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-slate-500 uppercase font-semibold text-[10px]">
                <th className="p-3">Parameter Key</th>
                <th className="p-3">Nominal Value</th>
                <th className="p-3">Source & Vintage</th>
                <th className="p-3">Status</th>
                <th className="p-3">Audit Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {assumptions?.map((a) => (
                <tr key={a.parameter} className="hover:bg-slate-50">
                  <td className="p-3 font-mono font-medium text-slate-900">{a.parameter}</td>
                  <td className="p-3 font-semibold text-slate-800">{String(a.value)}</td>
                  <td className="p-3 text-slate-600">{a.source}</td>
                  <td className="p-3">
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-amber-100 text-amber-800">
                      {a.status}
                    </span>
                  </td>
                  <td className="p-3 text-slate-500 text-[11px]">{a.notes || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Raw Card JSON Inspector */}
      {card && (
        <div className="bg-slate-950 text-slate-300 rounded-2xl p-6 border border-slate-800 space-y-3">
          <div className="flex items-center justify-between text-xs font-mono text-slate-400">
            <span className="flex items-center gap-2">
              <FileCode className="w-4 h-4 text-blue-400" /> docs/validation/VALIDATION_CARD.json
            </span>
            <span>Generated: {card.generated_at}</span>
          </div>
          <pre className="text-xs font-mono overflow-x-auto p-4 bg-slate-900 rounded-lg text-emerald-400">
            {JSON.stringify(card, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
};
