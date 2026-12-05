import React from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import { Activity, BarChart3, FileText, Play, Search, Shield, SlidersHorizontal, Users } from 'lucide-react';
import { runLink } from './runNavigation';

interface TopBarProps {
  onOpenCommandPalette: () => void;
  onOpenTrustDrawer: () => void;
  trustTier?: string;
  isDemo?: boolean;
  demoLabel?: string;
}

const workspaces = [
  { to: '/case-file', label: 'Cases', icon: FileText },
  { to: '/simulate', label: 'Simulate', icon: Play },
  { to: '/insights', label: 'Insights', icon: BarChart3 },
  { to: '/agents', label: 'Agents', icon: Users },
  { to: '/settings', label: 'System', icon: SlidersHorizontal },
];

export function TopBar({
  onOpenCommandPalette, onOpenTrustDrawer, trustTier = 'Uncalibrated', isDemo, demoLabel,
}: TopBarProps) {
  const { pathname, search } = useLocation();
  const jobId = new URLSearchParams(search).get('jobId');
  const current = workspaces.find(({ to }) => pathname === to || pathname.startsWith(to + '/'))
    ?? (pathname.endsWith('/agents') ? workspaces[3] : workspaces[0]);

  return (
    <header className="workspace-header">
      <div className="workspace-rail">
        <NavLink to={runLink('/case-file', jobId)} className="workspace-brand" aria-label="EpiSwarm Studio home">
          <span className="workspace-mark"><Activity size={20} aria-hidden="true" /></span>
          <span>EpiSwarm <small>Studio</small></span>
        </NavLink>
        <nav aria-label="Primary Workspaces" className="workspace-nav">
          {workspaces.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={runLink(to, jobId)} className="workspace-link"
              aria-current={current.to === to ? 'page' : undefined}>
              <Icon size={18} strokeWidth={1.7} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
      <div className="workspace-context">
        <div className="workspace-location">
          <span className="workspace-current">{current.label}</span>
          {jobId && <span className="workspace-run" title={jobId}>Run <code>{jobId}</code></span>}
          {isDemo && demoLabel && <span className="workspace-demo" title={demoLabel}>Synthetic</span>}
        </div>
        <div className="workspace-actions">
          <button type="button" className="workspace-button" onClick={onOpenTrustDrawer} aria-label={`Trust and provenance · ${trustTier}`}>
            <Shield size={16} aria-hidden="true" /><span>{trustTier}</span>
          </button>
          <button type="button" className="workspace-button workspace-search" onClick={onOpenCommandPalette} aria-label="Search workspaces">
            <Search size={16} aria-hidden="true" /><span>Search</span><kbd>Ctrl K</kbd>
          </button>
        </div>
      </div>
    </header>
  );
}
