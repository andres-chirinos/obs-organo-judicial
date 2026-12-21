"""Tier 5 Adversarial Hardening E2E Test Suite (Opaque-Box).

Strictly interacts only with public CLI entry points, DuckDB SQL computations,
on-disk Plane 0 / Layer 1 / Layer 2 / Layer 3 bundle artifacts, and README.md.
ZERO private imports from ``obs_oj``. All mutating runs are isolated in ``tmp_path``.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import math
import os
import re
import shutil
import subprocess
import tarfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

import duckdb
import pytest
import yaml

from _helpers import (
    ODKN_DIR,
    PROCESSED_DIR,
    PROJECT_ROOT,
    RAW_DIR,
    REF_DIR,
    extract_fenced_sql,
    is_formula_cell,
    load_all_concepts,
    load_json,
    parse_frontmatter,
    read_csv_strict,
    run_cli,
)

_INT_RE = re.compile(r"^-?[0-9]+$")
_NUMBER_RE = re.compile(r"^-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$")
_ISO_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")


def _combined_output(proc: subprocess.CompletedProcess[str]) -> str:
    return f"{proc.stdout}\n{proc.stderr}"


def _assert_clean_cli_error(proc: subprocess.CompletedProcess[str]) -> str:
    combined = _combined_output(proc)
    assert proc.returncode != 0, f"Expected non-zero exit, got 0.\nOUTPUT:\n{combined}"
    assert "Error:" in combined, f"Expected clean 'Error:' message.\nOUTPUT:\n{combined}"
    assert "Traceback (most recent call last)" not in combined, (
        f"Raw Python traceback leaked!\nOUTPUT:\n{combined}"
    )
    return combined


def _copy_raw_snapshot(dst: Path) -> Path:
    shutil.copytree(RAW_DIR, dst)
    return dst


def _copy_ref_snapshot(dst: Path) -> Path:
    shutil.copytree(REF_DIR, dst)
    return dst


def _copy_processed_snapshot(dst: Path) -> Path:
    shutil.copytree(PROCESSED_DIR, dst)
    return dst


def _rewrite_sql_paths(sql: str, ws_root: Path) -> str:
    odkn_prefix = (ws_root / "odkn").as_posix() + "/"
    ref_prefix = (ws_root / "data" / "reference").as_posix() + "/"
    return sql.replace("'odkn/", f"'{odkn_prefix}").replace(
        "'data/reference/", f"'{ref_prefix}"
    )


# ---------------------------------------------------------------------------
# A-01: Manifest path traversal rejection
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize(
    "evil_path",
    [
        "/etc/passwd",
        "../../../../../etc/passwd",
    ],
)
def test_t5_transform_rejects_manifest_path_traversal_zero_partial_output(
    tmp_path: Path, evil_path: str
) -> None:
    """obs-oj transform rejects absolute or '..' escaping paths in raw manifest.json."""
    raw_copy = _copy_raw_snapshot(tmp_path / "raw_trav")
    manifest_path = raw_copy / "manifest.json"
    manifest = load_json(manifest_path)
    manifest["artifacts"].append(
        {
            "id": "evil_traversal_probe",
            "tier": "tier1_media",
            "url": "https://obs.organojudicial.gob.bo/evil",
            "method": "GET",
            "path": evil_path,
            "sha256": "0" * 64,
            "byte_size": 1,
            "http_status": 200,
        }
    )
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    out_dir = tmp_path / "out_should_not_exist"
    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    _assert_clean_cli_error(proc)
    assert not out_dir.exists(), f"Partial output directory leaked on traversal: {out_dir}"


# ---------------------------------------------------------------------------
# A-02: Intra-raw_dir remote ID traversal in transform
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_rejects_intra_raw_remote_id_traversal(tmp_path: Path) -> None:
    """Malicious id_sentencia containing '..' fails obs-oj transform with zero partial output."""
    raw_copy = _copy_raw_snapshot(tmp_path / "raw_sent_trav")
    sent_path = raw_copy / "tier2_sentencias" / "contents_sentencias.json"
    payload = load_json(sent_path)
    payload["data"][0]["id_sentencia"] = "/../../manifest"
    sent_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    out_dir = tmp_path / "out_sent_trav"
    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    _assert_clean_cli_error(proc)
    assert not out_dir.exists(), "Partial output leaked after remote ID traversal rejection"


# ---------------------------------------------------------------------------
# A-04: Formula injection sanitization & spam token fail-closed rejection
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_sanitizes_formula_injection_and_blocks_spam(tmp_path: Path) -> None:
    """Formula payload '=1+1' in st/v1 never leaks; spam payload 'viperwin' fails closed."""
    # 1. Formula injection in st/v1 numero_hijos -> sanitized with zero formula cells emitted
    raw_formula = _copy_raw_snapshot(tmp_path / "raw_formula")
    st_path = raw_formula / "tier1_st_v1" / "obtener_dataset.json"
    st_payload = load_json(st_path)
    st_payload["collection"][0]["numero_hijos"] = "=1+1"
    st_path.write_text(json.dumps(st_payload, indent=2) + "\n", encoding="utf-8")

    out_formula = tmp_path / "out_formula"
    proc_formula = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_formula),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_formula),
        ]
    )
    assert proc_formula.returncode == 0, _combined_output(proc_formula)
    for csv_file in sorted(out_formula.rglob("*.csv")):
        with csv_file.open("r", encoding="utf-8", newline="") as fh:
            for row_num, row in enumerate(csv.reader(fh), start=1):
                for cell in row:
                    assert not is_formula_cell(cell), (
                        f"Formula cell {cell!r} leaked in {csv_file}:{row_num}"
                    )

    # 2. Spam token injection -> fail closed cleanly with zero partial output
    raw_spam = _copy_raw_snapshot(tmp_path / "raw_spam")
    st_spam_path = raw_spam / "tier1_st_v1" / "obtener_dataset.json"
    st_spam = load_json(st_spam_path)
    st_spam["collection"][0]["numero_hijos"] = "promo viperwin bonus"
    st_spam_path.write_text(json.dumps(st_spam, indent=2) + "\n", encoding="utf-8")

    out_spam = tmp_path / "out_spam"
    proc_spam = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_spam),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_spam),
        ]
    )
    _assert_clean_cli_error(proc_spam)
    assert not out_spam.exists(), "Partial output leaked after spam token rejection"


# ---------------------------------------------------------------------------
# A-05: Corrupt reference/raw inputs -> clean Error:, zero traceback, zero leaks
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_corrupt_ref_and_raw_inputs_fail_cleanly_zero_partial_leaks(
    tmp_path: Path,
) -> None:
    """Corrupt ref CSVs, corrupt xlsx, bad XML, missing keys, tampered counts leak 0 files."""
    # 1. Corrupt reference CSV: missing codigo_ine header
    ref_bad_hdr = _copy_ref_snapshot(tmp_path / "ref_bad_hdr")
    (ref_bad_hdr / "ine_dpa" / "departamentos.csv").write_text(
        "wrong_col,departamento\n01,Chuquisaca\n", encoding="utf-8"
    )
    out1 = tmp_path / "out_ref_hdr"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(RAW_DIR),
                "--ref-dir",
                str(ref_bad_hdr),
                "--out-dir",
                str(out1),
            ]
        )
    )
    assert not out1.exists()

    # 2. Truncated reference CSV row (missing target_code cell)
    ref_trunc = _copy_ref_snapshot(tmp_path / "ref_trunc")
    (ref_trunc / "ine_dpa" / "nombres_a_ine.csv").write_text(
        "source_code,target_code\nONLY_ONE_COLUMN\n", encoding="utf-8"
    )
    out2 = tmp_path / "out_ref_trunc"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(RAW_DIR),
                "--ref-dir",
                str(ref_trunc),
                "--out-dir",
                str(out2),
            ]
        )
    )
    assert not out2.exists()

    # 3..7: Raw snapshot corruptions (copy once, mutate & restore each case)
    raw_mut = _copy_raw_snapshot(tmp_path / "raw_mut")
    mutations: list[tuple[str, Path, bytes]] = [
        (
            "corrupt_xlsx",
            raw_mut / "tier1_media" / "files" / "3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx",
            b"PK\x03\x04corruptzip",
        ),
        (
            "malformed_xml",
            raw_mut / "tier2_dlp" / "sitemap_dlp_document.xml",
            b"<urlset><broken",
        ),
        (
            "missing_key_json",
            raw_mut / "tier1_wdtable" / "wdtable_13.json",
            b"{}\n",
        ),
    ]

    # Build tampered wdtable_13 (parity mismatch vs chart 1) and missing-year wdtable_25
    wdt13_orig = load_json(raw_mut / "tier1_wdtable" / "wdtable_13.json")
    wdt13_tampered = json.loads(json.dumps(wdt13_orig))
    wdt13_tampered["data"][0][2] = "9999"
    mutations.append(
        (
            "tampered_wdtable_13",
            raw_mut / "tier1_wdtable" / "wdtable_13.json",
            (json.dumps(wdt13_tampered) + "\n").encode("utf-8"),
        )
    )

    wdt25_orig = load_json(raw_mut / "tier1_wdtable" / "wdtable_25.json")
    wdt25_no_year = json.loads(json.dumps(wdt25_orig))
    wdt25_no_year["headers"][16] = "SIN_ANIO_EN_ENCABEZADO"
    mutations.append(
        (
            "missing_year_wdtable_25",
            raw_mut / "tier1_wdtable" / "wdtable_25.json",
            (json.dumps(wdt25_no_year) + "\n").encode("utf-8"),
        )
    )

    for label, target_path, bad_bytes in mutations:
        orig_bytes = target_path.read_bytes()
        out_case = tmp_path / f"out_{label}"
        try:
            target_path.write_bytes(bad_bytes)
            proc = run_cli(
                [
                    "obs-oj",
                    "transform",
                    "--raw-dir",
                    str(raw_mut),
                    "--ref-dir",
                    str(REF_DIR),
                    "--out-dir",
                    str(out_case),
                ]
            )
            _assert_clean_cli_error(proc)
            assert not out_case.exists(), f"Partial files leaked on {label}!"
        finally:
            target_path.write_bytes(orig_bytes)


# ---------------------------------------------------------------------------
# B-01: Overlapping output directories rejected without wiping inputs
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_overlapping_output_dirs_rejected_without_wiping_inputs(tmp_path: Path) -> None:
    """Overlapping --odkn-dir or --out-dir fails cleanly with 100% survival of input files."""
    data_root = tmp_path / "data"
    raw_dir = _copy_raw_snapshot(data_root / "raw")
    proc_dir = _copy_processed_snapshot(data_root / "processed")
    raw_sentinel = raw_dir / "immutable_sentinel.txt"
    proc_sentinel = proc_dir / "processed_sentinel.txt"
    raw_sentinel.write_text("KEEP_RAW\n", encoding="utf-8")
    proc_sentinel.write_text("KEEP_PROC\n", encoding="utf-8")

    # 1. build-odkn --odkn-dir == --processed-dir
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "build-odkn",
                "--processed-dir",
                str(proc_dir),
                "--raw-dir",
                str(raw_dir),
                "--ref-dir",
                str(REF_DIR),
                "--odkn-dir",
                str(proc_dir),
            ]
        )
    )
    assert proc_sentinel.read_text(encoding="utf-8") == "KEEP_PROC\n"
    assert (proc_dir / "datasets" / "personal_tcp.csv").is_file()

    # 2. build-odkn --odkn-dir == ancestor data/ directory containing both raw/ and processed/
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "build-odkn",
                "--processed-dir",
                str(proc_dir),
                "--raw-dir",
                str(raw_dir),
                "--ref-dir",
                str(REF_DIR),
                "--odkn-dir",
                str(data_root),
            ]
        )
    )
    assert raw_sentinel.read_text(encoding="utf-8") == "KEEP_RAW\n"
    assert proc_sentinel.read_text(encoding="utf-8") == "KEEP_PROC\n"
    assert (raw_dir / "manifest.json").is_file()
    assert (proc_dir / "datasets" / "personal_tcp.csv").is_file()

    # 3. transform --out-dir == --raw-dir
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(raw_dir),
                "--ref-dir",
                str(REF_DIR),
                "--out-dir",
                str(raw_dir),
            ]
        )
    )
    assert raw_sentinel.read_text(encoding="utf-8") == "KEEP_RAW\n"
    assert (raw_dir / "manifest.json").is_file()


# ---------------------------------------------------------------------------
# B-02: Corrupt/empty/ragged/schema-invalid CSVs rejected BEFORE wiping odkn_dir
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_build_odkn_rejects_invalid_csvs_preserving_existing_odkn(tmp_path: Path) -> None:
    """Corrupt, empty, ragged, or schema-violating CSVs fail cleanly and keep odkn sentinel."""
    proc_copy = _copy_processed_snapshot(tmp_path / "proc")
    odkn_out = tmp_path / "odkn_existing"
    odkn_out.mkdir()
    sentinel = odkn_out / "sentinel.txt"
    sentinel.write_text("DO_NOT_WIPE\n", encoding="utf-8")

    tcp_path = proc_copy / "datasets" / "personal_tcp.csv"
    ley348_path = proc_copy / "datasets" / "delitos_ley348.csv"
    dir_path = proc_copy / "datasets" / "directorio_atencion.csv"

    tcp_lines = tcp_path.read_text(encoding="utf-8").splitlines()
    ley_lines = ley348_path.read_text(encoding="utf-8").splitlines()
    dir_lines = dir_path.read_text(encoding="utf-8").splitlines()

    # Prepare 8 distinct CSV violations
    bad_enum_row = ley_lines[1].replace(",departamento,", ",INVALID_NIVEL,", 1)
    if bad_enum_row == ley_lines[1]:
        bad_enum_row = ley_lines[1].replace(",nacional,", ",INVALID_NIVEL,", 1)

    # Duplicate unique oficina_id in directorio_atencion.csv
    dup_dir_content = "\n".join([dir_lines[0], dir_lines[1], dir_lines[1]]) + "\n"

    mutations: list[tuple[str, Path, bytes]] = [
        ("non_utf8", tcp_path, b"\xff\xfe\x00not_utf8"),
        ("wrong_header", tcp_path, b"wrong,header\n1,2\n"),
        ("zero_rows", tcp_path, (tcp_lines[0] + "\n").encode("utf-8")),
        ("ragged_row", tcp_path, (tcp_lines[0] + "\n2022,only,three\n").encode("utf-8")),
        (
            "non_integer_cantidad",
            tcp_path,
            (
                tcp_lines[0]
                + "\n2022,Cargo,TCP_01,Mujeres,SEXO:F,NOT_AN_INT,wdtable_31\n"
            ).encode("utf-8"),
        ),
        (
            "missing_required_cell",
            tcp_path,
            (tcp_lines[0] + "\n,Cargo,TCP_01,Mujeres,SEXO:F,10,wdtable_31\n").encode("utf-8"),
        ),
        (
            "invalid_enum",
            ley348_path,
            ("\n".join([ley_lines[0], bad_enum_row]) + "\n").encode("utf-8"),
        ),
        ("duplicate_unique", dir_path, dup_dir_content.encode("utf-8")),
    ]

    for label, target_path, bad_bytes in mutations:
        orig_bytes = target_path.read_bytes()
        try:
            target_path.write_bytes(bad_bytes)
            proc = run_cli(
                [
                    "obs-oj",
                    "build-odkn",
                    "--processed-dir",
                    str(proc_copy),
                    "--raw-dir",
                    str(RAW_DIR),
                    "--ref-dir",
                    str(REF_DIR),
                    "--odkn-dir",
                    str(odkn_out),
                ]
            )
            _assert_clean_cli_error(proc)
            assert sentinel.exists(), f"Sentinel wiped on {label}!"
            assert sentinel.read_text(encoding="utf-8") == "DO_NOT_WIPE\n"
        finally:
            target_path.write_bytes(orig_bytes)


# ---------------------------------------------------------------------------
# B-03: DuckDB computations anti-silent-drop, dept-only years, 0-row & 0-denom
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_duckdb_computations_preserve_unmapped_1_0_dept_years_and_zero_denoms(
    tmp_path: Path,
) -> None:
    """Computation #4 preserves unmapped 1:0 rows; #1 preserves dept-only years; 0-denom safe."""
    ws = tmp_path / "ws"
    shutil.copytree(ODKN_DIR, ws / "odkn")
    shutil.copytree(REF_DIR, ws / "data" / "reference")

    # (a) Inject unmapped 1:0 territory rows into feminicidios_series (+99) & delitos_ley348 (+777)
    fem_csv = ws / "odkn" / "datasets" / "data" / "feminicidios_series.csv"
    ley_csv = ws / "odkn" / "datasets" / "data" / "delitos_ley348.csv"
    with fem_csv.open("a", encoding="utf-8", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerow(
            [
                "2026",
                "departamento",
                "TERRITORIO_DESCONOCIDO_T5",
                "TERRITORIO_DESCONOCIDO_T5",
                "",
                "",
                "99",
                "test_t5",
                "",
            ]
        )
        # (b) Also inject a 2027 fem_dash_dept-only row (+5)
        csv.writer(fh, lineterminator="\n").writerow(
            ["2027", "departamento", "La Paz", "La Paz", "02", "", "5", "test_t5", ""]
        )
    with ley_csv.open("a", encoding="utf-8", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerow(
            [
                "2026",
                "departamento",
                "TERRITORIO_DESCONOCIDO_T5",
                "",
                "Violencia Familiar",
                "LEY348_VIOLENCIA_FAMILIAR",
                "ley348_2026",
                "777",
                "false",
                "test_t5",
            ]
        )

    con = duckdb.connect()
    try:
        # Execute Computation #4
        sql4 = _rewrite_sql_paths(
            extract_fenced_sql(
                ws / "odkn" / "computations" / "densidad_servicios_atencion_vs_denuncias.md",
                ws / "odkn",
            ),
            ws,
        )
        cur4 = con.execute(sql4)
        cols4 = [d[0] for d in cur4.description]
        rows4 = [dict(zip(cols4, r, strict=True)) for r in cur4.fetchall()]
        assert sum(int(r["feminicidios"]) for r in rows4) == 1429 + 99 + 5
        assert sum(int(r["delitos_ley348"]) for r in rows4) == 552222 + 777
        unmapped_rows = [r for r in rows4 if r["codigo_ine"] == "1:0_SIN_MAPEO"]
        assert len(unmapped_rows) == 1, f"Expected 1:0_SIN_MAPEO row, got {rows4}"
        assert unmapped_rows[0]["feminicidios"] == 99
        assert unmapped_rows[0]["delitos_ley348"] == 777
        assert "oficina_id=109" not in str(unmapped_rows[0]["departamento"])
        assert unmapped_rows[0]["departamento"] == "Sin mapeo INE-DPA (1:0)"

        # Execute Computation #1: verify 2027 fem_dash_dept-only year is preserved
        sql1 = _rewrite_sql_paths(
            extract_fenced_sql(
                ws / "odkn" / "computations" / "reconciliar_feminicidios_ley348.md",
                ws / "odkn",
            ),
            ws,
        )
        cur1 = con.execute(sql1)
        cols1 = [d[0] for d in cur1.description]
        rows1 = [dict(zip(cols1, r, strict=True)) for r in cur1.fetchall()]
        row_2027 = [r for r in rows1 if r["anio"] == 2027]
        assert len(row_2027) == 1, f"Year 2027 dropped from Computation #1: {rows1}"
        assert row_2027[0]["fem_dash_dept"] == 5

        # (c) Zero-denominator safety: set poblacion_2024=0 and empty directorio_atencion
        dept_ref = ws / "data" / "reference" / "ine_dpa" / "departamentos.csv"
        d_cols, d_rows = read_csv_strict(dept_ref)
        with dept_ref.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=d_cols, lineterminator="\n")
            w.writeheader()
            for r in d_rows:
                r["poblacion_2024"] = "0"
                w.writerow(r)
        dir_csv = ws / "odkn" / "datasets" / "data" / "directorio_atencion.csv"
        dir_header = dir_csv.read_text(encoding="utf-8").splitlines()[0]
        dir_csv.write_text(dir_header + "\n", encoding="utf-8")

        cur4_zero = con.execute(sql4)
        cols4_z = [d[0] for d in cur4_zero.description]
        rows4_z = [dict(zip(cols4_z, r, strict=True)) for r in cur4_zero.fetchall()]
        assert len(rows4_z) >= 9
        for r in rows4_z:
            assert r["oficinas_por_100k_hab"] is None
            assert r["habitantes_por_oficina"] is None
            assert r["denuncias_ley348_por_oficina"] is None
            assert r["feminicidios_por_100k_hab"] is None

        # (d) Header-only 0-row CSVs across all 4 computations return cleanly with 0 errors
        ws_empty = tmp_path / "ws_empty"
        shutil.copytree(ODKN_DIR, ws_empty / "odkn")
        shutil.copytree(REF_DIR, ws_empty / "data" / "reference")
        for csv_path in (ws_empty / "odkn").rglob("*.csv"):
            hdr = csv_path.read_text(encoding="utf-8").splitlines()[0]
            csv_path.write_text(hdr + "\n", encoding="utf-8")
        for csv_path in (ws_empty / "data" / "reference").rglob("*.csv"):
            hdr = csv_path.read_text(encoding="utf-8").splitlines()[0]
            csv_path.write_text(hdr + "\n", encoding="utf-8")
        for comp_md in sorted((ws_empty / "odkn" / "computations").glob("*.md")):
            if comp_md.name == "index.md":
                continue
            sql_empty = _rewrite_sql_paths(
                extract_fenced_sql(comp_md, ws_empty / "odkn"), ws_empty
            )
            assert con.execute(sql_empty).fetchall() == []
    finally:
        con.close()


# ---------------------------------------------------------------------------
# B-04: Non-object JSON rejection & naive ISO timestamp TZ determinism
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_build_odkn_non_object_json_and_naive_timestamp_tz_determinism(
    tmp_path: Path,
) -> None:
    """Non-object JSON fails cleanly without wiping odkn; naive timestamps are TZ-invariant."""
    sentinel_odkn = tmp_path / "odkn_sentinel"
    sentinel_odkn.mkdir()
    sentinel = sentinel_odkn / "keep.txt"
    sentinel.write_text("KEEP\n", encoding="utf-8")

    # 1. raw_dir/manifest.json == []
    bad_raw = tmp_path / "bad_raw"
    bad_raw.mkdir()
    (bad_raw / "manifest.json").write_text("[]\n", encoding="utf-8")
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "build-odkn",
                "--processed-dir",
                str(PROCESSED_DIR),
                "--raw-dir",
                str(bad_raw),
                "--ref-dir",
                str(REF_DIR),
                "--odkn-dir",
                str(sentinel_odkn),
            ]
        )
    )
    assert sentinel.read_text(encoding="utf-8") == "KEEP\n"

    # 2. Missing raw_dir + processed_dir/reconciliation_report.json == []
    proc_bad_recon = _copy_processed_snapshot(tmp_path / "proc_bad_recon")
    (proc_bad_recon / "reconciliation_report.json").write_text("[]\n", encoding="utf-8")
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "build-odkn",
                "--processed-dir",
                str(proc_bad_recon),
                "--raw-dir",
                str(tmp_path / "no_raw_dir"),
                "--ref-dir",
                str(REF_DIR),
                "--odkn-dir",
                str(sentinel_odkn),
            ]
        )
    )
    assert sentinel.read_text(encoding="utf-8") == "KEEP\n"

    # 3. Naive ISO timestamp built under TZ=UTC vs TZ=America/La_Paz -> identical UTC timestamp
    naive_raw = tmp_path / "naive_raw"
    naive_raw.mkdir()
    (naive_raw / "manifest.json").write_text(
        '{"extracted_at": "2026-01-01T12:00:00"}\n', encoding="utf-8"
    )
    odkn_utc = tmp_path / "odkn_utc"
    odkn_bo = tmp_path / "odkn_bo"
    for tz_name, target in (("UTC", odkn_utc), ("America/La_Paz", odkn_bo)):
        env = dict(os.environ, TZ=tz_name)
        proc = subprocess.run(
            [
                "uv",
                "run",
                "obs-oj",
                "build-odkn",
                "--processed-dir",
                str(PROCESSED_DIR),
                "--raw-dir",
                str(naive_raw),
                "--ref-dir",
                str(REF_DIR),
                "--odkn-dir",
                str(target),
            ],
            cwd=str(PROJECT_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        assert proc.returncode == 0, f"TZ={tz_name} build failed:\n{_combined_output(proc)}"
        fm, _, _ = parse_frontmatter(target / "index.md")
        assert fm is not None
        assert fm["generated"]["at"] == "2026-01-01T12:00:00Z"


# ---------------------------------------------------------------------------
# B-05: Automated README.md & odkn/variables/cantidad.md numeric parity
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_readme_and_variable_prose_exact_numeric_parity() -> None:
    """README.md counts & cardinalities and cantidad.md dataset count match live CSVs 100%."""
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")

    # 1. All 15 datasets in Markdown table
    ds_matches = re.findall(
        r"^\|\s*Tier [12]\s*\|\s*`([a-z0-9_]+)`\s*\|[^|]+\|\s*([\d,]+)\s*\|",
        readme,
        flags=re.MULTILINE,
    )
    assert len(ds_matches) == 15, f"Expected 15 datasets in README table, found {len(ds_matches)}"
    for slug, count_str in ds_matches:
        expected = int(count_str.replace(",", ""))
        _, rows = read_csv_strict(ODKN_DIR / "datasets" / "data" / f"{slug}.csv")
        assert len(rows) == expected, (
            f"README mismatch for dataset {slug}: {expected} vs {len(rows)}"
        )

    # 2. All 11 classifications in numbered list
    cls_matches = re.findall(
        r"^\d+\.\s*`([a-z0-9_]+)`\s*\((\d+)\s+códigos",
        readme,
        flags=re.MULTILINE,
    )
    assert len(cls_matches) == 11, (
        f"Expected 11 classifications in README, found {len(cls_matches)}"
    )
    for slug, count_str in cls_matches:
        expected = int(count_str)
        _, rows = read_csv_strict(ODKN_DIR / "classifications" / "data" / f"{slug}.csv")
        assert len(rows) == expected, f"README mismatch for classification {slug}"

    # 3. All 8 crosswalks + exact cardinality breakdowns
    cw_lines = re.findall(
        r"^\d+\.\s*`(obs_[a-z0-9_]+)`\s*\((\d+)\s+filas:\s*([^\n)]+)\)",
        readme,
        flags=re.MULTILINE,
    )
    assert len(cw_lines) == 8, f"Expected 8 crosswalks in README, found {len(cw_lines)}"
    for slug, total_str, detail in cw_lines:
        _, rows = read_csv_strict(ODKN_DIR / "crosswalks" / "data" / f"{slug}.csv")
        assert len(rows) == int(total_str), f"README total mismatch for crosswalk {slug}"
        actual_cards = Counter(r["cardinality"] for r in rows)
        stated_cards = {
            card: int(cnt) for cnt, card in re.findall(r"`(\d+)\s+(1:1|N:1|1:0)`", detail)
        }
        assert stated_cards == dict(actual_cards), (
            f"README cardinality mismatch for {slug}: stated={stated_cards}, actual={actual_cards}"
        )

    # 4. odkn/variables/cantidad.md count parity against live dataset CSVs having column 'cantidad'
    datasets_with_cantidad = 0
    for csv_path in sorted((ODKN_DIR / "datasets" / "data").glob("*.csv")):
        cols, _ = read_csv_strict(csv_path)
        if "cantidad" in cols:
            datasets_with_cantidad += 1
    cantidad_md = (ODKN_DIR / "variables" / "cantidad.md").read_text(encoding="utf-8")
    m = re.search(r"presente en los (\d+) conjuntos de datos", cantidad_md)
    assert m is not None, "Could not find dataset count prose in odkn/variables/cantidad.md"
    assert int(m.group(1)) == datasets_with_cantidad == 9


# ---------------------------------------------------------------------------
# B-06: Plane 0 all 34 CSVs cell-by-cell conformance against *.schema.json
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_plane0_all_34_csvs_conform_cell_by_cell_to_table_schema() -> None:
    """Every single row and cell of all 34 vendored CSVs conforms to its Frictionless schema."""
    checked = 0
    for group in ("datasets", "classifications", "crosswalks"):
        group_dir = ODKN_DIR / group
        dp = yaml.safe_load((group_dir / "datapackage.yaml").read_text(encoding="utf-8"))
        for res in dp["resources"]:
            checked += 1
            csv_path = group_dir / res["path"]
            schema = load_json(group_dir / res["schema"])
            fields: list[dict[str, Any]] = schema["fields"]
            expected_headers = [f["name"] for f in fields]

            raw = csv_path.read_bytes()
            assert b"\x00" not in raw, f"NUL byte in {csv_path}"
            text = raw.decode("utf-8")
            reader = csv.reader(io.StringIO(text, newline=""))
            header = next(reader, None)
            assert header == expected_headers, f"Header mismatch in {csv_path}"

            unique_sets: dict[int, set[str]] = {
                i: set()
                for i, f in enumerate(fields)
                if f.get("constraints", {}).get("unique")
            }
            row_count = 0
            for line_no, row in enumerate(reader, start=2):
                row_count += 1
                assert len(row) == len(fields), f"Ragged row in {csv_path}:{line_no}"
                for idx, (cell, fdef) in enumerate(zip(row, fields, strict=True)):
                    constraints = fdef.get("constraints", {})
                    if cell == "":
                        assert not constraints.get("required"), (
                            f"Missing required {fdef['name']} at {csv_path}:{line_no}"
                        )
                        continue
                    if "enum" in constraints:
                        assert cell in constraints["enum"], (
                            f"Invalid enum {cell!r} for {fdef['name']} at {csv_path}:{line_no}"
                        )
                    if idx in unique_sets:
                        assert cell not in unique_sets[idx], (
                            f"Duplicate unique {cell!r} for {fdef['name']} at {csv_path}:{line_no}"
                        )
                        unique_sets[idx].add(cell)
                    ftype = fdef["type"]
                    if ftype == "integer":
                        assert _INT_RE.fullmatch(cell), (
                            f"Invalid integer {cell!r} at {csv_path}:{line_no}"
                        )
                    elif ftype == "number":
                        assert _NUMBER_RE.fullmatch(cell) and math.isfinite(float(cell)), (
                            f"Invalid number {cell!r} at {csv_path}:{line_no}"
                        )
                    elif ftype == "boolean":
                        assert cell in ("true", "false"), (
                            f"Invalid boolean {cell!r} at {csv_path}:{line_no}"
                        )
                    elif ftype == "date":
                        assert _ISO_DATE_RE.fullmatch(cell), (
                            f"Non-canonical ISO date {cell!r} at {csv_path}:{line_no}"
                        )
                        dt.date.fromisoformat(cell)
            assert row_count >= 1, f"Empty CSV {csv_path}"
    assert checked == 34


# ---------------------------------------------------------------------------
# B-06: Packed tarball tamper detection (ODKN-E005)
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_packed_tarball_tamper_rejected_with_odkn_e005(tmp_path: Path) -> None:
    """Tampering a CSV inside a packed odkn .tar.gz causes odkn validate to emit ODKN-E005."""
    tar_path = tmp_path / "bundle.tar.gz"
    pack_proc = run_cli(["odkn", "pack", str(ODKN_DIR), "-o", str(tar_path)])
    assert pack_proc.returncode == 0, _combined_output(pack_proc)

    unpacked = tmp_path / "unpacked"
    unpacked.mkdir()
    with tarfile.open(tar_path, "r:gz") as tf:
        tf.extractall(unpacked, filter="data")

    # Locate bundle root inside extracted tarball
    roots = [p.parent for p in unpacked.rglob("index.md") if (p.parent / "datasets").is_dir()]
    assert len(roots) == 1, f"Unexpected unpacked structure: {roots}"
    bundle_root = roots[0]

    # Tamper one byte in a vendored CSV so its SHA-256 diverges from datapackage.yaml / sidecar
    target_csv = bundle_root / "datasets" / "data" / "personal_tcp.csv"
    orig = target_csv.read_text(encoding="utf-8")
    target_csv.write_text(orig.replace("Mujeres", "MUJERES", 1), encoding="utf-8")

    # Re-pack tampered directory preserving flat root layout and validate BOTH dir & tarball
    tampered_tar = tmp_path / "tampered.tar.gz"
    with tarfile.open(tampered_tar, "w:gz") as tf:
        for member in sorted(bundle_root.rglob("*")):
            if member.is_file():
                tf.add(member, arcname=member.relative_to(bundle_root).as_posix())

    for target in (bundle_root, tampered_tar):
        val_proc = run_cli(["odkn", "validate", "--strict", "--json", str(target)])
        assert val_proc.returncode != 0, f"Expected tamper rejection on {target}"
        findings = json.loads(val_proc.stdout)
        codes = {f.get("code") for f in findings}
        assert "ODKN-E005" in codes, f"Expected ODKN-E005 in {findings}"


# ---------------------------------------------------------------------------
# B-06: odkn profile drift detection on mutated CSV
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_odkn_profile_detects_mutated_csv_drift(tmp_path: Path) -> None:
    """Mutating a vendored CSV causes odkn profile to record drifted_count >= 1."""
    odkn_copy = tmp_path / "odkn_drift"
    shutil.copytree(ODKN_DIR, odkn_copy)

    tcp_csv = odkn_copy / "datasets" / "data" / "personal_tcp.csv"
    with tcp_csv.open("a", encoding="utf-8", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerow(
            [
                "2022",
                "Magistrado",
                "TCP_MAGISTRADO",
                "Mujeres",
                "SEXO:F",
                "99",
                "test_drift",
            ]
        )

    prof_proc = run_cli(["odkn", "profile", str(odkn_copy)])
    assert prof_proc.returncode == 0, _combined_output(prof_proc)
    run_meta = load_json(odkn_copy / ".odkn" / "drift" / "_run.json")
    assert run_meta["drifted_count"] >= 1, f"Expected drifted_count >= 1, got {run_meta}"


# ---------------------------------------------------------------------------
# B-06: odkn mcp serve rejects malformed JSON, unknown tool, and traversal
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_mcp_serve_rejects_malformed_json_unknown_tools_and_path_traversal() -> None:
    """odkn mcp serve survives malformed JSON and rejects unknown tools (-32601) & traversal."""
    messages = [
        "{not valid json",
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "tier5", "version": "1.0"},
                },
            }
        ),
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "nonexistent_tool_t5", "arguments": {}},
            }
        ),
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "get_concept", "arguments": {"concept_id": "../index"}},
            }
        ),
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "get_concept", "arguments": {"concept_id": "/etc/passwd"}},
            }
        ),
        json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "get_concept",
                    "arguments": {"concept_id": "datasets/../../README"},
                },
            }
        ),
    ]
    proc = subprocess.run(
        [
            "uv",
            "run",
            "odkn",
            "mcp",
            "serve",
            "--bundle",
            str(ODKN_DIR),
            "--min-trust",
            "discovery",
            "--no-default-trust-config",
        ],
        cwd=str(PROJECT_ROOT),
        input="\n".join(messages) + "\n",
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert proc.returncode == 0, _combined_output(proc)
    assert "Traceback (most recent call last)" not in proc.stderr
    assert "malformed JSON" in proc.stderr

    by_id = {
        obj["id"]: obj for obj in (json.loads(ln) for ln in proc.stdout.splitlines() if ln.strip())
    }
    assert "result" in by_id[1]
    assert by_id[2]["error"]["code"] == -32601
    for req_id in (3, 4, 5):
        assert by_id[req_id]["error"]["code"] == -32000
        assert "not found" in by_id[req_id]["error"]["message"].lower()


# ---------------------------------------------------------------------------
# B-07: Layer 1 SKOS S23 same-type skos:related & broader/narrower reciprocity
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_layer1_same_type_skos_related_and_broader_narrower_reciprocity() -> None:
    """All Concept<->Concept & Dataset<->Dataset skos:related and broader<->narrower match 100%."""
    concepts = load_all_concepts(ODKN_DIR)
    assert len(concepts) >= 75

    by_path: dict[str, dict[str, Any]] = {
        (f"/{rel}" if rel.endswith(".md") else f"/{rel}.md"): info
        for rel, info in concepts.items()
    }

    def _rel_targets(info: dict[str, Any], predicate: str) -> set[str]:
        fm = info["frontmatter"]
        rels = fm.get("x-odkn", {}).get("relations", [])
        return {
            r["path"]
            for r in rels
            if isinstance(r, dict) and r.get("predicate") == predicate and "path" in r
        }

    asymmetric_related: list[tuple[str, str, str]] = []
    asymmetric_hierarchy: list[tuple[str, str, str]] = []

    for src_path, src_info in sorted(by_path.items()):
        src_type = src_info["frontmatter"].get("type")
        if src_type in ("Concept", "Dataset"):
            for tgt_path in sorted(_rel_targets(src_info, "skos:related")):
                tgt_info = by_path.get(tgt_path)
                if tgt_info and tgt_info["frontmatter"].get("type") == src_type:
                    if src_path not in _rel_targets(tgt_info, "skos:related"):
                        asymmetric_related.append((src_type, src_path, tgt_path))

        for broader_path in sorted(_rel_targets(src_info, "skos:broader")):
            tgt_info = by_path.get(broader_path)
            assert tgt_info is not None, (
                f"Broken skos:broader target {broader_path} from {src_path}"
            )
            if src_path not in _rel_targets(tgt_info, "skos:narrower"):
                asymmetric_hierarchy.append(("broader->narrower", src_path, broader_path))

        for narrower_path in sorted(_rel_targets(src_info, "skos:narrower")):
            tgt_info = by_path.get(narrower_path)
            assert tgt_info is not None, (
                f"Broken skos:narrower target {narrower_path} from {src_path}"
            )
            if src_path not in _rel_targets(tgt_info, "skos:broader"):
                asymmetric_hierarchy.append(("narrower->broader", src_path, narrower_path))

    assert asymmetric_related == [], (
        f"Asymmetric same-type skos:related edges: {asymmetric_related}"
    )
    assert asymmetric_hierarchy == [], (
        f"Asymmetric skos:broader<->skos:narrower edges: {asymmetric_hierarchy}"
    )


# ---------------------------------------------------------------------------
# A2-01: Overlapping --raw-dir and --ref-dir rejected cleanly in extract & all
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize("subcmd", ["extract", "all"])
def test_t5_cli_rejects_overlapping_raw_and_ref_dirs_preserving_files(
    tmp_path: Path, subcmd: str
) -> None:
    """obs-oj extract and obs-oj all reject overlapping --raw-dir/--ref-dir with zero mutation."""
    shared = tmp_path / "shared_snap"
    shared.mkdir()
    sentinel = shared / "manifest.json"
    sentinel.write_text('{"sentinel": "keep"}\n', encoding="utf-8")

    args = ["obs-oj", subcmd, "--raw-dir", str(shared), "--ref-dir", str(shared)]
    if subcmd == "all":
        args.extend(
            [
                "--processed-dir",
                str(tmp_path / "proc_out"),
                "--odkn-dir",
                str(tmp_path / "odkn_out"),
            ]
        )

    proc = run_cli(args)
    combined = _assert_clean_cli_error(proc)
    assert "overlap" in combined.lower()
    assert sentinel.read_text(encoding="utf-8") == '{"sentinel": "keep"}\n'


# ---------------------------------------------------------------------------
# A2-02: 8 empirically reproduced malformed raw mutations produce clean Error:
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize(
    "case_name",
    [
        "ragged_3343_csv",
        "bj_detail_list",
        "bj_detail_data_list",
        "fem_c1_null_data",
        "fem_c171_null_data",
        "inf_c205_null_data",
        "ley348_2026_missing_offense",
        "ley348_dept_total_unknown",
        "ley348_dept_total_2099",
        "ley348_series_missing_name",
    ],
)
def test_t5_transform_malformed_raw_mutations_yield_clean_cli_error(
    tmp_path: Path, case_name: str
) -> None:
    """Malformed raw CSV/JSON inputs fail with clean 'Error:', zero traceback, zero leaks."""
    raw_copy = _copy_raw_snapshot(tmp_path / f"raw_{case_name}")
    out_dir = tmp_path / f"out_{case_name}"

    if case_name == "ragged_3343_csv":
        p = raw_copy / "tier1_media" / "files" / "3343_delitos-departamentos.csv"
        lines = p.read_text(encoding="utf-8-sig").splitlines()
        lines[1] = lines[1] + ",EXTRA_COL_1,EXTRA_COL_2"
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif case_name == "bj_detail_list":
        p = sorted((raw_copy / "tier2_bj" / "details").glob("jurisprudencia_relevante_*.json"))[0]
        p.write_text("[]\n", encoding="utf-8")
    elif case_name == "bj_detail_data_list":
        p = sorted((raw_copy / "tier2_bj" / "details").glob("jurisprudencia_relevante_*.json"))[0]
        p.write_text('{"data": ["not_a_dict"]}\n', encoding="utf-8")
    elif case_name == "fem_c1_null_data":
        p = raw_copy / "tier1_dashboard" / "feminicidios_charts.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["1"]["render_data"]["options"]["series"][0]["data"][0] = None
        p.write_text(json.dumps(obj), encoding="utf-8")
    elif case_name == "fem_c171_null_data":
        p = raw_copy / "tier1_dashboard" / "feminicidios_charts.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["171"]["render_data"]["options"]["series"][0]["data"][0] = None
        p.write_text(json.dumps(obj), encoding="utf-8")
    elif case_name == "inf_c205_null_data":
        p = raw_copy / "tier1_dashboard" / "infanticidios_charts.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        obj["205"]["render_data"]["options"]["series"][0]["data"][0] = None
        p.write_text(json.dumps(obj), encoding="utf-8")
    elif case_name == "ley348_2026_missing_offense":
        p = raw_copy / "tier1_dashboard" / "ley348_charts.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        mutated = False
        for cobj in obj.values():
            opts = cobj["render_data"]["options"]
            sname = str(opts["series"][0].get("name", ""))
            if sname.strip().lower() == "bolivia 2026":
                opts["xAxis"]["categories"].pop(0)
                opts["series"][0]["data"].pop(0)
                mutated = True
                break
        assert mutated
        p.write_text(json.dumps(obj), encoding="utf-8")
    elif case_name == "ley348_dept_total_unknown":
        p = raw_copy / "tier1_dashboard" / "ley348_charts.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        mutated = False
        for cobj in obj.values():
            opts = cobj["render_data"]["options"]
            cats = opts["xAxis"]["categories"]
            if len(cats) == 9 and "Beni" in cats:
                cats[0] = "DEPARTAMENTO_INEXISTENTE"
                mutated = True
                break
        assert mutated
        p.write_text(json.dumps(obj), encoding="utf-8")
    elif case_name == "ley348_dept_total_2099":
        p = raw_copy / "tier1_dashboard" / "ley348_charts.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        mutated = False
        for cobj in obj.values():
            opts = cobj["render_data"]["options"]
            cats = opts["xAxis"]["categories"]
            if len(cats) == 9 and "Beni" in cats:
                opts["series"][0]["name"] = "2099"
                mutated = True
                break
        assert mutated
        p.write_text(json.dumps(obj), encoding="utf-8")
    elif case_name == "ley348_series_missing_name":
        p = raw_copy / "tier1_dashboard" / "ley348_charts.json"
        obj = json.loads(p.read_text(encoding="utf-8"))
        mutated = False
        for cobj in obj.values():
            opts = cobj["render_data"]["options"]
            cats = opts["xAxis"]["categories"]
            if cats and str(cats[0]).strip() == "2013":
                opts["series"][0].pop("name", None)
                mutated = True
                break
        assert mutated
        p.write_text(json.dumps(obj), encoding="utf-8")

    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    _assert_clean_cli_error(proc)
    assert not out_dir.exists(), f"Partial output directory leaked for {case_name}"
    assert list(tmp_path.glob(".obs_oj_transform_*")) == []


# ---------------------------------------------------------------------------
# A2-04: javascript: and arbitrary-host URLs blocked in published Tier 2 CSVs
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_blocks_javascript_and_evil_host_urls_in_tier2_outputs(
    tmp_path: Path,
) -> None:
    """Injected javascript: and arbitrary-host URLs never leak into Tier 2 CSVs."""
    raw_copy = _copy_raw_snapshot(tmp_path / "raw_url_inj")
    out_dir = tmp_path / "out_url_inj"

    # 1. Inject javascript: WhatsApp link into a Ninja Table phone cell
    ninja_path = sorted((raw_copy / "tier2_ninja_tables").glob("*.json"))[0]
    ninja_rows = json.loads(ninja_path.read_text(encoding="utf-8"))
    ninja_rows[0]["value"]["telefono"] = "<a href=\"javascript:alert('whatsapp')\">72042698</a>"
    ninja_path.write_text(json.dumps(ninja_rows), encoding="utf-8")

    # 2. Inject javascript:// and evil.example PDF links into a DLP self-linked page
    sl_path = sorted((raw_copy / "tier2_dlp" / "self_linked").glob("*.html"))[0]
    sl_path.write_text(
        '<div class="entry-content">'
        '<a href="javascript://obs.organojudicial.gob.bo/wp-content/uploads/evil.pdf">JS</a>'
        '<a href="https://evil.example/obs.organojudicial.gob.bo/wp-content/uploads/evil.pdf">H</a>'
        "</div>",
        encoding="utf-8",
    )

    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert proc.returncode == 0, _combined_output(proc)

    dir_text = (out_dir / "datasets" / "directorio_atencion.csv").read_text(encoding="utf-8")
    dlp_text = (out_dir / "datasets" / "publicaciones_dlp.csv").read_text(encoding="utf-8")
    assert "javascript:" not in dir_text.lower()
    assert "javascript:" not in dlp_text.lower()
    assert "evil.example" not in dlp_text.lower()


# ---------------------------------------------------------------------------
# A2-05: Symlink confinement on required raw files/dirs & dangling --out-dir
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_enforces_symlink_confinement_and_empty_manifest(tmp_path: Path) -> None:
    """Symlinks escaping raw_dir in required files or subdirs are rejected before reading."""
    # Case 1: Empty manifest + symlinked required file -> /etc/passwd
    raw_empty = _copy_raw_snapshot(tmp_path / "raw_empty_manifest")
    manifest_p = raw_empty / "manifest.json"
    manifest_obj = json.loads(manifest_p.read_text(encoding="utf-8"))
    manifest_obj["artifacts"] = []
    manifest_p.write_text(json.dumps(manifest_obj), encoding="utf-8")
    st_file = raw_empty / "tier1_st_v1" / "obtener_dataset.json"
    st_file.unlink()
    st_file.symlink_to("/etc/passwd")

    out_empty = tmp_path / "out_empty_manifest"
    proc1 = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_empty),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_empty),
        ]
    )
    err1 = _assert_clean_cli_error(proc1)
    assert "empty artifacts" in err1.lower() or "escapes" in err1.lower()
    assert "expecting value" not in err1.lower()
    assert not out_empty.exists()

    # Case 2: Non-empty manifest omitting st_v1 file, which is symlinked -> /etc/passwd
    raw_omit = _copy_raw_snapshot(tmp_path / "raw_omit_manifest")
    m_omit = raw_omit / "manifest.json"
    m_obj = json.loads(m_omit.read_text(encoding="utf-8"))
    m_obj["artifacts"] = [
        a for a in m_obj["artifacts"] if a.get("path") != "tier1_st_v1/obtener_dataset.json"
    ]
    m_omit.write_text(json.dumps(m_obj), encoding="utf-8")
    st_omit = raw_omit / "tier1_st_v1" / "obtener_dataset.json"
    st_omit.unlink()
    st_omit.symlink_to("/etc/passwd")

    out_omit = tmp_path / "out_omit_manifest"
    proc2 = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_omit),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_omit),
        ]
    )
    err2 = _assert_clean_cli_error(proc2)
    assert "escapes" in err2.lower()
    assert "expecting value" not in err2.lower()
    assert not out_omit.exists()

    # Case 3: Escaping symlink nested inside a required directory (tier2_dlp/self_linked)
    raw_nested = _copy_raw_snapshot(tmp_path / "raw_nested_sym")
    evil_nested = raw_nested / "tier2_dlp" / "self_linked" / "evil_escape.html"
    evil_nested.symlink_to("/etc/passwd")
    out_nested = tmp_path / "out_nested_sym"
    proc3 = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_nested),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_nested),
        ]
    )
    err3 = _assert_clean_cli_error(proc3)
    assert "escapes" in err3.lower()
    assert not out_nested.exists()


