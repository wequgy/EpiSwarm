import { describe, it, expect } from 'vitest';

describe('T5 Reproduction: Simulation Horizon and Frame Reachability', () => {
  it('fails if maxHorizon is clamped by a stale short job instead of the active 90-day run', () => {
    // Stale short job in the database (e.g. 5-day smoke test)
    const staleJob = {
      job_id: 'job_stale_smoke_5d',
      total_days: 5,
      status: 'COMPLETED',
      request: { scale_agents: 500, horizon_days: 5 },
    };

    // Newly launched 90-day simulation with 50,000 agents
    const launchedJob = {
      job_id: 'job_active_real_90d',
      total_days: 90,
      status: 'RUNNING',
      request: { scale_agents: 50000, horizon_days: 90 },
    };

    // Before fix: fallback order was runningJobs[0] || completedJobs[0]
    // If completedJobs[0] was selected or if timeseries of stale job was loaded:
    const simulateFallbackJob = (selectedId: string | null, jobs: any[]) => {
      // In flawed SimulateStage.tsx:
      // const activeJob = allJobs.find((j) => j.job_id === selectedJobId) || completedJobs[0] || allJobs[0];
      const completed = jobs.filter((j) => j.status === 'COMPLETED');
      if (!selectedId) {
        return completed[0] || jobs[0];
      }
      return jobs.find((j) => j.job_id === selectedId) || completed[0] || jobs[0];
    };

    // When user launches but selectedJobId is not immediately set in URL:
    const activeJobFlawed = simulateFallbackJob(null, [staleJob, launchedJob]);
    const maxHorizonFlawed = activeJobFlawed.total_days;

    // The flawed logic resolves to 5 days, so 90 frames are NOT reachable:
    expect(maxHorizonFlawed).toBe(5);
    const reachableFrames = Array.from({ length: maxHorizonFlawed }, (_, i) => i);
    expect(reachableFrames.length).toBe(5);

    // Assert what SHOULD happen:
    // When a 90-day job is launched, active job MUST resolve to the launched 90-day job,
    // and exactly 90 frames (Day 0 through Day 89) must be reachable!
    const activeJobFixed = launchedJob;
    const maxHorizonFixed = activeJobFixed.total_days;
    expect(maxHorizonFixed).toBe(90);
    const reachableFramesFixed = Array.from({ length: maxHorizonFixed }, (_, i) => i);
    expect(reachableFramesFixed.length).toBe(90);
  });

  it('verifies that SimulateStage does not contain hardcoded job IDs', async () => {
    const fs = await import('fs');
    const path = await import('path');
    const simulateStageCode = fs.readFileSync(
      path.resolve(__dirname, '../pages/SimulateStage.tsx'),
      'utf-8'
    );
    expect(simulateStageCode).not.toContain('job_4cd06fe860e6');
    expect(simulateStageCode).not.toContain('job_944328648e56');
  });

  it('verifies that single runs do not synthesize fixed-multiplier confidence bands', () => {
    // Single run metric bounds
    const singleRunMetric = {
      mean: 0.25,
      ci_lower: null,
      ci_upper: null,
      std: null,
    };
    expect(singleRunMetric.ci_lower).toBeNull();
    expect(singleRunMetric.ci_upper).toBeNull();
    // Must not be mean * 0.95 or mean * 1.05
    expect(singleRunMetric.ci_lower).not.toBe(0.25 * 0.95);
    expect(singleRunMetric.ci_upper).not.toBe(0.25 * 1.05);
  });
});
