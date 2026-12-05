"""Regression tests for fractional expected-count preservation in observation/engine.py."""

import numpy as np

from episwarm.engine.sim import SimulationResults
from episwarm.observation.config import (
    DelayDistribution,
    MortalityObservationConfig,
    ObservationConfig,
)
from episwarm.observation.engine import generate_observations


def _make_sub_unit_sim_results(daily_deaths: np.ndarray, sampling_ratio: float = 180.04976) -> SimulationResults:
    horizon = len(daily_deaths)
    return SimulationResults(
        run_id="sub_unit_scaling_test",
        scenario_name="synthetic",
        disease_name="synthetic",
        horizon_days=horizon,
        n_agents=50000,
        sampling_ratio=sampling_ratio,
        calibrated_beta=0.1,
        target_r0=2.0,
        empirical_r0=2.0,
        daily_state_counts=np.zeros((horizon, 2), dtype=np.int64),
        state_names=["S", "D"],
        daily_area_infections=np.zeros((horizon, 1), dtype=np.int64),
        daily_hospital_demand=np.zeros(horizon, dtype=np.int64),
        daily_icu_demand=np.zeros(horizon, dtype=np.int64),
        total_infections=0,
        total_deaths=int(np.sum(daily_deaths)),
        attack_rate=0.0,
        daily_incident_deaths=daily_deaths.astype(np.int64),
    )


def test_noise_free_preserves_sub_unit_expected_deaths_under_london_scaling():
    """Sub-unit agent-scale expected deaths (<0.5/day) must not round to zero before London scaling."""
    # 16 agent-scale deaths spread across 92 days -> after gamma delay, every day has < 0.5 expected deaths
    daily_deaths = np.zeros(92, dtype=np.int64)
    for d in range(20, 84, 4):
        daily_deaths[d] = 1
    scale = 180.04976
    sim_res = _make_sub_unit_sim_results(daily_deaths, sampling_ratio=scale)

    obs_cfg = ObservationConfig(
        name="noise_free_fractional_test",
        reporting_noise="none",
        mortality=MortalityObservationConfig(
            registration_delay=DelayDistribution(dist_type="gamma", mean=4.0, std=2.5, max_days=30),
            reporting_completeness=0.98,
            day_of_week=None,
        ),
    )
    obs = generate_observations(sim_res, obs_cfg, rng=np.random.default_rng(42))

    # Every day's agent-scale mean is < 0.5; previously np.round() returned 0 for every day!
    assert np.issubdtype(obs.reported_deaths.dtype, np.floating)
    assert np.max(obs.reported_deaths) < 0.5
    scaled_total = float(np.sum(obs.reported_deaths) * scale)
    expected_total = float(np.sum(daily_deaths) * 0.98 * scale)
    # Within 1% (tail beyond Day 91 for Day 80 deaths is tiny)
    assert abs(scaled_total - expected_total) / expected_total < 0.01


def test_stochastic_negbin_sampling_is_unbiased_for_sub_unit_means():
    """NegBin sampling over many Monte Carlo draws must match noise-free fractional expectation."""
    daily_deaths = np.zeros(40, dtype=np.int64)
    daily_deaths[10] = 1  # single agent death -> sub-unit delayed means across Days 10..39
    scale = 180.04976
    sim_res = _make_sub_unit_sim_results(daily_deaths, sampling_ratio=scale)

    base_mort = MortalityObservationConfig(
        registration_delay=DelayDistribution(dist_type="gamma", mean=4.0, std=2.5, max_days=20),
        reporting_completeness=0.98,
        day_of_week=None,
    )
    det_obs = generate_observations(
        sim_res,
        ObservationConfig(name="det", reporting_noise="none", mortality=base_mort),
        rng=np.random.default_rng(1),
    )
    det_sum = float(np.sum(det_obs.reported_deaths) * scale)

    nb_cfg = ObservationConfig(name="nb", reporting_noise="negbin", negbin_dispersion=15.0, mortality=base_mort)
    mc_sums = []
    for i in range(400):
        mc_obs = generate_observations(sim_res, nb_cfg, rng=np.random.default_rng(1000 + i))
        mc_sums.append(float(np.sum(mc_obs.reported_deaths) * scale))

    mc_mean = float(np.mean(mc_sums))
    assert abs(mc_mean - det_sum) / det_sum < 0.05
