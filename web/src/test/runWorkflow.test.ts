import { afterEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError } from '../api/client';
import { runLink } from '../components/runNavigation';

afterEach(() => vi.unstubAllGlobals());

describe('live run controls', () => {
  const calls = [
    () => api.pauseLiveRun('run'),
    () => api.resumeLiveRun('run'),
    () => api.stopLiveRun('run'),
    () => api.retryLiveRun('run'),
    () => api.continueRuleLiveRun('run'),
    () => api.stepLiveRun('run', 2),
    () => api.injectLiveIntervention('run', {}),
    () => api.branchLiveRun('run', { branch_job_id: 'child' }),
  ];
  it.each(calls.map((call) => [call] as const))('rejects a failed mutation', async (call) => {
    vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ detail: 'Run is closed' }), { status: 409 }));
    await expect(call()).rejects.toMatchObject({ name: 'ApiError', message: 'Run is closed', statusCode: 409 });
  });
  it('handles a non-JSON gateway failure', async () => {
    vi.stubGlobal('fetch', async () => new Response('unavailable', { status: 503 }));
    await expect(api.stopLiveRun('run')).rejects.toBeInstanceOf(ApiError);
  });
  it('delivers the server acknowledgement', async () => {
    vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ branch_job_id: 'child' })));
    await expect(api.branchLiveRun('run', { branch_job_id: 'child' })).resolves.toEqual({ branch_job_id: 'child' });
  });
});

describe('run navigation', () => {
  it('preserves the destination view and encodes run IDs', () => {
    expect(runLink('/insights?tab=spatial', 'a/b +')).toBe('/insights?tab=spatial&jobId=a%2Fb+%2B');
    expect(runLink('/case-file', null)).toBe('/case-file');
  });
});
