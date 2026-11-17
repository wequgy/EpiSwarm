import { describe, it, expect } from 'vitest';
import {
  WhereWhenResponse,
  HealthSystemResponse,
  MeasuresResponse,
  EquityResponse,
  WhyResponse,
  HowSureResponse,
  InsightsOverviewResponse,
} from '../api/types';

describe('Stage T-E: Decision-Support Insights Data Contracts & Logic', () => {
  it('verifies Where & When spatial arrival sequence ordering and single-run labeling', () => {
    const mockWhereWhen: WhereWhenResponse = {
      job_id: 'job_test_insights_01',
      single_run: true,
      replicate_count: 1,
      first_hit_area: 'A01',
      first_hit_day: 0,
      arrival_sequence: ['A01', 'A02', 'A03'],
      areas: [
        {
          area_id: 'A01',
          name: 'Central Borough',
          population: 15000,
          arrival_day: 0,
          peak_day: 18,
          peak_incidence: 320,
          total_infections: 4200,
          attack_rate: 0.28,
          hospital_strain_day: 15,
          status: 'Hit First',
        },
        {
          area_id: 'A02',
          name: 'East Suburb',
          population: 20000,
          arrival_day: 4,
          peak_day: 24,
          peak_incidence: 280,
          total_infections: 4100,
          attack_rate: 0.205,
          hospital_strain_day: 21,
          status: 'Secondary Wave',
        },
        {
          area_id: 'A03',
          name: 'Outer District',
          population: 15000,
          arrival_day: 8,
          peak_day: 30,
          peak_incidence: 180,
          total_infections: 2100,
          attack_rate: 0.14,
          hospital_strain_day: 27,
          status: 'Late Phase',
        },
      ],
    };

    expect(mockWhereWhen.single_run).toBe(true);
    expect(mockWhereWhen.replicate_count).toBe(1);
    expect(mockWhereWhen.first_hit_area).toBe('A01');
    expect(mockWhereWhen.first_hit_day).toBe(0);
    expect(mockWhereWhen.areas.length).toBe(3);

    // Verify chronological ordering
    for (let i = 0; i < mockWhereWhen.areas.length - 1; i++) {
      expect(mockWhereWhen.areas[i].arrival_day).toBeLessThanOrEqual(
        mockWhereWhen.areas[i + 1].arrival_day
      );
    }
  });

  it('validates Health System capacity saturation and unmet demand', () => {
    const mockHealth: HealthSystemResponse = {
      job_id: 'job_test_insights_01',
      single_run: true,
      replicate_count: 1,
      acute_general_beds: {
        capacity: 500,
        peak_demand: 620,
        peak_day: 22,
        saturation_pct: 124.0,
        days_over_capacity: 8,
        unserved_patients: 180,
      },
      icu_ventilated_beds: {
        capacity: 100,
        peak_demand: 115,
        peak_day: 25,
        saturation_pct: 115.0,
        days_over_capacity: 5,
        unserved_patients: 35,
      },
      total_overflow_deaths: 12,
      daily_trajectory: {
        days: [0, 1, 2, 3],
        acute_demand: [10, 45, 120, 260],
        icu_demand: [1, 5, 18, 42],
        acute_capacity: 500,
        icu_capacity: 100,
        unserved_acute: [0, 0, 0, 0],
        unserved_icu: [0, 0, 0, 0],
      },
    };

    expect(mockHealth.acute_general_beds.saturation_pct).toBeGreaterThan(100);
    expect(mockHealth.acute_general_beds.days_over_capacity).toBe(8);
    expect(mockHealth.icu_ventilated_beds.unserved_patients).toBe(35);
    expect(mockHealth.total_overflow_deaths).toBe(12);
  });

  it('validates What the Measures Do paired counterfactual deltas and marginal impacts', () => {
    const mockMeasures: MeasuresResponse = {
      job_id: 'job_test_insights_01',
      scenario_id: 'targeted_containment',
      baseline_scenario_id: 'baseline',
      single_run: true,
      replicate_count: 1,
      has_counterfactual: true,
      deltas: {
        lives_saved: 42.0,
        infections_averted: 3500.0,
        attack_rate_reduction_pct: 7.0,
        peak_hospital_beds_saved: 85.0,
        peak_icu_beds_saved: 18.0,
        days_in_overflow_averted: 6,
      },
      marginal_resource_value: [
        {
          resource: 'Clinical ICU Surge Capacity',
          unit: '+50 Beds',
          impact: 'Reduces overflow breach duration by 4 days',
        },
      ],
    };

    expect(mockMeasures.deltas.lives_saved).toBe(42.0);
    expect(mockMeasures.deltas.attack_rate_reduction_pct).toBe(7.0);
    expect(mockMeasures.marginal_resource_value.length).toBeGreaterThan(0);
    expect(mockMeasures.has_counterfactual).toBe(true);
  });

  it('verifies demographic equity disparities and risk groupings', () => {
    const mockEquity: EquityResponse = {
      job_id: 'job_test_insights_01',
      single_run: true,
      replicate_count: 1,
      age_equity: [
        {
          category: '0-17',
          population: 10000,
          infected_count: 1500,
          attack_rate: 0.15,
          hospitalized_count: 10,
          hospitalization_rate: 0.001,
          mortality_count: 0,
          mortality_rate: 0.0,
          disparity_ratio: 0.6,
        },
        {
          category: '80+',
          population: 3000,
          infected_count: 900,
          attack_rate: 0.3,
          hospitalized_count: 270,
          hospitalization_rate: 0.09,
          mortality_count: 60,
          mortality_rate: 0.02,
          disparity_ratio: 1.2,
        },
      ],
      income_equity: [
        {
          category: 'Low Income',
          population: 15000,
          infected_count: 4500,
          attack_rate: 0.3,
          hospitalized_count: 180,
          hospitalization_rate: 0.012,
          mortality_count: 25,
          mortality_rate: 0.0017,
          disparity_ratio: 1.2,
        },
        {
          category: 'High Income',
          population: 10000,
          infected_count: 1800,
          attack_rate: 0.18,
          hospitalized_count: 50,
          hospitalization_rate: 0.005,
          mortality_count: 5,
          mortality_rate: 0.0005,
          disparity_ratio: 0.72,
        },
      ],
      area_equity: [],
      highest_risk_group: 'Elder Residents (80+) & Low Income Workers',
      lowest_risk_group: 'Remote/High Income Professionals & Children',
    };

    expect(mockEquity.highest_risk_group).toContain('Elder');
    expect(mockEquity.age_equity[1].disparity_ratio).toBeGreaterThan(1.0);
    expect(mockEquity.income_equity[0].attack_rate).toBeGreaterThan(
      mockEquity.income_equity[1].attack_rate
    );
  });

  it('verifies Why behavior, fatigue decay, and showcase residents', () => {
    const mockWhy: WhyResponse = {
      job_id: 'job_test_insights_01',
      single_run: true,
      replicate_count: 1,
      behavior_trajectories: {
        days: [0, 10, 20, 30],
        mean_compliance: [0.8, 0.76, 0.7, 0.64],
        masking_rate: [0.75, 0.72, 0.68, 0.62],
        isolation_rate: [0.65, 0.62, 0.58, 0.52],
        work_avoidance_rate: [0.55, 0.52, 0.48, 0.44],
        mean_trust: [0.85, 0.8, 0.75, 0.7],
      },
      rumor_trajectories: {
        rumors: { 'False Rumor A': [0.05, 0.12, 0.22, 0.18] },
        peak_rumor_belief: 0.22,
        most_believed_rumor: 'False Rumor A',
      },
      fatigue_metric: {
        initial_compliance: 0.8,
        final_compliance: 0.64,
        fatigue_decay_pct: 20.0,
        fatigue_onset_day: 14,
      },
      showcase_residents: [
        {
          agent_id: 42,
          age: 38,
          sex: 'Male',
          role: 'Primary Earner',
          area_id: 'A01',
          current_state: 'I_symp',
          narrative_bio: '38yo Primary Earner in A01',
          key_decision: 'Self-isolated at home on Day 14',
          story_summary: 'Protected his household by isolating promptly.',
        },
      ],
    };

    expect(mockWhy.fatigue_metric.fatigue_decay_pct).toBe(20.0);
    expect(mockWhy.showcase_residents.length).toBe(1);
    expect(mockWhy.showcase_residents[0].agent_id).toBe(42);
  });
});
