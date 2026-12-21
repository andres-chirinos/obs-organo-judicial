"""Build-time ODKN bundle compiler, DuckDB computation exporter, and local explorer server."""

from __future__ import annotations

import argparse
import csv
import errno
import functools
import json
import math
import os
import re
import sys
import threading
from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import duckdb
import yaml

_CHDIR_LOCK = threading.Lock()

FORBIDDEN_SQL_RE = re.compile(
    r"\b("
    r"PRAGMA|SET|RESET|COPY|ATTACH|DETACH|CREATE|DROP|INSERT|UPDATE|DELETE|ALTER|INSTALL|LOAD|"
    r"EXPORT|IMPORT|CALL|TRUNCATE|MERGE|VACUUM|CHECKPOINT|USE"
    r")\b",
    re.IGNORECASE,
)

_READONLY_SQL_START_RE = re.compile(r"^(?:SELECT|WITH)\b", re.IGNORECASE)
_DOLLAR_QUOTE_RE = re.compile(
    r"\$(?:[A-Za-z_\x80-\U0010ffff][A-Za-z0-9_\x80-\U0010ffff]*)?\$"
)

_SQL_FENCE_RE = re.compile(r"```sql\s*\n(.*?)\n```", re.DOTALL | re.IGNORECASE)
_RESOURCE_REF_RE = re.compile(r"^/([^/]+)/datapackage\.yaml#([^/]+)/.+$")

_CANONICAL_COMPUTATION_ORDER: tuple[str, ...] = (
    "reconciliar_feminicidios_ley348",
    "indicadores_por_departamento_ine_dpa",
    "comparar_delitos_obs_vs_obscd",
    "densidad_servicios_atencion_vs_denuncias",
)

_CONCEPT_FOLDERS: tuple[str, ...] = (
    "datasets",
    "classifications",
    "crosswalks",
    "variables",
    "concepts",
    "metrics",
    "rules",
    "computations",
)

_DATA_FOLDERS: tuple[str, ...] = (
    "datasets",
    "classifications",
    "crosswalks",
)


def _json_safe(value: Any) -> Any:
    """Convert Python/DuckDB/YAML values into strict JSON-serializable primitives."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            return None
        if value == value.to_integral_value():
            return int(value)
        as_float = float(value)
        return as_float if math.isfinite(as_float) else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return str(value)


def _write_json_strict(path: Path, payload: Any) -> None:
    """Write deterministic UTF-8 no-BOM LF JSON disallowing NaN/Infinity."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    path.write_bytes(text.encode("utf-8"))


def _parse_markdown_doc(md_path: Path) -> tuple[dict[str, Any], str]:
    """Parse YAML frontmatter and Markdown body from a Layer-1 ODKN document."""
    raw = md_path.read_text(encoding="utf-8")
    if not raw.startswith("---\n"):
        raise ValueError(f"Missing YAML frontmatter delimiter in {md_path}")
    end_idx = raw.find("\n---\n", 4)
    if end_idx == -1:
        if raw.endswith("\n---"):
            fm_text = raw[4:-4]
            body = ""
        else:
            raise ValueError(f"Unterminated YAML frontmatter in {md_path}")
    else:
        fm_text = raw[4:end_idx]
        body = raw[end_idx + 5 :]
    parsed = yaml.safe_load(fm_text)
    if not isinstance(parsed, dict):
        raise ValueError(f"Frontmatter in {md_path} must be a YAML mapping")
    return _json_safe(parsed), body.strip()


def _resolve_generated_at(repo_root: Path) -> str:
    """Resolve deterministic generated_at timestamp from odkn/index.md when present."""
    index_md = repo_root / "odkn" / "index.md"
    if index_md.is_file():
        fm, _ = _parse_markdown_doc(index_md)
        generated = fm.get("generated")
        if isinstance(generated, dict) and isinstance(generated.get("at"), str):
            return generated["at"]
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_sql_ident_char(ch: str) -> bool:
    return ch.isalnum() or ch in ("_", "$") or ord(ch) >= 0x80


