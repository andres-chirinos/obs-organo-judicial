"""Single-source-of-truth CSV/Parquet writers (UTF-8 no-BOM LF) and DataMesh reference loader."""

from __future__ import annotations

import csv
import io
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from obs_oj.http import atomic_write_bytes, sha256_bytes, sha256_file
from obs_oj.transform.text import clean_text, strip_accents

_INT64_MIN = -(1 << 63)
_INT64_MAX = (1 << 63) - 1


def assert_tree_confined(root: Path, label: str) -> None:
    """Verify every reachable entry under root stays confined to root.resolve().

    Follows regular and intra-root symlinked directories with cycle-safe (st_dev, st_ino)
    tracking so directory symlink indirection cannot hide escaping symlinks.
    """
    root_resolved = root.resolve()
    root_stat = os.stat(root_resolved)
    visited: set[tuple[int, int]] = {(root_stat.st_dev, root_stat.st_ino)}

    def _walk(current: Path) -> None:
        with os.scandir(current) as it:
            for entry in it:
                entry_path = Path(entry.path)
                try:
                    resolved = entry_path.resolve()
                except (OSError, RuntimeError) as exc:
                    raise ValueError(
                        f"{label} entry could not be resolved: {entry_path}: {exc}"
                    ) from exc
                if not resolved.is_relative_to(root_resolved):
                    rel = entry_path.relative_to(root).as_posix()
                    raise ValueError(f"{label} entry escapes root directory: {rel!r}")
                if entry.is_symlink() and not resolved.exists():
                    continue
                if resolved.is_dir():
                    st = os.stat(resolved)
                    key = (st.st_dev, st.st_ino)
                    if key not in visited:
                        visited.add(key)
                        _walk(entry_path)

    _walk(root)


@dataclass(frozen=True)
class WrittenTableMeta:
    """Provenance and parity summary for a written CSV + Parquet table pair."""

    kind: str  # "dataset" | "classification" | "crosswalk"
    name: str
    csv_path: Path
    parquet_path: Path
    rows: int
    columns: tuple[str, ...]
    csv_sha256: str
    parquet_sha256: str

    def to_inventory_dict(self, base_dir: Path) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "name": self.name,
            "csv_path": self.csv_path.resolve().relative_to(base_dir.resolve()).as_posix(),
            "parquet_path": self.parquet_path.resolve().relative_to(base_dir.resolve()).as_posix(),
            "rows": self.rows,
            "columns": list(self.columns),
            "csv_sha256": self.csv_sha256,
            "parquet_sha256": self.parquet_sha256,
        }


def _format_csv_cell(value: Any, dtype: pa.DataType) -> str:
    if value is None:
        return ""
    if pa.types.is_boolean(dtype):
        return "true" if bool(value) else "false"
    if pa.types.is_integer(dtype):
        if isinstance(value, bool):
            raise TypeError(f"Boolean passed to integer column: {value!r}")
        if isinstance(value, float) and not value.is_integer():
            raise ValueError(f"Non-integer float passed to integer column: {value!r}")
        int_val = int(value)
        if not (_INT64_MIN <= int_val <= _INT64_MAX):
            raise ValueError(
                f"Integer value {int_val} out of signed 64-bit BIGINT range"
            )
        return str(int_val)
    if pa.types.is_floating(dtype):
        return str(float(value))
    return str(value)


def _coerce_arrow_cell(value: Any, dtype: pa.DataType) -> Any:
    if value is None:
        return None
    if pa.types.is_string(dtype):
        return str(value)
    if value == "":
        return None
    if pa.types.is_boolean(dtype):
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            low = value.strip().lower()
            if low in ("true", "1"):
                return True
            if low in ("false", "0"):
                return False
        raise ValueError(f"Cannot coerce {value!r} to bool")
    if pa.types.is_integer(dtype):
        if isinstance(value, bool):
            raise TypeError(f"Boolean passed to integer column: {value!r}")
        if isinstance(value, float) and not value.is_integer():
            raise ValueError(f"Non-integer float passed to integer column: {value!r}")
        int_val = int(value)
        if not (_INT64_MIN <= int_val <= _INT64_MAX):
            raise ValueError(
                f"Integer value {int_val} out of signed 64-bit BIGINT range"
            )
        return int_val
    if pa.types.is_floating(dtype):
        return float(value)
    return value


