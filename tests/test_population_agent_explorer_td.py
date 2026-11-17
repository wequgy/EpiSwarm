"""Stage T-D Contract Tests: Population and Agent Explorer (fix T7)."""

import csv
import io
import json
import shutil
import time
from pathlib import Path
import numpy as np
import pytest
from starlette.testclient import TestClient
import yaml

from episwarm.api.main import app
from episwarm.behavior.memory import AgentMemoryStore
from episwarm.engine.sim import run_simulation
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population


@pytest.fixture
def client():
    return TestClient(app)


def test_t_d_agent_list_pagination_and_sorting(client):
    """Verify /api/v2/runs/{job_id}/agents pagination and sorting."""
    res = client.get("/api/v2/runs/test_td_demo/agents?page=1&page_size=25&sort_by=age&sort_dir=desc")
    assert res.status_code == 200, res.text
    data = res.json()

    assert data["job_id"] == "test_td_demo"
    assert data["total_population"] == 500
    assert data["filtered_count"] == 500
    assert data["page"] == 1
    assert data["page_size"] == 25
    assert len(data["agents"]) == 25

    # Verify descending sort by age
    ages = [a["age"] for a in data["agents"]]
    for i in range(len(ages) - 1):
        assert ages[i] >= ages[i + 1]


def test_t_d_agent_list_filtering(client):
    """Verify multi-dimensional filtering across area, age, role, and traits."""
    # 1. Filter by age bounds
    res_age = client.get("/api/v2/runs/test_td_demo/agents?age_min=25&age_max=45&page_size=100")
    assert res_age.status_code == 200
    data_age = res_age.json()
    for a in data_age["agents"]:
        assert 25 <= a["age"] <= 45

    # 2. Filter by household role
    res_role = client.get("/api/v2/runs/test_td_demo/agents?role=Primary+Earner&page_size=50")
    assert res_role.status_code == 200
    data_role = res_role.json()
    assert len(data_role["agents"]) > 0
    for a in data_role["agents"]:
        assert a["role"] == "Primary Earner"

    # 3. Filter by trust
    res_trust = client.get("/api/v2/runs/test_td_demo/agents?trust_min=0.55&page_size=50")
    assert res_trust.status_code == 200
    data_trust = res_trust.json()
    for a in data_trust["agents"]:
        assert a["trust"] >= 0.55


def test_t_d_agent_dossier_integrity(client):
    """Verify /api/v2/runs/{job_id}/agents/{agent_id} matches engine structure and profile."""
    res = client.get("/api/v2/runs/test_td_demo/agents/0")
    assert res.status_code == 200, res.text
    dossier = res.json()

    assert dossier["agent_id"] == 0
    assert dossier["job_id"] == "test_td_demo"

    # Demographics
    dem = dossier["demographics"]
    assert dem["agent_id"] == 0
    assert "age" in dem
    assert dem["sex"] in ("Female", "Male")
    assert "area_id" in dem

    # Household & Co-residents
    hh = dossier["household"]
    assert "household_id" in hh
    assert hh["size"] >= 1
    assert len(hh["members"]) == hh["size"]
    # Co-residents must contain agent 0
    member_ids = [m["agent_id"] for m in hh["members"]]
    assert 0 in member_ids

    # Routine and traits
    assert "routine_template" in dossier["routine"]
    assert "compliance" in dossier["traits"]
    assert "trust" in dossier["traits"]
    assert "risk_tolerance" in dossier["traits"]
    assert "narrative_bio" in dossier
    assert len(dossier["narrative_bio"]) > 20


def test_t_d_population_summary(client):
    """Verify /api/v2/runs/{job_id}/population/summary aggregates."""
    res = client.get("/api/v2/runs/test_td_demo/population/summary")
    assert res.status_code == 200, res.text
    summary = res.json()

    assert summary["total_agents"] == 500
    assert 0 < summary["female_percentage"] < 100
    assert len(summary["age_pyramid"]) == 6

    # Verify pyramid bracket counts sum to total agents
    total_pyramid = sum(b["male_count"] + b["female_count"] for b in summary["age_pyramid"])
    assert total_pyramid == 500

    # Verify household size breakdown
    assert "1" in summary["household_sizes"]
    assert "5+" in summary["household_sizes"]
    assert sum(summary["household_sizes"].values()) == summary["unique_households"]


def test_t_d_csv_export(client):
    """Verify /api/v2/runs/{job_id}/agents/export streams valid RFC 4180 CSV."""
    res = client.get("/api/v2/runs/test_td_demo/agents/export?age_min=20&age_max=35")
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]

    csv_reader = csv.DictReader(io.StringIO(res.text))
    rows = list(csv_reader)
    assert len(rows) > 0

    for r in rows:
        age_val = int(r["age"])
        assert 20 <= age_val <= 35
        assert r["sex"] in ("Female", "Male")
        assert "compliance" in r
        assert "trust" in r


def test_t_d_dossier_with_real_decision_and_memory_logs(tmp_path, client):
    """Verify agent dossier incorporates episodic memory events and disk-backed JSONL decision logs."""
    pop = build_synthetic_population(
        region_dir=Path("regions/example_synthetic"),
        scale_agents=200,
        random_seed=42,
    )
    with open("diseases/respiratory_generic.yaml", "r", encoding="utf-8") as f:
        d_pack = DiseasePack(**yaml.safe_load(f))
    with open("scenarios/targeted_containment.yaml", "r", encoding="utf-8") as f:
        s_pack = ScenarioPack(**yaml.safe_load(f))
    s_pack.horizon_days = 4

    job_id = f"test_td_run_{int(time.time())}"
    job_dir = Path("runs") / job_id

    # Run simulation writing real decision records to disk
    results = run_simulation(
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_mode="student",
        allow_degrade=True,
        storage_dir=job_dir,
        job_id=job_id,
    )

    # Save checkpoint to disk
    job_dir.mkdir(parents=True, exist_ok=True)
    import pickle
    with open(job_dir / "checkpoint.pkl", "wb") as f:
        pickle.dump(results.checkpoint, f)
    with open(job_dir / "latest_checkpoint.pkl", "wb") as f:
        pickle.dump(results.checkpoint, f)

    # Pick an agent that has a decision record on disk
    dec_files = list((job_dir / "decisions").glob("day_*.jsonl"))
    assert len(dec_files) > 0, "Decision files should have been written to disk"

    target_ag_id = 0
    with open(dec_files[0], "r", encoding="utf-8") as f:
        first_line = json.loads(f.readline())
        target_ag_id = first_line["agent_id"]

    # Query agent dossier via API
    res = client.get(f"/api/v2/runs/{job_id}/agents/{target_ag_id}")
    assert res.status_code == 200, res.text
    dossier = res.json()

    assert dossier["agent_id"] == target_ag_id
    assert len(dossier["decision_log"]) > 0
    first_dec = dossier["decision_log"][0]
    assert "day" in first_dec
    assert "question" in first_dec
    assert "sampled_action" in first_dec
    assert "backend" in first_dec

    # Clean up test run directory
    if job_dir.exists():
        shutil.rmtree(job_dir)
