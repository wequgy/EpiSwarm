import React from 'react';
import * as Select from '@radix-ui/react-select';
import { Check, ChevronDown } from 'lucide-react';

export interface DarkSelectOption {
  value: string;
  label: string;
  description?: string;
}

interface DarkSelectProps {
  value: string;
  onValueChange: (value: string) => void;
  options: DarkSelectOption[];
  placeholder?: string;
  ariaLabel?: string;
  className?: string;
  disabled?: boolean;
}

export const DarkSelect: React.FC<DarkSelectProps> = ({
  value,
  onValueChange,
  options,
  placeholder = 'Select…',
  ariaLabel,
  className = '',
  disabled = false,
}) => {
  const selected = options.find((o) => o.value === value);

  return (
    <Select.Root value={value} onValueChange={onValueChange} disabled={disabled}>
      <Select.Trigger
        aria-label={ariaLabel}
        className={`inline-flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-[#F8F7FC] border border-[#DCD8E8] text-xs text-[#0F0F0F] hover:border-[#B9B4CC] focus:outline-none focus:border-[#8A8BFE] focus:bg-white focus:ring-2 focus:ring-[#8A8BFE]/20 transition-all disabled:opacity-45 cursor-pointer min-w-0 ${className}`}
      >
        <span className="truncate font-mono text-left">
          {selected ? selected.label : placeholder}
        </span>
        <Select.Icon className="shrink-0 text-[#5C596B]">
          <ChevronDown className="w-3.5 h-3.5" />
        </Select.Icon>
      </Select.Trigger>

      <Select.Portal>
        <Select.Content
          position="popper"
          sideOffset={6}
          className="z-[80] max-h-72 min-w-[var(--radix-select-trigger-width)] max-w-[90vw] overflow-hidden rounded-2xl bg-white/95 backdrop-blur-xl border border-[#DCD8E8] shadow-[0_20px_44px_-14px_rgba(15,15,15,0.22)] text-[#0F0F0F] animate-in fade-in-0 zoom-in-95"
        >
          <Select.Viewport className="p-1.5 space-y-0.5 max-h-68 overflow-y-auto">
            {options.map((opt) => (
              <Select.Item
                key={opt.value}
                value={opt.value}
                className="relative flex items-center justify-between gap-3 px-3 py-2 rounded-xl text-xs text-[#2E2C3A] outline-none cursor-pointer select-none data-[highlighted]:bg-[#EFEFF8] data-[highlighted]:text-[#0F0F0F] data-[state=checked]:bg-[#EDF9D4] data-[state=checked]:text-[#0F0F0F] data-[state=checked]:font-semibold"
              >
                <div className="min-w-0 flex-1">
                  <Select.ItemText>
                    <span className="font-mono block truncate">{opt.label}</span>
                  </Select.ItemText>
                  {opt.description && (
                    <span className="text-[10px] text-[#5C596B] block truncate mt-0.5">{opt.description}</span>
                  )}
                </div>
                <Select.ItemIndicator className="shrink-0 text-[#4D770B]">
                  <Check className="w-3.5 h-3.5" />
                </Select.ItemIndicator>
              </Select.Item>
            ))}
          </Select.Viewport>
        </Select.Content>
      </Select.Portal>
    </Select.Root>
  );
};