def _split_sql_statements(sql: str) -> list[str]:
    """Split SQL into comment-stripped top-level statements, respecting quotes and comments."""
    statements: list[str] = []
    buf: list[str] = []
    i = 0
    n = len(sql)
    in_single = False
    in_escape_single = False
    in_double = False
    in_backtick = False
    dollar_tag: str | None = None
    block_comment_depth = 0

    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""

        if block_comment_depth > 0:
            if ch == "/" and nxt == "*":
                block_comment_depth += 1
                i += 2
            elif ch == "*" and nxt == "/":
                block_comment_depth -= 1
                i += 2
            else:
                i += 1
            continue

        if dollar_tag is not None:
            if sql.startswith(dollar_tag, i):
                buf.append(dollar_tag)
                i += len(dollar_tag)
                dollar_tag = None
            else:
                buf.append(ch)
                i += 1
            continue

        if in_escape_single:
            if ch == "\\":
                buf.append(ch)
                if i + 1 < n:
                    buf.append(nxt)
                    i += 2
                else:
                    i += 1
                continue
            buf.append(ch)
            if ch == "'" and nxt == "'":
                buf.append(nxt)
                i += 2
                continue
            if ch == "'":
                in_escape_single = False
            i += 1
            continue

        if in_single:
            buf.append(ch)
            if ch == "'" and nxt == "'":
                buf.append(nxt)
                i += 2
                continue
            if ch == "'":
                in_single = False
            i += 1
            continue

        if in_double:
            buf.append(ch)
            if ch == '"' and nxt == '"':
                buf.append(nxt)
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue

        if in_backtick:
            buf.append(ch)
            if ch == "`" and nxt == "`":
                buf.append(nxt)
                i += 2
                continue
            if ch == "`":
                in_backtick = False
            i += 1
            continue

        if ch == "-" and nxt == "-":
            buf.append(" ")
            i += 2
            while i < n and sql[i] not in ("\n", "\r"):
                i += 1
            continue

        if ch == "/" and nxt == "*":
            buf.append(" ")
            block_comment_depth = 1
            i += 2
            continue

        if ch == "$" and (i == 0 or not _is_sql_ident_char(sql[i - 1])):
            dollar_match = _DOLLAR_QUOTE_RE.match(sql, i)
            if dollar_match is not None:
                dollar_tag = dollar_match.group(0)
                buf.append(dollar_tag)
                i += len(dollar_tag)
                continue

        if ch in ("E", "e") and nxt == "'" and (i == 0 or not _is_sql_ident_char(sql[i - 1])):
            in_escape_single = True
            buf.append(ch)
            buf.append(nxt)
            i += 2
            continue

        if ch == "'":
            in_single = True
            buf.append(ch)
            i += 1
            continue

        if ch == '"':
            in_double = True
            buf.append(ch)
            i += 1
            continue

        if ch == "`":
            in_backtick = True
            buf.append(ch)
            i += 1
            continue

        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue

        buf.append(ch)
        i += 1

    if (
        in_single
        or in_escape_single
        or in_double
        or in_backtick
        or dollar_tag is not None
        or block_comment_depth > 0
    ):
        raise ValueError("Unterminated SQL string or comment")

    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


def _validate_duckdb_single_select(
    sql: str,
    md_path: Path,
    con: duckdb.DuckDBPyConnection | None = None,
) -> None:
    """Validate via DuckDB's native C++ parser that SQL is a single SELECT statement."""
    own_con = con is None
    active_con = duckdb.connect(":memory:") if own_con else con
    assert active_con is not None
    try:
        try:
            parsed_statements = active_con.extract_statements(sql)
        except duckdb.Error as exc:
            raise ValueError(f"Invalid SQL syntax in {md_path}: {exc}") from exc
        if len(parsed_statements) != 1:
            raise ValueError(
                f"Forbidden SQL: DuckDB parser extracted {len(parsed_statements)} "
                f"statements in {md_path}"
            )
        stmt_type = parsed_statements[0].type
        if stmt_type != duckdb.StatementType.SELECT:
            raise ValueError(
                f"Forbidden SQL: statement type '{stmt_type}' is not allowed in {md_path}"
            )
    finally:
        if own_con:
            active_con.close()