@pytest.mark.tier5
def test_t5_transform_dangling_symlink_out_dir_has_zero_side_effects(tmp_path: Path) -> None:
    """Dangling symlink --out-dir fails cleanly without creating target's parent directory."""
    nonexistent_parent = tmp_path / "must_never_be_created"
    dangling_out = tmp_path / "dangling_out_link"
    dangling_out.symlink_to(nonexistent_parent / "out")

    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(dangling_out),
        ]
    )
    err = _assert_clean_cli_error(proc)
    assert "broken symlink" in err.lower()
    assert not nonexistent_parent.exists()
    assert dangling_out.is_symlink()


# ---------------------------------------------------------------------------
# B2-01: Atomic sibling staging in obs-oj build-odkn on late validation failure
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_build_odkn_atomic_staging_preserves_target_and_symlink_on_late_failure(
    tmp_path: Path,
) -> None:
    """Overlapping crosswalk intervals fail late validation without touching odkn_dir targets."""
    proc_copy = _copy_processed_snapshot(tmp_path / "proc_overlap")
    cw_path = proc_copy / "crosswalks" / "obs_estados_causa_canonico.csv"
    lines = cw_path.read_text(encoding="utf-8").splitlines()
    lines.append(lines[1])  # duplicate overlapping temporal interval
    cw_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 1. Pre-existing directory with sentinel
    pre_dir = tmp_path / "pre_odkn"
    pre_dir.mkdir()
    (pre_dir / "sentinel.txt").write_text("SAFE\n", encoding="utf-8")

    proc1 = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(proc_copy),
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(pre_dir),
        ]
    )
    _assert_clean_cli_error(proc1)
    assert [p.name for p in pre_dir.iterdir()] == ["sentinel.txt"]
    assert (pre_dir / "sentinel.txt").read_text(encoding="utf-8") == "SAFE\n"

    # 2. Nonexistent directory is never created
    fresh_dir = tmp_path / "fresh_never_created"
    proc2 = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(proc_copy),
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(fresh_dir),
        ]
    )
    _assert_clean_cli_error(proc2)
    assert not fresh_dir.exists()

    # 3. Symlink to pre-existing directory stays completely intact
    sym_target = tmp_path / "real_sym_target"
    sym_target.mkdir()
    (sym_target / "sentinel.txt").write_text("SYM_SAFE\n", encoding="utf-8")
    sym_odkn = tmp_path / "sym_odkn_link"
    sym_odkn.symlink_to(sym_target)

    proc3 = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(proc_copy),
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(sym_odkn),
        ]
    )
    _assert_clean_cli_error(proc3)
    assert [p.name for p in sym_target.iterdir()] == ["sentinel.txt"]
    assert (sym_target / "sentinel.txt").read_text(encoding="utf-8") == "SYM_SAFE\n"

    # 4. Zero leftover staging directories anywhere in tmp_path
    assert list(tmp_path.glob(".obs_oj_odkn_*")) == []


