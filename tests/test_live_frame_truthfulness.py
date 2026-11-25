"""Reproduction test R-3: Fake telemetry in LiveRun._build_frame (Phase R5-A)."""

from pathlib import Path
import numpy as np
import pandas as pd
import yaml

from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population
from episwarm.service.live import LiveRun


def test_r3_live_frame_truthfulness(tmp_path: Path):
    """Frame capacities, work_area, active_infections, compliance, and sampled states must match real pack & engine."""
    region_dir = Path("regions/metro_dense")
    cap_df = pd.read_csv(region_dir / "capacity.csv")
    expected_general = int(cap_df[cap_df["category"] == "general"]["nominal"].sum())
    expected_icu = int(cap_df[cap_df["category"] == "icu"]["nominal"].sum())
    assert expected_general != 18400
    assert expected_icu != 1120

    with open("diseases/respiratory_generic.yaml", "r", encoding="utf-8") as f:
        d_pack = DiseasePack(**yaml.safe_load(f))
    with open("scenarios/targeted_containment.yaml", "r", encoding="utf-8") as f:
        s_pack = ScenarioPack(**yaml.safe_load(f))
    s_pack.horizon_days = 10
    s_pack.random_seed = 42

    pop = build_synthetic_population(region_dir=region_dir, scale_agents=1000, random_seed=42)
    live_run = LiveRun(
        job_id="test_r3_truth",
        pop=pop,
        disease_pack=d_pack,
        scenario_pack=s_pack,
        behavior_mode="rule",
        storage_dir=tmp_path,
        region_dir=str(region_dir),
    )

    frames = live_run.step(5)
    assert len(frames) >= 1
    frame = frames[-1]

    # 1. Capacity must equal pack values, never hardcoded 18400 / 1120
    hosp_entries = list(frame.hospital_status.values())
    total_acute_cap = sum(h.get("acute_capacity", 0) or 0 for h in hosp_entries)
    total_icu_cap = sum(h.get("icu_capacity", 0) or 0 for h in hosp_entries)
    assert total_acute_cap == expected_general, (
        f"Expected acute_capacity={expected_general}, got {total_acute_cap}"
    )
    assert total_icu_cap == expected_icu, (
        f"Expected icu_capacity={expected_icu}, got {total_icu_cap}"
    )

    # 2. Sampled agent work_area must match real workplace area from pop, not hardcoded "A01"
    work_areas = {ag["work_area"] for ag in frame.sampled_agents}
    assert len(work_areas) > 1, f"All sampled agents had hardcoded work_area={work_areas}"

    # 3. active_infections must not be fabricated as new_infections_today * 4
    # (check at least one area where new_infections_today * 4 != actual infectious count)
    area_mismatches = [
        aid for aid, m in frame.area_metrics.items()
        if m["active_infections"] == m["new_infections_today"] * 4 and m["new_infections_today"] > 0
    ]
    # Check global infectious sum vs sum of area active_infections
    sg = live_run.session.state_graph
    infectious_states = [s_name for idx, s_name in enumerate(sg.state_names) if sg.is_infectious[idx]]
    real_global_infectious = sum(frame.global_counts.get(s_name, 0) for s_name in infectious_states)
    area_sum_infectious = sum(m["active_infections"] for m in frame.area_metrics.values())
    assert area_sum_infectious == real_global_infectious, (
        f"Area active_infections sum ({area_sum_infectious}) != real global infectious ({real_global_infectious})"
    )

    # 4. Commuter flows must not use hardcoded A01/A02/A03 when region has different area IDs
    region_area_ids = set(pop.area_id_to_int.keys())
    for flow in frame.commuter_flows:
        assert flow["from"] in region_area_ids and flow["to"] in region_area_ids, (
            f"Fabricated commuter flow {flow} outside region areas {sorted(region_area_ids)}"
        )

    # 5. Sampled agent states on day 0 vs day 4 must reflect day-specific snapshot, not stale checkpoint
    frame_day0 = frames[0]
    states_day0 = [a["state"] for a in frame_day0.sampled_agents]
    states_day4 = [a["state"] for a in frame.sampled_agents]
    assert states_day0 != states_day4 or frame_day0.global_counts == frame.global_counts, (
        "Sampled agent states identical across different days (reading stale checkpoint)"
    )
