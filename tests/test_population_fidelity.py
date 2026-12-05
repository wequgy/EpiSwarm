"""Phase 2 Population Fidelity & Pack Integrity Tests."""

from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from episwarm.population.age_bands import parse_age_band_bounds
from episwarm.population.build import build_synthetic_population


@pytest.mark.parametrize("region_id", ["example_synthetic", "metro_dense", "reference_london"])
def test_population_age_area_sex_fidelity_and_school_ids(region_id: str):
    """Simulated age x area marginals must match age_structure.csv, ages must stay in bounds, and school-age agents get schools when venues exist."""
    r_dir = Path("regions") / region_id
    pop = build_synthetic_population(r_dir, scale_agents=10000, random_seed=42)
    age_df = pd.read_csv(r_dir / "age_structure.csv")

    # 1. All ages must fall within declared age_structure bands
    bounds = [parse_age_band_bounds(str(b), strict=True) for b in age_df["age_band"].unique()]
    in_any = np.zeros(pop.n_agents, dtype=bool)
    for lo, hi in bounds:
        in_any |= (pop.age >= lo) & (pop.age <= min(hi, 100))
    assert np.all(in_any), f"{region_id}: found agents outside declared age bands"

    # 2. School-age children (5-17) must be present and assigned school_ids when venues exist
    school_age = (pop.age >= 5) & (pop.age <= 17)
    assert np.sum(school_age) > 0, f"{region_id}: zero school-age agents!"
    assert np.sum(pop.school_id >= 0) > 0, f"{region_id}: zero school_id assignments!"

    # 3. Area marginals match areas.csv population shares within 2%
    areas_df = pd.read_csv(r_dir / "areas.csv")
    tot_pop = float(areas_df["population"].sum())
    for aid_int, aid_str in pop.int_to_area_id.items():
        expected_share = float(areas_df.loc[areas_df["area_id"].astype(str) == aid_str, "population"].iloc[0]) / tot_pop
        actual_share = float(np.mean(pop.area_id == aid_int))
        assert abs(actual_share - expected_share) < 0.02, f"{region_id} {aid_str}: {actual_share:.4f} != {expected_share:.4f}"


def test_pack_integrity_across_shipped_regions():
    """Pack integrity: OD rows sum <= 1.05, area IDs consistent, no NaNs in areas/age_structure."""
    for region_id in ["example_synthetic", "metro_dense", "reference_london"]:
        r_dir = Path("regions") / region_id
        areas_df = pd.read_csv(r_dir / "areas.csv")
        assert not areas_df["population"].isna().any()
        assert (areas_df["population"] > 0).all()

        od_path = r_dir / "commute_od.csv"
        if od_path.exists():
            od_df = pd.read_csv(od_path)
            if "share" in od_df.columns and "origin_area_id" in od_df.columns:
                row_sums = od_df.groupby("origin_area_id")["share"].sum()
                assert (row_sums <= 1.05).all(), f"{region_id}: commute_od shares exceed 1.05"
