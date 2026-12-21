"""Click CLI entry point (`obs-oj`) for the OBS -> ODKN v0.4 pipeline."""

from __future__ import annotations

import math
from pathlib import Path

import click
import httpx

from obs_oj import __version__
from obs_oj.explorer import serve_explorer
from obs_oj.extract import run_extract
from obs_oj.odkn_builder import run_build_odkn
from obs_oj.transform import run_transform


def _validate_non_negative_finite(
    _ctx: click.Context, _param: click.Parameter, value: float
) -> float:
    if not math.isfinite(value) or value < 0:
        raise click.BadParameter("must be a finite number >= 0.")
    return value


def _validate_positive_finite(
    _ctx: click.Context, _param: click.Parameter, value: float
) -> float:
    if not math.isfinite(value) or value <= 0:
        raise click.BadParameter("must be a finite number > 0.")
    return value


@click.group(name="obs-oj")
@click.version_option(version=__version__, prog_name="obs-oj")
def cli() -> None:
    """Bolivian Judicial Gender Observatory (OBS) -> ODKN v0.4 pipeline."""


@cli.command("extract")
@click.option(
    "--raw-dir",
    type=click.Path(path_type=Path),
    default=Path("data/raw"),
    show_default=True,
    help="Target directory for raw snapshots and manifest.json.",
)
@click.option(
    "--ref-dir",
    type=click.Path(path_type=Path),
    default=Path("data/reference"),
    show_default=True,
    help="Target directory for pinned DataMesh reference CSVs and manifest.json.",
)
@click.option(
    "--skip-existing",
    is_flag=True,
    default=False,
    help="Reuse cached raw & verified reference files if already present on disk.",
)
@click.option(
    "--delay",
    type=float,
    default=0.4,
    show_default=True,
    callback=_validate_non_negative_finite,
    help="Minimum sequential delay (seconds) between live HTTP requests (concurrency=1).",
)
@click.option(
    "--timeout",
    type=float,
    default=30.0,
    show_default=True,
    callback=_validate_positive_finite,
    help="HTTP connect/write/pool timeout in seconds (read timeout >= 45s).",
)
@click.option(
    "--all-media",
    is_flag=True,
    default=False,
    help="Download all 50 wp/v2/media .xlsx/.csv files instead of the 14 canonical workbooks.",
)
@click.option(
    "--fetch-bj-details",
    is_flag=True,
    default=False,
    help="Also fetch get-content-bj details for normas (439) and jurisprudencia (690).",
)
@click.option(
    "--skip-reference",
    is_flag=True,
    default=False,
    help="Skip fetching pinned datos-bo/ine-dpa and obscd reference snapshots.",
)
def extract_cmd(
    raw_dir: Path,
    ref_dir: Path,
    skip_existing: bool,
    delay: float,
    timeout: float,
    all_media: bool,
    fetch_bj_details: bool,
    skip_reference: bool,
) -> None:
    """Extract Tier 1 + Tier 2 raw observatory artifacts sequentially and DataMesh references."""
    try:
        summary = run_extract(
            raw_dir=raw_dir,
            ref_dir=ref_dir,
            skip_existing=skip_existing,
            delay_seconds=delay,
            timeout_seconds=timeout,
            all_media=all_media,
            fetch_bj_details=fetch_bj_details,
            skip_reference=skip_reference,
            log=click.echo,
        )
    except (OSError, httpx.HTTPError, httpx.InvalidURL, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(
        f"Extraction complete: {summary.artifact_count} raw artifacts "
        f"({summary.cached_count} cached) -> {summary.raw_manifest_path}"
    )
    if summary.reference_manifest_path is not None:
        click.echo(f"Reference manifest -> {summary.reference_manifest_path}")


@cli.command("transform")
@click.option(
    "--raw-dir",
    type=click.Path(path_type=Path),
    default=Path("data/raw"),
    show_default=True,
)
@click.option(
    "--ref-dir",
    type=click.Path(path_type=Path),
    default=Path("data/reference"),
    show_default=True,
)
@click.option(
    "--out-dir",
    type=click.Path(path_type=Path),
    default=Path("data/processed"),
    show_default=True,
)
def transform_cmd(raw_dir: Path, ref_dir: Path, out_dir: Path) -> None:
    """Transform raw snapshots into normalized CSV/Parquet, Classifications & Crosswalks."""
    try:
        summary = run_transform(
            raw_dir=raw_dir,
            ref_dir=ref_dir,
            out_dir=out_dir,
            log=click.echo,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(
        f"Transformation complete: {summary.datasets_count} datasets, "
        f"{summary.classifications_count} classifications, "
        f"{summary.crosswalks_count} crosswalks ({summary.parquet_count} Parquet mirrors) -> "
        f"{summary.reconciliation_report_path}"
    )


@cli.command("build-odkn")
@click.option(
    "--processed-dir",
    type=click.Path(path_type=Path),
    default=Path("data/processed"),
    show_default=True,
)
@click.option(
    "--raw-dir",
    type=click.Path(path_type=Path),
    default=Path("data/raw"),
    show_default=True,
)
@click.option(
    "--ref-dir",
    type=click.Path(path_type=Path),
    default=Path("data/reference"),
    show_default=True,
)
@click.option(
    "--odkn-dir",
    type=click.Path(path_type=Path),
    default=Path("odkn"),
    show_default=True,
)
def build_odkn_cmd(
    processed_dir: Path,
    raw_dir: Path,
    ref_dir: Path,
    odkn_dir: Path,
) -> None:
    """Build ODKN v0.4 / OKF v0.3 bundle, run schema-index & profile, verify validation."""
    try:
        summary = run_build_odkn(
            processed_dir=processed_dir,
            raw_dir=raw_dir,
            ref_dir=ref_dir,
            odkn_dir=odkn_dir,
            log=click.echo,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(
        f"ODKN build complete: {summary.datasets_count} datasets, "
        f"{summary.classifications_count} classifications, "
        f"{summary.crosswalks_count} crosswalks, {summary.computations_count} computations "
        f"({summary.total_files} files, {summary.total_bytes / (1024 * 1024):.2f} MiB) -> "
        f"{summary.odkn_dir}"
    )


@cli.command("all")
@click.option("--skip-extract", is_flag=True, default=False)
@click.option(
    "--raw-dir",
    type=click.Path(path_type=Path),
    default=Path("data/raw"),
    show_default=True,
)
@click.option(
    "--ref-dir",
    type=click.Path(path_type=Path),
    default=Path("data/reference"),
    show_default=True,
)
@click.option(
    "--processed-dir",
    type=click.Path(path_type=Path),
    default=Path("data/processed"),
    show_default=True,
)
@click.option(
    "--odkn-dir",
    type=click.Path(path_type=Path),
    default=Path("odkn"),
    show_default=True,
)
@click.pass_context
def all_cmd(
    ctx: click.Context,
    skip_extract: bool,
    raw_dir: Path,
    ref_dir: Path,
    processed_dir: Path,
    odkn_dir: Path,
) -> None:
    """Run full pipeline: extract (unless --skip-extract) -> transform -> build-odkn."""
    try:
        for label, path in (
            ("Raw snapshot path", raw_dir),
            ("Reference snapshot path", ref_dir),
            ("Processed output path", processed_dir),
            ("ODKN output path", odkn_dir),
        ):
            if path.is_symlink() and not path.exists():
                raise click.ClickException(f"{label} is a broken symlink: {path}")
            if path.exists():
                if not path.is_dir():
                    raise click.ClickException(f"{label} is not a directory: {path}")
            else:
                for ancestor in path.parents:
                    if ancestor.is_symlink() and not ancestor.exists():
                        raise click.ClickException(
                            f"{label} has broken symlink ancestor {ancestor}: {path}"
                        )
                    if ancestor.exists():
                        if not ancestor.is_dir():
                            raise click.ClickException(
                                f"{label} has non-directory ancestor {ancestor}: {path}"
                            )
                        break

        def _check_non_overlapping(
            out_path: Path, inputs: tuple[Path, ...], label: str
        ) -> None:
            out_res = out_path.resolve()
            for inp in inputs:
                inp_res = inp.resolve()
                if (
                    out_res == inp_res
                    or out_res in inp_res.parents
                    or inp_res in out_res.parents
                ):
                    raise click.ClickException(
                        f"{label} {out_path} overlaps input directory {inp}; "
                        "refusing destructive write."
                    )

        _check_non_overlapping(processed_dir, (raw_dir, ref_dir), "Processed output directory")
        _check_non_overlapping(
            odkn_dir, (processed_dir, raw_dir, ref_dir), "ODKN output directory"
        )
        if not skip_extract:
            _check_non_overlapping(ref_dir, (raw_dir,), "Reference snapshot directory")
    except (OSError, RuntimeError) as exc:
        raise click.ClickException(str(exc)) from exc

    if not skip_extract:
        ctx.invoke(extract_cmd, raw_dir=raw_dir, ref_dir=ref_dir)
    ctx.invoke(transform_cmd, raw_dir=raw_dir, ref_dir=ref_dir, out_dir=processed_dir)
    ctx.invoke(
        build_odkn_cmd,
        processed_dir=processed_dir,
        raw_dir=raw_dir,
        ref_dir=ref_dir,
        odkn_dir=odkn_dir,
    )


@cli.command("serve-explorer")
@click.option(
    "--dist-dir",
    type=click.Path(path_type=Path),
    default=Path("dashboard/dist"),
    show_default=True,
    help="Built static explorer directory (generated by `npm --prefix dashboard run build`).",
)
@click.option(
    "--host",
    type=str,
    default="127.0.0.1",
    show_default=True,
    help="Bind host interface for the local static HTTP server.",
)
@click.option(
    "--port",
    type=click.IntRange(0, 65535),
    default=4321,
    show_default=True,
    help="TCP port for the local static HTTP server (0 for ephemeral port).",
)
def serve_explorer_cmd(dist_dir: Path, host: str, port: int) -> None:
    """Serve the built static ODKN Explorer (`dashboard/dist/`) locally."""
    try:
        serve_explorer(dist_dir=dist_dir, host=host, port=port, log=click.echo)
    except (OSError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


def main() -> None:
    """Entry point for the obs-oj console script."""
    cli()