# ---------------------------------------------------------------------------
# B2-02: obs-oj build-odkn rejects non-ASCII ints, non-canonical floats/dates,
#        formula cells, and IPI characters in processed CSVs
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize(
    "case_name",
    [
        "arabic_int",
        "underscore_float",
        "space_float",
        "compact_date",
        "week_date",
        "formula_dataset",
        "ipi_dataset",
    ],
)
def test_t5_build_odkn_rejects_schema_and_hygiene_bypasses(
    tmp_path: Path, case_name: str
) -> None:
    """obs-oj build-odkn fails cleanly on non-ASCII ints, bad floats/dates, formulas, and IPI."""
    proc_copy = _copy_processed_snapshot(tmp_path / f"proc_{case_name}")
    target_dir = tmp_path / f"odkn_{case_name}"
    target_dir.mkdir()
    (target_dir / "sentinel.txt").write_text("INTACT\n", encoding="utf-8")

    if case_name == "arabic_int":
        p = proc_copy / "datasets" / "feminicidios_series.csv"
        p.write_text(p.read_text(encoding="utf-8").replace("2026,", "٢٠٢٦,", 1), encoding="utf-8")
    elif case_name == "underscore_float":
        p = proc_copy / "datasets" / "directorio_atencion.csv"
        p.write_text(p.read_text(encoding="utf-8").replace(",-19.", ",-1_9.", 1), encoding="utf-8")
    elif case_name == "space_float":
        p = proc_copy / "datasets" / "directorio_atencion.csv"
        p.write_text(p.read_text(encoding="utf-8").replace(",-19.", ", -19.", 1), encoding="utf-8")
    elif case_name == "compact_date":
        p = proc_copy / "classifications" / "cargos_tcp.csv"
        p.write_text(
            p.read_text(encoding="utf-8").replace("2022-01-01", "20220101", 1), encoding="utf-8"
        )
    elif case_name == "week_date":
        p = proc_copy / "classifications" / "cargos_tcp.csv"
        p.write_text(
            p.read_text(encoding="utf-8").replace("2022-01-01", "2022-W01-1", 1), encoding="utf-8"
        )
    elif case_name == "formula_dataset":
        p = proc_copy / "datasets" / "personal_tcp.csv"
        p.write_text(
            p.read_text(encoding="utf-8").replace("Mujeres", "=CMD|' /C calc'!A0", 1),
            encoding="utf-8",
        )
    elif case_name == "ipi_dataset":
        p = proc_copy / "datasets" / "personal_tcp.csv"
        p.write_text(
            p.read_text(encoding="utf-8").replace("Mujeres", "Mujeres\u200b", 1),
            encoding="utf-8",
        )

    proc = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(proc_copy),
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(target_dir),
        ]
    )
    _assert_clean_cli_error(proc)
    assert [x.name for x in target_dir.iterdir()] == ["sentinel.txt"]


