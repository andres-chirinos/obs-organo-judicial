"""Shared opaque-box test helpers for the obs-organo-judicial E2E suite.

Strictly uses Python stdlib plus pytest, pyyaml, jsonschema, and duckdb.
ZERO imports from ``obs_oj`` or any private implementation module.
ZERO filesystem reads or network calls at module import time.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import os
import posixpath
import re
import subprocess
import unicodedata
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import duckdb
import yaml

# ---------------------------------------------------------------------------
# Canonical Paths & Contract Constants (from PROJECT.md & ORIGINAL_REQUEST.md)
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(
    os.environ.get("OBS_OJ_PROJECT_ROOT", "/home/antigravity/obs-organo-judicial")
).resolve()
RAW_DIR = PROJECT_ROOT / "data" / "raw"
REF_DIR = PROJECT_ROOT / "data" / "reference"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
DATASETS_DIR = PROCESSED_DIR / "datasets"
CLASSIFICATIONS_DIR = PROCESSED_DIR / "classifications"
CROSSWALKS_DIR = PROCESSED_DIR / "crosswalks"
PARQUET_DIR = PROCESSED_DIR / "parquet"
ODKN_DIR = PROJECT_ROOT / "odkn"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

CANONICAL_BASE_URI = "https://andres-chirinos.github.io/obs-organo-judicial/odkn/"
INE_DEPT_CODES: frozenset[str] = frozenset(f"{i:02d}" for i in range(1, 10))

CANONICAL_DATASET_FILES: tuple[str, ...] = (
    "feminicidios_series.csv",
    "huerfanos_feminicidio.csv",
    "feminicidios_microdatos_st.csv",
    "delitos_ley348.csv",
    "infanticidios.csv",
    "acoso_politico.csv",
    "trata_y_trafico.csv",
    "auditorias_juridicas.csv",
    "capacitaciones_eje.csv",
    "personal_tcp.csv",
    "biblioteca_juridica.csv",
    "concurso_sentencias.csv",
    "jurisprudencia_tsj_tcp.csv",
    "publicaciones_dlp.csv",
    "directorio_atencion.csv",
)

CANONICAL_CLASSIFICATION_FILES: tuple[str, ...] = (
    "delitos_genero.csv",
    "estados_causa_judicial.csv",
    "causas_muerte_violenta.csv",
    "relacion_agresor.csv",
    "rangos_etarios.csv",
    "cargos_autoridad_electa.csv",
    "causas_acoso_politico.csv",
    "instituciones_judiciales.csv",
    "cargos_tcp.csv",
    "materias_juridicas.csv",
    "sistemas_ddhh.csv",
)

CANONICAL_CROSSWALK_FILES: tuple[str, ...] = (
    "obs_departamentos_a_ine_dpa.csv",
    "obs_municipios_a_ine_dpa.csv",
    "obs_delitos_a_obscd.csv",
    "obs_ley348_2013_2025_a_2026.csv",
    "obs_relacion_agresor_a_obscd.csv",
    "obs_edad_a_obscd.csv",
    "obs_estados_causa_canonico.csv",
    "obs_causa_muerte_canonico.csv",
)

CANONICAL_DASHBOARD_SLUGS: tuple[str, ...] = (
    "/denuncias-de-feminicidio/",
    "/https-obs-organojudicial-gob-bo-indicadores-acoso-politico/",
    "/indicadores-infanticidio/",
    "/indicadores-acoso-politico/",
    "/trata-y-trafico/",
    "/indicadores-auditorias-juridicas/",
    "/indicadores-capacitaciones-de-la-eje/",
    "/indicadores-personal-tcp-2025/",
)

VALID_RAW_TIERS: frozenset[str] = frozenset(
    {
        "tier1_media",
        "tier1_dashboard",
        "tier1_wdtable",
        "tier1_st_v1",
        "tier2_bj",
        "tier2_sentencias",
        "tier2_jurisprudencia_pdf_index",
        "tier2_dlp",
        "tier2_ninja_tables",
    }
)

BOLIVIA_9_DEPTS: dict[str, dict[str, str]] = {
    "01": {"name": "Chuquisaca", "norm": "chuquisaca"},
    "02": {"name": "La Paz", "norm": "la paz"},
    "03": {"name": "Cochabamba", "norm": "cochabamba"},
    "04": {"name": "Oruro", "norm": "oruro"},
    "05": {"name": "Potosí", "norm": "potosi"},
    "06": {"name": "Tarija", "norm": "tarija"},
    "07": {"name": "Santa Cruz", "norm": "santa cruz"},
    "08": {"name": "Beni", "norm": "beni"},
    "09": {"name": "Pando", "norm": "pando"},
}

BOLIVIA_9_DEPT_NORMS: frozenset[str] = frozenset(v["norm"] for v in BOLIVIA_9_DEPTS.values())

SPAM_RE = re.compile(
    r"fontane\s*casino|aviamasterscasino|kmspico|telegram[^\n]{0,20}porn|"
    r"online\s*casino|casino-de\.com",
    re.IGNORECASE,
)

RESERVED_CURIE_PREFIXES: frozenset[str] = frozenset(
    {"http", "https", "urn", "mailto", "file", "data", "javascript", "ftp"}
)

ST_V1_EXPECTED_COLUMNS: frozenset[str] = frozenset(
    {
        "gestion",
        "delito",
        "sexo_victima",
        "edad_victima",
        "relacion_victima_agresor",
        "numero_hijos",
        "causa_muerte",
        "departamento",
        "municipio",
        "estado_causa",
    }
)

NINJA_TABLE_EXPECTED_IDS: tuple[int, ...] = (
    329,
    331,
    340,
    461,
    464,
    467,
    470,
    473,
    476,
    479,
    482,
    485,
    526,
)

NINJA_TABLE_ANCHOR_COUNTS: dict[int, int] = {
    461: 18,
    467: 16,
    526: 30,
    479: 12,
    482: 8,
    485: 18,
}

CLASSIFICATION_SCHEMA_COLS: list[str] = [
    "code",
    "label",
    "parent_code",
    "valid_from",
    "valid_to",
    "notes",
]

CROSSWALK_REQUIRED_COLS: list[str] = [
    "source_code",
    "target_code",
    "valid_from",
    "valid_to",
    "cardinality",
    "rule_ref",
]

RFC3339_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$"
)
RFC3339_UTC_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$"
)
HEX64_RE = re.compile(r"^[0-9a-f]{64}$")
HEX64_CI_RE = re.compile(r"^[0-9a-fA-F]{64}$")
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
NUMERIC_LITERAL_RE = re.compile(r"^-?\d+(?:\.\d+)?$")
HTML_COMMENT_RE = re.compile(r"<!--[\s\S]*?-->")
YAML11_AMBIGUOUS_BOOLS: frozenset[str] = frozenset({"yes", "no", "on", "off", "y", "n"})


# ---------------------------------------------------------------------------
# Encoding, Hashing & JSON/CSV/Parquet Readers
# ---------------------------------------------------------------------------


def assert_utf8_no_bom_lf(path: Path) -> str:
    """Assert file exists, is non-empty, UTF-8 without BOM, and LF-only.

    Returns the decoded UTF-8 text.
    """
    assert path.is_file(), f"Expected file does not exist: {path}"
    raw = path.read_bytes()
    assert len(raw) > 0, f"File is empty (0 bytes): {path}"
    assert not raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM detected (forbidden): {path}"
    assert b"\r\n" not in raw, f"CRLF line endings detected (forbidden): {path}"
    assert b"\r" not in raw, f"CR line endings detected (forbidden): {path}"
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AssertionError(f"Invalid UTF-8 encoding in {path}: {exc}") from exc


def sha256_file(path: Path) -> str:
    """Compute lowercase 64-char hex SHA-256 digest of a file."""
    assert path.is_file(), f"Cannot hash missing file: {path}"
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_json(path: Path) -> Any:
    """Load and parse a UTF-8 JSON file, asserting existence and valid JSON."""
    assert path.is_file(), f"Expected JSON file does not exist: {path}"
    raw = path.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM detected in JSON: {path}"
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AssertionError(f"Invalid JSON in {path}: {exc}") from exc


def read_csv_rows(
    path: Path, *, strict_encoding: bool = True
) -> tuple[list[str], list[dict[str, str]]]:
    """Read a CSV file returning (fieldnames, rows).

    When ``strict_encoding=True`` (default for ``data/processed/`` and ``odkn/``),
    enforces UTF-8 no-BOM LF, zero NUL bytes, and zero ragged rows.
    When ``strict_encoding=False`` (for upstream ``data/reference/`` snapshots),
    tolerates upstream CRLF while still checking valid UTF-8 and zero ragged rows.
    """
    assert path.is_file(), f"Expected CSV file does not exist: {path}"
    if strict_encoding:
        text = assert_utf8_no_bom_lf(path)
    else:
        raw = path.read_bytes()
        assert len(raw) > 0, f"CSV file is empty: {path}"
        assert not raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM detected in CSV: {path}"
        text = raw.decode("utf-8")

    assert "\x00" not in text, f"NUL byte detected in CSV: {path}"
    reader = csv.DictReader(io.StringIO(text, newline=""))
    fieldnames = list(reader.fieldnames or [])
    assert len(fieldnames) > 0, f"CSV has no header columns: {path}"
    rows: list[dict[str, str]] = []
    for idx, row in enumerate(reader, start=2):
        assert None not in row, f"Ragged CSV row (extra columns) at {path}:{idx}: {row}"
        for k, v in row.items():
            assert v is not None, f"Ragged CSV row (missing column {k!r}) at {path}:{idx}"
        rows.append(row)
    return fieldnames, rows


def read_csv_strict(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    """Alias for ``read_csv_rows(path, strict_encoding=True)``."""
    return read_csv_rows(path, strict_encoding=True)


def parquet_stats(path: Path) -> tuple[int, list[str]]:
    """Return ``(row_count, column_names)`` for a Parquet file using DuckDB."""
    assert path.is_file(), f"Expected Parquet file does not exist: {path}"
    con = duckdb.connect(":memory:")
    try:
        cnt_row = con.execute("SELECT COUNT(*) FROM read_parquet(?)", [str(path)]).fetchone()
        assert cnt_row is not None, f"Failed to count rows in Parquet: {path}"
        row_count = int(cnt_row[0])
        cur = con.execute("SELECT * FROM read_parquet(?) LIMIT 0", [str(path)])
        columns = [desc[0] for desc in (cur.description or [])]
        return row_count, columns
    finally:
        con.close()


def parquet_row_count(path: Path) -> int:
    """Return exact row count for a Parquet file using DuckDB."""
    return parquet_stats(path)[0]


def parquet_columns(path: Path) -> list[str]:
    """Return ordered column names for a Parquet file using DuckDB."""
    return parquet_stats(path)[1]


# ---------------------------------------------------------------------------
# YAML 1.2-Safe Frontmatter Parsing & AST Checks
# ---------------------------------------------------------------------------


class _YAML12UniqueKeyLoader(yaml.SafeLoader):
    """YAML 1.2-leaning SafeLoader that rejects duplicate keys and avoids YAML 1.1 traps."""


# Deep-copy implicit resolvers so yaml.SafeLoader is never mutated globally.
_YAML12UniqueKeyLoader.yaml_implicit_resolvers = {
    ch: [
        (tag, regex)
        for tag, regex in resolvers
        if tag not in ("tag:yaml.org,2002:timestamp", "tag:yaml.org,2002:bool")
    ]
    for ch, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_YAML12_BOOL_RE = re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$")
for _ch in ("t", "T", "f", "F"):
    _YAML12UniqueKeyLoader.yaml_implicit_resolvers.setdefault(_ch, []).append(
        ("tag:yaml.org,2002:bool", _YAML12_BOOL_RE)
    )


def _construct_unique_mapping(
    loader: _YAML12UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError(f"Duplicate YAML mapping key: {key!r}")
        value = loader.construct_object(value_node, deep=deep)
        mapping[key] = value
    return mapping


_YAML12UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def extract_frontmatter_raw(md_path: Path) -> str | None:
    """Return the raw YAML frontmatter substring from a Markdown file, or None."""
    assert md_path.is_file(), f"Markdown file does not exist: {md_path}"
    text = md_path.read_bytes().decode("utf-8")
    if text.startswith("\ufeff"):
        text = text[1:]
    if not (text.startswith("---\n") or text.startswith("---\r\n")):
        return None
    first_nl = text.find("\n")
    rest = text[first_nl + 1 :]
    m = re.search(r"(?m)^---[ \t]*\r?$", rest)
    if not m:
        raise AssertionError(f"Unclosed YAML frontmatter delimiter in {md_path}")
    return rest[: m.start()]


def parse_frontmatter(md_path: Path) -> tuple[dict[str, Any] | None, str, bytes]:
    """Parse YAML frontmatter from ``md_path``.

    Returns ``(frontmatter_dict_or_none, body_text, raw_bytes)``.
    Raises ``AssertionError`` / ``ValueError`` on malformed YAML or duplicate keys.
    """
    assert md_path.is_file(), f"Markdown file does not exist: {md_path}"
    raw_bytes = md_path.read_bytes()
    text = raw_bytes.decode("utf-8")
    if text.startswith("\ufeff"):
        text_no_bom = text[1:]
    else:
        text_no_bom = text

    if not (text_no_bom.startswith("---\n") or text_no_bom.startswith("---\r\n")):
        return None, text_no_bom, raw_bytes

    first_nl = text_no_bom.find("\n")
    rest = text_no_bom[first_nl + 1 :]
    m = re.search(r"(?m)^---[ \t]*\r?$", rest)
    if not m:
        raise AssertionError(f"Unclosed YAML frontmatter delimiter in {md_path}")

    raw_fm = rest[: m.start()]
    body = rest[m.end() :]
    if body.startswith("\r\n"):
        body = body[2:]
    elif body.startswith("\n"):
        body = body[1:]

    parsed = yaml.load(raw_fm, Loader=_YAML12UniqueKeyLoader)
    if parsed is None:
        parsed = {}
    assert isinstance(parsed, dict), f"Frontmatter must be a mapping in {md_path}, got {type(parsed)}"
    return parsed, body, raw_bytes


def find_yaml11_ambiguous_scalars(raw_yaml: str) -> list[str]:
    """Return descriptions of unquoted YAML 1.1 boolean scalars (yes/no/on/off/y/n)."""
    root = yaml.compose(raw_yaml, Loader=yaml.SafeLoader)
    if root is None:
        return []
    findings: list[str] = []

    def _walk(node: yaml.Node, path: str) -> None:
        if isinstance(node, yaml.MappingNode):
            for k_node, v_node in node.value:
                k_str = str(k_node.value) if isinstance(k_node, yaml.ScalarNode) else "?"
                _walk(v_node, f"{path}.{k_str}" if path else k_str)
        elif isinstance(node, yaml.SequenceNode):
            for i, item in enumerate(node.value):
                _walk(item, f"{path}[{i}]")
        elif isinstance(node, yaml.ScalarNode):
            if node.style is None and node.value.lower() in YAML11_AMBIGUOUS_BOOLS:
                findings.append(f"{path}={node.value!r}")

    _walk(root, "")
    return findings


def find_duplicate_yaml_keys(raw_yaml: str) -> list[str]:
    """Return list of duplicate mapping keys detected in ``raw_yaml`` AST."""
    root = yaml.compose(raw_yaml, Loader=yaml.SafeLoader)
    if root is None:
        return []
    duplicates: list[str] = []

    def _walk(node: yaml.Node, path: str) -> None:
        if isinstance(node, yaml.MappingNode):
            seen: set[str] = set()
            for k_node, v_node in node.value:
                k_val = str(k_node.value) if isinstance(k_node, yaml.ScalarNode) else repr(k_node)
                key_path = f"{path}.{k_val}" if path else k_val
                if k_val in seen:
                    duplicates.append(key_path)
                seen.add(k_val)
                _walk(v_node, key_path)
        elif isinstance(node, yaml.SequenceNode):
            for i, item in enumerate(node.value):
                _walk(item, f"{path}[{i}]")

    _walk(root, "")
    return duplicates


def get_top_level_scalar_style(raw_yaml: str, key: str) -> str | None:
    """Return the YAML ScalarNode.style (None, '\"', \"'\", '|', '>') for a top-level key."""
    root = yaml.compose(raw_yaml, Loader=yaml.SafeLoader)
    if not isinstance(root, yaml.MappingNode):
        return None
    for k_node, v_node in root.value:
        if isinstance(k_node, yaml.ScalarNode) and k_node.value == key:
            if isinstance(v_node, yaml.ScalarNode):
                return v_node.style
    return None


# ---------------------------------------------------------------------------
# ODKN Bundle & Concept Discovery Helpers
# ---------------------------------------------------------------------------


def iter_concept_mds(odkn_dir: Path | None = None, subdir: str | None = None) -> Iterator[Path]:
    """Yield all concept ``*.md`` files under ``odkn_dir`` (or ``odkn_dir / subdir``).

    Excludes dot-prefixed directories (``.odkn``, ``.git``), root ``index.md``,
    subdirectory ``index.md``, and ``log.md``.
    """
    base = (odkn_dir or ODKN_DIR).resolve()
    search_root = (base / subdir) if subdir else base
    if not search_root.is_dir():
        return
    for md_path in sorted(search_root.rglob("*.md")):
        rel_parts = md_path.relative_to(base).parts
        if any(part.startswith(".") for part in rel_parts):
            continue
        if md_path.name in ("index.md", "log.md"):
            continue
        yield md_path


def load_all_concepts(odkn_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Load all Layer 1 concept Markdown files into a dict keyed by ``concept_id``."""
    base = (odkn_dir or ODKN_DIR).resolve()
    assert base.is_dir(), f"ODKN bundle directory does not exist: {base}"
    concepts: dict[str, dict[str, Any]] = {}
    for md_path in iter_concept_mds(base):
        rel = md_path.relative_to(base).as_posix()
        concept_id = rel[:-3]  # strip .md
        fm, body, raw = parse_frontmatter(md_path)
        concepts[concept_id] = {
            "concept_id": concept_id,
            "path": md_path,
            "rel_path": rel,
            "frontmatter": fm,
            "body": body,
            "raw": raw,
        }
    return concepts


def resolve_odkn_local_path(
    odkn_dir: Path,
    source_file: Path | str,
    raw_path: str,
    *,
    forbid_parent_segments: bool = False,
) -> Path:
    """Resolve an ODKN local path (stripping ``#fragment``) confined within ``odkn_dir``.

    Bundle-confined relative ``..`` segments (e.g. ``../datasets/datapackage.yaml`` from
    ``variables/*.md``) are permitted by default per OKF v0.3 / ODKN ``BundleRelPath``,
    while any path escaping ``odkn_dir`` is unconditionally rejected via ``relative_to(base)``.
    Pass ``forbid_parent_segments=True`` for fields where ``..`` is disallowed outright
    (crosswalk ``rule_ref``, ``datapackage.yaml`` paths, ``odrl_policy_ref.path``,
    and Layer 2 ``tabular-descriptor`` refs).
    """
    assert isinstance(raw_path, str) and raw_path.strip(), f"Empty path reference in {source_file}"
    clean = raw_path.split("#", 1)[0].strip()
    assert clean, f"Empty local path before '#fragment' in {source_file}: {raw_path!r}"
    assert "\\" not in clean, f"Backslash forbidden in ODKN local path ({source_file}): {raw_path!r}"
    assert not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", clean), (
        f"Expected local path, got URL scheme in {source_file}: {raw_path!r}"
    )
    if forbid_parent_segments:
        assert not re.search(r"(^|[/\\])\.\.($|[/\\])", clean), (
            f"Parent directory traversal ('..') forbidden in {source_file}: {raw_path!r}"
        )

    base = odkn_dir.resolve()
    if clean.startswith("/"):
        rel_norm = posixpath.normpath(clean.lstrip("/"))
        candidate = (base / rel_norm).resolve()
    else:
        src = Path(source_file)
        if not src.is_absolute():
            src = base / src
        candidate = (src.parent / clean).resolve()

    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise AssertionError(
            f"Resolved path escapes odkn bundle root ({base}): {raw_path!r} -> {candidate}"
        ) from exc
    return candidate


def iter_xodkn_locators(fm: Mapping[str, Any]) -> Iterator[tuple[str, dict[str, Any]]]:
    """Yield ``(section_name, locator_dict)`` across ``x-odkn`` locator sections."""
    xodkn = fm.get("x-odkn")
    if not isinstance(xodkn, Mapping):
        return
    for section in ("metadata", "contracts", "distributions", "lineage", "relations", "in_series"):
        val = xodkn.get(section)
        if isinstance(val, Mapping):
            yield section, dict(val)
        elif isinstance(val, list):
            for item in val:
                if isinstance(item, Mapping):
                    yield section, dict(item)


_ATX_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_FENCE_OPEN_RE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})(.*)$")


def extract_fenced_sql(md_path: Path, odkn_dir: Path | None = None) -> str:
    """Extract the SQL block under an ATX ``Computation`` heading (H1-H6) per OKF v0.3 §10.3."""
    fm, body, _ = parse_frontmatter(md_path)
    assert fm is not None, f"Missing frontmatter in computation concept: {md_path}"

    base_dir = odkn_dir or ODKN_DIR

    # Check if frontmatter points to an external computation file
    comp_ref = fm.get("computation")
    if isinstance(comp_ref, str) and comp_ref.strip():
        ref_path = resolve_odkn_local_path(base_dir, md_path, comp_ref)
        sql = assert_utf8_no_bom_lf(ref_path).strip()
        assert sql, f"Empty external SQL computation file: {ref_path}"
        return sql

    level: int | None = None
    fence_char: str | None = None
    fence_len = 0
    capturing = False
    captured_lines: list[str] = []
    found_block: str | None = None

    for line in body.splitlines():
        if fence_char is not None:
            close_re = rf"^[ \t]{{0,3}}{re.escape(fence_char)}{{{fence_len},}}[ \t]*$"
            if re.match(close_re, line):
                fence_char = None
                fence_len = 0
                if capturing:
                    found_block = "\n".join(captured_lines).strip()
                    capturing = False
                    break
            elif capturing:
                captured_lines.append(line)
            continue

        f_match = _FENCE_OPEN_RE.match(line)
        if f_match:
            marker = f_match.group(1)
            fence_char = marker[0]
            fence_len = len(marker)
            if level is not None:
                capturing = True
                captured_lines = []
            continue

        h_match = _ATX_HEADING_RE.match(line)
        if h_match:
            depth = len(h_match.group(1))
            title = h_match.group(2).strip().lower()
            if level is not None and depth <= level:
                break
            if level is None and title == "computation":
                level = depth

    assert level is not None, f"Missing ATX 'Computation' heading (H1-H6) in {md_path}"
    assert found_block is not None, (
        f"Missing closed fenced SQL code block under 'Computation' heading in {md_path}"
    )
    assert len(found_block) > 0, f"Empty SQL code block in {md_path}"
    return found_block


# ---------------------------------------------------------------------------
# Security, IPI, Formula-Injection & Text Helpers
# ---------------------------------------------------------------------------


def scan_ipi_text(text: str) -> str:
    """Normative ODKN IPI scanner matching ``odkn/domain/security.py``.

    Returns an error message describing the first finding, or ``""`` if clean.
    """
    for idx, ch in enumerate(text):
        cp = ord(ch)
        if 0xE0000 <= cp <= 0xE007F:
            return f"Invisible Unicode tag U+{cp:05X} at offset {idx}"
        if (0x202A <= cp <= 0x202E) or (0x2066 <= cp <= 0x2069):
            return f"BiDi override/isolate control U+{cp:04X} at offset {idx}"
        if cp in (0x200B, 0x200C, 0x200D, 0xFEFF):
            return f"Zero-width/mid-file BOM character U+{cp:04X} at offset {idx}"
    m = HTML_COMMENT_RE.search(text)
    if m:
        return f"Hidden HTML comment detected at offset {m.start()}: {m.group(0)[:60]!r}"
    return ""


def is_formula_cell(val: str) -> bool:
    """Return True if a CSV cell starts with a spreadsheet formula trigger.

    Matches ``odkn check-crosswalk`` formula-injection rule (``ODKN-W015``):
    triggers on leading ``=``, ``+``, ``@``, ``\\t``, ``\\r``, or leading ``-``
    that is NOT a plain signed numeric literal.
    """
    if not val:
        return False
    first = val[0]
    if first in ("=", "+", "@", "\t", "\r"):
        return True
    if first == "-" and not NUMERIC_LITERAL_RE.match(val):
        return True
    return False


def has_ipi_or_html(val: str) -> bool:
    """Return True if a cell contains invisible/BiDi IPI, C0 controls, or HTML/JS injection."""
    if scan_ipi_text(val):
        return True
    for ch in val:
        cp = ord(ch)
        if cp in (0x200E, 0x200F) or (0x2060 <= cp <= 0x2065):
            return True
        if 0x00 <= cp < 0x20 and ch != "\n":
            return True
    low = val.lower()
    if "<script" in low or "javascript:" in low:
        return True
    return False


def contains_ipi_or_spam(text: str) -> list[str]:
    """Return a list of IPI, HTML prompt-injection, or OBS spam findings (empty if clean)."""
    violations: list[str] = []
    ipi = scan_ipi_text(text)
    if ipi:
        violations.append(f"IPI: {ipi}")
    low = text.lower()
    if "<script" in low:
        violations.append("HTML <script tag detected")
    if "ignore previous instructions" in low:
        violations.append("Prompt-injection phrase detected")
    spam = SPAM_RE.search(text)
    if spam:
        violations.append(f"OBS spam token detected: {spam.group(0)!r}")
    return violations


def norm_text(s: str) -> str:
    """Strip whitespace, remove diacritics (NFKD), collapse spaces, and lowercase."""
    decomposed = unicodedata.normalize("NFKD", str(s).strip())
    ascii_ish = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", ascii_ish).lower().strip()


COUNT_COL_EXCLUDE_TOKENS: tuple[str, ...] = (
    "valor_dim",
    "dimension",
    "valor_cat",
    "_raw",
    "_id",
    "id_",
    "codigo",
    "code",
    "categ",
    "subtip",
    "descrip",
    "materia",
    "etiquet",
    "label",
    "nombre",
    "tipo",
    "sexo",
    "edad",
    "relacion",
    "porc",
    "prop",
    "tasa",
    "pct",
    "ratio",
    "estado",
    "causa",
    "url",
    "fuente",
    "unidad",
    "medida",
)

DEPT_LABEL_EXACT_ALIASES: tuple[str, ...] = (
    "departamento_raw",
    "departamento_nombre",
    "departamento",
    "depto",
    "territorio_raw",
    "territorio",
)

DEPT_CODE_EXCLUDE_TOKENS: tuple[str, ...] = (
    "_ine",
    "_code",
    "_codigo",
    "_id",
    "cod_",
)


def find_col(
    fieldnames: Sequence[str],
    aliases: Sequence[str],
    contains: Sequence[str] = (),
    exclude_contains: Sequence[str] = (),
) -> str | None:
    """Accent/case-insensitive column locator.

    Checks exact normalized matches against ``aliases`` first, then substring
    matches against ``contains`` (skipping columns matching ``exclude_contains``).
    """
    norm_map = {norm_text(col): col for col in fieldnames}
    for alias in aliases:
        key = norm_text(alias)
        if key in norm_map:
            return norm_map[key]
    norm_excludes = [norm_text(ex) for ex in exclude_contains if ex]
    for token in contains:
        ntok = norm_text(token)
        for ncol, orig in norm_map.items():
            ncol_us = re.sub(r"[\s-]+", "_", ncol)
            if any(ex in ncol or ex in ncol_us for ex in norm_excludes):
                continue
            if ntok in ncol:
                return orig
    return None


def find_column(columns: Sequence[str], candidates: Sequence[str]) -> str | None:
    """Alias for ``find_col`` checking exact then token matches."""
    exact = find_col(columns, candidates)
    if exact is not None:
        return exact
    return find_col(columns, (), contains=candidates)


def find_dept_label_col(cols: Sequence[str]) -> str | None:
    """Locate a department label column, prioritizing raw/name aliases and excluding code/ID cols."""
    return find_col(
        cols,
        aliases=DEPT_LABEL_EXACT_ALIASES,
        contains=("depart", "depto", "territor"),
        exclude_contains=DEPT_CODE_EXCLUDE_TOKENS,
    )


def find_count_col(cols: Sequence[str]) -> str | None:
    """Locate the primary integer count column in a statistical CSV.

    Matches ``valor`` strictly on exact equality (never ``valor_dimension``),
    supports EJE count names (``capacitados``/``personas``/``asistentes``), and
    excludes string/dimension/identifier/code/rate columns.
    """
    return find_col(
        cols,
        aliases=(
            "cantidad",
            "casos",
            "valor",
            "total",
            "conteo",
            "count",
            "denuncias",
            "victimas",
            "huerfanos",
            "capacitados",
            "participantes",
            "personas",
            "asistentes",
            "numero",
        ),
        contains=(
            "cantidad",
            "casos",
            "total",
            "conteo",
            "count",
            "denuncias",
            "victimas",
            "huerfan",
            "capacitad",
            "particip",
            "personas",
            "asistentes",
        ),
        exclude_contains=COUNT_COL_EXCLUDE_TOKENS,
    )


def find_count_cols(cols: Sequence[str]) -> list[str]:
    """Locate all integer count columns in a statistical CSV (long or wide format).

    Matches ``valor`` strictly on exact equality (never ``valor_dimension``),
    supports EJE count names (``capacitados``/``personas``/``asistentes``),
    narrows broad entity nouns to plural count stems, and excludes string,
    dimension, identifier, code, label, and rate/percentage columns.
    """
    exact_only = frozenset({"valor"})
    count_tokens = (
        "cantidad",
        "casos",
        "total",
        "conteo",
        "count",
        "denuncias",
        "victimas",
        "huerfan",
        "mujeres",
        "hombres",
        "varones",
        "participantes",
        "capacitados",
        "capacitad",
        "personas",
        "asistentes",
        "disciplinari",
        "penal",
        "auditorias",
        "procesos",
        "juzgados",
        "sentencias",
    )
    matches: list[str] = []
    for c in cols:
        nc = norm_text(c)
        nc_us = re.sub(r"[\s-]+", "_", nc)
        if nc == "id" or any(ex in nc or ex in nc_us for ex in COUNT_COL_EXCLUDE_TOKENS):
            continue
        if nc in exact_only or any(tok in nc for tok in count_tokens):
            matches.append(c)
    return matches


REF_COMMIT_SHA_KEYS: tuple[str, ...] = (
    "commit_sha",
    "commit",
    "ref_sha",
    "git_sha",
    "sha",
)


def get_ref_commit_sha(entry: Mapping[str, Any], manifest: Any = None) -> str | None:
    """Resolve pinned git commit SHA from a reference entry or its top-level manifest."""
    for key in REF_COMMIT_SHA_KEYS:
        val = entry.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    if isinstance(manifest, Mapping):
        for key in REF_COMMIT_SHA_KEYS:
            val = manifest.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return None


def _merge_nested_repo_entries(
    repo_key: str,
    repo_obj: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Flatten a nested repo/source dict containing a file/artifact list."""
    sub_files: list[Any] | None = None
    for sub_key in ("files", "artifacts", "entries", "items", "snapshots"):
        cand = repo_obj.get(sub_key)
        if isinstance(cand, list):
            sub_files = cand
            break
    if sub_files is None:
        return []
    parent_commit = get_ref_commit_sha(repo_obj)
    out: list[dict[str, Any]] = []
    for item in sub_files:
        if not isinstance(item, Mapping):
            continue
        merged = dict(item)
        merged.setdefault("repo", repo_obj.get("repo", repo_key))
        if parent_commit and get_ref_commit_sha(merged) is None:
            merged["commit_sha"] = parent_commit
        out.append(merged)
    return out


def extract_manifest_entries(obj: Any) -> list[dict[str, Any]]:
    """Flexibly extract artifact/file entries from ``data/reference/manifest.json``."""
    if isinstance(obj, list):
        return [dict(x) for x in obj if isinstance(x, dict)]
    if isinstance(obj, dict):
        for key in ("artifacts", "files", "references", "snapshots", "entries", "items"):
            val = obj.get(key)
            if isinstance(val, list):
                return [dict(x) for x in val if isinstance(x, dict)]

        collected: list[dict[str, Any]] = []
        # Handle {"sources": {...}} / {"repos": {...}} / {"repositories": {...}}
        for container_key in ("sources", "repos", "repositories"):
            container = obj.get(container_key)
            if isinstance(container, dict):
                for rk, rval in container.items():
                    if isinstance(rval, dict):
                        collected.extend(_merge_nested_repo_entries(str(rk), rval))
            elif isinstance(container, list):
                for idx, rval in enumerate(container):
                    if isinstance(rval, dict):
                        nested = _merge_nested_repo_entries(
                            str(rval.get("repo") or rval.get("name") or f"{container_key}_{idx}"),
                            rval,
                        )
                        if nested:
                            collected.extend(nested)
                        else:
                            collected.append(dict(rval))
        if collected:
            return collected

        # Handle top-level repo->files dict layouts
        for k, val in obj.items():
            if isinstance(val, dict):
                collected.extend(_merge_nested_repo_entries(str(k), val))
        if collected:
            return collected
    return []


def find_ref_csv(filename: str) -> Path:
    """Locate a reference CSV under ``REF_DIR`` via manifest or recursive glob."""
    manifest_path = REF_DIR / "manifest.json"
    if manifest_path.is_file():
        manifest = load_json(manifest_path)
        for entry in extract_manifest_entries(manifest):
            p = entry.get("path") or entry.get("local_path") or entry.get("file")
            if isinstance(p, str) and Path(p).name == filename:
                cand = (REF_DIR / p).resolve()
                if cand.is_file():
                    return cand

    assert REF_DIR.is_dir(), f"Reference directory does not exist: {REF_DIR}"
    matches = sorted(p for p in REF_DIR.rglob(filename) if p.is_file())
    assert len(matches) == 1, (
        f"Expected exactly 1 match for {filename!r} under {REF_DIR}, found {matches}"
    )
    return matches[0]


def parse_iso_date(val: str) -> dt.date:
    """Strictly parse a ``YYYY-MM-DD`` ISO date string (or RFC 3339 date prefix)."""
    s = val.strip()
    if len(s) >= 10 and ISO_DATE_RE.match(s[:10]):
        return dt.date.fromisoformat(s[:10])
    raise AssertionError(f"Invalid ISO date string: {val!r}")


def parse_int_strict(val: str) -> int:
    """Strictly parse a non-empty integer string (rejects floats like '9.22' or '1.178')."""
    s = val.strip()
    assert re.match(r"^-?\d+$", s), f"Expected exact integer string, got {val!r}"
    return int(s)


def strip_sql_comments_and_strings(sql: str) -> str:
    """Strip SQL line/block comments and single-quoted literals for keyword auditing."""
    no_block = re.sub(r"/\*[\s\S]*?\*/", " ", sql)
    no_line = re.sub(r"--[^\n]*", " ", no_block)
    no_strings = re.sub(r"'(?:''|[^'])*'", "''", no_line)
    return no_strings


def walk_json_values(obj: Any) -> Iterator[Any]:
    """Yield every scalar value recursively inside a JSON-like structure."""
    if isinstance(obj, dict):
        for v in obj.values():
            yield from walk_json_values(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from walk_json_values(item)
    else:
        yield obj


def walk_json_dicts(obj: Any) -> Iterator[dict[str, Any]]:
    """Yield every dict recursively inside a JSON-like structure."""
    if isinstance(obj, dict):
        yield obj
        for v in obj.values():
            yield from walk_json_dicts(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from walk_json_dicts(item)


# ---------------------------------------------------------------------------
# Subprocess CLI & MCP JSON-RPC 2.0 Helpers
# ---------------------------------------------------------------------------


def run_cli(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    timeout: int = 180,
    env: Mapping[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Execute a CLI command via ``uv run`` (unless ``args[0] == 'uv'``).

    Captures stdout and stderr without swallowing error diagnostics.
    """
    arg_list = list(args)
    assert arg_list, "run_cli requires non-empty args"
    cmd = arg_list if arg_list[0] == "uv" else ["uv", "run", *arg_list]
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    return subprocess.run(
        cmd,
        cwd=str(cwd or PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=timeout,
        env=merged_env,
        check=False,
    )


def mcp_stdio_session(
    bundle_path: Path,
    requests: Sequence[dict[str, Any]],
    *,
    min_trust: str = "discovery",
    timeout: float = 30.0,
) -> list[dict[str, Any]]:
    """Run a deterministic NDJSON JSON-RPC 2.0 batch against ``odkn mcp serve``.

    Feeds all requests in one ``proc.communicate()`` call so the process exits
    cleanly on stdin EOF with zero readline deadlock risk.
    """
    cmd = [
        "uv",
        "run",
        "odkn",
        "mcp",
        "serve",
        "--bundle",
        str(bundle_path),
        "--min-trust",
        min_trust,
        "--no-default-trust-config",
    ]
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        stdout, stderr = proc.communicate(input=payload, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        proc.kill()
        proc.communicate()
        raise AssertionError(
            f"odkn mcp serve timed out after {timeout}s on bundle {bundle_path}"
        ) from exc

    assert proc.returncode == 0, (
        f"odkn mcp serve exited {proc.returncode}.\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    )
    lines = [ln.strip() for ln in stdout.splitlines() if ln.strip()]
    responses: list[dict[str, Any]] = []
    for ln in lines:
        try:
            responses.append(json.loads(ln))
        except json.JSONDecodeError as exc:
            raise AssertionError(
                f"Non-JSON line from odkn mcp serve: {ln!r}\nSTDERR:\n{stderr}"
            ) from exc

    assert len(responses) == len(requests), (
        f"Expected {len(requests)} JSON-RPC responses, got {len(responses)}.\n"
        f"STDOUT:\n{stdout}\nSTDERR:\n{stderr}"
    )
    return responses
