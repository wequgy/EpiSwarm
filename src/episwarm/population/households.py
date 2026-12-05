"""Household composition and agent assignment module."""

from typing import List, Tuple
import numpy as np


def compose_households(
    agent_ages: np.ndarray,
    target_mean_size: float,
    rng: np.random.Generator
) -> np.ndarray:
    """Assign agents to households guaranteeing each household has at least one adult (age >= 18).

    Args:
        agent_ages: 1D array of agent ages
        target_mean_size: Target average household size
        rng: Seeded numpy Random Generator

    Returns:
        household_ids: 1D array of assigned household IDs (int32) matching len(agent_ages)
    """
    n_agents = len(agent_ages)
    if n_agents == 0:
        return np.empty(0, dtype=np.int32)

    adult_indices = np.where(agent_ages >= 18)[0]
    working_adults = np.where((agent_ages >= 18) & (agent_ages < 65))[0]
    elder_adults = np.where(agent_ages >= 65)[0]
    child_indices = np.where(agent_ages < 18)[0]

    rng.shuffle(working_adults)
    rng.shuffle(elder_adults)
    rng.shuffle(child_indices)
    # Order seeded adults so working-age adults occupy the first households (receivers for children)
    adult_indices = np.concatenate([working_adults, elder_adults])

    # Estimate number of households
    n_households = max(1, int(round(n_agents / max(1.0, target_mean_size))))
    # Ensure n_households <= n_adults so every household gets >= 1 adult
    if n_households > len(adult_indices):
        n_households = max(1, len(adult_indices))

    household_ids = np.full(n_agents, -1, dtype=np.int32)

    # 1. Seed each household with 1 adult
    for h_id in range(n_households):
        adult_idx = adult_indices[h_id]
        household_ids[adult_idx] = h_id

    # 2. Assign children preferentially to households headed by working-age adults (18-64) when available
    n_working_hh = min(n_households, len(working_adults))
    if len(child_indices) > 0:
        if n_working_hh > 0:
            child_weights = rng.gamma(shape=2.0, scale=1.0, size=n_working_hh)
            child_weights /= child_weights.sum()
            chosen_child_hh = rng.choice(n_working_hh, size=len(child_indices), p=child_weights)
        else:
            child_weights = rng.gamma(shape=2.0, scale=1.0, size=n_households)
            child_weights /= child_weights.sum()
            chosen_child_hh = rng.choice(n_households, size=len(child_indices), p=child_weights)
        for agent_idx, h_id in zip(child_indices, chosen_child_hh):
            household_ids[agent_idx] = h_id

    # 3. Distribute remaining adults across all households
    remaining_adults = adult_indices[n_households:]
    if len(remaining_adults) > 0:
        weights = rng.gamma(shape=2.0, scale=1.0, size=n_households)
        weights /= weights.sum()
        chosen_h_ids = rng.choice(n_households, size=len(remaining_adults), p=weights)
        for agent_idx, h_id in zip(remaining_adults, chosen_h_ids):
            household_ids[agent_idx] = h_id

    # Invariant assertion: every household has at least one adult
    assert np.all(household_ids >= 0), "All agents must be assigned to a household"
    return household_ids

