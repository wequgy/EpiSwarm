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
    <div
      className="min-h-screen flex flex-col text-[#0F0F0F] selection:bg-[#BEF54D] selection:text-[#0F0F0F] antialiased font-sans relative"
      style={{
        background: 'linear-gradient(160deg, #F6F5FA 0%, #EFEFF6 52%, #EAE8F2 100%)',
      }}
    >
      {/* Subtle Atmospheric Lavender-Periwinkle-Olive Backdrop */}
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden" aria-hidden="true">
        <div
          className="absolute -top-32 -left-24 w-[600px] h-[480px] rounded-full opacity-60"
          style={{
            background: 'radial-gradient(circle, rgba(138, 139, 254, 0.14) 0%, transparent 70%)',
          }}
        />
        <div
          className="absolute top-20 -right-24 w-[520px] h-[420px] rounded-full opacity-55"
          style={{
            background: 'radial-gradient(circle, rgba(190, 245, 77, 0.12) 0%, transparent 72%)',
          }}
        />
        <svg className="absolute inset-0 w-full h-full opacity-[0.35]" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <pattern id="epiLightGrid" width="56" height="56" patternUnits="userSpaceOnUse">
              <path d="M 56 0 L 0 0 0 56" fill="none" stroke="rgba(160, 155, 185, 0.18)" strokeWidth="0.6" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#epiLightGrid)" />
          <g fill="none" stroke="rgba(138, 139, 254, 0.14)" strokeWidth="0.9">
            <path d="M -80 280 Q 260 200 560 300 T 1220 250 T 1740 330" />
            <path d="M -60 330 Q 280 250 580 350 T 1240 300 T 1760 380" />
          </g>
        </svg>
      </div>

      <TopBar
        onOpenCommandPalette={() => setIsCommandPaletteOpen(true)}
        onOpenTrustDrawer={() => setIsTrustDrawerOpen(true)}
        trustTier={trust.trustTierLabel}
        isDemo={trust.isDemo}
        demoLabel={trust.demoLabel}
      />

      <main className="flex-1 flex flex-col relative w-full overflow-x-hidden animate-page-in">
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
