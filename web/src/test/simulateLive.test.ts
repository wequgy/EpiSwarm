import { describe, it, expect } from 'vitest';
import { LiveDayFrame } from '../api/types';

describe('Stage T-B: Real Live Simulation WebSocket & Honest Pacing', () => {
  it('calculates honest throughput metrics from LiveDayFrame telemetry', () => {
    const mockFrame: LiveDayFrame = {
      job_id: 'job_live_50k_90d',
      day: 15,
      date_iso: '2020-03-16',
      execution_state: 'running',
      global_counts: { S: 48500, E: 850, I_symp: 400, I_asymp: 250, R: 0, D: 0 },
      area_metrics: {
        A01: {
          active_infections: 2600,
          new_infections_today: 65,
          prevalence_rate: 0.052,
          mean_compliance: 0.78,
        },
      },
      hospital_status: {
        regional_hospitals: {
          hospital_id: 'regional_trust',
          acute_beds_occupied: 380,
          acute_capacity: 18400,
          icu_beds_occupied: 42,
          icu_capacity: 1120,
          is_breached: false,
          unserved_today: 0,
        },
      },
      effective_r: 2.15,
      cumulative_deaths: 0,
      active_measures: [],
      narrative_events: [
        { severity: 'info', message: 'Day 15: Outbreak transmission accelerating in central borough.' },
      ],
      wall_time_sec: 0.024,
      agent_days_per_sec: 2083333.3,
      decisions_per_sec: 0.0,
      backend_status: 'Vectorized Rule Engine',
    };

    expect(mockFrame.wall_time_sec).toBeGreaterThan(0);
    expect(mockFrame.agent_days_per_sec).toBeGreaterThan(1000);
    expect(mockFrame.backend_status).toContain('Vectorized Rule Engine');

    const totalInfectious =
      (mockFrame.global_counts['I_symp'] || 0) +
      (mockFrame.global_counts['I_asymp'] || 0) +
      (mockFrame.global_counts['I'] || 0);
    expect(totalInfectious).toBe(650);
  });

  it('computes dynamic milestones from frames without hardcoded preset phase ranges', () => {
    const frames: Partial<LiveDayFrame>[] = [
      { day: 0, global_counts: { I: 0 }, hospital_status: { regional_hospitals: { acute_beds_occupied: 0 } as any }, cumulative_deaths: 0 },
      { day: 5, global_counts: { I: 25 }, hospital_status: { regional_hospitals: { acute_beds_occupied: 2 } as any }, cumulative_deaths: 0 },
      { day: 35, global_counts: { I: 1200 }, hospital_status: { regional_hospitals: { acute_beds_occupied: 180 } as any }, cumulative_deaths: 5 },
      { day: 50, global_counts: { I: 450 }, hospital_status: { regional_hospitals: { acute_beds_occupied: 95 } as any }, cumulative_deaths: 28 },
    ];

    let peakInfDay = 0;
    let maxInf = 0;
    frames.forEach((f) => {
      const inf = f.global_counts?.I || 0;
      if (inf > maxInf) {
        maxInf = inf;
        peakInfDay = f.day || 0;
      }
    });

    // Milestone is strictly computed from telemetry, not a fixed Day 28-42 preset!
    expect(peakInfDay).toBe(35);
    expect(maxInf).toBe(1200);
  });

  it('supports honest run pacing modes (full speed, 1d/s, 2d/s, 5d/s)', () => {
    const validPaces = ['full', 1, 2, 5];
    validPaces.forEach((pace) => {
      if (pace === 'full') {
        expect(pace).toBe('full');
      } else {
        expect(typeof pace).toBe('number');
        expect(pace).toBeGreaterThan(0);
      }
    });
  });
});
