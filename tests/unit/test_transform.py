"""Comprehensive Milestone 2 unit tests for obs_oj.transform (F07-F11, F16)."""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import pyarrow.parquet as pq
import pytest
from click.testing import CliRunner
from odkn import BundleFS
from odkn.crosswalk import validate_crosswalk_csv
from odkn.domain.crosswalk_rules import is_formula_cell
from odkn.domain.models import ConceptEntry, OKFDocument
from odkn.domain.security import scan_ipi

from obs_oj.cli import cli
from obs_oj.http import sha256_file
from obs_oj.transform.classifications import CLASSIFICATION_NAMES
from obs_oj.transform.crosswalks import ALLOWED_CARDINALITIES, CROSSWALK_NAMES
from obs_oj.transform.reconcile import repair_chart_count
from obs_oj.transform.text import clean_text_with_stats, find_spam_tokens, parse_spanish_int
from obs_oj.transform.tier1 import slice_horizontal_wdtable
from obs_oj.transform.tier2 import parse_google_maps_field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LIVE_RAW_DIR = PROJECT_ROOT / "data" / "raw"
LIVE_REF_DIR = PROJECT_ROOT / "data" / "reference"
LIVE_PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

EXPECTED_DATASETS: tuple[str, ...] = (
    "feminicidios_series",
    "huerfanos_feminicidio",
    "feminicidios_microdatos_st",
    "delitos_ley348",
    "infanticidios",
    "acoso_politico",
    "trata_y_trafico",
    "auditorias_juridicas",
    "capacitaciones_eje",
    "personal_tcp",
    "biblioteca_juridica",
    "concurso_sentencias",
    "jurisprudencia_tsj_tcp",
    "publicaciones_dlp",
    "directorio_atencion",
)

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_STRICT_SPAM_RE = re.compile(
    r"fontane|aviamasters|kmspico|viperwin|monster-win|casino",
    re.IGNORECASE,
)


def _read_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


# ---------------------------------------------------------------------------
# 1. Pure Unit Tests (Algorithmic Repair, Text Hygiene, Slicing, Geo Parsing)
# ---------------------------------------------------------------------------


def test_text_hygiene_strips_ipi_html_and_formula_prefixes() -> None:
    raw = "<p>Hola\ufeff\u200b<!-- hidden --> mundo\u202e</p>"
    cleaned, ipi_n, form_n = clean_text_with_stats(raw, strip_html=True, prevent_formula=True)
    assert cleaned == "Hola mundo"
    assert ipi_n >= 3
    assert form_n == 0
    assert scan_ipi(cleaned) == ""

    # Leading non-numeric '-' formula prefix (like jurisprudencia_relevante_33)
    cleaned2, _, form_n2 = clean_text_with_stats("-Fundamento Jurídico III.4", prevent_formula=True)
    assert form_n2 == 1
    assert not is_formula_cell(cleaned2)
    assert "Fundamento Jurídico III.4" in cleaned2

    # Leading '=', '+', '@' neutralized
    for dangerous in ("=SUM(A1:A2)", "+1234", "@cmd"):
        safe, _, fn = clean_text_with_stats(dangerous, prevent_formula=True)
        assert fn == 1
        assert not is_formula_cell(safe)

    # Pure negative number preserved as non-formula
    neg, _, fn_neg = clean_text_with_stats("-16.4983605", prevent_formula=True)
    assert neg == "-16.4983605"
    assert fn_neg == 0
    assert not is_formula_cell(neg)

    # NFD -> NFC normalization
    nfd = "Instrumentos especi\u0301ficos"
    nfc, _, _ = clean_text_with_stats(nfd)
    assert nfc == "Instrumentos específicos"


def test_parse_spanish_int_and_decimal_thousands_repair() -> None:
    assert parse_spanish_int("1.178") == (1178, True)
    assert parse_spanish_int("42") == (42, False)
    assert parse_spanish_int(15) == (15, False)
    assert parse_spanish_int("") == (0, False)
    with pytest.raises(ValueError):
        parse_spanish_int(9.22)

    # Algorithmic repair of float decimal-thousands and truncated ints
    rep1, rec1 = repair_chart_count(9.22, 9248, source="c90", domain="ley348", field_or_key="LPZ")
    assert rep1 == 9220 and rec1 is not None and rec1["anomaly_type"] == "locale_decimal_thousands"

    rep2, rec2 = repair_chart_count(691, 6952, source="c90", domain="ley348", field_or_key="CBB")
    assert (
        rep2 == 6910 and rec2 is not None and rec2["anomaly_type"] == "truncated_integer_thousands"
    )

    rep3, rec3 = repair_chart_count(17, 1702, source="c123", domain="ley348", field_or_key="BEN")
    assert rep3 == 1702 and rec3 is not None

    rep4, rec4 = repair_chart_count(185, 1850, source="c39", domain="ley348", field_or_key="VIO")
    assert rep4 == 1850 and rec4 is not None

    # Normal integer stays untouched
    ok_val, ok_rec = repair_chart_count(
        2540, 2540, source="c285", domain="ley348", field_or_key="CHQ"
    )
    assert ok_val == 2540 and ok_rec is None


def test_slice_horizontal_wdtable_zero_cross_column_contamination() -> None:
    headers = ["wdt_ID", "Dept", "2024", "Estado", "2024"]
    data = [
        ["1", "La Paz ", "10", "Juicio", "4"],
        ["2", "Beni", "2", "Sentencia", "6"],
        ["3", "", "0", "Rechazado", "2"],  # padding row for block 1 must NOT contaminate block 1
        ["4", None, "0", "", "0"],
    ]
    block1 = slice_horizontal_wdtable(headers, data, key_col=1, value_cols=[2])
    block2 = slice_horizontal_wdtable(headers, data, key_col=3, value_cols=[4])

    assert block1 == [("La Paz", "2024", 10), ("Beni", "2024", 2)]
    assert block2 == [("Juicio", "2024", 4), ("Sentencia", "2024", 6), ("Rechazado", "2024", 2)]


def test_parse_google_maps_field_edge_cases() -> None:
    # Standard !1d<lon>!2d<lat>
    url1, lat1, lon1 = parse_google_maps_field(
        '<a href="https://www.google.com/maps/dir//x/data=!2m2!1d-68.1343091!2d-16.5003529">ver</a>'
    )
    assert url1.startswith("https://")
    assert lat1 == pytest.approx(-16.5003529)
    assert lon1 == pytest.approx(-68.1343091)

    # Truncated !2d- falls back to @lat,lon
    url2, lat2, lon2 = parse_google_maps_field(
        '<a href="https://www.google.com/maps/dir//x/@-16.4983605,-68.1317071,17z/data=!1d-68.1322275!2d-">ver</a>'
    )
    assert url2.startswith("https://")
    assert lat2 == pytest.approx(-16.4983605)
    assert lon2 == pytest.approx(-68.1317071)

    # Schemeless malformed href still extracts coordinates while leaving clean_url empty
    url3, lat3, lon3 = parse_google_maps_field(
        '<a href="0x41beaff01d50bba6!2m2!1d-68.1461113!2d-16.4960181?hl=es">ver</a>'
    )
    assert url3 == ""
    assert lat3 == pytest.approx(-16.4960181)
    assert lon3 == pytest.approx(-68.1461113)

    # Plain text without link
    assert parse_google_maps_field("Observa acá") == ("", None, None)


# ---------------------------------------------------------------------------
# 2. Live Processed Outputs Verification (34 CSVs + 34 Parquets + Report)
# ---------------------------------------------------------------------------


