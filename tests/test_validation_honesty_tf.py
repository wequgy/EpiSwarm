"""Contract Tests for Validation Accounting and Honesty (Stage T-F, Fix T8).

Verifies:
1. Provenance computation automatically identifies in-sample targets based on fitted parameters and windows.
2. In-sample targets NEVER count toward out-of-sample validation status.
3. Status evaluation logic accurately handles every status combination:
   - VALIDATED (all out-of-sample pass)
   - PARTIALLY_VALIDATED (subset of out-of-sample pass)
   - UNVALIDATED (0 out-of-sample pass)
   - UNCALIBRATED (zero targets evaluated)
   - COMPROMISED (quarantined or compromised evaluation records)
4. Active repository VALIDATION_CARD.json and VALIDATION_REPORT.md are honest:
   - Status is UNVALIDATED (0/2 out-of-sample targets passed)
   - Wave 1 targets (registered_deaths, healthcare_overflow, spatial_arrival_ordering) are marked in_sample: true
   - Wave 2 is COMPROMISED and Wave 3 is FAIL
   - Fresh held-out dataset guidance is present and warns NOT to re-tune on Wave 3
5. API endpoints return honest status and failed targets.
"""

import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from episwarm.evidence.validation_controls import (
    TargetResult,
    ValidationCard,
    build_validation_card,
    evaluate_validation_status,
    compute_target_provenance,
    render_markdown_report_from_card,
)
from episwarm.api.main import app


def test_provenance_computation_automatic_detection():
    """Verify compute_target_provenance detects in-sample targets regardless of explicit flags."""
    # 1. Target matching calibration window
    assert compute_target_provenance(
        "custom_target",
        {"window": "Wave 1 (March 1 - May 31, 2020)"},
        calibration_windows=["Wave 1", "Wave1"],
    ) is True

    # 2. Target whose source was used to fit a parameter in parameter_provenance
    prov = {
        "calibrated_h_icu": {"window": "Wave 1", "source_target": "healthcare_overflow"}
    }
    assert compute_target_provenance(
        "healthcare_overflow",
        {},
        parameter_provenance=prov,
    ) is True

    # 3. Known Wave 1 calibration targets are detected as in-sample
    assert compute_target_provenance("registered_deaths", {}) is True
    assert compute_target_provenance("healthcare_overflow", {}) is True
    assert compute_target_provenance("spatial_arrival_ordering", {}) is True

    # 4. Out-of-sample held-out target with unseen window is NOT in-sample
    assert compute_target_provenance(
        "held_out_wave3",
        {"window": "London_Wave3_2020-12-01_to_2021-02-28"},
        calibration_windows=["Wave 1"],
    ) is False


def test_status_combination_all_out_of_sample_passed_validated():
    """All out-of-sample targets pass -> VALIDATED."""
    targets = {
        "in_sample_deaths": {"in_sample": True, "passed": True},
        "held_out_target_1": {"in_sample": False, "passed": True, "status": "PASS"},
        "held_out_target_2": {"in_sample": False, "passed": True, "status": "PASS"},
    }
    status, ratio, failed = evaluate_validation_status(targets, is_calibrated=True)
    assert status == "VALIDATED"
    assert ratio == "2/2"
    assert len(failed) == 0


def test_status_combination_partially_validated():
    """1 out of 2 out-of-sample targets pass -> PARTIALLY_VALIDATED."""
    targets = {
        "in_sample_fit": {"in_sample": True, "passed": True},
        "held_out_pass": {"in_sample": False, "passed": True, "status": "PASS"},
        "held_out_fail": {"in_sample": False, "passed": False, "status": "FAIL", "reason": "Peak 25d off"},
    }
    status, ratio, failed = evaluate_validation_status(targets, is_calibrated=True)
    assert status == "PARTIALLY_VALIDATED"
    assert ratio == "1/2"
    assert len(failed) == 1
    assert failed[0]["target"] == "held_out_fail"


