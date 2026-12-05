"""Pydantic schemas for BehaviorPack configuration, rumor topics, and compliance dynamics (Spec 7 & 8)."""

from enum import Enum
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field, model_validator
from episwarm.packs.schema import ProvenanceRecord


class QuestionType(str, Enum):
    """Supported decision query structures."""
    CHOICE = "choice"
    SCORE = "score"
    NOUL = "noul"


class QuestionEffect(BaseModel):
    """Declares how a DecisionQuestion's chosen option maps to an engine state array."""
    target: Literal[
        "mask_protection",
        "symptomatic_isolation",
        "work_attendance",
        "community_attendance",
        "vaccination_uptake",
    ]
    option_values: Dict[str, float] = Field(
        ...,
        description=(
            "Mapping from each declared option to a numeric factor in [0.0, 1.0]. "
            "For mask_protection/symptomatic_isolation/vaccination_uptake: 1.0 = full adoption, 0.0 = none. "
            "For work_attendance/community_attendance: contact scaling factor (1.0 = usual, 0.5 = reduced, 0.0 = avoid)."
        ),
    )


class DecisionQuestion(BaseModel):
    """Specification for a behavioral decision prompt."""
    id: str = Field(..., min_length=1, description="Unique identifier (e.g. 'work_attendance', 'wear_mask')")
    type: QuestionType = Field(default=QuestionType.CHOICE)
    options: List[str] = Field(..., min_length=2, description="Available discrete choices or score levels")
    plain_instructions: str = Field(
        ...,
        description="Plain-language decision instructions. Must be self-contained as IDs are omitted in prompts."
    )
    effect: Optional[QuestionEffect] = Field(
        default=None,
        description="Declared engine effect mapping each option to a transmission/behavior parameter.",
    )

    @model_validator(mode="after")
    def validate_effect_declared(self) -> "DecisionQuestion":
        if self.effect is None:
            raise ValueError(
                f"DecisionQuestion '{self.id}' has no declared engine effect (effect=None). "
                "Every question must map to an engine parameter."
            )
        missing_opts = [opt for opt in self.options if opt not in self.effect.option_values]
        if missing_opts:
            raise ValueError(
                f"DecisionQuestion '{self.id}' effect.option_values is missing options: {missing_opts}"
            )
        return self


class TraitDistribution(BaseModel):
    """Gaussian distribution parameters for agent psychographic traits bounded in [0, 1]."""
    mean: float = Field(..., ge=0.0, le=1.0)
    std: float = Field(..., ge=0.0, le=0.5)


class RumorBehaviorEffects(BaseModel):
    """Spec 7.4: How rumor belief impacts protective and avoidance behaviors."""
    mask_reduction: float = Field(default=0.40, ge=0.0, le=1.0, description="Reduction in masking probability")
    vaccination_reduction: float = Field(default=0.50, ge=0.0, le=1.0, description="Reduction in vaccine acceptance")
    isolation_reduction: float = Field(default=0.35, ge=0.0, le=1.0, description="Reduction in home isolation adherence")
    attendance_boost: float = Field(default=0.20, ge=0.0, le=1.0, description="Increase in unnecessary public attendance")


class RumorTopic(BaseModel):
    """Spec 7.2: Misinformation / rumor topic definition."""
    id: str = Field(..., min_length=1, description="Unique topic key")
    label: str = Field(..., min_length=1, description="Display claim (e.g. 'Pathogen is harmless seasonal cold')")
    seed_area: str = Field(default="ALL", description="Area to inject initial believers or 'ALL'")
    seed_day: int = Field(default=0, ge=0, description="Day on which rumor seeding occurs")
    num_seeds: int = Field(default=10, ge=0, description="Number of initial believing agents")
    credibility: float = Field(default=0.75, ge=0.0, le=3.0, description="Credibility multiplier")
    behavior_effects: RumorBehaviorEffects = Field(default_factory=RumorBehaviorEffects)


class ComplianceWeights(BaseModel):
    """Spec 8: Linear compliance weights and fatigue rates."""
    w_risk: float = Field(default=0.25, ge=0.0, description="Weight on local risk perception")
    w_norm: float = Field(default=0.20, ge=0.0, description="Weight on peer network compliance norm")
    w_enf: float = Field(default=0.15, ge=0.0, description="Weight on area policy enforcement")
    w_fat: float = Field(default=0.20, ge=0.0, description="Weight on accumulated pandemic fatigue")
    kappa: float = Field(default=0.30, ge=0.0, description="Erosion per unit rumor belief")
    fatigue_rate: float = Field(default=0.015, ge=0.0, description="Fatigue accumulation rate when measures are active")
    fatigue_recovery: float = Field(default=0.02, ge=0.0, description="Fatigue recovery rate during open periods")