# ---------------------------------------------------------------------------
# B2-03: DuckDB Computations #1, #2, #3 handle unmapped 1:0 & missing ref labels
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_computations_1_2_3_handle_unmapped_1_0_and_missing_reference_labels(
    tmp_path: Path,
) -> None:
    """Comp #2 routes unmapped ley348 to 1:0_SIN_MAPEO; Comp #1 counts unmapped st/v1;
    Comp #3 does not mislabel valid 1:1 codes missing from reference tables as (1:0)."""
    ws = tmp_path / "ws_b2_03"
    shutil.copytree(ODKN_DIR, ws / "odkn")
    shutil.copytree(REF_DIR, ws / "data" / "reference")

    def _append_csv_row(rel_csv: str, row: list[str]) -> None:
        p = ws / rel_csv
        with p.open("a", encoding="utf-8", newline="") as fh:
            csv.writer(fh, lineterminator="\n").writerow(row)

    # Inject unmapped DEP_UNMAP across all 6 departmental tables for Comp #2
    _append_csv_row(
        "odkn/datasets/data/feminicidios_series.csv",
        ["2025", "departamento", "DEP_UNMAP", "DEP_UNMAP", "", "", "11", "test", "test"],
    )
    _append_csv_row(
        "odkn/datasets/data/infanticidios.csv",
        ["2025", "departamento", "DEP_UNMAP", "DEP_UNMAP", "", "12", "test"],
    )
    _append_csv_row(
        "odkn/datasets/data/acoso_politico.csv",
        ["2024", "ACOBOL", "departamento", "DEP_UNMAP", "DEP_UNMAP", "", "13", "test"],
    )
    _append_csv_row(
        "odkn/datasets/data/trata_y_trafico.csv",
        ["2026", "Enero-Abril 2026", "DEP_UNMAP", "", "Trata", "LEY263_TRATA_PERSONAS", "14", "t"],
    )
    _append_csv_row(
        "odkn/datasets/data/auditorias_juridicas.csv",
        ["2021", "departamento", "DEP_UNMAP", "", "auditoria_juridica", "15", "0", "0", "test"],
    )
    _append_csv_row(
        "odkn/datasets/data/delitos_ley348.csv",
        [
            "2025",
            "departamento",
            "DEP_UNMAP",
            "",
            "Violación",
            "DEL348_VIOLACION",
            "ley348_2013_2025",
            "16",
            "false",
            "test",
        ],
    )

    # Inject +42 unmapped st/v1 department absent from obs_departamentos_a_ine_dpa.csv (Comp #1)
    _append_csv_row(
        "odkn/datasets/data/feminicidios_microdatos_st.csv",
        [
            "2024",
            "Feminicidio",
            "FEMINICIDIO",
            "Mujer",
            "SEXO:F",
            "30",
            "EDAD_30_39",
            "Conyuge",
            "REL_CONYUGE",
            "0",
            "0",
            "Asfixia",
            "CAUSA_ASFIXIA",
            "DEP_NO_EN_CROSSWALK",
            "",
            "MunX",
            "",
            "Imputacion",
            "EST_IMPUTACION",
            "42",
            "true",
            "test_unmapped",
            "test",
        ],
    )

    # Inject valid 1:1 mappings whose target codes are absent from reference dim_*.csv (Comp #3)
    _append_csv_row(
        "odkn/crosswalks/data/obs_delitos_a_obscd.csv",
        ["DELITO_NUEVO_OBS", "DELITO_NO_EN_REF", "2020-01-01", "", "1:1", ""],
    )
    _append_csv_row(
        "odkn/datasets/data/delitos_ley348.csv",
        [
            "2025",
            "departamento",
            "La Paz",
            "02",
            "Delito Nuevo",
            "DELITO_NUEVO_OBS",
            "ley348_2013_2025",
            "33",
            "false",
            "test",
        ],
    )
    _append_csv_row(
        "odkn/crosswalks/data/obs_relacion_agresor_a_obscd.csv",
        ["REL_NUEVA_OBS", "REL_NO_EN_REF", "2020-01-01", "", "1:1", ""],
    )
    _append_csv_row(
        "odkn/datasets/data/feminicidios_series.csv",
        ["2025", "relacion_agresor", "Rel Nueva", "REL_NUEVA_OBS", "", "", "7", "test", "test"],
    )

    con = duckdb.connect(":memory:")
    try:
        # Verify Computation #1
        sql1 = _rewrite_sql_paths(
            extract_fenced_sql(ODKN_DIR / "computations" / "reconciliar_feminicidios_ley348.md"),
            ws,
        )
        cols1 = [d[0] for d in con.execute(sql1).description]
        rows1 = [dict(zip(cols1, r, strict=True)) for r in con.execute(sql1).fetchall()]
        row_2024 = next(r for r in rows1 if r["anio"] == 2024)
        assert row_2024["fem_st_depto_1_0"] == 13 + 42

        # Verify Computation #2
        sql2 = _rewrite_sql_paths(
            extract_fenced_sql(
                ODKN_DIR / "computations" / "indicadores_por_departamento_ine_dpa.md"
            ),
            ws,
        )
        cols2 = [d[0] for d in con.execute(sql2).description]
        rows2 = {
            r["codigo_ine"]: r
            for r in (dict(zip(cols2, row, strict=True)) for row in con.execute(sql2).fetchall())
        }
        assert rows2["1:0_NACIONAL"]["ley348"] == 0
        unmapped = rows2["1:0_SIN_MAPEO"]
        assert unmapped["fem_series"] == 11
        assert unmapped["infanticidios"] == 12
        assert unmapped["acoso_acobol"] == 13
        assert unmapped["trata_2026"] == 14
        assert unmapped["auditorias_2021"] == 15
        assert unmapped["ley348"] == 16

        # Verify Computation #3
        sql3 = _rewrite_sql_paths(
            extract_fenced_sql(ODKN_DIR / "computations" / "comparar_delitos_obs_vs_obscd.md"),
            ws,
        )
        cols3 = [d[0] for d in con.execute(sql3).description]
        rows3 = [dict(zip(cols3, r, strict=True)) for r in con.execute(sql3).fetchall()]
        del_row = next(r for r in rows3 if r["codigo_obscd"] == "DELITO_NO_EN_REF")
        assert del_row["cardinalidad"] == "1:1"
        assert "(1:0)" not in del_row["nombre_obscd"]
        assert del_row["casos_obs"] == 33

        rel_row = next(r for r in rows3 if r["codigo_obscd"] == "REL_NO_EN_REF")
        assert rel_row["cardinalidad"] == "1:1"
        assert "(1:0)" not in rel_row["nombre_obscd"]
        assert rel_row["casos_obs"] == 7
    finally:
        con.close()