def _extract_single_sql(
    md_path: Path,
    body: str,
    *,
    con: duckdb.DuckDBPyConnection | None = None,
) -> str:
    """Extract and validate a single read-only SQL fence from an Attested Computation."""
    matches = _SQL_FENCE_RE.findall(body)
    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly 1 SQL fence in {md_path}, found {len(matches)}"
        )
    sql = matches[0].strip()
    if not sql:
        raise ValueError(f"Empty SQL fence in {md_path}")
    statements = _split_sql_statements(sql)
    if not statements:
        raise ValueError(f"Empty SQL fence in {md_path}")
    if len(statements) > 1:
        raise ValueError(
            f"Forbidden SQL: multiple statements ({len(statements)}) "
            f"are not allowed in {md_path}"
        )
    forbidden = FORBIDDEN_SQL_RE.search(statements[0])
    if forbidden is not None:
        raise ValueError(
            f"Forbidden SQL statement '{forbidden.group(0)}' detected in {md_path}"
        )
    if _READONLY_SQL_START_RE.match(statements[0]) is None:
        raise ValueError(
            f"Forbidden SQL: statement must start with SELECT or WITH in {md_path}"
        )
    _validate_duckdb_single_select(sql, md_path, con=con)
    return sql


def _computation_sort_key(md_path: Path) -> tuple[int, str]:
    slug = md_path.stem
    try:
        idx = _CANONICAL_COMPUTATION_ORDER.index(slug)
    except ValueError:
        idx = len(_CANONICAL_COMPUTATION_ORDER)
    return (idx, slug)


def export_computations(repo_root: Path, out_dir: Path) -> dict[str, Any]:
    """Execute all ODKN DuckDB Attested Computations and write JSON + CSV artifacts."""
    resolved_root = repo_root.resolve()
    if not resolved_root.is_dir():
        raise FileNotFoundError(f"Repository root directory not found: {resolved_root}")
    comp_dir = resolved_root / "odkn" / "computations"
    if not comp_dir.is_dir():
        raise FileNotFoundError(f"ODKN computations directory not found: {comp_dir}")

    md_files = sorted(
        (p for p in comp_dir.glob("*.md") if p.name != "index.md"),
        key=_computation_sort_key,
    )
    if not md_files:
        raise ValueError(f"No Attested Computation Markdown files found in {comp_dir}")

    resolved_out = out_dir.resolve()
    csv_out_dir = resolved_out / "computations"
    csv_out_dir.mkdir(parents=True, exist_ok=True)

    computations_payload: list[dict[str, Any]] = []
    written_slugs: set[str] = set()

    with _CHDIR_LOCK:
        prev_cwd = Path.cwd()
        os.chdir(resolved_root)
        con: duckdb.DuckDBPyConnection | None = None
        try:
            con = duckdb.connect(":memory:")
            for md_path in md_files:
                fm, body = _parse_markdown_doc(md_path)
                if fm.get("type") != "Attested Computation":
                    raise ValueError(
                        f"Expected type 'Attested Computation' in {md_path}, "
                        f"got {fm.get('type')!r}"
                    )
                sql = _extract_single_sql(md_path, body, con=con)
                slug = md_path.stem

                rel = con.sql(sql)
                col_names = list(rel.columns)
                col_types = [str(dtype) for dtype in rel.dtypes]
                raw_rows = rel.fetchall()

                columns = [
                    {"name": name, "type": col_type}
                    for name, col_type in zip(col_names, col_types, strict=True)
                ]
                rows: list[dict[str, Any]] = []
                csv_rows: list[list[str]] = []
                for raw_row in raw_rows:
                    row_dict: dict[str, Any] = {}
                    csv_line: list[str] = []
                    for col_name, raw_val in zip(col_names, raw_row, strict=True):
                        safe_val = _json_safe(raw_val)
                        row_dict[col_name] = safe_val
                        if safe_val is None:
                            csv_line.append("")
                        elif isinstance(safe_val, bool):
                            csv_line.append("true" if safe_val else "false")
                        else:
                            csv_line.append(str(safe_val))
                    rows.append(row_dict)
                    csv_rows.append(csv_line)

                csv_path = csv_out_dir / f"{slug}.csv"
                with csv_path.open("w", encoding="utf-8", newline="") as fh:
                    writer = csv.writer(fh, lineterminator="\n")
                    writer.writerow(col_names)
                    writer.writerows(csv_rows)
                written_slugs.add(slug)

                computations_payload.append(
                    {
                        "slug": slug,
                        "node_id": f"/computations/{slug}.md",
                        "title": str(fm.get("title", slug)),
                        "description": str(fm.get("description", "")),
                        "sql": sql,
                        "csv_path": f"computations/{slug}.csv",
                        "columns": columns,
                        "row_count": len(rows),
                        "rows": rows,
                    }
                )
        finally:
            if con is not None:
                con.close()
            os.chdir(prev_cwd)

    for stale_csv in csv_out_dir.glob("*.csv"):
        if stale_csv.stem not in written_slugs:
            stale_csv.unlink()

    payload: dict[str, Any] = {
        "generated_at": _resolve_generated_at(resolved_root),
        "duckdb_version": str(duckdb.__version__),
        "computations": computations_payload,
    }
    _write_json_strict(resolved_out / "computations.json", payload)
    return payload


