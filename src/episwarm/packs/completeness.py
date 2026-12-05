"""Region pack completeness inspection and strict pack-ID validation (Phase R6-A)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
import yaml

from episwarm.service.config import (
    BEHAVIOR_DIR,
    DISEASES_DIR,
    REGIONS_DIR,
    SCENARIOS_DIR,
)

REGION_CONTRACT_FILES: List[Tuple[str, str]] = [
    ("region.yaml", "Region metadata, area levels, and provenance"),
    ("areas.csv", "Administrative area IDs, names, and population counts"),
    ("age_structure.csv", "Age-band population distribution"),
    ("contacts.csv", "Age-structured layer contact matrices"),
    ("commute_od.csv", "Origin-destination commuter flows"),
    ("observed_cases.csv", "Empirical surveillance targets for calibration/validation"),
    ("hospitals.csv", "Hospital facility locations and area assignments"),
    ("capacity.csv", "Nominal acute and ICU bed capacities"),
    ("resources.csv", "Generic healthcare resource pools and restock rates"),
    ("venues.csv", "School and workplace venue counts and size distributions"),
    ("comorbidity.csv", "Regional comorbidity prevalence"),
    ("risk_factors.csv", "Population risk-factor distributions"),
    ("sanitation.csv", "Water, drainage, and sanitation modifiers"),
    ("environment.csv", "Household crowding and climate modifiers"),
    ("employment.csv", "Employment rates and sector shares"),
]

_DEGRADATION_NOTES: Dict[str, str] = {
    "capacity.csv": "No capacity.csv: regional acute/ICU bed capacities omitted unless provided in resources.csv.",
    "resources.csv": "No resources.csv: healthcare overflow and unserved-patient allocation disabled.",
    "hospitals.csv": "No hospitals.csv: facility-level routing disabled.",
    "venues.csv": "No venues.csv: fallback synthetic venue sizes used during population build.",
    "employment.csv": "No employment.csv: default employment share used for workplace assignment.",
    "comorbidity.csv": "No comorbidity.csv: regional comorbidity prevalence omitted.",
    "risk_factors.csv": "No risk_factors.csv: vulnerability risk-factor bits default to zero.",
    "sanitation.csv": "No sanitation.csv: sanitation modifiers disabled.",
    "environment.csv": "No environment.csv: household crowding modifiers disabled.",
    "observed_cases.csv": "No observed_cases.csv: run remains UNCALIBRATED against empirical surveillance.",
    "commute_od.csv": "No commute_od.csv: gravity-model commuter flows used.",
    "contacts.csv": "No contacts.csv: default contact matrix used.",
}


def list_valid_pack_ids() -> Dict[str, List[str]]:
    regions = sorted(
        d.name for d in REGIONS_DIR.iterdir()
        if d.is_dir() and (d / "region.yaml").exists()
    ) if REGIONS_DIR.exists() else []
    diseases = sorted(p.stem for p in DISEASES_DIR.glob("*.yaml")) if DISEASES_DIR.exists() else []
    scenarios = sorted(p.stem for p in SCENARIOS_DIR.glob("*.yaml")) if SCENARIOS_DIR.exists() else []
    behaviors = sorted(p.stem for p in BEHAVIOR_DIR.glob("*.yaml")) if BEHAVIOR_DIR.exists() else []
    return {
        "regions": regions,
        "diseases": diseases,
        "scenarios": scenarios,
        "behaviors": behaviors,
    }


def get_region_status(region_dir: Path) -> Tuple[str, bool]:
    """Return (pack_status, is_synthetic) from region.yaml metadata."""
    ry = region_dir / "region.yaml"
    if not ry.exists():
        return "synthetic", True
    try:
        raw = yaml.safe_load(ry.read_text(encoding="utf-8")) or {}
        meta = raw.get("meta", {})
        prov = meta.get("provenance", {})
        gen_status = ""
        if isinstance(prov, dict):
            gen = prov.get("general", {})
            if isinstance(gen, dict):
                gen_status = str(gen.get("status", "")).lower()
        country_iso = str(meta.get("country_iso", "")).upper()
        notes = str(meta.get("notes", "")).lower()
        is_syn = (
            gen_status == "synthetic"
            or country_iso == "SYN"
            or "synthetic" in region_dir.name.lower()
            or "synthetic benchmark" in notes
        )
        if is_syn:
            return "synthetic", True
        if gen_status in ("user_supplied", "sourced", "assumed"):
            return gen_status, False
        return "sourced", False
    except Exception:
        return "assumed", False


def get_region_completeness(region_id: str) -> Optional[Dict[str, Any]]:
    """Inspect a region pack directory and report present files, MISSING files, and degraded features."""
    r_dir = REGIONS_DIR / region_id
    if not r_dir.exists() or not r_dir.is_dir():
        return None

    present: List[str] = []
    missing: List[str] = []
    degraded: List[str] = []
    file_status: Dict[str, str] = {}

    for fname, desc in REGION_CONTRACT_FILES:
        if (r_dir / fname).exists():
            present.append(fname)
            file_status[fname] = "present"
        else:
            missing.append(fname)
            file_status[fname] = "MISSING"
            if fname in _DEGRADATION_NOTES:
                degraded.append(_DEGRADATION_NOTES[fname])

    pack_status, is_syn = get_region_status(r_dir)
    ratio = round(len(present) / float(len(REGION_CONTRACT_FILES)), 3)

    return {
        "region_id": region_id,
        "present_files": present,
        "missing_files": missing,
        "file_status": file_status,
        "completeness_ratio": ratio,
        "degraded_features": degraded,
        "pack_status": pack_status,
        "synthetic": is_syn,
    }
