# Greater London data inventory

The reference register covers 32 London boroughs and the City of London, using 2020 local authority codes and the ONS mid-2020 denominator. Compatibility below means the population, reference date, geography and categories can be reconciled for the stated purpose. A matching area code alone does not make a series a population control.

## Local evidence

Paths in the local-file column are relative to the repository root.

| Dataset | Source | Reference period | Geography | Variables | Local file | Quality |
|---|---|---|---|---|---|---|
| Resident totals and age by sex | ONS MYE2 Persons, Females and Males | 30 June 2020 | 33 London local authorities | Resident counts by single-year age up to 89 and 90+, with separate female and male tables | `evidence/raw/ukpopestimatesmid2020.xls`, `regions/reference_london/areas.csv` | Exact area totals and 264 aggregated joint controls. Compatible for demographic synthesis. |
| Published age shares in the reference pack | ONS MYE2 Persons | 30 June 2020 | Same 33 areas | Four sex-combined age bands | `regions/reference_london/age_structure.csv` | 132 rounded shares. Use the workbook counts when exact controls are needed. |
| Area geography | ONS December 2020 LAD data | December 2020 | Same 33 areas | Codes, centroids and land area | `evidence/raw/ons_lad_dec2020_london_areas.json`, `evidence/raw/london_borough_centroids.json`, `regions/reference_london/areas.csv` | Useful for a code crosswalk and centroid maps. No active boundary polygon or smaller-area resident control identified. |
| Household count proxy | Reference pack derivation | Mid-2020 denominator | Same 33 areas | Rounded estimate based on 2.45 people per household | `regions/reference_london/areas.csv` | Assumption. Household counts, composition and communal establishments require separate evidence. |
| Commuting | Nomis WU03UK | Census 2011 | London LADs | Borough-to-borough workplace flows | `evidence/raw/nomis_wu03uk_london_32lads.csv`, `evidence/raw/nomis_wu03uk_london_commuting.csv`, `regions/reference_london/commute_od.csv` | Historical reference. The 1,089 pack entries include a population-share split of the source's merged area. They do not identify individual trips or current travel. |
| Historic mobility change | Google Community Mobility Reports | 2020 | Greater London regional series | Relative changes by place category | `evidence/raw/google_mobility_greater_london_wave1.csv`, `evidence/raw/2020_GB_Region_Mobility_Report.csv` | Aggregate historical context. Keep source files local pending redistribution review. |
| Contact survey summaries | CoMix and POLYMOD | CoMix period 1 and historic POLYMOD | England and Great Britain | Age-group contact summaries | `evidence/raw/comix_contact_matrices_england.csv`, `regions/reference_london/contacts.csv`, `evidence/raw/polymod/` | Historical context only. The 16 pack rows rely on assumed layer decomposition. Keep individual-level POLYMOD local and exclude it from redistribution. The source CC BY-NC 4.0 and ledger CC BY 4.0 labels require reconciliation before redistributing derived files. |
| Health observations | UKHSA and GLA/PHE | London first-wave pack, 2020 | Regional series and 32 case feeds | Positives, deaths, partial admissions and occupancy | `regions/reference_london/observed_cases.csv`, `regions/reference_london/positives_by_borough.csv`, `evidence/raw/ukhsa_london_*.json`, `evidence/raw/gla_phe_healthcare_london.csv`, `evidence/raw/borough_cases/` | 337 regional days, 153 with occupancy data. The Hackney/City case feed uses merged geography. Outcome data are separate from population controls. Occupancy is distinct from staffed capacity. |
| Policy period | OxCGRT | First-wave pack, 2020 | Greater London | Dated policy and stringency observations | `evidence/raw/oxcgrt_compact_subnational_v1.csv`, `regions/reference_london/policy_timeline.csv` | Five reference rows. Policy observations do not measure individual behaviour or compliance. |
| Quarantined London pack | Earlier project artifacts | Mixed | London | Employment, capacity, comorbidities, venues, resources and other assumptions | `quarantine/regions/london/` | Quarantined. Availability in the tree does not establish empirical support. |

`evidence/ledger.parquet` is an evidence ledger. No unresolved ledger discrepancy was adjudicated by this population audit.

## External aggregate sources