# ---------------------------------------------------------------------------
# B2-04: Zero join fanout across all 4 DuckDB computations on valid multi-interval
#        temporal crosswalks [2013-01-01, 2020-01-01) and [2020-01-01, )
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_all_four_computations_zero_fanout_on_multi_interval_temporal_crosswalks(
    tmp_path: Path,
) -> None:
    """Splitting crosswalk source_codes into two valid disjoint intervals causes 0% fanout."""
    ws = tmp_path / "ws_b2_04"
    proc_copy = _copy_processed_snapshot(ws / "processed")
    shutil.copytree(REF_DIR, ws / "data" / "reference")

    def _split_interval(csv_path: Path, source_code: str) -> None:
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        header, body = rows[0], rows[1:]
        new_body: list[list[str]] = []
        found = False
        for r in body:
            if r[0] == source_code and not found:
                found = True
                # Split into two disjoint half-open intervals [2013-01-01, 2020-01-01) & [2020, )
                first = list(r)
                first[2] = "2013-01-01"
                first[3] = "2020-01-01"
                second = list(r)
                second[2] = "2020-01-01"
                second[3] = ""
                new_body.extend([first, second])
            else:
                new_body.append(r)
        assert found, f"Missing {source_code!r} in {csv_path}"
        with csv_path.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(new_body)

    _split_interval(proc_copy / "crosswalks" / "obs_departamentos_a_ine_dpa.csv", "La Paz")
    _split_interval(proc_copy / "crosswalks" / "obs_delitos_a_obscd.csv", "FEMINICIDIO")
    _split_interval(proc_copy / "crosswalks" / "obs_relacion_agresor_a_obscd.csv", "REL_CONYUGE")

    # Rebuild full ODKN bundle so mutated multi-interval crosswalks pass strict odkn validate []
    odkn_mut = ws / "odkn"
    build_proc = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(proc_copy),
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(odkn_mut),
        ]
    )
    assert build_proc.returncode == 0, _combined_output(build_proc)

    val_proc = run_cli(
        ["odkn", "validate", "--check-crosswalk", "--strict", "--json", str(odkn_mut)]
    )
    assert val_proc.returncode == 0, _combined_output(val_proc)
    assert json.loads(val_proc.stdout) == []

    con = duckdb.connect(":memory:")
    try:
        # Comp #1: fem_st_total == 1,183
        sql1 = _rewrite_sql_paths(
            extract_fenced_sql(odkn_mut / "computations" / "reconciliar_feminicidios_ley348.md"),
            ws,
        )
        cols1 = [d[0] for d in con.execute(sql1).description]
        rows1 = [dict(zip(cols1, r, strict=True)) for r in con.execute(sql1).fetchall()]
        assert sum(r["fem_st_total"] or 0 for r in rows1) == 1183

        # Comp #2: La Paz fem_series == 491, ley348 == 135,452
        sql2 = _rewrite_sql_paths(
            extract_fenced_sql(
                odkn_mut / "computations" / "indicadores_por_departamento_ine_dpa.md"
            ),
            ws,
        )
        cols2 = [d[0] for d in con.execute(sql2).description]
        rows2 = {
            r["codigo_ine"]: r
            for r in (dict(zip(cols2, row, strict=True)) for row in con.execute(sql2).fetchall())
        }
        assert rows2["02"]["fem_series"] == 491
        assert rows2["02"]["ley348"] == 135452

        # Comp #3: delito sum == 556,682, relacion_agresor sum == 463
        sql3 = _rewrite_sql_paths(
            extract_fenced_sql(odkn_mut / "computations" / "comparar_delitos_obs_vs_obscd.md"),
            ws,
        )
        cols3 = [d[0] for d in con.execute(sql3).description]
        rows3 = [dict(zip(cols3, r, strict=True)) for r in con.execute(sql3).fetchall()]
        assert sum(r["casos_obs"] for r in rows3 if r["eje_cruce"] == "delito") == 556682
        assert sum(r["casos_obs"] for r in rows3 if r["eje_cruce"] == "relacion_agresor") == 463

        # Comp #4: La Paz total_puntos == 29, delitos_ley348 == 135,452
        sql4 = _rewrite_sql_paths(
            extract_fenced_sql(
                odkn_mut / "computations" / "densidad_servicios_atencion_vs_denuncias.md"
            ),
            ws,
        )
        cols4 = [d[0] for d in con.execute(sql4).description]
        rows4 = {
            r["codigo_ine"]: r
            for r in (dict(zip(cols4, row, strict=True)) for row in con.execute(sql4).fetchall())
        }
        assert rows4["02"]["total_puntos"] == 29
        assert rows4["02"]["delitos_ley348"] == 135452
    finally:
        con.close()


# ---------------------------------------------------------------------------
# A3-01: Tier 2 URL scheme, host & dot-segment injection blocked across all 5 registries
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_tier2_url_injection_blocked_across_all_five_registries(tmp_path: Path) -> None:
    """Injected javascript:, evil.example, and /../ URLs never appear in any Tier 2 CSV."""
    raw_copy = _copy_raw_snapshot(tmp_path / "raw_a3_01")

    # 1. Jurisprudencia HTML: replace two PDF links with javascript: and evil.example
    jur_path = raw_copy / "tier2_jurisprudencia_pdf_index" / "jurisprudencia_2.html"
    jur_html = jur_path.read_text(encoding="utf-8")
    jur_links = re.findall(r'href="(https://obs\.organojudicial\.gob\.bo/[^"]+\.pdf)"', jur_html)
    assert len(jur_links) >= 2
    jur_html = jur_html.replace(jur_links[0], "javascript:alert(1)", 1)
    jur_html = jur_html.replace(jur_links[1], "https://evil.example/fake.pdf", 1)
    jur_path.write_text(jur_html, encoding="utf-8")

    # 2. DLP category JSON: replace one PDF file_url with javascript: and one thumb with evil host
    dlp_path = raw_copy / "tier2_dlp" / "category_6.json"
    dlp_payload = load_json(dlp_path)
    dlp_html = str(dlp_payload["html"])
    pdf_matches = re.findall(r'href="(https://obs\.organojudicial\.gob\.bo/[^"]+\.pdf)"', dlp_html)
    img_matches = re.findall(
        r'src="(https://obs\.organojudicial\.gob\.bo/[^"]+\.(?:jpeg|jpg|png))"', dlp_html
    )
    assert pdf_matches and img_matches
    dlp_html = dlp_html.replace(pdf_matches[0], "javascript:alert(2)", 1)
    dlp_html = dlp_html.replace(img_matches[0], "https://evil.example/thumb.jpg", 1)
    dlp_payload["html"] = dlp_html
    dlp_path.write_text(json.dumps(dlp_payload, ensure_ascii=False) + "\n", encoding="utf-8")

    # 3. Ninja Table 329: inject evil WhatsApp & Google Maps links (keep coords valid in Bolivia)
    nt_path = raw_copy / "tier2_ninja_tables" / "ninja_table_329.json"
    nt_rows = load_json(nt_path)
    nt_rows[0]["value"]["telefono"] = (
        '<a href="https://evil.example/phish?ref=whatsapp">72042698</a>'
    )
    nt_rows[0]["value"]["como_llegar"] = (
        '<a href="https://evil.example/maps/@-19.0230297,-65.2810967,16z/">Ver</a>'
    )
    nt_path.write_text(json.dumps(nt_rows, ensure_ascii=False) + "\n", encoding="utf-8")

    # 4. Biblioteca Jurídica normas: inject sub/../../evil.pdf dot-segment into first attachment
    bj_path = raw_copy / "tier2_bj" / "contents_normas.json"
    bj_payload = load_json(bj_path)

    def _inject_bj_dotseg(node: Any) -> bool:
        if isinstance(node, dict):
            if "id_biblioteca" in node and node.get("archivos"):
                arch_raw = node["archivos"]
                items = json.loads(arch_raw) if isinstance(arch_raw, str) else arch_raw
                if isinstance(items, list) and items and isinstance(items[0], dict):
                    items[0]["archivo"] = "sub/../../evil.pdf"
                    node["archivos"] = json.dumps(items) if isinstance(arch_raw, str) else items
                    return True
            for val in node.values():
                if _inject_bj_dotseg(val):
                    return True
        elif isinstance(node, list):
            for item in node:
                if _inject_bj_dotseg(item):
                    return True
        return False

    assert _inject_bj_dotseg(bj_payload["data_complete"])
    bj_path.write_text(json.dumps(bj_payload, ensure_ascii=False) + "\n", encoding="utf-8")

    out_dir = tmp_path / "out_a3_01"
    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    if proc.returncode != 0:
        _assert_clean_cli_error(proc)
        assert not out_dir.exists()
    else:
        for slug in (
            "biblioteca_juridica",
            "concurso_sentencias",
            "jurisprudencia_tsj_tcp",
            "publicaciones_dlp",
            "directorio_atencion",
        ):
            csv_text = (out_dir / "datasets" / f"{slug}.csv").read_text(encoding="utf-8")
            low = csv_text.lower()
            assert "javascript:" not in low, f"javascript: URI leaked into {slug}.csv"
            assert "evil.example" not in low, f"evil.example host leaked into {slug}.csv"
            assert "/../" not in csv_text, f"Dot-segment /../ leaked into {slug}.csv"


