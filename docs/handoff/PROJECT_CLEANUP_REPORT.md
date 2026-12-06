# EpiSwarm Project Cleanup Report

**Executed**: 2026-12-06  
**Branch**: `repair/r4`  
**Cleanup Utility**: `scripts/maintenance/cleanup_project.py` (`--dry-run` / `--apply`, idempotent)

---

## 1. Summary of Cleanup Actions

- **Deleted (`140` items, `246.649 MB`):**
  - Obsolete root ZIP exports: `EpiSwarm_App.zip` (`60.66 MB`), `EpiSwarm_UI.zip` (`0.13 MB`).
  - Disposable caches: `.pytest_cache/` and `src/`/`tests/`/`scripts/` `__pycache__/` directories.
  - Test-only `runs/test_*` and `runs/repro_*` directories (`~105` directories).
- **Archived (`22` items, `0.09 MB`):**
  - `22` unreferenced `case_179...` test-fixture directories moved from `case_files/` to `quarantine/case_files_archive/` (preserving `case_london_wave1`, `case_sandbox`, and `case_1796462966107` referenced by `job_f49a38577eb2` in `logs/jobs.db`).
- **Decision Cache Hygiene (prior step):**
  - `787` `TEST_FAKE`-only files pruned from `runs/decision_cache/` (`1,677` real cache files preserved).
- **Idempotency Check:** Re-running `python scripts/maintenance/cleanup_project.py --dry-run` after `--apply` reported `0` remaining items to delete or archive (`logs/cleanup_manifest.json` written).

---

## 2. Preserved Protected Assets & Verified SHA-256 Checksums

All `.env`, `.env.example`, `src/`, `web/`, `tests/`, `docs/`, `behavior/`, `diseases/`, `scenarios/`, `regions/reference_london/`, `evidence/`, `quarantine/`, `ResearchPaper_files/`, `logs/jobs.db`, `runs/decision_cache/`, `runs/decision_quota.sqlite`, `runs/_inputs/`, `runs/job_1045f0174eb1`, and `runs/job_acdf03722598` remain intact.

Key London & Evidence SHA-256 hashes (verified unchanged from `PRE_CLEANUP_INVENTORY.md`):
- `regions/reference_london/areas.csv`: `1240fc0d2145963d617fb167c8338e3c374df98a656c191dba79c66047c54e55`
- `regions/reference_london/age_structure.csv`: `c8b36d604ca21fee3cb0f5f9b53e73bbeed001d4796391671389a6689b778aea`
- `regions/reference_london/commute_od.csv`: `824cb24e06a6b98ea4d34026270df7168c72bc98278ed665e4d6bc347f32fd70`
- `evidence/ledger.db`: `b8ccf41d2c36a0980851ba455aeca99626ce44f8e42bf626c57b3c68910f4956`
