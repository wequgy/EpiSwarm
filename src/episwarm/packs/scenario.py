"""Pydantic schemas for ScenarioPack defining time horizons, seeding, and interventions."""

from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator
from episwarm.packs.schema import ProvenanceRecord


class SeedingConfig(BaseModel):
    """Initial infection seeding conditions."""
    area_id: Optional[str] = Field(
        default=None,
        description="Target area ID to seed initial cases (null means distributed according to area population)"
    )
    area_seeds: Optional[Dict[str, int]] = Field(
        default=None,
        description="Per-area seed counts for multi-borough importation"
    )
    all_areas: bool = Field(
        default=False,
        description="Flag indicating sequential evaluation across all areas (for spread matrix computation)"
    )
    initial_cases_per_area: int = Field(default=10, gt=0, description="Number of index cases seeded")
    seeded_state: Optional[str] = Field(default=None, description="State to place initial index cases in (defaults to primary infectious state)")
    seed_infectiousness: Literal["mean", "natural"] = Field(
        default="mean",
        description="Initial infectiousness of seeds: 'mean' (1.0, eliminates chance extinction) or 'natural' (overdispersed)"
    )
    seeds_exempt_from_behavior: bool = Field(
        default=False,
        description="If True, initially seeded index cases are exempt from behavioral mitigation (status: assumed)"
    )


class InterventionAction(BaseModel):
    """A policy measure active during a designated time window."""
    name: str = Field(..., min_length=1)
    measure_type: str = Field(
        ...,
        description="Category: school_closure, workplace_reduction, market_closure, mask_mandate, curfew, resource_surge, vaccination"
    )
    area_id: str = Field(
        default="ALL",
        description="Specific area ID, or 'ALL' for region-wide application"
    )
    start_day: int = Field(..., ge=0, description="Simulation day on which measure activates")
    end_day: int = Field(..., ge=0, description="Simulation day on which measure terminates")
    stringency: float = Field(
        default=1.0, ge=0.0, le=1.0,
        description="Intensity factor (e.g. 0.5 = 50% capacity reduction or 50% contact scaling)"
    )
    cost_per_day: float = Field(
        default=1.0, ge=0.0,
        description="Economic cost proxy per day active (e.g. lost agent-days or economic disruption unit)"
    )
    parameters: Dict[str, float] = Field(
        default_factory=dict,
        description="Optional auxiliary parameters (e.g. extra_units, target_coverage)"
    )

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_day < self.start_day:
            raise ValueError(f"end_day ({self.end_day}) cannot precede start_day ({self.start_day})")
        return self


class ResourceAddAction(BaseModel):
    """Scenario intervention provisioning generic healthcare resources (spec 6.4)."""
    resource_id: str = Field(..., min_length=1, description="Resource identifier declared in resources.csv")
    area_id: str = Field(default="ALL", description="Specific area ID or 'ALL' for uniform distribution")
    amount: float = Field(..., gt=0.0, description="Units to provision")
    start_day: int = Field(default=0, ge=0, description="Day on which provisioning is requested")
    delay_days: int = Field(default=0, ge=0, description="Setup / procurement delay in days")
    ramp_days: int = Field(default=0, ge=0, description="Linear ramp duration to full capacity")
    duration_days: Optional[int] = Field(default=None, gt=0, description="Duration in days (null for remaining horizon)")
    cost_per_unit: float = Field(default=1.0, ge=0.0, description="Economic cost per unit")


class TargetObjective(BaseModel):
    """Quantitative optimization targets."""
    max_deaths: Optional[int] = Field(default=None, ge=0)
    max_peak_overflow_days: Optional[int] = Field(default=0, ge=0)
    max_cost_proxy: Optional[float] = Field(default=None, ge=0.0)
    max_equity_gap: Optional[float] = Field(default=None, ge=0.0, le=1.0)


class VaccinationCampaign(BaseModel):
    """Explicit vaccination availability and rollout configuration (R6-B)."""
    start_day: int = Field(..., ge=0, description="First simulation day doses become available")
    coverage_cap: float = Field(default=1.0, ge=0.0, le=1.0, description="Maximum population fraction eligible/targeted")
    doses_per_day: int = Field(default=1000, gt=0, description="Maximum daily vaccine doses administered")
    protection_delay_days: int = Field(default=14, ge=0, description="Days from dose administration to acquisition protection")
    source: str = Field(default="Scenario specification", min_length=1)
    status: Literal["user_supplied", "sourced", "assumed", "synthetic"] = Field(default="assumed")


class ScenarioPack(BaseModel):
    """Complete simulation scenario configuration."""
    name: str = Field(..., min_length=1)
    horizon_days: int = Field(default=90, gt=0, le=730, description="Simulation duration in days")
    scale_agents: int = Field(default=50000, gt=0, description="Total synthetic agents to instantiate")
    random_seed: int = Field(default=42, description="Master random seed for full reproducibility")
    behavior_mode: Literal["none", "rule", "student", "decision_model", "full_agent", "llm"] = Field(
        default="none",
        description="Behavior decision engine mode: 'none', 'rule', 'student', 'decision_model', 'full_agent', or legacy 'llm'"
    )
    enable_day_of_week: bool = Field(default=False, description="Enable weekend/weekday transmission modulation")
    seeding: SeedingConfig
    vaccination: Optional[VaccinationCampaign] = Field(default=None, description="Explicit vaccination campaign gating")
    interventions: List[InterventionAction] = Field(default_factory=list)
    resource_adds: List[ResourceAddAction] = Field(default_factory=list)
    objectives: Optional[TargetObjective] = None
    provenance: ProvenanceRecord
