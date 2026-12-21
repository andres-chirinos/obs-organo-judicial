"""Offline-deterministic Milestone 2 transformation pipeline orchestrator."""

from __future__ import annotations

import csv
import io
import json
import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from odkn.domain.crosswalk_rules import is_formula_cell
from odkn.domain.security import scan_ipi

from obs_oj.transform.classifications import build_all_classifications
from obs_oj.transform.crosswalks import build_all_crosswalks
from obs_oj.transform.io import WrittenTableMeta, assert_tree_confined, load_reference_data
from obs_oj.transform.reconcile import ReconciliationContext
from obs_oj.transform.text import find_spam_tokens
from obs_oj.transform.tier1 import build_all_tier1_datasets
from obs_oj.transform.tier2 import build_all_tier2_datasets

_REQUIRED_RAW_FILES: tuple[str, ...] = (
    "manifest.json",
    "tier1_dashboard/feminicidios_charts.json",
    "tier1_dashboard/ley348_charts.json",
    "tier1_dashboard/infanticidios_charts.json",
    "tier1_dashboard/acoso_politico_charts.json",
    "tier1_dashboard/trata_y_trafico_charts.json",
    "tier1_dashboard/capacitaciones_eje_charts.json",
    "tier1_dashboard/personal_tcp_charts.json",
    "tier1_wdtable/wdtable_7.json",
    "tier1_wdtable/wdtable_10.json",
    "tier1_wdtable/wdtable_11.json",
    "tier1_wdtable/wdtable_13.json",
    "tier1_wdtable/wdtable_25.json",
    "tier1_wdtable/wdtable_26.json",
    "tier1_wdtable/wdtable_27.json",
    "tier1_wdtable/wdtable_28.json",
    "tier1_wdtable/wdtable_29.json",
    "tier1_wdtable/wdtable_31.json",
    "tier1_wdtable/wdtable_48.json",
    "tier1_wdtable/wdtable_50.json",
    "tier1_media/files/3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx",
    "tier1_media/files/2685_Delitos-348-por-departamento-ok.xlsx",
    "tier1_media/files/3359_2026-3.xlsx",
    "tier1_media/files/3343_delitos-departamentos.csv",
    "tier1_st_v1/obtener_dataset.json",
    "tier2_jurisprudencia_pdf_index/jurisprudencia_2.html",
)

_REQUIRED_RAW_DIRS: tuple[str, ...] = (
    "tier2_bj",
    "tier2_sentencias",
    "tier2_dlp",
    "tier2_ninja_tables",
)


def _validate_non_overlapping_output(
    out_dir: Path,
    input_dirs: tuple[Path, ...],
) -> None:
    """Reject output directory overlapping (equal, ancestor, or descendant of) input dirs."""
    out_res = out_dir.resolve()
    for inp in input_dirs:
        inp_res = inp.resolve()
        if out_res == inp_res or out_res in inp_res.parents or inp_res in out_res.parents:
            raise ValueError(
                f"Output directory {out_dir} overlaps input directory {inp}; "
                "refusing destructive write."
            )


