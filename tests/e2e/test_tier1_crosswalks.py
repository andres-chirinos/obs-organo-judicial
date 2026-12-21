"""Tier 1 Feature Coverage Tests — Classifications & Crosswalks (F10-F11).

Strictly opaque-box verification of all 11 controlled local Classification CSVs
and all 8 standalone XKOS Crosswalk CSVs (plus Parquet mirrors and reference alignment).
"""

from __future__ import annotations

import pytest

from _helpers import (
    CANONICAL_CLASSIFICATION_FILES,
    CANONICAL_CROSSWALK_FILES,
    CLASSIFICATION_SCHEMA_COLS,
    CLASSIFICATIONS_DIR,
    CROSSWALK_REQUIRED_COLS,
    CROSSWALKS_DIR,
    INE_DEPT_CODES,
    PARQUET_DIR,
    find_ref_csv,
    norm_text,
    parquet_stats,
    parse_iso_date,
    read_csv_rows,
    read_csv_strict,
)

pytestmark = pytest.mark.tier1


# ===========================================================================
# F10 — Controlled Local Classification Tables (6 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f10_all_11_canonical_classification_csvs_exist() -> None:
    """All 11 canonical Classification CSVs exist in data/processed/classifications/."""
    missing = [f for f in CANONICAL_CLASSIFICATION_FILES if not (CLASSIFICATIONS_DIR / f).is_file()]
    assert not missing, f"Missing canonical classification CSVs: {missing}"


@pytest.mark.tier1
def test_f10_all_classifications_match_exact_6_column_schema() -> None:
    """Every Classification CSV matches exact 6-column schema with >=3 rows."""
    for fname in CANONICAL_CLASSIFICATION_FILES:
        cols, rows = read_csv_strict(CLASSIFICATIONS_DIR / fname)
        assert cols == CLASSIFICATION_SCHEMA_COLS, (
            f"Classification {fname} schema mismatch: got {cols}, expected {CLASSIFICATION_SCHEMA_COLS}"
        )
        assert len(rows) >= 3, f"Classification {fname} has too few rows: {len(rows)}"


@pytest.mark.tier1
def test_f10_all_11_classifications_have_parquet_mirrors_with_row_parity() -> None:
    """All 11 Classifications have DuckDB-readable Parquet mirrors with exact row parity."""
    for fname in CANONICAL_CLASSIFICATION_FILES:
        _, rows = read_csv_strict(CLASSIFICATIONS_DIR / fname)
        pq_path = PARQUET_DIR / f"{fname[:-4]}.parquet"
        pq_rows, pq_cols = parquet_stats(pq_path)
        assert pq_rows == len(rows), (
            f"Parquet row mismatch for {fname}: csv={len(rows)} vs parquet={pq_rows}"
        )
        assert pq_cols == CLASSIFICATION_SCHEMA_COLS, (
            f"Parquet column mismatch for {fname}: {pq_cols}"
        )


@pytest.mark.tier1
def test_f10_delitos_genero_covers_feminicidio_infanticidio_ley348_ley263_ley243() -> None:
    """delitos_genero.csv contains >=25 distinct codes covering all 5 core gender-law domains."""
    _, rows = read_csv_strict(CLASSIFICATIONS_DIR / "delitos_genero.csv")
    codes = {r["code"].strip() for r in rows if r["code"].strip()}
    assert len(codes) >= 25, f"Expected >=25 codes in delitos_genero.csv, got {len(codes)}"
    blob = norm_text(" ".join(f"{r['code']} {r['label']} {r['notes']}" for r in rows))
    for tok in ("feminicidio", "infanticidio", "violencia familiar", "trata", "pornografia", "proxenetismo", "acoso politico"):
        assert tok in blob, f"Expected crime concept {tok!r} in delitos_genero.csv"


