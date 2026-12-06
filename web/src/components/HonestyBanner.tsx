import React from 'react';
import { TrustBadge } from './TrustBadge';
import { AlertTriangle, Database, Activity } from 'lucide-react';
import { useTrustStatus } from '../hooks/useTrustStatus';

export const HonestyBanner: React.FC<{ activeJobId?: string | null }> = ({ activeJobId }) => {
  const trust = useTrustStatus(activeJobId);
  const status = trust.validationStatus;

  return (
    <div className="bg-[#F1F5F9]/90 border-b border-[#E2E8F0] px-6 py-2 flex flex-wrap items-center justify-between gap-4 text-[11px]">
      <div className="flex items-center gap-2.5">
        <span className="font-medium text-[#64748B] flex items-center gap-1.5">
          <Activity className="w-3.5 h-3.5 text-[#146C54]" strokeWidth={1.75} />
          Validation
        </span>
        <TrustBadge status={status} size="sm" />
        <span className="text-[#64748B] hidden sm:inline">
          {status === 'VALIDATED' ? (
            `Empirically validated (${trust.targetsPassed} targets passed)`
          ) : status === 'PARTIALLY_VALIDATED' ? (
            `Partially validated (${trust.targetsPassed} targets passed)`
          ) : status === 'UNVALIDATED' ? (
            <span className="text-[#C24150] font-medium">
              Unvalidated ({trust.targetsPassed} held-out targets passed) — exploratory use only
            </span>
          ) : (
            `Uncalibrated (${trust.targetsPassed} targets passed)`
          )}
        </span>
      </div>

      <div className="flex items-center gap-3 text-[#64748B] font-mono">
        <span className="flex items-center gap-1.5">
          <Database className="w-3 h-3 text-[#64748B]" strokeWidth={1.75} />
          Pack: <strong className="text-[#0F172A] font-medium">{trust.packStatus}</strong>
        </span>
        {trust.isDemo && (
          <span className="flex items-center gap-1 bg-[#FFF6E5] text-[#9E6A12] px-2 py-0.5 rounded-full border border-[#F2D59B]">
            <AlertTriangle className="w-3 h-3 text-[#B87914]" strokeWidth={1.75} />
            {trust.demoLabel}
          </span>
        )}
      </div>
    </div>
  );
};
