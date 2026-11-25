"""Centralized project root and execution limit configuration (Phase R5-B)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Any

# Resolve repository root reliably regardless of working directory
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent.parent.parent

REGIONS_DIR: Path = PROJECT_ROOT / "regions"
DISEASES_DIR: Path = PROJECT_ROOT / "diseases"
SCENARIOS_DIR: Path = PROJECT_ROOT / "scenarios"
BEHAVIOR_DIR: Path = PROJECT_ROOT / "behavior"
RUNS_DIR: Path = PROJECT_ROOT / "runs"
LOGS_DIR: Path = PROJECT_ROOT / "logs"

# Unified validation and UI limits (single source of truth for GET /api/v2/limits)
LIMITS: Dict[str, Any] = {
    "min_agents": 100,
    "max_agents": 100000,
    "default_agents": 20000,
    "min_horizon": 1,
    "max_horizon": 365,
    "default_horizon": 60,
    "min_replicates": 1,
    "max_replicates": 50,
    "default_deep_agents": 500,  # D-1 default
    "max_deep_agents": 5000,
    "checkpoint_interval_days": 5,
}
