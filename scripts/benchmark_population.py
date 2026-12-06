"""Measure source population materialization without creating runs or contacting a provider."""

import argparse
import json
import platform
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil

from episwarm.population.build import build_synthetic_population


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--region", type=Path, required=True)
    parser.add_argument("--sizes", type=int, nargs="+", default=[50_000, 100_000, 250_000, 500_000, 1_000_000])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if any(size <= 0 for size in args.sizes):
        parser.error("sample sizes must be positive")
    register = pd.read_csv(args.region / "areas.csv", dtype={"area_id": str})
    residents = register["population"].sum()
    process = psutil.Process()
    print(json.dumps({"os": platform.platform(), "logical_cpus": psutil.cpu_count(),
                      "ram_gib": psutil.virtual_memory().total / 2**30, "seed": args.seed}), flush=True)
    for size in args.sizes:
        wall_start, cpu_start = time.perf_counter(), time.process_time()
        pop = build_synthetic_population(args.region, scale_agents=size, random_seed=args.seed)
        wall_seconds, cpu_seconds = time.perf_counter() - wall_start, time.process_time() - cpu_start
        counts = np.bincount(pop.area_id, minlength=len(register))
        memory = process.memory_info()
        source_shares = register["population"].to_numpy() / residents
        print(json.dumps({
            "agents": size, "source_residents": int(residents), "sampled_areas": int(np.count_nonzero(counts)),
            "max_area_share_error": float(np.max(np.abs(counts / size - source_shares))),
            "cpu_seconds": cpu_seconds, "wall_seconds": wall_seconds,
            "agent_arrays_mib": sum(array.nbytes for array in vars(pop).values() if isinstance(array, np.ndarray)) / 2**20,
            "rss_mib": memory.rss / 2**20,
            "process_peak_mib": memory.peak_wset / 2**20 if hasattr(memory, "peak_wset") else None,
        }), flush=True)
        del pop


if __name__ == "__main__":
    main()