def test_processed_file_inventory_encoding_hygiene_and_parquet_parity() -> None:
    ds_csvs = sorted((LIVE_PROCESSED_DIR / "datasets").glob("*.csv"))
    cls_csvs = sorted((LIVE_PROCESSED_DIR / "classifications").glob("*.csv"))
    cw_csvs = sorted((LIVE_PROCESSED_DIR / "crosswalks").glob("*.csv"))
    pq_files = sorted((LIVE_PROCESSED_DIR / "parquet").glob("*.parquet"))

    assert [p.stem for p in ds_csvs] == sorted(EXPECTED_DATASETS)
    assert [p.stem for p in cls_csvs] == sorted(CLASSIFICATION_NAMES)
    assert [p.stem for p in cw_csvs] == sorted(CROSSWALK_NAMES)
    assert len(pq_files) == 34

    all_csvs = ds_csvs + cls_csvs + cw_csvs
    assert len(all_csvs) == 34

    for csv_path in all_csvs:
        raw_bytes = csv_path.read_bytes()
        assert not raw_bytes.startswith(b"\xef\xbb\xbf"), f"BOM found in {csv_path}"
        assert b"\r" not in raw_bytes, f"CR found in {csv_path}"

        text = raw_bytes.decode("utf-8")
        assert find_spam_tokens(text) == [], f"Spam found in {csv_path}"
        assert _STRICT_SPAM_RE.search(text) is None, f"Strict spam token found in {csv_path}"
        assert scan_ipi(text) == "", f"IPI found in {csv_path}"

        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            csv_cols = reader.fieldnames or []
            csv_rows = list(reader)

        for row_idx, row in enumerate(csv_rows, start=2):
            for col, val in row.items():
                assert not is_formula_cell(val), (
                    f"Formula prefix in {csv_path.name}:{row_idx} col={col!r} val={val!r}"
                )

        # Exact CSV <-> Parquet parity
        pq_path = LIVE_PROCESSED_DIR / "parquet" / f"{csv_path.stem}.parquet"
        assert pq_path.exists(), f"Missing Parquet mirror: {pq_path}"
        table = pq.read_table(pq_path)
        assert table.schema.names == csv_cols, f"Column mismatch in {csv_path.stem}"
        assert table.num_rows == len(csv_rows), f"Row count mismatch in {csv_path.stem}"

    # Verify reconciliation_report.json also passes zero-BOM, LF-only, zero-IPI, and zero-spam
    report_path = LIVE_PROCESSED_DIR / "reconciliation_report.json"
    report_bytes = report_path.read_bytes()
    assert not report_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in report_bytes
    report_text = report_bytes.decode("utf-8")
    assert _STRICT_SPAM_RE.search(report_text) is None, "Spam token found in reconciliation_report"
    assert scan_ipi(report_text) == ""

    # Verify every non-empty codigo_ine_departamento across all 15 datasets is in ine_dpa (01-09)
    with (LIVE_REF_DIR / "ine_dpa" / "departamentos.csv").open(
        "r", encoding="utf-8-sig", newline=""
    ) as fh:
        valid_ine_depts = {r["codigo_ine"].strip() for r in csv.DictReader(fh) if r["codigo_ine"]}
    assert valid_ine_depts == {"01", "02", "03", "04", "05", "06", "07", "08", "09"}
    for ds_csv in ds_csvs:
        rows = _read_csv_rows(ds_csv)
        if rows and "codigo_ine_departamento" in rows[0]:
            for r in rows:
                code = r["codigo_ine_departamento"]
                assert code == "" or code in valid_ine_depts, (
                    f"Invalid codigo_ine_departamento {code!r} in {ds_csv.name}"
                )


def test_tier1_datasets_exact_invariants() -> None:
    # 1. Feminicidios series
    fem = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "feminicidios_series.csv")
    annual = [r for r in fem if r["dimension"] == "total_nacional"]
    assert len(annual) == 14
    assert sum(int(r["cantidad"]) for r in annual) == 1423
    dept_2025 = [r for r in fem if r["dimension"] == "departamento" and r["anio"] == "2025"]
    dept_2026 = [r for r in fem if r["dimension"] == "departamento" and r["anio"] == "2026"]
    assert sum(int(r["cantidad"]) for r in dept_2025) == 76
    assert sum(int(r["cantidad"]) for r in dept_2026) == 87
    assert all(r["categoria_raw"] != "" for r in fem)

    # 2. Huérfanos de feminicidio
    hue = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "huerfanos_feminicidio.csv")
    assert sum(int(r["cantidad"]) for r in hue if r["dimension"] == "total_anual") == 559
    assert sum(int(r["cantidad"]) for r in hue if r["dimension"] == "rango_etario") == 67
    assert sum(int(r["cantidad"]) for r in hue if r["dimension"] == "sexo_acumulado") == 536

    # 3. st/v1 Microdata (anti-drop integrity: 482 rows, sum=1,183)
    st = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "feminicidios_microdatos_st.csv")
    assert len(st) == 482
    assert sum(int(r["cantidad"]) for r in st) == 1183
    shifted_2024 = [r for r in st if r["anio"] == "2024"]
    assert len(shifted_2024) == 13
    assert all(r["codigo_ine_departamento"] == "" for r in shifted_2024)
    assert all(r["es_registro_cuarentena"] == "true" for r in shifted_2024)
    numeric_muni_2013 = [r for r in st if r["anio"] == "2013" and r["municipio_raw"].isdigit()]
    assert len(numeric_muni_2013) == 7
    assert all(r["codigo_ine_municipio"] == "" for r in numeric_muni_2013)

    # 4. Delitos Ley 348 (2,710 rows, exact integers, sum(9 depts) == Bolivia)
    l348 = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "delitos_ley348.csv")
    assert len(l348) == 2710
    by_yr_delito_bol: dict[tuple[str, str], int] = {}
    by_yr_delito_depts: dict[tuple[str, str], int] = defaultdict(int)
    for r in l348:
        assert re.fullmatch(r"\d+", r["cantidad"]), f"Non-integer count: {r['cantidad']!r}"
        qty = int(r["cantidad"])
        key = (r["anio"], r["delito_cod"])
        if r["nivel_territorial"] == "nacional":
            by_yr_delito_bol[key] = qty
        else:
            by_yr_delito_depts[key] += qty
    assert by_yr_delito_bol == dict(by_yr_delito_depts)
    assert len({r["delito_cod"] for r in l348 if r["anio"] == "2025"}) == 19
    assert len({r["delito_cod"] for r in l348 if r["anio"] == "2026"}) == 24

    # 5. Infanticidios (wdtable_7 + cleanly sliced wdtable_25)
    inf = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "infanticidios.csv")
    assert sum(int(r["cantidad"]) for r in inf if r["dimension"] == "total_nacional") == 574
    inf_depts = {r["codigo_ine_departamento"] for r in inf if r["dimension"] == "departamento"}
    assert inf_depts == {"01", "02", "03", "04", "05", "06", "07", "08", "09"}
    inf_age_bands = {r["categoria_canonica"] for r in inf if r["dimension"] == "rango_etario"}
    assert len(inf_age_bands) == 7
    svs_2025 = sum(
        int(r["cantidad"])
        for r in inf
        if r["dimension"] == "signos_violencia_sexual_dept" and r["anio"] == "2025"
    )
    svs_2026 = sum(
        int(r["cantidad"])
        for r in inf
        if r["dimension"] == "signos_violencia_sexual_dept" and r["anio"] == "2026"
    )
    assert svs_2025 == 2 and svs_2026 == 4

    # 6. Acoso político (ACOBOL + OEP + Ministerio Público)
    ap = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "acoso_politico.csv")
    assert (
        sum(
            int(r["cantidad"])
            for r in ap
            if r["fuente_institucional"] == "ACOBOL" and r["dimension"] == "total_anual"
        )
        == 838
    )
    assert (
        sum(
            int(r["cantidad"])
            for r in ap
            if r["fuente_institucional"] == "OEP" and r["dimension"] == "total_anual"
        )
        == 346
    )
    assert (
        sum(
            int(r["cantidad"])
            for r in ap
            if r["fuente_institucional"] == "Ministerio Público" and r["anio"] == "2025"
        )
        == 154
    )
    assert (
        sum(
            int(r["cantidad"])
            for r in ap
            if r["fuente_institucional"] == "Ministerio Público" and r["anio"] == "2026"
        )
        == 99
    )

    # 7. Trata y Tráfico (45 rows, exact 1,279)
    trata = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "trata_y_trafico.csv")
    assert len(trata) == 45
    assert sum(int(r["cantidad"]) for r in trata) == 1279

    # 8. Auditorías Jurídicas (20 rows, disambiguated tipo_actuacion, trimmed 'Pando')
    aud = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "auditorias_juridicas.csv")
    assert len(aud) == 20
    assert {r["tipo_actuacion"] for r in aud} == {"auditoria_juridica", "control_fiscalizacion"}
    assert (
        sum(
            int(r["actuaciones_realizadas"])
            for r in aud
            if r["tipo_actuacion"] == "auditoria_juridica"
        )
        == 28
    )
    assert (
        sum(
            int(r["actuaciones_realizadas"])
            for r in aud
            if r["tipo_actuacion"] == "control_fiscalizacion"
        )
        == 561
    )
    assert any(r["territorio_raw"] == "Oficina Nacional" for r in aud)
    assert all(r["territorio_raw"] == r["territorio_raw"].strip() for r in aud)

    # 9. Capacitaciones EJE (60 tidy long rows: 48 rank rows + 12 wdtable_29 annual totals)
    eje = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "capacitaciones_eje.csv")
    assert len(eje) == 60
    assert {r["dimension"] for r in eje} == {
        "personal_capacitado",
        "personal_en_funciones",
        "total_anual_capacitado",
        "total_anual_en_funciones",
    }
    assert all(re.fullmatch(r"\d+", r["cantidad"]) for r in eje)
    wdt29_func_rows = [r for r in eje if r["dimension"] == "total_anual_en_funciones"]
    assert len(wdt29_func_rows) == 6
    assert {int(r["anio"]) for r in wdt29_func_rows} == set(range(2016, 2022))
    assert all(int(r["cantidad"]) == 1178 for r in wdt29_func_rows)

    # 10. Personal TCP (28 rows, sum = 323)
    tcp = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "personal_tcp.csv")
    assert len(tcp) == 28
    assert sum(int(r["cantidad"]) for r in tcp if r["sexo_cod"] == "SEXO:F") == 152
    assert sum(int(r["cantidad"]) for r in tcp if r["sexo_cod"] == "SEXO:M") == 171


