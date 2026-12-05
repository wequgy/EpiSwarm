// @vitest-environment jsdom
import React, { useEffect } from 'react';
import { createRoot, Root } from 'react-dom/client';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { useLiveRun, UseLiveRunResult } from '../hooks/useLiveRun';
import { api } from '../api/client';

class MockWebSocket {
  static instances: MockWebSocket[] = [];
  static OPEN = 1;
  url: string;
  readyState = 1;
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  sent: string[] = [];

  constructor(url: string) {
    this.url = url;
    MockWebSocket.instances.push(this);
    setTimeout(() => this.onopen?.(), 0);
  }
  send(data: string) {
    this.sent.push(data);
  }
  close() {
    this.readyState = 3;
  }
  emitMessage(obj: any) {
    this.onmessage?.({ data: JSON.stringify(obj) });
  }
  triggerClose() {
    this.readyState = 3;
    this.onclose?.();
  }
}

function mountHook(runId: string | null) {
  let latest!: UseLiveRunResult;
  const container = document.createElement('div');
  document.body.appendChild(container);
  let root: Root;

  const Harness: React.FC<{ id: string | null }> = ({ id }) => {
    const res = useLiveRun(id);
    useEffect(() => {
      latest = res;
    });
    latest = res;
    return null;
  };

  root = createRoot(container);
  root.render(React.createElement(Harness, { id: runId }));

  return {
    get current() {
      return latest;
    },
    rerender(nextId: string | null) {
      root.render(React.createElement(Harness, { id: nextId }));
    },
    unmount() {
      root.unmount();
      container.remove();
    },
  };
}

