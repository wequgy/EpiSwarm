"""Hard regression tests ensuring London Wave 1 uses the verified 33-borough 9,002,488 Greater London population."""

import csv
from pathlib import Path

from episwarm.service.case_file import CaseFileService
from episwarm.service.config import REGIONS_DIR
from episwarm.service.models import RunCreateRequest
from episwarm.service.run_inputs import prepare_inputs


LEGACY_FIVE_AREA_SHA = "c1773dca158d7c08b1aff4a35b32da4e4f96aca62252ef89667f91451c3a5cf9"
LEGACY_FIVE_IDS = {"camden", "westminster", "lambeth", "southwark", "tower_hamlets"}


def test_london_wave1_compiles_to_verified_33_boroughs_and_9002488_residents():
    svc = CaseFileService()
    case = svc.get_case_file("case_london_wave1")
    ap = case.sections["area_population"]
    assert ap["region_id"] == "reference_london"
    assert ap["total_population"] == 9_002_488
    assert len(ap["areas"]) == 33
    assert ap["demographic_dataset"]["areas_count"] == 33
    assert ap["demographic_dataset"]["area_age_cells"] == 132
    assert ap["demographic_dataset"]["area_age_sex_cells"] == 264

    compiled = svc.compile_case_file("case_london_wave1")
    assert compiled["ready_to_launch"] is True
    region_dir = Path(compiled["compiled_region_dir"])

    with (REGIONS_DIR / "reference_london" / "areas.csv").open(encoding="utf-8-sig", newline="") as f:
        ref_areas = {r["area_id"]: int(r["population"]) for r in csv.DictReader(f)}
    with (region_dir / "areas.csv").open(encoding="utf-8-sig", newline="") as f:
        comp_areas = {r["area_id"]: int(r["population"]) for r in csv.DictReader(f)}

    assert len(comp_areas) == 33
    assert comp_areas == ref_areas
    assert sum(comp_areas.values()) == 9_002_488
    assert not (LEGACY_FIVE_IDS & set(comp_areas))

    with (REGIONS_DIR / "reference_london" / "age_structure.csv").open(encoding="utf-8-sig", newline="") as f:
        ref_ages = [(r["area_id"], r["age_band"], r["share"]) for r in csv.DictReader(f)]
    with (region_dir / "age_structure.csv").open(encoding="utf-8-sig", newline="") as f:
        comp_ages = [(r["area_id"], r["age_band"], r["share"]) for r in csv.DictReader(f)]

    assert len(comp_ages) == 132
    assert comp_ages == ref_ages


def test_london_wave1_prepare_inputs_produces_fresh_33_borough_manifest():
    req = RunCreateRequest(
        case_id="case_london_wave1",
        region_id="reference_london",
        disease_id="sars_cov_2_ancestral",
        scenario_id="baseline",
        behavior_id="default",
        scale_agents=50000,
        behavior_mode="rule",
        n_replicates=1,
        horizon_days=90,
        random_seed=42,
    )
    frozen_dir, manifest = prepare_inputs(req)

    assert req.execution_sha256 != LEGACY_FIVE_AREA_SHA
    assert manifest["population"]["areas"] == 33
    assert manifest["population"]["represented"] == 9_002_488
    assert not any("London Wave 1 case areas differ" in b for b in manifest["launch_blockers"])

    with (frozen_dir / "region" / "areas.csv").open(encoding="utf-8-sig", newline="") as f:
        frozen_areas = list(csv.DictReader(f))
    assert len(frozen_areas) == 33
    assert sum(int(r["population"]) for r in frozen_areas) == 9_002_488
