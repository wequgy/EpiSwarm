import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../api/client';
import { LiveDayFrame, RunnerStatePayload } from '../api/types';

export type ConnectionStatus = 'idle' | 'connecting' | 'open' | 'reconnecting' | 'polling' | 'closed';

export interface UseLiveRunResult {
  state: RunnerStatePayload | null;
  frames: LiveDayFrame[];
  currentDay: number;
  error: string | null;
  connection: ConnectionStatus;
  delayedPolling: boolean;
  etaSec: number | null;
  refreshState: () => Promise<void>;
}

function mergeFrames(prev: LiveDayFrame[], incoming: LiveDayFrame[]): LiveDayFrame[] {
  if (incoming.length === 0) return prev;
  const byDay = new Map<number, LiveDayFrame>();
  for (const f of prev) byDay.set(f.day, f);
  for (const f of incoming) byDay.set(f.day, f);
  return Array.from(byDay.values()).sort((a, b) => a.day - b.day);
}

const TERMINAL_STATES = new Set(['completed', 'failed', 'stopped']);

export function useLiveRun(runId: string | null): UseLiveRunResult {
  const [state, setState] = useState<RunnerStatePayload | null>(null);
  const [frames, setFrames] = useState<LiveDayFrame[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [connection, setConnection] = useState<ConnectionStatus>('idle');
  const [delayedPolling, setDelayedPolling] = useState<boolean>(false);
  const [etaSec, setEtaSec] = useState<number | null>(null);

  const lastDayRef = useRef<number>(-1);
  const stateRef = useRef<RunnerStatePayload | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectAttemptRef = useRef<number>(0);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const watchdogTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const currentRun = useRef<string | null>(null);

  const updateState = useCallback((next: RunnerStatePayload) => {
    stateRef.current = next;
    setState(next);
    if (next.error) {
      setError(next.error);
    } else if (next.state === 'running') {
      setError(null);
    }
  }, []);

  const refreshState = useCallback(async () => {
    if (!runId) return;
    try {
      const s = await api.getRunState(runId);
      if (currentRun.current === runId && s.job_id === runId) {
        updateState(s);
      }
    } catch {
      // keep existing state on transient poll failure
    }
  }, [runId, updateState]);

  useEffect(() => {
    let inactive = false;
    currentRun.current = runId;
    setState(null);
    stateRef.current = null;
    setFrames([]);
    setError(null);
    setDelayedPolling(false);
    setEtaSec(null);
    lastDayRef.current = -1;
    reconnectAttemptRef.current = 0;

    if (!runId) {
      setConnection('idle');
      return;
    }

    const clearTimers = () => {
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (pollTimerRef.current) {
        clearInterval(pollTimerRef.current);
        pollTimerRef.current = null;
      }
      if (watchdogTimerRef.current) {
        clearTimeout(watchdogTimerRef.current);
        watchdogTimerRef.current = null;
      }
    };

    const startPollingFallback = (isDelayedWatchdog = false) => {
      if (pollTimerRef.current || inactive) return;
      if (isDelayedWatchdog) {
        setDelayedPolling(true);
      }
      setConnection('polling');
      pollTimerRef.current = setInterval(async () => {
        if (inactive || !runId) return;
        try {
          const [st, newFrames] = await Promise.all([
            api.getRunState(runId),
            api.getLiveFrames(runId, Math.max(0, lastDayRef.current + 1)),
          ]);
          if (inactive) return;
          if (st.job_id !== runId) return;
          updateState(st);
          if (newFrames.length > 0) {
            setFrames((prev) => {
              const merged = mergeFrames(prev, newFrames.filter(frame => frame.job_id === runId));
              lastDayRef.current = merged[merged.length - 1]?.day ?? lastDayRef.current;
              return merged;
            });
          }
          if (TERMINAL_STATES.has(st.state)) {
            clearTimers();
          }
        } catch {
          // ignore transient poll error
        }
      }, 1500);
    };

    const connectWs = () => {
      if (inactive || !runId) return;
      if (stateRef.current && TERMINAL_STATES.has(stateRef.current.state)) {
        setConnection('closed');
        return;
      }

      const since = Math.max(0, lastDayRef.current + 1);
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const wsUrl = `${protocol}//${window.location.host}/api/v2/runs/${runId}/live?since=${since}`;
      setConnection(reconnectAttemptRef.current > 0 ? 'reconnecting' : 'connecting');

      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        if (inactive) {
          ws.close();
          return;
        }
        reconnectAttemptRef.current = 0;
        if (pollTimerRef.current) {
          clearInterval(pollTimerRef.current);
          pollTimerRef.current = null;
        }
        setConnection('open');
        // Watchdog: if WS opens but stays silent for 5s without frames/history, fall back to polling
        if (watchdogTimerRef.current) {
          clearTimeout(watchdogTimerRef.current);
        }
        watchdogTimerRef.current = setTimeout(() => {
          if (inactive) return;
          if (stateRef.current && TERMINAL_STATES.has(stateRef.current.state)) return;
          startPollingFallback(true);
        }, 5000);
      };

      ws.onmessage = (event) => {
        if (inactive) return;
        try {
          const msg = JSON.parse(event.data);
          if (msg.type === 'ping') {
            if (ws.readyState === WebSocket.OPEN) {
              ws.send(JSON.stringify({ type: 'pong' }));
            }
          } else if (msg.type === 'state') {
            if (msg.job_id === runId) updateState(msg as RunnerStatePayload);
          } else if (msg.type === 'history' && Array.isArray(msg.frames)) {
            if (watchdogTimerRef.current) {
              clearTimeout(watchdogTimerRef.current);
              watchdogTimerRef.current = null;
            }
            setDelayedPolling(false);
            setFrames((prev) => {
              const merged = mergeFrames(prev, (msg.frames as LiveDayFrame[]).filter(frame => frame.job_id === runId));
              if (merged.length > 0) {
                lastDayRef.current = merged[merged.length - 1].day;
              }
              return merged;
            });
          } else if (msg.type === 'frame' && msg.frame) {
            if (watchdogTimerRef.current) {
              clearTimeout(watchdogTimerRef.current);
              watchdogTimerRef.current = null;
            }
            setDelayedPolling(false);
            const fr = msg.frame as LiveDayFrame;
            if (fr.job_id !== runId) return;
            setFrames((prev) => {
              const merged = mergeFrames(prev, [fr]);
              lastDayRef.current = merged[merged.length - 1]?.day ?? fr.day;
              return merged;
            });
          } else if (msg.type === 'progress') {
            if (typeof msg.eta_sec === 'number') {
              setEtaSec(msg.eta_sec);
            }
          } else if (msg.type === 'error') {
            setError(msg.message || 'Simulation backend error');
          } else if (msg.type === 'completed') {
            setEtaSec(0);
            refreshState();
          }
        } catch {
          // ignore malformed ws message
        }
      };

      ws.onclose = () => {
        if (inactive) return;
        // Disconnect NEVER changes the server's run state
        if (stateRef.current && TERMINAL_STATES.has(stateRef.current.state)) {
          setConnection('closed');
          return;
        }

        const attempt = reconnectAttemptRef.current;
        reconnectAttemptRef.current += 1;
        if (attempt >= 3) {
          startPollingFallback();
        } else {
          setConnection('reconnecting');
        }
        // Exponential backoff with jitter (0.5s to 8s)
        const baseMs = Math.min(8000, 500 * Math.pow(2, attempt));
        const jitterMs = Math.floor(Math.random() * 250);
        reconnectTimerRef.current = setTimeout(connectWs, baseMs + jitterMs);
      };
    };

    // Fetch initial state & frames immediately in case WS handshake takes a moment
    refreshState();
    api
      .getLiveFrames(runId, 0)
      .then((initialFrames) => {
        if (inactive || !Array.isArray(initialFrames) || initialFrames.length === 0) return;
        setFrames((prev) => {
          const merged = mergeFrames(prev, initialFrames.filter(frame => frame.job_id === runId));
          if (merged.length > 0) {
            lastDayRef.current = merged[merged.length - 1].day;
          }
          return merged;
        });
      })
      .catch(() => {
        // ignore initial fetch failure; WS or polling will recover
      });
    connectWs();

    return () => {
      inactive = true;
      currentRun.current = null;
      clearTimers();
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [runId, refreshState, updateState]);

  const currentDay = frames.length > 0 ? frames[frames.length - 1].day : Math.max(0, state?.current_day ?? 0);

  return {
    state,
    frames,
    currentDay,
    error,
    connection,
    delayedPolling,
    etaSec,
    refreshState,
  };
}
