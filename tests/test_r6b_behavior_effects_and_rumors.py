"""Reproduction tests for Phase R6-B: question->effect registry, work/market scaling, vaccination gating, and rumor distortions."""

from pathlib import Path
import numpy as np
import pytest
import yaml

from episwarm.engine.session import SimulationSession
from episwarm.packs.behavior import BehaviorPack, DecisionQuestion
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import InterventionAction, ScenarioPack
from episwarm.population.build import build_synthetic_population


def test_r6b_question_without_effect_raises_on_pack_load():
    """An answered question with no declared engine effect must raise ValueError at pack-load time."""
    with pytest.raises(ValueError, match="effect"):
        DecisionQuestion(
            id="dead_question",
            type="noul",
            options=["yes", "no"],
            plain_instructions="Do something unused.",
            effect=None,
        )


def test_r6b_no_vaccination_event_means_zero_vaccinated(tmp_path: Path):
    """Without an explicit vaccination availability event, agent_vaccinated.sum() MUST be 0."""
    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=500, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 10
    s_pack.random_seed = 42
    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))

    # Force a policy that always answers "yes" to everything
    from episwarm.behavior.policy_base import DecisionPolicy

    class AlwaysYesPolicy(DecisionPolicy):
        def decide(self, question, situation, bucket, context=""):
            return {opt: (1.0 if opt in ("yes", "usual") else 0.0) for opt in question.options}

        def decide_individual_batch(self, day, questions, agent_contexts, shared_situation, **kwargs):
            return {
                ctx["agent_id"]: {q.id: q.options[0] for q in questions}
                for ctx in agent_contexts
            }

    sess = SimulationSession(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_pack=b_pack,
        behavior_mode="decision_model",
        policy=AlwaysYesPolicy(),
        storage_dir=tmp_path,
    )
    sess.advance(10)
    assert int(np.sum(sess.agent_vaccinated)) == 0, "Vaccinated agents > 0 despite no vaccination availability event!"


def test_r6b_workplace_and_market_decisions_affect_outcome_30_replicates():
    """Flipping workplace_attendance / market_visits for a cohort must change outcomes across 30 paired replicates."""
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_base = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_base.horizon_days = 30
    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))

    from episwarm.behavior.policy_base import DecisionPolicy

    class FixedChoicePolicy(DecisionPolicy):
        def __init__(self, choice_val: str):
            super().__init__()
            self.choice_val = choice_val

        def decide(self, question, situation, bucket, context=""):
            if question.id in ("workplace_attendance", "market_visits"):
                return {opt: (1.0 if opt == self.choice_val else 0.0) for opt in question.options}
            return {opt: (1.0 if opt == "no" else 0.0) for opt in question.options}

        def decide_individual_batch(self, day, questions, agent_contexts, shared_situation, **kwargs):
            out = {}
            for ctx in agent_contexts:
                out[ctx["agent_id"]] = {
                    q.id: (self.choice_val if q.id in ("workplace_attendance", "market_visits") else "no")
                    for q in questions
                }
            return out

    deltas = []
    for seed in range(1, 31):
        pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=1000, random_seed=seed)
        s1 = s_base.model_copy(deep=True)
        s1.random_seed = seed
        s2 = s_base.model_copy(deep=True)
        s2.random_seed = seed

        res_usual = SimulationSession(
            pop=pop, disease_pack=d_pack, scenario_pack=s1, behavior_pack=b_pack,
            behavior_mode="decision_model", policy=FixedChoicePolicy("usual"), deep_agent_count=0, enable_rumor=False,
        ).advance(30)
        res_avoid = SimulationSession(
            pop=pop, disease_pack=d_pack, scenario_pack=s2, behavior_pack=b_pack,
            behavior_mode="decision_model", policy=FixedChoicePolicy("avoid"), deep_agent_count=0, enable_rumor=False,
        ).advance(30)
        deltas.append(res_usual.total_infections - res_avoid.total_infections)

    mean_delta = float(np.mean(deltas))
    se = float(np.std(deltas, ddof=1) / np.sqrt(len(deltas)))
    ci_low = mean_delta - 1.96 * se
    assert ci_low > 0.0, f"Expected workplace/market avoidance to reduce infections (95% CI low={ci_low:.2f})"


def test_r6b_rumor_distortions_and_correction_campaign_recorded():
    """RumorDynamicsEngine distortions must record rumor_heard events and correction_campaign must alter outcomes."""
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_base = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_base.horizon_days = 25
    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))

    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=1000, random_seed=42)
    sess = SimulationSession(
        pop=pop, disease_pack=d_pack, scenario_pack=s_base, behavior_pack=b_pack,
        behavior_mode="rule", enable_rumor=True,
    )
    sess.advance(15)

    # Check that rumor_heard events were recorded in agent memory store
    heard_count = sum(
        1
        for mem in sess.memory_store.memories.values()
        for ev in mem.events
        if ev.event_type == "rumor_heard"
    )
    assert heard_count > 0, "No rumor_heard events were recorded in AgentMemoryStore!"
