"""Tier 2 Boundary & Data-Quality Trap Tests — Transform & Tidy Datasets (F07-F09).

Strictly opaque-box verification of decimal-thousands repairs, horizontal subtable
separation, duplicate-header preservation, st/v1 anti-drop retention, spam/mock
exclusion, URL hygiene, UTF-8 no-BOM LF encoding, and CSV<->Parquet parity.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path

import duckdb
import pytest

from _helpers import (
    BOLIVIA_9_DEPT_NORMS,
    CANONICAL_CLASSIFICATION_FILES,
    CANONICAL_CROSSWALK_FILES,
    CANONICAL_DATASET_FILES,
    CLASSIFICATIONS_DIR,
    CROSSWALKS_DIR,
    DATASETS_DIR,
    DEPT_CODE_EXCLUDE_TOKENS,
    PARQUET_DIR,
    PROCESSED_DIR,
    SPAM_RE,
    assert_utf8_no_bom_lf,
    find_col,
    find_count_col,
    find_count_cols,
    find_dept_label_col,
    load_json,
    norm_text,
    parse_int_strict,
    read_csv_strict,
    walk_json_dicts,
)

pytestmark = pytest.mark.tier2

STATISTICAL_DATASETS: tuple[str, ...] = (
    "feminicidios_series.csv",
    "huerfanos_feminicidio.csv",
    "feminicidios_microdatos_st.csv",
    "delitos_ley348.csv",
    "infanticidios.csv",
    "acoso_politico.csv",
    "trata_y_trafico.csv",
    "auditorias_juridicas.csv",
    "capacitaciones_eje.csv",
    "personal_tcp.csv",
)


def _find_year_col(cols: list[str]) -> str:
    col = find_col(cols, ["gestion", "anio", "ano", "year", "periodo"], contains=["gestion", "anio", "year"])
    assert col is not None, f"Could not find year column in {cols}"
    return col


def _find_count_cols(cols: list[str]) -> list[str]:
    return find_count_cols(cols)


# ===========================================================================
# F07 — Hybrid Parsing & Bug Repair Boundaries (8 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f07_ley348_zero_unrepaired_fractional_counts() -> None:
    """Every count cell in delitos_ley348.csv is an exact non-negative integer (no 9.22/1.84/etc.)."""
    cols, rows = read_csv_strict(DATASETS_DIR / "delitos_ley348.csv")
    cnt_col = find_count_col(cols)
    assert cnt_col is not None, f"Count column missing in delitos_ley348.csv: {cols}"
    for idx, r in enumerate(rows, start=2):
        raw = r[cnt_col].strip()
        if raw:
            val = parse_int_strict(raw)
            assert val >= 0, f"Negative count at delitos_ley348.csv:{idx}: {val}"


@pytest.mark.tier2
def test_f07_ley348_all_six_verified_anomalies_repaired() -> None:
    """All 6 Ley 348 anomalies (9220, 1840, 1330, 2540, 1702, 1850) are logged and satisfied in CSV."""
    report = load_json(PROCESSED_DIR / "reconciliation_report.json")
    rblob = json.dumps(report, ensure_ascii=False)
    for expected_val in ("9220", "1840", "1330", "2540", "1702", "1850"):
        assert re.search(rf"(?<!\d){expected_val}(?!\d)", rblob), (
            f"reconciliation_report.json missing Ley 348 anomaly repair {expected_val}"
        )

    cols, rows = read_csv_strict(DATASETS_DIR / "delitos_ley348.csv")
    ycol = _find_year_col(cols)
    dcol = find_dept_label_col(cols)
    ocol = find_col(cols, ["delito", "delito_raw", "tipo_delito"], contains=["delito"])
    cnt_col = find_count_col(cols)
    assert dcol and cnt_col, f"Missing dept/count columns in delitos_ley348.csv: {cols}"

    # Check departmental annual totals against exact upstream ground truth for BOTH OBS tables:
    # wpDataTable 38 (3343_delitos-departamentos.csv / summary charts) vs wpDataTable 5
    # (2685_Delitos-348-por-departamento-ok.xlsx / disaggregated offense charts, which differ
    # upstream by +28 for 2017 La Paz, +13 for 2018 Chuquisaca, and +8 for 2021 Oruro).
    dept_checks = [
        ("2017", "la paz", 9220, 9248),
        ("2018", "chuquisaca", 1840, 1853),
        ("2021", "oruro", 1330, 1338),
        ("2022", "chuquisaca", 2540, 2540),
        ("2020", "beni", 1702, 1702),
    ]
    for yr, dept_norm, chart_repaired, disagg_expected in dept_checks:
        matching = [
            r for r in rows if yr in r[ycol] and norm_text(r[dcol]) == dept_norm and r[cnt_col].strip()
        ]
        assert matching, f"No rows for {dept_norm} {yr} in delitos_ley348.csv"
        vals = [parse_int_strict(r[cnt_col]) for r in matching]
        # Exclude pre-aggregated "total" rows when summing disaggregated offenses
        disagg = [
            parse_int_strict(r[cnt_col])
            for r in matching
            if not ocol or norm_text(r[ocol]) not in ("", "total", "todos", "all", "total general")
        ]
        assert (
            chart_repaired in vals
            or sum(disagg) == disagg_expected
            or sum(vals) in (chart_repaired, disagg_expected)
        ), (
            f"Ley 348 repair mismatch for {dept_norm} {yr}: expected chart_repaired={chart_repaired} "
            f"or disagg_expected={disagg_expected}, max_row={max(vals)}, disagg_sum={sum(disagg)}"
        )
        if disagg_expected != chart_repaired:
            assert re.search(rf"(?<!\d){chart_repaired}(?!\d)", rblob) and re.search(
                rf"(?<!\d){disagg_expected}(?!\d)", rblob
            ), (
                f"reconciliation_report.json must cross-link chart_repaired={chart_repaired} "
                f"and disaggregated reference_sum={disagg_expected} for {dept_norm} {yr}"
            )

    # Check 2014 Violación repaired to 1850
    v2014 = [
        r
        for r in rows
        if "2014" in r[ycol]
        and ocol
        and norm_text(r[ocol]) in ("violacion", "violacion (art. 308)", "violacion art. 308")
        and r[cnt_col].strip()
    ]
    if not v2014 and ocol:
        v2014 = [
            r
            for r in rows
            if "2014" in r[ycol]
            and "violacion" in norm_text(r[ocol])
            and "infante" not in norm_text(r[ocol])
            and "nina" not in norm_text(r[ocol])
            and "agravado" not in norm_text(r[ocol])
            and r[cnt_col].strip()
        ]
    assert v2014, "No 2014 Violación rows found in delitos_ley348.csv"
    v_vals = [parse_int_strict(r[cnt_col]) for r in v2014]
    dept_v_sum = sum(
        parse_int_strict(r[cnt_col]) for r in v2014 if norm_text(r[dcol]) in BOLIVIA_9_DEPT_NORMS
    )
    bolivia_v_vals = [
        parse_int_strict(r[cnt_col]) for r in v2014 if norm_text(r[dcol]) == "bolivia"
    ]
    if bolivia_v_vals:
        assert all(v == 1850 for v in bolivia_v_vals), (
            f"Expected 2014 Bolivia Violación repaired to 1850, got {bolivia_v_vals}"
        )
    assert 1850 in v_vals or dept_v_sum == 1850 or sum(v_vals) == 1850, (
        f"Expected 2014 Violación repaired to 1850, got vals={v_vals}, dept_sum={dept_v_sum}"
    )


@pytest.mark.tier2
def test_f07_eje_spanish_thousands_1178_repaired_zero_fractionals() -> None:
    """capacitaciones_eje.csv repairs Spanish thousands '1.178' -> 1178 with zero floats."""
    cols, rows = read_csv_strict(DATASETS_DIR / "capacitaciones_eje.csv")
    cnt_cols = _find_count_cols(cols)
    assert cnt_cols, f"No numeric count columns detected in capacitaciones_eje.csv: {cols}"
    found_1178 = False
    for r in rows:
        for c in cnt_cols:
            raw = r[c].strip()
            if raw:
                assert "." not in raw and "," not in raw, (
                    f"Unrepaired decimal/thousands separator in capacitaciones_eje.csv ({c}): {raw!r}"
                )
                val = parse_int_strict(raw)
                assert val >= 0
                if val == 1178:
                    found_1178 = True
    assert found_1178, "Expected repaired integer 1178 in capacitaciones_eje.csv"


@pytest.mark.tier2
def test_f07_all_10_statistical_csvs_have_non_negative_integer_counts() -> None:
    """All count columns across all 10 statistical CSVs contain only non-negative integers."""
    for fname in STATISTICAL_DATASETS:
        cols, rows = read_csv_strict(DATASETS_DIR / fname)
        cnt_cols = _find_count_cols(cols)
        assert cnt_cols, f"Could not identify count columns in {fname}: {cols}"
        checked_any = False
        for idx, r in enumerate(rows, start=2):
            for c in cnt_cols:
                raw = r[c].strip()
                if raw == "":
                    continue
                # Some generic 'valor' columns might hold percentages if another column indicates unit
                if norm_text(c) == "valor":
                    unit_col = find_col(cols, ["unidad", "unit", "medida"], contains=["unid", "medid"])
                    if unit_col and any(tok in norm_text(r[unit_col]) for tok in ("porcent", "%", "tasa", "ratio")):
                        continue
                val = parse_int_strict(raw)
                assert val >= 0, f"Negative count in {fname}:{idx} ({c}): {val}"
                checked_any = True
        assert checked_any, f"No integer counts found in {fname}"


@pytest.mark.tier2
def test_f07_reconciliation_report_repair_entries_have_complete_provenance() -> None:
    """Every repair object in reconciliation_report.json documents raw != repaired and provenance."""
    report = load_json(PROCESSED_DIR / "reconciliation_report.json")
    repair_dicts = [
        d
        for d in walk_json_dicts(report)
        if any(k in d for k in ("raw_value", "raw", "valor_raw", "valor_original"))
        and any(k in d for k in ("repaired_value", "repaired", "valor_reparado", "corrected_value"))
    ]
    assert len(repair_dicts) >= 7, (
        f"Expected >=7 structured repair entries with raw/repaired values, found {len(repair_dicts)}"
    )
    for entry in repair_dicts:
        raw_v = entry.get("raw_value", entry.get("raw", entry.get("valor_raw", entry.get("valor_original"))))
        rep_v = entry.get(
            "repaired_value",
            entry.get("repaired", entry.get("valor_reparado", entry.get("corrected_value"))),
        )
        assert str(raw_v) != str(rep_v), f"Repair entry has raw == repaired: {entry}"
        has_basis = any(
            bool(entry.get(k))
            for k in (
                "verification_basis",
                "basis",
                "source",
                "fuente",
                "evidence",
                "reason",
                "method",
                "chart_id",
                "table_id",
            )
        )
        assert has_basis, f"Repair entry missing verification provenance: {entry}"


@pytest.mark.tier2
def test_f07_trata_y_trafico_per_offense_and_department_totals_reconcile_1279() -> None:
    """trata_y_trafico.csv reconciles exact 1,279 total and exact per-offense totals."""
    cols, rows = read_csv_strict(DATASETS_DIR / "trata_y_trafico.csv")
    dcol = find_dept_label_col(cols)
    ocol = find_col(cols, ["delito", "tipo_delito", "delito_raw", "categoria"], contains=["delito", "tipo", "categ"])
    cnt_col = find_count_col(cols)
    assert dcol and ocol and cnt_col, f"Missing dept/offense/count columns in trata_y_trafico.csv: {cols}"

    dept_rows = [r for r in rows if norm_text(r[dcol]) in BOLIVIA_9_DEPT_NORMS]
    assert sum(parse_int_strict(r[cnt_col]) for r in dept_rows) == 1279

    nat_rows = [
        r for r in rows if norm_text(r[dcol]) in ("bolivia", "nacional", "total", "total nacional")
    ]
    if nat_rows:
        assert sum(parse_int_strict(r[cnt_col]) for r in nat_rows) == 1279

    by_off: dict[str, int] = defaultdict(int)
    for r in dept_rows:
        by_off[norm_text(r[ocol])] += parse_int_strict(r[cnt_col])

    expected_offenses = {
        "trata de personas": 883,
        "pornografia": 296,
        "proxenetismo": 68,
        "trafico de personas": 16,
        "violencia sexual comercial": 16,
    }
    for tok, exp_sum in expected_offenses.items():
        matched_sum = sum(v for k, v in by_off.items() if tok in k)
        assert matched_sum == exp_sum, (
            f"Trata y Tráfico offense {tok!r} expected {exp_sum}, got {matched_sum} (all: {dict(by_off)})"
        )


@pytest.mark.tier2
def test_f07_st_v1_and_dashboard_feminicidios_never_overwrite_each_other() -> None:
    """st/v1 retains 2024==13 (total 1183, <=2024) while feminicidios_series retains 2024=86, 2025=81, 2026=87."""
    st_cols, st_rows = read_csv_strict(DATASETS_DIR / "feminicidios_microdatos_st.csv")
    st_y = _find_year_col(st_cols)
    st_c = find_count_col(st_cols)
    assert st_c is not None, f"Missing count column in feminicidios_microdatos_st.csv: {st_cols}"
    st_years = {int(m.group(0)) for r in st_rows if (m := re.search(r"20\d{2}", r[st_y]))}
    assert max(st_years) == 2024, f"st/v1 leaked post-2024 years: {sorted(st_years)}"
    assert sum(parse_int_strict(r[st_c]) for r in st_rows) == 1183
    assert sum(parse_int_strict(r[st_c]) for r in st_rows if "2024" in r[st_y]) == 13

    s_cols, s_rows = read_csv_strict(DATASETS_DIR / "feminicidios_series.csv")
    s_y = _find_year_col(s_cols)
    s_c = find_count_col(s_cols)
    assert s_c is not None, f"Missing count column in feminicidios_series.csv: {s_cols}"
    years_s = {int(m.group(0)) for r in s_rows if (m := re.search(r"20\d{2}", r[s_y]))}
    assert {2024, 2025, 2026}.issubset(years_s), (
        f"feminicidios_series.csv missing 2024..2026 years: {sorted(years_s)}"
    )

    dim_col = find_col(
        s_cols,
        ["dimension", "indicador", "desagregacion", "serie", "tipo_serie", "tabla"],
        contains=["dim", "indic", "desag", "serie", "tabla"],
    )
    dcol = find_dept_label_col(s_cols) or find_col(
        s_cols,
        ["categoria", "valor_dimension", "etiqueta"],
        contains=["categ", "valor_dim", "etiquet"],
    )
    for yr, expected in ((2024, 86), (2025, 81), (2026, 87)):
        yr_rows = [r for r in s_rows if str(yr) in r[s_y] and r[s_c].strip()]
        direct_vals = {parse_int_strict(r[s_c]) for r in yr_rows}
        matched = expected in direct_vals
        if not matched and dim_col:
            by_dim: dict[str, int] = defaultdict(int)
            for r in yr_rows:
                by_dim[norm_text(r[dim_col])] += parse_int_strict(r[s_c])
            matched = expected in by_dim.values()
        if not matched and dcol:
            dept_sum = sum(
                parse_int_strict(r[s_c])
                for r in yr_rows
                if norm_text(r[dcol]) in BOLIVIA_9_DEPT_NORMS
            )
            matched = dept_sum == expected
        assert matched, (
            f"feminicidios_series.csv lost published {yr}={expected} (possible st/v1 overwrite); "
            f"direct_vals={sorted(direct_vals)[:15]}"
        )


@pytest.mark.tier2
def test_f07_personal_tcp_strictly_2022_never_2025() -> None:
    """personal_tcp.csv strictly reports year 2022 and never mislabels records as 2025."""
    cols, rows = read_csv_strict(DATASETS_DIR / "personal_tcp.csv")
    assert len(rows) >= 14, f"Expected >=14 rows in personal_tcp.csv, got {len(rows)}"
    ycol = _find_year_col(cols)
    for idx, r in enumerate(rows, start=2):
        assert "2025" not in r[ycol], f"personal_tcp.csv:{idx} mislabeled as 2025: {r}"
        assert "2022" in r[ycol], f"personal_tcp.csv:{idx} expected year 2022, got {r[ycol]!r}"


# ===========================================================================
# F08 — Structural Unpivoting, Normalization & Anti-Drop Boundaries (8 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f08_infanticidio_wdt25_horizontal_subtables_strictly_separated() -> None:
    """infanticidios.csv cleanly separates horizontally packed wdt 25 subtables with zero blank labels."""
    cols, rows = read_csv_strict(DATASETS_DIR / "infanticidios.csv")
    assert len(cols) <= 15, f"Raw horizontal wdt 25 not sliced: {cols}"
    cat_col = find_col(
        cols,
        ["categoria", "valor_dimension", "etiqueta", "categoria_raw", "subcategoria", "departamento"],
        contains=["categ", "etiquet", "valor_dim", "subcat"],
    )
    if cat_col:
        blanks = [idx for idx, r in enumerate(rows, start=2) if not r[cat_col].strip()]
        assert not blanks, f"Trailing blank category rows in infanticidios.csv at lines {blanks[:10]}"

    # Ensure no row simultaneously populates 4 unrelated horizontal dimensions
    unrelated = [
        find_col(cols, ["departamento", "depto"]),
        find_col(cols, ["relacion_agresor", "relacion_victima_agresor", "relacion"]),
        find_col(cols, ["causa_muerte", "causa"]),
        find_col(cols, ["edad", "rango_etario", "edad_victima"]),
    ]
    present = [c for c in unrelated if c is not None]
    if len(present) >= 4:
        zipped = [r for r in rows if all(r[c].strip() for c in present)]
        assert not zipped, (
            f"Horizontally zipped unrelated wdt 25 columns detected in {len(zipped)} rows"
        )


@pytest.mark.tier2
def test_f08_acoso_politico_wdt26_wdt27_horizontal_subtables_separated() -> None:
    """acoso_politico.csv slices horizontally packed wdt 26/27 subtables into distinct tidy records."""
    cols, rows = read_csv_strict(DATASETS_DIR / "acoso_politico.csv")
    assert len(cols) <= 15, f"Raw horizontal wdt 26/27 not sliced: {cols}"
    blob = norm_text(" ".join(" ".join(r.values()) for r in rows))
    for tok in ("la paz", "cochabamba", "alcald", "concejal"):
        assert tok in blob, f"Expected acoso_politico category {tok!r} preserved after slicing"
    dim_col = find_col(cols, ["dimension", "indicador", "variable", "tipo_tabla", "serie"], contains=["dim", "indic", "var", "serie"])
    if dim_col:
        dims = {norm_text(r[dim_col]) for r in rows if r[dim_col].strip()}
        assert len(dims) >= 3, f"Expected >=3 sliced dimensions in acoso_politico.csv, got {dims}"


@pytest.mark.tier2
def test_f08_auditorias_wdt28_duplicate_headers_both_actuaciones_preserved() -> None:
    """auditorias_juridicas.csv preserves non-empty liability counts for BOTH tipo_actuacion values."""
    cols, rows = read_csv_strict(DATASETS_DIR / "auditorias_juridicas.csv")
    assert "tipo_actuacion" in cols
    cnt_cols = _find_count_cols(cols)
    assert cnt_cols, f"No liability count columns found in auditorias_juridicas.csv: {cols}"

    by_type: dict[str, int] = defaultdict(int)
    for r in rows:
        t = norm_text(r["tipo_actuacion"])
        for c in cnt_cols:
            if r[c].strip():
                by_type[t] += parse_int_strict(r[c])
    assert len(by_type) == 2, f"Expected 2 tipo_actuacion categories, got {dict(by_type)}"
    for t, total in by_type.items():
        assert total > 0, f"tipo_actuacion={t!r} has zero sum (duplicate header overwrite bug)"


@pytest.mark.tier2
def test_f08_st_v1_zero_silent_drops_retains_corrupted_raw_labels() -> None:
    """feminicidios_microdatos_st.csv retains exact 1,183 cases including shifted dept & numeric muni."""
    cols, rows = read_csv_strict(DATASETS_DIR / "feminicidios_microdatos_st.csv")
    cnt_col = find_count_col(cols)
    dcol = find_dept_label_col(cols)
    mcol = find_col(
        cols,
        ["municipio_raw", "municipio_nombre", "municipio"],
        contains=["municip"],
        exclude_contains=DEPT_CODE_EXCLUDE_TOKENS,
    )
    assert cnt_col and dcol and mcol, f"Missing count/dept/municipio columns in feminicidios_microdatos_st.csv: {cols}"

    assert sum(parse_int_strict(r[cnt_col]) for r in rows) == 1183
    depts_norm = {norm_text(r[dcol]) for r in rows}
    for shifted in ("celos", "agresion sexual", "consumo de bebidas alcoholicas"):
        assert any(shifted in d for d in depts_norm), (
            f"Shifted departamento {shifted!r} was silently dropped from feminicidios_microdatos_st.csv"
        )
    shifted_sum = sum(
        parse_int_strict(r[cnt_col])
        for r in rows
        if any(s in norm_text(r[dcol]) for s in ("celos", "agresion sexual", "consumo de bebidas alcoholicas"))
    )
    assert shifted_sum == 8, f"Expected exact 8 shifted-departamento cases retained, got {shifted_sum}"
    munis = {r[mcol].strip() for r in rows}
    assert "2" in munis, "Numeric shifted municipio '2' was silently dropped"


@pytest.mark.tier2
def test_f08_infanticidio_and_acoso_quirks_handled_cleanly() -> None:
    """Mixed age separators and source typos produce zero blank labels or parse errors."""
    for fname in ("infanticidios.csv", "acoso_politico.csv"):
        cols, rows = read_csv_strict(DATASETS_DIR / fname)
        assert len(rows) > 0
        # No row should be all-empty or contain literal 'nan'/'None'
        for idx, r in enumerate(rows, start=2):
            vals = [v.strip() for v in r.values()]
            assert any(vals), f"All-blank row at {fname}:{idx}"
            for k, v in r.items():
                assert v.strip().lower() not in ("nan", "none", "null"), (
                    f"Unparsed sentinel {v!r} in {fname}:{idx} column {k!r}"
                )


@pytest.mark.tier2
def test_f08_directorio_atencion_zero_html_markup_and_valid_bolivia_bbox() -> None:
    """directorio_atencion.csv strips all HTML markup and validates every (lat, lon) in Bolivia."""
    cols, rows = read_csv_strict(DATASETS_DIR / "directorio_atencion.csv")
    assert len(rows) == 132, f"Expected 132 rows in directorio_atencion.csv, got {len(rows)}"
    html_re = re.compile(r"<\s*/?\s*(?:a|br|div|span|p|b|strong|i|em|table|tr|td)\b", re.IGNORECASE)
    for idx, r in enumerate(rows, start=2):
        for k, v in r.items():
            assert not html_re.search(v), (
                f"Raw HTML markup leaked into directorio_atencion.csv:{idx} ({k}): {v[:80]!r}"
            )
    lat_col = find_col(cols, ["lat", "latitud", "latitude"], contains=["lat"])
    lon_col = find_col(cols, ["lon", "lng", "longitud", "longitude"], contains=["lon", "lng"])
    assert lat_col and lon_col
    valid_coords = 0
    for idx, r in enumerate(rows, start=2):
        la, lo = r[lat_col].strip(), r[lon_col].strip()
        assert (la == "") == (lo == ""), f"Partial coordinate at directorio_atencion.csv:{idx}: ({la}, {lo})"
        if la:
            lat_f, lon_f = float(la), float(lo)
            assert -23.5 <= lat_f <= -9.0 and -70.0 <= lon_f <= -57.0, (
                f"Out-of-Bolivia WGS84 coord at line {idx}: ({lat_f}, {lon_f})"
            )
            valid_coords += 1
    assert valid_coords >= 40, f"Expected >=40 valid Bolivia WGS84 coordinates, got {valid_coords}"


@pytest.mark.tier2
def test_f08_concurso_sentencias_zero_drop_handles_anio_zero() -> None:
    """concurso_sentencias.csv retains all 38 rows without dropping the anio=='0' edge record."""
    _, rows = read_csv_strict(DATASETS_DIR / "concurso_sentencias.csv")
    assert len(rows) == 38, f"Expected exact 38 rows (zero drop on anio=0), got {len(rows)}"


@pytest.mark.tier2
def test_f08_jurisprudencia_tsj_tcp_deduplicated_exact_1238_unique_urls() -> None:
    """jurisprudencia_tsj_tcp.csv has exact 1,238 rows and 1,238 unique PDF URLs (no 3x DOM dup)."""
    cols, rows = read_csv_strict(DATASETS_DIR / "jurisprudencia_tsj_tcp.csv")
    url_col = find_col(cols, ["pdf_url", "url_pdf", "url"], contains=["url", "pdf"])
    assert url_col is not None
    urls = [r[url_col].strip() for r in rows]
    assert len(rows) == 1238, f"Expected 1,238 rows, got {len(rows)}"
    assert len(set(urls)) == 1238, f"Duplicate PDF URLs detected: {len(urls) - len(set(urls))}"


# ===========================================================================
# F09 — Format Hygiene, Spam Exclusion & Parquet Parity Boundaries (8 tests)
# ===========================================================================


def _all_34_processed_csvs() -> list[tuple[str, str]]:
    return (
        [(str(DATASETS_DIR / f), f) for f in CANONICAL_DATASET_FILES]
        + [(str(CLASSIFICATIONS_DIR / f), f) for f in CANONICAL_CLASSIFICATION_FILES]
        + [(str(CROSSWALKS_DIR / f), f) for f in CANONICAL_CROSSWALK_FILES]
    )


@pytest.mark.tier2
def test_f09_all_processed_csvs_utf8_no_bom_lf() -> None:
    """Every canonical CSV across datasets (15), classifications (11), crosswalks (8) is UTF-8 no-BOM LF."""
    for full_path, _ in _all_34_processed_csvs():
        assert_utf8_no_bom_lf(Path(full_path))


@pytest.mark.tier2
def test_f09_parquet_binary_schema_types_non_nullability_and_zero_corrupt_columns() -> None:
    """All 34 Parquet mirrors have PAR1 framing, clean DuckDB DESCRIBE schemas, non-null key cols, and zero stringified nan/None."""
    assert PARQUET_DIR.is_dir(), f"Missing PARQUET_DIR: {PARQUET_DIR}"
    cls_set = set(CANONICAL_CLASSIFICATION_FILES)
    cw_set = set(CANONICAL_CROSSWALK_FILES)
    ds_set = set(CANONICAL_DATASET_FILES)

    con = duckdb.connect(":memory:")
    checked = 0
    try:
        for _, fname in _all_34_processed_csvs():
            pq_path = PARQUET_DIR / f"{fname[:-4]}.parquet"
            assert pq_path.is_file(), f"Missing Parquet mirror: {pq_path}"
            raw = pq_path.read_bytes()
            assert len(raw) >= 12 and raw[:4] == b"PAR1" and raw[-4:] == b"PAR1", (
                f"Invalid Apache Parquet PAR1 magic framing in {pq_path}"
            )

            desc = con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [str(pq_path)]).fetchall()
            assert len(desc) >= 2, f"Expected >=2 columns in {pq_path}, got {len(desc)}"
            col_names = [row[0] for row in desc]
            assert len(col_names) == len(set(col_names)), (
                f"Duplicate Parquet column names in {pq_path}: {col_names}"
            )
            for cname, ctype, *_ in desc:
                assert isinstance(cname, str) and cname.strip() != "", (
                    f"Empty column header in Parquet {pq_path}"
                )
                assert not cname.lower().startswith("unnamed:"), (
                    f"Corrupt Unnamed:* column in Parquet {pq_path}: {cname!r}"
                )
                assert isinstance(ctype, str) and ctype.strip() != "", (
                    f"Missing DuckDB column_type for {cname!r} in {pq_path}"
                )

            total_rows = con.execute("SELECT COUNT(*) FROM read_parquet(?)", [str(pq_path)]).fetchone()[0]
            assert total_rows > 0, f"Parquet file has 0 rows: {pq_path}"

            if fname in cls_set:
                for key_col in ("code", "label"):
                    nulls = con.execute(
                        f'SELECT COUNT(*) - COUNT("{key_col}") FROM read_parquet(?)', [str(pq_path)]
                    ).fetchone()[0]
                    assert nulls == 0, f"NULL values in mandatory column {key_col!r} of {pq_path}: {nulls}"
            elif fname in cw_set:
                for key_col in ("source_code", "cardinality"):
                    nulls = con.execute(
                        f'SELECT COUNT(*) - COUNT("{key_col}") FROM read_parquet(?)', [str(pq_path)]
                    ).fetchone()[0]
                    assert nulls == 0, f"NULL values in mandatory column {key_col!r} of {pq_path}: {nulls}"
            elif fname in ds_set:
                non_null_cols = sum(
                    1
                    for cname, *_ in desc
                    if con.execute(
                        f'SELECT COUNT("{cname}") FROM read_parquet(?)', [str(pq_path)]
                    ).fetchone()[0]
                    > 0
                )
                assert non_null_cols >= 2, (
                    f"Degenerate Parquet mirror {pq_path}: only {non_null_cols} non-null columns"
                )
                for cname, ctype, *_ in desc:
                    if "VARCHAR" in ctype.upper():
                        bad = con.execute(
                            f'SELECT COUNT(*) FROM read_parquet(?) WHERE lower(trim("{cname}")) IN (\'nan\', \'none\')',
                            [str(pq_path)],
                        ).fetchone()[0]
                        assert bad == 0, (
                            f"Stringified nan/None sentinel in Parquet {pq_path} column {cname!r}: {bad} rows"
                        )
            checked += 1
    finally:
        con.close()

    assert checked == 34, f"Expected 34 Parquet files inspected, checked {checked}"


@pytest.mark.tier2
def test_f09_zero_spam_tokens_in_all_processed_csvs() -> None:
    """Zero OBS SEO/casino/piracy spam tokens appear in any of the 34 processed CSVs."""
    for full_path, fname in _all_34_processed_csvs():
        text = assert_utf8_no_bom_lf(Path(full_path))
        m = SPAM_RE.search(text)
        assert m is None, f"Spam token {m.group(0)!r} found in {fname}"


@pytest.mark.tier2
def test_f09_zero_mock_violencia_sexual_or_miswired_tcp_data() -> None:
    """No processed dataset contains mock violencia-sexual chart data or miswired TCP pages."""
    for fname in CANONICAL_DATASET_FILES:
        text = assert_utf8_no_bom_lf(DATASETS_DIR / fname)
        assert "myichartviolencia" not in text.lower(), f"Mock chart token found in {fname}"
    # Verify no stray mock CSV files exist
    csv_names = {p.name.lower() for p in DATASETS_DIR.glob("*.csv")}
    assert len(csv_names) >= 15, f"Expected >=15 dataset CSVs in {DATASETS_DIR}, found {len(csv_names)}"
    assert not any("violencia_sexual" in n for n in csv_names), (
        f"Mock violencia_sexual dataset must be excluded: {csv_names}"
    )


@pytest.mark.tier2
def test_f09_zero_editorial_news_datasets_in_processed() -> None:
    """Zero editorial news (noticias / 3,718 wp posts) datasets exist in data/processed/datasets/."""
    assert DATASETS_DIR.is_dir(), f"Missing DATASETS_DIR: {DATASETS_DIR}"
    csvs = sorted(DATASETS_DIR.glob("*.csv"))
    assert len(csvs) >= 15, f"Expected >=15 dataset CSVs in {DATASETS_DIR}, found {len(csvs)}"
    for p in csvs:
        assert not any(tok in p.name.lower() for tok in ("noticia", "news", "blog", "wp_post")), (
            f"Excluded editorial news dataset found: {p.name}"
        )


@pytest.mark.tier2
def test_f09_all_tier2_document_urls_valid_https() -> None:
    """Every non-empty URL across the 4 Tier 2 legal registries is valid HTTPS without spaces."""
    for fname in (
        "biblioteca_juridica.csv",
        "concurso_sentencias.csv",
        "jurisprudencia_tsj_tcp.csv",
        "publicaciones_dlp.csv",
    ):
        cols, rows = read_csv_strict(DATASETS_DIR / fname)
        assert len(rows) > 0, f"Empty registry CSV: {fname}"
        url_cols = [c for c in cols if any(tok in norm_text(c) for tok in ("url", "enlace", "link"))]
        assert url_cols, f"No URL column found in {fname}: {cols}"
        checked_urls = 0
        for idx, r in enumerate(rows, start=2):
            for uc in url_cols:
                u = r[uc].strip()
                if not u:
                    continue
                assert u.startswith("https://"), f"Non-HTTPS URL at {fname}:{idx} ({uc}): {u!r}"
                assert not re.search(r"\s", u), f"Whitespace in URL at {fname}:{idx}: {u!r}"
                assert "javascript:" not in u.lower() and "file://" not in u.lower()
                checked_urls += 1
        assert checked_urls >= 30, (
            f"Expected >=30 valid HTTPS URLs inspected in {fname}, found {checked_urls}"
        )


@pytest.mark.tier2
def test_f09_zero_ragged_csv_rows_or_nul_bytes() -> None:
    """All 15 canonical dataset CSVs have zero NUL bytes and consistent column counts per row."""
    for fname in CANONICAL_DATASET_FILES:
        cols, rows = read_csv_strict(DATASETS_DIR / fname)
        assert len(cols) >= 2 and len(rows) > 0, f"Empty or degenerate dataset CSV: {fname}"


@pytest.mark.tier2
def test_f09_zero_unnamed_or_duplicate_headers_in_dataset_csvs() -> None:
    """No canonical dataset CSV header has blank, Unnamed:*, or duplicate column names."""
    for fname in CANONICAL_DATASET_FILES:
        cols, _ = read_csv_strict(DATASETS_DIR / fname)
        assert len(cols) == len(set(cols)), f"Duplicate header columns in {fname}: {cols}"
        for c in cols:
            assert c.strip() != "", f"Blank column header in {fname}: {cols}"
            assert not c.lower().startswith("unnamed:"), f"Unnamed column header in {fname}: {c!r}"
