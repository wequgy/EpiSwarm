"""Aggregate authority intake fixtures. All names and counts are synthetic."""

from datetime import date
from io import BytesIO
import hashlib
import json

import pytest
from fastapi import HTTPException, UploadFile

from episwarm.service.case_file import CaseFileService
from episwarm.service.population_register import normalize_register
from episwarm.service.models import RunCreateRequest
from episwarm.service import run_inputs


MAPPING = {"area_id": "Ward", "name": "Title", "population": "Residents"}
CONTENT = b"Ward,Title,Residents,Unmapped\nN01,North,400,discard-me\nS02,South,600,discard-me\n"


def test_authority_intake_persists_mapped_register_and_sample_through_real_handlers(tmp_path, monkeypatch):
    from episwarm.api.v2 import case_files

    service = CaseFileService(str(tmp_path))
    monkeypatch.setattr(case_files, "case_file_service", service)
    case = service.create_case_file("Aggregate fixture")
    result = case_files.register_population(
        case.id, "Fixture register", date(2020, 6, 30), json.dumps(MAPPING), 1000,
        UploadFile(BytesIO(CONTENT), filename="register.csv"),
    )
    assert result["source_population"] == 1000
    assert result["provenance"]["source_sha256"] == hashlib.sha256(CONTENT).hexdigest()
    assert "age" in result["missing_dimensions"]
    assert "discard-me" not in json.dumps(result)
    assert case_files.get_population_register(case.id) == result
    version = result["dataset_sha256"]
    sample = case_files.build_population_sample(case.id, case_files.PopulationSampleRequest(size=17))
    assert sample["dataset_sha256"] == version
    assert sample["ranges"] == [
        {"area_id": "N01", "first_id": 0, "count": 7},
        {"area_id": "S02", "first_id": 7, "count": 10},
    ]
    assert case_files.get_population_sample(case.id, sample["sample_sha256"]) == sample
    other_copy = service.duplicate_case_file(case.id, "Copy")
    assert case_files.get_population_register(other_copy.id) == result

    with pytest.raises(ValueError, match="fixed"):
        service.update_section(case.id, "area_population", {"total_population": 750})
    with pytest.raises(ValueError, match="unrepresented"):
        service.build_population_sample(case.id, 1)
    monkeypatch.setattr(run_inputs, "CaseFileService", lambda: service)
    monkeypatch.setattr(run_inputs, "RUNS_DIR", tmp_path / "runs")
    with pytest.raises(ValueError, match="Unavailable dimensions"):
        run_inputs.prepare_inputs(RunCreateRequest(case_id=case.id, region_id="example_synthetic", scenario_id="baseline"))


@pytest.mark.parametrize(
    ("data", "mapping", "total", "message"),
    [
        (CONTENT, MAPPING, 999, "control total"),
        (CONTENT.replace(b"S02", b"N01"), MAPPING, None, "repeats"),
        (CONTENT.replace(b"400", b"4.5"), MAPPING, None, "positive integer"),
        (CONTENT.replace(b"400,discard-me", b"400"), MAPPING, None, "wrong number"),
        (CONTENT, {"area_id": "Ward", "name": "Ward", "population": "Residents"}, None, "different CSV"),
        (CONTENT, ["x"], None, "Map area ID"),
    ],
)
def test_population_register_rejects_invalid_aggregate_inputs(data, mapping, total, message):
    with pytest.raises(ValueError, match=message):
        normalize_register(data, mapping, "Fixture", date(2020, 6, 30), total)


def test_invalid_upload_does_not_change_case(tmp_path, monkeypatch):
    from episwarm.api.v2 import case_files

    service = CaseFileService(str(tmp_path))
    monkeypatch.setattr(case_files, "case_file_service", service)
    case = service.create_case_file("Bad register")
    before = service.get_case_file(case.id)
    with pytest.raises(HTTPException) as error:
        case_files.register_population(case.id, "Fixture", date(2020, 6, 30), json.dumps(MAPPING), 999,
                                       UploadFile(BytesIO(CONTENT), filename="bad.csv"))
    assert error.value.status_code == 422
    assert service.get_case_file(case.id) == before
    assert not service.population_registers(case.id).directory.exists()

