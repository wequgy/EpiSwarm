"""Local, content-addressed execution inputs shared by review, preflight and the runner."""
from __future__ import annotations

import csv
import io
import hashlib
import json
import tempfile
from pathlib import Path

import yaml

from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.packs.behavior import BehaviorPack
from episwarm.service.case_file import CaseFileService
from episwarm.service.config import BEHAVIOR_DIR, DISEASES_DIR, REGIONS_DIR, RUNS_DIR, SCENARIOS_DIR
from episwarm.service.models import RunCreateRequest


def prepare_inputs(req: RunCreateRequest) -> tuple[Path, dict]:
    root = RUNS_DIR / "_inputs"
    root.mkdir(parents=True, exist_ok=True)
    case = None
    if req.case_id:
        service = CaseFileService()
        case = (service.load_snapshot(req.case_id, req.snapshot_sha256) if req.snapshot_sha256
                else service.compile_case_file(req.case_id))
        if not case["ready_to_launch"]:
            raise ValueError(f"Incomplete case: {case['errors'] + case['missing_fields']}")
        req.snapshot_sha256 = case["snapshot_sha256"]
    elif req.snapshot_sha256:
        raise ValueError("Case snapshot requires case identity")

    disease_id = req.disease_id
    if case and "disease_id" not in req.model_fields_set:
        disease_id = case["disease_overrides"]["preset_id"]
    source_region = Path(case["compiled_region_dir"]) if case else REGIONS_DIR / req.region_id
    inputs = {}
    for key, base, identifier in (("disease", DISEASES_DIR, disease_id), ("scenario", SCENARIOS_DIR, req.scenario_id),
                                  ("behavior", BEHAVIOR_DIR, req.behavior_id)):
        source = base / f"{identifier}.yaml"
        if source.resolve().parent != base.resolve():
            raise ValueError(f"Invalid {key} pack identifier")
        inputs[f"{key}.yaml"] = source.read_bytes()
    if not case and source_region.resolve().parent != REGIONS_DIR.resolve():
        raise ValueError("Invalid region identifier")
    for entry in source_region.iterdir():
        if entry.is_file() and entry.suffix.lower() in (".yaml", ".csv") and not entry.is_symlink():
            inputs[f"region/{entry.name}"] = entry.read_bytes()
    if "region/areas.csv" not in inputs:
        raise ValueError("Selected region lacks an area register")

    area_rows = list(csv.DictReader(io.StringIO(inputs["region/areas.csv"].decode("utf-8-sig"))))
    represented_population = sum(int(row["population"]) for row in area_rows)
    blockers = []
    if req.case_id == "case_london_wave1":
        with (REGIONS_DIR / "reference_london" / "areas.csv").open(encoding="utf-8-sig", newline="") as stream:
            reference = {row["area_id"]: int(row["population"]) for row in csv.DictReader(stream)}
        compiled = {row["area_id"]: int(row["population"]) for row in area_rows}
        if compiled != reference:
            blockers.append("London Wave 1 case areas differ from the historical reference register. Use Sandbox Mini-City for the demo.")
    if req.case_id and req.n_replicates != 1 and not req.use_mock:
        blockers.append("Case File review verifies one live trajectory. Select one replicate for the reviewed workflow.")
    population = {"represented": represented_population, "areas": len(area_rows)}
    scenario = yaml.safe_load(inputs["scenario.yaml"])
    areas = {row["area_id"] for row in area_rows}
    seeding = scenario.get("seeding") or {}
    specified = set(seeding.get("area_seeds") or {})
    if seeding.get("area_id") not in (None, "", "ALL") and not seeding.get("seed_all_areas"):
        specified.add(seeding["area_id"])
    if specified - areas:
        raise ValueError(f"Unknown seeding areas in selected region: {sorted(specified - areas)}")
    overrides = case["scenario_overrides"] if case else {}
    mode = req.behavior_mode or overrides.get("behavior_mode") or scenario.get("behavior_mode") or "rule"
    mode_source = ("request" if req.behavior_mode else "case_file" if overrides.get("behavior_mode")
                   else "scenario" if scenario.get("behavior_mode") else "default")
    scale = req.scale_agents if "scale_agents" in req.model_fields_set else overrides.get("scale_agents") or req.scale_agents
    horizon = req.horizon_days or overrides.get("horizon_days") or scenario["horizon_days"]
    disease = yaml.safe_load(inputs["disease.yaml"])
    disease_overrides = case["disease_overrides"] if case else {}
    if disease_overrides.get("r0") is not None:
        disease["transmission"]["r0"] = disease_overrides["r0"]
    for transition in disease.get("transitions", []):
        state = transition.get("from_state")
        duration = transition.get("duration")
        field = {"E": "incubation_mean_days", "I_symp": "infectious_mean_days", "I_asymp": "infectious_mean_days"}.get(state)
        if duration is not None and disease_overrides.get(field) is not None:
            duration["mean_days"] = disease_overrides[field]
    seed = req.random_seed if "random_seed" in req.model_fields_set else overrides.get("random_seed")
    scenario.update(horizon_days=horizon, random_seed=req.random_seed if seed is None else seed, behavior_mode=mode)
    if overrides.get("interventions"):
        timeline = []
        for idx, raw in enumerate(overrides["interventions"]):
            measure = raw.get("measure_type") or raw.get("type") or raw.get("action")
            if not measure:
                raise ValueError(f"Missing measure type for intervention {idx + 1}")
            start = int(raw.get("start_day", raw.get("day", 0)))
            area = raw.get("area_id") or raw.get("area") or "ALL"
            timeline.append({**raw, "name": raw.get("name") or f"case_iv_{idx}", "measure_type": measure,
                             "area_id": "ALL" if area.lower() == "all" else area, "start_day": start,
                             "end_day": raw.get("end_day", max(start, horizon)), "stringency": raw.get("stringency", 0.5)})
        scenario["interventions"] = timeline
    effective = {"disease": DiseasePack.model_validate(disease).model_dump(mode="json"),
                 "scenario": ScenarioPack.model_validate(scenario).model_dump(mode="json"),
                 "behavior": BehaviorPack.model_validate(yaml.safe_load(inputs["behavior.yaml"])).model_dump(mode="json")}
    record = {
        "schema_version": 3, "effective": effective, "seeding": seeding,
        "launch_blockers": blockers, "population": {**population, "simulated": scale, "sampling_ratio": represented_population / scale}, "request": req.model_dump(exclude={"execution_sha256"}),
        "explicit_fields": sorted(req.model_fields_set - {"execution_sha256"}),
        "behavior_mode": mode, "behavior_mode_source": mode_source, "scale_agents": scale, "horizon_days": horizon,
        "case": {key: value for key, value in case.items() if key != "compiled_region_dir"} if case else None,
        "files": {name: hashlib.sha256(data).hexdigest() for name, data in inputs.items()},
    }
    payload = json.dumps(record, sort_keys=True, allow_nan=False).encode()
    digest = hashlib.sha256(payload).hexdigest()
    if req.execution_sha256 and req.execution_sha256 != digest:
        raise ValueError("Inputs changed since review. Review the new snapshot before launch.")
    directory = root / digest
    if not directory.exists():
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            staged = Path(tmp) / "snapshot"
            (staged / "region").mkdir(parents=True)
            for name, data in inputs.items():
                (staged / name).write_bytes(data)
            (staged / "inputs.json").write_bytes(payload)
            try:
                staged.rename(directory)
            except OSError:
                if not directory.is_dir():
                    raise
    req.execution_sha256 = digest
    return read_inputs(digest)


def read_input_manifest(digest: str) -> tuple[Path, dict]:
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Invalid execution digest")
    directory = RUNS_DIR / "_inputs" / digest
    payload = (directory / "inputs.json").read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError("Execution manifest integrity failure")
    return directory, json.loads(payload)


def read_inputs(digest: str) -> tuple[Path, dict]:
    directory, record = read_input_manifest(digest)
    files = {p.relative_to(directory).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in directory.rglob("*") if p.is_file() and p != directory / "inputs.json"}
    if files != record["files"]:
        raise ValueError("Execution inputs failed integrity verification")
    return directory, record
