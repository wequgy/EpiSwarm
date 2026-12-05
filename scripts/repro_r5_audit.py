"""Reproduce R5 audit evidence (baseline vs rule, rule ablation, isolation/masking shares)."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population
from episwarm.service.models import RunCreateRequest
from episwarm.service.runner import RunRunner


def _run_via_runner(scale_agents: int, horizon_days: int, seed: int, behavior_mode: str, scenario_id: str = "baseline"):
    req = RunCreateRequest(
        region_id="example_synthetic",
        disease_id="respiratory_generic",
        scenario_id=scenario_id,
        scale_agents=scale_agents,
        horizon_days=horizon_days,
        behavior_mode=behavior_mode,
        random_seed=seed,
    )
    job_id = f"repro_{behavior_mode}_{scale_agents}_s{seed}_{int(time.time()*1000)}"
    t0 = time.perf_counter()
    runner = RunRunner(job_id=job_id, req=req)
    runner.start(auto_play=True)
    while runner.state.value not in ("completed", "failed", "stopped", "backend_error"):
        time.sleep(0.05)
    dt = time.perf_counter() - t0
    if runner.state.value != "completed" or runner.live_run is None or runner.live_run.session is None:
        raise RuntimeError(f"Runner failed: {runner.state} {runner.error}")
    res = runner.live_run.session.build_results(is_paused=False)
    return res.attack_rate * 100.0, dt


def main() -> int:
    print("=== R5 Audit Reproduction Harness ===")

    # 1. 50,000 agents, 60 days, seed 42, baseline: none vs rule via RunRunner
    for mode in ("none", "rule"):
        ar_pct, dt = _run_via_runner(50000, 60, 42, mode, "baseline")
        print(f"50k 60d seed=42 mode={mode:<4} | attack_rate={ar_pct:.2f}% | wall_time={dt:.2f}s")

    # 2. 20,000 agents, seeds 1..3: rule full / masks ignored / isolation ignored / both ignored
    with open(REPO_ROOT / "diseases" / "respiratory_generic.yaml", "r", encoding="utf-8") as f:
        d_pack = DiseasePack(**yaml.safe_load(f))
    with open(REPO_ROOT / "scenarios" / "baseline.yaml", "r", encoding="utf-8") as f:
        s_base = ScenarioPack(**yaml.safe_load(f))
    s_base.horizon_days = 60

    from episwarm.engine.session import SimulationSession
    for arm_name, zero_mask, zero_iso in [
        ("rule_full", False, False),
        ("masks_ignored", True, False),
        ("isolation_ignored", False, True),
        ("both_ignored", True, True),
    ]:
        ars = []
        for seed in (1, 2, 3):
            s_pack = s_base.model_copy(deep=True)
            s_pack.random_seed = seed
            pop = build_synthetic_population(REPO_ROOT / "regions" / "example_synthetic", scale_agents=20000, random_seed=seed)
            sess = SimulationSession(pop=pop, disease_pack=d_pack, scenario_pack=s_pack, behavior_mode="rule")
            for d in range(60):
                sess._step_one_day(d)
                if zero_mask:
                    sess.agent_masking.fill(False)
                if zero_iso:
                    sess.agent_isolating.fill(False)
                sess.current_day = d
                sess.next_day = d + 1
            res = sess.build_results()
            ars.append(round(res.attack_rate * 100.0, 2))
        print(f"20k 60d arm={arm_name:<18} | seeds 1..3 attack% = {ars}")

    # 3. Rule shares: isolating when symptomatic & masking at zero enforcement
    pop = build_synthetic_population(REPO_ROOT / "regions" / "example_synthetic", scale_agents=50000, random_seed=42)
    iso_share = float(np.mean((pop.trust > 0.35) | (pop.risk_tolerance < 0.65))) * 100.0
    mask_zero_enf = float(np.mean(pop.risk_tolerance < 0.35)) * 100.0
    print(f"Rule share isolating when symptomatic: {iso_share:.1f}%")
    print(f"Rule share masking at zero enforcement: {mask_zero_enf:.1f}%")

    # 4. Phase 0 London age histogram & school assignments at 50k
    pop_lon = build_synthetic_population(REPO_ROOT / "regions" / "reference_london", scale_agents=50000, random_seed=42)
    ages = pop_lon.age
    n_5_19 = int(np.sum((ages >= 5) & (ages <= 19)))
    n_schools = int(np.sum(pop_lon.school_id >= 0))
    print(f"reference_london 50k | ages 0-4={int(np.sum(ages<=4))}, 5-19={n_5_19}, 20-64={int(np.sum((ages>=20)&(ages<=64)))}, 65+={int(np.sum(ages>=65))}, school_ids>=0={n_schools}")

    # 5. Phase 0 Resource pools & res_bed service level across regions
    import pandas as pd
    from episwarm.engine.resources import RegionalResourceSystem
    for reg_id in ("reference_london", "metro_dense", "example_synthetic"):
        r_dir = REPO_ROOT / "regions" / reg_id
        p_reg = build_synthetic_population(r_dir, scale_agents=5000, random_seed=42)
        res_path = r_dir / "resources.csv"
        res_df = pd.read_csv(res_path) if res_path.exists() else None
        areas_df = pd.read_csv(r_dir / "areas.csv")
        rrs = RegionalResourceSystem(res_df, areas_df, p_reg.area_id_to_int)
        pools = sorted({cat for area_pools in rrs.pools.values() for cat in area_pools.keys()})
        svc, adv, _ = rrs.route_and_allocate(
            patient_areas=np.array([0], dtype=np.int32),
            resource_needs=[{"res_bed": 1.0}],
            self_care=np.array([0.5], dtype=np.float32),
            support=np.array([0.5], dtype=np.float32),
            alt_care=np.array([0.5], dtype=np.float32),
            unserved_days=np.array([0], dtype=np.int16),
            severity_levels=np.array([1.0], dtype=np.float32),
            p_served_adverse=np.array([0.08], dtype=np.float32),
        )
        print(f"Resource check {reg_id:<18} | pools={pools} | res_bed service={float(svc[0]):.2f}, adv_prob={float(adv[0]):.3f}")

    # 6. Phase 0 Sampling ratio vs bed pool size at 5k vs 100k on example_synthetic
    for sc in (5000, 100000):
        p_sc = build_synthetic_population(REPO_ROOT / "regions" / "example_synthetic", scale_agents=sc, random_seed=42)
        sess_sc = SimulationSession(pop=p_sc, disease_pack=d_pack, scenario_pack=s_base, behavior_mode="none")
        res_sc = sess_sc.advance(60)
        bed_cap = sum(
            pool.capacity for area_pools in sess_sc.resource_system.pools.values()
            for k, pool in area_pools.items() if k == "res_bed"
        )
        print(f"example_synthetic scale={sc:<6} | sampling_ratio={res_sc.sampling_ratio:.2f} | peak_hosp_agents={int(np.max(res_sc.daily_hospital_demand))} | res_bed_pool={bed_cap}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