# ---------------------------------------------------------------------------
# A3-02: Recursive symlink confinement on raw_dir (indirection) and ref_dir
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_symlink_confinement_blocks_raw_dir_indirection_and_ref_dir_escapes(
    tmp_path: Path,
) -> None:
    """Intra-raw_dir symlink-dir indirection and ref_dir file/manifest escapes fail cleanly."""
    # Case 1: raw_dir/tier2_dlp/self_linked -> ../extra_hidden_dir containing escape -> /etc/passwd
    raw_ind = _copy_raw_snapshot(tmp_path / "raw_ind")
    hidden = raw_ind / "extra_hidden_dir"
    hidden.mkdir()
    (hidden / "z_escape.html").symlink_to(Path("/etc/passwd"))
    sl_dir = raw_ind / "tier2_dlp" / "self_linked"
    if sl_dir.exists():
        shutil.rmtree(sl_dir)
    sl_dir.symlink_to(Path("..") / "extra_hidden_dir")

    out1 = tmp_path / "out_raw_ind"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(raw_ind),
                "--ref-dir",
                str(REF_DIR),
                "--out-dir",
                str(out1),
            ]
        )
    )
    assert not out1.exists()

    # Case 2: ref_dir/ine_dpa/departamentos.csv -> external file outside ref_dir
    outside_dept = tmp_path / "outside_departamentos.csv"
    shutil.copy2(REF_DIR / "ine_dpa" / "departamentos.csv", outside_dept)
    ref_esc = _copy_ref_snapshot(tmp_path / "ref_esc_file")
    dept_link = ref_esc / "ine_dpa" / "departamentos.csv"
    dept_link.unlink()
    dept_link.symlink_to(outside_dept)

    out2 = tmp_path / "out_ref_esc_file"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(RAW_DIR),
                "--ref-dir",
                str(ref_esc),
                "--out-dir",
                str(out2),
            ]
        )
    )
    assert not out2.exists()

    # Case 3: ref_dir/manifest.json -> /etc/passwd
    ref_man = _copy_ref_snapshot(tmp_path / "ref_esc_manifest")
    man_link = ref_man / "manifest.json"
    man_link.unlink()
    man_link.symlink_to(Path("/etc/passwd"))

    out3 = tmp_path / "out_ref_esc_manifest"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(RAW_DIR),
                "--ref-dir",
                str(ref_man),
                "--out-dir",
                str(out3),
            ]
        )
    )
    assert not out3.exists()


# ---------------------------------------------------------------------------
# A3-03: INT64 overflow, oversized CSV fields (_csv.Error), and NUL byte hygiene
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_int64_overflow_huge_csv_fields_and_nul_byte_hygiene(
    tmp_path: Path,
) -> None:
    """INT64 overflow & huge CSV fields fail cleanly without traceback; NUL never breaks chain."""
    # 1. >int64 in st/v1 obtener_dataset.json (numero_hijos)
    raw_st_ov = _copy_raw_snapshot(tmp_path / "raw_st_ov")
    st_path = raw_st_ov / "tier1_st_v1" / "obtener_dataset.json"
    st_data = load_json(st_path)
    st_data["collection"][0]["numero_hijos"] = "99999999999999999999999"
    st_path.write_text(json.dumps(st_data) + "\n", encoding="utf-8")
    out_st_ov = tmp_path / "out_st_ov"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(raw_st_ov),
                "--ref-dir",
                str(REF_DIR),
                "--out-dir",
                str(out_st_ov),
            ]
        )
    )
    assert not out_st_ov.exists()

    # 2. >int64 in wdtable_28.json (auditorias)
    raw_aud_ov = _copy_raw_snapshot(tmp_path / "raw_aud_ov")
    aud_path = raw_aud_ov / "tier1_wdtable" / "wdtable_28.json"
    aud_data = load_json(aud_path)
    aud_data["data"][0][1] = "99999999999999999999999"
    aud_path.write_text(json.dumps(aud_data) + "\n", encoding="utf-8")
    out_aud_ov = tmp_path / "out_aud_ov"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(raw_aud_ov),
                "--ref-dir",
                str(REF_DIR),
                "--out-dir",
                str(out_aud_ov),
            ]
        )
    )
    assert not out_aud_ov.exists()

    # 3. >131,072-byte field in ref_dir/ine_dpa/departamentos.csv -> clean Error (no _csv.Error tb)
    ref_huge = _copy_ref_snapshot(tmp_path / "ref_huge")
    dept_path = ref_huge / "ine_dpa" / "departamentos.csv"
    dept_path.write_text(
        dept_path.read_text(encoding="utf-8") + "99," + ("X" * 140_000) + ",XX,0\n",
        encoding="utf-8",
    )
    out_ref_huge = tmp_path / "out_ref_huge"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(RAW_DIR),
                "--ref-dir",
                str(ref_huge),
                "--out-dir",
                str(out_ref_huge),
            ]
        )
    )
    assert not out_ref_huge.exists()

    # 4. >131,072-byte field in 3343_delitos-departamentos.csv -> clean Error (no _csv.Error tb)
    raw_3343 = _copy_raw_snapshot(tmp_path / "raw_3343_huge")
    c3343 = raw_3343 / "tier1_media" / "files" / "3343_delitos-departamentos.csv"
    c3343.write_text("Departamento,2024\n" + ("Y" * 140_000) + ",1\n", encoding="utf-8")
    out_3343 = tmp_path / "out_3343_huge"
    _assert_clean_cli_error(
        run_cli(
            [
                "obs-oj",
                "transform",
                "--raw-dir",
                str(raw_3343),
                "--ref-dir",
                str(REF_DIR),
                "--out-dir",
                str(out_3343),
            ]
        )
    )
    assert not out_3343.exists()

    # 5. NUL byte injected into obtener_dataset.json: zero \x00 emitted and build-odkn succeeds
    raw_nul = _copy_raw_snapshot(tmp_path / "raw_nul")
    st_nul_path = raw_nul / "tier1_st_v1" / "obtener_dataset.json"
    st_nul = load_json(st_nul_path)
    st_nul["collection"][0]["numero_hijos"] = "1\x00"
    st_nul_path.write_text(json.dumps(st_nul) + "\n", encoding="utf-8")
    out_nul = tmp_path / "out_nul"
    proc_nul = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_nul),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_nul),
        ]
    )
    assert proc_nul.returncode == 0, _combined_output(proc_nul)
    for csv_file in sorted(out_nul.rglob("*.csv")):
        assert b"\x00" not in csv_file.read_bytes(), f"NUL byte leaked in {csv_file}"
    odkn_nul = tmp_path / "odkn_nul"
    proc_build = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(out_nul),
            "--raw-dir",
            str(raw_nul),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(odkn_nul),
        ]
    )
    assert proc_build.returncode == 0, _combined_output(proc_build)


# ---------------------------------------------------------------------------
# A3-05 & B3-02: obs-oj all fast-fails on dangling symlinks without mutating processed_dir
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_cli_all_broken_symlink_fast_fails_without_mutating_processed_dir(
    tmp_path: Path,
) -> None:
    """obs-oj all --skip-extract rejects dangling --odkn-dir before creating/mutating processed."""
    dangling_odkn = tmp_path / "dangling_odkn"
    dangling_odkn.symlink_to(tmp_path / "nonexistent_target")

    # 1. Pre-existing processed_dir with sentinel must survive untouched
    existing_proc = tmp_path / "existing_proc"
    existing_proc.mkdir()
    keep = existing_proc / "keep_me.txt"
    keep.write_text("KEEP_ME\n", encoding="utf-8")

    proc1 = run_cli(
        [
            "obs-oj",
            "all",
            "--skip-extract",
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--processed-dir",
            str(existing_proc),
            "--odkn-dir",
            str(dangling_odkn),
        ]
    )
    out1 = _assert_clean_cli_error(proc1)
    assert "broken symlink" in out1.lower()
    assert keep.read_text(encoding="utf-8") == "KEEP_ME\n"
    assert [p.name for p in existing_proc.iterdir()] == ["keep_me.txt"]

    # 2. Fresh non-existent processed_dir must never be created
    fresh_proc = tmp_path / "fresh_proc_must_not_exist"
    proc2 = run_cli(
        [
            "obs-oj",
            "all",
            "--skip-extract",
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--processed-dir",
            str(fresh_proc),
            "--odkn-dir",
            str(dangling_odkn),
        ]
    )
    out2 = _assert_clean_cli_error(proc2)
    assert "broken symlink" in out2.lower()
    assert not fresh_proc.exists()


# ---------------------------------------------------------------------------
# B3-01: Atomic pre-flight preservation when pre-existing odkn_dir has read-only subdir
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_build_odkn_readonly_subdir_preserves_all_existing_files_atomically(
    tmp_path: Path,
) -> None:
    """Pre-existing odkn_dir with 20 writable files + 0o555 subdir loses 0 files on failure."""
    odkn_target = tmp_path / "odkn_locked"
    odkn_target.mkdir()
    for i in range(20):
        (odkn_target / f"file_{i:02d}.txt").write_text(f"original-{i}\n", encoding="utf-8")
    locked_sub = odkn_target / "locked_sub"
    locked_sub.mkdir()
    (locked_sub / "inner.txt").write_text("protected\n", encoding="utf-8")
    locked_sub.chmod(0o555)

    try:
        proc = run_cli(
            [
                "obs-oj",
                "build-odkn",
                "--processed-dir",
                str(PROCESSED_DIR),
                "--raw-dir",
                str(RAW_DIR),
                "--ref-dir",
                str(REF_DIR),
                "--odkn-dir",
                str(odkn_target),
            ]
        )
        _assert_clean_cli_error(proc)
        for i in range(20):
            f = odkn_target / f"file_{i:02d}.txt"
            assert f.exists(), f"Writable file {f.name} was destroyed before failure!"
            assert f.read_text(encoding="utf-8") == f"original-{i}\n"
        assert list(tmp_path.glob(".obs_oj_odkn_*")) == []
    finally:
        locked_sub.chmod(0o755)


# ---------------------------------------------------------------------------
# B3-03: build-odkn rejects csv.Error, INT64 overflow, and inverted/zero-width intervals
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_build_odkn_rejects_csv_error_int64_overflow_and_invalid_classification_intervals(
    tmp_path: Path,
) -> None:
    """Oversized CSV cell, BIGINT overflow, and valid_to <= valid_from fail cleanly."""
    proc_copy = _copy_processed_snapshot(tmp_path / "proc_b3_03")
    odkn_sentinel = tmp_path / "odkn_b3_03"
    odkn_sentinel.mkdir()
    sentinel = odkn_sentinel / "sentinel.txt"
    sentinel.write_text("KEEP_B3_03\n", encoding="utf-8")

    fem_path = proc_copy / "datasets" / "feminicidios_series.csv"
    tcp_cls_path = proc_copy / "classifications" / "cargos_tcp.csv"
    fem_orig = fem_path.read_bytes()
    cls_orig = tcp_cls_path.read_bytes()

    fem_lines = fem_orig.decode("utf-8").splitlines()
    cls_lines = cls_orig.decode("utf-8").splitlines()

    # Build 4 distinct B3-03 violations
    oversized_fem = (
        fem_lines[0]
        + "\n2026,total_nacional,"
        + ("Z" * 140_000)
        + ",Bolivia,00,,1,test,nota\n"
    ).encode("utf-8")
    overflow_fem = (
        fem_lines[0] + "\n2026,total_nacional,Bolivia,Bolivia,00,,99999999999999999999999,test,\n"
    ).encode("utf-8")
    inverted_cls = (
        cls_lines[0] + "\nTCP_TEST,Cargo Test,,2026-01-01,2020-01-01,inverted\n"
    ).encode("utf-8")
    zero_width_cls = (
        cls_lines[0] + "\nTCP_TEST,Cargo Test,,2026-01-01,2026-01-01,zero width\n"
    ).encode("utf-8")

    cases: list[tuple[str, Path, bytes, bytes]] = [
        ("oversized_csv_cell", fem_path, oversized_fem, fem_orig),
        ("int64_overflow", fem_path, overflow_fem, fem_orig),
        ("inverted_interval", tcp_cls_path, inverted_cls, cls_orig),
        ("zero_width_interval", tcp_cls_path, zero_width_cls, cls_orig),
    ]

    for label, target, bad_bytes, orig_bytes in cases:
        try:
            target.write_bytes(bad_bytes)
            proc = run_cli(
                [
                    "obs-oj",
                    "build-odkn",
                    "--processed-dir",
                    str(proc_copy),
                    "--raw-dir",
                    str(RAW_DIR),
                    "--ref-dir",
                    str(REF_DIR),
                    "--odkn-dir",
                    str(odkn_sentinel),
                ]
            )
            _assert_clean_cli_error(proc)
            assert sentinel.read_text(encoding="utf-8") == "KEEP_B3_03\n", (
                f"Sentinel lost on {label}"
            )
        finally:
            target.write_bytes(orig_bytes)


# ---------------------------------------------------------------------------
# B3-04: Computations #2 and #4 distinguish missing ref_dept row from 1:0 unmapped
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_computations_2_and_4_distinguish_missing_ref_dept_from_1_0_unmapped(
    tmp_path: Path,
) -> None:
    """Deleting '02' (La Paz) from ref_dept preserves counts without mislabeling as 1:0."""
    ws = tmp_path / "ws_b3_04"
    shutil.copytree(ODKN_DIR, ws / "odkn")
    shutil.copytree(REF_DIR, ws / "data" / "reference")

    dept_ref = ws / "data" / "reference" / "ine_dpa" / "departamentos.csv"
    cols, rows = read_csv_strict(dept_ref)
    filtered = [r for r in rows if r["codigo_ine"] != "02"]
    assert len(filtered) == len(rows) - 1
    with dept_ref.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        writer.writeheader()
        writer.writerows(filtered)

    con = duckdb.connect(":memory:")
    try:
        sql2 = _rewrite_sql_paths(
            extract_fenced_sql(
                ws / "odkn" / "computations" / "indicadores_por_departamento_ine_dpa.md",
                ws / "odkn",
            ),
            ws,
        )
        cur2 = con.execute(sql2)
        cols2 = [d[0] for d in cur2.description]
        rows2 = {
            r["codigo_ine"]: r
            for r in (dict(zip(cols2, row, strict=True)) for row in cur2.fetchall())
        }
        assert "02" in rows2
        assert rows2["02"]["ley348"] == 135452
        assert "(1:0)" not in str(rows2["02"]["departamento"])
        assert rows2["02"]["sigla"] != "1:0"
        assert rows2["02"]["sigla"] == "N/D"

        sql4 = _rewrite_sql_paths(
            extract_fenced_sql(
                ws / "odkn" / "computations" / "densidad_servicios_atencion_vs_denuncias.md",
                ws / "odkn",
            ),
            ws,
        )
        cur4 = con.execute(sql4)
        cols4 = [d[0] for d in cur4.description]
        rows4 = {
            r["codigo_ine"]: r
            for r in (dict(zip(cols4, row, strict=True)) for row in cur4.fetchall())
        }
        assert "02" in rows4
        assert rows4["02"]["delitos_ley348"] == 135452
        assert rows4["02"]["total_puntos"] == 29
        assert "(1:0)" not in str(rows4["02"]["departamento"])
    finally:
        con.close()