def write_csv_and_parquet(
    *,
    kind: str,
    name: str,
    csv_path: Path,
    parquet_path: Path,
    rows: list[dict[str, Any]],
    schema: pa.Schema,
) -> WrittenTableMeta:
    """Write a table atomically to UTF-8 no-BOM LF CSV and exact-parity Parquet mirror."""
    col_names = list(schema.names)
    col_types = [schema.field(i).type for i in range(len(schema))]

    # 1. Serialize CSV strictly UTF-8 no-BOM with LF (\n) line endings.
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(col_names)

    field_limit = csv.field_size_limit()
    pydict: dict[str, list[Any]] = {c: [] for c in col_names}
    for idx, row in enumerate(rows):
        csv_row: list[str] = []
        for col, dtype in zip(col_names, col_types, strict=True):
            if col not in row:
                raise ValueError(f"{name} row {idx} missing required column {col!r}")
            raw_val = row[col]
            csv_cell = _format_csv_cell(raw_val, dtype)
            if "\r" in csv_cell:
                raise ValueError(f"{name} row {idx} col {col!r} contains CR byte")
            if "\x00" in csv_cell:
                raise ValueError(f"{name} row {idx} col {col!r} contains NUL byte")
            if len(csv_cell) > field_limit:
                raise ValueError(
                    f"{name} row {idx} col {col!r} length {len(csv_cell)} exceeds "
                    f"CSV field size limit ({field_limit})"
                )
            csv_row.append(csv_cell)
            pydict[col].append(_coerce_arrow_cell(raw_val, dtype))
        writer.writerow(csv_row)

    csv_bytes = buf.getvalue().encode("utf-8")
    if csv_bytes.startswith(b"\xef\xbb\xbf"):
        raise ValueError(f"BOM detected in {csv_path}")
    if b"\r" in csv_bytes:
        raise ValueError(f"CR byte detected in {csv_path}")
    if b"\x00" in csv_bytes:
        raise ValueError(f"NUL byte detected in {csv_path}")

    atomic_write_bytes(csv_path, csv_bytes)
    csv_digest = sha256_bytes(csv_bytes)

    # 2. Write exact-parity Parquet mirror atomically.
    try:
        table = pa.Table.from_pydict(pydict, schema=schema)
    except (OverflowError, pa.ArrowInvalid) as exc:
        raise ValueError(f"Failed to build Parquet table for {name}: {exc}") from exc
    if table.num_rows != len(rows) or table.schema.names != col_names:
        raise ValueError(f"CSV/Parquet parity mismatch for {name}")

    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_pq = parquet_path.with_name(f"{parquet_path.name}.tmp")
    try:
        pq.write_table(table, tmp_pq, compression="snappy", version="2.6")
        os.replace(tmp_pq, parquet_path)
    except BaseException:
        if tmp_pq.exists():
            tmp_pq.unlink(missing_ok=True)
        raise

    pq_digest = sha256_file(parquet_path)

    return WrittenTableMeta(
        kind=kind,
        name=name,
        csv_path=csv_path,
        parquet_path=parquet_path,
        rows=len(rows),
        columns=tuple(col_names),
        csv_sha256=csv_digest,
        parquet_sha256=pq_digest,
    )


@dataclass(frozen=True)
class ReferenceData:
    """In-memory index of pinned Bolivian DataMesh reference snapshots (ine-dpa + obscd)."""

    dept_by_code: dict[str, str]
    dept_alias_to_code: dict[str, str]
    muni_by_code: dict[str, dict[str, str]]
    muni_unique_alias_to_code: dict[str, str]
    muni_ambiguous_aliases: frozenset[str]
    muni_dept_alias_to_code: dict[tuple[str, str], str]
    obscd_delitos: frozenset[str]
    obscd_demografia: frozenset[str]
    obscd_territorios: frozenset[str]

    def resolve_department(self, raw_name: str) -> str:
        """Resolve a Bolivian department name/variant to 2-digit INE code ('01'..'09') or ''."""
        key = strip_accents(clean_text(raw_name, prevent_formula=False))
        return self.dept_alias_to_code.get(key, "")