def _resolve_resource_target(resource_ref: str) -> tuple[str, bool]:
    """Map a Contract-First Variable.resource URI to its Layer-1 dataset node ID."""
    match = _RESOURCE_REF_RE.match(resource_ref.strip())
    if match is not None:
        folder, slug = match.group(1), match.group(2)
        return f"/{folder}/{slug}.md", True
    return resource_ref, resource_ref.startswith("/")


def compile_odkn_bundle(repo_root: Path, out_dir: Path) -> dict[str, Any]:
    """Compile the full ODKN v0.4 bundle (Layer 1, Plane 0, ODCS, L2/L3/drift) into JSON."""
    resolved_root = repo_root.resolve()
    odkn_dir = resolved_root / "odkn"
    if not odkn_dir.is_dir():
        raise FileNotFoundError(f"ODKN directory not found: {odkn_dir}")

    index_fm, index_body = _parse_markdown_doc(odkn_dir / "index.md")
    log_md_path = odkn_dir / "log.md"
    vars_index_path = odkn_dir / "variables" / "index.md"
    x_odkn_root = index_fm.get("x-odkn") if isinstance(index_fm.get("x-odkn"), dict) else {}

    bundle_meta: dict[str, Any] = {
        "okf_version": str(index_fm.get("okf_version", "")),
        "status": str(index_fm.get("status", "")),
        "license": str(index_fm.get("license", "")),
        "base_uri": str(x_odkn_root.get("base_uri", "")),
        "tlp_ceiling": str(x_odkn_root.get("tlp_ceiling", "")),
        "namespaces": _json_safe(x_odkn_root.get("prefixes", {})),
        "index_markdown": index_body,
        "log_markdown": log_md_path.read_text(encoding="utf-8").strip()
        if log_md_path.is_file()
        else "",
        "variables_schema_index_markdown": vars_index_path.read_text(encoding="utf-8").strip()
        if vars_index_path.is_file()
        else "",
    }

    nodes: list[dict[str, Any]] = []
    edges: list[dict[str, Any]] = []
    node_titles: dict[str, str] = {}

    for folder in _CONCEPT_FOLDERS:
        folder_dir = odkn_dir / folder
        if not folder_dir.is_dir():
            continue
        for md_path in sorted(folder_dir.glob("*.md")):
            if md_path.name == "index.md":
                continue
            fm, body = _parse_markdown_doc(md_path)
            slug = md_path.stem
            node_id = f"/{folder}/{slug}.md"
            title = str(fm.get("title", slug))
            node_titles[node_id] = title

            x_odkn = fm.get("x-odkn") if isinstance(fm.get("x-odkn"), dict) else {}
            raw_relations = x_odkn.get("relations") or []
            raw_lineage = x_odkn.get("lineage") or []

            node_relations: list[dict[str, Any]] = []
            for rel in raw_relations:
                if not isinstance(rel, dict):
                    continue
                raw_target = rel.get("path") if rel.get("path") is not None else rel.get("ref")
                target = str(raw_target)
                internal = bool(rel.get("path") and str(rel.get("path")).startswith("/"))
                predicate = str(rel.get("predicate", ""))
                node_relations.append(
                    {
                        "predicate": predicate,
                        "target": target,
                        "internal": internal,
                    }
                )
                edges.append(
                    {
                        "source": node_id,
                        "target": target,
                        "predicate": predicate,
                        "kind": "relation",
                        "internal": internal,
                    }
                )

            node_lineage: list[dict[str, Any]] = []
            for lin in raw_lineage:
                if not isinstance(lin, dict):
                    continue
                raw_target = lin.get("path") if lin.get("path") is not None else lin.get("ref")
                target = str(raw_target)
                internal = bool(lin.get("path") and str(lin.get("path")).startswith("/"))
                relation = str(lin.get("relation", ""))
                node_lineage.append(
                    {
                        "relation": relation,
                        "target": target,
                        "internal": internal,
                    }
                )
                edges.append(
                    {
                        "source": node_id,
                        "target": target,
                        "predicate": relation,
                        "kind": "lineage",
                        "internal": internal,
                    }
                )

            resource_ref = fm.get("resource")
            if isinstance(resource_ref, str) and resource_ref.strip():
                res_target, res_internal = _resolve_resource_target(resource_ref)
                edges.append(
                    {
                        "source": node_id,
                        "target": res_target,
                        "predicate": "odkn:resource",
                        "kind": "resource",
                        "internal": res_internal,
                        "resource_ref": resource_ref,
                    }
                )

            tags = [str(t) for t in (fm.get("tags") or [])]
            nodes.append(
                {
                    "id": node_id,
                    "slug": slug,
                    "type": str(fm.get("type", "")),
                    "folder": folder,
                    "title": title,
                    "description": str(fm.get("description", "")),
                    "status": str(fm.get("status", "")),
                    "tags": tags,
                    "frontmatter": fm,
                    "body_markdown": body,
                    "table_id": slug if folder in _DATA_FOLDERS else None,
                    "relations": node_relations,
                    "lineage": node_lineage,
                }
            )

    datapackages: dict[str, Any] = {}
    schemas: dict[str, Any] = {}
    odcs: dict[str, Any] = {}
    access: dict[str, Any] = {}
    policy: dict[str, Any] = {}
    drift_profiles: dict[str, Any] = {}

    for folder in _DATA_FOLDERS:
        folder_dir = odkn_dir / folder
        dp_path = folder_dir / "datapackage.yaml"
        if dp_path.is_file():
            datapackages[folder] = _json_safe(yaml.safe_load(dp_path.read_text(encoding="utf-8")))

        for schema_path in sorted(folder_dir.glob("*.schema.json")):
            slug = schema_path.name.removesuffix(".schema.json")
            schemas[slug] = json.loads(schema_path.read_text(encoding="utf-8"))

        for odcs_path in sorted(folder_dir.glob("*.odcs.yaml")):
            slug = odcs_path.name.removesuffix(".odcs.yaml")
            odcs[slug] = _json_safe(yaml.safe_load(odcs_path.read_text(encoding="utf-8")))

        access_dir = odkn_dir / ".odkn" / "access" / folder
        if access_dir.is_dir():
            for acc_path in sorted(access_dir.glob("*.access.json")):
                slug = acc_path.name.removesuffix(".access.json")
                access[slug] = json.loads(acc_path.read_text(encoding="utf-8"))

        policy_dir = odkn_dir / ".odkn" / "policy" / folder
        if policy_dir.is_dir():
            for pol_path in sorted(policy_dir.glob("*.policy.json")):
                slug = pol_path.name.removesuffix(".policy.json")
                policy[slug] = json.loads(pol_path.read_text(encoding="utf-8"))

        drift_dir = odkn_dir / ".odkn" / "drift" / folder
        if drift_dir.is_dir():
            for dr_path in sorted(drift_dir.glob("*.json")):
                slug = dr_path.stem
                drift_profiles[slug] = json.loads(dr_path.read_text(encoding="utf-8"))

    drift_run_path = odkn_dir / ".odkn" / "drift" / "_run.json"
    drift_run = (
        json.loads(drift_run_path.read_text(encoding="utf-8"))
        if drift_run_path.is_file()
        else {}
    )

    crosswalk_stats: list[dict[str, Any]] = []
    cw_data_dir = odkn_dir / "crosswalks" / "data"
    if cw_data_dir.is_dir():
        for csv_path in sorted(cw_data_dir.glob("*.csv")):
            slug = csv_path.stem
            c_1_1 = 0
            c_n_1 = 0
            c_1_0 = 0
            total_rows = 0
            rules_set: set[str] = set()
            with csv_path.open("r", encoding="utf-8", newline="") as fh:
                reader = csv.DictReader(fh)
                for row in reader:
                    total_rows += 1
                    card = (row.get("cardinality") or "").strip()
                    if card == "1:1":
                        c_1_1 += 1
                    elif card == "N:1":
                        c_n_1 += 1
                    elif card == "1:0":
                        c_1_0 += 1
                    rule_ref = (row.get("rule_ref") or "").strip()
                    if rule_ref:
                        rules_set.add(rule_ref)
            crosswalk_stats.append(
                {
                    "slug": slug,
                    "title": node_titles.get(f"/crosswalks/{slug}.md", slug),
                    "rows": total_rows,
                    "c_1_1": c_1_1,
                    "c_n_1": c_n_1,
                    "c_1_0": c_1_0,
                    "rules": sorted(rules_set),
                }
            )

    bundle: dict[str, Any] = {
        "bundle_meta": bundle_meta,
        "nodes": nodes,
        "edges": edges,
        "datapackages": datapackages,
        "schemas": dict(sorted(schemas.items())),
        "odcs": dict(sorted(odcs.items())),
        "access": dict(sorted(access.items())),
        "policy": dict(sorted(policy.items())),
        "drift": {
            "_run": drift_run,
            "profiles": dict(sorted(drift_profiles.items())),
        },
        "crosswalk_stats": crosswalk_stats,
    }
    _write_json_strict(out_dir.resolve() / "odkn-bundle.json", bundle)
    return bundle


