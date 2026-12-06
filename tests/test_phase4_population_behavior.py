from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
import yaml

from episwarm.behavior.hierarchical import HierarchicalCoefficients
from episwarm.behavior.teacher_student import CoMixEmpiricalTeacher, VectorizedStudentEvaluator
from episwarm.engine.session import SimulationSession
from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack, SeedingConfig
from episwarm.packs.schema import ProvenanceStatus
from episwarm.population.build import build_synthetic_population
from episwarm.population.households import compose_households

LONDON_DIR = Path("regions/reference_london")


def test_phase4_population_london_age_marginals_and_provenance():
    pop = build_synthetic_population(LONDON_DIR, scale_agents=10000, random_seed=42)
    assert pop.attribute_provenance["area_population"] == "SOURCED"
    assert pop.attribute_provenance["age"] == "SOURCED"
    assert pop.attribute_provenance["sex"] == "ASSUMED_UNIFORM_50_50"
    assert pop.attribute_provenance["occupation_class"] == "ASSUMED_DEFAULT_RATE"
    assert pop.attribute_provenance["comorbidity"] == "MISSING"
    assert pop.attribute_provenance["psychographic_traits"] == "SYNTHETIC_GAUSSIAN"

    # Compare generated London-wide 4 age-band shares against ONS age_structure.csv weighted by borough population
    age_df = pd.read_csv(LONDON_DIR / "age_structure.csv")
    areas_df = pd.read_csv(LONDON_DIR / "areas.csv")[["area_id", "population"]]
    merged = age_df.merge(areas_df, on="area_id")
    merged["weighted_pop"] = merged["share"] * merged["population"]
    emp_tot = merged.groupby("age_band")["weighted_pop"].sum()
    emp_shares = (emp_tot / emp_tot.sum()).to_dict()

    sim_shares = {
        "0-4": float(np.mean((pop.age >= 0) & (pop.age <= 4))),
        "5-17": float(np.mean((pop.age >= 5) & (pop.age <= 17))),
        "18-64": float(np.mean((pop.age >= 18) & (pop.age <= 64))),
        "65+": float(np.mean(pop.age >= 65)),
    }
    for band, target in emp_shares.items():
        assert abs(sim_shares[band] - float(target)) < 0.02, f"Age band {band} drifted: {sim_shares[band]} vs {target}"


def test_phase4_households_have_working_adults_with_children():
    rng = np.random.default_rng(42)
    ages = np.concatenate([
        np.full(300, 10, dtype=np.int8),   # children
        np.full(500, 35, dtype=np.int8),   # working-age adults
        np.full(200, 72, dtype=np.int8),   # elders
    ])
    hh_ids = compose_households(ages, target_mean_size=2.5, rng=rng)
    assert np.all(hh_ids >= 0)
    for h in np.unique(hh_ids):
        members = ages[hh_ids == h]
        assert np.any(members >= 18), "Every household must have an adult"
        if np.any(members < 18):
            assert np.any((members >= 18) & (members < 65)), "Child households should include working-age adults when available"


def test_phase4_comix_teacher_and_hierarchical_provenance():
    teacher = CoMixEmpiricalTeacher()
    assert teacher.calibrated is True
    # 4-parameter OLS fit (not hardcoded -0.45)
    assert abs(teacher.beta_weights["fatigue"] - (-0.45)) > 0.05
    assert abs(teacher.beta_weights["fatigue"] - (-0.5535)) < 0.02
    assert teacher.beta_weights["stringency"] > 2.5
    assert teacher.beta_weights["vulnerability"] > 0.0

    coefs = HierarchicalCoefficients()
    assert coefs.provenance.status == ProvenanceStatus.ASSUMED


def test_phase4_student_mode_executes_evaluator_and_respects_work_polarity():
    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=400, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/sars_cov_2_ancestral.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/targeted_containment.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 10
    s_pack.behavior_mode = "student"
    s_pack.seeding = SeedingConfig(area_id="A01", seed_all_areas=False, initial_cases_per_area=10, seeded_state="I_symp")
    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))

    with patch.object(VectorizedStudentEvaluator, "evaluate_vectorized", wraps=VectorizedStudentEvaluator().evaluate_vectorized) as spy_eval:
        sess = SimulationSession(
            pop=pop,
            disease_pack=d_pack,
            scenario_pack=s_pack,
            behavior_pack=b_pack,
            behavior_mode="student",
            allow_degrade=True,
        )
        res = sess.advance()
        assert spy_eval.call_count > 0
        assert res.manifest["decision_counts"]["student"] > 0
        assert res.manifest["policy_backend"] == "student_comix_vectorized (fallback)"

    # Verify LocalLogprobPolicy execution path when local student model is provided
    from episwarm.behavior.policy_local import LocalLogprobPolicy
    mock_local = LocalLogprobPolicy(base_url="http://localhost:11434")
    with patch.object(mock_local, "decide", return_value={"attend": 0.2, "avoid": 0.8, "yes": 0.8, "no": 0.2, "mask": 0.8, "none": 0.2, "isolate": 0.9, "normal": 0.1}) as spy_local:
        sess_local = SimulationSession(
            pop=pop,
            disease_pack=d_pack,
            scenario_pack=s_pack,
            behavior_pack=b_pack,
            policy=mock_local,
            behavior_mode="student",
        )
        res_local = sess_local.advance()
        assert spy_local.call_count > 0
        assert res_local.manifest["policy_backend"] == "locallogprob"
        assert res_local.manifest["decision_counts"]["student"] > 0

    # Polarity test: high p_work (0.95) must produce LOW agent_work_avoid (< 0.15)
    sess_pol = SimulationSession(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_pack=b_pack,
        behavior_mode="student",
        allow_degrade=True,
    )
    with patch.object(sess_pol.student_evaluator, "evaluate_vectorized", return_value=np.full(pop.n_agents, 0.95, dtype=np.float32)):
        sess_pol.advance()
        assert float(np.mean(sess_pol.agent_work_avoid)) < 0.15
        assert float(np.mean(sess_pol.agent_work_scale)) > 0.85