# ---------------------------------------------------------------------------
# A4-01: Authority confusion (\@), userinfo, backslashes & double-encoded traversal
#        blocked across all 5 Tier 2 CSV outputs
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_blocks_authority_confusion_and_double_encoded_urls_all_tier2(
    tmp_path: Path,
) -> None:
    """Injected \\@, userinfo, backslashes, and %252e%252e never leak into any Tier 2 CSV."""
    raw_copy = _copy_raw_snapshot(tmp_path / "raw_a4_01")
    out_dir = tmp_path / "out_a4_01"

    # 1. Jurisprudencia TSJ/TCP HTML: inject \@, %252e%252e, user:pass@, and %5c
    juris_path = raw_copy / "tier2_jurisprudencia_pdf_index" / "jurisprudencia_2.html"
    juris_html = juris_path.read_text(encoding="utf-8")
    evil_juris = (
        '<a href="https://evil.example\\@obs.organojudicial.gob.bo/wp-content/uploads/p.pdf">A</a>'
        '<a href="https://obs.organojudicial.gob.bo/%252e%252e/secret.pdf">B</a>'
        '<a href="https://user:pass@obs.organojudicial.gob.bo/wp-content/uploads/u.pdf">C</a>'
        '<a href="https://obs.organojudicial.gob.bo/a%5c..%5cb.pdf">D</a>'
    )
    juris_path.write_text(juris_html + evil_juris, encoding="utf-8")

    # 2. Ninja Tables (directorio_atencion): inject \@ in telefono (329) and como_llegar (482)
    ninja_329_path = raw_copy / "tier2_ninja_tables" / "ninja_table_329.json"
    ninja_329_rows = json.loads(ninja_329_path.read_text(encoding="utf-8"))
    evil_wa_office_id = str(ninja_329_rows[0]["value"]["___id___"]).strip()
    ninja_329_rows[0]["value"]["telefono"] = (
        '<a href="https://evil.example\\@wa.me/59170000000">70000000</a>'
    )
    ninja_329_path.write_text(json.dumps(ninja_329_rows), encoding="utf-8")

    ninja_482_path = raw_copy / "tier2_ninja_tables" / "ninja_table_482.json"
    ninja_482_rows = json.loads(ninja_482_path.read_text(encoding="utf-8"))
    evil_map_office_id = str(ninja_482_rows[2]["value"]["___id___"]).strip()
    ninja_482_rows[2]["value"]["como_llegar"] = (
        '<a href="https://evil.example\\@www.google.com/maps/@-16.5,-68.1">Mapa</a>'
    )
    ninja_482_path.write_text(json.dumps(ninja_482_rows), encoding="utf-8")

    # 3. DLP self-linked HTML: inject \@ and %252f..%252f
    sl_path = sorted((raw_copy / "tier2_dlp" / "self_linked").glob("*.html"))[0]
    sl_path.write_text(
        '<div class="entry-content">'
        '<a href="https://evil.example\\@obs.organojudicial.gob.bo/wp-content/uploads/e.pdf">E</a>'
        '<a href="https://obs.organojudicial.gob.bo/a%252f..%252fb.pdf">F</a>'
        "</div>",
        encoding="utf-8",
    )

    # 4. Biblioteca Jurídica: inject %252e%252e in archivo
    bj_path = raw_copy / "tier2_bj" / "contents_normas.json"
    bj_obj = json.loads(bj_path.read_text(encoding="utf-8"))
    for sub in bj_obj["data_complete"].values():
        items = sub.get("data")
        if isinstance(items, list) and items and isinstance(items[0], dict):
            items[0]["archivos"] = [{"archivo": "%252e%252e/secret.pdf", "nombre": "Evil"}]
            break
    bj_path.write_text(json.dumps(bj_obj), encoding="utf-8")

    # 5. Concurso de Sentencias: inject \@ and %252e%252e in archivo
    sent_path = raw_copy / "tier2_sentencias" / "contents_sentencias.json"
    sent_obj = json.loads(sent_path.read_text(encoding="utf-8"))
    sent_obj["data"][0]["archivo"] = "https://evil.example\\@obs.organojudicial.gob.bo/phish.pdf"
    sent_obj["data"][1]["archivo"] = "%252e%252e/secret_sent.pdf"
    sent_path.write_text(json.dumps(sent_obj), encoding="utf-8")

    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert proc.returncode == 0, _combined_output(proc)

    forbidden_tokens = ("evil.example", "user:pass@", "%252e%252e", "%252f..%252f", "%5c..%5c")
    for csv_name in (
        "jurisprudencia_tsj_tcp.csv",
        "directorio_atencion.csv",
        "publicaciones_dlp.csv",
        "biblioteca_juridica.csv",
        "concurso_sentencias.csv",
    ):
        text = (out_dir / "datasets" / csv_name).read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in text.lower(), f"Leaked {token!r} into {csv_name}"

    _, dir_rows = read_csv_strict(out_dir / "datasets" / "directorio_atencion.csv")
    dir_by_id = {r["oficina_id"]: r for r in dir_rows}
    assert dir_by_id[evil_wa_office_id]["whatsapp_url"] == ""
    assert dir_by_id[evil_map_office_id]["google_maps_url"] == ""
    assert dir_by_id[evil_map_office_id]["lat"] == ""
    assert dir_by_id[evil_map_office_id]["lon"] == ""


# ---------------------------------------------------------------------------
# A4-02: Oversized raw field (>131,072 bytes) fails cleanly without _csv.Error traceback
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_rejects_oversized_raw_field_cleanly_zero_traceback(tmp_path: Path) -> None:
    """Raw st/v1 cell exceeding csv.field_size_limit fails with clean Error: and zero leaks."""
    raw_copy = _copy_raw_snapshot(tmp_path / "raw_a4_02")
    out_dir = tmp_path / "out_a4_02"

    st_path = raw_copy / "tier1_st_v1" / "obtener_dataset.json"
    st_obj = json.loads(st_path.read_text(encoding="utf-8"))
    st_obj["collection"][0]["numero_hijos"] = "A" * 140_000
    st_path.write_text(json.dumps(st_obj), encoding="utf-8")

    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    _assert_clean_cli_error(proc)
    assert not out_dir.exists()
    assert list(tmp_path.glob(".obs_oj_transform_*")) == []


# ---------------------------------------------------------------------------
# A4-03: Corrupt XLSX DEFLATE stream (zlib.error) & 1e309 cell (OverflowError)
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize("mode", ["corrupt_deflate", "inf_cell"])
def test_t5_transform_rejects_corrupt_xlsx_deflate_and_inf_cell_cleanly(
    tmp_path: Path, mode: str
) -> None:
    """Malformed XLSX DEFLATE payload and 1e309 float cell yield clean Error:, zero traceback."""
    raw_copy = _copy_raw_snapshot(tmp_path / f"raw_a4_03_{mode}")
    out_dir = tmp_path / f"out_a4_03_{mode}"

    if mode == "corrupt_deflate":
        xlsx_path = (
            raw_copy / "tier1_media" / "files" / "3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx"
        )
        with zipfile.ZipFile(xlsx_path, "r") as zf:
            info = zf.getinfo("xl/workbook.xml")
            raw = bytearray(xlsx_path.read_bytes())
            off = info.header_offset
            fname_len = int.from_bytes(raw[off + 26 : off + 28], "little")
            extra_len = int.from_bytes(raw[off + 28 : off + 30], "little")
            start = off + 30 + fname_len + extra_len
            for i in range(start, min(start + 24, start + info.compress_size)):
                raw[i] ^= 0xFF
        xlsx_path.write_bytes(bytes(raw))
    else:
        xlsx_path = raw_copy / "tier1_media" / "files" / "3359_2026-3.xlsx"
        tmp_xlsx = tmp_path / "mut_3359.xlsx"
        replaced = False
        with zipfile.ZipFile(xlsx_path, "r") as zin, zipfile.ZipFile(tmp_xlsx, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "xl/worksheets/sheet1.xml":
                    xml_txt = data.decode("utf-8")
                    new_txt, count = re.subn(r"<v>[0-9.]+</v>", "<v>1e309</v>", xml_txt, count=1)
                    assert count == 1
                    data = new_txt.encode("utf-8")
                    replaced = True
                zout.writestr(item, data)
        assert replaced
        shutil.move(str(tmp_xlsx), str(xlsx_path))

    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    _assert_clean_cli_error(proc)
    assert not out_dir.exists()
    assert list(tmp_path.glob(".obs_oj_transform_*")) == []


# ---------------------------------------------------------------------------
# A4-04 & B4-01: obs-oj all pre-flight catches 0o000 parent, ancestor symlink loop,
#                and regular-file ancestor before running any pipeline stage
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_all_cmd_preflight_rejects_locked_parent_ancestor_loop_and_file_ancestor(
    tmp_path: Path,
) -> None:
    """obs-oj all fails cleanly in pre-flight without tracebacks or mutating processed_dir."""
    # 1. Unreadable (0o000) parent directory on --odkn-dir
    locked_parent = tmp_path / "locked_000"
    locked_parent.mkdir()
    locked_parent.chmod(0o000)
    try:
        proc_dir_1 = tmp_path / "proc_must_not_exist_1"
        p1 = run_cli(
            [
                "obs-oj",
                "all",
                "--skip-extract",
                "--raw-dir",
                str(RAW_DIR),
                "--ref-dir",
                str(REF_DIR),
                "--processed-dir",
                str(proc_dir_1),
                "--odkn-dir",
                str(locked_parent / "odkn"),
            ]
        )
        _assert_clean_cli_error(p1)
        assert not proc_dir_1.exists()
    finally:
        locked_parent.chmod(0o755)

    # 2. Regular file ancestor on --odkn-dir (<regular_file>/odkn)
    reg_file = tmp_path / "regular_file.txt"
    reg_file.write_text("not a directory\n", encoding="utf-8")
    proc_dir_2 = tmp_path / "proc_must_not_exist_2"
    p2 = run_cli(
        [
            "obs-oj",
            "all",
            "--skip-extract",
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--processed-dir",
            str(proc_dir_2),
            "--odkn-dir",
            str(reg_file / "odkn"),
        ]
    )
    err2 = _assert_clean_cli_error(p2)
    assert "non-directory ancestor" in err2.lower()
    assert not proc_dir_2.exists()

    # 3. Circular symlink ancestor (<loop_a>/child) across ALL 4 path options
    loop_a = tmp_path / "loop_a"
    loop_b = tmp_path / "loop_b"
    loop_a.symlink_to(loop_b)
    loop_b.symlink_to(loop_a)
    loop_child = loop_a / "child"

    for flag in ("--raw-dir", "--ref-dir", "--processed-dir", "--odkn-dir"):
        proc_dir_loop = tmp_path / f"proc_loop_{flag.lstrip('-')}"
        odkn_dir_loop = tmp_path / f"odkn_loop_{flag.lstrip('-')}"
        opts = {
            "--raw-dir": str(RAW_DIR),
            "--ref-dir": str(REF_DIR),
            "--processed-dir": str(proc_dir_loop),
            "--odkn-dir": str(odkn_dir_loop),
        }
        opts[flag] = str(loop_child)
        cmd = ["obs-oj", "all", "--skip-extract"]
        for k, v in opts.items():
            cmd.extend([k, v])
        p_loop = run_cli(cmd)
        _assert_clean_cli_error(p_loop)
        assert not proc_dir_loop.exists()
        assert not odkn_dir_loop.exists()


# ---------------------------------------------------------------------------
# B4-02: build-odkn handles UTC overflow cleanly and formats sub-1000 years with 4 digits
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_build_odkn_handles_utc_overflow_and_four_digit_sub_1000_year(tmp_path: Path) -> None:
    """Out-of-range UTC offsets fail cleanly; year < 1000 produces valid 4-digit RFC3339."""
    odkn_sentinel = tmp_path / "odkn_b4_02"
    odkn_sentinel.mkdir()
    sentinel = odkn_sentinel / "sentinel.txt"
    sentinel.write_text("KEEP_B4_02\n", encoding="utf-8")

    for bad_ts in ("9999-12-31T23:59:59-10:00", "0001-01-01T00:00:00+10:00"):
        raw_bad = tmp_path / f"raw_bad_{abs(hash(bad_ts))}"
        raw_bad.mkdir()
        (raw_bad / "manifest.json").write_text(
            json.dumps({"extracted_at": bad_ts}), encoding="utf-8"
        )
        proc = run_cli(
            [
                "obs-oj",
                "build-odkn",
                "--processed-dir",
                str(PROCESSED_DIR),
                "--raw-dir",
                str(raw_bad),
                "--ref-dir",
                str(REF_DIR),
                "--odkn-dir",
                str(odkn_sentinel),
            ]
        )
        _assert_clean_cli_error(proc)
        assert sentinel.read_text(encoding="utf-8") == "KEEP_B4_02\n"

    # Sub-1000 year fails fast pre-staging with 4-digit RFC3339 message (zero staging/target touch)
    raw_0999 = tmp_path / "raw_0999"
    raw_0999.mkdir()
    (raw_0999 / "manifest.json").write_text(
        json.dumps({"extracted_at": "0999-01-01T00:00:00Z"}), encoding="utf-8"
    )
    odkn_0999 = tmp_path / "odkn_0999"
    proc_0999 = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(PROCESSED_DIR),
            "--raw-dir",
            str(raw_0999),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(odkn_0999),
        ]
    )
    err_0999 = _assert_clean_cli_error(proc_0999)
    assert "0999-01-01T00:00:00Z" in err_0999
    assert "Plane 0:" not in proc_0999.stdout
    assert not odkn_0999.exists()

    # Minimum 4-digit year (1000-01-01T00:00:00Z) builds and passes strict validation cleanly
    raw_1000 = tmp_path / "raw_1000"
    raw_1000.mkdir()
    (raw_1000 / "manifest.json").write_text(
        json.dumps({"extracted_at": "1000-01-01T00:00:00Z"}), encoding="utf-8"
    )
    odkn_1000 = tmp_path / "odkn_1000"
    proc_1000 = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(PROCESSED_DIR),
            "--raw-dir",
            str(raw_1000),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(odkn_1000),
        ]
    )
    assert proc_1000.returncode == 0, _combined_output(proc_1000)
    assert "1000-01-01T00:00:00Z" in proc_1000.stdout
    val = run_cli(["odkn", "validate", "--check-crosswalk", "--strict", "--json", str(odkn_1000)])
    assert val.returncode == 0, _combined_output(val)
    assert json.loads(val.stdout) == []


