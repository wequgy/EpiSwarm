import { useQuery } from '@tanstack/react-query';
import { api } from '../api/client';

export function RunPopulationSummary({ jobId }: { jobId: string }) {
  const { data, isPending, isError } = useQuery({
    queryKey: ['runPopulation', jobId],
    queryFn: () => api.getRunState(jobId),
    enabled: Boolean(jobId),
    staleTime: 60_000,
  });
  if (!jobId) return null;
  const population = data?.job_id === jobId ? data.run_population : null;

  return (
    <section aria-label="Run population" className="surface-panel rounded-xl px-4 py-3 text-sm text-[var(--color-ink)]">
      {population ? (
        <dl className="flex flex-wrap gap-x-8 gap-y-2 tabular-nums">
          <div><dt className="text-xs text-[var(--color-muted)]">Residents in run input</dt><dd>{population.represented.toLocaleString()}</dd></div>
          <div><dt className="text-xs text-[var(--color-muted)]">Areas in run input</dt><dd>{population.areas.toLocaleString()}</dd></div>
          <div><dt className="text-xs text-[var(--color-muted)]">Synthetic agents</dt><dd>{population.simulated.toLocaleString()}</dd></div>
          <div><dt className="text-xs text-[var(--color-muted)]">Sampling method</dt><dd>Proportional by area</dd></div>
          <div><dt className="text-xs text-[var(--color-muted)]">Trajectory count basis</dt><dd>Simulated agent counts</dd></div>
        </dl>
      ) : (
        <p className="text-[var(--color-muted)]">{isPending ? 'Loading run population…' : isError ? 'Unable to load run population.' : 'Run population details are unavailable from the recorded manifest.'}</p>
      )}
    </section>
  );
}
