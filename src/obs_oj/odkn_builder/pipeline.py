"""End-to-end deterministic ODKN v0.4 / OKF v0.3 bundle builder pipeline."""

from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from odkn import ValidationOptions, profile_bundle_dir, sync_schema_indexes, validate_bundle_dir

from obs_oj.odkn_builder.common import load_source_extracted_at
from obs_oj.odkn_builder.computations import build_computations
from obs_oj.odkn_builder.layer1_data import build_root_files, build_tabular_concepts
from obs_oj.odkn_builder.layer1_semantic import build_semantic_concepts
from obs_oj.odkn_builder.plane0 import (
    CLASSIFICATION_SLUGS,
    CROSSWALK_SLUGS,
    DATASET_SLUGS,
    build_plane0,
    get_resource_fields,
    validate_csv_against_schema,
)
from obs_oj.odkn_builder.sidecars import build_sidecars

MAX_BUNDLE_BYTES = 50 * 1024 * 1024  # 50 MiB open_bundle() cap
MAX_BUNDLE_FILES = 2_000


@dataclass(frozen=True)
class BuildOdknSummary:
    """Summary of an offline-deterministic ODKN v0.4 bundle build."""

    odkn_dir: Path
    extracted_at: str
    datasets_count: int
    classifications_count: int
    crosswalks_count: int
    variables_count: int
    concepts_count: int
    metrics_count: int
    rules_count: int
    computations_count: int
    access_descriptors_count: int
    policy_hints_count: int
    drift_profiled_count: int
    total_files: int
    total_bytes: int


def _assert_dir_tree_writable(target_dir: Path) -> None:
    """Pre-flight check that target_dir and all non-symlink subdirs are writable."""
    if not os.access(target_dir, os.W_OK | os.X_OK):
        raise PermissionError(f"ODKN output directory is not writable: {target_dir}")
    stack: list[Path] = [target_dir]
    while stack:
        cur = stack.pop()
        with os.scandir(cur) as it:
            for entry in it:
                if entry.is_dir(follow_symlinks=False):
                    sub = Path(entry.path)
                    if not os.access(sub, os.R_OK | os.W_OK | os.X_OK):
                        raise PermissionError(
                            f"Subdirectory inside ODKN target is not writable: {sub}"
                        )
                    stack.append(sub)


def _publish_staged_dir(stage_dir: Path, target_dir: Path) -> None:
    """Atomically publish a validated staging directory into target_dir with rollback."""
    if not target_dir.exists():
        os.replace(stage_dir, target_dir)
        return

    _assert_dir_tree_writable(target_dir)

    backup_parent = target_dir.resolve().parent
    backup_dir = Path(tempfile.mkdtemp(prefix=".obs_oj_odkn_bak_", dir=backup_parent))
    moved_to_backup: list[str] = []
    moved_from_stage: list[str] = []
    swap_succeeded = False

    try:
        for child in list(target_dir.iterdir()):
            os.replace(child, backup_dir / child.name)
            moved_to_backup.append(child.name)

        for child in list(stage_dir.iterdir()):
            os.replace(child, target_dir / child.name)
            moved_from_stage.append(child.name)

        stage_dir.rmdir()
        swap_succeeded = True
    except BaseException:
        for name in reversed(moved_from_stage):
            dst = target_dir / name
            if dst.exists() or dst.is_symlink():
                os.replace(dst, stage_dir / name)
        for name in reversed(moved_to_backup):
            src = backup_dir / name
            if src.exists() or src.is_symlink():
                os.replace(src, target_dir / name)
        raise
    finally:
        if swap_succeeded:
            shutil.rmtree(backup_dir, ignore_errors=False)
        elif backup_dir.exists() and not any(backup_dir.iterdir()):
            backup_dir.rmdir()


def _bundle_stats(odkn_dir: Path) -> tuple[int, int]:
    files = [p for p in odkn_dir.rglob("*") if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in files)
    return len(files), total_bytes


