"""Regression guard ensuring no hardcoded 18400, 1120, or literal 'A01' exist in src/ outside fixtures (Phase R5-B / B5)."""

from pathlib import Path
import re


def test_no_hardcoded_capacity_or_a01_in_src():
    src_root = Path("src")
    exempt = {
        Path("src/episwarm/importers/templates.py").resolve(),
        Path("src/episwarm/mocks/fixtures.py").resolve(),
    }
    patterns = [re.compile(r"\b18400\b"), re.compile(r"\b1120\b"), re.compile(r'["\']A01["\']')]
    violations = []

    for py_file in src_root.rglob("*.py"):
        if py_file.resolve() in exempt:
            continue
        text = py_file.read_text(encoding="utf-8")
        for idx, line in enumerate(text.splitlines(), start=1):
            for pat in patterns:
                if pat.search(line):
                    violations.append(f"{py_file}:{idx}: {line.strip()}")

    assert not violations, "Hardcoded telemetry literals found in src/:\n" + "\n".join(violations)
