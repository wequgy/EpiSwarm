import React from 'react';
import { runLink } from './runNavigation';
import { NavLink, useLocation } from 'react-router-dom';
import { FileText, Play, BarChart3, Search, Shield, Users, SlidersHorizontal } from 'lucide-react';

interface TopBarProps {
  onOpenCommandPalette: () => void;
  onOpenTrustDrawer: () => void;
  trustTier?: string;
  isDemo?: boolean;
  demoLabel?: string;
}

export const TopBar: React.FC<TopBarProps> = ({
  onOpenCommandPalette,
  onOpenTrustDrawer,
  trustTier = 'Uncalibrated',
  isDemo = false,
  demoLabel = 'SYNTHETIC / DEMO',
}) => {
  const location = useLocation();
  const jobId = new URLSearchParams(location.search).get('jobId');

  const navLinks = [
    { to: '/case-file', label: 'Cases', icon: FileText },
    { to: '/simulate', label: 'Simulate', icon: Play },
    { to: '/insights', label: 'Insights', icon: BarChart3 },
    { to: '/agents', label: 'Agents', icon: Users },
    { to: '/settings', label: 'System', icon: SlidersHorizontal },
  ];

  return (
    <header className="workspace-header bg-white/85 backdrop-blur-md border-b border-[#E2DFEC] sticky top-0 z-40 px-3 sm:px-5 md:px-7 justify-between">
      {/* Brand + 5-Workspace Nav */}
      <div className="contents lg:flex lg:items-center lg:gap-7 lg:h-full">
        <NavLink to={runLink('/case-file', jobId)} className="flex items-center gap-2.5 group shrink-0">
          <div className="w-7 h-7 rounded-lg bg-[#0F0F0F] flex items-center justify-center text-[#BEF54D] transition-transform group-hover:scale-105">
            <svg viewBox="0 0 20 20" className="w-4 h-4" fill="none" stroke="currentColor" strokeWidth="1.9">
              <circle cx="5.5" cy="10" r="2.2" />
              <circle cx="14.5" cy="5.5" r="2.2" />
              <circle cx="14.5" cy="14.5" r="2.2" />
              <path d="M7.6 9.1L12.4 6.4M7.6 10.9L12.4 13.6" />
            </svg>
          </div>
          <div className="flex items-center gap-1.5 leading-none">
            <span className="font-semibold text-[#0F0F0F] tracking-tight text-sm">EpiSwarm</span>
            <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-[#EFEFF6] text-[#5C596B] border border-[#E2DFEC]">
              Studio
            </span>
          </div>
        </NavLink>

        <nav aria-label="Primary Workspaces" className="workspace-nav">
          {navLinks.map((item) => {
            const Icon = item.icon;
            const isActive =
              location.pathname.startsWith(item.to) || (item.to === '/case-file' && location.pathname === '/');
            return (
              <NavLink
                key={item.to}
                to={runLink(item.to, jobId)}
                className={`relative h-full inline-flex items-center gap-1.5 px-3 text-xs font-medium transition-colors ${
                  isActive ? 'text-[#0F0F0F] font-semibold' : 'text-[#5C596B] hover:text-[#0F0F0F]'
                }`}
              >
                <Icon className={`w-3.5 h-3.5 ${isActive ? 'text-[#0F0F0F]' : 'text-[#7C788C]'}`} strokeWidth={1.75} />
                <span>{item.label}</span>
                {isActive && (
                  <span className="absolute bottom-0 inset-x-1.5 h-[2.5px] bg-[#BEF54D] rounded-t-full shadow-[0_-1px_8px_rgba(190,245,77,0.7)]" />
                )}
              </NavLink>
            );
          })}
        </nav>
      </div>

      {/* Status, Validation & Command Palette */}
      <div className="flex items-center gap-2">
        {isDemo ? (
          <span className="hidden lg:inline-flex items-center px-2.5 py-1 rounded-full text-[11px] font-medium bg-[#FFF6E5] text-[#9E6A12] border border-[#F2D59B]">
            <span className="w-1.5 h-1.5 rounded-full bg-[#B87914] mr-1.5" />
            {demoLabel}
          </span>
        ) : (
          <span className="hidden lg:inline-flex items-center px-2.5 py-1 rounded-full text-[11px] font-medium bg-[#ECF7F3] text-[#1E7A60] border border-[#BEE3D8]">
            <span className="w-1.5 h-1.5 rounded-full bg-[#1E7A60] mr-1.5" />
            Authority Case File
          </span>
        )}

        <button
          onClick={onOpenTrustDrawer}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium bg-[#F8F7FC] text-[#0F0F0F] border border-[#DCD8E8] hover:bg-[#EFEFF6] transition-colors cursor-pointer"
          title="Open Trust, Provenance & Runtime Ledger"
        >
          <Shield className="w-3.5 h-3.5 text-[#6E6FF5]" strokeWidth={1.85} />
          <span>{trustTier}</span>
        </button>

        <button
          onClick={onOpenCommandPalette}
          className="flex items-center gap-2 px-2.5 py-1 rounded-full border border-[#DCD8E8] bg-[#F8F7FC] text-[#5C596B] hover:text-[#0F0F0F] hover:bg-[#EFEFF6] transition-colors text-xs"
          title="Quick search (Ctrl+K)"
        >
          <Search className="w-3.5 h-3.5" strokeWidth={1.75} />
          <span className="hidden md:inline font-medium">Search</span>
          <kbd className="hidden sm:inline-block px-1.5 py-0.2 text-[10px] font-mono bg-white border border-[#E2DFEC] rounded text-[#5C596B]">
            Ctrl+K
          </kbd>
        </button>
      </div>
    </header>
  );
};
