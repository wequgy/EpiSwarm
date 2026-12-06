"""Content-addressed intake for aggregate population area registers."""

import csv
from datetime import date
import hashlib
import io
import json
import os
import re
from pathlib import Path
import tempfile

MAX_REGISTER_BYTES = 2 * 1024 * 1024
CORE_FIELDS = ("area_id", "name", "population")
MISSING_DIMENSIONS = ("age", "sex", "household_structure", "employment", "education", "mobility", "activity")


def normalize_register(content: bytes, mapping: dict[str, str], source: str, reference_date: date,
                       expected_total: int | None = None) -> dict:
    if not 0 < len(content) <= MAX_REGISTER_BYTES:
        raise ValueError("Upload an aggregate UTF-8 CSV up to 2 MiB")
    if not isinstance(mapping, dict) or set(mapping) != set(CORE_FIELDS) or not all(isinstance(value, str) and value for value in mapping.values()):
        raise ValueError("Map area ID, area name and resident count to three CSV headers")
    if len(set(mapping.values())) != len(CORE_FIELDS):
        raise ValueError("Map each field to a different CSV column")
    source = source.strip()
    if not source or len(source) > 500:
        raise ValueError("Provide a population source or citation of at most 500 characters")

    rows = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    headers = rows.fieldnames or []
    if len(set(headers)) != len(headers) or not set(mapping.values()).issubset(headers):
        raise ValueError("CSV headers must be unique and include the mapped columns")
    areas = []
    identifiers = set()
    for row in rows:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Row {rows.line_num} has the wrong number of columns")
        area, name, count = (row[mapping[key]].strip() for key in CORE_FIELDS)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", area) or not name or len(name) > 160:
            raise ValueError(f"Row {rows.line_num} needs a valid aggregate area ID and name")
        if area in identifiers:
            raise ValueError(f"Row {rows.line_num} repeats an area ID")
        if not re.fullmatch(r"[0-9]{1,12}", count) or int(count) == 0:
            raise ValueError(f"Row {rows.line_num} needs a positive integer resident count")
        identifiers.add(area)
        areas.append({"id": area, "name": name, "population": int(count)})
    if not areas:
        raise ValueError("The register must contain at least one area")
    total = sum(area["population"] for area in areas)
    if expected_total is not None and expected_total != total:
        raise ValueError(f"Area rows total {total:,}; the declared control total is {expected_total:,}")
    return {
        "schema_version": 1,
        "areas": sorted(areas, key=lambda area: area["id"]),
        "source_population": total,
        "declared_control_total": expected_total,
        "missing_dimensions": list(MISSING_DIMENSIONS),
        "provenance": {"source": source, "reference_date": reference_date.isoformat(), "classification": "user_supplied",
                       "source_sha256": hashlib.sha256(content).hexdigest(), "column_mapping": mapping},
    }


def add_demographic_controls(register: dict, content: bytes, mapping: dict, source: str,
                             reference_date: date) -> dict:
    """Attach reconciled joint counts on the same area register and reference day."""
    from episwarm.population.age_bands import parse_age_band_bounds

    required = {"area_id", "age_band", "population"}
    if (not isinstance(mapping, dict) or not required.issubset(mapping) or set(mapping) - (required | {"sex"})
            or not all(isinstance(value, str) and value for value in mapping.values())
            or len(set(mapping.values())) != len(mapping)):
        raise ValueError("Map distinct area ID, age band, population and optional sex columns")
    if not 0 < len(content) <= MAX_REGISTER_BYTES:
        raise ValueError("Upload a demographic UTF-8 CSV up to 2 MiB")
    source = source.strip()
    if not source or len(source) > 500:
        raise ValueError("Provide a demographic source of at most 500 characters")
    if reference_date.isoformat() != register["provenance"]["reference_date"]:
        raise ValueError("Demographic reference date must match the area register")
    rows = csv.DictReader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    headers = rows.fieldnames or []
    if not set(mapping.values()).issubset(headers) or len(set(headers)) != len(headers):
        raise ValueError("Demographic CSV headers must be unique and include all mapped columns")

    areas = {area["id"]: area["population"] for area in register["areas"]}
    cells = {}
    totals = dict.fromkeys(areas, 0)
    for row in rows:
        if None in row or any(value is None for value in row.values()):
            raise ValueError(f"Demographic row {rows.line_num} has the wrong number of columns")
        area, band, count = (row[mapping[key]].strip() for key in ("area_id", "age_band", "population"))
        sex = row[mapping["sex"]].strip() if "sex" in mapping else None
        if area not in areas:
            raise ValueError(f"Demographic row {rows.line_num} references an unknown area")
        if sex is not None and (not re.fullmatch(r"[A-Za-z][A-Za-z0-9 _-]{0,31}", sex)
                                or sex.casefold() in {"all", "total", "persons", "both", "all persons"}):
            raise ValueError(f"Demographic row {rows.line_num} needs a valid source sex category")
        low, high = parse_age_band_bounds(band, strict=True)
        if not 0 <= low <= high <= 150:
            raise ValueError(f"Demographic row {rows.line_num} has invalid age bounds")
        key = (area, sex or "", low, high)
        if key in cells or not re.fullmatch(r"[0-9]{1,12}", count):
            raise ValueError(f"Demographic row {rows.line_num} has a duplicate cell or invalid count")
        totals[area] += int(count)
        cells[key] = {"area_id": area, "age_band": band, "population": int(count)}
        if sex is not None:
            cells[key]["sex"] = sex
    if totals != areas:
        differing = sum(totals[area] != count for area, count in areas.items())
        raise ValueError(f"Demographic controls do not reconcile with {differing} area total(s)")

    layout = {}
    last_upper = {}
    for area, sex, low, high in sorted(cells):
        group = (area, sex)
        if low <= last_upper.get(group, -1):
            raise ValueError("Demographic age intervals overlap within an area and sex category")
        last_upper[group] = high
        layout.setdefault(area, set()).add((sex, low, high))
    if len({frozenset(group) for group in layout.values()}) != 1:
        raise ValueError("Provide the same demographic cells for every area, including explicit zeros")
    if "sex" in mapping and len({key[1] for key in cells}) < 2:
        raise ValueError("Joint sex counts require at least two source categories. Omit the sex mapping for combined counts.")
    if "sex" in mapping:
        by_sex = {}
        reference_layout = next(iter(layout.values()))
        for sex, low, high in reference_layout:
            by_sex.setdefault(sex, set()).add((low, high))
        if len({frozenset(bands) for bands in by_sex.values()}) != 1:
            raise ValueError("Use the same age bands for all sex categories, including explicit zeros")
    dimensions = {"age", "sex"} if "sex" in mapping else {"age"}
    return {
        **register,
        "schema_version": 2,
        "demographic_cells": [cells[key] for key in sorted(cells)],
        "demographic_provenance": {
            "source": source, "reference_date": reference_date.isoformat(),
            "source_sha256": hashlib.sha256(content).hexdigest(), "column_mapping": mapping,
            "classification": "user_supplied_aggregate",
        },
        "missing_dimensions": [dimension for dimension in MISSING_DIMENSIONS if dimension not in dimensions],
    }


