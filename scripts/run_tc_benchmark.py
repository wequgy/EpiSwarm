"""Stage T-C Benchmark: 5,000 agents over 30 days comparing L2 (Student) vs L3 (Decision Model)."""

import json
import os
import shutil
import time
from pathlib import Path
import numpy as np
import yaml

from episwarm.population.build import build_synthetic_population
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.engine.sim import run_simulation


def main():
    print("=== EpiSwarm Stage T-C Benchmark: 5,000 Agents x 30 Days ===", flush=True)
    seed = 42
    n_agents = 5000
    horizon = 30

    region_path = Path("regions/example_synthetic")
    with open("diseases/respiratory_generic.yaml", "r", encoding="utf-8") as f:
        disease_pack = DiseasePack(**yaml.safe_load(f))
    with open("scenarios/targeted_containment.yaml", "r", encoding="utf-8") as f:
        scenario_pack = ScenarioPack(**yaml.safe_load(f))
    scenario_pack.random_seed = seed
    scenario_pack.horizon_days = horizon
    scenario_pack.scale_agents = n_agents

    # Clean previous benchmark runs
    runs_dir = Path("runs/benchmark_tc")
    if runs_dir.exists():
        shutil.rmtree(runs_dir)
    runs_dir.mkdir(parents=True, exist_ok=True)

    # 1. Build Population
    print(f"Building synthetic population ({n_agents} agents, seed={seed})...", flush=True)
    t_pop0 = time.perf_counter()
    pop = build_synthetic_population(region_dir=region_path, scale_agents=n_agents, random_seed=seed)
    print(f"Population built in {time.perf_counter() - t_pop0:.2f}s", flush=True)

    # 2. Execute L2: Fitted CoMix Student
    l2_dir = runs_dir / "l2_student"
    print("\n--- Running L2: Fitted CoMix Student ---", flush=True)
    t0_l2 = time.perf_counter()
    res_l2 = run_simulation(
        pop=pop,
        disease_pack=disease_pack,
        scenario_pack=scenario_pack,
        behavior_mode="student",
        allow_degrade=True,
        storage_dir=l2_dir,
        job_id="job_tc_l2",
    )
    wall_l2 = time.perf_counter() - t0_l2
    agent_days_l2 = (n_agents * horizon) / wall_l2
    l2_dec_counts = res_l2.manifest.get("decision_counts", {})
    l2_total_dec = sum(l2_dec_counts.values())
    l2_dec_per_sec = l2_total_dec / wall_l2

    print(f"L2 Wall time: {wall_l2:.3f} s", flush=True)
    print(f"L2 Throughput: {agent_days_l2:.1f} agent-days/s", flush=True)
    print(f"L2 Decision Throughput: {l2_dec_per_sec:.1f} decisions/s", flush=True)
    print(f"L2 Decision Counts: {l2_dec_counts}", flush=True)
    print(f"L2 Attack Rate: {res_l2.attack_rate*100:.2f}% | Total Infections: {res_l2.total_infections} | Deaths: {res_l2.total_deaths}", flush=True)

    # Check L2 decision logs
    l2_log_files = list((l2_dir / "decisions").glob("day_*.jsonl"))
    print(f"L2 Decision log files on disk: {len(l2_log_files)} files", flush=True)
    sample_l2_records = 0
    if l2_log_files:
        with open(l2_log_files[0], "r", encoding="utf-8") as f:
            sample_l2_records = len(f.readlines())
    print(f"L2 Day 0 decision records logged: {sample_l2_records}", flush=True)

    # 3. Execute L3: Gemini Decision 1 / Individual Decision Model
    # Rebuild clean pop state with same seed to ensure fair paired counterfactual
    pop_l3 = build_synthetic_population(region_dir=region_path, scale_agents=n_agents, random_seed=seed)
    l3_dir = runs_dir / "l3_decision_model"
    print("\n--- Running L3: Gemini Decision 1 Model (Individual Agents) ---", flush=True)
    t0_l3 = time.perf_counter()
    res_l3 = run_simulation(
        pop=pop_l3,
        disease_pack=disease_pack,
        scenario_pack=scenario_pack,
        behavior_mode="decision_model",
        allow_degrade=True,
        storage_dir=l3_dir,
        job_id="job_tc_l3",
    )
    wall_l3 = time.perf_counter() - t0_l3
    agent_days_l3 = (n_agents * horizon) / wall_l3
    l3_dec_counts = res_l3.manifest.get("decision_counts", {})
    l3_total_dec = sum(l3_dec_counts.values())
    l3_dec_per_sec = l3_total_dec / wall_l3

    print(f"L3 Wall time: {wall_l3:.3f} s", flush=True)
    print(f"L3 Throughput: {agent_days_l3:.1f} agent-days/s", flush=True)
    print(f"L3 Decision Throughput: {l3_dec_per_sec:.1f} decisions/s", flush=True)
    print(f"L3 Decision Counts: {l3_dec_counts}", flush=True)
    print(f"L3 Attack Rate: {res_l3.attack_rate*100:.2f}% | Total Infections: {res_l3.total_infections} | Deaths: {res_l3.total_deaths}", flush=True)

    # Check L3 decision logs
    l3_log_files = list((l3_dir / "decisions").glob("day_*.jsonl"))
    print(f"L3 Decision log files on disk: {len(l3_log_files)} files", flush=True)
    sample_l3_records = 0
    if l3_log_files:
        with open(l3_log_files[0], "r", encoding="utf-8") as f:
            sample_l3_records = len(f.readlines())
    print(f"L3 Day 0 decision records logged: {sample_l3_records}", flush=True)

    # 4. Comparison Summary
    print("\n=== Paired Comparison: L2 Student vs L3 Individual Decision Model ===", flush=True)
    print(f"Metric                        | L2 Student            | L3 Decision Model     | Delta (L3 - L2)", flush=True)
    print(f"------------------------------+-----------------------+-----------------------+-----------------", flush=True)
    print(f"Attack Rate (%)               | {res_l2.attack_rate*100:19.2f}% | {res_l3.attack_rate*100:19.2f}% | {(res_l3.attack_rate - res_l2.attack_rate)*100:+.2f}%", flush=True)
    print(f"Total Infections              | {res_l2.total_infections:21,d} | {res_l3.total_infections:21,d} | {res_l3.total_infections - res_l2.total_infections:+d}", flush=True)
    print(f"Total Deaths                  | {res_l2.total_deaths:21,d} | {res_l3.total_deaths:21,d} | {res_l3.total_deaths - res_l2.total_deaths:+d}", flush=True)
    print(f"Peak Hospital Demand (beds)   | {int(np.max(res_l2.daily_hospital_demand)):21,d} | {int(np.max(res_l3.daily_hospital_demand)):21,d} | {int(np.max(res_l3.daily_hospital_demand) - np.max(res_l2.daily_hospital_demand)):+d}", flush=True)
    print(f"Peak ICU Demand (beds)        | {int(np.max(res_l2.daily_icu_demand)):21,d} | {int(np.max(res_l3.daily_icu_demand)):21,d} | {int(np.max(res_l3.daily_icu_demand) - np.max(res_l2.daily_icu_demand)):+d}", flush=True)
    print(f"Wall Time (s)                 | {wall_l2:21.3f} | {wall_l3:21.3f} | {wall_l3 - wall_l2:+.3f} s", flush=True)
    print(f"Throughput (agent-days/s)     | {agent_days_l2:21.1f} | {agent_days_l3:21.1f} | {agent_days_l3 - agent_days_l2:+.1f}", flush=True)
    print(f"Decision Throughput (dec/s)   | {l2_dec_per_sec:21.1f} | {l3_dec_per_sec:21.1f} | {l3_dec_per_sec - l2_dec_per_sec:+.1f}", flush=True)
    print(f"=====================================================================", flush=True)


if __name__ == "__main__":
    main()