def _validate_dist_dir(dist_dir: Path) -> Path:
    """Validate that dist_dir exists, is a readable directory, and has a confined index.html."""
    if dist_dir.is_symlink() and not dist_dir.exists():
        raise FileNotFoundError(f"Explorer dist directory is a broken symlink: {dist_dir}")
    if not dist_dir.exists():
        raise FileNotFoundError(
            f"Explorer dist directory not found: {dist_dir}. "
            "Run 'npm --prefix dashboard run build' first."
        )
    if not dist_dir.is_dir():
        raise NotADirectoryError(f"Explorer dist path is not a directory: {dist_dir}")
    resolved = dist_dir.resolve()
    index_path = resolved / "index.html"
    if not index_path.is_file():
        raise FileNotFoundError(
            f"Explorer index.html not found in {resolved}. "
            "Run 'npm --prefix dashboard run build' first."
        )
    try:
        resolved_index = index_path.resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise FileNotFoundError(
            f"Explorer index.html cannot be resolved in {resolved}. "
            "Run 'npm --prefix dashboard run build' first."
        ) from exc
    if not resolved_index.is_relative_to(resolved):
        raise FileNotFoundError(
            f"Explorer index.html escapes dist directory {resolved}. "
            "Run 'npm --prefix dashboard run build' first."
        )
    return resolved


