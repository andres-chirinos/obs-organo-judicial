"""Algorithmic anomaly repair helpers and reconciliation_report.json builder (F07)."""

from __future__ import annotations

import csv
import json
import math
import re
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import openpyxl
from lxml.etree import XMLSyntaxError
from openpyxl.utils.exceptions import InvalidFileException

from obs_oj.extract.tier1_dashboards import EXCLUDED_URLS
from obs_oj.http import atomic_write_json, sha256_file
from obs_oj.transform.io import WrittenTableMeta
from obs_oj.transform.text import clean_text

_EXCLUDED_URL_METADATA: dict[str, tuple[str, str]] = {
    "/wp-json/wp/v2/posts": (
        "spam",
        "17 excluded third-party promotional and piracy spam posts.",
    ),
    "/wp-sitemap-posts-post-1.xml": (
        "spam",
        "Sitemap indexing the 17 injected SEO spam blog posts.",
    ),
    "/wp-json/wp/v2/pages?per_page=100": (
        "broken",
        "Upstream WordPress REST endpoint returns HTTP 500 due to broken shortcode rendering.",
    ),
    "/indicadores-personal-tcp/": (
        "miswired",
        (
            "Copy-paste miswired page embedding EJE wdtable 29 and Auditorías charts 268-273 "
            "under TCP narrative."
        ),
    ),
    "/indicador-violencia-sexual/": (
        "mock_prototype",
        "Abandoned iChart mock prototype with hardcoded dummy numbers (180/58/15).",
    ),
    "/https-obs-organojudicial-gob-bo-indicadores-personal-tcp/": (
        "stub",
        "Empty 91 KB WordPress wrapper stub superseded by /indicadores-personal-tcp-2025/.",
    ),
    "/capacitacion-al-personal-del-organo-judicial-en-perspectiva-de-genero/": (
        "stub",
        "Empty 91 KB WordPress wrapper stub superseded by /capacitacion-eje/.",
    ),
    "/prueba-n/": ("test_page", "Internal WordPress test page."),
    "/test22/": ("test_page", "Internal WordPress test page."),
    "/indicadores/": (
        "spam_contaminated_hub",
        (
            "Hub page contaminated with injected third-party promotional spam text; "
            "child dashboards extracted directly."
        ),
    ),
    "/cruce-de-variables/": (
        "spam_contaminated_ui",
        (
            "Interactive UI page contaminated with injected third-party promotional spam text; "
            "underlying st/v1 API extracted directly."
        ),
    ),
}


def repair_chart_count(
    raw_value: int | float,
    reference_sum: int,
    *,
    source: str,
    domain: str,
    field_or_key: str,
) -> tuple[int, dict[str, Any] | None]:
    """Algorithmically detect and repair locale decimal-thousands or truncated-integer chart bugs.

    Rules (deterministic, cross-verified against disaggregated reference sums):
    1. Non-integer float (e.g. 9.22, 1.84, 1.33, 2.54): multiply by 1,000 (`round(v * 1000)`) and
       verify proximity to `reference_sum`.
    2. Truncated integer (`raw < 0.25 * reference_sum` with `reference_sum >= 500`):
       - If `raw * 10` is within 5% of `reference_sum`
         (e.g. `691 -> 6910` vs `6952`, or `185 -> 1850` vs `1850`), repair to `raw * 10`.
       - Otherwise (e.g. `17` from `'1.7'` vs `1702`), repair to `reference_sum`.
    """
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        raise ValueError(f"Numeric count required, got {raw_value!r}")
    if not math.isfinite(raw_value) or raw_value < 0:
        raise ValueError(f"Count must be finite and non-negative, got {raw_value!r}")
    if isinstance(reference_sum, bool) or not isinstance(reference_sum, int) or reference_sum < 0:
        raise ValueError(f"reference_sum must be a non-negative integer, got {reference_sum!r}")

    if isinstance(raw_value, float) and not raw_value.is_integer():
        if reference_sum <= 0:
            raise ValueError(
                f"Cannot cross-verify non-integer float {raw_value} against zero "
                f"reference_sum at {source} {field_or_key}"
            )
        repaired = round(raw_value * 1000)
        if abs(repaired - reference_sum) / reference_sum > 0.05:
            raise ValueError(
                f"Decimal-thousands candidate {raw_value} -> {repaired} diverges >5% from "
                f"disaggregated sum {reference_sum} at {source} {field_or_key}"
            )
        record = {
            "source": source,
            "domain": domain,
            "field_or_key": field_or_key,
            "anomaly_type": "locale_decimal_thousands",
            "raw_value": raw_value,
            "repaired_value": repaired,
            "reference_sum": reference_sum,
            "verification_basis": (
                f"Non-integer float {raw_value} multiplied by 1,000 = {repaired}, cross-verified "
                f"against disaggregated reference sum {reference_sum}."
            ),
        }
        return repaired, record

    int_val = int(raw_value)
    if reference_sum >= 500 and int_val < 0.25 * reference_sum:
        scaled_10 = int_val * 10
        if abs(scaled_10 - reference_sum) / reference_sum < 0.05:
            repaired = scaled_10
            basis = (
                f"Truncated integer {int_val} (<25% of reference sum {reference_sum}); "
                f"{int_val} * 10 = {repaired} within 5% of reference sum {reference_sum}."
            )
        else:
            repaired = reference_sum
            basis = (
                f"Severely truncated integer {int_val} (<25% of reference sum {reference_sum}, "
                f"originating from locale thousands truncation); "
                f"repaired via disaggregated sum {repaired}."
            )
        record = {
            "source": source,
            "domain": domain,
            "field_or_key": field_or_key,
            "anomaly_type": "truncated_integer_thousands",
            "raw_value": int_val,
            "repaired_value": repaired,
            "reference_sum": reference_sum,
            "verification_basis": basis,
        }
        return repaired, record

    return int_val, None


