import React, { useEffect, useState } from 'react';
import { Outlet, useSearchParams } from 'react-router-dom';
import { TopBar } from './TopBar';
import { CommandPalette } from './CommandPalette';
import { TrustDrawer } from './TrustDrawer';
import { useTrustStatus } from '../hooks/useTrustStatus';

export const Layout: React.FC = () => {
  const [isCommandPaletteOpen, setIsCommandPaletteOpen] = useState(false);
  const [isTrustDrawerOpen, setIsTrustDrawerOpen] = useState(false);
  const [searchParams] = useSearchParams();
  const activeJobId = searchParams.get('jobId');
  const trust = useTrustStatus(activeJobId);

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