def _validate_raw_snapshot(raw_dir: Path) -> None:
    """Verify raw manifest, required files, and manifest artifacts before writing outputs."""
    raw_root = raw_dir.resolve()
    manifest_path = raw_dir / "manifest.json"
    if not manifest_path.resolve().is_relative_to(raw_root):
        raise ValueError(f"Raw snapshot manifest escapes raw directory: {manifest_path}")
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Raw snapshot manifest not found: {manifest_path}. Run 'obs-oj extract' first."
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Invalid JSON in raw snapshot manifest {manifest_path}: {exc}") from exc
    if not isinstance(manifest, dict) or not isinstance(manifest.get("artifacts"), list):
        raise ValueError(
            f"Malformed raw snapshot manifest (missing artifacts list): {manifest_path}"
        )
    if not manifest["artifacts"]:
        raise ValueError(f"Raw snapshot manifest has empty artifacts list: {manifest_path}")

    for idx, art in enumerate(manifest["artifacts"]):
        if not isinstance(art, dict):
            raise ValueError(
                f"Malformed non-object artifact entry at index {idx} in {manifest_path}"
            )
        rel_path = art.get("path")
        if not isinstance(rel_path, str) or not rel_path.strip():
            raise ValueError(
                f"Missing or invalid artifact path at index {idx} in {manifest_path}"
            )
        rel_obj = Path(rel_path)
        if rel_path.startswith("/") or rel_obj.is_absolute() or ".." in rel_obj.parts:
            raise ValueError(f"Invalid or escaping artifact path in manifest: {rel_path!r}")
        art_path = raw_dir / rel_path
        if not art_path.resolve().is_relative_to(raw_root):
            raise ValueError(f"Invalid or escaping artifact path in manifest: {rel_path!r}")
        if not art_path.is_file():
            raise FileNotFoundError(
                f"Raw snapshot artifact declared in manifest is missing: {art_path}"
            )

    for rel_file in _REQUIRED_RAW_FILES:
        path = raw_dir / rel_file
        if not path.resolve().is_relative_to(raw_root):
            raise ValueError(f"Required raw snapshot file escapes raw directory: {rel_file!r}")
        if not path.is_file():
            raise FileNotFoundError(f"Missing required raw snapshot file: {path}")

    for rel_dir in _REQUIRED_RAW_DIRS:
        path = raw_dir / rel_dir
        if not path.resolve().is_relative_to(raw_root):
            raise ValueError(f"Required raw snapshot directory escapes raw directory: {rel_dir!r}")
        if not path.is_dir():
            raise FileNotFoundError(f"Missing required raw snapshot directory: {path}")

    assert_tree_confined(raw_dir, "Raw snapshot")


@dataclass(frozen=True)
class TransformSummary:
    """Summary returned by `run_transform` for CLI reporting and tests."""

    out_dir: Path
    reconciliation_report_path: Path
    datasets_count: int
    classifications_count: int
    crosswalks_count: int
    parquet_count: int
    tables: tuple[WrittenTableMeta, ...]


def _verify_processed_hygiene(
    written_tables: list[WrittenTableMeta],
    report_path: Path | None = None,
) -> None:
    """Fail-closed audit verifying zero spam, zero BOM/CR, zero IPI, and zero formula cells."""
    for meta in written_tables:
        raw_bytes = meta.csv_path.read_bytes()
        if raw_bytes.startswith(b"\xef\xbb\xbf"):
            raise ValueError(f"UTF-8 BOM detected in {meta.csv_path}")
        if b"\r" in raw_bytes:
            raise ValueError(f"CR byte detected in {meta.csv_path}")
        if b"\x00" in raw_bytes:
            raise ValueError(f"NUL byte detected in {meta.csv_path}")
        text = raw_bytes.decode("utf-8")
        spam = find_spam_tokens(text)
        if spam:
            raise ValueError(f"Spam tokens {spam} detected in {meta.csv_path}")
        ipi_hits = scan_ipi(text)
        if ipi_hits:
            raise ValueError(f"IPI artifacts {ipi_hits} detected in {meta.csv_path}")
        reader = csv.reader(io.StringIO(text))
        try:
            for row_idx, row in enumerate(reader, start=1):
                for col_idx, cell in enumerate(row):
                    if is_formula_cell(cell):
                        raise ValueError(
                            f"Formula injection cell detected in {meta.csv_path} "
                            f"at row {row_idx}, col {col_idx}: {cell!r}"
                        )
        except csv.Error as exc:
            raise ValueError(f"Malformed CSV in {meta.csv_path}: {exc}") from exc

    if report_path is not None and report_path.exists():
        rep_bytes = report_path.read_bytes()
        if rep_bytes.startswith(b"\xef\xbb\xbf"):
            raise ValueError(f"UTF-8 BOM detected in {report_path}")
        if b"\r" in rep_bytes:
            raise ValueError(f"CR byte detected in {report_path}")
        if b"\x00" in rep_bytes:
            raise ValueError(f"NUL byte detected in {report_path}")
        rep_text = rep_bytes.decode("utf-8")
        rep_spam = find_spam_tokens(rep_text)
        if rep_spam:
            raise ValueError(f"Spam tokens {rep_spam} detected in {report_path}")
        rep_ipi = scan_ipi(rep_text)
        if rep_ipi:
            raise ValueError(f"IPI artifacts {rep_ipi} detected in {report_path}")


