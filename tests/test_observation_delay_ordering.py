"""Tests verifying observation-model registration delay ordering and time-origin consistency."""

import numpy as np

from episwarm.engine.sim import SimulationResults
from episwarm.observation.config import (
    DelayDistribution,
    MortalityObservationConfig,
    ObservationConfig,
)
from episwarm.observation.engine import generate_observations


def _make_synthetic_sim_results(daily_deaths: np.ndarray) -> SimulationResults:
    horizon = len(daily_deaths)
    return SimulationResults(
        run_id="synthetic_delay_test",
        scenario_name="synthetic",
        disease_name="synthetic",
        horizon_days=horizon,
        n_agents=100000,
        sampling_ratio=1.0,
        calibrated_beta=0.1,
        target_r0=2.5,
        empirical_r0=2.5,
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


def test_gamma_registration_delay_shifts_peak_later_same_origin():
    """Known unimodal latent death peak at Day 30 must peak later after gamma delay."""
    days = np.arange(90, dtype=np.float64)
    latent_peak = 30
    daily_deaths = np.round(500.0 * np.exp(-0.5 * ((days - latent_peak) / 6.0) ** 2)).astype(np.int64)
    assert int(np.argmax(daily_deaths)) == latent_peak

    sim_res = _make_synthetic_sim_results(daily_deaths)
    obs_cfg = ObservationConfig(
        name="deterministic_gamma_test",
        reporting_noise="none",
        mortality=MortalityObservationConfig(
            registration_delay=DelayDistribution(
                dist_type="gamma",
                mean=4.0,
                std=2.5,
                max_days=30,
            ),
            reporting_completeness=1.0,
            day_of_week=None,
        ),
    )
    obs = generate_observations(sim_res, obs_cfg, rng=np.random.default_rng(123))

    obs_peak = int(np.argmax(obs.reported_deaths))
    assert obs.true_daily_deaths is not None
    assert int(np.argmax(obs.true_daily_deaths)) == latent_peak
    assert obs_peak > latent_peak
    assert 33 <= obs_peak <= 35
    # Verify same time origin: zero deaths before Day 5 remains zero in observed series
    assert np.sum(obs.reported_deaths[:5]) == 0


def test_fixed_registration_delay_exact_shift():
    """Fixed 5-day registration delay shifts a spike at Day 20 to exactly Day 25."""
    daily_deaths = np.zeros(60, dtype=np.int64)
    daily_deaths[20] = 1000

    sim_res = _make_synthetic_sim_results(daily_deaths)
    obs_cfg = ObservationConfig(
        name="fixed_delay_test",
        reporting_noise="none",
        mortality=MortalityObservationConfig(
            registration_delay=DelayDistribution(
                dist_type="fixed",
                mean=5.0,
                std=0.0,
                max_days=30,
            ),
            reporting_completeness=1.0,
            day_of_week=None,
        ),
    )
    obs = generate_observations(sim_res, obs_cfg, rng=np.random.default_rng(123))

    assert int(np.argmax(obs.reported_deaths)) == 25
    assert int(obs.reported_deaths[25]) == 1000
    assert int(np.sum(obs.reported_deaths)) == 1000
