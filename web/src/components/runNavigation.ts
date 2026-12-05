/** Carry the current run between views while keeping view-specific filters local. */
export function runLink(destination: string, jobId: string | null): string {
  if (!jobId) return destination;
  const [path, search] = destination.split('?');
  const params = new URLSearchParams(search);
  params.set('jobId', jobId);
  return `${path}?${params}`;
}