def _read_ref_csv(
    path: Path,
    required_cols: tuple[str, ...] = (),
    *,
    ref_root: Path | None = None,
) -> list[dict[str, str]]:
    if ref_root is not None and not path.resolve().is_relative_to(ref_root):
        raise ValueError(f"Reference CSV escapes reference directory: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"Missing reference CSV: {path}")
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            if not reader.fieldnames:
                raise ValueError(f"Reference CSV has empty or missing header: {path}")
            missing = [col for col in required_cols if col not in reader.fieldnames]
            if missing:
                raise ValueError(
                    f"Reference CSV {path} missing required column(s): {missing}"
                )
            rows: list[dict[str, str]] = []
            for line_no, row in enumerate(reader, start=2):
                if None in row:
                    raise ValueError(
                        f"Reference CSV {path} line {line_no} has extra columns"
                    )
                for col in required_cols:
                    if row.get(col) is None:
                        raise ValueError(
                            f"Reference CSV {path} line {line_no} is truncated "
                            f"(missing value for {col!r})"
                        )
                rows.append({k: (v if v is not None else "") for k, v in row.items()})
            return rows
    except (csv.Error, UnicodeDecodeError) as exc:
        raise ValueError(f"Malformed reference CSV {path}: {exc}") from exc


def load_reference_data(ref_dir: Path) -> ReferenceData:
    """Load all 8 pinned reference CSVs from data/reference/ strictly offline."""
    assert_tree_confined(ref_dir, "Reference snapshot")
    ref_root = ref_dir.resolve()
    ine_dir = ref_dir / "ine_dpa"
    obscd_dir = ref_dir / "obscd"

    dept_rows = _read_ref_csv(
        ine_dir / "departamentos.csv",
        required_cols=("codigo_ine", "departamento"),
        ref_root=ref_root,
    )
    dept_by_code: dict[str, str] = {}
    dept_alias_to_code: dict[str, str] = {}
    for row in dept_rows:
        code = row["codigo_ine"].strip()
        name = clean_text(row["departamento"], prevent_formula=False)
        sigla = clean_text(row.get("sigla", ""), prevent_formula=False)
        dept_by_code[code] = name
        dept_alias_to_code[strip_accents(name)] = code
        if sigla:
            dept_alias_to_code[strip_accents(sigla)] = code

    for row in _read_ref_csv(
        ine_dir / "nombres_a_ine.csv",
        required_cols=("source_code", "target_code"),
        ref_root=ref_root,
    ):
        src = strip_accents(clean_text(row["source_code"], prevent_formula=False))
        tgt = row["target_code"].strip()
        if src and tgt in dept_by_code:
            dept_alias_to_code[src] = tgt

    muni_rows = _read_ref_csv(
        ine_dir / "municipios.csv",
        required_cols=("codigo_ine", "codigo_departamento", "municipio", "departamento"),
        ref_root=ref_root,
    )
    muni_by_code: dict[str, dict[str, str]] = {}
    alias_candidates: dict[str, set[str]] = {}
    muni_dept_alias_to_code: dict[tuple[str, str], str] = {}

    for row in muni_rows:
        code = row["codigo_ine"].strip()
        dept_code = row["codigo_departamento"].strip()
        muni_name = clean_text(row["municipio"], prevent_formula=False)
        alias = clean_text(row.get("alias", ""), prevent_formula=False)
        muni_by_code[code] = {
            "codigo_ine": code,
            "municipio": muni_name,
            "alias": alias,
            "codigo_departamento": dept_code,
            "departamento": clean_text(row["departamento"], prevent_formula=False),
        }
        for candidate in (muni_name, alias):
            norm = strip_accents(candidate)
            if norm:
                alias_candidates.setdefault(norm, set()).add(code)
                muni_dept_alias_to_code[(dept_code, norm)] = code

    for row in _read_ref_csv(
        ine_dir / "municipios_a_ine.csv",
        required_cols=("source_code", "target_code"),
        ref_root=ref_root,
    ):
        src = strip_accents(clean_text(row["source_code"], prevent_formula=False))
        tgt = row["target_code"].strip()
        if src and tgt in muni_by_code:
            alias_candidates.setdefault(src, set()).add(tgt)
            dept_code = muni_by_code[tgt]["codigo_departamento"]
            muni_dept_alias_to_code[(dept_code, src)] = tgt

    muni_unique_alias_to_code: dict[str, str] = {}
    muni_ambiguous: set[str] = set()
    for norm, codes in alias_candidates.items():
        if len(codes) == 1:
            muni_unique_alias_to_code[norm] = next(iter(codes))
        else:
            muni_ambiguous.add(norm)

    obscd_delitos = frozenset(
        row["delito_concepto_id"].strip()
        for row in _read_ref_csv(
            obscd_dir / "dim_delitos.csv",
            required_cols=("delito_concepto_id",),
            ref_root=ref_root,
        )
        if row["delito_concepto_id"].strip()
    )
    obscd_demografia = frozenset(
        row["demografia_concepto_id"].strip()
        for row in _read_ref_csv(
            obscd_dir / "dim_demografia.csv",
            required_cols=("demografia_concepto_id",),
            ref_root=ref_root,
        )
        if row["demografia_concepto_id"].strip()
    )
    obscd_territorios = frozenset(
        row["territorio_id"].strip()
        for row in _read_ref_csv(
            obscd_dir / "dim_territorios.csv",
            required_cols=("territorio_id",),
            ref_root=ref_root,
        )
        if row["territorio_id"].strip()
    )

    return ReferenceData(
        dept_by_code=dept_by_code,
        dept_alias_to_code=dept_alias_to_code,
        muni_by_code=muni_by_code,
        muni_unique_alias_to_code=muni_unique_alias_to_code,
        muni_ambiguous_aliases=frozenset(muni_ambiguous),
        muni_dept_alias_to_code=muni_dept_alias_to_code,
        obscd_delitos=obscd_delitos,
        obscd_demografia=obscd_demografia,
        obscd_territorios=obscd_territorios,
    )