def test_tier2_registries_exact_counts_and_cleanliness() -> None:
    def _assert_no_dot_segments(url: str, ctx_label: str) -> None:
        if url:
            assert "/../" not in url and "/./" not in url, (
                f"Malformed dot-segment in {ctx_label}: {url!r}"
            )

    # 1. Biblioteca Jurídica (1,250)
    bj = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "biblioteca_juridica.csv")
    assert len(bj) == 1250
    assert len({r["record_id"] for r in bj}) == 1250
    by_lib: dict[str, int] = defaultdict(int)
    for r in bj:
        by_lib[r["biblioteca"]] += 1
        if r["pdf_url"]:
            assert r["pdf_url"].startswith("https://obs.organojudicial.gob.bo/")
            _assert_no_dot_segments(r["pdf_url"], f"biblioteca_juridica:{r['record_id']}")
        for part_url in r["pdf_urls_all"].split("|"):
            _assert_no_dot_segments(part_url, f"biblioteca_juridica_all:{r['record_id']}")
        assert "<p" not in r["texto_extracto"] and "<span" not in r["texto_extracto"]
    assert dict(by_lib) == {
        "normas": 439,
        "jurisprudencia": 690,
        "jurisprudencia_relevante": 51,
        "recomendaciones": 70,
    }

    # 2. Concurso de Sentencias (38)
    sent = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "concurso_sentencias.csv")
    assert len(sent) == 38
    sent_prefix = "https://obs.organojudicial.gob.bo/wp-content/anexos/archivos/sentencia/"
    assert sum(1 for r in sent if r["pdf_url"].startswith(sent_prefix)) == 37
    for r in sent:
        _assert_no_dot_segments(r["pdf_url"], f"concurso_sentencias:{r['id_sentencia']}")
    assert any(r["tipo_resolucion"] == "Auto Interlocutorio" for r in sent)
    row_24 = next(r for r in sent if r["id_sentencia"] == "24")
    assert row_24["anio"] == "" and row_24["pdf_url"] == ""

    # 3. Jurisprudencia TSJ/TCP (1,238)
    jur = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "jurisprudencia_tsj_tcp.csv")
    assert len(jur) == 1238
    assert sum(1 for r in jur if r["institucion_code"] == "INST_TSJ") == 105
    assert sum(1 for r in jur if r["institucion_code"] == "INST_TCP") == 1133
    for r in jur:
        _assert_no_dot_segments(r["pdf_url"], f"jurisprudencia_tsj_tcp:{r['codigo_resolucion']}")
    assert {r["codigo_ine_departamento"] for r in jur} == {
        "01",
        "02",
        "03",
        "04",
        "05",
        "06",
        "07",
        "08",
        "09",
    }

    # 4. Publicaciones DLP (228)
    dlp = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "publicaciones_dlp.csv")
    assert len(dlp) == 228
    assert len({r["slug"] for r in dlp}) == 228
    assert "Instrumentos específicos para juzgadores" in {r["categoria"] for r in dlp}
    non_empty_authors = [r["autor"] for r in dlp if r["autor"]]
    assert len(non_empty_authors) == 3
    assert all("descarga" not in a.lower() for a in non_empty_authors)
    assert sorted(non_empty_authors) == [
        "Comisión Interamericana de Derechos Humanos (CIDH)",
        "Ursula Basset",
        "Ursula Basset",
    ]
    for r in dlp:
        for col in ("file_url", "document_url", "thumbnail_url"):
            _assert_no_dot_segments(r[col], f"publicaciones_dlp:{r['slug']}:{col}")

    # 5. Directorio de Atención (132)
    direct = _read_csv_rows(LIVE_PROCESSED_DIR / "datasets" / "directorio_atencion.csv")
    assert len(direct) == 132
    coords = [r for r in direct if r["lat"] and r["lon"]]
    assert len(coords) == 89
    for r in coords:
        assert -23.5 <= float(r["lat"]) <= -9.5
        assert -70.0 <= float(r["lon"]) <= -57.0
    by_office_id = {r["oficina_id"]: r for r in direct}
    for r in direct:
        assert "<a " not in r["telefono"] and "<span" not in r["telefono"]
        for col in ("whatsapp_url", "google_maps_url"):
            _assert_no_dot_segments(r[col], f"directorio_atencion:{r['oficina_id']}:{col}")
        assert r["codigo_ine_departamento"] in {
            "",
            "01",
            "02",
            "03",
            "04",
            "05",
            "06",
            "07",
            "08",
            "09",
        }
    # National hotline (oficina_id=109) must emit empty INE code, never "00"
    office_109 = by_office_id["109"]
    assert office_109["departamento"] == "Nacional"
    assert office_109["codigo_ine_departamento"] == ""
    assert office_109["municipio_raw"] == ""
    assert office_109["codigo_ine_municipio"] == ""
    # Rural Cochabamba SEPDEP offices (147/148/149) must map to their actual municipalities
    assert (
        by_office_id["147"]["municipio_raw"],
        by_office_id["147"]["codigo_ine_municipio"],
    ) == ("Quillacollo", "030901")
    assert (
        by_office_id["148"]["municipio_raw"],
        by_office_id["148"]["codigo_ine_municipio"],
    ) == ("Sacaba", "031001")
    assert (
        by_office_id["149"]["municipio_raw"],
        by_office_id["149"]["codigo_ine_municipio"],
    ) == ("Villa Tunari", "031003")