class _ExplorerRequestHandler(SimpleHTTPRequestHandler):
    """Static HTTP handler with deterministic MIME types and cache/security headers."""

    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "application/javascript; charset=utf-8",
        ".mjs": "application/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json; charset=utf-8",
        ".csv": "text/csv; charset=utf-8",
        ".svg": "image/svg+xml",
        ".html": "text/html; charset=utf-8",
        ".wasm": "application/wasm",
    }

    def __init__(self, *args: Any, quiet: bool = False, **kwargs: Any) -> None:
        self._quiet = quiet
        super().__init__(*args, **kwargs)

    def send_head(self) -> Any:
        try:
            root_dir = Path(self.directory).resolve()
            translated = Path(self.translate_path(self.path))
            resolved = translated.resolve()
        except (OSError, RuntimeError, ValueError):
            self.send_error(403, "Forbidden")
            return None
        if not resolved.is_relative_to(root_dir):
            self.send_error(403, "Forbidden")
            return None
        try:
            is_dir = resolved.is_dir()
        except OSError as exc:
            if exc.errno == errno.ENAMETOOLONG:
                self.send_error(404, "File not found")
            else:
                self.send_error(403, "Forbidden")
            return None
        except (RuntimeError, ValueError):
            self.send_error(403, "Forbidden")
            return None
        if is_dir:
            for index_name in ("index.html", "index.htm"):
                index_path = translated / index_name
                try:
                    if index_path.exists() or index_path.is_symlink():
                        resolved_index = index_path.resolve()
                        if not resolved_index.is_relative_to(root_dir):
                            self.send_error(403, "Forbidden")
                            return None
                except (OSError, RuntimeError, ValueError):
                    self.send_error(403, "Forbidden")
                    return None
        return super().send_head()

    def list_directory(self, path: str | os.PathLike[str]) -> None:
        self.send_error(HTTPStatus.NOT_FOUND, "Directory listing disabled")
        return None

    def copyfile(self, source: Any, outputfile: Any) -> None:
        try:
            super().copyfile(source, outputfile)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        if not self._quiet:
            super().log_message(format, *args)


