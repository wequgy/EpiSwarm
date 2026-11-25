"""Local LLM self-test script (Phase R5-C / C7).

Runs the exact production preflight checks against the user's `.env`
and prints a summary table without ever printing API keys.
"""

from __future__ import annotations

import sys
from pathlib import Path

src_dir = Path(__file__).resolve().parent.parent / "src"
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

from episwarm.ai.config import LLMConfig
from episwarm.service.llm_preflight import run_preflight


def main() -> int:
    cfg = LLMConfig.from_env()
    print("=== EpiSwarm LLM Preflight Self-Test ===")
    print(f"Redacted Config: {cfg.redacted()}\n")

    modes = ["decision_model", "student"]
    rows = []
    for m in modes:
        res = run_preflight(mode=m, refresh=True)
        rows.append(res)

    header = f"{'Mode':<16} | {'Backend':<16} | {'Model':<20} | {'OK':<5} | {'Latency(ms)':<11} | {'Error Code':<18} | Message"
    print(header)
    print("-" * len(header))
    for r in rows:
        print(
            f"{r.get('mode', ''):<16} | "
            f"{r.get('backend', ''):<16} | "
            f"{str(r.get('model', '')):<20} | "
            f"{str(r.get('ok', False)):<5} | "
            f"{str(r.get('latency_ms', 0.0)):<11} | "
            f"{str(r.get('error_code') or '-'):<18} | "
            f"{r.get('message', '')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
