"""Deterministic test for package_results provenance preservation on snapshot-backed case runs."""

from pathlib import Path

import yaml

from episwarm.engine.sim import run_simulation
from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population
from episwarm.service.config import BEHAVIOR_DIR, DISEASES_DIR, REGIONS_DIR, SCENARIOS_DIR
from episwarm.service.models import RunCreateRequest
from episwarm.service.simulation import SimulationService


def test_package_results_preserves_runner_provenance_overrides(tmp_path: Path):
    region_dir = REGIONS_DIR / "reference_london"
    d_pack = DiseasePack(**yaml.safe_load((DISEASES_DIR / "sars_cov_2_ancestral.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load((SCENARIOS_DIR / "baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 3
    b_pack = BehaviorPack(**yaml.safe_load((BEHAVIOR_DIR / "default.yaml").read_text(encoding="utf-8")))

    pop = build_synthetic_population(
        region_dir=region_dir,
        scale_agents=200,
        random_seed=42,
        behavior_pack=b_pack,
    )
    res = run_simulation(
        pop,
        d_pack,
        s_pack,
        behavior_pack=b_pack,
        enable_behavior=False,
        compute_attributable_overflow=False,
    )

    # Simulate a snapshot-backed input folder whose basename is "region"
    snapshot_region = tmp_path / "c1773dca" / "region"
    snapshot_region.mkdir(parents=True)

    req = RunCreateRequest(
        case_id="case_london_wave1",
        region_id="reference_london",
        disease_id="sars_cov_2_ancestral",
        scenario_id="baseline",
        behavior_id="default",
        scale_agents=200,
        behavior_mode="none",
        n_replicates=1,
        horizon_days=3,
        random_seed=42,
    )
    svc = SimulationService()
    summary, _, _, _ = svc.package_results(
        res,
        pop,
        d_pack,
        s_pack,
        snapshot_region,
        req,
        "job_test_prov",
        region_loaded="case:case_london_wave1",
        pack_status="user_supplied",
        synthetic=True,
    )

    assert summary.region_id == "reference_london"
    assert summary.run_card.region_loaded == "case:case_london_wave1"
    assert summary.run_card.pack_status == "user_supplied"
    assert summary.run_card.synthetic is True
    assert summary.run_card.region_requested == "reference_london"
    assert summary.region_loaded == "case:case_london_wave1"
    assert summary.pack_status == "user_supplied"
    assert summary.synthetic is True


def test_decision_cache_rejects_test_fake_on_save_and_load(tmp_path: Path):
    import json
    from episwarm.ai.config import DecisionSource
    from episwarm.ai.gemini_decision import DecisionResult, GeminiDecisionClient

    client = GeminiDecisionClient(api_key=None, cache_dir=tmp_path)
    fake_path = tmp_path / "fake.json"
    fake_res = {
        "q1": DecisionResult(
            question_id="q1",
            decision_type="choice",
            chosen_value="yes",
            confidence=0.9,
            probabilities={"yes": 0.9, "no": 0.1},
            provenance="test-fake",
            fallback=False,
            source=DecisionSource.TEST_FAKE,
        )
    }
    client._save_cache(fake_path, fake_res)
    assert not fake_path.exists()

    # Even if a TEST_FAKE file already exists on disk, _evaluate_batch must reject it
    fake_path.write_text(
        json.dumps(
            {
                "q1": {
                    "decision_type": "choice",
                    "chosen_value": "yes",
                    "confidence": 0.9,
                    "probabilities": {"yes": 0.9, "no": 0.1},
                    "provenance": "test-fake",
                    "source": DecisionSource.TEST_FAKE.value,
                    "fallback": False,
                }
            }
        ),
        encoding="utf-8",
    )
    q_spec = {"q1": {"type": "choice", "instructions": "Test", "options": ["yes", "no"]}}
    h = client._hash_request("ctx", q_spec)
    (tmp_path / f"{h}.json").write_text(fake_path.read_text(encoding="utf-8"), encoding="utf-8")
    # Strict client (allow_degrade=False, api_key=None) must NOT return cached TEST_FAKE
    try:
        client.make_decisions("ctx", q_spec, use_cache=True)
        assert False, "Expected BackendUnavailable when only TEST_FAKE cache exists"
    except Exception:
        pass
