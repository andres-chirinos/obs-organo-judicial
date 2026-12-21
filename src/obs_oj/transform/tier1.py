"""Tier 1 statistical dashboard & st/v1 microdata transformations (F07, F08, F09)."""

from __future__ import annotations

import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
import pyarrow as pa
from lxml.etree import XMLSyntaxError
from openpyxl.utils.exceptions import InvalidFileException

from obs_oj.transform.classifications import (
    map_cargo_oep,
    map_cargo_tcp,
    map_causa_acoso,
    map_causa_muerte,
    map_edad_st_v1,
    map_estado_causa,
    map_ley263_offense,
    map_ley348_offense,
    map_rango_etario_feminicidio,
    map_rango_etario_huerfanos,
    map_rango_etario_infanticidio,
    map_relacion_agresor,
)
from obs_oj.transform.crosswalks import CrosswalkMaps
from obs_oj.transform.io import ReferenceData, WrittenTableMeta, write_csv_and_parquet
from obs_oj.transform.reconcile import (
    ReconciliationContext,
    audit_ley348_workbooks,
    repair_chart_count,
)
from obs_oj.transform.text import clean_text, parse_spanish_int, strip_accents

_YEAR_RE = re.compile(r"\b(20\d{2})\b")
_STRICT_ASCII_INT_RE = re.compile(r"^-?[0-9]+$")


def _parse_strict_chart_int(val: Any, context: str) -> int:
    """Strictly parse a chart year/count integer, rejecting None, bool, NaN, and non-integers."""
    if val is None or isinstance(val, bool):
        raise ValueError(f"Expected integer for {context}, got {val!r}")
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        if not math.isfinite(val) or not val.is_integer():
            raise ValueError(f"Expected finite integer for {context}, got {val!r}")
        return int(val)
    if isinstance(val, str):
        cleaned = clean_text(val, prevent_formula=False)
        if not _STRICT_ASCII_INT_RE.fullmatch(cleaned):
            raise ValueError(f"Invalid integer {val!r} for {context}")
        return int(cleaned)
    raise ValueError(f"Expected integer for {context}, got {type(val).__name__}")

# ---------------------------------------------------------------------------
# Explicit PyArrow Schemas for all 10 Tier 1 Datasets
# ---------------------------------------------------------------------------

FEMINICIDIOS_SERIES_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("dimension", pa.string()),
        ("categoria_raw", pa.string()),
        ("categoria_canonica", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("codigo_ine_municipio", pa.string()),
        ("cantidad", pa.int64()),
        ("fuente_origen", pa.string()),
        ("nota_corte", pa.string()),
    ]
)

HUERFANOS_SCHEMA = pa.schema(
    [
        ("periodo", pa.string()),
        ("anio", pa.int64()),
        ("dimension", pa.string()),
        ("categoria_raw", pa.string()),
        ("categoria_canonica", pa.string()),
        ("cantidad", pa.int64()),
        ("fuente_origen", pa.string()),
    ]
)

FEMINICIDIOS_MICRODATOS_ST_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("delito_raw", pa.string()),
        ("delito_cod", pa.string()),
        ("sexo_victima_raw", pa.string()),
        ("sexo_cod", pa.string()),
        ("edad_victima_raw", pa.string()),
        ("rango_etario_cod", pa.string()),
        ("relacion_agresor_raw", pa.string()),
        ("relacion_agresor_cod", pa.string()),
        ("numero_hijos_raw", pa.string()),
        ("numero_hijos_num", pa.int64()),
        ("causa_muerte_raw", pa.string()),
        ("causa_muerte_cod", pa.string()),
        ("departamento_raw", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("municipio_raw", pa.string()),
        ("codigo_ine_municipio", pa.string()),
        ("estado_causa_raw", pa.string()),
        ("estado_causa_cod", pa.string()),
        ("cantidad", pa.int64()),
        ("es_registro_cuarentena", pa.bool_()),
        ("motivo_cuarentena", pa.string()),
        ("fuente_origen", pa.string()),
    ]
)

DELITOS_LEY348_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("nivel_territorial", pa.string()),
        ("territorio_raw", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("delito_raw", pa.string()),
        ("delito_cod", pa.string()),
        ("esquema_taxonomico", pa.string()),
        ("cantidad", pa.int64()),
        ("fue_reparado", pa.bool_()),
        ("fuente_origen", pa.string()),
    ]
)

INFANTICIDIOS_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("dimension", pa.string()),
        ("categoria_raw", pa.string()),
        ("categoria_canonica", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("cantidad", pa.int64()),
        ("fuente_origen", pa.string()),
    ]
)

ACOSO_POLITICO_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("fuente_institucional", pa.string()),
        ("dimension", pa.string()),
        ("categoria_raw", pa.string()),
        ("categoria_canonica", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("cantidad", pa.int64()),
        ("fuente_origen", pa.string()),
    ]
)

TRATA_Y_TRAFICO_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("periodo_corte", pa.string()),
        ("departamento_raw", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("delito_raw", pa.string()),
        ("delito_cod", pa.string()),
        ("cantidad", pa.int64()),
        ("fuente_origen", pa.string()),
    ]
)

AUDITORIAS_JURIDICAS_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("nivel_territorial", pa.string()),
        ("territorio_raw", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("tipo_actuacion", pa.string()),
        ("actuaciones_realizadas", pa.int64()),
        ("servidores_resp_disciplinaria", pa.int64()),
        ("servidores_resp_penal", pa.int64()),
        ("fuente_origen", pa.string()),
    ]
)

CAPACITACIONES_EJE_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("dimension", pa.string()),
        ("cargo_judicial_raw", pa.string()),
        ("cargo_judicial_cod", pa.string()),
        ("cantidad", pa.int64()),
        ("fuente_origen", pa.string()),
    ]
)

PERSONAL_TCP_SCHEMA = pa.schema(
    [
        ("anio", pa.int64()),
        ("cargo_tcp_raw", pa.string()),
        ("cargo_tcp_cod", pa.string()),
        ("sexo_raw", pa.string()),
        ("sexo_cod", pa.string()),
        ("cantidad", pa.int64()),
        ("fuente_origen", pa.string()),
    ]
)


def _load_json(path: Path) -> dict[str, Any]:
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Malformed JSON in {path}: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object in {path}, got {type(parsed).__name__}")
    return parsed


def _require_key(obj: dict[str, Any], key: str, context: str) -> Any:
    if not isinstance(obj, dict) or key not in obj:
        raise ValueError(f"Missing required key {key!r} in {context}")
    return obj[key]


def _require_list(obj: dict[str, Any], key: str, context: str) -> list[Any]:
    val = _require_key(obj, key, context)
    if not isinstance(val, list):
        raise ValueError(
            f"Expected list for key {key!r} in {context}, got {type(val).__name__}"
        )
    return val


def _extract_year_from_header(hdr: str, context: str) -> int:
    m = _YEAR_RE.search(str(hdr))
    if not m:
        raise ValueError(f"No 4-digit year found in header {hdr!r} ({context})")
    return int(m.group(1))


def _load_xlsx_sheets(
    path: Path, sheet_names: tuple[str, ...] | None = None
) -> dict[str, list[tuple[Any, ...]]]:
    try:
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        try:
            targets = list(sheet_names) if sheet_names is not None else [wb.sheetnames[0]]
            out: dict[str, list[tuple[Any, ...]]] = {}
            for name in targets:
                if name not in wb.sheetnames:
                    raise ValueError(f"Missing worksheet {name!r} in {path}")
                out[name] = list(wb[name].iter_rows(values_only=True))
            return out
        finally:
            wb.close()
    except ValueError:
        raise
    except (
        zipfile.BadZipFile,
        InvalidFileException,
        KeyError,
        IndexError,
        ET.ParseError,
        XMLSyntaxError,
        TypeError,
        OSError,
        zlib.error,
        EOFError,
    ) as exc:
        raise ValueError(f"Invalid or corrupt XLSX workbook {path}: {exc}") from exc


def _chart_cats_and_data(
    chart_obj: dict[str, Any], series_idx: int = 0
) -> tuple[list[str], list[Any]]:
    if not isinstance(chart_obj, dict):
        raise ValueError(f"Malformed chart object: expected dict, got {type(chart_obj).__name__}")
    cid = chart_obj.get("chart_id")
    render_data = chart_obj.get("render_data")
    opts = render_data.get("options") if isinstance(render_data, dict) else None
    if not isinstance(opts, dict):
        raise ValueError(f"Missing render_data.options in chart {cid!r}")
    xaxis = opts.get("xAxis")
    cats_raw = xaxis.get("categories") if isinstance(xaxis, dict) else None
    series_list = opts.get("series")
    if not isinstance(cats_raw, list) or not isinstance(series_list, list):
        raise ValueError(f"Missing xAxis.categories or series list in chart {cid!r}")
    if series_idx < 0 or series_idx >= len(series_list):
        raise ValueError(f"Series index {series_idx} out of range in chart {cid!r}")
    series_obj = series_list[series_idx]
    if not isinstance(series_obj, dict) or not isinstance(series_obj.get("data"), list):
        raise ValueError(f"Missing series[{series_idx}].data list in chart {cid!r}")
    cats = list(cats_raw)
    data = list(series_obj["data"])
    if len(cats) != len(data):
        raise ValueError(
            f"Chart {cid} length mismatch: {len(cats)} cats vs {len(data)} data"
        )
    return cats, data


