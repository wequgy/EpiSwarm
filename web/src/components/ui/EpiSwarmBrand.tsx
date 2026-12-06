import React from 'react';
import { Link } from 'react-router-dom';
import { Orbit } from 'lucide-react';
import { cn } from './EpiButton';

interface EpiSwarmBrandProps {
  variant?: 'dark' | 'light';
  to?: string;
  className?: string;
}

/**
 * Single standardized EpiSwarm logo and wordmark shared across the Landing Page,
 * TopBar, and any workspace header or footer. Identical Orbit emblem, lime-green
 * accent, proportions, and wordmark ("EpiSwarm" with no trailing full stop).
 */
export const EpiSwarmBrand: React.FC<EpiSwarmBrandProps> = ({
  variant = 'dark',
  to = '/',
  className,
}) => {
  const isDark = variant === 'dark';

  return (
    <Link
      to={to}
      aria-label="EpiSwarm Home"
      className={cn(
        'inline-flex items-center gap-2.5 font-semibold tracking-[-0.025em] text-[1.06rem] leading-none shrink-0 select-none transition-opacity hover:opacity-90',
        isDark ? 'text-white' : 'text-[#0F2236]',
        className
      )}
    >
      <span
        className={cn(
          'grid place-items-center w-7 h-7 rounded-full border shrink-0',
          isDark
            ? 'bg-[#CCF381]/16 text-[#CCF381] border-[#CCF381]/30'
            : 'bg-[#264867]/10 text-[#264867] border-[#264867]/20'
        )}
      >
        <Orbit size={16} strokeWidth={1.9} aria-hidden="true" />
      </span>
      <span>EpiSwarm</span>
    </Link>
  );
};
