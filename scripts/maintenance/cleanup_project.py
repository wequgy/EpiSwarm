"""Safe, idempotent EpiSwarm project cleanup utility (--dry-run / --apply).

Preserves all source code, .env, London/ONS datasets, evidence/, quarantine/,
logs/jobs.db, runs/decision_cache/, runs/decision_quota.sqlite, runs/_inputs/,
protected forensic runs (job_1045f0174eb1, job_acdf03722598), and any case
referenced by jobs.db.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Set

PROTECTED_RUNS: Set[str] = {"job_1045f0174eb1", "job_acdf03722598"}
PROTECTED_CASES: Set[str] = {"case_london_wave1", "case_sandbox"}
DISPOSABLE_ROOT_ZIPS: Set[str] = {"EpiSwarm_App.zip", "EpiSwarm_UI.zip"}
TEST_CASE_TITLES: Set[str] = {
    "Metropolitan District Health Case",
    "Custom Sandbox Branch",
    "Upload Test Case",
}


def _referenced_case_ids(jobs_db: Path) -> Set[str]:
    refs: Set[str] = set()
    if not jobs_db.exists():
        return refs
    conn = sqlite3.connect(jobs_db)
    try:
        for (req_json,) in conn.execute("SELECT request_json FROM jobs").fetchall():
            if req_json:
                try:
                    cid = json.loads(req_json).get("case_id")
                    if cid:
                        refs.add(str(cid))
                except Exception:
                    pass
    finally:
        conn.close()
    return refs


def _dir_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def plan_cleanup(root: Path) -> Dict[str, List[Dict[str, object]]]:
    delete_items: List[Dict[str, object]] = []
    archive_items: List[Dict[str, object]] = []

    # 1. Disposable root ZIPs
    for zname in sorted(DISPOSABLE_ROOT_ZIPS):
        zp = root / zname
        if zp.exists() and zp.is_file():
            delete_items.append({"path": zname, "kind": "obsolete_zip", "bytes": zp.stat().st_size})

    # 2. .pytest_cache and __pycache__
    pc = root / ".pytest_cache"
    if pc.exists() and pc.is_dir():
        delete_items.append({"path": ".pytest_cache", "kind": "pytest_cache", "bytes": _dir_size(pc)})
    for sub in ("src", "tests", "scripts"):
        sp = root / sub
        if sp.exists():
            for pyc in sp.rglob("__pycache__"):
                if pyc.is_dir():
                    delete_items.append({
                        "path": pyc.relative_to(root).as_posix(),
                        "kind": "pycache",
                        "bytes": _dir_size(pyc),
                    })

    # 3. Test-only directories in runs/ (test_* and repro_*)
    runs_dir = root / "runs"
    if runs_dir.exists():
        for entry in sorted(runs_dir.iterdir()):
            if not entry.is_dir():
                continue
            if entry.name in PROTECTED_RUNS or entry.name in ("decision_cache", "_inputs", "ai_transcripts"):
                continue
            if entry.name.startswith("test_") or entry.name.startswith("repro_"):
                delete_items.append({
                    "path": entry.relative_to(root).as_posix(),
                    "kind": "test_run_dir",
                    "bytes": _dir_size(entry),
                })

    # 4. Unreferenced test-fixture cases in case_files/ -> archive outside active list
    ref_cases = _referenced_case_ids(root / "logs" / "jobs.db")
    cases_dir = root / "case_files"
    if cases_dir.exists():
        for entry in sorted(cases_dir.iterdir()):
            if not entry.is_dir() or entry.name.startswith("_"):
                continue
            if entry.name in PROTECTED_CASES or entry.name in ref_cases:
                continue
            mf = entry / "case_file.json"
            if not mf.exists():
                continue
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
                title = str(data.get("title") or "")
                is_copy_fixture = entry.name.startswith("case_179") and "(Copy)" in title
                if title in TEST_CASE_TITLES or is_copy_fixture:
                    archive_items.append({
                        "path": entry.relative_to(root).as_posix(),
                        "dest": f"quarantine/case_files_archive/{entry.name}",
                        "kind": "unreferenced_test_case",
                        "title": title,
                        "bytes": _dir_size(entry),
                    })
            except Exception:
                continue

    return {"delete": delete_items, "archive": archive_items}


def run_cleanup(root: Path, apply: bool) -> Dict[str, object]:
    plan = plan_cleanup(root)
    deleted_bytes = sum(int(i["bytes"]) for i in plan["delete"])
    archived_bytes = sum(int(i["bytes"]) for i in plan["archive"])

    if apply:
        for item in plan["delete"]:
            p = root / str(item["path"])
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            elif p.is_file():
                p.unlink(missing_ok=True)
        for item in plan["archive"]:
            src = root / str(item["path"])
            dst = root / str(item["dest"])
            if src.exists() and not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(src), str(dst))

    manifest = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "mode": "apply" if apply else "dry-run",
        "delete_count": len(plan["delete"]),
        "delete_mb": round(deleted_bytes / 1024 / 1024, 3),
        "archive_count": len(plan["archive"]),
        "archive_mb": round(archived_bytes / 1024 / 1024, 3),
        "items": plan,
    }
    if apply:
        out = root / "logs" / "cleanup_manifest.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean disposable EpiSwarm artifacts safely.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Report cleanup candidates without modifying disk.")
    group.add_argument("--apply", action="store_true", help="Apply planned deletions and archival.")
    args = parser.parse_args()
    res = run_cleanup(Path("."), apply=bool(args.apply))
    print(json.dumps({k: v for k, v in res.items() if k != "items"}, indent=2))


if __name__ == "__main__":
    main()
