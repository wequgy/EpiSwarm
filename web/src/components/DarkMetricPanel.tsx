import React from 'react';

interface DarkMetricPanelProps {
  eyebrow?: string;
  title?: string;
  subtitle?: string;
  badge?: string;
  badgeTone?: 'lime' | 'periwinkle' | 'danger' | 'neutral';
  rightSlot?: React.ReactNode;
  children?: React.ReactNode;
  className?: string;
}

export const DarkMetricPanel: React.FC<DarkMetricPanelProps> = ({
  eyebrow,
  title,
  subtitle,
  badge,
  badgeTone = 'lime',
  rightSlot,
  children,
  className = '',
}) => {
  const badgeClasses = {
    lime: 'bg-[#CCF381]/15 text-[#CCF381] border-[#CCF381]/30',
    periwinkle: 'bg-white/15 text-[#DBEAFE] border-white/25',
    danger: 'bg-rose-500/20 text-rose-200 border-rose-400/35',
    neutral: 'bg-white/10 text-slate-200 border-white/20',
  }[badgeTone];

  return (
    <section
      className={`surface-hero-dark rounded-2xl p-6 text-white relative overflow-hidden transition-shadow ${className}`}
    >
      {(eyebrow || title || badge || rightSlot) && (
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            {eyebrow && (
              <span className="text-[10px] uppercase tracking-widest text-[#CCF381]/90 font-semibold block">
                {eyebrow}
              </span>
            )}
            {title && (
              <h2 className="text-xl font-medium text-white tracking-tight leading-snug">{title}</h2>
            )}
            {subtitle && <p className="text-xs text-slate-200/80 max-w-2xl">{subtitle}</p>}
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {badge && (
              <span className={`px-3 py-1 rounded-full text-[11px] font-mono font-medium border ${badgeClasses}`}>
                {badge}
              </span>
            )}
            {rightSlot}
          </div>
        </div>
      )}

      {children && (
        <div className={eyebrow || title || badge || rightSlot ? 'mt-5 pt-5 border-t border-white/10' : ''}>
          {children}
        </div>
      )}
    </section>
  );
};

interface FeaturedMetricProps {
  label: string;
  value: React.ReactNode;
  sublabel?: string;
  tone?: 'lime' | 'periwinkle' | 'white' | 'danger';
  size?: 'hero' | 'md';
}

export const FeaturedMetric: React.FC<FeaturedMetricProps> = ({
  label,
  value,
  sublabel,
  tone = 'white',
  size = 'md',
}) => {
  const valueColor = {
    lime: 'text-[#DBEAFE]',
    periwinkle: 'text-[#A8D3C3]',
    white: 'text-white',
    danger: 'text-[#F28B95]',
  }[tone];

  const valueSize = size === 'hero' ? 'text-3xl sm:text-4xl font-light' : 'text-xl sm:text-2xl font-semibold';
  const titleText = typeof value === 'string' || typeof value === 'number' ? String(value) : undefined;

  return (
    <div className="space-y-1 min-w-0">
      <span className="text-[10px] uppercase tracking-wider text-[#94A3B8]/80 font-medium block">{label}</span>
      <div
        className={`${valueSize} font-mono tabular-nums tracking-tight ${valueColor} truncate`}
        title={titleText}
      >
        {value}
      </div>
      {sublabel && <span className="text-[11px] text-[#94A3B8]/70 block">{sublabel}</span>}
    </div>
  );
};
