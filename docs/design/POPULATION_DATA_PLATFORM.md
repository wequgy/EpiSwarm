# Population data platform

## Authority workflow

In Case File, create a case or duplicate a reference case and open **Geography & Population → Authority population dataset**. Enter the source, reference date, and the CSV headers for area ID, area name and resident count. An optional control total independently checks the area sum. Select **Validate and register**. Choose a resolution and select **Persist area sample**. The inline table shows anonymous ID intervals for each area, and the manifest link opens the stored allocation.

A minimal fixture can use these three columns:

```csv
Ward,Title,Residents
N01,North,400
S02,South,600
```

Map Ward to area ID, Title to area name and Residents to resident count. With a control total of 1,000, a request for 17 synthetic IDs produces seven in North and ten in South. The manifest can be retrieved independently from the current register revision.

## Canonical inputs

| Field | Validation |
|---|---|
| Area ID | Unique across the file, begins with an alphanumeric character and supports dots, dashes and underscores |
| Area name | Required text |
| Residents | Positive base-10 integer |
| Control total | Optional, exactly equal to the sum when supplied |
| Source and reference date | Explicit user-supplied metadata |
| Provenance | Original byte checksum, column map and user-supplied classification |
| Unavailable attributes | Explicit list of unsupported dimensions for this input |

The upload accepts UTF-8 CSV up to 2 MiB. Headers must be unique and row widths must match. Unmapped columns and raw upload bytes are discarded after validation and hashing. The per-case local store retains normalized aggregate JSON at a path determined by the serialized SHA-256. Reads check the hash. Case updates use atomic replacement. Uploading a new version changes the case's selected dataset and retains prior digest-addressed versions. The general Case File editor cannot change register-bound area totals independently.

The same upload can include an aggregate demographics CSV. Supply its source, reference date, area ID, age band and count column mappings, and optionally map the sex column for joint counts. The date and per-area totals must match the area register. The validator checks uniqueness, consistent cell layouts, age-band overlap and the presence of explicit zero cells where applicable.

The sample uses integer largest-remainder apportionment across areas and, when supplied, within each area's demographic cells. Each cell owns a contiguous range of synthetic IDs. The manifest binds to the dataset digest and allocation method. The resident lookup returns the attributes supported by the selected cell. Requests that would omit a source area are rejected. At full size every area and demographic cell matches its source count. Smaller samples report the number of positive source cells with no allocated records.

The launch gate reports missing dimensions. Age-only inputs leave sex unavailable, and neither type of demographic input provides household structure, employment, education, mobility or activity. These samples are available for demographic inspection.

## Interface

All paths are under /api/v2/case-files/{case_id}.

- POST /population-register accepts multipart aggregate data, mapping and provenance.
- GET /population-register returns the selected dataset. The optional version query parameter selects an earlier digest within that case.
- POST /population-register/sample creates a deterministic area or joint demographic allocation.
- GET /population-register/sample/{sample_id} reads the persisted allocation.
- GET /population-register/sample/{sample_id}/residents/{synthetic_id} resolves a synthetic resident within that allocation.