def _assert_dir_tree_writable(target_dir: Path) -> None:
    """Pre-flight check that target_dir and all non-symlink subdirs are writable."""
    if not os.access(target_dir, os.W_OK | os.X_OK):
        raise PermissionError(f"Output directory is not writable: {target_dir}")
    stack: list[Path] = [target_dir]
    while stack:
        cur = stack.pop()
        with os.scandir(cur) as it:
            for entry in it:
                if entry.is_dir(follow_symlinks=False):
                    sub = Path(entry.path)
                    if not os.access(sub, os.R_OK | os.W_OK | os.X_OK):
                        raise PermissionError(
                            f"Subdirectory inside output target is not writable: {sub}"
                        )
                    stack.append(sub)


def _publish_staged_dir(stage_dir: Path, out_dir: Path) -> None:
    """Atomically publish a validated staging directory into out_dir with rollback."""
    if not out_dir.exists():
        os.replace(stage_dir, out_dir)
        return

    _assert_dir_tree_writable(out_dir)

    backup_parent = out_dir.resolve().parent
    backup_dir = Path(tempfile.mkdtemp(prefix=".obs_oj_transform_bak_", dir=backup_parent))
    moved_to_backup: list[str] = []
    moved_from_stage: list[str] = []
    swap_succeeded = False

    try:
        for child in list(out_dir.iterdir()):
            os.replace(child, backup_dir / child.name)
            moved_to_backup.append(child.name)

        for child in list(stage_dir.iterdir()):
            os.replace(child, out_dir / child.name)
            moved_from_stage.append(child.name)

        stage_dir.rmdir()
        swap_succeeded = True
    except BaseException:
        for name in reversed(moved_from_stage):
            dst = out_dir / name
            if dst.exists() or dst.is_symlink():
                os.replace(dst, stage_dir / name)
        for name in reversed(moved_to_backup):
            src = backup_dir / name
            if src.exists() or src.is_symlink():
                os.replace(src, out_dir / name)
        raise
    finally:
        if swap_succeeded:
            shutil.rmtree(backup_dir, ignore_errors=False)
        elif backup_dir.exists() and not any(backup_dir.iterdir()):
            backup_dir.rmdir()


def _rebase_table_metas(
    tables: list[WrittenTableMeta],
    stage_dir: Path,
    out_dir: Path,
) -> tuple[WrittenTableMeta, ...]:
    stage_root = stage_dir.resolve()
    out_root = out_dir.resolve()
    rebased: list[WrittenTableMeta] = []
    for meta in tables:
        rel_csv = meta.csv_path.resolve().relative_to(stage_root)
        rel_pq = meta.parquet_path.resolve().relative_to(stage_root)
        rebased.append(
            WrittenTableMeta(
                kind=meta.kind,
                name=meta.name,
                csv_path=out_root / rel_csv,
                parquet_path=out_root / rel_pq,
                rows=meta.rows,
                columns=meta.columns,
                csv_sha256=meta.csv_sha256,
                parquet_sha256=meta.parquet_sha256,
            )
        )
    return tuple(rebased)


