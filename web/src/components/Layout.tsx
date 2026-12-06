import React, { useEffect, useState } from 'react';
import { Outlet, useLocation, useSearchParams } from 'react-router-dom';
import { TopBar } from './TopBar';
import { CommandPalette } from './CommandPalette';
import { TrustDrawer } from './TrustDrawer';
import { useTrustStatus } from '../hooks/useTrustStatus';
import { RunProvider, useRunContext } from '../context/RunContext';
import { TransitionVariant, WorkspaceAtmosphere, WorkspaceTone } from './ui/WorkspaceAtmosphere';

function getWorkspaceTone(pathname: string): WorkspaceTone {
  if (pathname.startsWith('/simulate')) return 'simulate';
  if (pathname.startsWith('/insights') || pathname.startsWith('/evidence') || pathname.startsWith('/validation')) {
    return 'insights';
  }
  if (pathname.startsWith('/agents') || pathname.includes('/agents')) return 'agents';
  if (pathname.startsWith('/settings')) return 'settings';
  return 'case-file';
}

const LayoutInner: React.FC = () => {
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isTrustDrawerOpen, setIsTrustDrawerOpen] = useState(false);
  const { activeJobId } = useRunContext();
  const { pathname } = useLocation();
  const [searchParams] = useSearchParams();
  const trust = useTrustStatus(activeJobId);
  const tone = getWorkspaceTone(pathname);
  const transitionVariant: TransitionVariant = searchParams.get('transition') === 'clean' ? 'clean' : 'atmospheric';

  useEffect(() => {
    const onShortcut = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault();
        setIsCommandPaletteOpen((open) => !open);
      }
    };
    window.addEventListener('keydown', onShortcut);
    return () => window.removeEventListener('keydown', onShortcut);
  }, []);

  return (
    <div className="studio">
      <a href="#workspace-main" className="workspace-skip">Skip to workspace</a>
      <TopBar
        onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
        onOpenTrustDrawer={() => setIsTrustDrawerOpen(true)}
        trustTier={trust.trustTierLabel}
        isDemo={trust.isDemo}
        demoLabel={trust.demoLabel}
      />

      <main id="workspace-main" className="workspace-main" tabIndex={-1}>
        <WorkspaceAtmosphere tone={tone} variant={transitionVariant} />
        <Outlet />
      </main>

      <CommandPalette
        isOpen={isCommandPaletteOpen}
        onClose={() => setIsCommandPaletteOpen(false)}
        onOpenTrustDrawer={() => setIsTrustDrawerOpen(true)}
      />

      <TrustDrawer
        isOpen={isTrustDrawerOpen}
        onClose={() => setIsTrustDrawerOpen(false)}
        activeJobId={activeJobId}
      />
    </div>
  );
};

export const Layout: React.FC = () => (
  <RunProvider>
    <LayoutInner />
  </RunProvider>
);
