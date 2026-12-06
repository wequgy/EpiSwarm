"""Read-only verification of ONS MYE2 controls against a selected population register."""

import argparse
from collections import defaultdict
import csv
from datetime import date
import hashlib
import io
import json
from pathlib import Path

import pandas as pd

from episwarm.service.population_register import add_demographic_controls, build_area_sample, normalize_register


def extract_controls(workbook: Path, areas: list[dict]) -> bytes:
    sheets = ("MYE2 - Persons", "MYE2 - Females", "MYE2 - Males")
    tables = {sheet: table.set_index("Code") for sheet, table in
              pd.read_excel(workbook, sheet_name=list(sheets), skiprows=7).items()}
    age_columns = [str(age) for age in range(90)] + ["90+"]
    bands = {"0-4": age_columns[:5], "5-17": age_columns[5:18],
             "18-64": age_columns[18:65], "65+": age_columns[65:]}
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=["area_id", "age_band", "sex", "population"])
    writer.writeheader()
    for area in areas:
        code = area["id"]
        persons, female, male = (tables[sheet].loc[code] for sheet in sheets)
        if int(persons["All ages"]) != area["population"] or str(persons["Name"]).strip() != area["name"]:
            raise ValueError(f"Workbook name or resident total differs for {code}")
        for label, columns in bands.items():
            women, men = (int(row[columns].sum()) for row in (female, male))
            if women + men != int(persons[columns].sum()):
                raise ValueError(f"Sex counts do not reconcile to the persons table for {code} {label}")
            for sex, count in (("Female", women), ("Male", men)):
                writer.writerow({"area_id": code, "age_band": label, "sex": sex, "population": count})
    return stream.getvalue().encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workbook", type=Path, required=True)
    parser.add_argument("--areas", type=Path, required=True)
    parser.add_argument("--reference-date", type=date.fromisoformat, required=True)
    parser.add_argument("--expected-total", type=int, required=True)
    parser.add_argument("--age-shares", type=Path, help="Verify an existing area-age share CSV")
    parser.add_argument("--sample-size", type=int, action="append", default=[])
    parser.add_argument("--write-demographics", type=Path,
                        help="Create a new aggregate CSV for manual intake")
    args = parser.parse_args()
    source = "ONS MYE2 aggregate resident estimates"
    register = normalize_register(args.areas.read_bytes(), {key: key for key in ("area_id", "name", "population")},
                                  source, args.reference_date, args.expected_total)
    contents = extract_controls(args.workbook, register["areas"])
    register = add_demographic_controls(register, contents,
                                         {key: key for key in ("area_id", "age_band", "sex", "population")},
                                         source, args.reference_date)
    digest = hashlib.sha256(json.dumps(register, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    sample = build_area_sample(register, digest, register["source_population"])
    exact = {(row["area_id"], row["age_band"], row["sex"]): row["population"]
             for row in register["demographic_cells"] if row["population"]}
    allocated = {(row["area_id"], row["age_band"], row["sex"]): row["count"] for row in sample["ranges"]}
    if exact != allocated:
        raise ValueError("Full-size demographic allocation did not conserve source controls")
    area_age = defaultdict(int)
    for row in register["demographic_cells"]:
        area_age[row["area_id"], row["age_band"]] += row["population"]
    max_age_share_error = None
    if args.age_shares:
        populations = {area["id"]: area["population"] for area in register["areas"]}
        with args.age_shares.open(encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source))
        shares = {(row["area_id"], row["age_band"]): float(row["share"]) for row in rows if row["sex"] == "all"}
        if len(rows) != len(shares) or shares.keys() != area_age.keys():
            raise ValueError("Local age-share cells differ from the extracted workbook cells")
        max_age_share_error = max(abs(shares[key] - count / populations[key[0]]) for key, count in area_age.items())
        if max_age_share_error > 0.00000051:
            raise ValueError("Local age shares differ beyond six-decimal rounding")

    summaries = []
    for size in args.sample_size:
        allocated_sample = build_area_sample(register, digest, size)
        summaries.append({
            "size": size, "areas": len({row["area_id"] for row in allocated_sample["ranges"]}),
            "positive_cells_without_records": allocated_sample["positive_cells_without_records"],
        })

    if args.write_demographics:
        with args.write_demographics.open("xb") as output:
            output.write(contents)
    print(json.dumps({
        "areas": len(register["areas"]), "source_residents": register["source_population"],
        "area_age_controls": len({(row["area_id"], row["age_band"]) for row in register["demographic_cells"]}),
        "area_age_sex_controls": len(register["demographic_cells"]),
        "workbook_sha256": hashlib.sha256(args.workbook.read_bytes()).hexdigest(),
        "demographic_csv_sha256": register["demographic_provenance"]["source_sha256"],
        "full_size_allocation_exact": True,
        "max_local_age_share_error": max_age_share_error,
        "sample_checks": summaries,
        "allocation_manifest_bytes": len(json.dumps(sample, sort_keys=True).encode()),
        "missing_dimensions": register["missing_dimensions"],
    }, indent=2))


if __name__ == "__main__":
    main()
