import React from 'react';
import { MotifMode, RegionNetworkMotif } from './RegionNetworkMotif';

interface WorkspaceHeroProps {
  eyebrow: string;
  title: string;
  subtitle?: string;
  metaLeft?: string;
  metaRight?: string;
  motifMode?: MotifMode;
  motifNodeCount?: number;
  motifActiveRatio?: number;
  motifLabel?: string;
  motifValue?: string;
  actions?: React.ReactNode;
}

/**
 * Shared atmospheric ocean-blue editorial hero band matching the approved
 * EpiSwarm Landing Page (96px spatial grid, hairline rules, glass panels,
 * and restrained #CCF381 lime accents).
 */
export const WorkspaceHero: React.FC<WorkspaceHeroProps> = ({
  eyebrow,
  title,
  subtitle,
  metaLeft,
  metaRight,
  motifMode,
  motifNodeCount,
  motifActiveRatio,
  motifLabel,
  motifValue,
  actions,
}) => {
  return (
    <section className="epi-hero-band">
      <div className="max-w-7xl mx-auto flex flex-col lg:flex-row lg:items-center justify-between gap-6">
        <div className="space-y-2.5 min-w-0 flex-1">
          <div className="epi-hero-eyebrow">{eyebrow}</div>
          <h1 className="epi-hero-title">{title}</h1>
          {subtitle && <p className="epi-hero-subtitle">{subtitle}</p>}

          {(metaLeft || metaRight) && (
            <div className="epi-hairline-row pt-2 max-w-2xl">
              {metaLeft && <span className="shrink-0">{metaLeft}</span>}
              <span className="epi-hairline" aria-hidden="true" />
              {metaRight && <span className="shrink-0 font-mono text-[11px] text-[#CCF381]">{metaRight}</span>}
            </div>
          )}
        </div>

        {(motifMode || actions) && (
          <div className="flex flex-wrap items-center gap-4 shrink-0">
            {motifMode && (
              <div className="epi-glass-panel px-4 py-2.5">
                <RegionNetworkMotif
                  mode={motifMode}
                  nodeCount={motifNodeCount}
                  activeRatio={motifActiveRatio}
                  metricLabel={motifLabel}
                  metricValue={motifValue}
                />
              </div>
            )}
            {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
          </div>
        )}
      </div>
    </section>
  );
};
