"""Test automated integrity scanner (Phase 25 Audit X1-X7)."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.integrity_scan import (
    run_full_scan,
    scan_unverified_real_status,
    scan_suspicious_builders_and_validation,
    scan_report_card_discrepancies,
    scan_fixed_multiplier_intervals,
    scan_hardcoded_job_ids,
    scan_silent_fallbacks,
    scan_production_mocks,
)


def test_active_codebase_zero_integrity_violations():
    """Ensure the active working tree has zero integrity violations."""
    root = Path(__file__).resolve().parent.parent
    violations = run_full_scan(root, include_quarantine=False)
    assert len(violations) == 0, f"Expected 0 violations in active tree, found {len(violations)}: {[str(v) for v in violations]}"


def test_quarantined_artifacts_properly_flagged():
    """Ensure scanner accurately flags known fabricated items in quarantine."""
    root = Path(__file__).resolve().parent.parent
    violations = run_full_scan(root, include_quarantine=True)
    assert len(violations) >= 25, f"Expected at least 25 violations in quarantine, found {len(violations)}"

    categories = {v.category for v in violations}
    assert "X1/X2_UNVERIFIED_REAL_DATA" in categories
    assert "X1/X3_FABRICATED_LOGIC" in categories
    assert "X4_REPORT_CONTRADICTS_CARD" in categories or "X4_REPORT_CONTRADICTS_THRESHOLD" in categories


def test_negative_control_fixed_multiplier_intervals(tmp_path):
    """Negative control: Verify scan flags fixed multiplier confidence intervals."""
    service_dir = tmp_path / "src" / "episwarm" / "service"
    service_dir.mkdir(parents=True, exist_ok=True)
    fake_file = service_dir / "bad_sim.py"
    fake_file.write_text("ci_lower = mean * 0.95\nci_upper = mean * 1.05\n", encoding="utf-8")

    violations = scan_fixed_multiplier_intervals(tmp_path)
    assert len(violations) >= 1
    assert violations[0].category == "T6_FIXED_MULTIPLIER_UNCERTAINTY"


def test_negative_control_hardcoded_job_id(tmp_path):
    """Negative control: Verify scan flags hardcoded job IDs."""
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    fake_file = src_dir / "module.py"
    fake_file.write_text("default_run = 'job_4cd06fe860e6'\n", encoding="utf-8")

    violations = scan_hardcoded_job_ids(tmp_path)
    assert len(violations) == 1
    assert violations[0].category == "T5_HARDCODED_JOB_ID"


def test_negative_control_silent_fallback(tmp_path):
    """Negative control: Verify scan flags silent fallbacks returning RulePolicy without allow_degrade."""
    b_dir = tmp_path / "src" / "episwarm" / "behavior"
    b_dir.mkdir(parents=True, exist_ok=True)
    fake_file = b_dir / "policy_fake.py"
    fake_file.write_text("def decide():\n    return RulePolicy(cache=cache)\n", encoding="utf-8")

    violations = scan_silent_fallbacks(tmp_path)
    assert len(violations) == 1
    assert violations[0].category == "T1_SILENT_FALLBACK"


def test_negative_control_production_mock(tmp_path):
    """Negative control: Verify scan flags production modules importing mocks."""
    api_dir = tmp_path / "src" / "episwarm" / "api"
    api_dir.mkdir(parents=True, exist_ok=True)
    fake_file = api_dir / "runs_prod.py"
    fake_file.write_text("from episwarm.mocks.fixtures import create_mock_run_summary\n", encoding="utf-8")

    violations = scan_production_mocks(tmp_path)
    assert len(violations) == 1
    assert violations[0].category == "T4_PRODUCTION_MOCK_IMPORT"
