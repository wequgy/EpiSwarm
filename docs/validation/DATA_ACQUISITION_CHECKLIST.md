# EpiSwarm Tier 3 Data Acquisition Checklist (Phase 8)

All external held-out datasets required for out-of-sample validation remain **`MISSING`** until supplied by the user. No stand-ins or synthetic approximations are used for held-out evaluation.

## 1. Held-Out UK Region / Period (Tier 3 Evaluation Gate)
- **Dataset**: UKHSA COVID-19 Archive / Dashboard Subnational Series (e.g., Greater Manchester or West Midlands LTLA, Wave 2: 2020-09-01 to 2021-01-31)
- **Owner / License**: UK Health Security Agency (Open Government Licence v3.0)
- **Grain & Format**: Daily LTLA-level JSON/CSV (`date`, `area_id`, `positives`, `hospitalized`, `deaths`, `occupied_beds`) with explicit `coverage` flags for missing LTLA files (e.g. Oct 2020 gaps)
- **Status**: `MISSING` — user must download, place under external held-out path outside the repo, and provide SHA-256 checksums.

## 2. London Pack Completion (`regions/reference_london`)
Present (`REAL` / `DERIVED`): `areas.csv`, `age_structure.csv`, `commute_od.csv`, `contacts.csv`, `observed_cases.csv`, `positives_by_borough.csv`, `policy_timeline.csv`, `policy_mapping.yaml`, `region.yaml`.
Missing (`MISSING`):
- `hospitals.csv` & `capacity.csv` (or `resources.csv`) — NHS Trust acute/ICU bed capacity by borough
- `venues.csv` — DfE schools and ONS/IDBR workplace size distributions
- `comorbidity.csv` & `risk_factors.csv` — QCovid / PHE borough-level vulnerability prevalence
- `employment.csv`, `environment.csv`, `sanitation.csv` — Census/NOMIS economic activity & household crowding

## 3. Bengaluru Demo / Validation Checklist
Bengaluru is supported only as a **DEMO / assumed-inputs** case because ward-level case data exhibits documented ward-attribution disputes. To upgrade Bengaluru from DEMO to `sourced`:
- Official BBMP / Karnataka Health Bulletin ward-level daily cases, hospitalizations, and deaths (CSV + SHA-256)
- Census of India / BMRCL ward population, age pyramid, and commute OD
- KPME / Bruhat Bengaluru Mahanagara Palike hospital & ICU bed registry (`hospitals.csv`, `capacity.csv`)