class _ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_explorer_server(
    dist_dir: Path,
    host: str = "127.0.0.1",
    port: int = 4321,
    *,
    quiet: bool = False,
) -> ThreadingHTTPServer:
    """Create a bound stdlib ThreadingHTTPServer serving `dist_dir` without mutating CWD."""
    if not isinstance(host, str) or not host.strip():
        raise ValueError("Host must be a non-empty string.")
    if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
        raise ValueError(f"Port must be an integer between 0 and 65535, got {port!r}")
    resolved_dist = _validate_dist_dir(dist_dir)

    handler_cls = functools.partial(
        _ExplorerRequestHandler,
        directory=str(resolved_dist),
        quiet=quiet,
    )
    return _ReusableThreadingHTTPServer((host.strip(), port), handler_cls)


def serve_explorer(
    dist_dir: Path,
    host: str = "127.0.0.1",
    port: int = 4321,
    *,
    log: Callable[[str], None] = print,
) -> None:
    """Serve the built static explorer (`dashboard/dist/`) locally until interrupted."""
    server = create_explorer_server(dist_dir, host=host, port=port, quiet=False)
    resolved_dist = dist_dir.resolve()
    bound_host, bound_port = server.server_address[:2]
    log(
        f"Serving explorer from {resolved_dist} at http://{bound_host}:{bound_port}/ "
        "(Ctrl+C to stop)"
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log("Stopping explorer server.")
    finally:
        server.server_close()


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m obs_oj.explorer",
        description=(
            "Build-time ODKN explorer tools "
            "(DuckDB computations, bundle compiler, server)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_comp = sub.add_parser(
        "export-computations",
        help="Execute ODKN DuckDB computations and export computations.json + CSVs.",
    )
    p_comp.add_argument("--repo-root", type=Path, default=Path("."))
    p_comp.add_argument("--out-dir", type=Path, required=True)

    p_bundle = sub.add_parser(
        "compile-odkn-bundle",
        help="Compile ODKN Layer 1, Plane 0, ODCS, Layer 2, Layer 3 & drift into odkn-bundle.json.",
    )
    p_bundle.add_argument("--repo-root", type=Path, default=Path("."))
    p_bundle.add_argument("--out-dir", type=Path, required=True)

    p_serve = sub.add_parser(
        "serve",
        help="Serve the built static explorer directory locally.",
    )
    p_serve.add_argument("--dist-dir", type=Path, default=Path("dashboard/dist"))
    p_serve.add_argument("--host", type=str, default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=4321)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_arg_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "export-computations":
            res = export_computations(args.repo_root, args.out_dir)
            counts = ", ".join(f"{c['slug']}={c['row_count']}" for c in res["computations"])
            print(
                f"[explorer] Exported {len(res['computations'])} DuckDB computations ({counts})"
            )
            return 0
        if args.command == "compile-odkn-bundle":
            res = compile_odkn_bundle(args.repo_root, args.out_dir)
            print(
                f"[explorer] Compiled ODKN bundle: {len(res['nodes'])} nodes, "
                f"{len(res['edges'])} edges, {len(res['schemas'])} schemas, "
                f"{len(res['odcs'])} ODCS contracts"
            )
            return 0
        if args.command == "serve":
            serve_explorer(args.dist_dir, host=args.host, port=args.port)
            return 0
    except (OSError, ValueError, duckdb.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
