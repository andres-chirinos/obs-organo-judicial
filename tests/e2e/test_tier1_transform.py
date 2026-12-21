"""Tier 1 Feature Coverage Tests — Reconciliation, Normalization & Tidy Datasets (F07-F09).

Strictly opaque-box verification of reconciliation_report.json, structural unpivoting,
anti-drop invariants, and all 15 canonical dataset CSVs + Parquet mirrors.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict

import pytest

from _helpers import (
    BOLIVIA_9_DEPT_NORMS,
    CANONICAL_DATASET_FILES,
    DATASETS_DIR,
    PARQUET_DIR,
    PROCESSED_DIR,
    assert_utf8_no_bom_lf,
    find_col,
    find_count_col,
    find_dept_label_col,
    load_json,
    norm_text,
    parquet_stats,
    parse_int_strict,
    read_csv_strict,
)

pytestmark = pytest.mark.tier1


def _find_year_col(cols: list[str]) -> str:
    col = find_col(
        cols,
        ["gestion", "anio", "ano", "year", "periodo"],
        contains=["gestion", "anio", "year"],
    )
    assert col is not None, f"Could not find year column in {cols}"
    return col


def _find_count_col(cols: list[str]) -> str:
    col = find_count_col(cols)
    assert col is not None, f"Could not find count column in {cols}"
    return col


def _find_dept_col(cols: list[str]) -> str:
    col = find_dept_label_col(cols)
    assert col is not None, f"Could not find department label column in {cols}"
    return col


def _extract_years(rows: list[dict[str, str]], year_col: str) -> set[int]:
    years: set[int] = set()
    for r in rows:
        raw = r[year_col].strip()
        m = re.search(r"\b(20\d{2})\b", raw)
        if m:
            years.add(int(m.group(1)))
    return years


# ===========================================================================
# F07 — Reconciled Hybrid Parsing & Bug Repair (6 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f07_reconciliation_report_exists_utf8_no_bom_lf_valid_json() -> None:
    """data/processed/reconciliation_report.json is UTF-8 no-BOM LF valid JSON dict."""
    rpath = PROCESSED_DIR / "reconciliation_report.json"
    text = assert_utf8_no_bom_lf(rpath)
    data = json.loads(text)
    assert isinstance(data, dict) and len(data) > 0, (
        "reconciliation_report.json must be a non-empty JSON object"
    )


@pytest.mark.tier1
def test_f07_reconciliation_report_documents_all_decimal_thousands_repairs() -> None:
    """reconciliation_report.json documents all 7 confirmed decimal-thousands repairs."""
    report = load_json(PROCESSED_DIR / "reconciliation_report.json")
    blob = json.dumps(report, ensure_ascii=False)
    for repaired_val in ("9220", "1840", "1330", "2540", "1702", "1850", "1178"):
        assert re.search(rf"(?<!\d){repaired_val}(?!\d)", blob), (
            f"reconciliation_report.json missing documented repair for {repaired_val}"
        )


@pytest.mark.tier1
def test_f07_reconciliation_report_documents_st_v1_vs_dashboard_comparison() -> None:
    """reconciliation_report.json compares st/v1 (1183, 2013-2024) vs dashboard (2013-2026)."""
    report = load_json(PROCESSED_DIR / "reconciliation_report.json")
    blob = json.dumps(report, ensure_ascii=False).lower()
    assert "st/v1" in blob or "st_v1" in blob or "microdat" in blob, (
        "reconciliation_report.json missing st/v1 comparison section"
    )
    assert "1183" in blob, "reconciliation_report.json missing st/v1 total 1183"
    assert "2013" in blob and "2024" in blob and "2026" in blob, (
        "reconciliation_report.json missing 2013..2024 / 2026 temporal bounds"
    )


@pytest.mark.tier1
def test_f07_reconciliation_report_documents_st_v1_quarantined_counts() -> None:
    """reconciliation_report.json documents non-zero st/v1 quarantined row/value counts."""
    report = load_json(PROCESSED_DIR / "reconciliation_report.json")
    blob = json.dumps(report, ensure_ascii=False).lower()
    assert any(k in blob for k in ("quarantin", "cuarenten", "1:0", "unmapped")), (
        "reconciliation_report.json missing st/v1 quarantine documentation"
    )
    # Locate a positive integer count associated with quarantine
    found_pos = False

    def _scan(obj: object, in_quarantine_ctx: bool = False) -> None:
        nonlocal found_pos
        if isinstance(obj, dict):
            for k, v in obj.items():
                ctx = in_quarantine_ctx or any(
                    tok in str(k).lower() for tok in ("quarantin", "cuarenten", "unmapped", "shift")
                )
                if ctx and isinstance(v, int) and not isinstance(v, bool) and v > 0:
                    found_pos = True
                if ctx and isinstance(v, list) and len(v) > 0:
                    found_pos = True
                _scan(v, ctx)
        elif isinstance(obj, list):
            for item in obj:
                _scan(item, in_quarantine_ctx)

    _scan(report)
    assert found_pos, "reconciliation_report.json must record quarantine count > 0"


@pytest.mark.tier1
def test_f07_reconciliation_report_documents_excluded_spam_and_broken_pages() -> None:
    """reconciliation_report.json explicitly lists excluded broken/mock pages and spam."""
    report = load_json(PROCESSED_DIR / "reconciliation_report.json")
    blob = json.dumps(report, ensure_ascii=False).lower()
    assert "indicadores-personal-tcp" in blob, (
        "reconciliation_report.json must document exclusion of /indicadores-personal-tcp/"
    )
    assert "indicador-violencia-sexual" in blob, (
        "reconciliation_report.json must document exclusion of /indicador-violencia-sexual/"
    )
    assert "spam" in blob, "reconciliation_report.json must document spam exclusion"


@pytest.mark.tier1
def test_f07_repaired_integer_values_reflected_in_ley348_and_eje_csvs() -> None:
    """Repaired integer values appear in delitos_ley348.csv and capacitaciones_eje.csv."""
    eje_cols, eje_rows = read_csv_strict(DATASETS_DIR / "capacitaciones_eje.csv")
    eje_cnt = _find_count_col(eje_cols)
    eje_vals = {parse_int_strict(r[eje_cnt]) for r in eje_rows if r[eje_cnt].strip()}
    assert 1178 in eje_vals, f"Expected repaired integer 1178 in capacitaciones_eje.csv, got {sorted(eje_vals)[:20]}"

    l348_cols, l348_rows = read_csv_strict(DATASETS_DIR / "delitos_ley348.csv")
    l348_cnt = _find_count_col(l348_cols)
    l348_vals = [parse_int_strict(r[l348_cnt]) for r in l348_rows if r[l348_cnt].strip()]
    assert max(l348_vals) >= 1702, (
        f"Expected repaired Ley 348 integer counts >= 1702, max found: {max(l348_vals)}"
    )


# ===========================================================================
# F08 — Structural Unpivoting, Normalization & Anti-Drop (6 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f08_infanticidios_is_tidy_unpivoted_2014_2026() -> None:
    """infanticidios.csv is tidy (<=15 cols), spans 2014-2026, and covers multiple dimensions."""
    cols, rows = read_csv_strict(DATASETS_DIR / "infanticidios.csv")
    assert len(cols) <= 15, f"infanticidios.csv not unpivoted (found {len(cols)} cols): {cols}"
    assert len(rows) >= 50, f"Expected >=50 tidy rows in infanticidios.csv, got {len(rows)}"
    ycol = _find_year_col(cols)
    years = _extract_years(rows, ycol)
    assert min(years) <= 2014 and max(years) >= 2026, (
        f"Expected infanticidios years 2014..2026, got {sorted(years)}"
    )
    dim_col = find_col(cols, ["dimension", "indicador", "variable", "categoria_tipo", "tabla", "serie"], contains=["dim", "indic", "tipo", "serie"])
    if dim_col:
        dims = {norm_text(r[dim_col]) for r in rows if r[dim_col].strip()}
        assert len(dims) >= 3, f"Expected >=3 unpivoted dimensions in infanticidios.csv, got {dims}"


@pytest.mark.tier1
def test_f08_acoso_politico_is_tidy_unpivoted_with_acobol_and_oep() -> None:
    """acoso_politico.csv is tidy (<=15 cols), covers 2016-2025, distinguishing ACOBOL & OEP."""
    cols, rows = read_csv_strict(DATASETS_DIR / "acoso_politico.csv")
    assert len(cols) <= 15, f"acoso_politico.csv not unpivoted (found {len(cols)} cols): {cols}"
    assert len(rows) >= 20, f"Expected >=20 tidy rows in acoso_politico.csv, got {len(rows)}"
    ycol = _find_year_col(cols)
    years = _extract_years(rows, ycol)
    assert min(years) <= 2016 and max(years) >= 2025, (
        f"Expected acoso_politico years covering 2016..2025, got {sorted(years)}"
    )
    all_text = " ".join(" ".join(r.values()) for r in rows).upper()
    assert "ACOBOL" in all_text, "acoso_politico.csv must distinguish ACOBOL source"
    assert "OEP" in all_text or "TSE" in all_text, (
        "acoso_politico.csv must distinguish OEP/TSE source"
    )


@pytest.mark.tier1
def test_f08_auditorias_juridicas_has_tipo_actuacion_column_and_both_types() -> None:
    """auditorias_juridicas.csv has exact tipo_actuacion column with 2 types, 2021, 9 depts."""
    cols, rows = read_csv_strict(DATASETS_DIR / "auditorias_juridicas.csv")
    assert "tipo_actuacion" in cols, (
        f"auditorias_juridicas.csv missing mandatory 'tipo_actuacion' column: {cols}"
    )
    types = {norm_text(r["tipo_actuacion"]) for r in rows if r["tipo_actuacion"].strip()}
    assert len(types) == 2, f"Expected 2 distinct tipo_actuacion values, got {types}"
    ycol = _find_year_col(cols)
    years = _extract_years(rows, ycol)
    assert 2021 in years, f"Expected year 2021 in auditorias_juridicas.csv, got {years}"
    dcol = _find_dept_col(cols)
    depts = {norm_text(r[dcol]) for r in rows if norm_text(r[dcol]) in BOLIVIA_9_DEPT_NORMS}
    assert depts == BOLIVIA_9_DEPT_NORMS, (
        f"Expected all 9 departments in auditorias_juridicas.csv, missing {BOLIVIA_9_DEPT_NORMS - depts}"
    )


@pytest.mark.tier1
def test_f08_st_v1_microdatos_separated_with_482_rows_and_1183_cases() -> None:
    """feminicidios_microdatos_st.csv preserves exact 482 rows, 1,183 sum, and 2013-2024 span."""
    cols, rows = read_csv_strict(DATASETS_DIR / "feminicidios_microdatos_st.csv")
    assert len(rows) == 482, f"Expected exact 482 rows, got {len(rows)}"
    cnt_col = _find_count_col(cols)
    total = sum(parse_int_strict(r[cnt_col]) for r in rows)
    assert total == 1183, f"Expected exact sum 1,183 cases, got {total}"
    ycol = _find_year_col(cols)
    years = _extract_years(rows, ycol)
    assert min(years) == 2013 and max(years) == 2024, (
        f"Expected st/v1 years strictly 2013..2024, got {sorted(years)}"
    )


@pytest.mark.tier1
def test_f08_feminicidios_series_and_huerfanos_have_distinct_temporal_bounds() -> None:
    """feminicidios_series.csv (2013-2026) and huerfanos_feminicidio.csv (2020-2026) are tidy."""
    f_cols, f_rows = read_csv_strict(DATASETS_DIR / "feminicidios_series.csv")
    h_cols, h_rows = read_csv_strict(DATASETS_DIR / "huerfanos_feminicidio.csv")
    assert len(f_rows) >= 14 and len(h_rows) >= 7
    f_years = _extract_years(f_rows, _find_year_col(f_cols))
    h_years = _extract_years(h_rows, _find_year_col(h_cols))
    assert min(f_years) == 2013 and max(f_years) == 2026, f"Unexpected feminicidios years: {sorted(f_years)}"
    assert min(h_years) == 2020 and max(h_years) == 2026, f"Unexpected huerfanos years: {sorted(h_years)}"


@pytest.mark.tier1
def test_f08_directorio_atencion_normalized_institutions_and_parsed_coords() -> None:
    """directorio_atencion.csv has 132 rows, core institutions, and >=40 valid WGS84 coords."""
    cols, rows = read_csv_strict(DATASETS_DIR / "directorio_atencion.csv")
    assert len(rows) == 132, f"Expected 132 directory rows, got {len(rows)}"
    all_text = " ".join(" ".join(r.values()) for r in rows).upper()
    for inst in ("FELCV", "SEPDAVI", "SEPDEP"):
        assert inst in all_text, f"Expected institution {inst} in directorio_atencion.csv"
    assert "FISCAL" in all_text, "Expected Fiscalías in directorio_atencion.csv"

    lat_col = find_col(cols, ["lat", "latitud", "latitude"], contains=["lat"])
    lon_col = find_col(cols, ["lon", "lng", "longitud", "longitude"], contains=["lon", "lng"])
    assert lat_col and lon_col, f"Expected lat/lon columns in directorio_atencion.csv: {cols}"
    valid_coords = 0
    for r in rows:
        la, lo = r[lat_col].strip(), r[lon_col].strip()
        if la and lo:
            lat_f, lon_f = float(la), float(lo)
            assert -23.5 <= lat_f <= -9.0 and -70.0 <= lon_f <= -57.0, (
                f"Coordinates out of Bolivia bounds: ({lat_f}, {lon_f})"
            )
            valid_coords += 1
    assert valid_coords >= 40, f"Expected >=40 parsed WGS84 coordinates, got {valid_coords}"


# ===========================================================================
# F09 — Processed Tidy Datasets: All 15 Canonical CSVs + Parquet (12 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f09_all_15_canonical_dataset_csvs_exist_and_nonempty() -> None:
    """All 15 canonical dataset CSVs exist in data/processed/datasets/ and are non-empty."""
    for fname in CANONICAL_DATASET_FILES:
        fpath = DATASETS_DIR / fname
        _, rows = read_csv_strict(fpath)
        assert len(rows) > 0, f"Dataset CSV has 0 rows: {fpath}"


@pytest.mark.tier1
def test_f09_all_15_canonical_dataset_parquet_mirrors_exist_and_readable() -> None:
    """All 15 canonical datasets have readable Parquet mirrors in data/processed/parquet/."""
    for fname in CANONICAL_DATASET_FILES:
        pq = PARQUET_DIR / f"{fname[:-4]}.parquet"
        row_count, columns = parquet_stats(pq)
        assert row_count > 0, f"Parquet file has 0 rows: {pq}"
        assert len(columns) > 0, f"Parquet file has 0 columns: {pq}"


@pytest.mark.tier1
def test_f09_trata_y_trafico_9_depts_5_offenses_sum_1279() -> None:
    """trata_y_trafico.csv covers 9 depts x 5 Ley 263 offenses summing to 1,279."""
    cols, rows = read_csv_strict(DATASETS_DIR / "trata_y_trafico.csv")
    dcol = _find_dept_col(cols)
    cnt_col = _find_count_col(cols)
    off_col = find_col(cols, ["delito", "tipo_delito", "delito_raw", "categoria"], contains=["delito", "tipo", "categ"])
    assert off_col is not None, f"Could not find offense column in trata_y_trafico.csv: {cols}"

    dept_rows = [r for r in rows if norm_text(r[dcol]) in BOLIVIA_9_DEPT_NORMS]
    found_depts = {norm_text(r[dcol]) for r in dept_rows}
    assert found_depts == BOLIVIA_9_DEPT_NORMS, (
        f"Expected all 9 departments in trata_y_trafico.csv, missing {BOLIVIA_9_DEPT_NORMS - found_depts}"
    )
    offenses = {norm_text(r[off_col]) for r in dept_rows if r[off_col].strip()}
    for token in ("trata", "pornografia", "proxenetismo", "trafico", "violencia sexual comercial"):
        assert any(token in o for o in offenses), f"Missing Ley 263 offense {token!r} in {offenses}"
    total = sum(parse_int_strict(r[cnt_col]) for r in dept_rows)
    assert total == 1279, f"Expected Trata y Tráfico departmental sum == 1279, got {total}"


@pytest.mark.tier1
def test_f09_delitos_ley348_2013_2026_departments_and_20_to_24_offenses() -> None:
    """delitos_ley348.csv covers 2013-2026, 9 depts, >=19 real offenses (2013-2025) and >=24 (2026)."""
    cols, rows = read_csv_strict(DATASETS_DIR / "delitos_ley348.csv")
    ycol = _find_year_col(cols)
    dcol = _find_dept_col(cols)
    off_col = find_col(cols, ["delito", "delito_raw", "tipo_delito", "categoria"], contains=["delito", "categ"])
    assert off_col is not None, f"Could not find offense column in delitos_ley348.csv: {cols}"

    years = _extract_years(rows, ycol)
    assert years == set(range(2013, 2027)), f"Expected all 14 years 2013..2026, got {sorted(years)}"

    depts = {norm_text(r[dcol]) for r in rows if norm_text(r[dcol]) in BOLIVIA_9_DEPT_NORMS}
    assert depts == BOLIVIA_9_DEPT_NORMS, f"Missing departments in delitos_ley348.csv: {BOLIVIA_9_DEPT_NORMS - depts}"

    off_pre2026 = {
        norm_text(r[off_col])
        for r in rows
        if r[off_col].strip()
        and norm_text(r[off_col]) not in ("total", "todos", "all")
        and re.search(r"\b(201[3-9]|202[0-5])\b", r[ycol])
    }
    off_2026 = {
        norm_text(r[off_col])
        for r in rows
        if r[off_col].strip()
        and norm_text(r[off_col]) not in ("total", "todos", "all")
        and "2026" in r[ycol]
    }
    # Upstream OBS 2013-2025 sources (2685_Delitos-348-por-departamento-ok.xlsx and
    # ley348_charts.json) contain 19 real non-empty offenses plus 1 trailing empty '' chart slot.
    assert len(off_pre2026) >= 19, f"Expected >=19 Ley 348 offenses in 2013-2025, got {len(off_pre2026)}"
    assert len(off_2026) >= 24, f"Expected >=24 Ley 348 offenses in 2026, got {len(off_2026)}"


@pytest.mark.tier1
def test_f09_personal_tcp_2022_14_cargos_by_sex() -> None:
    """personal_tcp.csv reports 2022 data across >=14 cargos broken down by sex."""
    cols, rows = read_csv_strict(DATASETS_DIR / "personal_tcp.csv")
    ycol = _find_year_col(cols)
    years = _extract_years(rows, ycol)
    assert years == {2022}, f"Expected year 2022 in personal_tcp.csv, got {sorted(years)}"
    cargo_col = find_col(cols, ["cargo", "cargo_raw", "puesto", "categoria"], contains=["cargo", "puesto"])
    assert cargo_col is not None, f"Could not find cargo column in personal_tcp.csv: {cols}"
    cargos = {
        norm_text(r[cargo_col])
        for r in rows
        if r[cargo_col].strip() and norm_text(r[cargo_col]) not in ("total", "total general")
    }
    assert len(cargos) >= 14, f"Expected >=14 distinct TCP cargos, got {len(cargos)}: {cargos}"
    text_all = " ".join(cols + [v for r in rows for v in r.values()]).lower()
    assert ("mujer" in text_all or "femen" in text_all or "sexo" in text_all) and (
        "hombre" in text_all or "varon" in text_all or "mascul" in text_all or "sexo" in text_all
    ), "personal_tcp.csv must preserve sex breakdown"


@pytest.mark.tier1
def test_f09_capacitaciones_eje_2016_2021_judicial_ranks() -> None:
    """capacitaciones_eje.csv spans 2016-2021 across judicial ranks."""
    cols, rows = read_csv_strict(DATASETS_DIR / "capacitaciones_eje.csv")
    ycol = _find_year_col(cols)
    years = _extract_years(rows, ycol)
    assert set(range(2016, 2022)).issubset(years), (
        f"Expected years 2016..2021 in capacitaciones_eje.csv, got {sorted(years)}"
    )
    all_text = norm_text(" ".join(" ".join(r.values()) for r in rows))
    for rank in ("juec", "vocal", "magistrad"):
        assert rank in all_text, f"Expected judicial rank {rank!r} in capacitaciones_eje.csv"


@pytest.mark.tier1
def test_f09_biblioteca_juridica_1250_records_exact_library_counts() -> None:
    """biblioteca_juridica.csv has exact 1,250 rows across the 4 libraries."""
    cols, rows = read_csv_strict(DATASETS_DIR / "biblioteca_juridica.csv")
    assert len(rows) == 1250, f"Expected 1,250 rows in biblioteca_juridica.csv, got {len(rows)}"
    lib_col = find_col(
        cols,
        ["biblioteca", "tipo_biblioteca", "coleccion", "library", "categoria", "tipo"],
        contains=["bibliot", "colec", "librar", "tipo"],
    )
    assert lib_col is not None, f"Could not find library column in biblioteca_juridica.csv: {cols}"
    counts: dict[str, int] = defaultdict(int)
    for r in rows:
        counts[norm_text(r[lib_col])] += 1
    assert sorted(counts.values()) == sorted([439, 690, 51, 70]), (
        f"Expected exact 4-library counts [51, 70, 439, 690], got {dict(counts)}"
    )


@pytest.mark.tier1
def test_f09_concurso_sentencias_38_records_with_materias_and_urls() -> None:
    """concurso_sentencias.csv has exact 38 rows, legal materias, and document URLs."""
    cols, rows = read_csv_strict(DATASETS_DIR / "concurso_sentencias.csv")
    assert len(rows) == 38, f"Expected 38 rows in concurso_sentencias.csv, got {len(rows)}"
    all_text = norm_text(" ".join(" ".join(r.values()) for r in rows))
    for mat in ("penal", "civil", "familiar", "agroambiental", "constitucional", "laboral"):
        assert mat in all_text, f"Expected materia {mat!r} in concurso_sentencias.csv"
    url_col = find_col(cols, ["pdf_url", "url_pdf", "url", "enlace", "documento_url"], contains=["url", "pdf", "enlace"])
    assert url_col is not None, f"Missing URL column in concurso_sentencias.csv: {cols}"
    nonempty_urls = [r[url_col].strip() for r in rows if r[url_col].strip()]
    assert len(nonempty_urls) >= 30, f"Expected >=30 document URLs, found {len(nonempty_urls)}"


@pytest.mark.tier1
def test_f09_jurisprudencia_tsj_tcp_1238_records_105_tsj_1133_tcp() -> None:
    """jurisprudencia_tsj_tcp.csv has 1,238 records (105 TSJ, 1,133 TCP), 2021-2026, PDF URLs."""
    cols, rows = read_csv_strict(DATASETS_DIR / "jurisprudencia_tsj_tcp.csv")
    assert len(rows) == 1238, f"Expected 1,238 rows in jurisprudencia_tsj_tcp.csv, got {len(rows)}"
    inst_col = find_col(cols, ["institucion", "tribunal", "organo", "institution"], contains=["instit", "tribun", "organo"])
    assert inst_col is not None, f"Missing institution column in jurisprudencia_tsj_tcp.csv: {cols}"
    tsj_cnt = sum(1 for r in rows if "tsj" in norm_text(r[inst_col]) or "supremo" in norm_text(r[inst_col]))
    tcp_cnt = sum(1 for r in rows if "tcp" in norm_text(r[inst_col]) or "constitucional" in norm_text(r[inst_col]))
    assert tsj_cnt == 105, f"Expected 105 TSJ judgments, got {tsj_cnt}"
    assert tcp_cnt == 1133, f"Expected 1,133 TCP judgments, got {tcp_cnt}"

    url_col = find_col(cols, ["pdf_url", "url_pdf", "url"], contains=["url", "pdf"])
    assert url_col is not None, f"Missing PDF URL column: {cols}"
    assert all(r[url_col].strip().lower().endswith(".pdf") for r in rows), (
        "Every row in jurisprudencia_tsj_tcp.csv must have a direct .pdf URL"
    )


@pytest.mark.tier1
def test_f09_publicaciones_dlp_228_records_with_urls() -> None:
    """publicaciones_dlp.csv has exact 228 records with non-empty titles and OBS URLs."""
    cols, rows = read_csv_strict(DATASETS_DIR / "publicaciones_dlp.csv")
    assert len(rows) == 228, f"Expected 228 rows in publicaciones_dlp.csv, got {len(rows)}"
    title_col = find_col(cols, ["titulo", "title", "nombre"], contains=["titul", "title", "nombr"])
    url_col = find_col(cols, ["url", "page_url", "documento_url", "pdf_url", "enlace"], contains=["url", "enlace"])
    assert title_col and url_col, f"Expected title & url columns in publicaciones_dlp.csv: {cols}"
    assert all(r[title_col].strip() for r in rows), "Blank title found in publicaciones_dlp.csv"
    assert all(
        r[url_col].strip().startswith("https://obs.organojudicial.gob.bo/") for r in rows
    ), "All publicaciones_dlp.csv URLs must point to https://obs.organojudicial.gob.bo/"


@pytest.mark.tier1
def test_f09_directorio_atencion_132_records_covering_all_9_departments() -> None:
    """directorio_atencion.csv has 132 rows covering all 9 Bolivian departments."""
    cols, rows = read_csv_strict(DATASETS_DIR / "directorio_atencion.csv")
    assert len(rows) == 132, f"Expected 132 rows in directorio_atencion.csv, got {len(rows)}"
    dcol = _find_dept_col(cols)
    found = {norm_text(r[dcol]) for r in rows if norm_text(r[dcol]) in BOLIVIA_9_DEPT_NORMS}
    assert found == BOLIVIA_9_DEPT_NORMS, (
        f"directorio_atencion.csv missing departments: {BOLIVIA_9_DEPT_NORMS - found}"
    )


@pytest.mark.tier1
def test_f09_feminicidios_series_covers_all_14_years_2013_2026() -> None:
    """feminicidios_series.csv covers 2013-2026 and reflects published 2024/2025/2026 counts (86/81/87)."""
    cols, rows = read_csv_strict(DATASETS_DIR / "feminicidios_series.csv")
    ycol = _find_year_col(cols)
    cnt_col = _find_count_col(cols)
    years = _extract_years(rows, ycol)
    assert years == set(range(2013, 2027)), f"Expected 2013..2026, got {sorted(years)}"

    # Verify published 2024=86, 2025=81, 2026=87 either as direct annual totals or per-dimension sums
    dim_col = find_col(
        cols,
        ["dimension", "indicador", "desagregacion", "serie", "tipo_serie", "tabla"],
        contains=["dim", "indic", "desag", "serie", "tabla"],
    )
    for yr, expected in ((2024, 86), (2025, 81), (2026, 87)):
        yr_rows = [r for r in rows if str(yr) in r[ycol]]
        direct_vals = {parse_int_strict(r[cnt_col]) for r in yr_rows if r[cnt_col].strip()}
        matched = expected in direct_vals
        if not matched and dim_col:
            by_dim: dict[str, int] = defaultdict(int)
            for r in yr_rows:
                if r[cnt_col].strip():
                    by_dim[norm_text(r[dim_col])] += parse_int_strict(r[cnt_col])
            matched = expected in by_dim.values()
        if not matched:
            dcol = find_dept_label_col(cols) or find_col(
                cols,
                ["categoria", "valor_dimension", "etiqueta"],
                contains=["categ", "valor_dim", "etiquet"],
            )
            if dcol:
                dept_sum = sum(
                    parse_int_strict(r[cnt_col])
                    for r in yr_rows
                    if norm_text(r[dcol]) in BOLIVIA_9_DEPT_NORMS and r[cnt_col].strip()
                )
                matched = dept_sum == expected
        assert matched, (
            f"feminicidios_series.csv did not reflect published {yr} total={expected} "
            f"(direct values: {sorted(direct_vals)[:15]})"
        )
