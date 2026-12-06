import React, { Suspense, lazy } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useParams, useSearchParams } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { runLink } from './components/runNavigation';
import { Layout } from './components/Layout';

const Landing = lazy(() => import('./pages/Landing'));
const CaseFile = lazy(() => import('./pages/CaseFile').then((m) => ({ default: m.CaseFile })));
const SimulateStage = lazy(() => import('./pages/SimulateStage').then((m) => ({ default: m.SimulateStage })));
const Insights = lazy(() => import('./pages/Insights').then((m) => ({ default: m.Insights })));
const AgentExplorer = lazy(() => import('./pages/AgentExplorer').then((m) => ({ default: m.AgentExplorer })));
const Settings = lazy(() => import('./pages/Settings').then((m) => ({ default: m.Settings })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

function LegacyRoute({ to }: { to: string }) {
  const { id } = useParams();
  const [search] = useSearchParams();
  return <Navigate replace to={runLink(to, id ?? search.get('jobId'))} />;
}

export const App: React.FC = () => {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Suspense fallback={<div className="p-8 text-center text-xs text-slate-500">Loading view...</div>}>
          <Routes>
          <Route path="/" element={<Landing />} />
          <Route element={<Layout />}>
            {/* 3 Core Modes of EpiSwarm Studio v2 */}
            <Route path="case-file" element={<CaseFile />} />
            <Route path="simulate" element={<SimulateStage />} />
            <Route path="insights" element={<Insights />} />
            <Route path="agents" element={<AgentExplorer />} />
            <Route path="runs/:runId/agents" element={<AgentExplorer />} />
            <Route path="settings" element={<Settings />} />

            {/* Seamless Legacy Parity Aliases */}
            <Route path="runs" element={<LegacyRoute to="/simulate" />} />
            <Route path="results/:id" element={<LegacyRoute to="/insights" />} />
            <Route path="capacity" element={<LegacyRoute to="/insights?tab=capacity" />} />
            <Route path="spatial" element={<LegacyRoute to="/insights?tab=spatial" />} />
            <Route path="equity" element={<LegacyRoute to="/insights?tab=equity" />} />
            <Route path="compare" element={<LegacyRoute to="/insights?tab=compare" />} />
            <Route path="optimization" element={<LegacyRoute to="/insights?tab=pareto" />} />
            <Route path="advisor" element={<LegacyRoute to="/insights?tab=advisor" />} />
            <Route path="validation" element={<LegacyRoute to="/insights?tab=calibration" />} />
            <Route path="evidence" element={<LegacyRoute to="/insights?tab=calibration" />} />
            <Route path="regions" element={<LegacyRoute to="/case-file" />} />
            <Route path="diseases" element={<LegacyRoute to="/case-file" />} />
            <Route path="scenarios" element={<LegacyRoute to="/case-file" />} />
            <Route path="behaviors" element={<LegacyRoute to="/insights?tab=behavior" />} />
            <Route path="builder" element={<LegacyRoute to="/case-file" />} />

            {/* Default Catch-all */}
            <Route path="*" element={<Navigate to="/case-file" replace />} />
          </Route>
        </Routes>
        </Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  );
};
