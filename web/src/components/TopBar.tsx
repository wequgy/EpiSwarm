import React from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { BarChart3, FileText, Home, Play, Search, Shield, SlidersHorizontal, Users } from 'lucide-react';
import { runLink } from './runNavigation';
import { EpiSwarmBrand } from './ui/EpiSwarmBrand';

interface TopBarProps {
  onOpenCommandPalette: () => void;
  onOpenTrustDrawer: () => void;
  trustTier?: string;
  isDemo?: boolean;
  demoLabel?: string;
}

const workspaces = [
  { to: '/', label: 'Home', icon: Home, runScoped: false },
  { to: '/case-file', label: 'Cases', icon: FileText, runScoped: true },
  { to: '/simulate', label: 'Simulate', icon: Play, runScoped: true },
  { to: '/insights', label: 'Insights', icon: BarChart3, runScoped: true },
  { to: '/agents', label: 'Agents', icon: Users, runScoped: true },
  { to: '/settings', label: 'System', icon: SlidersHorizontal, runScoped: true },
];

export function TopBar({
  onOpenCommandPalette,
  onOpenTrustDrawer,
  trustTier = 'Uncalibrated',
  isDemo,
  demoLabel,
}: TopBarProps) {
  const { pathname, search } = useLocation();
  const matchRun = pathname.match(/^\/runs\/([^/]+)\/agents/);
  const jobId = new URLSearchParams(search).get('jobId') || (matchRun ? decodeURIComponent(matchRun[1]) : null);
  const current =
    workspaces.find(({ to }) => (to === '/' ? pathname === '/' : pathname === to || pathname.startsWith(to + '/'))) ??
    (pathname.endsWith('/agents') ? workspaces[4] : workspaces[1]);

  return (
    <header className="workspace-header">
      <div className="workspace-topbar">
        <EpiSwarmBrand variant="dark" />

        <nav aria-label="Primary Workspaces" className="workspace-pill-nav">
          {workspaces.map(({ to, label, icon: Icon, runScoped }) => (
            <NavLink
              key={to}
              to={runScoped ? runLink(to, jobId) : to}
              className="workspace-pill-link"
              aria-current={current.to === to ? 'page' : undefined}
            >
              <Icon size={15} strokeWidth={1.8} aria-hidden="true" />
              <span>{label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="workspace-actions">
          <button
            type="button"
            className="workspace-search-pill"
            onClick={onOpenCommandPalette}
            aria-label="Search workspaces"
          >
            <Search size={14} aria-hidden="true" />
            <span>Search</span>
            <kbd>Ctrl K</kbd>
          </button>

          <button
            type="button"
            className="workspace-icon-btn"
            onClick={onOpenTrustDrawer}
            aria-label={`Trust and provenance · ${trustTier}`}
            title={`Validation & Provenance (${trustTier})`}
          >
            <Shield size={15} aria-hidden="true" />
            <span className="hidden xl:inline">{trustTier}</span>
          </button>

          {jobId && (
            <span className="workspace-run-chip" title={`Active run: ${jobId}`}>
              <span className="workspace-run-dot" aria-hidden="true" />
              <code>{jobId}</code>
            </span>
          )}
          {isDemo && demoLabel && (
            <span className="workspace-demo" title={demoLabel}>
              Synthetic
            </span>
          )}
        </div>
      </div>
    </header>
  );
}