def test_all_11_classifications_schema_uniqueness_dates_and_parents() -> None:
    expected_cols = ["code", "label", "parent_code", "valid_from", "valid_to", "notes"]
    for name in CLASSIFICATION_NAMES:
        path = LIVE_PROCESSED_DIR / "classifications" / f"{name}.csv"
        assert path.exists()
        with path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            assert reader.fieldnames == expected_cols
            rows = list(reader)
        assert len(rows) > 0
        codes = [r["code"] for r in rows]
        assert all(codes) and len(codes) == len(set(codes)), f"Non-unique codes in {name}"
        code_set = set(codes)
        for r in rows:
            assert r["label"] != ""
            assert _DATE_RE.fullmatch(r["valid_from"]), (
                f"Bad valid_from in {name}: {r['valid_from']}"
            )
            if r["valid_to"]:
                assert _DATE_RE.fullmatch(r["valid_to"])
                assert r["valid_from"] < r["valid_to"]
            if r["parent_code"]:
                assert r["parent_code"] in code_set, (
                    f"Orphan parent_code in {name}: {r['parent_code']}"
                )

    # Verify RC-1: Ley 243 statutory notes explicitly document 'acoso político'
    delitos_rows = _read_csv_rows(LIVE_PROCESSED_DIR / "classifications" / "delitos_genero.csv")
    ley243_row = next(r for r in delitos_rows if r["code"] == "LEY243_ACOSO_VIOLENCIA_POLITICA")
    assert "acoso político" in ley243_row["notes"].lower()


def test_all_8_crosswalks_pass_odkn_validator_and_referential_integrity(tmp_path: Path) -> None:
    cw_dir = LIVE_PROCESSED_DIR / "crosswalks"
    cls_dir = LIVE_PROCESSED_DIR / "classifications"
    (tmp_path / "crosswalks").mkdir()
    (tmp_path / "rules").mkdir()

    # Load target domains for 100% referential integrity verification
    def _col_set(path: Path, col: str) -> set[str]:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            return {r[col].strip() for r in csv.DictReader(fh) if r[col].strip()}

    target_domains: dict[str, set[str]] = {
        "obs_departamentos_a_ine_dpa": _col_set(
            LIVE_REF_DIR / "ine_dpa" / "departamentos.csv", "codigo_ine"
        ),
        "obs_municipios_a_ine_dpa": _col_set(
            LIVE_REF_DIR / "ine_dpa" / "municipios.csv", "codigo_ine"
        ),
        "obs_delitos_a_obscd": _col_set(
            LIVE_REF_DIR / "obscd" / "dim_delitos.csv", "delito_concepto_id"
        ),
        "obs_ley348_2013_2025_a_2026": _col_set(cls_dir / "delitos_genero.csv", "code"),
        "obs_relacion_agresor_a_obscd": _col_set(
            LIVE_REF_DIR / "obscd" / "dim_demografia.csv", "demografia_concepto_id"
        ),
        "obs_edad_a_obscd": _col_set(
            LIVE_REF_DIR / "obscd" / "dim_demografia.csv", "demografia_concepto_id"
        ),
        "obs_estados_causa_canonico": _col_set(cls_dir / "estados_causa_judicial.csv", "code"),
        "obs_causa_muerte_canonico": _col_set(cls_dir / "causas_muerte_violenta.csv", "code"),
    }

    source_domains: dict[str, set[str]] = {
        "obs_delitos_a_obscd": _col_set(cls_dir / "delitos_genero.csv", "code"),
        "obs_ley348_2013_2025_a_2026": _col_set(cls_dir / "delitos_genero.csv", "code"),
        "obs_relacion_agresor_a_obscd": _col_set(cls_dir / "relacion_agresor.csv", "code"),
        "obs_edad_a_obscd": _col_set(cls_dir / "rangos_etarios.csv", "code"),
    }

    expected_cols = [
        "source_code",
        "target_code",
        "valid_from",
        "valid_to",
        "cardinality",
        "rule_ref",
    ]

    for name in CROSSWALK_NAMES:
        csv_path = cw_dir / f"{name}.csv"
        assert csv_path.exists()
        shutil.copy2(csv_path, tmp_path / "crosswalks" / csv_path.name)

        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            reader = csv.DictReader(fh)
            assert reader.fieldnames == expected_cols
            rows = list(reader)

        assert len(rows) > 0
        for r in rows:
            assert r["cardinality"] in ALLOWED_CARDINALITIES, (
                f"Forbidden cardinality {r['cardinality']!r} in {name}"
            )
            assert r["source_code"] != ""
            if name in source_domains:
                assert r["source_code"] in source_domains[name], (
                    f"Unknown source_code {r['source_code']!r} in {name}"
                )
            if r["cardinality"] == "1:0":
                assert r["target_code"] == ""
            else:
                assert r["target_code"] in target_domains[name], (
                    f"Broken target_code {r['target_code']!r} in {name}"
                )
            rr = r["rule_ref"].strip()
            if rr:
                assert rr.startswith("/rules/") and rr.endswith(".md")
                stub = tmp_path / rr.lstrip("/")
                stub.parent.mkdir(parents=True, exist_ok=True)
                if not stub.exists():
                    stub.write_text("---\ntype: Rule\ntitle: Stub\n---\n", encoding="utf-8")

    # Verify RC-3: Ley 348 2026 -> 2013-2025 deterministic harmonization (29 rows: 18/5/6)
    ley348_cw = _read_csv_rows(cw_dir / "obs_ley348_2013_2025_a_2026.csv")
    assert len(ley348_cw) == 29
    assert sum(1 for r in ley348_cw if r["cardinality"] == "1:1") == 18
    assert sum(1 for r in ley348_cw if r["cardinality"] == "N:1") == 5
    assert sum(1 for r in ley348_cw if r["cardinality"] == "1:0") == 6
    assert {r["target_code"] for r in ley348_cw if r["cardinality"] == "N:1"} == {"DEL348_ABORTO"}

    # Run real odkn.crosswalk.validate_crosswalk_csv asserting ZERO errors AND ZERO warnings!
    bfs = BundleFS(root_dir=tmp_path)
    for name in CROSSWALK_NAMES:
        concept = ConceptEntry(
            concept_id=f"crosswalks/{name}",
            rel_path=f"crosswalks/{name}.md",
            raw=b"",
            doc=OKFDocument(),
        )
        findings = validate_crosswalk_csv(bfs, concept, f"crosswalks/{name}.csv")
        assert findings == [], f"{name}.csv failed odkn crosswalk validator: {findings}"

    # Semantic XKOS proper-subset N:1 cardinality & rule_ref slug alignment checks
    edad_rows = _read_csv_rows(cw_dir / "obs_edad_a_obscd.csv")
    assert sum(1 for r in edad_rows if r["cardinality"] == "N:1") == 21
    assert sum(1 for r in edad_rows if r["cardinality"] == "1:0") == 10
    assert sum(1 for r in edad_rows if r["cardinality"] == "1:1") == 0

    muni_rows = {
        r["source_code"]: r for r in _read_csv_rows(cw_dir / "obs_municipios_a_ine_dpa.csv")
    }
    for locality in ("Arapata", "Ivirgarzama", "Misicuni", "Coña coña", "Zona Sur"):
        assert muni_rows[locality]["cardinality"] == "N:1", (
            f"Sub-municipal locality {locality!r} must be N:1"
        )
    for st_muni in ("OBS_RAW_EMPTY", "1", "2", "4", "17"):
        assert muni_rows[st_muni]["cardinality"] == "1:0"
        assert muni_rows[st_muni]["target_code"] == ""
        assert muni_rows[st_muni]["rule_ref"] == "/rules/regla_calidad_feminicidios_st.md"

    dept_rows = {
        r["source_code"]: r for r in _read_csv_rows(cw_dir / "obs_departamentos_a_ine_dpa.csv")
    }
    for st_dept in (
        "OBS_RAW_EMPTY",
        "Agresión sexual",
        "Celos",
        "Consumo de bebidas alcoholicas",
        "Se desconoce",
    ):
        assert dept_rows[st_dept]["cardinality"] == "1:0"
        assert dept_rows[st_dept]["target_code"] == ""
        assert dept_rows[st_dept]["rule_ref"] == "/rules/regla_calidad_feminicidios_st.md"
    for nat_label in ("Bolivia", "Nacional", "Oficina Nacional"):
        assert dept_rows[nat_label]["cardinality"] == "1:0"
        assert dept_rows[nat_label]["target_code"] == ""
        assert dept_rows[nat_label]["rule_ref"] == "/rules/cobertura_territorial_nacional.md"