def audit_ley348_workbooks(raw_dir: Path, ctx: ReconciliationContext) -> None:
    """Programmatically audit 3359_2026-3.xlsx (11 floats) & 3343_delitos-departamentos.csv."""
    # 1. Audit 3359_2026-3.xlsx for locale decimal-thousands floats
    xlsx_3359 = raw_dir / "tier1_media" / "files" / "3359_2026-3.xlsx"
    if xlsx_3359.exists():
        try:
            wb = openpyxl.load_workbook(xlsx_3359, data_only=True, read_only=True)
            try:
                ws = wb[wb.sheetnames[0]]
                rows = list(ws.iter_rows(values_only=True))
            finally:
                wb.close()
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
            raise ValueError(f"Invalid or corrupt workbook {xlsx_3359}: {exc}") from exc
        if rows:
            headers = [clean_text(h, prevent_formula=False) for h in rows[0]]
            float_cells: list[dict[str, Any]] = []
            for r in rows[1:]:
                offense = clean_text(r[0], prevent_formula=False) if r else ""
                for col_idx in range(1, min(len(headers), len(r))):
                    val = r[col_idx]
                    if isinstance(val, float):
                        if not math.isfinite(val):
                            raise ValueError(
                                f"Non-finite float value {val!r} in {xlsx_3359} "
                                f"(offense={offense!r}, territory={headers[col_idx]!r})"
                            )
                        if not val.is_integer():
                            scaled = val * 1000
                            if not math.isfinite(scaled):
                                raise ValueError(
                                    f"Scaled float value {val!r} * 1000 overflows finite range "
                                    f"in {xlsx_3359} (offense={offense!r}, "
                                    f"territory={headers[col_idx]!r})"
                                )
                            float_cells.append(
                                {
                                    "offense": offense,
                                    "territory": headers[col_idx],
                                    "raw_value": val,
                                    "inferred_integer": round(scaled),
                                }
                            )
            ctx.workbook_anomalies.append(
                {
                    "source": "tier1_media/files/3359_2026-3.xlsx",
                    "domain": "delitos_ley348",
                    "anomaly_type": "workbook_decimal_thousands_floats",
                    "count": len(float_cells),
                    "resolution": (
                        "Live 2026 wpDataCharts (c327-c338) are newer and clean integers; "
                        "3359_2026-3.xlsx retained as reference snapshot only."
                    ),
                    "cells": float_cells,
                }
            )

    # 2. Audit 3343_delitos-departamentos.csv for Spanish dot-thousands and literal 'D'
    csv_3343 = raw_dir / "tier1_media" / "files" / "3343_delitos-departamentos.csv"
    if csv_3343.exists():
        dot_thousands_count = 0
        non_numeric_cells: list[dict[str, Any]] = []
        try:
            with csv_3343.open("r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    dept = clean_text(row.get("Departamento", ""), prevent_formula=False)
                    for year_col, raw_val in row.items():
                        if year_col is None:
                            raise ValueError(
                                f"Ragged CSV row in {csv_3343}: extra columns {raw_val!r}"
                            )
                        if year_col == "Departamento" or raw_val is None:
                            continue
                        if not isinstance(raw_val, str):
                            raise ValueError(
                                f"Non-string cell in {csv_3343} ({year_col!r}): {raw_val!r}"
                            )
                        cell = raw_val.strip()
                        if re.fullmatch(r"\d+\.\d+", cell):
                            dot_thousands_count += 1
                        elif not cell.isdigit():
                            non_numeric_cells.append(
                                {"departamento": dept, "anio": year_col, "raw_value": cell}
                            )
        except (csv.Error, UnicodeDecodeError) as exc:
            raise ValueError(f"Malformed CSV in {csv_3343}: {exc}") from exc
        ctx.workbook_anomalies.append(
            {
                "source": "tier1_media/files/3343_delitos-departamentos.csv",
                "domain": "delitos_ley348",
                "anomaly_type": "csv_locale_thousands_and_non_numeric_cell",
                "dot_thousands_string_cells": dot_thousands_count,
                "non_numeric_cells": non_numeric_cells,
                "resolution": (
                    "Canonical delitos_ley348.csv is built from reconciled geo x year offense "
                    "charts cross-verified against 2685.xlsx (0 non-numeric cells)."
                ),
            }
        )


@dataclass
class ReconciliationContext:
    """Mutable collector for all M2 anomaly repairs, parity checks, and audit metadata."""

    decimal_thousands_and_truncation_repairs: list[dict[str, Any]] = field(default_factory=list)
    bolivia_sum_discrepancies: list[dict[str, Any]] = field(default_factory=list)
    workbook_anomalies: list[dict[str, Any]] = field(default_factory=list)
    eje_dot_thousands_repairs: list[dict[str, Any]] = field(default_factory=list)
    feminicidios_st_v1_vs_dashboard_annual: list[dict[str, Any]] = field(default_factory=list)
    st_v1_quarantine_summary: dict[str, Any] = field(default_factory=dict)
    trata_y_trafico_reconciliation: dict[str, Any] = field(default_factory=dict)
    tier2_summary: dict[str, Any] = field(default_factory=dict)
    dlp_spam_blocks_skipped: int = 0
    bj_ipi_chars_stripped: int = 0
    bj_formula_prefixes_sanitized: int = 0

    def build_report_dict(
        self,
        *,
        raw_dir: Path,
        ref_dir: Path,
        out_dir: Path,
        written_tables: list[WrittenTableMeta],
    ) -> dict[str, Any]:
        raw_manifest = raw_dir / "manifest.json"
        ref_manifest = ref_dir / "manifest.json"
        if not raw_manifest.resolve().is_relative_to(raw_dir.resolve()):
            raise ValueError(f"Raw manifest escapes raw directory: {raw_manifest}")
        if not ref_manifest.resolve().is_relative_to(ref_dir.resolve()):
            raise ValueError(f"Reference manifest escapes reference directory: {ref_manifest}")

        source_extracted_at = "1970-01-01T00:00:00Z"
        if raw_manifest.exists():
            raw_manifest_data = json.loads(raw_manifest.read_text(encoding="utf-8"))
            extracted_val = raw_manifest_data.get("extracted_at")
            if isinstance(extracted_val, str) and extracted_val.strip():
                source_extracted_at = extracted_val.strip()

        excluded_urls_list = []
        for path in sorted(EXCLUDED_URLS):
            cat, reason = _EXCLUDED_URL_METADATA.get(path, ("excluded", "Excluded by M1 policy."))
            excluded_urls_list.append({"path": path, "category": cat, "reason": reason})

        dataset_row_counts = {m.name: m.rows for m in written_tables if m.kind == "dataset"}
        classification_row_counts = {
            m.name: m.rows for m in written_tables if m.kind == "classification"
        }
        crosswalk_row_counts = {m.name: m.rows for m in written_tables if m.kind == "crosswalk"}

        return {
            "schema_version": "1.0",
            "generated_at": source_extracted_at,
            "source_extracted_at": source_extracted_at,
            "raw_manifest_sha256": sha256_file(raw_manifest) if raw_manifest.exists() else "",
            "reference_manifest_sha256": sha256_file(ref_manifest) if ref_manifest.exists() else "",
            "decimal_thousands_and_truncation_repairs": (
                self.decimal_thousands_and_truncation_repairs
            ),
            "bolivia_sum_discrepancies": self.bolivia_sum_discrepancies,
            "workbook_anomalies": self.workbook_anomalies,
            "eje_dot_thousands_repairs": self.eje_dot_thousands_repairs,
            "feminicidios_st_v1_vs_dashboard_annual": (self.feminicidios_st_v1_vs_dashboard_annual),
            "st_v1_quarantine_summary": self.st_v1_quarantine_summary,
            "trata_y_trafico_reconciliation": self.trata_y_trafico_reconciliation,
            "tier2_summary": self.tier2_summary,
            "excluded_pages_and_spam_sanitization": {
                "excluded_urls_count": len(excluded_urls_list),
                "excluded_urls": excluded_urls_list,
                "excluded_news_posts_count": 3718,
                "excluded_spam_blog_posts_count": 17,
                "dlp_raw_html_spam_blocks_skipped": self.dlp_spam_blocks_skipped,
                "bj_details_ipi_chars_stripped": self.bj_ipi_chars_stripped,
                "bj_details_formula_prefixes_sanitized": self.bj_formula_prefixes_sanitized,
            },
            "dataset_row_counts": dataset_row_counts,
            "classification_row_counts": classification_row_counts,
            "crosswalk_row_counts": crosswalk_row_counts,
            "file_inventory": {
                "datasets_count": len(dataset_row_counts),
                "classifications_count": len(classification_row_counts),
                "crosswalks_count": len(crosswalk_row_counts),
                "total_csv_count": len(written_tables),
                "total_parquet_count": len(written_tables),
                "files": [m.to_inventory_dict(out_dir) for m in written_tables],
            },
        }

    def write_report(
        self,
        *,
        raw_dir: Path,
        ref_dir: Path,
        out_dir: Path,
        written_tables: list[WrittenTableMeta],
    ) -> Path:
        report_path = out_dir / "reconciliation_report.json"
        payload = self.build_report_dict(
            raw_dir=raw_dir,
            ref_dir=ref_dir,
            out_dir=out_dir,
            written_tables=written_tables,
        )
        atomic_write_json(report_path, payload)
        return report_path