# ---------------------------------------------------------------------------
# B4-03: build-odkn rejects Crosswalk 1:0 semantic contradictions
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize(
    ("label", "bad_row"),
    [
        (
            "1_0_nonempty_target",
            "BAD_SRC,01,2013-01-01,,1:0,/rules/cobertura_territorial_nacional.md",
        ),
        ("1_0_empty_rule_ref", "BAD_SRC,,2013-01-01,,1:0,"),
        ("1_1_empty_target", "BAD_SRC,,2013-01-01,,1:1,"),
    ],
)
def test_t5_build_odkn_rejects_crosswalk_1_0_semantic_contradictions(
    tmp_path: Path, label: str, bad_row: str
) -> None:
    """Contradictory crosswalk rows (1:0 with target or no rule_ref, 1:1 empty target) fail."""
    proc_copy = _copy_processed_snapshot(tmp_path / f"proc_b4_03_{label}")
    cw_path = proc_copy / "crosswalks" / "obs_departamentos_a_ine_dpa.csv"
    with cw_path.open("a", encoding="utf-8", newline="") as fh:
        fh.write(bad_row + "\n")

    odkn_target = tmp_path / f"odkn_b4_03_{label}"
    odkn_target.mkdir()
    sentinel = odkn_target / "sentinel.txt"
    sentinel.write_text("KEEP_B4_03\n", encoding="utf-8")

    proc = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(proc_copy),
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(odkn_target),
        ]
    )
    _assert_clean_cli_error(proc)
    assert [p.name for p in odkn_target.iterdir()] == ["sentinel.txt"]
    assert sentinel.read_text(encoding="utf-8") == "KEEP_B4_03\n"


# ---------------------------------------------------------------------------
# B4-04: Layer 1 Rule DLP spam block count matches reconciliation_report.json
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_rule_dlp_spam_count_matches_reconciliation_report() -> None:
    """Rule reparacion_decimales_y_tablas_horizontales.md matches reconciliation_report (32)."""
    recon = load_json(PROCESSED_DIR / "reconciliation_report.json")
    expected_blocks = recon["excluded_pages_and_spam_sanitization"][
        "dlp_raw_html_spam_blocks_skipped"
    ]
    assert expected_blocks == 32
    assert recon["tier2_summary"]["publicaciones_dlp"]["raw_html_spam_blocks_skipped"] == 32

    rule_text = (
        ODKN_DIR / "rules" / "reparacion_decimales_y_tablas_horizontales.md"
    ).read_text(encoding="utf-8")
    assert f"{expected_blocks} bloques promocionales" in rule_text
    assert "5 bloques promocionales" not in rule_text


# ---------------------------------------------------------------------------
# A5-01: obs-oj extract enforces exact RFC 6454 origin (scheme/port/encoding)
#        offline against cached catalogs before any HTTP call
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize(
    ("label", "evil_url"),
    [
        (
            "scheme_downgrade",
            "http://obs.organojudicial.gob.bo/wp-content/uploads/2025/04/FEMINICIDIO.xlsx",
        ),
        (
            "non_default_port",
            "https://obs.organojudicial.gob.bo:8443/wp-content/uploads/2025/04/FEMINICIDIO.xlsx",
        ),
        (
            "http_and_port",
            "http://obs.organojudicial.gob.bo:8080/wp-content/uploads/2025/04/FEMINICIDIO.xlsx",
        ),
        (
            "double_encoded_backslash",
            "https://obs.organojudicial.gob.bo/%255cFEMINICIDIO.xlsx",
        ),
        (
            "excessive_percent_encoding",
            "https://obs.organojudicial.gob.bo/%2525252525255cFEMINICIDIO.xlsx",
        ),
    ],
)
def test_t5_extract_rejects_scheme_port_downgrade_and_encoded_backslash_offline(
    tmp_path: Path, label: str, evil_url: str
) -> None:
    """A5-01: Cached catalog URLs with http://, custom port, or %255c fail closed offline."""
    raw_copy = _copy_raw_snapshot(tmp_path / f"raw_a5_01_{label}")
    cat_path = raw_copy / "tier1_media" / "media_xlsx_catalog.json"
    catalog = load_json(cat_path)
    mutated = False
    for entry in catalog:
        if entry.get("id") == 3492:
            entry["source_url"] = evil_url
            mutated = True
            break
    assert mutated
    cat_path.write_text(json.dumps(catalog, indent=2) + "\n", encoding="utf-8")

    proc = run_cli(
        [
            "obs-oj",
            "extract",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--skip-existing",
            "--skip-reference",
        ]
    )
    _assert_clean_cli_error(proc)


# ---------------------------------------------------------------------------
# A5-02: Corrupt XLSX XML members (lxml.etree.XMLSyntaxError) and malformed
#        workbook attributes (TypeError) fail cleanly in transform & extract
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize(
    ("label", "target_rel", "member", "payload"),
    [
        (
            "3490_content_types",
            "tier1_media/files/3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx",
            "[Content_Types].xml",
            b"<Types><broken",
        ),
        (
            "3490_styles_xml",
            "tier1_media/files/3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx",
            "xl/styles.xml",
            b"<styleSheet><broken",
        ),
        (
            "3359_workbook_xml",
            "tier1_media/files/3359_2026-3.xlsx",
            "xl/workbook.xml",
            b"<workbook><broken",
        ),
        (
            "3490_missing_sheet_name",
            "tier1_media/files/3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx",
            "xl/workbook.xml",
            (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
                b' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                b'<sheets><sheet sheetId="1" r:id="rId1"/></sheets></workbook>'
            ),
        ),
        (
            "3490_non_int_sheetid",
            "tier1_media/files/3490_huerfanos_feminicidio_bolivia_2020_2026.xlsx",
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
def test_t5_transform_and_extract_reject_corrupt_xlsx_xml_and_type_errors_cleanly(
    tmp_path: Path, label: str, target_rel: str, member: str, payload: bytes
) -> None:
    """A5-02: Corrupt XLSX XML/attributes yield clean Error:, zero traceback, zero leaks."""
    raw_copy = _copy_raw_snapshot(tmp_path / f"raw_a5_02_{label}")
    xlsx_path = raw_copy / target_rel
    tmp_xlsx = tmp_path / f"mut_{label}.xlsx"
    replaced = False
    with zipfile.ZipFile(xlsx_path, "r") as zin, zipfile.ZipFile(tmp_xlsx, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == member:
                data = payload
                replaced = True
            zout.writestr(item, data)
    assert replaced, f"Member {member} not found in {xlsx_path}"
    shutil.move(str(tmp_xlsx), str(xlsx_path))

    # 1. obs-oj transform fails cleanly with zero traceback & zero partial output
    out_dir = tmp_path / f"out_a5_02_{label}"
    proc_tf = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    _assert_clean_cli_error(proc_tf)
    assert not out_dir.exists()
    assert list(tmp_path.glob(".obs_oj_transform_*")) == []

    # 2. obs-oj extract --skip-existing --skip-reference validates cached XLSX cleanly
    proc_ex = run_cli(
        [
            "obs-oj",
            "extract",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--skip-existing",
            "--skip-reference",
        ]
    )
    _assert_clean_cli_error(proc_ex)


# ---------------------------------------------------------------------------
# A5-03: Disallowed/XSS/authority-confused Google Maps URLs emit zero coords
#        while preserving the 3 legitimate schemeless 0x...!... offices
# ---------------------------------------------------------------------------


@pytest.mark.tier5
def test_t5_transform_blocks_disallowed_gmaps_coords_while_preserving_live_0x_coords(
    tmp_path: Path,
) -> None:
    """A5-03: Evil/XSS/auth-confused como_llegar URLs emit blank url+lat+lon; 0x kept."""
    # 1. Inject 3 evil payloads into coord-less offices (482[2], 526[0], 526[1]):
    #    transform succeeds (coords=89) and emits empty google_maps_url + lat + lon for all 3.
    raw_copy = _copy_raw_snapshot(tmp_path / "raw_a5_03")
    out_dir = tmp_path / "out_a5_03"

    nt_482_path = raw_copy / "tier2_ninja_tables" / "ninja_table_482.json"
    nt_482 = load_json(nt_482_path)
    nt_526_path = raw_copy / "tier2_ninja_tables" / "ninja_table_526.json"
    nt_526 = load_json(nt_526_path)

    evil_ids = [
        str(nt_482[2]["value"]["___id___"]).strip(),
        str(nt_526[0]["value"]["___id___"]).strip(),
        str(nt_526[1]["value"]["___id___"]).strip(),
    ]
    nt_482[2]["value"]["como_llegar"] = (
        '<a href="https://evil.example/phish/@-19.04,-65.25">Evil</a>'
    )
    nt_526[0]["value"]["como_llegar"] = (
        '<a href="javascript:alert(1)//@-16.5,-68.1">XSS</a>'
    )
    nt_526[1]["value"]["como_llegar"] = (
        '<a href="https://evil.example\\@www.google.com/maps/@-16.5,-68.1">AuthConf</a>'
    )
    nt_482_path.write_text(json.dumps(nt_482, indent=2) + "\n", encoding="utf-8")
    nt_526_path.write_text(json.dumps(nt_526, indent=2) + "\n", encoding="utf-8")

    proc = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_copy),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert proc.returncode == 0, _combined_output(proc)

    _, rows = read_csv_strict(out_dir / "datasets" / "directorio_atencion.csv")
    by_id = {r["oficina_id"]: r for r in rows}
    for oid in evil_ids:
        row = by_id[oid]
        assert row["google_maps_url"] == "", f"Evil URL leaked for oficina_id={oid}"
        assert row["lat"] == "", f"Evil lat leaked for oficina_id={oid}: {row['lat']!r}"
        assert row["lon"] == "", f"Evil lon leaked for oficina_id={oid}: {row['lon']!r}"

    # Verify the 3 legitimate schemeless 0x...!... offices retain their coordinates
    for live_0x_id in ("8", "9", "18"):
        live_row = by_id[live_0x_id]
        assert live_row["google_maps_url"] == ""
        assert live_row["lat"] != "" and live_row["lon"] != ""

    # 2. Overwriting an existing-coord row in ninja_table_329.json with evil.example fails
    #    integrity (coords=88 != 89) rather than accepting attacker coordinates!
    raw_329 = _copy_raw_snapshot(tmp_path / "raw_a5_03_329")
    nt_329_path = raw_329 / "tier2_ninja_tables" / "ninja_table_329.json"
    nt_329 = load_json(nt_329_path)
    nt_329[0]["value"]["como_llegar"] = (
        '<a href="https://evil.example/phish/@-19.04,-65.25">Evil</a>'
    )
    nt_329_path.write_text(json.dumps(nt_329, indent=2) + "\n", encoding="utf-8")
    out_329 = tmp_path / "out_a5_03_329"
    proc_329 = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(raw_329),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_329),
        ]
    )
    err_329 = _assert_clean_cli_error(proc_329)
    assert "coords=88 (expected 89)" in err_329
    assert not out_329.exists()


# ---------------------------------------------------------------------------
# B5-01: build-odkn rejects whitespace-only rule_ref on 1:0, target_code on
#        1:1/N:1, and whitespace-only required classification/dataset cells
# ---------------------------------------------------------------------------


@pytest.mark.tier5
@pytest.mark.parametrize(
    ("label", "rel_csv", "bad_row"),
    [
        (
            "cw_1_0_whitespace_rule_ref",
            "crosswalks/obs_departamentos_a_ine_dpa.csv",
            "BAD_WHITESPACE_RULE,,2013-01-01,,1:0,   ",
        ),
        (
            "cw_1_1_whitespace_target",
            "crosswalks/obs_departamentos_a_ine_dpa.csv",
            "BAD_WHITESPACE_TGT,   ,2013-01-01,,1:1,",
        ),
        (
            "cw_N_1_whitespace_target",
            "crosswalks/obs_departamentos_a_ine_dpa.csv",
            "BAD_WHITESPACE_N1,   ,2013-01-01,,N:1,",
        ),
        (
            "cw_whitespace_source",
            "crosswalks/obs_departamentos_a_ine_dpa.csv",
            "   ,01,2013-01-01,,1:1,",
        ),
        (
            "cls_whitespace_code",
            "classifications/cargos_tcp.csv",
            "   ,Label,,2022-01-01,,",
        ),
        (
            "cls_whitespace_label",
            "classifications/cargos_tcp.csv",
            "TCP_TEST,   ,,2022-01-01,,",
        ),
        (
            "ds_whitespace_required",
            "datasets/personal_tcp.csv",
            "2022,   ,TCP_01,Mujeres,SEXO:F,1,test",
        ),
    ],
)
def test_t5_build_odkn_rejects_whitespace_only_crosswalk_and_required_cells(
    tmp_path: Path, label: str, rel_csv: str, bad_row: str
) -> None:
    """B5-01: Whitespace-only rule_ref/target_code/required cells fail pre-staging cleanly."""
    proc_copy = _copy_processed_snapshot(tmp_path / f"proc_b5_01_{label}")
    csv_path = proc_copy / rel_csv
    with csv_path.open("a", encoding="utf-8", newline="") as fh:
        fh.write(bad_row + "\n")

    odkn_target = tmp_path / f"odkn_b5_01_{label}"
    odkn_target.mkdir()
    sentinel = odkn_target / "sentinel.txt"
    sentinel.write_text("KEEP_B5_01\n", encoding="utf-8")

    proc = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(proc_copy),
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(odkn_target),
        ]
    )
    _assert_clean_cli_error(proc)
    assert [p.name for p in odkn_target.iterdir()] == ["sentinel.txt"]
    assert sentinel.read_text(encoding="utf-8") == "KEEP_B5_01\n"




