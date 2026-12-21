"""Orchestrator for Tier 1 + Tier 2 raw extraction and Bolivian DataMesh reference snapshots."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from obs_oj.extract.reference import extract_reference_snapshots
from obs_oj.extract.tier1_dashboards import extract_dashboards
from obs_oj.extract.tier1_media import extract_media
from obs_oj.extract.tier1_st_v1 import extract_st_v1
from obs_oj.extract.tier2_bj import extract_biblioteca_juridica
from obs_oj.extract.tier2_dlp import extract_dlp
from obs_oj.extract.tier2_jurisprudencia import extract_jurisprudencia_index
from obs_oj.extract.tier2_ninja_tables import extract_ninja_tables
from obs_oj.extract.tier2_sentencias import extract_concurso_sentencias
from obs_oj.http import DEFAULT_BASE_URL, FetchResult, PoliteHttpClient, write_raw_manifest


@dataclass(frozen=True)
class ExtractSummary:
    """Summary returned by run_extract after raw & reference manifests are written."""

    raw_manifest_path: Path
    reference_manifest_path: Path | None
    artifact_count: int
    cached_count: int
    tier_counts: dict[str, int]


def run_extract(
    *,
    raw_dir: Path,
    ref_dir: Path,
    skip_existing: bool = False,
    delay_seconds: float = 0.4,
    timeout_seconds: float = 30.0,
    read_timeout_seconds: float = 45.0,
    all_media: bool = False,
    fetch_bj_details: bool = False,
    skip_reference: bool = False,
    base_url: str = DEFAULT_BASE_URL,
    client: PoliteHttpClient | None = None,
    log: Callable[[str], None] | None = None,
) -> ExtractSummary:
    """Run strictly sequential Tier 1 + Tier 2 raw extraction and DataMesh reference caching."""
    emit = log or (lambda _msg: None)
    if raw_dir.is_symlink() and not raw_dir.exists():
        raise NotADirectoryError(f"Raw output path is a broken symlink: {raw_dir}")
    if raw_dir.exists() and not raw_dir.is_dir():
        raise NotADirectoryError(f"Raw output path is not a directory: {raw_dir}")
    if not skip_reference:
        if ref_dir.is_symlink() and not ref_dir.exists():
            raise NotADirectoryError(f"Reference output path is a broken symlink: {ref_dir}")
        if ref_dir.exists() and not ref_dir.is_dir():
            raise NotADirectoryError(f"Reference output path is not a directory: {ref_dir}")
        raw_res = raw_dir.resolve()
        ref_res = ref_dir.resolve()
        if raw_res == ref_res or raw_res in ref_res.parents or ref_res in raw_res.parents:
            raise ValueError(
                f"Reference output directory {ref_dir} overlaps raw output directory {raw_dir}; "
                "refusing destructive manifest overwrite."
            )
    raw_dir.mkdir(parents=True, exist_ok=True)

    owns_client = client is None
    active_client = client or PoliteHttpClient(
        base_url=base_url,
        delay_seconds=delay_seconds,
        timeout_seconds=timeout_seconds,
        read_timeout_seconds=read_timeout_seconds,
        concurrency=1,
        skip_existing=skip_existing,
    )

    try:
        artifacts: list[FetchResult] = []

        emit("[1/9] Extracting Tier 1 Media catalogs & canonical workbooks (wp/v2/media)...")
        artifacts.extend(extract_media(active_client, raw_dir, all_media=all_media))

        emit("[2/9] Extracting Tier 1 Active Dashboards (8 pages, wpDataCharts, wpDataTables)...")
        artifacts.extend(extract_dashboards(active_client, raw_dir))

        emit("[3/9] Extracting Tier 1 st/v1 Feminicidio microdata...")
        artifacts.extend(extract_st_v1(active_client, raw_dir))

        emit("[4/9] Extracting Tier 2 Biblioteca Jurídica (gral/v1 + cont/v1)...")
        artifacts.extend(
            extract_biblioteca_juridica(
                active_client, raw_dir, fetch_all_details=fetch_bj_details
            )
        )

        emit("[5/9] Extracting Tier 2 Concurso de Sentencias...")
        artifacts.extend(extract_concurso_sentencias(active_client, raw_dir))

        emit("[6/9] Extracting Tier 2 Jurisprudencia TSJ/TCP PDF index (/jurisprudencia-2/)...")
        artifacts.extend(extract_jurisprudencia_index(active_client, raw_dir))

        emit("[7/9] Extracting Tier 2 Document Library Pro (sitemap + folder AJAX)...")
        artifacts.extend(extract_dlp(active_client, raw_dir))

        emit("[8/9] Extracting Tier 2 13 Ninja Tables (victim-support directory)...")
        artifacts.extend(extract_ninja_tables(active_client, raw_dir))

        raw_manifest_path = write_raw_manifest(
            raw_dir,
            artifacts,
            source_base_url=base_url,
            concurrency=1,
        )

        ref_manifest_path: Path | None = None
        if not skip_reference:
            emit("[9/9] Extracting pinned Bolivian DataMesh reference CSVs (ine-dpa & obscd)...")
            ref_manifest_path = extract_reference_snapshots(active_client, ref_dir)
        else:
            emit("[9/9] Skipping reference snapshot download (--skip-reference).")

        tier_counts: dict[str, int] = {}
        cached_count = 0
        for art in artifacts:
            tier_counts[art.tier] = tier_counts.get(art.tier, 0) + 1
            if art.from_cache:
                cached_count += 1

        return ExtractSummary(
            raw_manifest_path=raw_manifest_path,
            reference_manifest_path=ref_manifest_path,
            artifact_count=len(artifacts),
            cached_count=cached_count,
            tier_counts=tier_counts,
        )
    finally:
        if owns_client:
            active_client.close()
