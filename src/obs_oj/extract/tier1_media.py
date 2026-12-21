"""Tier 1 Media extractor (F02): wp/v2/media .xlsx + .csv catalogs and canonical workbooks."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse

import openpyxl
from lxml.etree import XMLSyntaxError
from openpyxl.utils.exceptions import InvalidFileException

from obs_oj.http import (
    FetchResult,
    PoliteHttpClient,
    atomic_write_json,
    register_local_artifact,
)

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_MIME = "text/csv"
ZIP_MAGIC = b"PK\x03\x04"


@dataclass(frozen=True)
class CanonicalWorkbookSpec:
    """Verified canonical source workbook in wp/v2/media."""

    media_id: int
    filename: str
    domain: str


CANONICAL_WORKBOOKS: tuple[CanonicalWorkbookSpec, ...] = (
    CanonicalWorkbookSpec(3492, "FEMINICIDIO-2025-MARZO-DATASET.xlsx", "feminicidios"),
    CanonicalWorkbookSpec(3490, "huerfanos_feminicidio_bolivia_2020_2026.xlsx", "huerfanos"),
    CanonicalWorkbookSpec(3489, "Victimas-Secundarias.xlsx", "huerfanos"),
    CanonicalWorkbookSpec(3419, "FEMINICIDIO-2026-DATASET.xlsx", "feminicidios"),
    CanonicalWorkbookSpec(3359, "2026-3.xlsx", "ley348"),
    CanonicalWorkbookSpec(3343, "delitos-departamentos.csv", "ley348"),
    CanonicalWorkbookSpec(3331, "Delitos-348-por-departamento-2026-2.xlsx", "ley348"),
    CanonicalWorkbookSpec(2685, "Delitos-348-por-departamento-ok.xlsx", "ley348"),
    CanonicalWorkbookSpec(2596, "DATASET-TCP.xlsx", "personal_tcp"),
    CanonicalWorkbookSpec(2577, "DATASET-EJE.xlsx", "capacitaciones_eje"),
    CanonicalWorkbookSpec(2525, "DATASET-AUDITORIAS.xlsx", "auditorias_juridicas"),
    CanonicalWorkbookSpec(2491, "OEP-VIOLENCIA-POLITICA-1.xlsx", "acoso_politico"),
    CanonicalWorkbookSpec(2467, "ACOBOL-ACOSO-POLITICO-OBSERVATORIO.xlsx", "acoso_politico"),
    CanonicalWorkbookSpec(2457, "INFANTICIDIO-OBSERVATORIO-COMITE.xlsx", "infanticidios"),
)


def validate_xlsx_file(path: Path) -> list[str]:
    """Verify ZIP magic bytes and openpyxl parseability of a downloaded .xlsx workbook."""
    header = path.read_bytes()[:4]
    if header != ZIP_MAGIC:
        raise ValueError(
            f"Workbook {path.name} does not start with ZIP magic bytes "
            f"PK\\x03\\x04 (got {header!r})"
        )
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            sheets = list(wb.sheetnames)
        finally:
            wb.close()
    except (
        zipfile.BadZipFile,
        InvalidFileException,
        KeyError,
        ET.ParseError,
        XMLSyntaxError,
        TypeError,
        OSError,
        zlib.error,
        EOFError,
    ) as exc:
        raise ValueError(f"Invalid or corrupt XLSX workbook {path.name}: {exc}") from exc
    if not sheets:
        raise ValueError(f"Workbook {path.name} contains zero worksheets")
    return sheets


def validate_csv_file(path: Path) -> None:
    """Verify a downloaded .csv file is non-empty decodable text."""
    raw = path.read_bytes()
    if not raw.strip():
        raise ValueError(f"CSV file {path.name} is empty")
    try:
        raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw.decode("latin-1")


def _fetch_paginated_media_catalog(
    client: PoliteHttpClient,
    *,
    mime_type: str,
    artifact_id: str,
    dest_path: Path,
    raw_dir: Path,
) -> tuple[list[dict[str, Any]], FetchResult]:
    base_endpoint = client.resolve_url("/wp-json/wp/v2/media")
    canonical_url = f"{base_endpoint}?per_page=100&mime_type={mime_type}"

    if client.skip_existing and dest_path.exists() and dest_path.stat().st_size > 0:
        try:
            items = json.loads(dest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            items = None
        if isinstance(items, list):
            result = register_local_artifact(
                artifact_id=artifact_id,
                tier="tier1_media",
                url=canonical_url,
                method="GET",
                dest_path=dest_path,
                raw_root=raw_dir,
                http_status=200,
                from_cache=True,
            )
            return items, result

    items: list[dict[str, Any]] = []
    page = 1
    total_pages = 1
    last_status = 200

    while page <= total_pages:
        resp = client.request(
            "GET",
            "/wp-json/wp/v2/media",
            params={"per_page": 100, "mime_type": mime_type, "page": page},
        )
        last_status = resp.status_code
        batch = resp.json()
        if not isinstance(batch, list):
            raise ValueError(f"Expected list from wp/v2/media page {page}, got {type(batch)}")
        items.extend(batch)

        if page == 1:
            header_total_pages = resp.headers.get("X-WP-TotalPages")
            if header_total_pages is not None:
                total_pages = max(1, int(header_total_pages))
        page += 1

    atomic_write_json(dest_path, items)
    result = register_local_artifact(
        artifact_id=artifact_id,
        tier="tier1_media",
        url=canonical_url,
        method="GET",
        dest_path=dest_path,
        raw_root=raw_dir,
        http_status=last_status,
        from_cache=False,
    )
    return items, result


def extract_media(
    client: PoliteHttpClient,
    raw_dir: Path,
    *,
    all_media: bool = False,
) -> list[FetchResult]:
    """Fetch wp/v2/media .xlsx/.csv catalogs and download canonical (or all) workbooks."""
    media_dir = raw_dir / "tier1_media"
    files_dir = media_dir / "files"
    results: list[FetchResult] = []

    xlsx_items, xlsx_cat_res = _fetch_paginated_media_catalog(
        client,
        mime_type=XLSX_MIME,
        artifact_id="tier1_media_xlsx_catalog",
        dest_path=media_dir / "media_xlsx_catalog.json",
        raw_dir=raw_dir,
    )
    results.append(xlsx_cat_res)

    csv_items, csv_cat_res = _fetch_paginated_media_catalog(
        client,
        mime_type=CSV_MIME,
        artifact_id="tier1_media_csv_catalog",
        dest_path=media_dir / "media_csv_catalog.json",
        raw_dir=raw_dir,
    )
    results.append(csv_cat_res)

    catalog_by_id: dict[int, dict[str, Any]] = {}
    for entry in [*xlsx_items, *csv_items]:
        if not isinstance(entry, dict) or "id" not in entry or "source_url" not in entry:
            raise ValueError(f"Malformed wp/v2/media catalog entry: {entry!r}")
        try:
            entry_id = int(entry["id"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid media entry id: {entry.get('id')!r}") from exc
        catalog_by_id[entry_id] = entry

    download_targets: list[tuple[int, str, str]] = []
    if all_media:
        for entry in [*xlsx_items, *csv_items]:
            media_id = int(entry["id"])
            source_url = client.ensure_same_origin(str(entry["source_url"]))
            filename = PurePosixPath(urlparse(source_url).path).name or f"media_{media_id}"
            download_targets.append((media_id, filename, source_url))
    else:
        for spec in CANONICAL_WORKBOOKS:
            if spec.media_id not in catalog_by_id:
                raise ValueError(
                    f"Canonical workbook media_id={spec.media_id} ({spec.filename}) "
                    "not found in wp/v2/media catalog"
                )
            source_url = client.ensure_same_origin(str(catalog_by_id[spec.media_id]["source_url"]))
            download_targets.append((spec.media_id, spec.filename, source_url))

    expected_files_dir = files_dir.resolve()
    for media_id, filename, source_url in download_targets:
        safe_source_url = client.ensure_same_origin(source_url)
        dest_path = files_dir / f"{media_id}_{filename}"
        if dest_path.resolve().parent != expected_files_dir:
            raise ValueError(f"Media file path escapes target directory: {dest_path}")
        res = client.fetch_to_file(
            artifact_id=f"tier1_media_file_{media_id}",
            tier="tier1_media",
            url=safe_source_url,
            dest_path=dest_path,
            raw_root=raw_dir,
            method="GET",
        )
        if filename.lower().endswith(".xlsx"):
            validate_xlsx_file(dest_path)
        elif filename.lower().endswith(".csv"):
            validate_csv_file(dest_path)
        results.append(res)

    return results