@pytest.mark.tier1
def test_f10_procedural_demographic_and_political_classifications_populated() -> None:
    """Procedural, demographic, and political classifications meet domain cardinality floors."""
    min_counts = {
        "estados_causa_judicial.csv": 8,
        "causas_muerte_violenta.csv": 8,
        "relacion_agresor.csv": 8,
        "rangos_etarios.csv": 6,
        "cargos_autoridad_electa.csv": 5,
        "causas_acoso_politico.csv": 5,
        "cargos_tcp.csv": 14,
    }
    for fname, min_rows in min_counts.items():
        _, rows = read_csv_strict(CLASSIFICATIONS_DIR / fname)
        assert len(rows) >= min_rows, (
            f"Expected >={min_rows} rows in {fname}, got {len(rows)}"
        )

    _, age_rows = read_csv_strict(CLASSIFICATIONS_DIR / "rangos_etarios.csv")
    age_blob = norm_text(" ".join(f"{r['code']} {r['label']}" for r in age_rows))
    assert any(tok in age_blob for tok in ("0", "nino", "infantil", "menor", "0_2", "0-2", "00_17")), (
        "rangos_etarios.csv must include pediatric age bands"
    )


@pytest.mark.tier1
def test_f10_legal_institutional_classifications_populated() -> None:
    """Legal and institutional classifications cover required judicial bodies, materias, and DDHH."""
    _, inst_rows = read_csv_strict(CLASSIFICATIONS_DIR / "instituciones_judiciales.csv")
    inst_blob = norm_text(" ".join(f"{r['code']} {r['label']} {r['notes']}" for r in inst_rows))
    for tok in ("tsj", "tcp", "eje", "felcv", "sepdavi", "sepdep", "fiscal", "acobol", "oep"):
        assert tok in inst_blob, f"Expected institution {tok!r} in instituciones_judiciales.csv"

    _, mat_rows = read_csv_strict(CLASSIFICATIONS_DIR / "materias_juridicas.csv")
    mat_blob = norm_text(" ".join(f"{r['code']} {r['label']}" for r in mat_rows))
    for tok in ("penal", "civil", "familiar", "constitucional", "laboral", "agroambiental"):
        assert tok in mat_blob, f"Expected materia {tok!r} in materias_juridicas.csv"

    _, ddhh_rows = read_csv_strict(CLASSIFICATIONS_DIR / "sistemas_ddhh.csv")
    ddhh_blob = norm_text(" ".join(f"{r['code']} {r['label']} {r['notes']}" for r in ddhh_rows))
    for tok in ("universal", "interamericano", "cedaw"):
        assert tok in ddhh_blob, f"Expected DDHH system/treaty {tok!r} in sistemas_ddhh.csv"


# ===========================================================================
# F11 — Standalone XKOS Crosswalk CSVs (8 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f11_all_8_canonical_crosswalk_csvs_exist_with_parquet_mirrors() -> None:
    """All 8 canonical Crosswalk CSVs exist with DuckDB-readable Parquet mirrors."""
    for fname in CANONICAL_CROSSWALK_FILES:
        _, rows = read_csv_strict(CROSSWALKS_DIR / fname)
        assert len(rows) > 0, f"Crosswalk {fname} has 0 rows"
        pq_path = PARQUET_DIR / f"{fname[:-4]}.parquet"
        pq_rows, _ = parquet_stats(pq_path)
        assert pq_rows == len(rows), (
            f"Parquet row mismatch for {fname}: csv={len(rows)} vs parquet={pq_rows}"
        )


@pytest.mark.tier1
def test_f11_all_8_crosswalks_match_required_6_column_schema() -> None:
    """Every Crosswalk CSV matches required 6-column schema (or 6 + optional empty weight)."""
    for fname in CANONICAL_CROSSWALK_FILES:
        cols, rows = read_csv_strict(CROSSWALKS_DIR / fname)
        assert len(rows) > 0, f"Crosswalk {fname} has 0 rows"
        allowed = (CROSSWALK_REQUIRED_COLS, CROSSWALK_REQUIRED_COLS + ["weight"])
        assert cols in allowed or set(CROSSWALK_REQUIRED_COLS).issubset(set(cols)), (
            f"Crosswalk {fname} missing required columns {CROSSWALK_REQUIRED_COLS}: got {cols}"
        )
        assert set(cols) <= set(CROSSWALK_REQUIRED_COLS + ["weight"]), (
            f"Crosswalk {fname} has unexpected columns: {cols}"
        )


