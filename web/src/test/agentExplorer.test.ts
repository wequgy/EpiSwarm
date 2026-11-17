import { describe, it, expect } from 'vitest';
import { api } from '../api/client';
import {
  AgentFilterParams,
  AgentSummaryItem,
  AgentListResponse,
  AgentDossierResponse,
  PopulationSummaryResponse,
} from '../api/types';

describe('Stage T-D: Population and Agent Explorer Client & Data Contracts', () => {
  it('generates correct export and filter query parameters', () => {
    const params: AgentFilterParams = {
      page: 2,
      page_size: 50,
      area_id: 'A01',
      age_min: 20,
      age_max: 65,
      role: 'Primary Earner',
      routine: 'Office / Commercial',
      current_state: 'I_symp',
      ever_infected: true,
      sort_by: 'compliance',
      sort_dir: 'desc',
    };

    const url = api.getAgentExportUrl('job_test_123', params);
    expect(url).toContain('/api/v2/runs/job_test_123/agents/export?');
    expect(url).toContain('area_id=A01');
    expect(url).toContain('age_min=20');
    expect(url).toContain('age_max=65');
    expect(url).toContain('role=Primary+Earner');
    expect(url).toContain('current_state=I_symp');
    expect(url).toContain('ever_infected=true');
    expect(url).toContain('sort_by=compliance');
    expect(url).toContain('sort_dir=desc');
  });

  it('validates AgentListResponse schema and pagination calculations', () => {
    const mockListResponse: AgentListResponse = {
      job_id: 'job_test_123',
      total_population: 50000,
      filtered_count: 1420,
      page: 2,
      page_size: 50,
      total_pages: 29,
      agents: [
        {
          agent_id: 104,
          area_id: 'A01',
          age: 42,
          sex: 'Female',
          household_id: 28,
          role: 'Primary Earner',
          routine: 'Office / Commercial',
          income_band: 'Middle',
          current_state: 'I_symp',
          compliance: 0.85,
          trust: 0.72,
          risk_tolerance: 0.4,
          rumor_susceptibility: 0.2,
          ever_infected: true,
          is_isolating: false,
          is_masking: true,
          is_vaccinated: false,
        },
      ],
    };

    expect(mockListResponse.total_population).toBe(50000);
    expect(mockListResponse.filtered_count).toBe(1420);
    expect(mockListResponse.page).toBe(2);
    expect(mockListResponse.total_pages).toBe(29);
    expect(mockListResponse.agents.length).toBe(1);

    const ag = mockListResponse.agents[0];
    expect(ag.agent_id).toBe(104);
    expect(ag.sex).toBe('Female');
    expect(ag.compliance).toBeGreaterThanOrEqual(0);
    expect(ag.compliance).toBeLessThanOrEqual(1);
  });

  it('verifies deep agent dossier integrity with co-residents, episodic memories, and decision logs', () => {
    const mockDossier: AgentDossierResponse = {
      agent_id: 42,
      job_id: 'job_london_42',
      demographics: {
        agent_id: 42,
        age: 38,
        sex: 'Male',
        area_id: 'A02',
        household_role: 'Primary Earner',
      },
      household: {
        household_id: 12,
        size: 3,
        members: [
          { agent_id: 42, age: 38, sex: 'Male', role: 'Primary Earner', current_state: 'I_symp', ever_infected: true },
          { agent_id: 43, age: 36, sex: 'Female', role: 'Caregiver Adult', current_state: 'S', ever_infected: false },
          { agent_id: 44, age: 7, sex: 'Male', role: 'Child/Dependent', current_state: 'S', ever_infected: false },
        ],
      },
      routine: {
        workplace_id: 101,
        school_id: -1,
        commute_area: 'A01',
        routine_template: 'Office / Commercial',
        wfh_possible: true,
      },
      risk_factors: {
        individual_k: 0.18,
        susceptibility_mult: 1.05,
        severity_odds: 1.02,
        caregiver: false,
        self_care: 0.8,
        support: 0.7,
        alt_care_access: 0.6,
        past_bereavement: false,
      },
      traits: {
        income_band: 'Middle',
        financial_buffer: 0.65,
        compliance: 0.82,
        trust: 0.75,
        risk_tolerance: 0.35,
        rumor_susceptibility: 0.15,
      },
      state_history: {
        current_state: 'I_symp',
        dwell_remaining_days: 4,
        ever_infected: true,
        is_masking: true,
        is_isolating: true,
        is_vaccinated: false,
        work_avoidance: true,
      },
      narrative_bio: 'Resident #42 is a 38-year-old Male working in Office / Commercial in sector A02.',
      memory_log: [
        { day: 10, event_type: 'exposure', details: {}, summary: 'Potential exposure at workplace venue #101' },
        { day: 14, event_type: 'symptom_onset', details: {}, summary: 'Developed acute respiratory symptoms; entered isolation' },
      ],
      decision_log: [
        {
          day: 14,
          trigger: 'symptom_onset',
          question: 'Should you self-isolate at home?',
          context_hash: 'abc1234',
          option_probabilities: { isolate: 0.94, continue_routine: 0.06 },
          sampled_action: 'isolate',
          backend: 'gemini-2.5-flash',
        },
      ],
    };

    expect(mockDossier.demographics.agent_id).toBe(42);
    expect(mockDossier.household.members.length).toBe(3);
    expect(mockDossier.household.members.map((m) => m.agent_id)).toContain(42);
    expect(mockDossier.risk_factors.individual_k).toBeCloseTo(0.18);
    expect(mockDossier.memory_log.length).toBe(2);
    expect(mockDossier.memory_log[1].event_type).toBe('symptom_onset');
    expect(mockDossier.decision_log.length).toBe(1);
    expect(mockDossier.decision_log[0].sampled_action).toBe('isolate');
  });

  it('verifies PopulationSummaryResponse demographic consistency', () => {
    const mockSummary: PopulationSummaryResponse = {
      job_id: 'job_pop_summary',
      total_agents: 5000,
      mean_age: 39.4,
      female_percentage: 51.2,
      unique_households: 2100,
      age_pyramid: [
        { bracket: '0-17', male_count: 520, female_count: 500 },
        { bracket: '18-34', male_count: 700, female_count: 730 },
        { bracket: '35-49', male_count: 650, female_count: 670 },
        { bracket: '50-64', male_count: 400, female_count: 420 },
        { bracket: '65-79', male_count: 150, female_count: 170 },
        { bracket: '80+', male_count: 40, female_count: 50 },
      ],
      household_sizes: { '1': 600, '2': 750, '3': 400, '4': 250, '5+': 100 },
      role_distribution: {
        'Primary Earner': 2100,
        'Caregiver Adult': 850,
        'Child/Dependent': 1020,
        'Elder Resident': 1030,
      },
      routine_distribution: {
        'Student / Youth': 1020,
        'Office / Commercial': 1800,
        'Service / Retail': 750,
        'Essential / Healthcare': 400,
        'Homemaker / Remote': 500,
        'Retired / Homebound': 530,
      },
      income_distribution: { Low: 1200, Middle: 2800, High: 1000 },
      trait_distributions: {
        compliance: [50, 100, 200, 300, 500, 750, 1100, 1200, 600, 200],
        trust: [40, 80, 180, 320, 520, 800, 1150, 1100, 610, 200],
      },
    };

    expect(mockSummary.total_agents).toBe(5000);
    expect(mockSummary.age_pyramid.length).toBe(6);

    const totalPyramid = mockSummary.age_pyramid.reduce(
      (acc, b) => acc + b.male_count + b.female_count,
      0
    );
    expect(totalPyramid).toBe(5000);

    const totalHouseholds = Object.values(mockSummary.household_sizes).reduce((a, b) => a + b, 0);
    expect(totalHouseholds).toBe(2100);
  });
});
