import React from 'react';
import { ShieldAlert, ShieldCheck, Shield } from 'lucide-react';

interface TrustBadgeProps {
  status?: string;
  size?: 'sm' | 'md' | 'lg';
}

export const TrustBadge: React.FC<TrustBadgeProps> = ({ status = 'UNCALIBRATED', size = 'md' }) => {
  const norm = status.toUpperCase();

  const sizeClasses = {
    sm: 'px-2.5 py-0.5 text-[11px]',
    md: 'px-3 py-1 text-xs',
    lg: 'px-3.5 py-1.5 text-sm',
  }[size];

  if (norm.includes('UNVALIDATED')) {
    return (
      <span className={`inline-flex items-center gap-1.5 rounded-full font-semibold bg-[#FDEEEF] text-[#C24150] border border-[#F2BCC1] ${sizeClasses}`}>
        <ShieldAlert className="w-3.5 h-3.5" />
        UNVALIDATED
      </span>
    );
  }

  if (norm.includes('COMPROMISED')) {
    return (
      <span className={`inline-flex items-center gap-1.5 rounded-full font-semibold bg-[#FDEEEF] text-[#C24150] border border-[#C24150] ${sizeClasses}`}>
        <ShieldAlert className="w-3.5 h-3.5" />
        COMPROMISED
      </span>
    );
  }

  if (norm.includes('VALIDATED') && !norm.includes('PARTIAL') && !norm.includes('UN')) {
    return (
      <span className={`inline-flex items-center gap-1.5 rounded-full font-semibold bg-[#EFF6FF] text-[#1E7A60] border border-[#BEE3D8] ${sizeClasses}`}>
        <ShieldCheck className="w-3.5 h-3.5" />
        VALIDATED
      </span>
    );
  }

  if (norm.includes('PARTIALLY')) {
    return (
      <span className={`inline-flex items-center gap-1.5 rounded-full font-semibold bg-[#FFF6E5] text-[#9E6A12] border border-[#F2D59B] ${sizeClasses}`}>
        <Shield className="w-3.5 h-3.5" />
        PARTIAL
      </span>
    );
  }

  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full font-semibold bg-[#F1F5F9] text-[#64748B] border border-[#E2E8F0] ${sizeClasses}`}>
      <Shield className="w-3.5 h-3.5" />
      UNCALIBRATED
    </span>
  );
};