def _allocate(weights: list[int], size: int) -> list[int]:
    total = sum(weights)
    allocated = [divmod(weight * size, total) for weight in weights]
    counts = [quotient for quotient, _ in allocated]
    ranked = sorted(range(len(allocated)), key=lambda index: (-allocated[index][1], index))
    for index in ranked[:size - sum(counts)]:
        counts[index] += 1
    return counts


def build_area_sample(register: dict, dataset_sha256: str, size: int) -> dict:
    """Persist ordered anonymous ID ranges, stratified by available aggregate controls."""
    if not 1 <= size <= register["source_population"]:
        raise ValueError("Synthetic sample size must be between one and the source resident total")
    counts = _allocate([area["population"] for area in register["areas"]], size)
    if not all(counts):
        raise ValueError("Requested size leaves one or more areas unrepresented. Increase the sample size.")
    cells_by_area = {}
    for cell in register.get("demographic_cells", []):
        cells_by_area.setdefault(cell["area_id"], []).append(cell)
    offset = 0
    ranges = []
    omitted_cells = 0
    for area, count in zip(register["areas"], counts):
        cells = cells_by_area.get(area["id"])
        if not cells:
            ranges.append({"area_id": area["id"], "first_id": offset, "count": count})
            offset += count
            continue
        for cell, allocated in zip(cells, _allocate([cell["population"] for cell in cells], count)):
            if not allocated:
                omitted_cells += int(cell["population"] > 0)
                continue
            attributes = {key: cell[key] for key in ("age_band", "sex") if key in cell}
            ranges.append({"area_id": area["id"], "first_id": offset, "count": allocated, **attributes})
            offset += allocated
    sample = {
        "schema_version": 2 if cells_by_area else 1, "dataset_sha256": dataset_sha256,
        "computational_records": size, "allocation": "area_demographic_largest_remainder" if cells_by_area else "area_largest_remainder",
        "ranges": ranges, "unavailable_attributes": register["missing_dimensions"],
    }
    if cells_by_area:
        sample["positive_cells_without_records"] = omitted_cells
    return sample


class PopulationRegisterStore:
    """Write normalized artifacts only. Source uploads and unmapped values are not stored."""

    def __init__(self, directory: Path):
        self.directory = directory

    def put(self, register: dict) -> str:
        payload = json.dumps(register, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")
        digest = hashlib.sha256(payload).hexdigest()
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{digest}.json"
        if not path.exists():
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=self.directory, delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(payload)
                    stream.flush()
                    os.fsync(stream.fileno())
                temporary.replace(path)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        self.get(digest)
        return digest

    def get(self, digest: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("Invalid population dataset identifier")
        payload = (self.directory / f"{digest}.json").read_bytes()
        if hashlib.sha256(payload).hexdigest() != digest:
            raise ValueError("Population register failed integrity verification")
        return json.loads(payload)
