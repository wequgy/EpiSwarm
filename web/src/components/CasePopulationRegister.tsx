import { useMemo, useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../api/client';

export function CasePopulationRegister({ caseId, hasRegister }: { caseId: string; hasRegister: boolean }) {
  const client = useQueryClient();
  const key = ['authorityPopulation', caseId];
  const [requestedSize, setSize] = useState<number>();
  const register = useQuery({ queryKey: key, queryFn: () => api.getAuthorityPopulation(caseId), enabled: hasRegister });
  const sample = useMutation({ mutationFn: (count: number) => api.buildAuthorityPopulationSample(caseId, count) });
  const attach = useMutation({
    mutationFn: (data: FormData) => api.registerAuthorityPopulation(caseId, data),
    onSuccess: async (data) => {
      client.setQueryData(key, data);
      sample.reset();
      await Promise.all([
        client.invalidateQueries({ queryKey: ['caseFile', caseId] }),
        client.invalidateQueries({ queryKey: ['caseFiles'] }),
        client.invalidateQueries({ queryKey: ['compiledCase', caseId] }),
      ]);
    },
  });

  const [residentId, setResidentId] = useState(0);
  const inspect = useMutation({
    mutationFn: ({ sampleId, id }: { sampleId: string; id: number }) => api.getAuthoritySampleResident(caseId, sampleId, id),
  });

  function submitRegister(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    data.set('column_mapping', JSON.stringify({
      area_id: data.get('area_id_header'),
      name: data.get('name_header'),
      population: data.get('population_header'),
    }));
    for (const name of ['area_id_header', 'name_header', 'population_header']) data.delete(name);
    if (!data.get('expected_total')) data.delete('expected_total');
    const demographicFile = data.get('demographic_file');
    if (demographicFile instanceof File && demographicFile.size > 0) {
      const sex = String(data.get('demographic_sex_header') ?? '').trim();
      data.set('demographic_mapping', JSON.stringify({
        area_id: data.get('demographic_area_header'),
        age_band: data.get('demographic_age_header'),
        population: data.get('demographic_population_header'),
        ...(sex ? { sex } : {}),
      }));
    } else {
      for (const name of ['demographic_file', 'demographic_source', 'demographic_date']) data.delete(name);
    }
    for (const name of ['demographic_area_header', 'demographic_age_header',
                        'demographic_population_header', 'demographic_sex_header']) data.delete(name);
    attach.mutate(data);
  }

  const attached = register.data;
  const size = requestedSize ?? Math.min(1000, attached?.source_population ?? 1000);
  const currentSample = sample.data?.dataset_sha256 === attached?.dataset_sha256 ? sample.data : undefined;
  const rangesByArea = useMemo(() => {
    const grouped = new Map<string, NonNullable<typeof currentSample>['ranges']>();
    for (const range of currentSample?.ranges ?? []) {
      const group = grouped.get(range.area_id) ?? [];
      group.push(range);
      grouped.set(range.area_id, group);
    }
    return grouped;
  }, [currentSample]);

  return (
    <details className="surface-panel rounded-xl p-4">
      <summary className="cursor-pointer text-sm font-semibold">Authority population dataset</summary>
      <p className="my-3 text-sm text-[var(--color-muted)]">
        Upload an aggregate CSV with one row per area. Use the exact headers in your file.
      </p>
      <form onSubmit={submitRegister} className="grid gap-3 text-sm sm:grid-cols-2">
        <label>Aggregate CSV <input className="epi-input block w-full" name="file" type="file" accept=".csv,text/csv" required /></label>
        <label>Source or citation <input className="epi-input block w-full" name="source" required maxLength={500} /></label>
        <label>Reference date <input className="epi-input block w-full" name="reference_date" type="date" required /></label>
        <label>Control total (optional) <input className="epi-input block w-full" name="expected_total" type="number" min={1} /></label>
        <label>Area ID header <input className="epi-input block w-full" name="area_id_header" defaultValue="area_id" required /></label>
        <label>Area name header <input className="epi-input block w-full" name="name_header" defaultValue="name" required /></label>
        <label>Resident count header <input className="epi-input block w-full" name="population_header" defaultValue="population" required /></label>
          <details className="sm:col-span-2 rounded-lg border border-[var(--color-border)] p-3">
          <summary className="cursor-pointer font-medium">Optional age and sex controls</summary>
          <p className="my-2 text-[var(--color-muted)]">Use joint counts by area and age band. Include sex only when the CSV contains joint counts by area, age band, and sex.</p>
          <div className="grid gap-3 sm:grid-cols-2">
            <label>Demographic CSV <input className="epi-input block w-full" name="demographic_file" type="file" accept=".csv,text/csv" /></label>
            <label>Demographic source <input className="epi-input block w-full" name="demographic_source" maxLength={500} /></label>
            <label>Demographic reference date <input className="epi-input block w-full" name="demographic_date" type="date" /></label>
            <label>Area ID header <input className="epi-input block w-full" name="demographic_area_header" defaultValue="area_id" /></label>
            <label>Age band header <input className="epi-input block w-full" name="demographic_age_header" defaultValue="age_band" /></label>
            <label>Resident count header <input className="epi-input block w-full" name="demographic_population_header" defaultValue="population" /></label>
            <label>Sex header (optional) <input className="epi-input block w-full" name="demographic_sex_header" placeholder="sex" /></label>
          </div>
        </details>
        <button type="submit" disabled={attach.isPending || sample.isPending} className="epi-button self-end">
          {attach.isPending ? 'Registering…' : 'Validate and register'}
        </button>
      </form>
      {(attach.error || register.error) && <p role="alert" className="mt-3 text-sm">{(attach.error || register.error)?.message}</p>}
      {attached && (
        <div className="mt-4 space-y-3 border-t border-[var(--color-border)] pt-4 text-sm">
          <p><strong>{attached.source_population.toLocaleString()} residents</strong> across {attached.areas.length} areas</p>
          <p>{attached.provenance.source} · {attached.provenance.reference_date}</p>
          <p>Unavailable dimensions: {attached.missing_dimensions.join(', ')}. Simulation requires additional inputs.</p>
          {attached.demographic_provenance && <p>{attached.demographic_cells?.length} joint demographic cells · {attached.demographic_provenance.source}</p>}
          <p className="break-all font-mono text-xs">Dataset SHA-256 {attached.dataset_sha256}</p>
          <div className="max-h-64 overflow-auto" tabIndex={0} aria-label="Registered areas and synthetic allocation">
            <table className="w-full text-left">
              <thead><tr><th scope="col">Area</th><th scope="col">Residents</th>{currentSample && <th scope="col">Synthetic ID range</th>}</tr></thead>
              <tbody>
                {attached.areas.map(area => (
                  <tr key={area.id} className="border-t border-[var(--color-border)]">
                    <th scope="row" className="py-2 font-medium">{area.name} <span className="font-mono text-xs">({area.id})</span></th>
                    <td>{area.population.toLocaleString()}</td>
                    {currentSample && <td>
                      {(rangesByArea.get(area.id) ?? []).map(range => (
                        <div key={range.first_id}>
                          {[range.age_band, range.sex].filter(Boolean).join(' · ')} {range.first_id}–{range.first_id + range.count - 1}
                        </div>
                      ))}
                    </td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <form className="flex flex-wrap items-end gap-3" onSubmit={event => { event.preventDefault(); sample.mutate(size); }}>
            <label>Synthetic records <input className="epi-input block" type="number" value={size}
              onChange={event => setSize(Number(event.target.value))} min={attached.areas.length}
              max={Math.min(attached.source_population, 10_000_000)} required /></label>
            <button className="epi-button" type="submit" disabled={sample.isPending || attach.isPending}>
              {sample.isPending ? 'Allocating…' : 'Persist area sample'}
            </button>
          </form>
          {!!currentSample?.positive_cells_without_records && (
            <p>{currentSample.positive_cells_without_records} populated source cells have no records at this sample size.</p>
          )}
          {sample.error && <p role="alert">{sample.error.message}</p>}
          {currentSample && (
            <>
              <a className="break-all text-[var(--color-focus)] underline"
                href={`/api/v2/case-files/${encodeURIComponent(caseId)}/population-register/sample/${currentSample.sample_sha256}`}>
                Open allocation manifest · {currentSample.computational_records.toLocaleString()} records
              </a>
              <form className="flex flex-wrap items-end gap-3" onSubmit={event => {
                event.preventDefault();
                inspect.mutate({ sampleId: currentSample.sample_sha256, id: residentId });
              }}>
                <label>Synthetic ID <input className="epi-input block" type="number" value={residentId} min={0}
                  max={currentSample.computational_records - 1} onChange={event => setResidentId(Number(event.target.value))} required /></label>
                <button type="submit" className="epi-button" disabled={inspect.isPending}>Inspect record</button>
              </form>
              {inspect.data?.sample_sha256 === currentSample.sample_sha256 && (
                <p role="status">Synthetic ID {inspect.data.synthetic_id} · Area {inspect.data.area_id} · Age band {inspect.data.age_band ?? 'unavailable'} · Sex {inspect.data.sex ?? 'unavailable'}</p>
              )}
              {inspect.error && <p role="alert">{inspect.error.message}</p>}
            </>
          )}
        </div>
      )}
    </details>
  );
}
