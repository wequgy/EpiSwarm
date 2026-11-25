"""Regression guard ensuring no hardcoded 18400, 1120, or literal 'A01' exist in src/ or web/src/ outside fixtures (Phase R5-B / R5-D)."""

from pathlib import Path
import re


def test_no_hardcoded_capacity_or_a01_in_src_and_web_src():
    exempt = {
        Path("src/episwarm/importers/templates.py").resolve(),
        Path("src/episwarm/mocks/fixtures.py").resolve(),
    }
    patterns = [re.compile(r"\b18400\b"), re.compile(r"\b1120\b"), re.compile(r'["\']A01["\']')]
    violations = []

    for py_file in Path("src").rglob("*.py"):
        if py_file.resolve() in exempt:
            continue
        text = py_file.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), start=1):
            for pat in patterns:
                if pat.search(line):
                    violations.append(f"{py_file}:{idx}: {line.strip()}")

    web_root = Path("web/src")
    web_test_dir = (web_root / "test").resolve()
    for ts_file in list(web_root.rglob("*.ts")) + list(web_root.rglob("*.tsx")):
        if web_test_dir in ts_file.resolve().parents:
            continue
        text = ts_file.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), start=1):
            for pat in patterns:
                if pat.search(line):
                    violations.append(f"{ts_file}:{idx}: {line.strip()}")

    assert not violations, "Hardcoded telemetry literals found in src/ or web/src/:\n" + "\n".join(violations)