def slice_horizontal_wdtable(
    headers: list[str],
    data_rows: list[list[Any]],
    *,
    key_col: int,
    value_cols: list[int],
) -> list[tuple[str, str, int]]:
    """Slice one horizontally packed sub-table from a wpDataTable without column contamination.

    Retains ONLY rows where `row[key_col]` is non-empty after stripping, returning
    `(key_raw, header_text, parsed_int)` tuples.
    """
    if not isinstance(headers, list) or not isinstance(data_rows, list):
        raise ValueError("slice_horizontal_wdtable requires list headers and list data_rows")
    if key_col < 0:
        raise ValueError(f"Invalid negative key_col: {key_col}")
    for vcol in value_cols:
        if vcol < 0 or vcol >= len(headers):
            raise ValueError(
                f"value_col index {vcol} out of bounds for headers of length {len(headers)}"
            )

    results: list[tuple[str, str, int]] = []
    for row in data_rows:
        if not isinstance(row, list):
            raise ValueError(f"Malformed wdtable row: expected list, got {type(row).__name__}")
        if key_col >= len(row):
            continue
        raw_key = row[key_col]
        if raw_key is None:
            continue
        key_clean = clean_text(raw_key, prevent_formula=True)
        if not key_clean:
            continue
        for vcol in value_cols:
            if vcol >= len(row):
                continue
            val, _ = parse_spanish_int(row[vcol])
            results.append((key_clean, str(headers[vcol]), val))
    return results


# ---------------------------------------------------------------------------
# 1. Feminicidios Series + Huérfanos + st/v1 Microdata
# ---------------------------------------------------------------------------


