import React, { useMemo } from 'react';

export type MotifMode = 'region' | 'simulate' | 'insights' | 'agents' | 'system';

interface RegionNetworkMotifProps {
  mode: MotifMode;
  nodeCount?: number;
  activeRatio?: number;
  metricLabel?: string;
  metricValue?: string;
  className?: string;
}

/**
 * Purpose-adapted EpiSwarm visual motif inheriting the Landing Page's
 * dimensional ocean-blue sphere shading, fine spatial lattice, cobalt links,
 * and restrained lime (#CCF381) active highlights.
 */
export const RegionNetworkMotif: React.FC<RegionNetworkMotifProps> = ({
  mode,
  nodeCount = 12,
  activeRatio = 0.32,
  metricLabel,
  metricValue,
  className = '',
}) => {
  const nodes = useMemo(() => {
    const count = Math.max(6, Math.min(24, nodeCount));
    const activeCutoff = Math.max(1, Math.round(count * Math.max(0.05, Math.min(1, activeRatio))));
    return Array.from({ length: count }, (_, idx) => {
      const angle = (idx / count) * Math.PI * 2 - Math.PI / 2;
      const ring = idx % 3 === 0 ? 34 : idx % 2 === 0 ? 52 : 66;
      const x = 90 + Math.cos(angle) * ring;
      const y = 90 + Math.sin(angle) * ring;
      return {
        id: idx,
        x,
        y,
        active: idx < activeCutoff,
        r: idx % 3 === 0 ? 3.8 : 2.6,
      };
    });
  }, [nodeCount, activeRatio]);

  return (
    <div className={`relative flex items-center gap-4 ${className}`}>
      <svg
        viewBox="0 0 180 180"
        className="w-28 h-28 sm:w-32 sm:h-32 shrink-0 drop-shadow-[0_14px_28px_rgba(10,26,44,0.35)]"
        role="img"
        aria-label={`${mode} network visualization`}
      >
        <defs>
          <radialGradient id={`epi-sphere-${mode}`} cx="34%" cy="30%" r="72%">
            <stop offset="0%" stopColor="#F1F6FA" stopOpacity="0.95" />
            <stop offset="32%" stopColor="#B8CEE0" stopOpacity="0.88" />
            <stop offset="72%" stopColor="#3B6488" stopOpacity="0.95" />
            <stop offset="100%" stopColor="#1A3550" stopOpacity="1" />
          </radialGradient>
        </defs>

        {/* Outer orbital ring */}
        <circle
          cx="90"
          cy="90"
          r="78"
          fill="none"
          stroke="rgba(255,255,255,0.20)"
          strokeWidth="1"
          strokeDasharray={mode === 'system' ? '4 4' : undefined}
        />
        <circle cx="90" cy="90" r="68" fill={`url(#epi-sphere-${mode})`} stroke="rgba(255,255,255,0.28)" strokeWidth="1.2" />

        {/* Architectural latitude/wavefront arcs */}
        {mode === 'insights' ? (
          <>
            <path d="M 30 112 Q 66 64 94 92 T 150 66" fill="none" stroke="#CCF381" strokeWidth="2.2" strokeLinecap="round" />
            <path d="M 32 122 Q 74 92 106 108 T 148 88" fill="none" stroke="#2563EB" strokeWidth="1.8" strokeLinecap="round" />
          </>
        ) : mode === 'system' ? (
          <>
            <ellipse cx="90" cy="90" rx="64" ry="22" fill="none" stroke="rgba(204,243,129,0.55)" strokeWidth="1.2" transform="rotate(-18 90 90)" />
            <ellipse cx="90" cy="90" rx="64" ry="22" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="1" transform="rotate(24 90 90)" />
          </>
        ) : (
          <>
            <ellipse cx="90" cy="72" rx="58" ry="15" fill="none" stroke="rgba(25,58,86,0.22)" strokeWidth="1" />
            <ellipse cx="90" cy="108" rx="58" ry="15" fill="none" stroke="rgba(25,58,86,0.22)" strokeWidth="1" />
          </>
        )}

        {/* Network links */}
        {mode !== 'insights' &&
          nodes.map((n, i) => {
            const next = nodes[(i + 2) % nodes.length];
            return (
              <line
                key={`e-${n.id}`}
                x1={n.x}
                y1={n.y}
                x2={next.x}
                y2={next.y}
                stroke={n.active ? 'rgba(37, 99, 235, 0.52)' : 'rgba(255, 255, 255, 0.22)'}
                strokeWidth={n.active ? 1.2 : 0.75}
              />
            );
          })}

        {/* Population / region / compartment nodes */}
        {nodes.map((n) => (
          <circle
            key={`n-${n.id}`}
            cx={n.x}
            cy={n.y}
            r={n.r}
            fill={n.active ? '#CCF381' : '#FFFFFF'}
            fillOpacity={n.active ? 0.95 : 0.78}
            stroke="rgba(15, 34, 54, 0.45)"
            strokeWidth="0.7"
          />
        ))}
      </svg>

      {(metricLabel || metricValue) && (
        <div className="hidden sm:block text-left">
          {metricLabel && (
            <div className="text-[10px] uppercase tracking-[0.14em] text-slate-200/75 font-semibold">
              {metricLabel}
            </div>
          )}
          {metricValue && (
            <div className="text-xl font-medium tracking-tight text-white tabular-nums mt-0.5">
              {metricValue}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
