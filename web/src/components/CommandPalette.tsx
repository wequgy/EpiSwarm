import React, { useState } from 'react';
import * as Dialog from '@radix-ui/react-dialog';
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
    <Dialog.Root open={isOpen} onOpenChange={(open) => { if (!open) onClose(); }}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-50 bg-[#142A24]/50" />
        <Dialog.Content className="fixed left-1/2 top-[min(12vh,6rem)] z-50 w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 overflow-hidden rounded-xl border border-[#E2E8F0] bg-white shadow-xl" aria-describedby={undefined}>
          <Dialog.Title className="sr-only">Search workspaces</Dialog.Title>
        <div className="flex items-center px-4 py-3 border-b border-[#E2E8F0] bg-[#F8FAFC]">
          <Search className="w-4 h-4 text-[#64748B] mr-3" />
          <input
            aria-label="Search views and actions"
            type="text"
            className="flex-1 bg-transparent text-[#0F172A] placeholder:text-[#64748B] text-sm focus:outline-none"
            placeholder="Search views, parameters, demos, or actions (Ctrl+K)..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            autoFocus
          />
          <button
            onClick={onClose}
            aria-label="Close search"
            className="p-1 rounded-full text-[#64748B] hover:text-[#0F172A] hover:bg-[#F1F5F9] transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="max-h-[min(24rem,62dvh)] overflow-y-auto p-2">
          {filtered.length === 0 ? (
            <div className="p-6 text-center text-sm text-[#64748B]">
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
                  className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-left hover:bg-[#E9F2EC] transition-colors group"
                >
                  <div className="flex items-center gap-3">
                    <div className="p-1.5 rounded-lg bg-[#F4F6F2] text-[#64748B] group-hover:bg-[#DBEAFE] group-hover:text-[#0F172A] transition-colors">
                      <Icon className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="text-sm font-medium text-[#0F172A]">{item.label}</div>
                      <div className="text-xs text-[#64748B]">{item.category}</div>
                    </div>
                  </div>
                  <span className="text-xs text-[#64748B] font-mono">Jump ↵</span>
                </button>
              );
            })
          )}
        </div>

        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
};
