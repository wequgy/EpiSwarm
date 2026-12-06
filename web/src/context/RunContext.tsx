import React, { createContext, useContext, useMemo } from 'react';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { runLink } from '../components/runNavigation';

interface RunContextValue {
  activeJobId: string | null;
  setActiveJobId: (jobId: string | null, targetPath?: string) => void;
  clearActiveJobId: () => void;
  buildRunLink: (path: string, overrideJobId?: string | null) => string;
}

const RunContext = createContext<RunContextValue | null>(null);

export const RunProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [searchParams, setSearchParams] = useSearchParams();
  const params = useParams();
  const location = useLocation();
  const navigate = useNavigate();

  const activeJobId = useMemo(() => {
    const fromQuery = searchParams.get('jobId');
    if (fromQuery && fromQuery.trim()) return fromQuery.trim();
    if (params.runId && params.runId.trim()) return params.runId.trim();
    return null;
  }, [searchParams, params.runId]);

  const setActiveJobId = (jobId: string | null, targetPath?: string) => {
    const clean = jobId && jobId.trim() ? jobId.trim() : null;
    if (targetPath) {
      navigate(runLink(targetPath, clean));
      return;
    }
    if (params.runId && clean) {
      navigate(`/agents?jobId=${encodeURIComponent(clean)}`);
      return;
    }
    const next = new URLSearchParams(searchParams);
    if (clean) {
      next.set('jobId', clean);
    } else {
      next.delete('jobId');
    }
    setSearchParams(next, { replace: false });
  };

  const clearActiveJobId = () => {
    const next = new URLSearchParams(searchParams);
    next.delete('jobId');
    if (params.runId) {
      navigate('/agents');
    } else {
      setSearchParams(next, { replace: false });
    }
  };

  const buildRunLink = (path: string, overrideJobId?: string | null) => {
    const id = overrideJobId !== undefined ? overrideJobId : activeJobId;
    return runLink(path, id);
  };

  const value = useMemo(
    () => ({
      activeJobId,
      setActiveJobId,
      clearActiveJobId,
      buildRunLink,
    }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [activeJobId, location.pathname, location.search]
  );

  return <RunContext.Provider value={value}>{children}</RunContext.Provider>;
};

export function useRunContext(): RunContextValue {
  const ctx = useContext(RunContext);
  if (!ctx) {
    throw new Error('useRunContext must be used inside <RunProvider>');
  }
  return ctx;
}
