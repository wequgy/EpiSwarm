import React, { useState, useEffect } from 'react';
import { runLink } from './runNavigation';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  Search,
  Sliders,
  Play,
  FileText,
  BarChart2,
  Shield,
  Layers,
  Hospital,
  GitBranch,
  X,
} from 'lucide-react';

interface CommandPaletteProps {
  isOpen: boolean;
  onClose: () => void;
  onOpenTrustDrawer: () => void;
}

export const CommandPalette: React.FC<CommandPaletteProps> = ({
  isOpen,
  onClose,
  onOpenTrustDrawer,
}) => {
  const [query, setQuery] = useState('');
  const navigate = useNavigate();
  const [search] = useSearchParams();
  const openView = (path: string) => navigate(runLink(path, search.get('jobId')));

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && isOpen) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const items = [
    { label: 'Mode: Case File (Authority Intake)', category: 'Modes', icon: FileText, action: () => openView('/case-file') },
    { label: 'Mode: Simulate (Live Stage)', category: 'Modes', icon: Play, action: () => openView('/simulate') },
    { label: 'Mode: Insights & Policy Optimization', category: 'Modes', icon: BarChart2, action: () => openView('/insights') },
    { label: 'Demo: London Wave 1 Benchmark', category: 'Case Files', icon: Layers, action: () => openView('/case-file?case=case_london_wave1') },
    { label: 'Demo: Sandbox Mini-City (Fast Tests)', category: 'Case Files', icon: Layers, action: () => openView('/case-file?case=case_sandbox') },
    { label: 'Insights: Trajectories & Ribbons', category: 'Insights', icon: BarChart2, action: () => openView('/insights?tab=trajectories') },
    { label: 'Insights: Spatial Diorama & Arrival Times', category: 'Insights', icon: Layers, action: () => openView('/insights?tab=spatial') },
    { label: 'Insights: Hospital & ICU Bed Demand', category: 'Insights', icon: Hospital, action: () => openView('/insights?tab=capacity') },
    { label: 'Insights: Vulnerability & Demographic Equity', category: 'Insights', icon: BarChart2, action: () => openView('/insights?tab=equity') },
    { label: 'Insights: Counterfactual Compare & Branching', category: 'Insights', icon: GitBranch, action: () => openView('/insights?tab=compare') },
    { label: 'Insights: Pareto Frontier & Optimization', category: 'Insights', icon: Sliders, action: () => openView('/insights?tab=pareto') },
    { label: 'Insights: AI Policy Advisor Chat', category: 'Insights', icon: FileText, action: () => openView('/insights?tab=advisor') },
    { label: 'Insights: Calibration Studio (SMC-ABC)', category: 'Insights', icon: Sliders, action: () => openView('/insights?tab=calibration') },
    { label: 'Trust & Data: Empirical Validation & Ledger', category: 'Trust & Data', icon: Shield, action: () => { onClose(); onOpenTrustDrawer(); } },
  ];

  const filtered = items.filter(i =>
    i.label.toLowerCase().includes(query.toLowerCase()) ||
    i.category.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-20 bg-[#0F0F0F]/35 backdrop-blur-sm animate-in fade-in duration-150">
      <div className="w-full max-w-2xl bg-white rounded-2xl shadow-2xl border border-[#E2DFEC] overflow-hidden">
        <div className="flex items-center px-4 py-3 border-b border-[#E2DFEC] bg-[#F8F7FC]">
          <Search className="w-4 h-4 text-[#5C596B] mr-3" />
          <input
            type="text"
            className="flex-1 bg-transparent text-[#0F0F0F] placeholder:text-[#7C788C] text-sm focus:outline-none"
            placeholder="Search views, parameters, demos, or actions (Ctrl+K)..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            autoFocus
          />
          <button
            onClick={onClose}
            className="p-1 rounded-full text-[#5C596B] hover:text-[#0F0F0F] hover:bg-[#EFEFF6] transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="max-h-96 overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <div className="p-6 text-center text-sm text-[#5C596B]">
              No results found for "{query}".
            </div>
          ) : (
            filtered.map((item, idx) => {
              const Icon = item.icon;
              return (
                <button
                  key={idx}
                  onClick={() => {
                    item.action();
                    onClose();
                  }}
                  className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-left hover:bg-[#EFEFF8] transition-colors group"
                >
                  <div className="flex items-center gap-3">
                    <div className="p-1.5 rounded-lg bg-[#F4F3F8] text-[#5C596B] group-hover:bg-[#BEF54D] group-hover:text-[#0F0F0F] transition-colors">
                      <Icon className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="text-sm font-medium text-[#0F0F0F]">{item.label}</div>
                      <div className="text-xs text-[#5C596B]">{item.category}</div>
                    </div>
                  </div>
                  <span className="text-xs text-[#7C788C] font-mono">Jump ↵</span>
                </button>
              );
            })
          )}
        </div>

        <div className="px-4 py-2 border-t border-[#E2DFEC] bg-[#F8F7FC] flex items-center justify-between text-xs text-[#5C596B]">
          <span>Tip: Press <kbd className="px-1.5 py-0.5 bg-white border border-[#DCD8E8] text-[#0F0F0F] rounded font-mono">Esc</kbd> to exit</span>
          <span className="text-[#6E6FF5] font-medium">EpiSwarm Studio</span>
        </div>
      </div>
    </div>
  );
};

