from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from episwarm.engine.sim import SimulationResults
from episwarm.evidence.gate import verify_real_dataset
from episwarm.packs.disease import DiseasePack
from episwarm.service.simulation import SimulationService

LONDON_DIR = Path("regions/reference_london")


def test_london_geography_33_boroughs_distinct_coords_and_area():
    df = pd.read_csv(LONDON_DIR / "areas.csv")
    assert len(df) == 33
    assert df["area_id"].nunique() == 33
    assert int(df["population"].sum()) == 9002488
    assert df["area_km2"].notna().all()
    assert (df["area_km2"] > 0).all()
    assert 1560.0 <= float(df["area_km2"].sum()) <= 1590.0
    # Ensure placeholder 51.5074,-0.1278 is gone and coords are distinct
    coords = set(zip(df["lat"].round(5), df["lon"].round(5)))
    assert len(coords) == 33


def test_london_capacity_explicitly_missing_and_unavailable():
    assert not (LONDON_DIR / "capacity.csv").exists()
    assert not (LONDON_DIR / "resources.csv").exists()
    reg = yaml.safe_load((LONDON_DIR / "region.yaml").read_text(encoding="utf-8"))
    assert reg["meta"]["dataset_provenance"]["healthcare_capacity"]["status"] == "MISSING"

    svc = SimulationService()
    res = SimulationResults(
        run_id="r_lon",
        scenario_name="baseline",
        disease_name="sars_cov_2_ancestral",
        horizon_days=3,
        n_agents=100,
        sampling_ratio=1.0,
        calibrated_beta=0.1,
        target_r0=2.8,
        empirical_r0=2.8,
        daily_state_counts=np.zeros((3, 2), dtype=np.int32),
        state_names=["S", "I"],
        daily_area_infections=np.zeros((3, 33), dtype=np.int32),
        daily_hospital_demand=np.array([5, 10, 15], dtype=np.int32),
        daily_icu_demand=np.array([1, 2, 3], dtype=np.int32),
        total_infections=15,
        total_deaths=0,
        attack_rate=0.15,
    )
    cap = svc._build_capacity(res, "job_lon", region_dir=LONDON_DIR)
    assert cap.capacity_status == "unavailable"
    assert cap.hospital_capacity_beds is None
    assert cap.icu_capacity_beds is None


def test_london_commuting_33x33_with_explicit_proxy_status():
    df = pd.read_csv(LONDON_DIR / "commute_od.csv")
    assert len(df) == 1089
    assert df["from_area"].nunique() == 33
    assert df["to_area"].nunique() == 33
    assert "E09000001" in set(df["from_area"])
    assert "E09000013" in set(df["from_area"])

    sums = df.groupby("from_area")["share"].sum()
    assert np.allclose(sums.values, 1.0, atol=1e-4)

    hf_self = df[(df["from_area"] == "E09000013") & (df["to_area"] == "E09000013")]
    assert (hf_self["status"] == "real").all()

    city_rows = df[df["from_area"] == "E09000001"]
    assert (city_rows["status"] == "derived").all()


def test_sars_cov_2_ancestral_disease_pack():
    raw = yaml.safe_load(Path("diseases/sars_cov_2_ancestral.yaml").read_text(encoding="utf-8"))
    pack = DiseasePack(**raw)
    assert pack.name == "sars_cov_2_ancestral"
    assert pack.provenance.status == "sourced"
    assert pack.transmission.r0 == 2.8
    assert pack.transmission.overdispersion_k == 0.16
    e_transitions = [t for t in pack.transitions if t.from_state == "E"]
    assert len(e_transitions) == 2
    assert all(t.duration.mean_days == 5.1 for t in e_transitions)


def test_london_reconstructed_files_pass_evidence_ledger_gate():
    verify_real_dataset(LONDON_DIR / "areas.csv")
    verify_real_dataset(LONDON_DIR / "commute_od.csv")
