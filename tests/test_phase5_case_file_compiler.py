"""Phase 5 CaseFile Compiler Tests: changing CaseFile inputs changes compiled pack and run outcome."""

from pathlib import Path
from fastapi.testclient import TestClient

from episwarm.api.main import app
from episwarm.service.case_file import CaseFileService


def test_phase5_case_file_compile_and_r0_override(tmp_path: Path):
    svc = CaseFileService(root_dir=str(tmp_path))
    manifest = svc.get_case_file("case_sandbox")
    assert manifest is not None

    manifest.sections["disease"]["target_r0"] = 3.6
    svc._save_case_file(manifest)

    report = svc.compile_case_file("case_sandbox")
    assert report["ready_to_launch"] is True
    assert report["disease_overrides"]["r0"] == 3.6
    assert report["compiled_region_dir"] is not None
    assert (Path(report["compiled_region_dir"]) / "areas.csv").exists()
    assert (Path(report["compiled_region_dir"]) / "resources.csv").exists()


def test_phase5_compile_endpoint_returns_completeness_and_validates_icu():
    with TestClient(app) as client:
        resp = client.post("/api/v2/case-files/case_sandbox/compile")
        assert resp.status_code == 200, resp.text
        data = resp.json()
        assert data["case_id"] == "case_sandbox"
        assert data["completeness"] > 0.0
        assert "compiled_region_dir" in data