def build_feminicidios_and_huerfanos(
    raw_dir: Path,
    ref: ReferenceData,
    cw_maps: CrosswalkMaps,
    ctx: ReconciliationContext,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Build feminicidios_series, huerfanos_feminicidio, and feminicidios_microdatos_st."""
    fem_charts = _load_json(raw_dir / "tier1_dashboard" / "feminicidios_charts.json")
    wdt_13 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_13.json")
    wdt_48 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_48.json")
    wdt_50 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_50.json")

    fem_rows: list[dict[str, Any]] = []

    # --- A. total_nacional (2013-2026 from c1 / wdtable_13, sum=1,423) ---
    dashboard_annual: dict[int, int] = {}
    for row in _require_list(wdt_13, "data", "wdtable_13.json"):
        if not isinstance(row, list) or len(row) < 3:
            raise ValueError(f"Malformed row in wdtable_13.json: {row!r}")
        anio = int(clean_text(row[1], prevent_formula=False))
        qty, _ = parse_spanish_int(row[2])
        dashboard_annual[anio] = qty
        fem_rows.append(
            {
                "anio": anio,
                "dimension": "total_nacional",
                "categoria_raw": "Bolivia",
                "categoria_canonica": "Bolivia",
                "codigo_ine_departamento": "",
                "codigo_ine_municipio": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_13;wpDataChart_1",
                "nota_corte": "Serie anual oficial 2013-2026",
            }
        )
    # Cross-check c1 matches wdtable_13
    c1_cats, c1_vals = _chart_cats_and_data(_require_key(fem_charts, "1", "feminicidios_charts"))
    c1_map = {
        _parse_strict_chart_int(y, "feminicidios c1 year"): _parse_strict_chart_int(
            v, "feminicidios c1 count"
        )
        for y, v in zip(c1_cats, c1_vals, strict=True)
    }
    if c1_map != dashboard_annual:
        raise ValueError(f"c1 vs wdtable_13 mismatch: {c1_map} vs {dashboard_annual}")
    if sum(dashboard_annual.values()) != 1423:
        raise ValueError(
            f"Expected feminicidios annual sum 1423, got {sum(dashboard_annual.values())}"
        )

    # --- B. departamento (2013-2026; freshest: wdtable_48 for 2013-2025, c339 for 2026) ---
    wdt48_headers: list[str] = _require_list(wdt_48, "headers", "wdtable_48.json")
    wdt48_dept_sums: dict[int, int] = defaultdict(int)
    wdt48_by_year: dict[int, list[tuple[str, int]]] = defaultdict(list)
    for row in _require_list(wdt_48, "data", "wdtable_48.json"):
        if not isinstance(row, list):
            raise ValueError(f"Malformed row in wdtable_48.json: {row!r}")
        dept_raw = clean_text(row[1], prevent_formula=True) if len(row) > 1 else ""
        if not dept_raw:
            continue
        for col_idx in range(2, len(wdt48_headers)):
            m = _YEAR_RE.search(str(wdt48_headers[col_idx]))
            if not m:
                continue
            yr = int(m.group(1))
            if col_idx >= len(row):
                raise ValueError(f"Truncated row in wdtable_48.json for year {yr}: {row!r}")
            qty, _ = parse_spanish_int(row[col_idx])
            wdt48_by_year[yr].append((dept_raw, qty))
            wdt48_dept_sums[yr] += qty

    # Record c171 (2025 stale=55) vs wdtable_48 (2025 fresh=76)
    c171_cats, c171_vals = _chart_cats_and_data(
        _require_key(fem_charts, "171", "feminicidios_charts")
    )
    c171_sum = sum(
        _parse_strict_chart_int(v, "feminicidios c171 count")
        for c, v in zip(c171_cats, c171_vals, strict=True)
        if clean_text(c)
    )
    ctx.workbook_anomalies.append(
        {
            "source": "tier1_dashboard/feminicidios_charts.json#chart_171",
            "domain": "feminicidios_series",
            "anomaly_type": "stale_chart_superseded_by_wdtable",
            "raw_value": c171_sum,
            "repaired_value": wdt48_dept_sums[2025],
            "resolution": (
                f"Used fresher wdtable_48 for 2025 departmental breakdown "
                f"(sum={wdt48_dept_sums[2025]}) instead of stale chart_171 (sum={c171_sum})."
            ),
        }
    )

    for yr in range(2013, 2026):
        src_label = "wdtable_48" if yr == 2025 else f"wdtable_48;feminicidios_charts_{yr}"
        for dept_raw, qty in sorted(wdt48_by_year[yr], key=lambda x: x[0]):
            dept_code = ref.resolve_department(dept_raw)
            if not dept_code:
                raise ValueError(f"Unmapped dept in wdtable_48: {dept_raw!r}")
            fem_rows.append(
                {
                    "anio": yr,
                    "dimension": "departamento",
                    "categoria_raw": dept_raw,
                    "categoria_canonica": ref.dept_by_code[dept_code],
                    "codigo_ine_departamento": dept_code,
                    "codigo_ine_municipio": "",
                    "cantidad": qty,
                    "fuente_origen": src_label,
                    "nota_corte": "Actualizado wdtable_48" if yr == 2025 else "",
                }
            )

    # 2026 dept from c339 (sum=87, matches c1=87)
    c339_cats, c339_vals = _chart_cats_and_data(
        _require_key(fem_charts, "339", "feminicidios_charts")
    )
    c339_sum = 0
    for cat_raw, val in zip(c339_cats, c339_vals, strict=True):
        dept_raw = clean_text(cat_raw, prevent_formula=True)
        if not dept_raw:
            continue
        qty, _ = parse_spanish_int(val)
        c339_sum += qty
        dept_code = ref.resolve_department(dept_raw)
        if not dept_code:
            raise ValueError(f"Unmapped dept in c339: {dept_raw!r}")
        fem_rows.append(
            {
                "anio": 2026,
                "dimension": "departamento",
                "categoria_raw": dept_raw,
                "categoria_canonica": ref.dept_by_code[dept_code],
                "codigo_ine_departamento": dept_code,
                "codigo_ine_municipio": "",
                "cantidad": qty,
                "fuente_origen": "wpDataChart_339",
                "nota_corte": "Coincide con serie anual 2026 (87 casos)",
            }
        )
    if c339_sum != dashboard_annual.get(2026):
        raise ValueError(f"c339 sum {c339_sum} != annual 2026 {dashboard_annual.get(2026)}")

    # --- C. estado_causa (2013-2026) ---
    estado_chart_map = {
        2013: "173",
        2014: "174",
        2015: "175",
        2016: "176",
        2017: "178",
        2018: "179",
        2019: "181",
        2020: "182",
        2021: "183",
        2022: "185",
        2023: "186",
        2024: "195",
        2025: "200",
        2026: "340",
    }
    for yr, cid in estado_chart_map.items():
        cats, vals = _chart_cats_and_data(_require_key(fem_charts, cid, "feminicidios_charts"))
        for cat_raw, val in zip(cats, vals, strict=True):
            label = clean_text(cat_raw, prevent_formula=True)
            if not label:
                continue
            qty, _ = parse_spanish_int(val)
            fem_rows.append(
                {
                    "anio": yr,
                    "dimension": "estado_causa",
                    "categoria_raw": label,
                    "categoria_canonica": map_estado_causa(label),
                    "codigo_ine_departamento": "",
                    "codigo_ine_municipio": "",
                    "cantidad": qty,
                    "fuente_origen": f"wpDataChart_{cid}",
                    "nota_corte": "Corte al 31 de octubre de 2026 (69 casos)" if yr == 2026 else "",
                }
            )

    # --- D. relacion_agresor (2022-2026) ---
    rel_chart_map = {2022: "187", 2023: "191", 2024: "196", 2025: "201", 2026: "341"}
    for yr, cid in rel_chart_map.items():
        cats, vals = _chart_cats_and_data(_require_key(fem_charts, cid, "feminicidios_charts"))
        for cat_raw, val in zip(cats, vals, strict=True):
            label = clean_text(cat_raw, prevent_formula=True)
            if not label:
                continue
            qty, _ = parse_spanish_int(val)
            fem_rows.append(
                {
                    "anio": yr,
                    "dimension": "relacion_agresor",
                    "categoria_raw": label,
                    "categoria_canonica": map_relacion_agresor(label),
                    "codigo_ine_departamento": "",
                    "codigo_ine_municipio": "",
                    "cantidad": qty,
                    "fuente_origen": f"wpDataChart_{cid}",
                    "nota_corte": "Corte parcial 2026 (69 casos)" if yr == 2026 else "",
                }
            )

    # --- E. causa_muerte (2022-2026) ---
    causa_chart_map = {2022: "188", 2023: "192", 2024: "197", 2025: "202", 2026: "342"}
    for yr, cid in causa_chart_map.items():
        cats, vals = _chart_cats_and_data(_require_key(fem_charts, cid, "feminicidios_charts"))
        for cat_raw, val in zip(cats, vals, strict=True):
            label = clean_text(cat_raw, prevent_formula=True)
            if not label:
                continue
            qty, _ = parse_spanish_int(val)
            fem_rows.append(
                {
                    "anio": yr,
                    "dimension": "causa_muerte",
                    "categoria_raw": label,
                    "categoria_canonica": map_causa_muerte(label),
                    "codigo_ine_departamento": "",
                    "codigo_ine_municipio": "",
                    "cantidad": qty,
                    "fuente_origen": f"wpDataChart_{cid}",
                    "nota_corte": "Corte parcial 2026 (35 casos)" if yr == 2026 else "",
                }
            )

    # --- F. rango_etario (2022-2025) ---
    edad_chart_map = {2022: "189", 2023: "193", 2024: "198", 2025: "203"}
    for yr, cid in edad_chart_map.items():
        cats, vals = _chart_cats_and_data(_require_key(fem_charts, cid, "feminicidios_charts"))
        for cat_raw, val in zip(cats, vals, strict=True):
            label = clean_text(cat_raw, prevent_formula=True)
            if not label:
                continue
            qty, _ = parse_spanish_int(val)
            fem_rows.append(
                {
                    "anio": yr,
                    "dimension": "rango_etario",
                    "categoria_raw": label,
                    "categoria_canonica": map_rango_etario_feminicidio(label),
                    "codigo_ine_departamento": "",
                    "codigo_ine_municipio": "",
                    "cantidad": qty,
                    "fuente_origen": f"wpDataChart_{cid}",
                    "nota_corte": "",
                }
            )

    # --- G. municipio (2022-2026) ---
    muni_chart_map = {2022: "190", 2023: "194", 2024: "199", 2025: "204", 2026: "354"}
    for yr, cid in muni_chart_map.items():
        cats, vals = _chart_cats_and_data(_require_key(fem_charts, cid, "feminicidios_charts"))
        for cat_raw, val in zip(cats, vals, strict=True):
            label = clean_text(cat_raw, prevent_formula=True)
            if not label:
                continue
            qty, _ = parse_spanish_int(val)
            muni_code = cw_maps.resolve_municipio(label)
            dept_code = ref.muni_by_code[muni_code]["codigo_departamento"] if muni_code else ""
            canon = ref.muni_by_code[muni_code]["municipio"] if muni_code else ""
            fem_rows.append(
                {
                    "anio": yr,
                    "dimension": "municipio",
                    "categoria_raw": label,
                    "categoria_canonica": canon,
                    "codigo_ine_departamento": dept_code,
                    "codigo_ine_municipio": muni_code,
                    "cantidad": qty,
                    "fuente_origen": f"wpDataChart_{cid}",
                    "nota_corte": "Corte parcial 2026 (73 casos)" if yr == 2026 else "",
                }
            )

    fem_rows.sort(key=lambda r: (r["dimension"], r["anio"], r["categoria_raw"]))

    # --- H. Huérfanos de Feminicidio (huerfanos_feminicidio.csv) ---
    hue_rows: list[dict[str, Any]] = []
    # 1. Annual 2020-2026 from wdtable_50 (sum=559)
    hue_annual_sum = 0
    for row in _require_list(wdt_50, "data", "wdtable_50.json"):
        if not isinstance(row, list) or len(row) < 3:
            raise ValueError(f"Malformed row in wdtable_50.json: {row!r}")
        yr = int(clean_text(row[1], prevent_formula=False))
        qty, _ = parse_spanish_int(row[2])
        hue_annual_sum += qty
        hue_rows.append(
            {
                "periodo": str(yr),
                "anio": yr,
                "dimension": "total_anual",
                "categoria_raw": "Total nacional",
                "categoria_canonica": "TOTAL",
                "cantidad": qty,
                "fuente_origen": "wdtable_50",
            }
        )
    if hue_annual_sum != 559:
        raise ValueError(f"Expected wdtable_50 huerfanos sum 559, got {hue_annual_sum}")

    # 2. 2026 age-band breakdown from c353 (verified against 3489_Victimas-Secundarias.xlsx)
    c353_cats, c353_vals = _chart_cats_and_data(
        _require_key(fem_charts, "353", "feminicidios_charts")
    )
    c353_sum = 0
    for cat_raw, val in zip(c353_cats, c353_vals, strict=True):
        label = clean_text(cat_raw, prevent_formula=True)
        if not label:
            continue
        qty, _ = parse_spanish_int(val)
        c353_sum += qty
        hue_rows.append(
            {
                "periodo": "2026",
                "anio": 2026,
                "dimension": "rango_etario",
                "categoria_raw": label,
                "categoria_canonica": map_rango_etario_huerfanos(label),
                "cantidad": qty,
                "fuente_origen": "wpDataChart_353;3489_Victimas-Secundarias.xlsx",
            }
        )
    if c353_sum != 67:
        raise ValueError(f"Expected 2026 huerfanos age sum 67, got {c353_sum}")

    # 3. Cumulative by sex 2020-Julio 2026 from 3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx
    xlsx_3490_path = (
        raw_dir / "tier1_media" / "files" / "3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx"
    )
    sheets_3490 = _load_xlsx_sheets(
        xlsx_3490_path, sheet_names=("Acumulado_por_Sexo", "Datos_por_Gestion")
    )
    sex_map = {"hombre": "SEXO:M", "mujer": "SEXO:F", "sin dato": "SEXO:U"}
    sex_sum = 0
    for r in sheets_3490["Acumulado_por_Sexo"][1:]:
        if len(r) < 3:
            raise ValueError(f"Malformed row in 3490 Acumulado_por_Sexo: {r!r}")
        periodo_raw = clean_text(r[0], prevent_formula=True)
        qty, _ = parse_spanish_int(r[1])
        sexo_raw = clean_text(r[2], prevent_formula=True)
        sexo_key = strip_accents(sexo_raw)
        if sexo_key not in sex_map:
            raise ValueError(f"Unmapped sex label in 3490 Acumulado_por_Sexo: {sexo_raw!r}")
        sex_sum += qty
        hue_rows.append(
            {
                "periodo": periodo_raw,
                "anio": None,
                "dimension": "sexo_acumulado",
                "categoria_raw": sexo_raw,
                "categoria_canonica": sex_map[sexo_key],
                "cantidad": qty,
                "fuente_origen": (
                    "3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx#Acumulado_por_Sexo"
                ),
            }
        )
    # Record 3490 Datos_por_Gestion 2026 (hasta julio)=44 vs wdtable_50 2026=67
    datos_rows_3490 = sheets_3490["Datos_por_Gestion"]
    if not datos_rows_3490 or len(datos_rows_3490[-1]) < 2:
        raise ValueError("Empty or malformed Datos_por_Gestion sheet in 3490 workbook")
    val_2026_3490, _ = parse_spanish_int(datos_rows_3490[-1][1])
    ctx.workbook_anomalies.append(
        {
            "source": "tier1_media/files/3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx",
            "domain": "huerfanos_feminicidio",
            "anomaly_type": "cutoff_update_2026",
            "raw_value": val_2026_3490,
            "repaired_value": 67,
            "resolution": (
                f"3490.xlsx ends at '2026 (hasta julio)' = {val_2026_3490} (sum=536); "
                "annual series uses fresher wdtable_50 (2026=67, sum=559), while "
                "Acumulado_por_Sexo preserves its explicit '2020 - Julio 2026' period (sum=536)."
            ),
        }
    )
    if sex_sum != 536:
        raise ValueError(f"Expected 3490 Acumulado_por_Sexo sum 536, got {sex_sum}")

    # --- I. st/v1 Historical Microdata (EXACTLY 482 rows, sum=1,183, ZERO silent drops!) ---
    st_payload = _load_json(raw_dir / "tier1_st_v1" / "obtener_dataset.json")
    st_collection: list[Any] = _require_list(st_payload, "collection", "obtener_dataset.json")
    if len(st_collection) != 482:
        raise ValueError(f"Expected exactly 482 st/v1 rows, got {len(st_collection)}")

    st_rows: list[dict[str, Any]] = []
    st_annual: dict[int, int] = defaultdict(int)
    dept_shift_counts: dict[str, int] = defaultdict(int)
    muni_numeric_counts: dict[str, int] = defaultdict(int)
    dept_quarantine_rows = 0
    muni_numeric_rows = 0

    for item in st_collection:
        if not isinstance(item, dict):
            raise ValueError(f"Malformed non-object row in obtener_dataset.json: {item!r}")
        anio = int(
            clean_text(
                _require_key(item, "gestion", "st/v1 row"),
                prevent_formula=False,
            )
        )
        qty, _ = parse_spanish_int(_require_key(item, "cantidad", "st/v1 row"))
        st_annual[anio] += qty

        delito_raw = clean_text(item.get("delito", ""), prevent_formula=True)
        sexo_raw = clean_text(item.get("sexo_victima", ""), prevent_formula=True)
        sexo_folded = strip_accents(sexo_raw)
        if sexo_folded == "mujer":
            sexo_cod = "SEXO:F"
        elif sexo_folded == "hombre":
            sexo_cod = "SEXO:M"
        else:
            sexo_cod = "SEXO:U"
        edad_raw = clean_text(item.get("edad_victima", ""), prevent_formula=True)
        rel_raw = clean_text(item.get("relacion_victima_agresor", ""), prevent_formula=True)
        hijos_raw = clean_text(item.get("numero_hijos", ""), prevent_formula=True)
        causa_raw = clean_text(item.get("causa_muerte", ""), prevent_formula=True)
        dept_raw = clean_text(item.get("departamento", ""), prevent_formula=True)
        muni_raw = clean_text(item.get("municipio", ""), prevent_formula=True)
        estado_raw = clean_text(item.get("estado_causa", ""), prevent_formula=True)

        # Parse leading int from numero_hijos_raw (e.g. '1 (victima de infanticidio)' -> 1)
        m_hijos = re.match(r"^(\d+)", hijos_raw)
        hijos_num = int(m_hijos.group(1)) if m_hijos else None

        dept_code = ref.resolve_department(dept_raw) if dept_raw else ""
        is_dept_quarantined = dept_code == ""
        if is_dept_quarantined:
            dept_quarantine_rows += 1
            key_label = dept_raw if dept_raw else "OBS_RAW_EMPTY"
            dept_shift_counts[key_label] += qty

        # On shifted 2024 rows where dept is quarantined, keep municipio unmapped because
        # the row shifted right (placing the department name into municipio_raw).
        is_muni_numeric = bool(muni_raw) and muni_raw.isdigit()
        if is_muni_numeric:
            muni_numeric_rows += 1
            muni_numeric_counts[muni_raw] += qty

        if is_dept_quarantined:
            muni_code = ""
        else:
            canon_dept_name = ref.dept_by_code[dept_code]
            muni_code = cw_maps.resolve_municipio(muni_raw, canon_dept_name) if muni_raw else ""

        motivos: list[str] = []
        if is_dept_quarantined:
            motivos.append("departamento_desplazado_2024" if anio == 2024 else "departamento_vacio")
        if is_muni_numeric:
            motivos.append("municipio_numerico_desplazado_2013")
        elif muni_raw and not muni_code and not is_dept_quarantined:
            motivos.append("municipio_no_resuelto_1_0")

        st_rows.append(
            {
                "anio": anio,
                "delito_raw": delito_raw,
                "delito_cod": "FEMINICIDIO",
                "sexo_victima_raw": sexo_raw,
                "sexo_cod": sexo_cod,
                "edad_victima_raw": edad_raw,
                "rango_etario_cod": map_edad_st_v1(edad_raw),
                "relacion_agresor_raw": rel_raw,
                "relacion_agresor_cod": map_relacion_agresor(rel_raw),
                "numero_hijos_raw": hijos_raw,
                "numero_hijos_num": hijos_num,
                "causa_muerte_raw": causa_raw,
                "causa_muerte_cod": map_causa_muerte(causa_raw),
                "departamento_raw": dept_raw,
                "codigo_ine_departamento": dept_code,
                "municipio_raw": muni_raw,
                "codigo_ine_municipio": muni_code,
                "estado_causa_raw": estado_raw,
                "estado_causa_cod": map_estado_causa(estado_raw),
                "cantidad": qty,
                "es_registro_cuarentena": bool(motivos),
                "motivo_cuarentena": ";".join(motivos),
                "fuente_origen": "st/v1/obtener-dataset",
            }
        )

    total_st_cases = sum(r["cantidad"] for r in st_rows)
    if len(st_rows) != 482 or total_st_cases != 1183:
        raise ValueError(
            f"st/v1 integrity violation: rows={len(st_rows)}, sum={total_st_cases}"
        )

    # Populate reconciliation comparisons
    for yr in range(2013, 2027):
        dash_val = dashboard_annual.get(yr, 0)
        st_val = st_annual.get(yr, 0) if yr <= 2024 else None
        delta = (st_val - dash_val) if st_val is not None else None
        note = ""
        if yr == 2024:
            note = "st/v1 stops early 2024 (all 13 rows have column-shifted departamento)"
        elif yr >= 2025:
            note = "st/v1 historical snapshot does not cover 2025-2026"
        elif delta == 0:
            note = "Exact match"
        else:
            note = f"Historical snapshot lag/revision delta ({delta:+d})"
        ctx.feminicidios_st_v1_vs_dashboard_annual.append(
            {
                "anio": yr,
                "dashboard_annual_total": dash_val,
                "wdtable_48_dept_sum": wdt48_dept_sums.get(yr, 0),
                "st_v1_total": st_val,
                "delta_st_vs_dashboard": delta,
                "note": note,
            }
        )

    ctx.st_v1_quarantine_summary = {
        "total_rows": len(st_rows),
        "total_cases": total_st_cases,
        "dropped_rows": 0,
        "shifted_2024_departamento_rows": dept_quarantine_rows,
        "shifted_2024_departamento_breakdown": dict(sorted(dept_shift_counts.items())),
        "numeric_2013_municipio_rows": muni_numeric_rows,
        "numeric_2013_municipio_breakdown": dict(sorted(muni_numeric_counts.items())),
    }

    return fem_rows, hue_rows, st_rows


# ---------------------------------------------------------------------------
# 2. Delitos Ley N° 348 (2013-2026, Algorithmic Bug Repair & 2685 Verification)
# ---------------------------------------------------------------------------


def build_delitos_ley348(
    raw_dir: Path,
    ref: ReferenceData,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build delitos_ley348.csv with algorithmic repair of all chart & Bolivia-sum bugs."""
    charts = _load_json(raw_dir / "tier1_dashboard" / "ley348_charts.json")

    series_charts: dict[str, dict[str, Any]] = {}
    dept_total_charts: dict[int, tuple[str, dict[str, Any]]] = {}
    geo_year_charts: dict[tuple[str, int], tuple[str, dict[str, Any]]] = {}

    for cid, obj in sorted(charts.items(), key=lambda kv: int(kv[0])):
        cats, _ = _chart_cats_and_data(obj)
        s0 = obj["render_data"]["options"]["series"][0]
        sname = clean_text(s0.get("name", ""), prevent_formula=False)

        if cats and clean_text(cats[0], prevent_formula=False) == "2013":
            series_charts[cid] = obj
        elif len(cats) == 9 and "Beni" in cats:
            yr = int(sname)
            dept_total_charts[yr] = (cid, obj)
        else:
            m = re.match(r"^(.+?)\s+(20\d{2})$", sname)
            if not m:
                raise ValueError(
                    f"Unrecognized ley348 geo_year series name: {sname!r} (chart {cid})"
                )
            geo_raw = m.group(1).strip()
            yr = int(m.group(2))
            if strip_accents(geo_raw) == "bolivia":
                geo_key = "Bolivia"
            else:
                dcode = ref.resolve_department(geo_raw)
                if not dcode:
                    raise ValueError(f"Unmapped dept in ley348 chart {cid}: {geo_raw!r}")
                geo_key = ref.dept_by_code[dcode]
            geo_year_charts[(geo_key, yr)] = (cid, obj)

    if len(geo_year_charts) != 140:
        raise ValueError(f"Expected 140 geo x year charts, got {len(geo_year_charts)}")

    # Parse all 140 geo x year charts, dropping empty '' category slots
    # grid[(yr, geo_key, delito_cod)] = (delito_raw, val_int, cid)
    grid: dict[tuple[int, str, str], tuple[str, int, str]] = {}
    offenses_by_year: dict[int, list[tuple[str, str]]] = {}

    for (geo_key, yr), (cid, obj) in sorted(geo_year_charts.items()):
        cats, vals = _chart_cats_and_data(obj)
        seen_offenses: list[tuple[str, str]] = []
        for cat_raw, val in zip(cats, vals, strict=True):
            label = clean_text(cat_raw, prevent_formula=True)
            if not label:
                qty_blank, _ = parse_spanish_int(val)
                if qty_blank != 0:
                    ctx.bolivia_sum_discrepancies.append(
                        {
                            "source": f"tier1_dashboard/ley348_charts.json#chart_{cid}",
                            "domain": "delitos_ley348",
                            "anio": yr,
                            "territory": geo_key,
                            "offense": "",
                            "raw_value": qty_blank,
                            "repaired_value": 0,
                            "verification_basis": (
                                "Dropped empty trailing category '' containing stray subtotal "
                                f"({qty_blank}) present across 2013-2025 charts."
                            ),
                        }
                    )
                continue
            qty, _ = parse_spanish_int(val)
            code = map_ley348_offense(label)
            grid[(yr, geo_key, code)] = (label, qty, cid)
            seen_offenses.append((code, label))
        if yr not in offenses_by_year:
            offenses_by_year[yr] = seen_offenses

    # Cross-check 2013-2025 against 2685_Delitos-348-por-departamento-ok.xlsx (read-only)
    xlsx_2685 = raw_dir / "tier1_media" / "files" / "2685_Delitos-348-por-departamento-ok.xlsx"
    if xlsx_2685.exists():
        xrows = next(iter(_load_xlsx_sheets(xlsx_2685).values()))
        if not xrows:
            raise ValueError(f"Empty worksheet in {xlsx_2685}")
        xheaders = [clean_text(h, prevent_formula=False) for h in xrows[0]]
        for r in xrows[1:]:
            offense_raw = clean_text(r[0], prevent_formula=False) if r else ""
            if not offense_raw:
                continue
            code = map_ley348_offense(offense_raw)
            for col_idx in range(1, min(len(xheaders), len(r))):
                m = re.match(r"^(.+?)\s+(20\d{2})$", xheaders[col_idx])
                if not m:
                    continue
                graw, yr = m.group(1).strip(), int(m.group(2))
                if strip_accents(graw) == "bolivia":
                    gkey = "Bolivia"
                else:
                    dcode = ref.resolve_department(graw)
                    if not dcode:
                        raise ValueError(f"Unmapped dept in 2685.xlsx: {graw!r}")
                    gkey = ref.dept_by_code[dcode]
                xval = 0 if r[col_idx] is None else parse_spanish_int(r[col_idx])[0]
                if (yr, gkey, code) not in grid:
                    raise ValueError(f"Missing ley348 grid key ({yr}, {gkey}, {code})")
                chart_val = grid[(yr, gkey, code)][1]
                if xval != chart_val:
                    raise ValueError(
                        f"2685.xlsx vs chart mismatch at ({yr}, {gkey}, {code}): "
                        f"{xval} vs {chart_val}"
                    )

    # Algorithmic repair of Bolivia vs sum(9 depts) discrepancies
    repaired_cells: set[tuple[int, str, str]] = set()
    dept_names = sorted(ref.dept_by_code.values())

    for yr in range(2013, 2027):
        if yr not in offenses_by_year:
            raise ValueError(f"Missing ley348 offenses list for year {yr}")
        for code, _label in offenses_by_year[yr]:
            for d in dept_names:
                if (yr, d, code) not in grid:
                    raise ValueError(f"Missing ley348 grid cell ({yr}, {d!r}, {code!r})")
            if (yr, "Bolivia", code) not in grid:
                raise ValueError(f"Missing ley348 Bolivia grid cell ({yr}, {code!r})")
            dept_sum = sum(grid[(yr, d, code)][1] for d in dept_names)
            bol_label, bol_raw, bol_cid = grid[(yr, "Bolivia", code)]
            if bol_raw != dept_sum:
                grid[(yr, "Bolivia", code)] = (bol_label, dept_sum, bol_cid)
                repaired_cells.add((yr, "Bolivia", code))
                ctx.bolivia_sum_discrepancies.append(
                    {
                        "source": f"tier1_dashboard/ley348_charts.json#chart_{bol_cid}",
                        "domain": "delitos_ley348",
                        "anio": yr,
                        "territory": "Bolivia",
                        "offense": bol_label,
                        "delito_cod": code,
                        "raw_value": bol_raw,
                        "repaired_value": dept_sum,
                        "verification_basis": (
                            f"Recomputed Bolivia total from exact sum of 9 depts ({dept_sum}) "
                            f"replacing inconsistent raw Bolivia cell ({bol_raw})."
                        ),
                    }
                )

    # Algorithmic repair & audit of all 14 departmental annual total charts (c46..c328)
    dept_offense_sums: dict[tuple[int, str], int] = {}
    for yr in range(2013, 2027):
        for d in dept_names:
            dept_offense_sums[(yr, d)] = sum(
                grid[(yr, d, code)][1] for code, _ in offenses_by_year[yr]
            )

    for yr, (cid, obj) in sorted(dept_total_charts.items()):
        cats, vals = _chart_cats_and_data(obj)
        for cat_raw, raw_v in zip(cats, vals, strict=True):
            dept_code = ref.resolve_department(cat_raw)
            if not dept_code or dept_code not in ref.dept_by_code:
                raise ValueError(
                    f"Unmapped department {cat_raw!r} in ley348 dept total chart {cid} (year {yr})"
                )
            dept_canon = ref.dept_by_code[dept_code]
            if (yr, dept_canon) not in dept_offense_sums:
                raise ValueError(
                    f"Missing ley348 departmental offense sum for ({yr}, {dept_canon!r}) "
                    f"in chart {cid}"
                )
            ref_sum = dept_offense_sums[(yr, dept_canon)]
            _, rec = repair_chart_count(
                raw_v,
                ref_sum,
                source=f"tier1_dashboard/ley348_charts.json#chart_{cid}",
                domain="delitos_ley348",
                field_or_key=f"{yr}/{dept_canon}/total_departamental",
            )
            if rec is not None:
                ctx.decimal_thousands_and_truncation_repairs.append(rec)

    # Algorithmic repair & audit of all 19 national offense time-series charts (c26..c44)
    for cid, obj in sorted(series_charts.items(), key=lambda kv: int(kv[0])):
        cats, vals = _chart_cats_and_data(obj)
        s0 = obj["render_data"]["options"]["series"][0]
        raw_sname = s0.get("name") if isinstance(s0, dict) else None
        if not isinstance(raw_sname, str) or not raw_sname.strip():
            raise ValueError(f"Missing or invalid series[0].name in ley348 chart {cid}")
        sname = clean_text(raw_sname, prevent_formula=False)
        # Map series name to delito_cod
        code = map_ley348_offense(sname)
        for yr_raw, raw_v in zip(cats, vals, strict=True):
            yr = _parse_strict_chart_int(yr_raw, f"ley348 series chart {cid} year")
            bol_ref = grid.get((yr, "Bolivia", code), ("", 0, ""))[1]
            if bol_ref == 0:
                continue
            _, rec = repair_chart_count(
                raw_v,
                bol_ref,
                source=f"tier1_dashboard/ley348_charts.json#chart_{cid}",
                domain="delitos_ley348",
                field_or_key=f"{yr}/Bolivia/{sname}",
            )
            if rec is not None:
                ctx.decimal_thousands_and_truncation_repairs.append(rec)

    # Audit media workbooks (3359_2026-3.xlsx & 3343_delitos-departamentos.csv)
    audit_ley348_workbooks(raw_dir, ctx)

    # Emit tidy rows (2,710 rows: 13*10*19 + 1*10*24)
    out_rows: list[dict[str, Any]] = []
    territories = ["Bolivia", *dept_names]
    for yr in range(2013, 2027):
        esquema = "ley348_2026" if yr == 2026 else "ley348_2013_2025"
        for terr in territories:
            is_bol = terr == "Bolivia"
            dept_code = "" if is_bol else ref.resolve_department(terr)
            nivel = "nacional" if is_bol else "departamento"
            for code, _ in offenses_by_year[yr]:
                delito_raw, qty, cid = grid[(yr, terr, code)]
                out_rows.append(
                    {
                        "anio": yr,
                        "nivel_territorial": nivel,
                        "territorio_raw": terr,
                        "codigo_ine_departamento": dept_code,
                        "delito_raw": delito_raw,
                        "delito_cod": code,
                        "esquema_taxonomico": esquema,
                        "cantidad": qty,
                        "fue_reparado": (yr, terr, code) in repaired_cells,
                        "fuente_origen": f"wpDataChart_{cid}",
                    }
                )

    # Final hard additivity assertion: sum(9 depts) == Bolivia for every (anio, delito_cod)
    for yr in range(2013, 2027):
        for code, _ in offenses_by_year[yr]:
            dsum = sum(grid[(yr, d, code)][1] for d in dept_names)
            bval = grid[(yr, "Bolivia", code)][1]
            if dsum != bval:
                raise ValueError(f"Additivity failure at ({yr}, {code}): {dsum} != {bval}")

    out_rows.sort(
        key=lambda r: (
            r["anio"],
            r["nivel_territorial"],
            r["codigo_ine_departamento"],
            r["delito_cod"],
        )
    )
    return out_rows


# ---------------------------------------------------------------------------
# 3. Infanticidios (wdtable_7 + horizontally sliced wdtable_25)
# ---------------------------------------------------------------------------


def build_infanticidios(
    raw_dir: Path,
    ref: ReferenceData,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build infanticidios.csv cleanly slicing wdtable_25's 6 horizontal blocks."""
    wdt_7 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_7.json")
    wdt_25 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_25.json")
    inf_charts = _load_json(raw_dir / "tier1_dashboard" / "infanticidios_charts.json")

    rows: list[dict[str, Any]] = []

    # 1. Annual total_nacional from wdtable_7 (2014-2026, sum=574)
    annual_totals: dict[int, int] = {}
    for r in _require_list(wdt_7, "data", "wdtable_7.json"):
        if not isinstance(r, list) or len(r) < 3:
            raise ValueError(f"Malformed row in wdtable_7.json: {r!r}")
        yr = int(clean_text(r[1], prevent_formula=False))
        qty, _ = parse_spanish_int(r[2])
        annual_totals[yr] = qty
        rows.append(
            {
                "anio": yr,
                "dimension": "total_nacional",
                "categoria_raw": "Bolivia",
                "categoria_canonica": "Bolivia",
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_7;wpDataChart_205",
            }
        )
    if sum(annual_totals.values()) != 574:
        raise ValueError(
            f"Expected infanticidios annual sum 574, got {sum(annual_totals.values())}"
        )
    # Cross-check c205
    c205_cats, c205_vals = _chart_cats_and_data(
        _require_key(inf_charts, "205", "infanticidios_charts")
    )
    c205_map = {
        _parse_strict_chart_int(y, "infanticidios c205 year"): _parse_strict_chart_int(
            v, "infanticidios c205 count"
        )
        for y, v in zip(c205_cats, c205_vals, strict=True)
    }
    if c205_map != annual_totals:
        raise ValueError("wdtable_7 vs c205 mismatch")

    headers = _require_list(wdt_25, "headers", "wdtable_25.json")
    data = _require_list(wdt_25, "data", "wdtable_25.json")

    # 2. Block 1: departamento (key col 1, value cols 2..14 -> 2014..2026)
    dept_sums: dict[int, int] = defaultdict(int)
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        headers, data, key_col=1, value_cols=list(range(2, 15))
    ):
        yr = _extract_year_from_header(hdr, "wdtable_25 block 1")
        dept_code = ref.resolve_department(key_raw)
        if not dept_code:
            raise ValueError(f"Unmapped dept in wdtable_25: {key_raw!r}")
        dept_sums[yr] += qty
        rows.append(
            {
                "anio": yr,
                "dimension": "departamento",
                "categoria_raw": key_raw,
                "categoria_canonica": ref.dept_by_code[dept_code],
                "codigo_ine_departamento": dept_code,
                "cantidad": qty,
                "fuente_origen": "wdtable_25",
            }
        )

    if dept_sums[2025] != annual_totals.get(2025):
        ctx.workbook_anomalies.append(
            {
                "source": "tier1_wdtable/wdtable_25.json",
                "domain": "infanticidios",
                "anomaly_type": "annual_vs_breakdown_cutoff_delta",
                "anio": 2025,
                "raw_value": dept_sums[2025],
                "repaired_value": annual_totals.get(2025),
                "resolution": (
                    f"wdtable_7 annual total for 2025 is {annual_totals.get(2025)} while "
                    f"wdtable_25 dept breakdown sums to {dept_sums[2025]}; "
                    "both preserved transparently."
                ),
            }
        )

    # 3. Block 2: estado_causa (key col 15, value cols 16..28 -> 2014..2026)
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        headers, data, key_col=15, value_cols=list(range(16, 29))
    ):
        yr = _extract_year_from_header(hdr, "wdtable_25 block 2")
        rows.append(
            {
                "anio": yr,
                "dimension": "estado_causa",
                "categoria_raw": key_raw,
                "categoria_canonica": map_estado_causa(key_raw),
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_25",
            }
        )

    # 4. Block 3: relacion_agresor (key col 29, value cols 30..32 -> 2024..2026)
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        headers, data, key_col=29, value_cols=list(range(30, 33))
    ):
        yr = _extract_year_from_header(hdr, "wdtable_25 block 3")
        rows.append(
            {
                "anio": yr,
                "dimension": "relacion_agresor",
                "categoria_raw": key_raw,
                "categoria_canonica": map_relacion_agresor(key_raw),
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_25",
            }
        )

    # 5. Block 4: causa_muerte (key col 33, value cols 34..36 -> 2024..2026)
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        headers, data, key_col=33, value_cols=list(range(34, 37))
    ):
        yr = _extract_year_from_header(hdr, "wdtable_25 block 4")
        rows.append(
            {
                "anio": yr,
                "dimension": "causa_muerte",
                "categoria_raw": key_raw,
                "categoria_canonica": map_causa_muerte(key_raw),
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_25",
            }
        )

    # 6. Block 5: rango_etario (key col 37, value cols 38..40 -> 2024..2026)
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        headers, data, key_col=37, value_cols=list(range(38, 41))
    ):
        yr = _extract_year_from_header(hdr, "wdtable_25 block 5")
        rows.append(
            {
                "anio": yr,
                "dimension": "rango_etario",
                "categoria_raw": key_raw,
                "categoria_canonica": map_rango_etario_infanticidio(key_raw),
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_25",
            }
        )

    # 7. Block 6: signos_violencia_sexual_dept (key col 41, value cols 42..43 -> 2025..2026)
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        headers, data, key_col=41, value_cols=[42, 43]
    ):
        yr = _extract_year_from_header(hdr, "wdtable_25 block 6")
        dept_code = ref.resolve_department(key_raw)
        if not dept_code:
            raise ValueError(f"Unmapped dept in wdtable_25 block 6: {key_raw!r}")
        rows.append(
            {
                "anio": yr,
                "dimension": "signos_violencia_sexual_dept",
                "categoria_raw": key_raw,
                "categoria_canonica": ref.dept_by_code[dept_code],
                "codigo_ine_departamento": dept_code,
                "cantidad": qty,
                "fuente_origen": "wdtable_25",
            }
        )

    rows.sort(key=lambda r: (r["dimension"], r["anio"], r["categoria_raw"]))
    return rows


