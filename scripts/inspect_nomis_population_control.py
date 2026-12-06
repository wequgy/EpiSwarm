"""Inspect the public Nomis TS001 Census 2021 control for a supplied area register."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from urllib.request import urlopen
from zipfile import ZipFile

URL = "https://www.nomisweb.co.uk/output/census/2021/census2021-ts001.zip"
MEMBER = "census2021-ts001-ltla.csv"
MAX_DOWNLOAD = 16 * 1024 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--areas", type=Path, required=True)
    args = parser.parse_args()
    with args.areas.open(encoding="utf-8-sig", newline="") as source:
        wanted = {row["area_id"] for row in csv.DictReader(source)}
    with urlopen(URL, timeout=20) as response:
        data = response.read(MAX_DOWNLOAD + 1)
    if len(data) > MAX_DOWNLOAD:
        raise ValueError("Nomis archive exceeds the inspection limit")
    with ZipFile(io.BytesIO(data)) as archive, archive.open(MEMBER) as stream:
        reader = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig"))
        census = {row["geography code"]: int(row["Residence type: Total; measures: Value"])
                  for row in reader if row["geography code"] in wanted}
    if set(census) != wanted:
        raise ValueError("Census archive does not cover the specified area register")
    print(json.dumps({
        "source_url": URL, "reference_date": "2021-03-21", "area_count": len(census),
        "usual_residents": sum(census.values()), "archive_sha256": hashlib.sha256(data).hexdigest(),
    }, indent=2))


if __name__ == "__main__":
    main()
