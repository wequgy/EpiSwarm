import React from 'react';
import { Slot } from '@radix-ui/react-slot';
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import { Loader2 } from 'lucide-react';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export type EpiButtonVariant =
  | 'primary'
  | 'secondary'
  | 'secondaryLight'
  | 'tertiary'
  | 'glass'
  | 'destructive';

export type EpiButtonSize = 'sm' | 'md' | 'lg';

const VARIANT_CLASSES: Record<EpiButtonVariant, string> = {
  primary:
    'bg-[#CCF381] hover:bg-[#D7F79B] active:bg-[#BEE86E] text-[#163047] font-semibold border border-[#B6E263]/80 shadow-[0_8px_20px_rgba(22,48,71,0.14)] focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2',
  secondary:
    'bg-[#264867] hover:bg-[#1E3B56] active:bg-[#163047] text-white font-semibold border border-[#1E3B56] shadow-xs focus-visible:ring-2 focus-visible:ring-[#CCF381] focus-visible:ring-offset-2',
  secondaryLight:
    'bg-white hover:bg-[#F3F7FB] active:bg-[#E8F0F8] text-[#0F2236] font-medium border border-[#D8E3EE] shadow-2xs focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2',
  tertiary:
    'bg-transparent hover:bg-[#EAF2FA] active:bg-[#DCE9F6] text-[#264867] font-medium border border-transparent hover:border-[#D8E3EE] focus-visible:ring-2 focus-visible:ring-[#2563EB] focus-visible:ring-offset-2',
  glass:
    'bg-white/15 hover:bg-white/25 active:bg-white/30 text-white font-medium border border-white/25 backdrop-blur-md focus-visible:ring-2 focus-visible:ring-[#CCF381] focus-visible:ring-offset-2',
  destructive:
    'bg-rose-600 hover:bg-rose-700 active:bg-rose-800 text-white font-semibold border border-rose-700 shadow-xs focus-visible:ring-2 focus-visible:ring-rose-500 focus-visible:ring-offset-2',
};

const SIZE_CLASSES: Record<EpiButtonSize, string> = {
  sm: 'h-8 px-3 text-xs gap-1.5',
  md: 'h-9 px-4 text-xs gap-1.5',
  lg: 'h-10 px-5 text-sm gap-2',
};

export function epiButtonClasses({
  variant = 'primary',
  size = 'md',
  className,
}: {
  variant?: EpiButtonVariant;
  size?: EpiButtonSize;
  className?: string;
} = {}) {
  return cn(
    'inline-flex items-center justify-center rounded-full whitespace-nowrap select-none transition-all duration-150 cursor-pointer disabled:opacity-45 disabled:pointer-events-none focus:outline-none',
    VARIANT_CLASSES[variant],
    SIZE_CLASSES[size],
    className
  );
}

export interface EpiButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: EpiButtonVariant;
  size?: EpiButtonSize;
  loading?: boolean;
  asChild?: boolean;
}

export const EpiButton = React.forwardRef<HTMLButtonElement, EpiButtonProps>(
  ({ variant = 'primary', size = 'md', loading = false, asChild = false, disabled, className, children, ...props }, ref) => {
    const Comp = asChild ? Slot : 'button';
    return (
      <Comp
        ref={ref}
        disabled={disabled || loading}
        className={epiButtonClasses({ variant, size, className })}
        {...props}
      >
        {loading && !asChild ? <Loader2 className="w-3.5 h-3.5 animate-spin shrink-0" aria-hidden="true" /> : null}
        {children}
      </Comp>
    );
  }
);

EpiButton.displayName = 'EpiButton';
