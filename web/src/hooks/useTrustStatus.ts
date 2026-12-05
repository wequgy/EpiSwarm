import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';

export interface TrustStatus {
  validationStatus: string;
  targetsPassed: string;
  trustTierLabel: string;
  isDemo: boolean;
  demoLabel: string;
  packStatus: string;
  synthetic: boolean;
  regionLoaded: string | null;
  behaviorModeEffective: string | null;
  backends: Array<{ name: string; available?: boolean; details?: Record<string, any> }>;
  systemHardware: Record<string, any> | null;
  isLoading: boolean;
}

export function useTrustStatus(activeJobId?: string | null): TrustStatus {
  const { data: card, isLoading: loadingCard } = useQuery({
    queryKey: ['validationCard'],
    queryFn: api.getValidationCard,
    staleTime: 60_000,
  });

  const { data: backendsResp, isLoading: loadingBackends } = useQuery({
    queryKey: ['backends'],
    queryFn: api.getBackends,
    staleTime: 30_000,
  });

  const { data: systemHw, isLoading: loadingSystem } = useQuery({
    queryKey: ['systemHardware'],
    queryFn: api.getSystemHardware,
    staleTime: 60_000,
  });

  const { data: runState } = useQuery({
    queryKey: ['runStateTrust', activeJobId],
    queryFn: () => api.getRunState(activeJobId!),
    enabled: !!activeJobId,
    staleTime: 10_000,
  });

  const validationStatus = card?.status || 'UNCALIBRATED';
  const targetsPassed = card?.targets_passed || '0/0';

  const trustTierLabel =
    validationStatus === 'VALIDATED'
      ? `Validated (${targetsPassed})`
      : validationStatus === 'PARTIALLY_VALIDATED'
        ? `Partially Validated (${targetsPassed})`
        : validationStatus === 'UNVALIDATED'
          ? `Unvalidated (${targetsPassed})`
          : 'Uncalibrated';

  const synthetic = runState?.synthetic ?? true;
  const packStatus = runState?.pack_status || (synthetic ? 'synthetic' : 'sourced');
  const regionLoaded = runState?.region_loaded || null;
  const isDemo = synthetic || packStatus === 'synthetic' || packStatus === 'assumed';
  const demoLabel = regionLoaded
    ? `${isDemo ? 'SYNTHETIC / DEMO' : 'REGION'}: ${regionLoaded}`
    : isDemo
      ? 'SYNTHETIC / DEMO'
      : 'AUTHORITY DATA';

  return {
    validationStatus,
    targetsPassed,
    trustTierLabel,
    isDemo,
    demoLabel,
    packStatus,
    synthetic,
    regionLoaded,
    behaviorModeEffective: runState?.behavior_mode_effective || runState?.backend || null,
    backends: backendsResp?.backends || [],
    systemHardware: systemHw || null,
    isLoading: loadingCard || loadingBackends || loadingSystem,
  };
}