def test_reconciliation_report_completeness() -> None:
    report_path = LIVE_PROCESSED_DIR / "reconciliation_report.json"
    raw_text = report_path.read_text(encoding="utf-8")
    assert _STRICT_SPAM_RE.search(raw_text) is None
    report = json.loads(raw_text)

    raw_manifest = json.loads((LIVE_RAW_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert report["generated_at"] == raw_manifest["extracted_at"]
    assert report["source_extracted_at"] == raw_manifest["extracted_at"]

    assert len(report["decimal_thousands_and_truncation_repairs"]) == 7
    assert len(report["bolivia_sum_discrepancies"]) == 4
    assert len(report["eje_dot_thousands_repairs"]) == 6
    assert len(report["feminicidios_st_v1_vs_dashboard_annual"]) == 14
    assert report["st_v1_quarantine_summary"]["total_rows"] == 482
    assert report["st_v1_quarantine_summary"]["total_cases"] == 1183
    assert report["st_v1_quarantine_summary"]["dropped_rows"] == 0
    assert report["st_v1_quarantine_summary"]["shifted_2024_departamento_rows"] == 13
    assert report["st_v1_quarantine_summary"]["numeric_2013_municipio_rows"] == 7
    assert report["trata_y_trafico_reconciliation"]["parity_ok"] is True
    assert report["trata_y_trafico_reconciliation"]["delta"] == 0
    excl = report["excluded_pages_and_spam_sanitization"]
    assert excl["excluded_urls_count"] == 11
    assert "dlp_raw_html_spam_blocks_skipped" in excl
    assert "dlp_raw_html_casino_spam_blocks_skipped" not in excl
    assert report["file_inventory"]["total_csv_count"] == 34
    assert report["file_inventory"]["total_parquet_count"] == 34


def test_cli_transform_offline_determinism(tmp_path: Path) -> None:
    """Running obs-oj transform with dead proxy produces bit-exact parity across all 69 files."""
    out_dir = tmp_path / "processed"
    env = os.environ.copy()
    env["HTTP_PROXY"] = "http://127.0.0.1:1"
    env["HTTPS_PROXY"] = "http://127.0.0.1:1"
    env["ALL_PROXY"] = "http://127.0.0.1:1"
    env["NO_PROXY"] = ""

    obs_oj_bin = Path(sys.executable).parent / "obs-oj"
    proc = subprocess.run(
        [
            str(obs_oj_bin),
            "transform",
            "--raw-dir",
            str(LIVE_RAW_DIR),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--out-dir",
            str(out_dir),
        ],
        cwd=str(PROJECT_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Offline transform failed:\n{proc.stdout}\n{proc.stderr}"

    # Verify bit-exact SHA-256 parity across ALL 69 files (34 CSVs + 34 Parquets + report)
    live_all = sorted(
        p.relative_to(LIVE_PROCESSED_DIR) for p in LIVE_PROCESSED_DIR.rglob("*") if p.is_file()
    )
    tmp_all = sorted(p.relative_to(out_dir) for p in out_dir.rglob("*") if p.is_file())
    assert len(live_all) == 69
    assert live_all == tmp_all
    for rel_path in live_all:
        assert sha256_file(LIVE_PROCESSED_DIR / rel_path) == sha256_file(out_dir / rel_path), (
            f"Non-deterministic output file: {rel_path}"
        )


def test_cli_transform_missing_or_non_dir_inputs_exit_cleanly(tmp_path: Path) -> None:
    """obs-oj transform exits non-zero cleanly (zero traceback, zero partial output) on bad dirs."""
    runner = CliRunner()

    # 1. Missing --raw-dir
    out_raw = tmp_path / "out_missing_raw"
    res_raw = runner.invoke(
        cli,
        [
            "transform",
            "--raw-dir",
            str(tmp_path / "does_not_exist_raw"),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--out-dir",
            str(out_raw),
        ],
    )
    assert res_raw.exit_code != 0
    assert "Traceback (most recent call last)" not in res_raw.output
    assert "Error:" in res_raw.output
    assert "Raw snapshot directory does not exist" in res_raw.output
    assert not out_raw.exists()

    # 2. Missing --ref-dir
    out_ref = tmp_path / "out_missing_ref"
    res_ref = runner.invoke(
        cli,
        [
            "transform",
            "--raw-dir",
            str(LIVE_RAW_DIR),
            "--ref-dir",
            str(tmp_path / "does_not_exist_ref"),
            "--out-dir",
            str(out_ref),
        ],
    )
    assert res_ref.exit_code != 0
    assert "Traceback (most recent call last)" not in res_ref.output
    assert "Error:" in res_ref.output
    assert "Reference snapshot directory does not exist" in res_ref.output
    assert not out_ref.exists()

    # 3. File path passed instead of directory for --raw-dir
    not_a_dir = tmp_path / "regular_file.txt"
    not_a_dir.write_text("not a dir\n", encoding="utf-8")
    out_file = tmp_path / "out_file_raw"
    res_file = runner.invoke(
        cli,
        [
            "transform",
            "--raw-dir",
            str(not_a_dir),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--out-dir",
            str(out_file),
        ],
    )
    assert res_file.exit_code != 0
    assert "Traceback (most recent call last)" not in res_file.output
    assert "Error:" in res_file.output
    assert "not a directory" in res_file.output
    assert not out_file.exists()


def test_cli_transform_empty_or_incomplete_inputs_create_zero_partial_outputs(
    tmp_path: Path,
) -> None:
    """Empty/incomplete --raw-dir or empty --ref-dir creates 0 dirs/files in --out-dir."""
    runner = CliRunner()

    # 1. Empty --raw-dir
    empty_raw = tmp_path / "empty_raw"
    empty_raw.mkdir()
    out_empty_raw = tmp_path / "out_empty_raw"
    res_empty_raw = runner.invoke(
        cli,
        [
            "transform",
            "--raw-dir",
            str(empty_raw),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--out-dir",
            str(out_empty_raw),
        ],
    )
    assert res_empty_raw.exit_code != 0
    assert "Traceback (most recent call last)" not in res_empty_raw.output
    assert "Error:" in res_empty_raw.output
    assert not out_empty_raw.exists()

    # 2. Incomplete --raw-dir (manifest.json present, required raw files missing)
    partial_raw = tmp_path / "partial_raw"
    partial_raw.mkdir()
    (partial_raw / "manifest.json").write_text('{"artifacts": []}\n', encoding="utf-8")
    out_partial_raw = tmp_path / "out_partial_raw"
    res_partial_raw = runner.invoke(
        cli,
        [
            "transform",
            "--raw-dir",
            str(partial_raw),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--out-dir",
            str(out_partial_raw),
        ],
    )
    assert res_partial_raw.exit_code != 0
    assert "Traceback (most recent call last)" not in res_partial_raw.output
    assert "Error:" in res_partial_raw.output
    assert not out_partial_raw.exists()

    # 3. Empty --ref-dir
    empty_ref = tmp_path / "empty_ref"
    empty_ref.mkdir()
    out_empty_ref = tmp_path / "out_empty_ref"
    res_empty_ref = runner.invoke(
        cli,
        [
            "transform",
            "--raw-dir",
            str(LIVE_RAW_DIR),
            "--ref-dir",
            str(empty_ref),
            "--out-dir",
            str(out_empty_ref),
        ],
    )
    assert res_empty_ref.exit_code != 0
    assert "Traceback (most recent call last)" not in res_empty_ref.output
    assert "Error:" in res_empty_ref.output
    assert not out_empty_ref.exists()


@pytest.mark.tier5
def test_clean_text_blocks_ipi_html_comment_reassembly() -> None:
    """Zero-width/BOM split and nested HTML comments cannot reassemble past scan_ipi."""
    payloads = (
        "<\u200b!-- hidden injection -->",
        "<!\u200b-- hidden injection -->",
        "<!\ufeff-- hidden injection -->",
        "&lt;!\u200b-- hidden injection --&gt;",
        "<!<!--a-->-- hidden injection -->",
    )
    for payload in payloads:
        for strip_html in (False, True):
            cleaned, ipi_count, _ = clean_text_with_stats(payload, strip_html=strip_html)
            assert scan_ipi(cleaned) == "", (
                f"IPI bypass for {payload!r} (strip_html={strip_html}): {cleaned!r}"
            )
            assert ipi_count > 0, f"Expected ipi_count > 0 for {payload!r}"


@pytest.mark.tier5
def test_find_spam_tokens_matches_unified_tokens() -> None:
    """SPAM_REGEX catches viperwin, monster-win, and casino consistently across all modules."""
    for token in ("viperwin", "monster-win", "casino", "fontane", "aviamasters", "kmspico"):
        assert token in find_spam_tokens(f"Texto con {token} inyectado")


@pytest.mark.tier5
def test_repair_chart_count_rejects_non_finite_none_negative_and_zero_ref() -> None:
    """repair_chart_count raises ValueError on invalid numeric edge cases."""
    bad_inputs: list[tuple[object, int]] = [
        (float("inf"), 1000),
        (float("-inf"), 1000),
        (float("nan"), 1000),
        (None, 1000),
        ("123", 1000),
        (-5, 1000),
        (-1.5, 1000),
        (9.22, 0),
        (10, -1),
        (True, 1000),
        (10, True),
    ]
    for raw_val, ref_sum in bad_inputs:
        with pytest.raises(ValueError):
            repair_chart_count(
                raw_val,  # type: ignore[arg-type]
                ref_sum,
                source="test",
                domain="test",
                field_or_key="k",
            )


@pytest.mark.tier5
def test_slice_horizontal_wdtable_and_gmaps_bounds_raise_value_error() -> None:
    """Out-of-bounds value_cols and out-of-Bolivia coords raise ValueError (not Index/Assert)."""
    with pytest.raises(ValueError, match="out of bounds"):
        slice_horizontal_wdtable(
            headers=["h0", "h1"],
            data_rows=[["k", "1", "2"]],
            key_col=0,
            value_cols=[1, 5],
        )

    with pytest.raises(ValueError, match="out of Bolivia bounds"):
        parse_google_maps_field(
            '<a href="https://maps.google.com/?q=40.7128,-74.0060">NYC</a>'
        )


@pytest.mark.tier5
def test_tier2_url_parsers_reject_javascript_and_arbitrary_host_injection() -> None:
    """WhatsApp and DLP self-linked extractors strictly enforce http(s) scheme and OBS host."""
    from obs_oj.transform.tier2 import (
        _extract_self_linked_enrichment,
        _parse_phone_and_whatsapp,
    )

    # 1. WhatsApp parser rejects javascript:, data:, and schemeless links; keeps https://
    malicious_phone_html = (
        '<a href="javascript:alert(\'whatsapp\')">12345</a> '
        '<a href="data:text/html,whatsapp">67890</a> '
        '<a href="https://api.whatsapp.com/send?phone=59170000000">WA</a>'
    )
    phone_text, wa_urls = _parse_phone_and_whatsapp(malicious_phone_html)
    assert "12345" in phone_text
    assert "javascript:" not in wa_urls.lower()
    assert "data:" not in wa_urls.lower()
    assert wa_urls == "https://api.whatsapp.com/send?phone=59170000000"

    js_only_phone, js_only_wa = _parse_phone_and_whatsapp(
        '<a href="javascript:alert(\'whatsapp\')">555-1234</a>'
    )
    assert js_only_phone == "555-1234"
    assert js_only_wa == ""

    # 2. DLP self-linked enrichment rejects javascript:// and spoofed evil.example host
    evil_dlp_html = (
        '<div class="entry-content">'
        '<a href="javascript://obs.organojudicial.gob.bo/wp-content/uploads/evil.pdf">JS</a>'
        '<a href="https://evil.example/obs.organojudicial.gob.bo/wp-content/uploads/evil.pdf">H</a>'
        '<a href="https://obs.organojudicial.gob.bo.evil.com/wp-content/uploads/evil.pdf">S</a>'
        '<a href="https://obs.organojudicial.gob.bo/other/file.pdf">P</a>'
        "</div>"
    )
    rec_pdf, _autor, _hits = _extract_self_linked_enrichment(evil_dlp_html)
    assert rec_pdf == ""

    good_dlp_html = (
        '<div class="entry-content">'
        '<a href="https://evil.example/obs.organojudicial.gob.bo/wp-content/uploads/evil.pdf">H</a>'
        '<a href="https://obs.organojudicial.gob.bo/wp-content/uploads/2025/doc.pdf">OK</a>'
        "</div>"
    )
    rec_pdf_ok, _, _ = _extract_self_linked_enrichment(good_dlp_html)
    assert rec_pdf_ok == "https://obs.organojudicial.gob.bo/wp-content/uploads/2025/doc.pdf"


@pytest.mark.tier5
def test_tier2_url_sanitizers_enforce_host_allowlists_case_ipi_and_dot_segments() -> None:
    """A3-01: Google Maps, WhatsApp, and BJ attachment parsers block host/XSS/dot-segment leaks."""
    from obs_oj.extract.tier2_bj import resolve_bj_attachment_url
    from obs_oj.transform.tier2 import (
        _OBS_ALLOWED_HOSTS,
        _parse_bj_attachments,
        _parse_phone_and_whatsapp,
        _sanitize_allowed_url,
    )

    # 1. Google Maps: hostless https://, uppercase HTTPS://, IPI, and external host
    assert parse_google_maps_field('<a href="https://">empty</a>') == ("", None, None)
    url_upper, lat_u, lon_u = parse_google_maps_field(
        '<a href="HTTPS://www.google.com/maps/@-16.5,-68.1">LP</a>'
    )
    assert url_upper == "https://www.google.com/maps/@-16.5,-68.1"
    assert (lat_u, lon_u) == (-16.5, -68.1)

    url_bare_upper, lat_bu, lon_bu = parse_google_maps_field(
        "HTTPS://www.google.com.bo/maps/@-16.5,-68.1"
    )
    assert url_bare_upper == "https://www.google.com.bo/maps/@-16.5,-68.1"
    assert (lat_bu, lon_bu) == (-16.5, -68.1)

    url_ipi, lat_i, lon_i = parse_google_maps_field(
        '<a href="https://www.google.com/maps/\u200b@-16.5,-68.1">IPI</a>'
    )
    assert "\u200b" not in url_ipi
    assert url_ipi == "https://www.google.com/maps/@-16.5,-68.1"
    assert (lat_i, lon_i) == (-16.5, -68.1)

    assert parse_google_maps_field(
        '<a href="https://evil.example/maps/@-16.5,-68.1">Evil</a>'
    ) == ("", None, None)

    # 2. WhatsApp: substring "whatsapp" on evil host rejected; official host accepted
    _, wa_evil = _parse_phone_and_whatsapp(
        '<a href="https://evil.example/phish?ref=whatsapp">70000000</a>'
    )
    assert wa_evil == ""
    _, wa_ok = _parse_phone_and_whatsapp('<a href="https://wa.me/59170000000">WA</a>')
    assert wa_ok == "https://wa.me/59170000000"

    # 3. BJ attachments & OBS URL sanitizer: strip /../ dot-segments and block evil schemes/hosts
    resolved_norm = resolve_bj_attachment_url(
        "../wp-content/anexos/archivos/normas/", "sub/../../evil.pdf"
    )
    assert "/../" not in resolved_norm
    assert resolved_norm == (
        "https://obs.organojudicial.gob.bo/wp-content/anexos/archivos/normas/evil.pdf"
    )

    p_url, all_urls, cnt, _ = _parse_bj_attachments(
        [
            {"archivo": "sub/../../doc.pdf", "nombre": "Doc"},
            {"archivo": "javascript:alert(1)", "nombre": "XSS"},
            {"archivo": "https://evil.example/a.pdf", "nombre": "Evil"},
        ],
        "../wp-content/anexos/archivos/normas/",
    )
    assert cnt == 1
    assert "/../" not in p_url
    assert "javascript:" not in all_urls.lower()
    assert "evil.example" not in all_urls.lower()
    assert _sanitize_allowed_url(
        "https://obs.organojudicial.gob.bo/a/../b.pdf", allowed_hosts=_OBS_ALLOWED_HOSTS
    ) == ""
    assert _sanitize_allowed_url(
        "https://obs.organojudicial.gob.bo/%2e%2e/b.pdf", allowed_hosts=_OBS_ALLOWED_HOSTS
    ) == ""


@pytest.mark.tier5
def test_assert_tree_confined_blocks_indirection_and_handles_cycles(tmp_path: Path) -> None:
    """A3-02: Recursive confinement blocks symlink indirection and survives intra-root cycles."""
    from obs_oj.transform.io import assert_tree_confined

    outside = tmp_path / "outside.txt"
    outside.write_text("SECRET\n", encoding="utf-8")

    root = tmp_path / "root"
    (root / "sub").mkdir(parents=True)
    (root / "hidden").mkdir(parents=True)
    (root / "hidden" / "escape.txt").symlink_to(outside)
    (root / "sub" / "link_to_hidden").symlink_to(Path("..") / "hidden")

    with pytest.raises(ValueError, match="escapes root directory"):
        assert_tree_confined(root, "Test snapshot")

    # Remove escape and add an intra-root directory cycle -> must succeed without RecursionError
    (root / "hidden" / "escape.txt").unlink()
    (root / "hidden" / "cycle").symlink_to(Path("..") / "sub")
    assert_tree_confined(root, "Test snapshot")


@pytest.mark.tier5
def test_transform_io_int64_overflow_nul_bytes_and_csv_error(tmp_path: Path) -> None:
    """A3-03: int64 overflow, NUL bytes, and oversized ref CSV fields raise ValueError cleanly."""
    import pyarrow as pa

    from obs_oj.transform.io import _read_ref_csv, write_csv_and_parquet

    schema = pa.schema([("id", pa.string()), ("n", pa.int64())])
    for overflow_val in (1 << 63, -(1 << 63) - 1, 99_999_999_999_999_999_999_999):
        with pytest.raises(ValueError, match="signed 64-bit BIGINT"):
            write_csv_and_parquet(
                kind="dataset",
                name="overflow_test",
                csv_path=tmp_path / "ov.csv",
                parquet_path=tmp_path / "ov.parquet",
                rows=[{"id": "1", "n": overflow_val}],
                schema=schema,
            )

    # NUL byte stripped by clean_text_with_stats and rejected by write_csv_and_parquet
    cleaned, _, _ = clean_text_with_stats("abc\x00def")
    assert "\x00" not in cleaned
    assert cleaned == "abcdef"
    with pytest.raises(ValueError, match="NUL byte"):
        write_csv_and_parquet(
            kind="dataset",
            name="nul_test",
            csv_path=tmp_path / "nul.csv",
            parquet_path=tmp_path / "nul.parquet",
            rows=[{"id": "bad\x00id", "n": 1}],
            schema=schema,
        )

    # Oversized field (>131072 bytes) in ref CSV raises ValueError (not raw _csv.Error)
    huge_csv = tmp_path / "huge.csv"
    huge_csv.write_text("codigo_ine,departamento\n01," + ("A" * 140_000) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Malformed reference CSV"):
        _read_ref_csv(huge_csv, required_cols=("codigo_ine", "departamento"), ref_root=tmp_path)


@pytest.mark.tier5
def test_tier2_url_sanitizer_blocks_authority_confusion_userinfo_and_double_encoding() -> None:
    """A4-01: Block authority confusion (\\@), userinfo, whitespace, backslashes & double-enc."""
    from obs_oj.transform.tier2 import (
        _GMAPS_ALLOWED_HOSTS,
        _OBS_ALLOWED_HOSTS,
        _WHATSAPP_ALLOWED_HOSTS,
        _parse_phone_and_whatsapp,
        _resolve_and_sanitize_obs_attachment,
        _sanitize_allowed_url,
    )

    evil_obs_urls = (
        "https://evil.example\\@obs.organojudicial.gob.bo/phish.pdf",
        "https://evil.example@obs.organojudicial.gob.bo/phish.pdf",
        "https://user:pass@obs.organojudicial.gob.bo/phish.pdf",
        "https://obs.organojudicial.gob.bo/%252e%252e/secret.pdf",
        "https://obs.organojudicial.gob.bo/a%252f..%252fb.pdf",
        "https://obs.organojudicial.gob.bo/a\\..\\b.pdf",
        "https://obs.organojudicial.gob.bo/a%5c..%5cb.pdf",
        "https://obs.organojudicial.gob.bo/a%255c..%255cb.pdf",
        "https://obs.organojudicial.gob.bo/a/..\\b.pdf",
        "https://obs.organojudicial.gob.bo/file name.pdf",
        "https://obs.organojudicial.gob.bo/%2525252525252e%2525252525252e/x.pdf",
    )
    for bad in evil_obs_urls:
        assert _sanitize_allowed_url(bad, allowed_hosts=_OBS_ALLOWED_HOSTS) == "", (
            f"Expected rejection for {bad!r}"
        )

    assert (
        _sanitize_allowed_url(
            "https://evil.example\\@wa.me/59170000000", allowed_hosts=_WHATSAPP_ALLOWED_HOSTS
        )
        == ""
    )
    _, wa_confused = _parse_phone_and_whatsapp(
        '<a href="https://evil.example\\@wa.me/59170000000">70000000</a>'
    )
    assert wa_confused == ""

    assert (
        _sanitize_allowed_url(
            "https://evil.example\\@www.google.com/maps/@-16.5,-68.1",
            allowed_hosts=_GMAPS_ALLOWED_HOSTS,
        )
        == ""
    )
    assert parse_google_maps_field(
        '<a href="https://evil.example\\@www.google.com/maps/@-16.5,-68.1">LP</a>'
    ) == ("", None, None)

    for bad_rel in (
        "%252e%252e/secret.pdf",
        "a%252f..%252fb.pdf",
        "a\\..\\b.pdf",
        "a%5c..%5cb.pdf",
    ):
        assert _resolve_and_sanitize_obs_attachment("../wp-content/anexos/", bad_rel) == ""

    # Legitimate URL with percent-encoded accented filename remains preserved
    valid = "https://obs.organojudicial.gob.bo/wp-content/uploads/Resoluci%C3%B3n%201.pdf"
    assert _sanitize_allowed_url(valid, allowed_hosts=_OBS_ALLOWED_HOSTS) == valid


@pytest.mark.tier5
def test_write_csv_and_hygiene_reject_oversized_cells_as_value_error(tmp_path: Path) -> None:
    """A4-02: write_csv_and_parquet and _verify_processed_hygiene turn csv.Error into ValueError."""
    import pyarrow as pa

    from obs_oj.transform.io import WrittenTableMeta, write_csv_and_parquet
    from obs_oj.transform.pipeline import _verify_processed_hygiene

    schema = pa.schema([("id", pa.string()), ("txt", pa.string())])
    with pytest.raises(ValueError, match="CSV field size limit"):
        write_csv_and_parquet(
            kind="dataset",
            name="oversized_test",
            csv_path=tmp_path / "big.csv",
            parquet_path=tmp_path / "big.parquet",
            rows=[{"id": "1", "txt": "A" * 140_000}],
            schema=schema,
        )

    # Also verify _verify_processed_hygiene converts raw csv.Error directly into ValueError
    raw_big = tmp_path / "manual_big.csv"
    raw_big.write_text("id,txt\n1," + ("B" * 140_000) + "\n", encoding="utf-8")
    meta = WrittenTableMeta(
        kind="dataset",
        name="manual_big",
        csv_path=raw_big,
        parquet_path=tmp_path / "manual_big.parquet",
        rows=1,
        columns=("id", "txt"),
        csv_sha256="0" * 64,
        parquet_sha256="0" * 64,
    )
    with pytest.raises(ValueError, match="Malformed CSV"):
        _verify_processed_hygiene([meta])


@pytest.mark.tier5
def test_xlsx_loaders_and_audit_handle_corrupt_deflate_and_nonfinite_floats(
    tmp_path: Path,
) -> None:
    """A4-03: Corrupt DEFLATE stream and 1e309 cell raise ValueError (not zlib/OverflowError)."""
    import zipfile

    import openpyxl

    from obs_oj.transform.reconcile import ReconciliationContext, audit_ley348_workbooks
    from obs_oj.transform.tier1 import _load_xlsx_sheets

    src = tmp_path / "sample.xlsx"
    wb = openpyxl.Workbook()
    wb.active.append(["Delito", "La Paz"])
    wb.active.append(["Violencia", 9.22])
    wb.save(src)

    # 1. Corrupt DEFLATE payload of xl/workbook.xml -> ValueError in both loaders
    with zipfile.ZipFile(src, "r") as zf:
        info = zf.getinfo("xl/workbook.xml")
        raw = bytearray(src.read_bytes())
        off = info.header_offset
        fname_len = int.from_bytes(raw[off + 26 : off + 28], "little")
        extra_len = int.from_bytes(raw[off + 28 : off + 30], "little")
        start = off + 30 + fname_len + extra_len
        for i in range(start, min(start + 24, start + info.compress_size)):
            raw[i] ^= 0xFF

    bad_zip = tmp_path / "bad_deflate.xlsx"
    bad_zip.write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="Invalid or corrupt XLSX"):
        _load_xlsx_sheets(bad_zip)

    raw_dir_deflate = tmp_path / "raw_deflate"
    target_3359 = raw_dir_deflate / "tier1_media" / "files" / "3359_2026-3.xlsx"
    target_3359.parent.mkdir(parents=True, exist_ok=True)
    target_3359.write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="Invalid or corrupt workbook"):
        audit_ley348_workbooks(raw_dir_deflate, ReconciliationContext())

    # 2. Replace numeric cell <v>9.22</v> with <v>1e309</v> (inf) -> ValueError (not OverflowError)
    raw_dir_inf = tmp_path / "raw_inf"
    inf_3359 = raw_dir_inf / "tier1_media" / "files" / "3359_2026-3.xlsx"
    inf_3359.parent.mkdir(parents=True, exist_ok=True)
    import re

    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(inf_3359, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                xml_txt, count = re.subn(
                    r"<v>[0-9.]+</v>", "<v>1e309</v>", data.decode("utf-8"), count=1
                )
                assert count == 1
                data = xml_txt.encode("utf-8")
            zout.writestr(item, data)

    with pytest.raises(ValueError, match="Non-finite float value"):
        audit_ley348_workbooks(raw_dir_inf, ReconciliationContext())


@pytest.mark.tier5
@pytest.mark.parametrize(
    ("member", "payload"),
    [
        ("[Content_Types].xml", b"<Types><broken"),
        ("xl/styles.xml", b"<styleSheet><broken"),
        ("xl/workbook.xml", b"<workbook><broken"),
        ("xl/_rels/workbook.xml.rels", b"<Relationships><broken"),
        (
            "xl/workbook.xml",
            (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
                b' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                b'<sheets><sheet sheetId="1" r:id="rId1"/></sheets></workbook>'
            ),
        ),
        (
            "xl/workbook.xml",
            (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
                b' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                b'<sheets><sheet name="S1" sheetId="abc" r:id="rId1"/></sheets></workbook>'
            ),
        ),
    ],
)
def test_xlsx_transform_loaders_convert_lxml_syntax_and_type_errors_to_value_error(
    tmp_path: Path, member: str, payload: bytes
) -> None:
    """A5-02: _load_xlsx_sheets & audit_ley348_workbooks convert XMLSyntaxError/TypeError."""
    import zipfile

    import openpyxl

    from obs_oj.transform.reconcile import ReconciliationContext, audit_ley348_workbooks
    from obs_oj.transform.tier1 import _load_xlsx_sheets

    src = tmp_path / "base.xlsx"
    wb = openpyxl.Workbook()
    wb.active.append(["Delito", "La Paz"])
    wb.active.append(["Violencia", 9.22])
    wb.save(src)

    raw_dir = tmp_path / "raw_a5_02"
    mut_xlsx = raw_dir / "tier1_media" / "files" / "3359_2026-3.xlsx"
    mut_xlsx.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(src, "r") as zin, zipfile.ZipFile(mut_xlsx, "w") as zout:
        for item in zin.infolist():
            data = payload if item.filename == member else zin.read(item.filename)
            zout.writestr(item, data)

    with pytest.raises(ValueError, match="Invalid or corrupt XLSX"):
        _load_xlsx_sheets(mut_xlsx)
    with pytest.raises(ValueError, match="Invalid or corrupt workbook"):
        audit_ley348_workbooks(raw_dir, ReconciliationContext())


@pytest.mark.tier5
def test_parse_google_maps_field_rejects_disallowed_url_coords_while_keeping_0x_fragments() -> None:
    """A5-03: Rejected URLs yield ('', None, None); schemeless 0x...!... fragments keep coords."""
    for bad_html in (
        '<a href="https://evil.example/maps/@-16.5,-68.1">Evil</a>',
        '<a href="https://evil.example/phish/!3d-19.04!4d-65.25">Evil3d</a>',
        '<a href="javascript:alert(1)//@-16.5,-68.1">XSS</a>',
        '<a href="data:text/html,!3d-16.5!4d-68.1">Data</a>',
        '<a href="https://evil.example\\@www.google.com/maps/@-16.5,-68.1">AuthConf</a>',
        '<a href="//evil.example/maps/@-16.5,-68.1">ProtoRel</a>',
        '<a href="evil.example/maps/@-16.5,-68.1">SchemelessHost</a>',
        '<a href="0x41beaff01d50bba6!2m2!1d-68.1461113!2d-16.4960181 evil">Space</a>',
    ):
        assert parse_google_maps_field(bad_html) == ("", None, None), (
            f"Leaked coordinates for {bad_html!r}"
        )

    # Both live schemeless truncated Google Maps 0x...!... fragments remain intact
    u1, lat1, lon1 = parse_google_maps_field(
        '<a href="0xcccc34ed9b63735d!2m2!1d-64.6994212!2d-21.5487016!3e0!5m1!1e4?hl=es">Ver</a>'
    )
    assert u1 == ""
    assert lat1 == pytest.approx(-21.5487016)
    assert lon1 == pytest.approx(-64.6994212)

    u2, lat2, lon2 = parse_google_maps_field(
        '<a href="0x41beaff01d50bba6!2m2!1d-68.1461113!2d-16.4960181?hl=es">Ver</a>'
    )
    assert u2 == ""
    assert lat2 == pytest.approx(-16.4960181)
    assert lon2 == pytest.approx(-68.1461113)