@pytest.mark.tier1
def test_f11_obs_departamentos_crosswalk_covers_all_9_ine_codes() -> None:
    """obs_departamentos_a_ine_dpa.csv covers exact INE codes 01..09 and includes N:1 variants."""
    _, rows = read_csv_strict(CROSSWALKS_DIR / "obs_departamentos_a_ine_dpa.csv")
    targets = {r["target_code"].strip() for r in rows if r["target_code"].strip()}
    assert targets == INE_DEPT_CODES, (
        f"Expected target_code set 01..09, got {sorted(targets)}"
    )
    has_n1 = any(r["cardinality"].strip() == "N:1" for r in rows)
    assert has_n1, "Expected N:1 spelling/accent variant mappings in obs_departamentos_a_ine_dpa.csv"


@pytest.mark.tier1
def test_f11_obs_municipios_crosswalk_targets_valid_ine_dpa_municipios() -> None:
    """100% of non-empty targets in obs_municipios_a_ine_dpa.csv exist in ine-dpa municipios.csv."""
    ref_cols, ref_rows = read_csv_rows(find_ref_csv("municipios.csv"), strict_encoding=False)
    code_col = "codigo_ine" if "codigo_ine" in ref_cols else ref_cols[0]
    valid_munis = {r[code_col].strip() for r in ref_rows if r[code_col].strip()}

    _, rows = read_csv_strict(CROSSWALKS_DIR / "obs_municipios_a_ine_dpa.csv")
    targets = {r["target_code"].strip() for r in rows if r["target_code"].strip()}
    unknown = targets - valid_munis
    assert not unknown, f"Invalid ine-dpa municipio targets in crosswalk: {sorted(unknown)[:20]}"
    assert len(targets) >= 40, f"Expected >=40 distinct mapped municipalities, got {len(targets)}"


@pytest.mark.tier1
def test_f11_obs_delitos_crosswalk_targets_valid_obscd_dim_delitos() -> None:
    """100% of non-empty targets in obs_delitos_a_obscd.csv exist in obscd dim_delitos.csv."""
    ref_cols, ref_rows = read_csv_rows(find_ref_csv("dim_delitos.csv"), strict_encoding=False)
    code_col = "delito_concepto_id" if "delito_concepto_id" in ref_cols else ref_cols[0]
    valid_delitos = {r[code_col].strip() for r in ref_rows if r[code_col].strip()}

    _, rows = read_csv_strict(CROSSWALKS_DIR / "obs_delitos_a_obscd.csv")
    targets = {r["target_code"].strip() for r in rows if r["target_code"].strip()}
    unknown = targets - valid_delitos
    assert not unknown, f"Invalid obscd dim_delitos targets: {sorted(unknown)}"
    for req in (
        "DELITO:FEMINICIDIO",
        "DELITO:INFANTICIDIO",
        "DELITO:PORNOGRAFIA",
        "DELITO:PROXENETISMO",
        "DELITO:TRAFICO_DE_PERSONAS",
    ):
        assert req in targets, f"Expected {req!r} in obs_delitos_a_obscd.csv targets"
    assert any(r["cardinality"].strip() == "1:0" for r in rows), (
        "Expected >=1 explicit 1:0 row for OBS-exclusive crimes in obs_delitos_a_obscd.csv"
    )