| Dataset | Source | Reference period | Geography | Variables | Local file | Quality |
|---|---|---|---|---|---|---|
| Population TS001 | Nomis Census 2021 bulk | 21 March 2021 | Lower-tier local authorities | Usual residents | Archive inspected in memory | Exactly 33 matching codes and 8,799,728 usual residents. Independent cross-vintage comparison, not a same-date control. |
| Age and sex TS007, TS007A, TS008 and TS009 | ONS/Nomis Census 2021 bulk | 21 March 2021 | Small areas and local authorities, subject to table geography | Single year or grouped age, sex and joint age by sex | Candidate | Use a separate 2021 register version with aligned area definitions and published disclosure treatments. |
| Households TS003, TS010, TS017, TS041 and RM057 | ONS Census 2021 | 21 March 2021 | Small areas and local authorities, subject to table geography | Composition, living arrangements, size, counts and age by household composition | Candidate | Check population universe, especially the distinction between persons, households and communal establishments. |
| Housing and vehicles | ONS Census 2021 TS044, TS045 and TS054 | 21 March 2021 | Small areas and local authorities, subject to table geography | Accommodation, car or van availability, and tenure | Candidate | Separate household denominators. The audited demographic controls do not identify household membership. |
| Employment and education | ONS Census 2021 TS058, TS059, TS060, TS061, TS063, TS066 and TS068 | 21 March 2021 | Local authorities and other published geographies | Travel distance and mode, hours, industry, occupation, economic activity and schoolchildren and full-time students | Candidate | Universe and denominators vary by table. Home working, furlough and travel restrictions affect interpretation. |
| Area indicators, housing and public-health profiles | London Datastore | Varies by dataset | London, borough or ward | Demographic, housing, employment, transport and health indicators | Candidate | Check publication period and geography for each series. |
| Trip and travel-purpose summaries | DfT National Travel Survey | 2024 release reviewed | England and published survey breakdowns | Trip frequency, purpose, modes and distance | Candidate | Survey-weighted statistical reference. Individual diary microdata have separate access conditions. |
| Network and timetable data | Transport for London open data | Varies by feed | London transport network | Stops, routes and service information | Candidate | Infrastructure reference. Coverage and vintage must be recorded per feed. |
| Administrative and statistical boundaries | ONS Open Geography | Varies by geography vintage | LAD, MSOA, LSOA and Output Area | Polygon and lookup candidates | Candidate | Reconcile changes before combining with a versioned area register. |
| Daily activity and time use | No compatible joint control verified | — | — | Time slots, purposes, durations and attendance | Missing | Existing sources do not support assigning daily routines to individuals. |

Sources include [Nomis Census 2021 bulk](https://www.nomisweb.co.uk/sources/census_2021_bulk), [Nomis TS009](https://www.nomisweb.co.uk/datasets/c2021ts009), [ONS RM057](https://www.ons.gov.uk/datasets/RM057/editions/2021/versions/3), [ONS TS066](https://www.ons.gov.uk/datasets/TS066/editions/2021/versions/1), [London Datastore area profiles](https://data.london.gov.uk/london-area-profiles), [National Travel Survey 2024 notes](https://www.gov.uk/government/statistics/national-travel-survey-2024/nts-2024-notes-and-definitions) and [TfL open data](https://tfl.gov.uk/info-for/open-data-users).

## Reproduce the population checks

From the repository root with the Python project dependencies installed:

```powershell
python scripts/audit_reference_demographics.py --workbook evidence/raw/ukpopestimatesmid2020.xls --areas regions/reference_london/areas.csv --reference-date 2020-06-30 --expected-total 9002488 --age-shares regions/reference_london/age_structure.csv --sample-size 50000 --sample-size 1000000
python scripts/inspect_nomis_population_control.py --areas regions/reference_london/areas.csv
```

The workbook SHA-256 was `fa1e002320e8aa93957f989c2c39b649b27e46b45e24c10c506779f88aaa77c7` and the extracted CSV SHA-256 was `52d7714f87b8b063916f0d98527bf77b6f9b0e85d66562535e132e2e662c6b3e`. The Nomis ZIP SHA-256 was `b724c1208b7628c7c558156fcc619446486353a12d0b6e0bf388add225653dc6`. The workbook and reference pack remain the mid-2020 inputs. The audit CLI can optionally write a new aggregate demographics CSV for manual intake, using exclusive file creation.
