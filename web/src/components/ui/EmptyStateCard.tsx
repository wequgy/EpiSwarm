import React from 'react';
import { LucideIcon } from 'lucide-react';

interface EmptyStateCardProps {
  icon: LucideIcon;
  eyebrow?: string;
  title: string;
  description: string;
  actions?: React.ReactNode;
  details?: React.ReactNode;
  tone?: 'neutral' | 'warning' | 'danger';
}

/**
 * Shared EpiSwarm empty / unavailable-state panel used across Simulation,
 * Insights, and Population Explorer so no workspace ever renders a blank void
 * or misleading filter message.
 */
export const EmptyStateCard: React.FC<EmptyStateCardProps> = ({
  icon: Icon,
  eyebrow,
  title,
  description,
  actions,
  details,
  tone = 'neutral',
}) => {
  const iconWrap =
    tone === 'danger'
      ? 'bg-rose-50 text-rose-600 border-rose-200'
      : tone === 'warning'
        ? 'bg-amber-50 text-amber-600 border-amber-200'
        : 'bg-[#EAF2FF] text-[#2563EB] border-[#BFDBFE]';

  return (
    <div className="surface-panel p-8 sm:p-10 flex flex-col items-center text-center max-w-2xl mx-auto my-6 space-y-4">
      <div className={`w-12 h-12 rounded-2xl border flex items-center justify-center ${iconWrap}`}>
        <Icon className="w-6 h-6" strokeWidth={1.75} />
      </div>
      {eyebrow && (
        <div className="text-[11px] font-mono uppercase tracking-[0.14em] text-[#2563EB] font-semibold">
          {eyebrow}
        </div>
      )}
      <h2 className="text-xl font-semibold tracking-tight text-[#0F2236]">{title}</h2>
      <p className="text-sm text-[#526A82] max-w-lg leading-relaxed">{description}</p>
      {details && <div className="w-full max-w-md pt-1">{details}</div>}
      {actions && <div className="flex flex-wrap items-center justify-center gap-3 pt-2">{actions}</div>}
    </div>
  );
};
