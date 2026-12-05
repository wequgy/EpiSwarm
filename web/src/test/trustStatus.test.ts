// @vitest-environment jsdom
import { describe, it, expect, vi, afterEach } from 'vitest';
import React from 'react';
import { createRoot } from 'react-dom/client';
import { act } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useTrustStatus } from '../hooks/useTrustStatus';

describe('useTrustStatus shared trust hook', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('derives validation status, backends, and system hardware from API without hard-coded Tier 1', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (url.includes('/validation/card')) {
          return new Response(JSON.stringify({ status: 'UNVALIDATED', targets_passed: '0/2' }), { status: 200 });
        }
        if (url.includes('/backends')) {
          return new Response(JSON.stringify({ backends: [{ name: 'gemini_decision', available: true }] }), { status: 200 });
        }
        if (url.includes('/system')) {
          return new Response(JSON.stringify({ cpu_cores: 8, total_ram_gb: 16 }), { status: 200 });
        }
        return new Response(JSON.stringify({}), { status: 200 });
      }) as any
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const capturedRef: { current: ReturnType<typeof useTrustStatus> | null } = { current: null };
    const Probe = () => {
      capturedRef.current = useTrustStatus(null);
      return null;
    };

    const div = document.createElement('div');
    const root = createRoot(div);
    await act(async () => {
      root.render(
        React.createElement(QueryClientProvider, { client: qc }, React.createElement(Probe))
      );
    });
    await new Promise((r) => setTimeout(r, 50));

    expect(capturedRef.current?.validationStatus).toBe('UNVALIDATED');
    expect(capturedRef.current?.trustTierLabel).toBe('Unvalidated (0/2)');
    expect(capturedRef.current?.backends[0]?.name).toBe('gemini_decision');
    expect(capturedRef.current?.systemHardware?.cpu_cores).toBe(8);
    root.unmount();
  });
});