def _validate_non_overlapping_output(
    odkn_dir: Path,
    input_dirs: tuple[Path, ...],
) -> None:
    """Reject odkn_dir equal to, ancestor of, or descendant of any input directory."""
    odkn_res = odkn_dir.resolve()
    for inp in input_dirs:
        inp_res = inp.resolve()
        if odkn_res == inp_res or odkn_res in inp_res.parents or inp_res in odkn_res.parents:
            raise ValueError(
                f"ODKN output directory {odkn_dir} overlaps input directory {inp}; "
                "refusing destructive wipe."
            )


def _validate_processed_inputs(processed_dir: Path) -> None:
    """Verify all 34 required processed CSVs exist and conform to Plane 0 schemas before wipe."""
    required_groups: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("datasets", DATASET_SLUGS),
        ("classifications", CLASSIFICATION_SLUGS),
        ("crosswalks", CROSSWALK_SLUGS),
    )
    for group, slugs in required_groups:
        for slug in slugs:
            csv_path = processed_dir / group / f"{slug}.csv"
            if not csv_path.is_file():
                raise FileNotFoundError(
                    f"Missing processed CSV required for ODKN build: {csv_path}"
                )
            validate_csv_against_schema(csv_path, get_resource_fields(group, slug))


def run_build_odkn(
    processed_dir: Path = Path("data/processed"),
    raw_dir: Path = Path("data/raw"),
    ref_dir: Path = Path("data/reference"),
    odkn_dir: Path = Path("odkn"),
    *,
    log: Callable[[str], None] | None = None,
) -> BuildOdknSummary:
    """Build the complete ODKN v0.4 / OKF v0.3 bundle deterministically offline."""
    emit = log or (lambda _msg: None)

    if not processed_dir.exists():
        raise FileNotFoundError(
            f"Processed data directory not found: {processed_dir}. Run 'obs-oj transform' first."
        )
    if not processed_dir.is_dir():
        raise NotADirectoryError(f"Processed data path is not a directory: {processed_dir}")
    if raw_dir.is_symlink() and not raw_dir.exists():
        raise NotADirectoryError(f"Raw snapshot path is a broken symlink: {raw_dir}")
    if raw_dir.exists() and not raw_dir.is_dir():
        raise NotADirectoryError(f"Raw snapshot path is not a directory: {raw_dir}")
    if ref_dir.is_symlink() and not ref_dir.exists():
        raise NotADirectoryError(f"Reference snapshot path is a broken symlink: {ref_dir}")
    if ref_dir.exists() and not ref_dir.is_dir():
        raise NotADirectoryError(f"Reference snapshot path is not a directory: {ref_dir}")
    if odkn_dir.is_symlink() and not odkn_dir.exists():
        raise NotADirectoryError(f"ODKN output path is a broken symlink: {odkn_dir}")
    if odkn_dir.exists() and not odkn_dir.is_dir():
        raise NotADirectoryError(f"ODKN output path is not a directory: {odkn_dir}")

    _validate_non_overlapping_output(odkn_dir, (processed_dir, raw_dir, ref_dir))
    _validate_processed_inputs(processed_dir)
    extracted_at, extracted_at_dt = load_source_extracted_at(raw_dir, processed_dir)
    if extracted_at_dt.year < 1000:
        raise ValueError(
            f"Source timestamp year must be >= 1000 for ODKN profiler RFC 3339 "
            f"compatibility: {extracted_at!r}"
        )
    emit(f"Building ODKN v0.4 bundle at {odkn_dir} (source timestamp: {extracted_at})...")

    odkn_parent = odkn_dir.resolve().parent
    odkn_parent.mkdir(parents=True, exist_ok=True)
    stage_dir = Path(tempfile.mkdtemp(prefix=".obs_oj_odkn_", dir=odkn_parent))

    try:
        # 1. Plane 0: vendored CSVs, Frictionless Data Packages, Table Schemas & Bitol ODCS
        plane0 = build_plane0(processed_dir=processed_dir, odkn_dir=stage_dir)
        emit(f"  Plane 0: {len(plane0.resources)} CSV resources + contracts emitted.")

        # 2. Layer 1: root bundle files, tabular concepts, semantic concepts, DuckDB computations
        build_root_files(odkn_dir=stage_dir, extracted_at=extracted_at)
        ds_ids, cls_ids, cw_ids = build_tabular_concepts(
            odkn_dir=stage_dir, plane0=plane0, extracted_at=extracted_at
        )
        var_ids, concept_ids, metric_ids, rule_ids = build_semantic_concepts(
            odkn_dir=stage_dir, extracted_at=extracted_at
        )
        comp_ids = build_computations(odkn_dir=stage_dir, extracted_at=extracted_at)
        emit(
            f"  Layer 1: {len(ds_ids)} datasets, {len(cls_ids)} classifications, "
            f"{len(cw_ids)} crosswalks, {len(var_ids)} variables, {len(concept_ids)} concepts, "
            f"{len(metric_ids)} metrics, {len(rule_ids)} rules, {len(comp_ids)} computations."
        )

        # 3. Layer 2 & Layer 3 sidecars
        access_count, policy_count = build_sidecars(odkn_dir=stage_dir, plane0=plane0)
        emit(
            f"  Sidecars: {access_count} access descriptors (0.4), "
            f"{policy_count} policy hints (0.3)."
        )

        # 4. Sync Contract-First schema index BEFORE profiling so git_main_sha is deterministic
        sync_schema_indexes(stage_dir, check=False)
        emit(f"  Schema index synchronized ({odkn_dir / 'variables' / 'index.md'}).")

        # 5. Deterministic drift profiling (.odkn/drift/) without touching any .md
        profile_res = profile_bundle_dir(stage_dir, now=extracted_at_dt, strict=True)
        profiled_val = profile_res.get("profiled", len(plane0.resources))
        drift_count = len(profiled_val) if isinstance(profiled_val, list) else int(profiled_val)
        emit(
            f"  Drift profiles generated: {drift_count} concepts -> {odkn_dir / '.odkn' / 'drift'}."
        )

        # 6. Strict in-process ODKN + crosswalk validation (fail closed on any error or warning)
        findings = validate_bundle_dir(stage_dir, ValidationOptions(check_crosswalk=True))
        if findings:
            details = "\n".join(
                f"  [{f.severity.value}] {f.code} ({f.path}): {f.message}" for f in findings
            )
            raise RuntimeError(
                f"ODKN strict validation failed with {len(findings)} finding(s):\n{details}"
            )

        total_files, total_bytes = _bundle_stats(stage_dir)
        if total_bytes >= MAX_BUNDLE_BYTES:
            raise RuntimeError(
                f"ODKN bundle size {total_bytes} bytes exceeds 50 MiB cap ({MAX_BUNDLE_BYTES})."
            )
        if total_files >= MAX_BUNDLE_FILES:
            raise RuntimeError(
                f"ODKN bundle file count {total_files} exceeds cap ({MAX_BUNDLE_FILES})."
            )

        _publish_staged_dir(stage_dir, odkn_dir)
    finally:
        if stage_dir.exists():
            shutil.rmtree(stage_dir, ignore_errors=True)

    emit(
        f"  Validation passed (0 findings). Bundle stats: {total_files} files, "
        f"{total_bytes / (1024 * 1024):.2f} MiB."
    )

    return BuildOdknSummary(
        odkn_dir=odkn_dir,
        extracted_at=extracted_at,
        datasets_count=len(ds_ids),
        classifications_count=len(cls_ids),
        crosswalks_count=len(cw_ids),
        variables_count=len(var_ids),
        concepts_count=len(concept_ids),
        metrics_count=len(metric_ids),
        rules_count=len(rule_ids),
        computations_count=len(comp_ids),
        access_descriptors_count=access_count,
        policy_hints_count=policy_count,
        drift_profiled_count=drift_count,
        total_files=total_files,
        total_bytes=total_bytes,
    )
