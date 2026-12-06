"""Tests for population-weighted reciprocal POLYMOD London contact matrix."""

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.derive_polymod_london_reciprocal import (
    AGE_PATH,
    AREAS_PATH,
    BANDS,
    LAYERS,
    OUT_CSV_PATH,
    OUT_META_PATH,
    RAW_POLYMOD_PATH,
    compute_london_age_shares,
    reciprocity_residuals,
)

RAW_EXPECTED_SHA256 = "a7a9040a5ba2114c6b945cf82ab8a89268d952d26479651317a610e2e5d3b341"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_raw_polymod_unmutated():
    """Original raw source-derived POLYMOD GB CSV must remain untouched."""
    assert _sha256(RAW_POLYMOD_PATH) == RAW_EXPECTED_SHA256
    raw_df = pd.read_csv(RAW_POLYMOD_PATH)
    assert set(raw_df["status"].unique()) == {"real"}


def test_derived_reciprocity_per_setting_and_combined():
    """Derived London matrix must satisfy population-weighted reciprocity per layer and combined."""
    df = pd.read_csv(OUT_CSV_PATH)
    _, shares_dict, _ = compute_london_age_shares(AGE_PATH, AREAS_PATH)
    N = np.array([shares_dict[b] for b in BANDS], dtype=np.float64)

    assert np.all(df["contacts_per_day"].to_numpy() >= 0.0)
    assert set(df["status"].unique()) == {"derived"}

    combined = np.zeros((4, 4), dtype=np.float64)
    for layer in LAYERS:
        mat = (
            df[df["layer"] == layer]
            .pivot(index="age_band_i", columns="age_band_j", values="contacts_per_day")
            .loc[BANDS, BANDS]
            .to_numpy(dtype=np.float64)
        )
        res = reciprocity_residuals(mat, N)
        assert res["abs_flux_max"] < 1e-7, f"{layer} abs_flux_max too large: {res}"
        assert res["rel_flux_max"] < 1e-6, f"{layer} rel_flux_max too large: {res}"
        combined += mat

    comb_res = reciprocity_residuals(combined, N)
    assert comb_res["abs_flux_max"] < 1e-7
    assert comb_res["rel_flux_max"] < 1e-6


def test_provenance_metadata_and_reproducibility():
    """Metadata JSON must match input/output SHA-256 hashes and reproduce exact matrix."""
    meta = json.loads(OUT_META_PATH.read_text(encoding="utf-8"))
    assert meta["status"] == "DERIVED"
    assert meta["inputs"]["raw_polymod_sha256"] == _sha256(RAW_POLYMOD_PATH)
    assert meta["inputs"]["london_age_structure_sha256"] == _sha256(AGE_PATH)
    assert meta["inputs"]["london_areas_sha256"] == _sha256(AREAS_PATH)
    assert meta["output"]["derived_sha256"] == _sha256(OUT_CSV_PATH)

    # Verify reproducibility of flux averaging from raw + London shares
    raw_df = pd.read_csv(RAW_POLYMOD_PATH)
    der_df = pd.read_csv(OUT_CSV_PATH)
    _, shares_dict, _ = compute_london_age_shares(AGE_PATH, AREAS_PATH)
    N = np.array([shares_dict[b] for b in BANDS], dtype=np.float64)

    for layer in LAYERS:
        C_raw = (
            raw_df[raw_df["layer"] == layer]
            .pivot(index="age_band_i", columns="age_band_j", values="contacts_per_day")
            .loc[BANDS, BANDS]
            .to_numpy(dtype=np.float64)
        )
        C_der = (
            der_df[der_df["layer"] == layer]
            .pivot(index="age_band_i", columns="age_band_j", values="contacts_per_day")
            .loc[BANDS, BANDS]
            .to_numpy(dtype=np.float64)
        )
        F = N[:, None] * C_raw
        expected = np.round((0.5 * (F + F.T)) / N[:, None], 8)
        np.testing.assert_allclose(C_der, expected, atol=1e-8)
