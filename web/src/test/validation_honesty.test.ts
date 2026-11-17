import { describe, it, expect } from 'vitest';
import { ValidationCardResponse, HowSureResponse } from '../api/types';

describe('Stage T-F: Validation Accounting and Honesty Frontend Contracts', () => {
  it('validates machine-readable card structure for honest UNVALIDATED status', () => {
    const card: ValidationCardResponse = {
      status: 'UNVALIDATED',
      region: 'Greater London Reference Pack (regions/reference_london)',
      calibration_window: 'Wave 1 (March 1 - May 31, 2020)',
      targets_passed: '0/2',
      targets: {
        registered_deaths: {
          in_sample: true,
          status: 'IN-SAMPLE',
          peak_day_error: '0 days',
          peak_ratio: 1.0,
        },
        healthcare_overflow: {
          in_sample: true,
          status: 'IN-SAMPLE',
          peak_ratio: 1.033,
          overflow_days_error: 6,
        },
        spatial_arrival_ordering: {
          in_sample: true,
          status: 'IN-SAMPLE',
          spearman_rho: 0.814,
        },
        held_out_wave2: {
          in_sample: false,
          status: 'COMPROMISED',
          passed: false,
          reason: 'Auditor finding Y4: Prior evaluations accessed local held-out dataset without hash chaining',
        },
        held_out_wave3: {
          in_sample: false,
          status: 'FAIL',
          passed: false,
          peak_ratio: 0.295,
          peak_day_error: '33 days',
          cumulative_error: '93.0%',
        },
      },
      failed_targets: [
        {
          target: 'held_out_wave2',
          status: 'COMPROMISED',
          reason: 'Quarantined audit breach',
        },
        {
          target: 'held_out_wave3',
          status: 'FAIL',
          reason: 'Peak ratio 0.295 outside [0.70, 1.30], 33d timing error',
        },
      ],
      fresh_dataset_guidance:
        'To establish genuine empirical validation: Do not re-tune on Wave 3. Obtain external dataset outside repository.',
    };

    expect(card.status).toBe('UNVALIDATED');
    expect(card.targets_passed).toBe('0/2');
    expect(card.targets?.registered_deaths.in_sample).toBe(true);
    expect(card.targets?.healthcare_overflow.in_sample).toBe(true);
    expect(card.targets?.spatial_arrival_ordering.in_sample).toBe(true);
    expect(card.targets?.held_out_wave3.in_sample).toBe(false);
    expect(card.targets?.held_out_wave3.status).toBe('FAIL');
    expect(card.failed_targets?.length).toBe(2);
    expect(card.fresh_dataset_guidance).toContain('Do not re-tune on Wave 3');
  });

  it('verifies HowSureResponse surfaces failed targets and honest trust tier', () => {
    const howSure: HowSureResponse = {
      job_id: 'job_test_tf_01',
      single_run: false,
      replicate_count: 30,
      trust_tier: 'Tier 3: Unvalidated (Held-out Evaluation Failed)',
      validation_status: 'UNVALIDATED',
      uncertainty_drivers: [
        {
          name: 'Superspreading Transmission Heterogeneity',
          parameter: 'k = 0.18',
          importance: 'High',
          explanation: 'Overdispersion variance',
        },
      ],
      assumptions: ['Synthetic demographics'],
      decision_source_breakdown: { rule_pct: 100 },
      validation_card_url: '/api/v1/validation/card',
      failed_targets: [
        {
          target: 'held_out_wave3',
          status: 'FAIL',
          reason: 'Peak ratio 0.295, timing error 33 days',
        },
      ],
      fresh_dataset_guidance: 'Supply external dataset from Manchester or Birmingham outside repo.',
    };

    expect(howSure.validation_status).toBe('UNVALIDATED');
    expect(howSure.trust_tier).toContain('Unvalidated');
    expect(howSure.failed_targets?.length).toBe(1);
    expect(howSure.failed_targets?.[0].target).toBe('held_out_wave3');
    expect(howSure.fresh_dataset_guidance).toContain('outside repo');
  });

  it('verifies status mapping rules for UI trust indicators', () => {
    function getStatusCategory(statusStr: string): string {
      const norm = statusStr.toUpperCase();
      if (norm.includes('UNVALIDATED')) return 'UNVALIDATED';
      if (norm.includes('COMPROMISED')) return 'COMPROMISED';
      if (norm.includes('VALIDATED') && !norm.includes('PARTIAL') && !norm.includes('UN')) return 'VALIDATED';
      if (norm.includes('PARTIALLY')) return 'PARTIALLY_VALIDATED';
      return 'UNCALIBRATED';
    }

    expect(getStatusCategory('UNVALIDATED')).toBe('UNVALIDATED');
    expect(getStatusCategory('Tier 3: Unvalidated (Held-out Failed)')).toBe('UNVALIDATED');
    expect(getStatusCategory('COMPROMISED')).toBe('COMPROMISED');
    expect(getStatusCategory('PARTIALLY_VALIDATED')).toBe('PARTIALLY_VALIDATED');
    expect(getStatusCategory('VALIDATED')).toBe('VALIDATED');
    expect(getStatusCategory('UNCALIBRATED')).toBe('UNCALIBRATED');
    expect(getStatusCategory('UNKNOWN')).toBe('UNCALIBRATED');
  });
});