class BehaviorExecutionConfig(BaseModel):
    """Execution constants governing compliance translation and area risk bands (Phase 17 Provenance)."""
    compliance_baseline: float = Field(
        default=0.30, ge=0.0, le=1.0,
        description="Baseline execution probability at zero compliance (status: assumed)"
    )
    compliance_slope: float = Field(
        default=0.70, ge=0.0, le=1.0,
        description="Compliance multiplier slope (status: assumed)"
    )
    compliance_acquisition_reduction: float = Field(
        default=0.30, ge=0.0, le=1.0,
        description="Direct transmission acquisition reduction from compliance (status: assumed)"
    )
    area_risk_critical_threshold: float = Field(
        default=0.05, gt=0.0,
        description="Incidence rate threshold for critical area risk band (status: assumed)"
    )
    area_risk_high_threshold: float = Field(
        default=0.02, gt=0.0,
        description="Incidence rate threshold for high area risk band (status: assumed)"
    )
    area_risk_medium_threshold: float = Field(
        default=0.005, gt=0.0,
        description="Incidence rate threshold for medium area risk band (status: assumed)"
    )
    external_inflow_fraction: float = Field(
        default=0.05, ge=0.0, le=1.0,
        description="External patient inflow fraction into regional hospitals (status: assumed)"
    )
    # R6-C: Explicit Rule Policy Thresholds (status: assumed)
    rule_mask_trust_enforcement_threshold: float = Field(
        default=0.35, ge=0.0, le=1.0,
        description="Rule mode threshold on trust * enforcement for mask adoption (status: assumed)"
    )
    rule_mask_risk_tolerance_threshold: float = Field(
        default=0.35, ge=0.0, le=1.0,
        description="Rule mode risk_tolerance ceiling for spontaneous mask adoption (status: assumed)"
    )
    rule_isolation_trust_threshold: float = Field(
        default=0.35, ge=0.0, le=1.0,
        description="Rule mode trust threshold for symptomatic isolation (status: assumed)"
    )
    rule_isolation_risk_tolerance_threshold: float = Field(
        default=0.65, ge=0.0, le=1.0,
        description="Rule mode risk_tolerance ceiling for symptomatic isolation (status: assumed)"
    )
    rule_work_avoid_enforcement_threshold: float = Field(
        default=0.50, ge=0.0, le=1.0,
        description="Rule mode enforcement threshold for workplace avoidance (status: assumed)"
    )
    rule_work_avoid_trust_threshold: float = Field(
        default=0.40, ge=0.0, le=1.0,
        description="Rule mode trust threshold for workplace avoidance (status: assumed)"
    )
    # R6-C: Isolation Realism Parameters (status: assumed)
    symptom_onset_to_isolation_delay_days: float = Field(
        default=0.0, ge=0.0,
        description="Delay in days from symptom onset before isolation takes effect (status: assumed)"
    )
    fraction_who_ever_isolate: float = Field(
        default=1.0, ge=0.0, le=1.0,
        description="Maximum fraction of symptomatic agents who ever isolate (status: assumed)"
    )
    household_isolation_leakage: float = Field(
        default=0.0, ge=0.0, le=1.0,
        description="Residual non-household contact leakage while isolating (status: assumed)"
    )
    # R6-C: Student Mode Multipliers (status: assumed)
    student_fatigue_horizon_scale: float = Field(
        default=0.5, ge=0.0, le=2.0,
        description="Fatigue ramp multiplier over horizon in student mode (status: assumed)"
    )


class BehaviorPack(BaseModel):
    """Configuration bundle defining public behavior, traits, rumor network, and compliance dynamics."""
    name: str = Field(..., min_length=1)
    context: str = Field(
        ...,
        description="Cultural, geographical, and situational context injected into every decision prompt"
    )
    questions: List[DecisionQuestion] = Field(default_factory=list)
    traits: Dict[str, TraitDistribution] = Field(
        default_factory=lambda: {
            "compliance": TraitDistribution(mean=0.70, std=0.15),
            "rumor_susceptibility": TraitDistribution(mean=0.30, std=0.20),
            "risk_tolerance": TraitDistribution(mean=0.40, std=0.20),
            "institutional_trust": TraitDistribution(mean=0.60, std=0.20)
        }
    )
    rumor_spread_rate: float = Field(default=0.05, ge=0.0, le=1.0)
    rumor_topics: List[RumorTopic] = Field(default_factory=list)
    compliance_weights: ComplianceWeights = Field(default_factory=ComplianceWeights)
    execution_config: BehaviorExecutionConfig = Field(default_factory=BehaviorExecutionConfig)
    provenance: ProvenanceRecord