def test_register_replacement_keeps_prior_dataset_and_sample(tmp_path, monkeypatch):
    from episwarm.api.v2 import case_files

    service = CaseFileService(str(tmp_path))
    monkeypatch.setattr(case_files, "case_file_service", service)
    case = service.create_case_file("Revision fixture")
    old = service.register_population(case.id, normalize_register(CONTENT, MAPPING, "Fixture", date(2020, 6, 30)))
    sample = service.build_population_sample(case.id, 100)
    current = service.register_population(case.id, normalize_register(CONTENT, MAPPING, "Fixture", date(2021, 6, 30)))
    assert current["dataset_sha256"] != old["dataset_sha256"]
    assert case_files.get_population_register(case.id) == current
    assert case_files.get_population_register(case.id, version=old["dataset_sha256"]) == old
    assert case_files.get_population_sample(case.id, sample["sample_sha256"]) == sample

DEMOGRAPHICS = b"""Area,Band,Group,Number
N01,0-17,Female,75
N01,0-17,Male,80
N01,18+,Female,130
N01,18+,Male,115
S02,0-17,Female,100
S02,0-17,Male,103
S02,18+,Female,205
S02,18+,Male,192
"""
DEMOGRAPHIC_MAPPING = {"area_id": "Area", "age_band": "Band", "sex": "Group", "population": "Number"}


def test_joint_demographic_controls_and_lookup(tmp_path, monkeypatch):
    from episwarm.api.v2 import case_files

    service = CaseFileService(str(tmp_path))
    monkeypatch.setattr(case_files, "case_file_service", service)
    case = service.create_case_file("Demographic fixture")
    reference_date = date(2020, 6, 30)
    registered = case_files.register_population(
        case.id, "Fixture register", reference_date, json.dumps(MAPPING), 1000,
        UploadFile(BytesIO(CONTENT), filename="register.csv"),
        UploadFile(BytesIO(DEMOGRAPHICS), filename="counts.csv"),
        "Fixture joint counts", reference_date, json.dumps(DEMOGRAPHIC_MAPPING),
    )
    assert registered["schema_version"] == 2
    assert "age" not in registered["missing_dimensions"]
    assert "sex" not in registered["missing_dimensions"]
    assert "household_structure" in registered["missing_dimensions"]
    assert len(registered["demographic_cells"]) == 8
    sample = service.build_population_sample(case.id, 1000)
    int_counts = {(row["area_id"], row["age_band"], row["sex"]): row["count"] for row in sample["ranges"]}
    assert int_counts == {(row["area_id"], row["age_band"], row["sex"]): row["population"]
                          for row in registered["demographic_cells"]}
    assert sample["positive_cells_without_records"] == 0
    found = case_files.get_population_sample_resident(case.id, sample["sample_sha256"], 400)
    assert found["area_id"] == "S02"
    assert found["age_band"] == "0-17"
    assert found["sex"] == "Female"
    assert service.build_population_sample(case.id, 2)["positive_cells_without_records"] == 6
    with pytest.raises(HTTPException) as error:
        case_files.get_population_sample_resident(case.id, sample["sample_sha256"], 1000)
    assert error.value.status_code == 404


@pytest.mark.parametrize(("data", "reference_date", "message"), [
    (DEMOGRAPHICS.replace(b"75", b"74"), date(2020, 6, 30), "do not reconcile"),
    (DEMOGRAPHICS, date(2021, 3, 21), "reference date"),
    (DEMOGRAPHICS.replace(b"N01,18+,Female", b"N01,15+,Female"), date(2020, 6, 30), "overlap"),
    (DEMOGRAPHICS.replace(b"S02,0-17,Female", b"bad,0-17,Female"), date(2020, 6, 30), "unknown area"),
    (DEMOGRAPHICS.replace(b"S02,18+,Male", b"S02,18+,Female"), date(2020, 6, 30), "duplicate cell"),
    (DEMOGRAPHICS.replace(b"Female", b"All persons"), date(2020, 6, 30), "sex category"),
])
def test_demographic_controls_reject_incompatible_inputs(data, reference_date, message):
    from episwarm.service.population_register import add_demographic_controls

    register = normalize_register(CONTENT, MAPPING, "Fixture", date(2020, 6, 30))
    with pytest.raises(ValueError, match=message):
        add_demographic_controls(register, data, DEMOGRAPHIC_MAPPING, "Fixture", reference_date)
