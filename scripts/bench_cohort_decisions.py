"""R6-D Cohort Decision Benchmark (1k / 10k / 50k triggered agents).

Measures wall-clock time of grouped multinomial cohort decision sampling
and writes docs/performance/COHORT_BENCHMARK.md.
"""

from pathlib import Path
import time
import yaml

from episwarm.behavior.policy_rules import RulePolicy
from episwarm.engine.session import SimulationSession
from episwarm.packs.behavior import BehaviorPack
from episwarm.packs.disease import DiseasePack
from episwarm.packs.scenario import ScenarioPack
from episwarm.population.build import build_synthetic_population


def main() -> None:
    d_pack = DiseasePack(**yaml.safe_load(Path("diseases/respiratory_generic.yaml").read_text(encoding="utf-8")))
    s_pack = ScenarioPack(**yaml.safe_load(Path("scenarios/baseline.yaml").read_text(encoding="utf-8")))
    s_pack.horizon_days = 3
    s_pack.random_seed = 42
    b_pack = BehaviorPack(**yaml.safe_load(Path("behavior/default.yaml").read_text(encoding="utf-8")))

    rows = []
    for n_agents in (1000, 10000, 50000):
        pop = build_synthetic_population(Path("regions/example_synthetic"), scale_agents=n_agents, random_seed=42)
        sess = SimulationSession(
            pop=pop,
            disease_pack=d_pack,
            scenario_pack=s_pack,
            behavior_pack=b_pack,
            behavior_mode="decision_model",
            policy=RulePolicy(),
            deep_agent_count=0,
        )
        t0 = time.perf_counter()
        sess.advance(3)
        dt = time.perf_counter() - t0
        rows.append((n_agents, dt, sess.decision_backend_time_sec, sess.decision_source_counts.get("llm_cohort", 0)))

    out_dir = Path("docs/performance")
    out_dir.mkdir(parents=True, exist_ok=True)
    lines = [
        "# EpiSwarm R6-D Cohort Decision Benchmark",
        "",
        "Grouped multinomial cohort sampling (`deep_agent_count=0`, 3 days, `example_synthetic`, `RulePolicy` stub):",
        "",
        "| Triggered Scale (Agents) | 3-Day Wall Time (s) | Decision Backend Time (s) | Cohort Decisions |",
        "|---:|---:|---:|---:|",
    ]
    for n_agents, dt, dec_t, cnt in rows:
        lines.append(f"| {n_agents:,} | {dt:.3f}s | {dec_t:.3f}s | {cnt:,} |")
    (out_dir / "COHORT_BENCHMARK.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