def run_transform(
    *,
    raw_dir: Path,
    ref_dir: Path,
    out_dir: Path,
    log: Callable[[str], None] | None = None,
) -> TransformSummary:
    """Execute the complete offline M2 transformation from raw_dir + ref_dir -> out_dir."""
    emit = log or (lambda _msg: None)

    if not raw_dir.exists():
        raise FileNotFoundError(f"Raw snapshot directory does not exist: {raw_dir}")
    if not raw_dir.is_dir():
        raise NotADirectoryError(f"Raw snapshot path is not a directory: {raw_dir}")
    if not ref_dir.exists():
        raise FileNotFoundError(f"Reference snapshot directory does not exist: {ref_dir}")
    if not ref_dir.is_dir():
        raise NotADirectoryError(f"Reference snapshot path is not a directory: {ref_dir}")
    if out_dir.is_symlink() and not out_dir.exists():
        raise NotADirectoryError(f"Output path is a broken symlink: {out_dir}")
    if out_dir.exists() and not out_dir.is_dir():
        raise NotADirectoryError(f"Output path is not a directory: {out_dir}")

    _validate_non_overlapping_output(out_dir, (raw_dir, ref_dir))
    _validate_raw_snapshot(raw_dir)
    emit(f"Loading DataMesh reference snapshots from {ref_dir} ...")
    ref = load_reference_data(ref_dir)

    out_parent = out_dir.resolve().parent
    out_parent.mkdir(parents=True, exist_ok=True)
    stage_dir = Path(tempfile.mkdtemp(prefix=".obs_oj_transform_", dir=out_parent))

    try:
        ctx = ReconciliationContext()
        written: list[WrittenTableMeta] = []

        emit("Building 11 controlled local Classifications ...")
        classifications, cls_metas = build_all_classifications(stage_dir)
        written.extend(cls_metas)

        emit("Building 8 standalone XKOS Crosswalks ...")
        cw_maps, cw_metas = build_all_crosswalks(
            out_dir=stage_dir,
            ref=ref,
            classifications=classifications,
        )
        written.extend(cw_metas)

        emit("Transforming 10 Tier 1 statistical datasets (hybrid reconciliation & bug repair) ...")
        tier1_metas = build_all_tier1_datasets(
            raw_dir=raw_dir,
            out_dir=stage_dir,
            ref=ref,
            cw_maps=cw_maps,
            ctx=ctx,
        )
        written.extend(tier1_metas)

        emit("Transforming 5 Tier 2 legal registries and geolocated directory ...")
        tier2_metas = build_all_tier2_datasets(
            raw_dir=raw_dir,
            out_dir=stage_dir,
            ref=ref,
            cw_maps=cw_maps,
            ctx=ctx,
        )
        written.extend(tier2_metas)

        stage_report_path = ctx.write_report(
            raw_dir=raw_dir,
            ref_dir=ref_dir,
            out_dir=stage_dir,
            written_tables=written,
        )

        emit(
            "Verifying zero BOM/CRLF, zero IPI, zero formulas, and zero spam tokens across "
            "all processed outputs ..."
        )
        _verify_processed_hygiene(written, report_path=stage_report_path)

        rebased_tables = _rebase_table_metas(written, stage_dir, out_dir)
        _publish_staged_dir(stage_dir, out_dir)
        report_path = out_dir / "reconciliation_report.json"
        emit(f"Wrote reconciliation report -> {report_path}")
    finally:
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)

    datasets_count = sum(1 for m in rebased_tables if m.kind == "dataset")
    classifications_count = sum(1 for m in rebased_tables if m.kind == "classification")
    crosswalks_count = sum(1 for m in rebased_tables if m.kind == "crosswalk")

    return TransformSummary(
        out_dir=out_dir,
        reconciliation_report_path=report_path,
        datasets_count=datasets_count,
        classifications_count=classifications_count,
        crosswalks_count=crosswalks_count,
        parquet_count=len(rebased_tables),
        tables=rebased_tables,
    )