describe('useLiveRun server-driven hook (Phase R5-D)', () => {
  const origWs = globalThis.WebSocket;

  beforeEach(() => {
    MockWebSocket.instances = [];
    (globalThis as any).WebSocket = MockWebSocket;
    vi.spyOn(api, 'getRunState').mockResolvedValue({
      job_id: 'job_1',
      state: 'running',
      reason: 'Running',
      current_day: 0,
      total_days: 5,
      progress: 0.2,
      user_paused: false,
      backend: 'rule',
    });
  });

  afterEach(() => {
    (globalThis as any).WebSocket = origWs;
    vi.restoreAllMocks();
  });

  it('auto-runs to completion with zero user clicks and responds to ping', async () => {
    const h = mountHook('job_1');
    await new Promise((r) => setTimeout(r, 80));

    const ws = MockWebSocket.instances[0];
    expect(ws.url).toContain('/api/v2/runs/job_1/live?since=0');

    ws.emitMessage({ type: 'ping' });
    ws.emitMessage({ type: 'state', job_id: 'job_1', state: 'running', reason: 'Running', current_day: 0, total_days: 3, progress: 0.33, user_paused: false, backend: 'rule' });
    ws.emitMessage({ type: 'frame', frame: { job_id: 'job_1', day: 0, execution_state: 'running', global_counts: { S: 990, I: 10 }, area_metrics: {}, cumulative_deaths: 0, active_measures: [], narrative_events: [], wall_time_sec: 0.01, agent_days_per_sec: 10000, decisions_per_sec: 0, backend_status: 'rule' } });
    ws.emitMessage({ type: 'frame', frame: { job_id: 'job_1', day: 1, execution_state: 'running', global_counts: { S: 980, I: 20 }, area_metrics: {}, cumulative_deaths: 0, active_measures: [], narrative_events: [], wall_time_sec: 0.01, agent_days_per_sec: 10000, decisions_per_sec: 0, backend_status: 'rule' } });
    ws.emitMessage({ type: 'state', job_id: 'job_1', state: 'completed', reason: 'Completed', current_day: 1, total_days: 2, progress: 1.0, user_paused: false, backend: 'rule' });
    await new Promise((r) => setTimeout(r, 20));

    expect(ws.sent).toContain(JSON.stringify({ type: 'pong' }));
    expect(h.current.state?.state).toBe('completed');
    expect(h.current.frames.map((f) => f.day)).toEqual([0, 1]);
    h.unmount();
  });

  it('reconnects mid-run with since= and resumes with no duplicate or missing days', async () => {
    const h = mountHook('job_reconn');
    await new Promise((r) => setTimeout(r, 80));

    const ws1 = MockWebSocket.instances[0];
    ws1.emitMessage({ type: 'state', job_id: 'job_reconn', state: 'running', reason: 'Running', current_day: 0, total_days: 4, progress: 0.25, user_paused: false, backend: 'rule' });
    ws1.emitMessage({ type: 'frame', frame: { job_id: 'job_reconn', day: 0, execution_state: 'running', global_counts: {}, area_metrics: {}, cumulative_deaths: 0, active_measures: [], narrative_events: [], wall_time_sec: 0.01, agent_days_per_sec: 1000, decisions_per_sec: 0, backend_status: 'rule' } });
    ws1.triggerClose();
    await new Promise((r) => setTimeout(r, 80));

    expect(h.current.state?.state).toBe('running');
    expect(h.current.connection).toBe('reconnecting');

    await new Promise((r) => setTimeout(r, 850));

    expect(MockWebSocket.instances.length).toBeGreaterThanOrEqual(2);
    const ws2 = MockWebSocket.instances[1];
    expect(ws2.url).toContain('since=1');

    ws2.emitMessage({
      type: 'history',
      frames: [
        { job_id: 'job_reconn', day: 1, execution_state: 'running', global_counts: {}, area_metrics: {}, cumulative_deaths: 0, active_measures: [], narrative_events: [], wall_time_sec: 0.01, agent_days_per_sec: 1000, decisions_per_sec: 0, backend_status: 'rule' },
        { job_id: 'job_reconn', day: 2, execution_state: 'running', global_counts: {}, area_metrics: {}, cumulative_deaths: 0, active_measures: [], narrative_events: [], wall_time_sec: 0.01, agent_days_per_sec: 1000, decisions_per_sec: 0, backend_status: 'rule' },
      ],
    });
    await new Promise((r) => setTimeout(r, 20));

    expect(h.current.frames.map((f) => f.day)).toEqual([0, 1, 2]);
    h.unmount();
  });

  it('surfaces backend_error state cleanly without mutating runId', async () => {
    const h = mountHook('job_err');
    await new Promise((r) => setTimeout(r, 20));
    const ws = MockWebSocket.instances[0];
    ws.emitMessage({
      type: 'state',
      job_id: 'job_err',
      state: 'backend_error',
      reason: 'Gemini Decision API failed (HTTP 500)',
      current_day: 2,
      total_days: 10,
      progress: 0.3,
      user_paused: true,
      error: 'Gemini Decision API failed (HTTP 500)',
      backend: 'decision_model',
    });
    await new Promise((r) => setTimeout(r, 20));

    expect(h.current.state?.state).toBe('backend_error');
    expect(h.current.error).toContain('HTTP 500');
    h.unmount();
  });

  it('fetches initial frames immediately and falls back to polling if WS stays silent for 5s', async () => {
    vi.useFakeTimers();
    const getLiveFramesSpy = vi.spyOn(api, 'getLiveFrames').mockResolvedValue([
      {
        job_id: 'job_watchdog',
        day: 0,
        execution_state: 'running',
        global_counts: { S: 100, I: 1 },
        area_metrics: {},
        cumulative_deaths: 0,
        active_measures: [],
        narrative_events: [],
        wall_time_sec: 0.01,
        agent_days_per_sec: 1000,
        decisions_per_sec: 0,
        backend_status: 'rule',
      },
    ]);
    const getRunStateSpy = vi.spyOn(api, 'getRunState').mockResolvedValue({
      job_id: 'job_watchdog',
      state: 'running',
      reason: '',
      current_day: 0,
      total_days: 10,
      progress: 0.1,
      user_paused: false,
      error: null,
      backend: 'rule',
    });

    const h = mountHook('job_watchdog');
    await vi.advanceTimersByTimeAsync(50);

    expect(getLiveFramesSpy).toHaveBeenCalledWith('job_watchdog', 0);
    expect(h.current.frames.map((f) => f.day)).toEqual([0]);
    expect(h.current.delayedPolling).toBe(false);

    // Advance 5000ms with no WS frame/history arriving
    await vi.advanceTimersByTimeAsync(5050);
    expect(h.current.connection).toBe('polling');
    expect(h.current.delayedPolling).toBe(true);

    getLiveFramesSpy.mockRestore();
    getRunStateSpy.mockRestore();
    vi.useRealTimers();
    h.unmount();
  });
});