# ---------------------------------------------------------------------------
# 4. Acoso y Violencia Política (ACOBOL + OEP + Ministerio Público)
# ---------------------------------------------------------------------------


def build_acoso_politico(
    raw_dir: Path,
    ref: ReferenceData,
) -> list[dict[str, Any]]:
    """Build acoso_politico.csv slicing wdtable_26 (ACOBOL), wdtable_27 (OEP), + MP c356/c357."""
    wdt_10 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_10.json")
    wdt_11 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_11.json")
    wdt_26 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_26.json")
    wdt_27 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_27.json")
    ap_charts = _load_json(raw_dir / "tier1_dashboard" / "acoso_politico_charts.json")

    rows: list[dict[str, Any]] = []

    # 1. ACOBOL annual (wdtable_11, 2018-2024, sum=838)
    acobol_sum = 0
    for r in _require_list(wdt_11, "data", "wdtable_11.json"):
        if not isinstance(r, list) or len(r) < 3:
            raise ValueError(f"Malformed row in wdtable_11.json: {r!r}")
        yr = int(clean_text(r[1], prevent_formula=False))
        qty, _ = parse_spanish_int(r[2])
        acobol_sum += qty
        rows.append(
            {
                "anio": yr,
                "fuente_institucional": "ACOBOL",
                "dimension": "total_anual",
                "categoria_raw": "Bolivia",
                "categoria_canonica": "Bolivia",
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_11;wpDataChart_238",
            }
        )
    if acobol_sum != 838:
        raise ValueError(f"Expected ACOBOL annual sum 838, got {acobol_sum}")

    # ACOBOL wdtable_26: 3 horizontally sliced blocks
    h26 = _require_list(wdt_26, "headers", "wdtable_26.json")
    d26 = _require_list(wdt_26, "data", "wdtable_26.json")
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        h26, d26, key_col=1, value_cols=list(range(2, 8))
    ):
        yr = _extract_year_from_header(hdr, "wdtable_26 block 1")
        dept_code = ref.resolve_department(key_raw)
        if not dept_code:
            raise ValueError(f"Unmapped dept in wdtable_26: {key_raw!r}")
        rows.append(
            {
                "anio": yr,
                "fuente_institucional": "ACOBOL",
                "dimension": "departamento",
                "categoria_raw": key_raw,
                "categoria_canonica": ref.dept_by_code[dept_code],
                "codigo_ine_departamento": dept_code,
                "cantidad": qty,
                "fuente_origen": "wdtable_26",
            }
        )
    for key_raw, hdr, qty in slice_horizontal_wdtable(h26, d26, key_col=8, value_cols=[9, 10]):
        yr = _extract_year_from_header(hdr, "wdtable_26 block 2")
        rows.append(
            {
                "anio": yr,
                "fuente_institucional": "ACOBOL",
                "dimension": "estado_causa",
                "categoria_raw": key_raw,
                "categoria_canonica": map_estado_causa(key_raw),
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_26",
            }
        )
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        h26, d26, key_col=11, value_cols=[12, 13, 14]
    ):
        yr = _extract_year_from_header(hdr, "wdtable_26 block 3")
        rows.append(
            {
                "anio": yr,
                "fuente_institucional": "ACOBOL",
                "dimension": "causa_acoso",
                "categoria_raw": key_raw,
                "categoria_canonica": map_causa_acoso(key_raw),
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_26",
            }
        )

    # 2. OEP / TSE annual (wdtable_10, 2016-2024, sum=346)
    oep_sum = 0
    for r in _require_list(wdt_10, "data", "wdtable_10.json"):
        if not isinstance(r, list) or len(r) < 3:
            raise ValueError(f"Malformed row in wdtable_10.json: {r!r}")
        yr = int(clean_text(r[1], prevent_formula=False))
        qty, _ = parse_spanish_int(r[2])
        oep_sum += qty
        rows.append(
            {
                "anio": yr,
                "fuente_institucional": "OEP",
                "dimension": "total_anual",
                "categoria_raw": "Bolivia",
                "categoria_canonica": "Bolivia",
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_10;wpDataChart_251",
            }
        )
    if oep_sum != 346:
        raise ValueError(f"Expected OEP annual sum 346, got {oep_sum}")

    # OEP wdtable_27: 2 horizontally sliced blocks
    h27 = _require_list(wdt_27, "headers", "wdtable_27.json")
    d27 = _require_list(wdt_27, "data", "wdtable_27.json")
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        h27, d27, key_col=1, value_cols=list(range(2, 11))
    ):
        yr = _extract_year_from_header(hdr, "wdtable_27 block 1")
        dept_code = ref.resolve_department(key_raw)
        if not dept_code:
            raise ValueError(f"Unmapped dept in wdtable_27: {key_raw!r}")
        rows.append(
            {
                "anio": yr,
                "fuente_institucional": "OEP",
                "dimension": "departamento",
                "categoria_raw": key_raw,
                "categoria_canonica": ref.dept_by_code[dept_code],
                "codigo_ine_departamento": dept_code,
                "cantidad": qty,
                "fuente_origen": "wdtable_27",
            }
        )
    for key_raw, hdr, qty in slice_horizontal_wdtable(
        h27, d27, key_col=11, value_cols=list(range(12, 19))
    ):
        yr = _extract_year_from_header(hdr, "wdtable_27 block 2")
        rows.append(
            {
                "anio": yr,
                "fuente_institucional": "OEP",
                "dimension": "cargo_denunciante",
                "categoria_raw": key_raw,
                "categoria_canonica": map_cargo_oep(key_raw),
                "codigo_ine_departamento": "",
                "cantidad": qty,
                "fuente_origen": "wdtable_27",
            }
        )

    # 3. Ministerio Público 2025 (c356, sum=154) & 2026 (c357, sum=99)
    for yr, cid, expected in ((2025, "356", 154), (2026, "357", 99)):
        cats, vals = _chart_cats_and_data(_require_key(ap_charts, cid, "acoso_politico_charts"))
        mp_sum = 0
        for cat_raw, val in zip(cats, vals, strict=True):
            dept_raw = clean_text(cat_raw, prevent_formula=True)
            if not dept_raw:
                continue
            qty, _ = parse_spanish_int(val)
            mp_sum += qty
            dept_code = ref.resolve_department(dept_raw)
            if not dept_code:
                raise ValueError(f"Unmapped dept in acoso chart {cid}: {dept_raw!r}")
            rows.append(
                {
                    "anio": yr,
                    "fuente_institucional": "Ministerio Público",
                    "dimension": "departamento",
                    "categoria_raw": dept_raw,
                    "categoria_canonica": ref.dept_by_code[dept_code],
                    "codigo_ine_departamento": dept_code,
                    "cantidad": qty,
                    "fuente_origen": f"wpDataChart_{cid}",
                }
            )
        if mp_sum != expected:
            raise ValueError(f"Expected MP {yr} sum {expected}, got {mp_sum}")

    rows.sort(
        key=lambda r: (r["fuente_institucional"], r["dimension"], r["anio"], r["categoria_raw"])
    )
    return rows


