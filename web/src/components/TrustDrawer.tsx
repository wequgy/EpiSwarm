import React from 'react';
import { Shield, CheckCircle2, AlertTriangle, Database, Cpu, X } from 'lucide-react';
import { useTrustStatus } from '../hooks/useTrustStatus';

interface TrustDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  activeJobId?: string | null;
}

export const TrustDrawer: React.FC<TrustDrawerProps> = ({ isOpen, onClose, activeJobId }) => {
  const trust = useTrustStatus(activeJobId);

  if (!isOpen) return null;

  const isValidated = trust.validationStatus === 'VALIDATED';
  const hw = trust.systemHardware || {};

  return (
    <div className="fixed inset-0 z-50 overflow-hidden bg-[#0F0F0F]/35 backdrop-blur-[2px]">
      <div className="absolute inset-y-0 right-0 max-w-full flex pl-10">
        <div className="w-screen max-w-md bg-[#F6F5FA] border-l border-[#E2DFEC] shadow-2xl flex flex-col text-[#0F0F0F]">
          <div className="px-6 py-4 border-b border-[#E2DFEC] flex items-center justify-between bg-white">
            <div className="flex items-center gap-3">
              <div className="p-2 bg-[#EFEFF8] text-[#6E6FF5] rounded-xl border border-[#D8D5EB]">
                <Shield className="w-4 h-4" strokeWidth={1.85} />
              </div>
              <div>
                <h2 className="text-sm font-semibold text-[#0F0F0F]">Trust, Data &amp; Provenance</h2>
                <p className="text-[11px] text-[#5C596B]">Live validation card, pack provenance &amp; runtime</p>
              </div>
            </div>
            <button
              onClick={onClose}
              className="p-1.5 rounded-full text-[#5C596B] hover:text-[#0F0F0F] hover:bg-[#EFEFF6] transition-colors"
              aria-label="Close Trust Drawer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="flex-1 overflow-y-auto p-6 space-y-6">
            <div className="surface-hero-dark rounded-2xl p-4 text-white space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium uppercase tracking-wider text-[#D0CDDB]">
                  Validation Status
                </span>
                <span
                  className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium ${
                    isValidated
                      ? 'bg-[#BEF54D] text-[#0F0F0F]'
                      : 'bg-white/10 text-[#FDE68A] border border-[#FBBF24]/35'
                  }`}
                >
                  {isValidated ? (
                    <CheckCircle2 className="w-3 h-3 mr-1" />
                  ) : (
                    <AlertTriangle className="w-3 h-3 mr-1" />
                  )}
                  {trust.trustTierLabel}
                </span>
              </div>
              <p className="text-xs text-[#D0CDDB] leading-relaxed">
                Derived from <code className="font-mono text-[11px] text-[#B7E56A]">/api/v1/validation/card</code> ({trust.validationStatus}, targets passed: {trust.targetsPassed}).
                {trust.regionLoaded && (
                  <>
                    {' '}Active region: <code className="font-mono text-[11px] text-[#8A8BFE]">{trust.regionLoaded}</code> ({trust.packStatus}).
                  </>
                )}
              </p>
            </div>

            <div className="space-y-2.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#5C596B] flex items-center gap-1.5">
                <Database className="w-3.5 h-3.5 text-[#6E6FF5]" /> Evidence Hierarchy
              </h3>
              <div className="space-y-2">
                {[
                  { dot: 'bg-[#6E6FF5]', title: 'Class A: User Supplied', desc: 'Authority CSV uploads, SHA-256 checksummed locally.' },
                  { dot: 'bg-[#1E7A60]', title: 'Class B: Sourced / Derived', desc: 'Derived from checksummed regional surveillance or census files.' },
                  { dot: 'bg-[#B87914]', title: 'Class C: Assumed Defaults', desc: 'Explicitly tagged prior parameters pending local calibration.' },
                  { dot: 'bg-[#9B96AC]', title: 'Class D: Synthetic / Demo', desc: 'Synthetic fixture packs; flagged with persistent SYNTHETIC DATA banners.' },
                ].map((item) => (
                  <div key={item.title} className="p-3 rounded-xl border border-[#E2DFEC] bg-white flex items-start gap-3">
                    <span className={`w-2 h-2 rounded-full ${item.dot} mt-1.5 shrink-0`} />
                    <div>
                      <div className="text-xs font-semibold text-[#0F0F0F]">{item.title}</div>
                      <div className="text-[11px] text-[#5C596B]">{item.desc}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <div className="space-y-2.5">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-[#5C596B] flex items-center gap-1.5">
                <Cpu className="w-3.5 h-3.5 text-[#0F0F0F]" /> Runtime &amp; Backends (Live)
              </h3>
              <div className="p-3.5 rounded-2xl border border-[#E2DFEC] bg-white space-y-2 text-xs">
                <div className="flex justify-between items-center py-1 border-b border-[#EFEFF6]">
                  <span className="text-[#5C596B]">CPU / RAM</span>
                  <span className="font-mono text-[#0F0F0F] tabular-nums">
                    {hw.cpu_cores ? `${hw.cpu_cores} cores` : '—'}
                    {hw.total_ram_gb ? ` · ${hw.total_ram_gb} GB` : ''}
                  </span>
                </div>
                <div className="flex justify-between items-center py-1 border-b border-[#EFEFF6]">
                  <span className="text-[#5C596B]">Platform</span>
                  <span className="font-mono text-[#0F0F0F]">
                    {hw.python_version || hw.os || 'Available via /api/v1/system'}
                  </span>
                </div>
                {trust.backends.map((b) => (
                  <div key={b.name} className="flex justify-between items-center py-1 border-b border-[#EFEFF6] last:border-b-0">
                    <span className="text-[#5C596B] font-mono">{b.name}</span>
                    <span className={`font-mono font-medium ${b.available ? 'text-[#1E7A60]' : 'text-[#5C596B]'}`}>
                      {b.available ? 'available' : b.details?.reason || 'unavailable'}
                    </span>
                  </div>
                ))}
                {trust.behaviorModeEffective && (
                  <div className="flex justify-between items-center pt-1">
                    <span className="text-[#5C596B]">Active Run Behavior</span>
                    <span className="font-mono text-[#0F0F0F] bg-[#BEF54D] px-2.5 py-0.5 rounded-full font-semibold">
                      {trust.behaviorModeEffective}
                    </span>
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="p-4 border-t border-[#E2DFEC] bg-white flex justify-end">
            <button
              onClick={onClose}
              className="px-4 py-1.5 rounded-full bg-[#0F0F0F] text-white text-xs font-medium hover:bg-[#262626] transition-colors"
            >
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
