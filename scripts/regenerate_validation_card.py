"""Regenerate VALIDATION_CARD.json and VALIDATION_REPORT.md with Strict Provenance (Stage T-F).

Enforces:
1. Any target whose window or data was used to fit any parameter is IN-SAMPLE automatically.
   - registered_deaths: Wave 1 in-sample
   - healthcare_overflow: Wave 1 in-sample (calibrated_h_icu and dwell times fitted)
   - spatial_arrival_ordering: Wave 1 in-sample (multi-borough seeding fitted)
2. Only out-of-sample targets count toward status:
   - held_out_wave2: COMPROMISED (0 passed)
   - held_out_wave3: FAIL (0 passed)
   Out-of-sample passes: 0/2.
3. Honest overall status: UNVALIDATED.
4. Surfaced failed targets with exact metrics and reasons.
5. Sourced instructions for fresh held-out dataset outside the repository without re-tuning on Wave 3.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from episwarm.evidence.validation_controls import (
    ValidationCard,
    render_markdown_report_from_card,
    evaluate_validation_status,
)


def regenerate_validation_card_and_report() -> ValidationCard:
    card_path = Path("docs/validation/VALIDATION_CARD.json")
    rep_path = Path("docs/validation/VALIDATION_REPORT.md")

    if card_path.exists():
        card_data = json.loads(card_path.read_text(encoding="utf-8"))
    else:
        card_data = {"status": "UNCALIBRATED", "targets": {}}

    # Preserve or update target values with provenance
    targets = card_data.get("targets", {})

    # Ensure in-sample tags and windows on Wave 1 targets
    if "registered_deaths" in targets:
        targets["registered_deaths"]["in_sample"] = True
        targets["registered_deaths"]["window"] = "Wave 1 (March 1 - May 31, 2020)"
        targets["registered_deaths"]["status"] = "IN-SAMPLE"

    if "healthcare_overflow" in targets:
        targets["healthcare_overflow"]["in_sample"] = True
        targets["healthcare_overflow"]["window"] = "Wave 1 (March 1 - May 31, 2020)"
        targets["healthcare_overflow"]["status"] = "IN-SAMPLE"

    if "spatial_arrival_ordering" in targets:
        targets["spatial_arrival_ordering"]["in_sample"] = True
        targets["spatial_arrival_ordering"]["window"] = "Wave 1 (March 1 - May 31, 2020)"
        targets["spatial_arrival_ordering"]["status"] = "IN-SAMPLE"

    if "held_out_wave2" in targets:
        targets["held_out_wave2"]["in_sample"] = False
        targets["held_out_wave2"]["passed"] = False
        targets["held_out_wave2"]["status"] = "COMPROMISED"
        targets["held_out_wave2"]["reason"] = (
            "Auditor finding Y4: Prior evaluations accessed local held-out dataset without "
            "hash chaining or counter increments; dataset compromised for v3.0.0."
        )

    if "held_out_wave3" in targets:
        targets["held_out_wave3"]["in_sample"] = False
        targets["held_out_wave3"]["passed"] = False
        targets["held_out_wave3"]["status"] = "FAIL"
        targets["held_out_wave3"]["reason"] = (
            "Peak ratio 0.295 outside [0.70, 1.30], timing error 33 days outside <= 10 days, cumulative error 93.0%"
        )

    parameter_provenance = {
        "R0_posterior_mean": {"window": "Wave 1", "source_target": "registered_deaths"},
        "I0_initial_seeds": {"window": "Wave 1", "source_target": "registered_deaths"},
        "kappa_npi_reduction": {"window": "Wave 1", "source_target": "registered_deaths"},
        "calibrated_h_icu": {"window": "Wave 1", "source_target": "healthcare_overflow"},
        "multi_borough_importation_seeding": {"window": "Wave 1", "source_target": "spatial_arrival_ordering"},
    }

    status, targets_passed, failed_targets = evaluate_validation_status(
        targets,
        calibration_windows=["Wave 1", "Wave 1 (March 1 - May 31, 2020)", "London_Wave1_2020-03-01_to_2020-05-31"],
        parameter_provenance=parameter_provenance,
        is_calibrated=True,
    )

    fresh_guidance = (
        "To establish genuine empirical validation without data snooping or overfitting: "
        "Do not re-tune on Wave 3. Obtain an external UKHSA / NHS surveillance dataset "
        "from an unobserved region outside this repository (e.g. Greater Manchester Wave 1 "
        "or Birmingham & West Midlands Wave 1) and evaluate via HeldOutEvaluationGate."
    )

    card_data["status"] = status
    card_data["region"] = card_data.get("region", "Greater London Reference Pack (regions/reference_london)")
    card_data["calibration_window"] = "Wave 1 (March 1 - May 31, 2020)"
    card_data["parameter_provenance"] = parameter_provenance
    card_data["targets_passed"] = targets_passed
    card_data["targets"] = targets
    card_data["failed_targets"] = failed_targets
    card_data["fresh_dataset_guidance"] = fresh_guidance
    card_data["generated_at"] = datetime.now(timezone.utc).isoformat()

    card_path.parent.mkdir(parents=True, exist_ok=True)
    card_path.write_text(json.dumps(card_data, indent=2), encoding="utf-8")
    print(f"Updated machine card: {card_path} -> Status: {status}, Passed: {targets_passed}")

    # Generate Markdown Report
    card_obj = ValidationCard(
        status=status,
        region_id=card_data["region"],
        targets_passed=targets_passed,
        targets=targets,
        all_passed=(status == "VALIDATED"),
        failed_targets=failed_targets,
        fresh_dataset_guidance=fresh_guidance,
        assumptions=card_data.get("assumptions"),
        calibration_window=card_data.get("calibration_window"),
        calibrated_parameters=card_data.get("calibrated_parameters"),
        model_version=card_data.get("model_version"),
        ledger_authenticated=card_data.get("ledger_authenticated"),
        generated_at=card_data.get("generated_at"),
    )

    report_markdown = render_markdown_report_from_card(card_obj)
    rep_path.parent.mkdir(parents=True, exist_ok=True)
    rep_path.write_text(report_markdown, encoding="utf-8")
    print(f"Updated validation report: {rep_path}")

    return card_obj


if __name__ == "__main__":
    regenerate_validation_card_and_report()