# ---------------------------------------------------------------------------
# 5. Trata y Tráfico Ley N° 263 (3-way verified, sum=1,279)
# ---------------------------------------------------------------------------


def build_trata_y_trafico(
    raw_dir: Path,
    ref: ReferenceData,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build trata_y_trafico.csv (45 rows: 9 depts x 5 offenses = 1,279, 3-way verified)."""
    charts = _load_json(raw_dir / "tier1_dashboard" / "trata_y_trafico_charts.json")

    dept_chart_ids = ["358", "359", "360", "361", "362", "363", "364", "366", "367"]
    rows: list[dict[str, Any]] = []
    sum_by_dept: dict[str, int] = defaultdict(int)
    sum_by_offense: dict[str, int] = defaultdict(int)

    for cid in dept_chart_ids:
        obj = _require_key(charts, cid, "trata_y_trafico_charts")
        cats, vals = _chart_cats_and_data(obj)
        sname = clean_text(
            obj["render_data"]["options"]["series"][0].get("name", ""), prevent_formula=True
        )
        dept_code = ref.resolve_department(sname)
        if not dept_code:
            raise ValueError(f"Unmapped dept in trata chart {cid}: {sname!r}")
        dept_canon = ref.dept_by_code[dept_code]
        for off_raw, val in zip(cats, vals, strict=True):
            off_clean = clean_text(off_raw, prevent_formula=True)
            qty, _ = parse_spanish_int(val)
            off_code = map_ley263_offense(off_clean)
            sum_by_dept[dept_code] += qty
            sum_by_offense[off_code] += qty
            rows.append(
                {
                    "anio": 2026,
                    "periodo_corte": "2026-01-01/2026-11-30",
                    "departamento_raw": dept_canon,
                    "codigo_ine_departamento": dept_code,
                    "delito_raw": off_clean,
                    "delito_cod": off_code,
                    "cantidad": qty,
                    "fuente_origen": f"wpDataChart_{cid}",
                }
            )

    # 3-way cross-check against c349 (by dept) and c350 (by offense)
    c349_cats, c349_vals = _chart_cats_and_data(
        _require_key(charts, "349", "trata_y_trafico_charts")
    )
    c349_map = {
        ref.resolve_department(c): parse_spanish_int(v)[0]
        for c, v in zip(c349_cats, c349_vals, strict=True)
    }
    c350_cats, c350_vals = _chart_cats_and_data(
        _require_key(charts, "350", "trata_y_trafico_charts")
    )
    c350_map = {
        map_ley263_offense(c): parse_spanish_int(v)[0]
        for c, v in zip(c350_cats, c350_vals, strict=True)
    }

    total_cells = sum(r["cantidad"] for r in rows)
    total_c349 = sum(c349_map.values())
    total_c350 = sum(c350_map.values())

    if (
        len(rows) != 45
        or total_cells != 1279
        or dict(sum_by_dept) != c349_map
        or dict(sum_by_offense) != c350_map
    ):
        raise ValueError(
            f"Trata 3-way reconciliation failed: cells={total_cells}, "
            f"c349={total_c349}, c350={total_c350}"
        )

    ctx.trata_y_trafico_reconciliation = {
        "anio": 2026,
        "periodo_corte": "2026-01-01/2026-11-30",
        "national_total": total_cells,
        "sum_of_9_departments_c349": total_c349,
        "sum_of_5_offenses_c350": total_c350,
        "delta": total_cells - total_c349,
        "parity_ok": (total_cells == total_c349 == total_c350 == 1279),
    }

    rows.sort(key=lambda r: (r["codigo_ine_departamento"], r["delito_cod"]))
    return rows


# ---------------------------------------------------------------------------
# 6. Auditorías Jurídicas 2021 (positional disambiguation of wdtable_28)
# ---------------------------------------------------------------------------


def build_auditorias_juridicas(
    raw_dir: Path,
    ref: ReferenceData,
) -> list[dict[str, Any]]:
    """Build auditorias_juridicas.csv disambiguating duplicate headers in wdtable_28."""
    wdt_28 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_28.json")

    rows: list[dict[str, Any]] = []
    for r in _require_list(wdt_28, "data", "wdtable_28.json"):
        if not isinstance(r, list) or len(r) < 8:
            raise ValueError(f"Malformed row in wdtable_28.json: {r!r}")
        terr_raw = clean_text(r[1], prevent_formula=True)
        if not terr_raw:
            continue
        is_nac = strip_accents(terr_raw) == "oficina nacional"
        dept_code = "" if is_nac else ref.resolve_department(terr_raw)
        if not is_nac and not dept_code:
            raise ValueError(f"Unmapped territory in wdtable_28: {terr_raw!r}")
        nivel = "nacional" if is_nac else "departamento"
        terr_label = "Oficina Nacional" if is_nac else ref.dept_by_code[dept_code]

        # Positional disambiguation:
        # cols 2, 3, 4 -> auditoria_juridica (actuaciones, disciplinaria, penal)
        # cols 5, 6, 7 -> control_fiscalizacion (actuaciones, disciplinaria, penal)
        rows.append(
            {
                "anio": 2021,
                "nivel_territorial": nivel,
                "territorio_raw": terr_label,
                "codigo_ine_departamento": dept_code,
                "tipo_actuacion": "auditoria_juridica",
                "actuaciones_realizadas": parse_spanish_int(r[2])[0],
                "servidores_resp_disciplinaria": parse_spanish_int(r[3])[0],
                "servidores_resp_penal": parse_spanish_int(r[4])[0],
                "fuente_origen": "wdtable_28;2525_DATASET-AUDITORIAS.xlsx",
            }
        )
        rows.append(
            {
                "anio": 2021,
                "nivel_territorial": nivel,
                "territorio_raw": terr_label,
                "codigo_ine_departamento": dept_code,
                "tipo_actuacion": "control_fiscalizacion",
                "actuaciones_realizadas": parse_spanish_int(r[5])[0],
                "servidores_resp_disciplinaria": parse_spanish_int(r[6])[0],
                "servidores_resp_penal": parse_spanish_int(r[7])[0],
                "fuente_origen": "wdtable_28;2525_DATASET-AUDITORIAS.xlsx",
            }
        )

    if len(rows) != 20:
        raise ValueError(f"Expected 20 auditorias_juridicas rows, got {len(rows)}")
    rows.sort(
        key=lambda r: (r["tipo_actuacion"], r["nivel_territorial"], r["codigo_ine_departamento"])
    )
    return rows


# ---------------------------------------------------------------------------
# 7. Capacitaciones EJE 2016-2021 (repairing wdtable_29 '1.178' -> 1178)
# ---------------------------------------------------------------------------


def build_capacitaciones_eje(
    raw_dir: Path,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build capacitaciones_eje.csv and repair/audit wdtable_29 Spanish dot-thousands."""
    wdt_29 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_29.json")
    eje_charts = _load_json(raw_dir / "tier1_dashboard" / "capacitaciones_eje_charts.json")

    # 1. Repair & record all 6 '1.178' -> 1178 Spanish dot-thousands in wdtable_29
    wdt29_totals: dict[int, tuple[int, int]] = {}
    for r in _require_list(wdt_29, "data", "wdtable_29.json"):
        if not isinstance(r, list) or len(r) < 4:
            raise ValueError(f"Malformed row in wdtable_29.json: {r!r}")
        yr = int(clean_text(r[0], prevent_formula=False))
        cap, _ = parse_spanish_int(r[2])
        raw_func = clean_text(r[3], prevent_formula=False)
        func, repaired = parse_spanish_int(raw_func)
        wdt29_totals[yr] = (cap, func)
        if repaired:
            ctx.eje_dot_thousands_repairs.append(
                {
                    "source": "tier1_wdtable/wdtable_29.json",
                    "domain": "capacitaciones_eje",
                    "field_or_key": f"{yr}/Personal en funciones",
                    "anomaly_type": "spanish_dot_thousands",
                    "raw_value": raw_func,
                    "repaired_value": func,
                    "verification_basis": (
                        f"Spanish dot-thousands string {raw_func!r} parsed to exact integer {func} "
                        "(matches 2016 rank sum 1041+102+9+26=1178)."
                    ),
                }
            )

    # 2. Extract 4 judicial ranks x 6 years from c274-c279 (100% parity with 2577_DATASET-EJE.xlsx)
    chart_year_map = {2016: "274", 2017: "275", 2018: "276", 2019: "277", 2020: "278", 2021: "279"}
    rank_specs = [
        ("Jueces", "EJE_JUECES", 0, 1),
        ("Vocales", "EJE_VOCALES", 2, 3),
        (
            "Presidentes de Tribunales Departamentales de Justicia",
            "EJE_PRESIDENTES_TDJ",
            4,
            5,
        ),
        ("Magistradas/os", "EJE_MAGISTRADOS", 6, 7),
    ]

    rows: list[dict[str, Any]] = []
    for yr, cid in sorted(chart_year_map.items()):
        _, vals = _chart_cats_and_data(_require_key(eje_charts, cid, "capacitaciones_eje_charts"))
        if len(vals) < 8:
            raise ValueError(f"Expected >=8 values in EJE chart {cid}, got {len(vals)}")
        yr_cap_sum = 0
        yr_func_sum = 0
        for rank_label, rank_code, cap_idx, func_idx in rank_specs:
            cap = parse_spanish_int(vals[cap_idx])[0]
            func = parse_spanish_int(vals[func_idx])[0]
            yr_cap_sum += cap
            yr_func_sum += func
            rows.append(
                {
                    "anio": yr,
                    "dimension": "personal_capacitado",
                    "cargo_judicial_raw": rank_label,
                    "cargo_judicial_cod": rank_code,
                    "cantidad": cap,
                    "fuente_origen": f"wpDataChart_{cid};2577_DATASET-EJE.xlsx",
                }
            )
            rows.append(
                {
                    "anio": yr,
                    "dimension": "personal_en_funciones",
                    "cargo_judicial_raw": rank_label,
                    "cargo_judicial_cod": rank_code,
                    "cantidad": func,
                    "fuente_origen": f"wpDataChart_{cid};2577_DATASET-EJE.xlsx",
                }
            )
        if yr not in wdt29_totals:
            raise ValueError(f"Missing year {yr} in wdtable_29.json")
        wdt_cap, wdt_func = wdt29_totals[yr]
        # Preserve wdtable_29 annual summary rows (including repaired '1.178' -> 1178).
        # Note: wdtable_29 column 1 is wpDataTables internal primary key 'wdt_ID' (6..11),
        # not a statistical measure, so only 'Personal capacitado' and 'Personal en funciones'
        # are emitted.
        rows.append(
            {
                "anio": yr,
                "dimension": "total_anual_capacitado",
                "cargo_judicial_raw": "Total anual (wdtable_29)",
                "cargo_judicial_cod": "EJE_TOTAL",
                "cantidad": wdt_cap,
                "fuente_origen": "wdtable_29",
            }
        )
        rows.append(
            {
                "anio": yr,
                "dimension": "total_anual_en_funciones",
                "cargo_judicial_raw": "Total anual (wdtable_29)",
                "cargo_judicial_cod": "EJE_TOTAL",
                "cantidad": wdt_func,
                "fuente_origen": "wdtable_29",
            }
        )
        if yr_cap_sum != wdt_cap:
            raise ValueError(f"EJE {yr} capacitado sum mismatch: {yr_cap_sum} != {wdt_cap}")
        if yr_func_sum != wdt_func:
            ctx.workbook_anomalies.append(
                {
                    "source": "tier1_wdtable/wdtable_29.json",
                    "domain": "capacitaciones_eje",
                    "anio": yr,
                    "anomaly_type": "rank_sum_vs_summary_table_delta",
                    "raw_value": wdt_func,
                    "repaired_value": yr_func_sum,
                    "resolution": (
                        f"In {yr}, sum of 4 active ranks in 2577.xlsx/c{cid} is {yr_func_sum} "
                        "(Vocales increased from 102 to 112), whereas wdtable_29 kept "
                        f"2016 total {wdt_func}."
                    ),
                }
            )

    if len(rows) != 60:
        raise ValueError(f"Expected 60 capacitaciones_eje rows, got {len(rows)}")
    rows.sort(key=lambda r: (r["anio"], r["dimension"], r["cargo_judicial_cod"]))
    return rows


# ---------------------------------------------------------------------------
# 8. Personal TCP 2022 (14 cargos x 2 sexes = 28 rows, sum=323)
# ---------------------------------------------------------------------------


def build_personal_tcp(raw_dir: Path) -> list[dict[str, Any]]:
    """Build personal_tcp.csv (14 cargos x 2 sexes = 28 rows, F=152, M=171, Total=323)."""
    wdt_31 = _load_json(raw_dir / "tier1_wdtable" / "wdtable_31.json")
    tcp_charts = _load_json(raw_dir / "tier1_dashboard" / "personal_tcp_charts.json")

    rows: list[dict[str, Any]] = []
    sum_f = 0
    sum_m = 0

    for r in _require_list(wdt_31, "data", "wdtable_31.json"):
        if not isinstance(r, list) or len(r) < 3:
            raise ValueError(f"Malformed row in wdtable_31.json: {r!r}")
        cargo_raw = clean_text(r[0], prevent_formula=True)
        if not cargo_raw:
            continue
        cargo_cod = map_cargo_tcp(cargo_raw)
        mujeres = parse_spanish_int(r[1])[0]
        varones = parse_spanish_int(r[2])[0]
        sum_f += mujeres
        sum_m += varones
        rows.append(
            {
                "anio": 2022,
                "cargo_tcp_raw": cargo_raw,
                "cargo_tcp_cod": cargo_cod,
                "sexo_raw": "Mujeres",
                "sexo_cod": "SEXO:F",
                "cantidad": mujeres,
                "fuente_origen": "wdtable_31;2596_DATASET-TCP.xlsx;wpDataChart_280",
            }
        )
        rows.append(
            {
                "anio": 2022,
                "cargo_tcp_raw": cargo_raw,
                "cargo_tcp_cod": cargo_cod,
                "sexo_raw": "Varones",
                "sexo_cod": "SEXO:M",
                "cantidad": varones,
                "fuente_origen": "wdtable_31;2596_DATASET-TCP.xlsx;wpDataChart_280",
            }
        )

    # Cross-check against c280
    c280 = _require_key(tcp_charts, "280", "personal_tcp_charts")
    _, c280_f_vals = _chart_cats_and_data(c280, series_idx=0)
    _, c280_m_vals = _chart_cats_and_data(c280, series_idx=1)
    c280_f = sum(parse_spanish_int(x)[0] for x in c280_f_vals)
    c280_m = sum(parse_spanish_int(x)[0] for x in c280_m_vals)
    if sum_f != 152 or sum_m != 171 or sum_f != c280_f or sum_m != c280_m or len(rows) != 28:
        raise ValueError(
            f"TCP integrity failure: F={sum_f}/{c280_f}, M={sum_m}/{c280_m}, rows={len(rows)}"
        )

    rows.sort(key=lambda r: (r["cargo_tcp_cod"], r["sexo_cod"]))
    return rows


# ---------------------------------------------------------------------------
# Orchestrator for all 10 Tier 1 Datasets
# ---------------------------------------------------------------------------


def build_all_tier1_datasets(
    *,
    raw_dir: Path,
    out_dir: Path,
    ref: ReferenceData,
    cw_maps: CrosswalkMaps,
    ctx: ReconciliationContext,
) -> list[WrittenTableMeta]:
    """Build and write all 10 Tier 1 statistical dataset CSVs + Parquet mirrors."""
    ds_dir = out_dir / "datasets"
    pq_dir = out_dir / "parquet"

    fem_rows, hue_rows, st_rows = build_feminicidios_and_huerfanos(raw_dir, ref, cw_maps, ctx)
    ley348_rows = build_delitos_ley348(raw_dir, ref, ctx)
    inf_rows = build_infanticidios(raw_dir, ref, ctx)
    ap_rows = build_acoso_politico(raw_dir, ref)
    trata_rows = build_trata_y_trafico(raw_dir, ref, ctx)
    aud_rows = build_auditorias_juridicas(raw_dir, ref)
    eje_rows = build_capacitaciones_eje(raw_dir, ctx)
    tcp_rows = build_personal_tcp(raw_dir)

    specs: list[tuple[str, list[dict[str, Any]], pa.Schema]] = [
        ("feminicidios_series", fem_rows, FEMINICIDIOS_SERIES_SCHEMA),
        ("huerfanos_feminicidio", hue_rows, HUERFANOS_SCHEMA),
        ("feminicidios_microdatos_st", st_rows, FEMINICIDIOS_MICRODATOS_ST_SCHEMA),
        ("delitos_ley348", ley348_rows, DELITOS_LEY348_SCHEMA),
        ("infanticidios", inf_rows, INFANTICIDIOS_SCHEMA),
        ("acoso_politico", ap_rows, ACOSO_POLITICO_SCHEMA),
        ("trata_y_trafico", trata_rows, TRATA_Y_TRAFICO_SCHEMA),
        ("auditorias_juridicas", aud_rows, AUDITORIAS_JURIDICAS_SCHEMA),
        ("capacitaciones_eje", eje_rows, CAPACITACIONES_EJE_SCHEMA),
        ("personal_tcp", tcp_rows, PERSONAL_TCP_SCHEMA),
    ]

    metas: list[WrittenTableMeta] = []
    for name, rows, schema in specs:
        meta = write_csv_and_parquet(
            kind="dataset",
            name=name,
            csv_path=ds_dir / f"{name}.csv",
            parquet_path=pq_dir / f"{name}.parquet",
            rows=rows,
            schema=schema,
        )
        metas.append(meta)
    return metas
