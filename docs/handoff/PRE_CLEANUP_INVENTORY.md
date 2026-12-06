# EpiSwarm Pre-Cleanup Inventory & Checksum Manifest

**Generated**: 2026-12-06  
**Branch**: `repair/r4` (`ahead 3`)  
**Status**: Pre-cleanup baseline captured before any runtime/artifact pruning.

---

## 1. Directory Inventory & Classification

| Directory / File | Files | Size (MB) | Classification | Action |
|---|---:|---:|---|---|
| `src/` | 136 | 1.11 | Core Python backend & engine | **PRESERVE** |
| `web/src/` | 83 (excl. `node_modules`) | 2.58 | Core React/TypeScript frontend | **PRESERVE** |
| `tests/` | 87 | 0.39 | Automated test suites | **PRESERVE** |
| `scripts/` | 51 | 0.41 | Build, audit & maintenance scripts | **PRESERVE** |
| `docs/` | 784 | 3.43 | Design, forensics, validation & handoff docs | **PRESERVE** |
| `behavior/`, `diseases/`, `scenarios/` | 10 | 0.01 | Domain pack YAMLs | **PRESERVE** |
| `regions/reference_london/` & `regions/` | 36 | 0.58 | Verified London & example region packs | **PRESERVE** |
| `evidence/` | 55 | 69.64 | ONS/Nomis/POLYMOD/Google raw evidence & `ledger.db` | **PRESERVE** |
| `quarantine/` | 27 | 0.21 | Historical quarantined London pack & validation reports | **PRESERVE** |
| `ResearchPaper_files/` + `ResearchPaper.html` | 66 | 10.76 | Reference research paper HTML & figures | **PRESERVE** |
| `.env`, `.env.example`, `.gitignore`, `.gitattributes` | 4 | <0.01 | Environment & Git configuration | **PRESERVE** |
| `runs/` | 4,127 | 498.62 | Runtime jobs (`149` `job_*`), `decision_cache` (`1,677` files), `decision_quota.sqlite`, `_inputs/`, plus `~105` `test_*` / `repro_*` dirs | **SELECTIVE CLEANUP** (`job_1045f0174eb1`, `job_acdf03722598`, `decision_cache/`, `decision_quota.sqlite`, `_inputs/` preserved; `test_*` / `repro_*` & unreferenced failed/cancelled test runs pruned) |
| `logs/` | 5 | 1.50 | `jobs.db` (1.48 MB: `188` COMPLETED, `29` CANCELLED, `14` INTERRUPTED, `10` FAILED), `simulation_history.jsonl`, `logs/runs/` | **PRESERVE** (`jobs.db` & history retained) |
| `case_files/` | 160 | 0.20 | `case_london_wave1`, `case_sandbox`, + `23` `case_179...` test fixtures | **ARCHIVE / ISOLATE** (move unreferenced test fixtures; keep `case_london_wave1`, `case_sandbox`, and `case_1796462966107` referenced by `job_f49a38577eb2`) |
| `.pytest_cache/` | 5 | 0.03 | Disposable pytest cache | **REMOVE** |
| `EpiSwarm_App.zip`, `EpiSwarm_UI.zip` | 2 | 59.37 | Obsolete root ZIP exports | **REMOVE** (keep `EpiSwarm_audit_bundle.zip` or remove after audit) |

---

## 2. Protected Greater London & Evidence SHA-256 Checksums

```text
c8b36d604ca21fee3cb0f5f9b53e73bbeed001d4796391671389a6689b778aea  regions/reference_london/age_structure.csv  (44480 B)
1240fc0d2145963d617fb167c8338e3c374df98a656c191dba79c66047c54e55  regions/reference_london/areas.csv  (6840 B)
824cb24e06a6b98ea4d34026270df7168c72bc98278ed665e4d6bc347f32fd70  regions/reference_london/commute_od.csv  (106235 B)
7651fbfb646098bb946cec01d8d045a73fd80bc3281e4a92adb0362a9f79008e  regions/reference_london/contacts.csv  (2883 B)
cda83c28965bb13f9e7e7e6d08776df8d490d011739990cfde0aaf1313313cf6  regions/reference_london/observed_cases.csv  (42113 B)
666779fd14069414d0bbc892fa82b63e1e0344a9563938f14e298302b8590d50  regions/reference_london/policy_mapping.yaml  (2376 B)
fb5d285ea1980463cfe7e10ae27d8c274704c630f5e2cf56c6ccb04cf1a76ec2  regions/reference_london/policy_timeline.csv  (639 B)
43d2139dab59e6dab1c92f2271c28e0d2a9462c28334ff0cdaafe56a43f3ae19  regions/reference_london/positives_by_borough.csv  (384341 B)
8bd4bbf46627e2896cd6dd16f4c1f44fe7738103b1ccdaec6628f2a7dcd4c140  regions/reference_london/region.yaml  (2471 B)
b8ccf41d2c36a0980851ba455aeca99626ce44f8e42bf626c57b3c68910f4956  evidence/ledger.db  (94208 B)
8f6318d74bccd348fff56793f25738c0a95c59cd14fdf1a2ef675aef32c9c7d6  evidence/ledger.parquet  (20926 B)
fe7d19bab04ccd25352c53b4828d5eef49ae6d25cbf84f11fb83245b88c73dad  evidence/raw/2020_GB_Region_Mobility_Report.csv  (14578570 B)
```
