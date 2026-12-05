"""Derive a population-weighted reciprocal Greater London contact matrix from POLYMOD GB.

Reads:
  - evidence/raw/polymod/polymod_gb_contacts_by_layer.csv (raw source-derived, untouched)
  - regions/reference_london/age_structure.csv (ONS Mid-2020)
  - regions/reference_london/areas.csv (ONS Mid-2020)

Writes:
  - evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv (status='derived')
  - evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal_metadata.json
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

BANDS = ["0-4", "5-17", "18-64", "65+"]
LAYERS = ["home", "school", "work", "community"]

RAW_POLYMOD_PATH = Path("evidence/raw/polymod/polymod_gb_contacts_by_layer.csv")
AGE_PATH = Path("regions/reference_london/age_structure.csv")
AREAS_PATH = Path("regions/reference_london/areas.csv")
OUT_CSV_PATH = Path("evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal.csv")
OUT_META_PATH = Path("evidence/raw/polymod/polymod_gb_contacts_by_layer_london_reciprocal_metadata.json")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compute_london_age_shares(age_path: Path, areas_path: Path) -> tuple[dict[str, float], dict[str, float], float]:
    age = pd.read_csv(age_path)
    areas = pd.read_csv(areas_path)
    merged = age.merge(areas[["area_id", "population"]], on="area_id", how="left")
    merged["band_pop"] = merged["share"] * merged["population"]
    pop_by_band = merged.groupby("age_band")["band_pop"].sum().reindex(BANDS)
    total_pop = float(pop_by_band.sum())
    shares = (pop_by_band / total_pop).to_dict()
    return {k: float(v) for k, v in pop_by_band.items()}, {k: float(v) for k, v in shares.items()}, total_pop


def reciprocity_residuals(mat: np.ndarray, shares: np.ndarray) -> dict[str, float]:
    flux = shares[:, None] * mat
    abs_diff = np.abs(flux - flux.T)
    denom = np.maximum(flux, flux.T)
    rel_diff = np.divide(abs_diff, denom, out=np.zeros_like(abs_diff), where=denom > 0.0)
    iu = np.triu_indices(len(BANDS), k=1)
    return {
        "abs_flux_mean": float(abs_diff[iu].mean()),
        "abs_flux_max": float(abs_diff[iu].max()),
        "rel_flux_mean": float(rel_diff[iu].mean()),
        "rel_flux_max": float(rel_diff[iu].max()),
    }


def main() -> None:
    raw_df = pd.read_csv(RAW_POLYMOD_PATH)
    pop_by_band, shares_dict, total_pop = compute_london_age_shares(AGE_PATH, AREAS_PATH)
    N = np.array([shares_dict[b] for b in BANDS], dtype=np.float64)

    raw_sha = sha256_file(RAW_POLYMOD_PATH)
    age_sha = sha256_file(AGE_PATH)
    areas_sha = sha256_file(AREAS_PATH)

    rows = []
    before_matrices: dict[str, np.ndarray] = {}
    after_matrices: dict[str, np.ndarray] = {}
    layer_metrics: dict[str, dict] = {}
    rel_changes: list[dict] = []

    source_desc = (
        f"Derived via population-weighted arithmetic flux averaging from Mossong et al. (2008) "
        f"POLYMOD GB (SHA-256: {raw_sha[:16]}) and ONS Mid-2020 London age shares (SHA-256: {age_sha[:16]})"
    )

    for layer in LAYERS:
        C = (
            raw_df[raw_df["layer"] == layer]
            .pivot(index="age_band_i", columns="age_band_j", values="contacts_per_day")
            .loc[BANDS, BANDS]
            .to_numpy(dtype=np.float64)
        )
        F = N[:, None] * C
        F_sym = 0.5 * (F + F.T)
        C_sym = np.round(F_sym / N[:, None], 8)
        assert np.all(C_sym >= 0.0), f"Negative rate in layer {layer}"

        before_matrices[layer] = C
        after_matrices[layer] = C_sym

        layer_metrics[layer] = {
            "before_row_sums": {b: round(float(C[i].sum()), 6) for i, b in enumerate(BANDS)},
            "after_row_sums": {b: round(float(C_sym[i].sum()), 6) for i, b in enumerate(BANDS)},
            "before_residuals": reciprocity_residuals(C, N),
            "after_residuals": reciprocity_residuals(C_sym, N),
        }

        for i, bi in enumerate(BANDS):
            for j, bj in enumerate(BANDS):
                old_v = float(C[i, j])
                new_v = float(C_sym[i, j])
                rel_chg = (new_v - old_v) / old_v if old_v > 0.0 else (None if new_v == 0.0 else float("inf"))
                rel_changes.append({
                    "layer": layer,
                    "age_band_i": bi,
                    "age_band_j": bj,
                    "raw": round(old_v, 6),
                    "adjusted": round(new_v, 6),
                    "abs_change": round(new_v - old_v, 6),
                    "rel_change": round(rel_chg, 6) if (rel_chg is not None and np.isfinite(rel_chg)) else str(rel_chg),
                })
                rows.append({
                    "layer": layer,
                    "age_band_i": bi,
                    "age_band_j": bj,
                    "contacts_per_day": new_v,
                    "source": source_desc,
                    "status": "derived",
                })

    out_df = pd.DataFrame(rows)
    out_df.to_csv(OUT_CSV_PATH, index=False)
    out_sha = sha256_file(OUT_CSV_PATH)

    C_all_before = sum(before_matrices.values())
    C_all_after = sum(after_matrices.values())
    combined_metrics = {
        "before_row_sums": {b: round(float(C_all_before[i].sum()), 6) for i, b in enumerate(BANDS)},
        "after_row_sums": {b: round(float(C_all_after[i].sum()), 6) for i, b in enumerate(BANDS)},
        "before_residuals": reciprocity_residuals(C_all_before, N),
        "after_residuals": reciprocity_residuals(C_all_after, N),
    }

    metadata = {
        "status": "DERIVED",
        "method": "population_weighted_arithmetic_flux_averaging",
        "formula": "C'_ij = (N_i * C_ij + N_j * C_ji) / (2 * N_i)",
        "tolerance_abs_flux": 1e-7,
        "inputs": {
            "raw_polymod_csv": str(RAW_POLYMOD_PATH).replace("\\", "/"),
            "raw_polymod_sha256": raw_sha,
            "london_age_structure_csv": str(AGE_PATH).replace("\\", "/"),
            "london_age_structure_sha256": age_sha,
            "london_areas_csv": str(AREAS_PATH).replace("\\", "/"),
            "london_areas_sha256": areas_sha,
        },
        "london_population": {
            "total_population": round(total_pop, 2),
            "population_by_band": {k: round(v, 2) for k, v in pop_by_band.items()},
            "shares_by_band": {k: round(v, 8) for k, v in shares_dict.items()},
        },
        "output": {
            "derived_csv": str(OUT_CSV_PATH).replace("\\", "/"),
            "derived_sha256": out_sha,
        },
        "layers": layer_metrics,
        "combined_all_settings": combined_metrics,
        "entry_changes": rel_changes,
    }
    OUT_META_PATH.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print("Derived CSV:", OUT_CSV_PATH, "SHA-256:", out_sha)
    print("Combined after residuals:", combined_metrics["after_residuals"])


if __name__ == "__main__":
    main()
