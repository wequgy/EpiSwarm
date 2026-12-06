import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from episwarm.calibrate.engine import run_regional_calibration
from episwarm.evidence.held_out import HeldOutGate, HeldOutGateError
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population


def test_phase5_calibration_scales_by_sampling_ratio_and_handles_missing_admissions():
    pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=500, random_seed=42)
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/sars_cov_2_ancestral.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))

    # Synthetic 10-day observed df with NaN hospitalized column (like Wave 1)
    obs_df = pd.DataFrame({
        "date": pd.date_range("2020-03-01", periods=10, freq="D").strftime("%Y-%m-%d"),
        "hospitalized": [np.nan] * 10,
        "deaths": [0.0, 0.0, 0.0, 1.0, 2.0, 3.0, 5.0, 8.0, 10.0, 12.0],
    })

    cal = run_regional_calibration(
        pop=pop,
        base_disease=d_pack,
        base_scenario=s_pack,
        contacts_df=None,
        observed_df=obs_df,
        region_name="example_synthetic",
        replicates_per_eval=1,
        max_iter=2,
        random_seed=42,
        enable_behavior=False,
        behavior_mode="none",
        n_final_reps=2,
    )
    assert cal.metadata["enable_behavior"] is False
    assert cal.metadata["behavior_mode"] == "none"
    assert cal.metadata["has_admissions"] is False
    assert cal.metadata["sampling_ratio"] == pytest.approx(pop.sampling_ratio)
    assert cal.behavior_kappa.estimate == 0.0
    assert cal.replicate_deaths.shape == (2, 10)


def test_phase5_held_out_gate_blocks_compromised_wave2():
    gate = HeldOutGate()
    with pytest.raises(HeldOutGateError, match="COMPROMISED"):
        gate.load_held_out_dataset(
            file_path=Path("regions/reference_london/observed_cases.csv"),
            expected_protocol_hash=gate.compute_current_protocol_hash(),
            model_version="v3.0.0",
            held_out_window="London_Wave2_2020-09-01_to_2020-11-30",
            parameters={},
        )


def test_phase5_validation_card_and_report_agree():
    card = json.loads(Path("docs/validation/VALIDATION_CARD.json").read_text(encoding="utf-8"))
    report = Path("docs/validation/VALIDATION_REPORT.md").read_text(encoding="utf-8")

    assert card["status"] == "UNCALIBRATED"
    assert card["targets_passed"] == "0/4"
    assert card["targets"]["held_out_wave2"]["status"] == "COMPROMISED"
    assert card["targets"]["held_out_wave3"]["status"] == "FAIL"
    assert card["targets"]["independent_validation"]["status"] == "BLOCKED"
    assert "UNVALIDATED / UNCALIBRATED" in report
    assert "BLOCKED" in report
    assert "COMPROMISED" in report
    assert str(card["calibrated_parameters"]["R0_posterior_mean"]) in report
