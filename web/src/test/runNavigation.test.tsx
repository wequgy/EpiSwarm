// @vitest-environment jsdom
import React, { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { App } from '../App';

// Isolate navigation from external APIs and chart rendering.
vi.mock('../hooks/useTrustStatus', () => ({ useTrustStatus: () => ({}) }));
vi.mock('../components/TrustDrawer', () => ({ TrustDrawer: () => null }));
vi.mock('../pages/CaseFile', () => ({ CaseFile: () => <p>Case editor</p> }));
vi.mock('../pages/Insights', () => ({ Insights: () => <p>Run insights</p> }));

it('restores run context through a legacy link, navigation and browser history', async () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  window.history.replaceState({}, '', '/results/synthetic-run-7');
  const root = createRoot(document.body.appendChild(document.createElement('div')));
  try {
    await act(async () => { root.render(<App />); });
    expect(window.location.pathname + window.location.search).toBe('/insights?jobId=synthetic-run-7');
    const cases = document.querySelector<HTMLAnchorElement>('nav a[href^="/case-file"]')!;
    await act(async () => { cases.click(); });
    expect(window.location.pathname + window.location.search).toBe('/case-file?jobId=synthetic-run-7');
    await act(async () => {
      const back = new Promise<void>((done) => window.addEventListener('popstate', () => done(), { once: true }));
      window.history.back();
      await back;
    });
    expect(document.body.textContent).toContain('Run insights');
    expect(window.location.search).toBe('?jobId=synthetic-run-7');
    await act(async () => {
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }));
    });
    expect(document.activeElement?.getAttribute('placeholder')).toContain('Search views');
  } finally {
    await act(async () => { root.unmount(); });
    vi.unstubAllGlobals();
  }
});
