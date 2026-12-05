"""Tests for Phase R6-D: stratified deep agents, checkpoint persistence, typed BackendUnavailable, student uncalibrated."""

from pathlib import Path
import numpy as np
import pytest
import yaml

from episwarm.ai.config import BackendUnavailable
from episwarm.behavior.teacher_student import CoMixEmpiricalTeacher
from episwarm.engine.session import SimulationSession
from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population


def test_r6d_deep_agents_stratified_and_persisted_in_checkpoint():
    """Deep agents must be stratified across area x age_band x comorbidity and restored from checkpoint."""
    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=4000, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 5
    s_pack.random_seed = 42
    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))

    sess = SimulationSession(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_pack=b_pack,
        behavior_mode="rule",
        deep_agent_count=400,
    )
    # Not simply 0..399
    assert not np.array_equal(sess.deep_agents, np.arange(400, dtype=np.int32))
    # Area proportions within 5% tolerance
    pop_area_share = np.bincount(pop.area_id, minlength=len(pop.int_to_area_id)) / float(pop.n_agents)
    deep_area_share = np.bincount(pop.area_id[sess.deep_agents], minlength=len(pop.int_to_area_id)) / float(len(sess.deep_agents))
    assert np.all(np.abs(pop_area_share - deep_area_share) < 0.05)

    res = sess.advance(2)
    assert res.checkpoint is not None
    assert res.checkpoint.deep_agents is not None
    assert np.array_equal(res.checkpoint.deep_agents, sess.deep_agents)

    sess2 = SimulationSession(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_pack=b_pack,
        behavior_mode="rule",
        deep_agent_count=400,
        checkpoint=res.checkpoint,
    )
    assert np.array_equal(sess2.deep_agents, sess.deep_agents)


def test_r6d_student_uncalibrated_raises_typed_backend_unavailable(tmp_path: Path):
    """CoMixEmpiricalTeacher with missing evidence file must raise BackendUnavailable(error_code='student_uncalibrated')."""
    teacher = CoMixEmpiricalTeacher(data_path=tmp_path / "missing_comix.csv")
    assert not teacher.calibrated
    with pytest.raises(BackendUnavailable) as exc_info:
        teacher.get_macro_prior("wear_mask", age=30, policy_stringency=0.5)
    assert exc_info.value.error_code == "student_uncalibrated"