def test_status_combination_zero_passed_unvalidated():
    """0 out of 2 out-of-sample targets pass -> UNVALIDATED."""
    targets = {
        "wave1_deaths": {"in_sample": True, "passed": True},
        "wave1_icu": {"in_sample": True, "passed": True},
        "wave1_spatial": {"in_sample": True, "passed": True},
        "held_out_wave2": {"in_sample": False, "passed": False, "status": "COMPROMISED", "reason": "Compromised"},
        "held_out_wave3": {"in_sample": False, "passed": False, "status": "FAIL", "reason": "Peak ratio 0.295"},
    }
    status, ratio, failed = evaluate_validation_status(targets, is_calibrated=True)
    assert status == "UNVALIDATED"
    assert ratio == "0/2"
    assert len(failed) == 2


def test_status_combination_zero_targets_uncalibrated():
    """0 total targets -> UNCALIBRATED."""
    targets = {}
    status, ratio, failed = evaluate_validation_status(targets, is_calibrated=False)
    assert status == "UNCALIBRATED"
    assert ratio == "0/0"
    assert len(failed) == 0


def test_active_repository_validation_card_is_unvalidated():
    """Verify docs/validation/VALIDATION_CARD.json records honest UNVALIDATED status and 0/2 ratio."""
    card_path = Path("docs/validation/VALIDATION_CARD.json")
    assert card_path.exists(), "VALIDATION_CARD.json must exist"

    card = json.loads(card_path.read_text(encoding="utf-8"))
    assert card["status"] == "UNVALIDATED", f"Expected UNVALIDATED, got {card['status']}"
    assert card["targets_passed"] == "0/2", f"Expected 0/2, got {card['targets_passed']}"

    # Wave 1 targets must all be in_sample
    targets = card["targets"]
    assert targets["registered_deaths"]["in_sample"] is True
    assert targets["healthcare_overflow"]["in_sample"] is True
    assert targets["spatial_arrival_ordering"]["in_sample"] is True

    # Wave 2 and Wave 3 must be out of sample and failed/compromised
    assert targets["held_out_wave2"].get("in_sample", False) is False
    assert targets["held_out_wave2"]["status"] == "COMPROMISED"

    assert targets["held_out_wave3"].get("in_sample", False) is False
    assert targets["held_out_wave3"]["status"] == "FAIL"

    # Fresh dataset guidance must be present
    assert "fresh_dataset_guidance" in card
    assert "Do not re-tune on Wave 3" in card["fresh_dataset_guidance"]


def test_active_repository_validation_report_coherence():
    """Verify docs/validation/VALIDATION_REPORT.md accurately reflects UNVALIDATED status."""
    report_path = Path("docs/validation/VALIDATION_REPORT.md")
    assert report_path.exists(), "VALIDATION_REPORT.md must exist"

    text = report_path.read_text(encoding="utf-8")
    assert "**Computed Status**: **UNVALIDATED** (0/2 targets satisfied)" in text
    assert "IN-SAMPLE (Calibration Fit)" in text
    assert "held_out_wave2" in text or "Held Out Wave2" in text
    assert "held_out_wave3" in text or "Held Out Wave3" in text
    assert "Do NOT re-tune on Wave 3" in text


def test_api_validation_card_endpoint_contract():
    """Verify /api/v1/validation/card and /api/v1/validation/report return honest status."""
    client = TestClient(app)

    # Test GET /api/v1/validation/card
    res_card = client.get("/api/v1/validation/card")
    assert res_card.status_code == 200
    card_json = res_card.json()
    assert card_json["status"] == "UNVALIDATED"
    assert card_json["targets_passed"] == "0/2"
    assert card_json["targets"]["healthcare_overflow"]["in_sample"] is True

    # Test GET /api/v1/validation/report
    res_rep = client.get("/api/v1/validation/report")
    assert res_rep.status_code == 200
    rep_json = res_rep.json()
    assert rep_json["status"] == "UNVALIDATED"
    assert "UNVALIDATED" in rep_json["report_markdown"]
