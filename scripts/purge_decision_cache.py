"""Purge poisoned/fallback decision cache entries from disk and SQLite (Phase R5-C / C4)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

src_dir = Path(__file__).resolve().parent.parent / "src"
if str(src_dir) not in sys.path:
    sys.path.insert(0, str(src_dir))

from episwarm.behavior.cache import DecisionCache
from episwarm.service.config import PROJECT_ROOT, RUNS_DIR


def purge_all(
    disk_cache_dir: Path | None = None,
    sqlite_path: Path | None = None,
) -> dict:
    """Remove poisoned fallback entries from disk JSON cache and SQLite DecisionCache."""
    d_dir = disk_cache_dir or (RUNS_DIR / "decision_cache")
    s_path = sqlite_path or (PROJECT_ROOT / ".cache" / "behavior_decisions.sqlite")

    disk_removed = 0
    if d_dir.exists():
        for jf in d_dir.glob("*.json"):
            try:
                data = json.loads(jf.read_text(encoding="utf-8"))
                poisoned = isinstance(data, dict) and any(
                    isinstance(v, dict)
                    and (
                        v.get("fallback") is True
                        or str(v.get("provenance", "")).startswith("deterministic")
                        or v.get("source") == "degraded"
                    )
                    for v in data.values()
                )
                if poisoned:
                    jf.unlink()
                    disk_removed += 1
            except Exception:
                pass

    sqlite_removed = 0
    if s_path.exists():
        cache = DecisionCache(db_path=s_path)
        sqlite_removed = cache.purge_poisoned()

    return {
        "disk_removed": disk_removed,
        "sqlite_removed": sqlite_removed,
        "total_removed": disk_removed + sqlite_removed,
    }


def main() -> int:
    stats = purge_all()
    print(
        f"Purged {stats['total_removed']} poisoned decision cache entries "
        f"(disk JSON: {stats['disk_removed']}, SQLite: {stats['sqlite_removed']})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