@pytest.mark.tier1
def test_f11_ley348_2013_2025_a_2026_crosswalk_bridges_taxonomy_expansion() -> None:
    """obs_ley348_2013_2025_a_2026.csv has >=20 rows with valid ISO valid_from dates."""
    _, rows = read_csv_strict(CROSSWALKS_DIR / "obs_ley348_2013_2025_a_2026.csv")
    assert len(rows) >= 20, (
        f"Expected >=20 correspondence rows in obs_ley348_2013_2025_a_2026.csv, got {len(rows)}"
    )
    for r in rows:
        parse_iso_date(r["valid_from"])


@pytest.mark.tier1
def test_f11_relacion_and_edad_crosswalks_target_valid_obscd_dim_demografia() -> None:
    """obs_relacion_agresor_a_obscd and obs_edad_a_obscd targets exist in obscd dim_demografia."""
    ref_cols, ref_rows = read_csv_rows(find_ref_csv("dim_demografia.csv"), strict_encoding=False)
    code_col = "demografia_concepto_id" if "demografia_concepto_id" in ref_cols else ref_cols[0]
    valid_dem = {r[code_col].strip() for r in ref_rows if r[code_col].strip()}

    _, rel_rows = read_csv_strict(CROSSWALKS_DIR / "obs_relacion_agresor_a_obscd.csv")
    rel_targets = {r["target_code"].strip() for r in rel_rows if r["target_code"].strip()}
    assert rel_targets, "obs_relacion_agresor_a_obscd.csv has no non-empty targets"
    assert not (rel_targets - valid_dem), f"Invalid REL targets: {sorted(rel_targets - valid_dem)}"
    assert all(t.startswith("REL:") for t in rel_targets), f"Non-REL targets found: {rel_targets}"

    _, edad_rows = read_csv_strict(CROSSWALKS_DIR / "obs_edad_a_obscd.csv")
    edad_targets = {r["target_code"].strip() for r in edad_rows if r["target_code"].strip()}
    assert edad_targets, "obs_edad_a_obscd.csv has no non-empty targets"
    assert not (edad_targets - valid_dem), f"Invalid EDAD targets: {sorted(edad_targets - valid_dem)}"
    assert all(t.startswith("EDAD:") for t in edad_targets), f"Non-EDAD targets found: {edad_targets}"
    assert any(
        r["target_code"].strip() == "EDAD:00_17" and r["cardinality"].strip() in {"N:1", "1:1"}
        for r in edad_rows
    ), "obs_edad_a_obscd.csv must roll up pediatric age bands into EDAD:00_17"


@pytest.mark.tier1
def test_f11_estados_and_causa_muerte_crosswalks_target_local_classifications() -> None:
    """Internal canonical crosswalk targets exist 100% in local Classification CSVs."""
    _, est_cls = read_csv_strict(CLASSIFICATIONS_DIR / "estados_causa_judicial.csv")
    valid_est = {r["code"].strip() for r in est_cls if r["code"].strip()}
    _, est_cw = read_csv_strict(CROSSWALKS_DIR / "obs_estados_causa_canonico.csv")
    est_targets = {r["target_code"].strip() for r in est_cw if r["target_code"].strip()}
    assert est_targets, "obs_estados_causa_canonico.csv has no non-empty targets"
    assert not (est_targets - valid_est), (
        f"Invalid estados_causa_judicial targets: {sorted(est_targets - valid_est)}"
    )

    _, cau_cls = read_csv_strict(CLASSIFICATIONS_DIR / "causas_muerte_violenta.csv")
    valid_cau = {r["code"].strip() for r in cau_cls if r["code"].strip()}
    _, cau_cw = read_csv_strict(CROSSWALKS_DIR / "obs_causa_muerte_canonico.csv")
    cau_targets = {r["target_code"].strip() for r in cau_cw if r["target_code"].strip()}
    assert cau_targets, "obs_causa_muerte_canonico.csv has no non-empty targets"
    assert not (cau_targets - valid_cau), (
        f"Invalid causas_muerte_violenta targets: {sorted(cau_targets - valid_cau)}"
    )
