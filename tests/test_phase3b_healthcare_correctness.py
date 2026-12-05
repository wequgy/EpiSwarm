"""Phase 3b Healthcare & Capacity Correctness Tests."""

from pathlib import Path
import numpy as np
import pandas as pd

from episwarm.engine.resources import RegionalResourceSystem
from episwarm.population.build import build_synthetic_population


def test_phase3b_missing_capacity_never_silently_unserved():
    """Regions without resources.csv/capacity.csv (e.g. reference_london) must be unconstrained (service_level=1.0), not clinical_bed mismatch."""
    r_dir = Path("regions/reference_london")
    pop = build_synthetic_population(r_dir, scale_agents=1000, random_seed=42)
    res_df = RegionalResourceSystem.compile_capacity_to_resources_df(r_dir)
    assert res_df is None
    areas_df = pd.read_csv(r_dir / "areas.csv")
    rrs = RegionalResourceSystem(res_df, areas_df, pop.area_id_to_int, sampling_ratio=pop.sampling_ratio)
    assert not rrs.has_capacity
    assert rrs.all_resource_ids == []

    svc, adv, unmet = rrs.route_and_allocate(
        patient_areas=np.array([0], dtype=np.int32),
        resource_needs=[{"res_bed": 1.0}],
        self_care=np.array([0.5], dtype=np.float32),
        support=np.array([0.5], dtype=np.float32),
        alt_care=np.array([0.5], dtype=np.float32),
        unserved_days=np.array([0], dtype=np.int16),
        severity_levels=np.array([1.0], dtype=np.float32),
        p_served_adverse=np.array([0.08], dtype=np.float32),
    )
    assert float(svc[0]) == 1.0
    assert abs(float(adv[0]) - 0.08) < 1e-6


def test_phase3b_capacity_scaled_by_sampling_ratio():
    """Pool capacity must scale by 1 / sampling_ratio so overflow is invariant to agent count."""
    r_dir = Path("regions/example_synthetic")
    areas_df = pd.read_csv(r_dir / "areas.csv")
    res_df = RegionalResourceSystem.compile_capacity_to_resources_df(r_dir)
    assert res_df is not None

    pop5k = build_synthetic_population(r_dir, scale_agents=5000, random_seed=42)
    pop20k = build_synthetic_population(r_dir, scale_agents=20000, random_seed=42)
    rrs5k = RegionalResourceSystem(res_df, areas_df, pop5k.area_id_to_int, sampling_ratio=pop5k.sampling_ratio)
    rrs20k = RegionalResourceSystem(res_df, areas_df, pop20k.area_id_to_int, sampling_ratio=pop20k.sampling_ratio)

    beds_5k = sum(p.nominal for ap in rrs5k.pools.values() for k, p in ap.items() if k == "res_bed")
    beds_20k = sum(p.nominal for ap in rrs20k.pools.values() for k, p in ap.items() if k == "res_bed")
    # 20k has 4x as many agents as 5k, so scaled agent-bed pool must be 4x larger
    assert abs((beds_20k / max(1e-6, beds_5k)) - 4.0) < 0.01
