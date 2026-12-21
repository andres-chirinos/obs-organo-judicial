"""Shared constants, deterministic writers, and provenance helpers for ODKN builder."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

BASE_URI = "https://andres-chirinos.github.io/obs-organo-judicial/odkn/"
GENERATOR_ACTOR = "antigravity/obs-oj-odkn-builder-0.1"
PUBLISHER_ACTOR = "org:organo-judicial-bo"
BUNDLE_LICENSE = "CC-BY-4.0"
OKF_VERSION = "0.3"
TLP_CLEAR = "TLP:CLEAR"
BOLIVIA_BBOX = [-69.64, -22.9, -57.45, -9.67]
BOLIVIA_WIKIDATA_URI = "https://www.wikidata.org/wiki/Q750"
OBS_BASE_URL = "https://obs.organojudicial.gob.bo"

DEFAULT_EXTRACTED_AT = "2026-12-21T02:52:43Z"

BUNDLE_PREFIXES: dict[str, str] = {
    "dct": "http://purl.org/dc/terms/",
    "dcat": "http://www.w3.org/ns/dcat#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "prov": "http://www.w3.org/ns/prov#",
    "qudt": "http://qudt.org/vocab/unit/",
    "schema": "https://schema.org/",
    "wd": "https://www.wikidata.org/wiki/",
    "iccs": "https://unstats.un.org/unsd/classifications/Econ/iccs/",
    "icd10": "https://icd.who.int/browse10/2019/en#",
    "ine-dpa": "https://datos.bo/bundles/ine-dpa/",
    "obscd": "https://andres-chirinos.github.io/obscd/odkn/",
    "obs-oj": BASE_URI,
}

BUNDLE_TYPE_MAP: dict[str, str] = {
    "Classification": "data",
    "Crosswalk": "data",
}


class _NoAliasSafeDumper(yaml.SafeDumper):
    """YAML SafeDumper that never emits anchors or aliases."""

    def ignore_aliases(self, data: Any) -> bool:
        return True


def normalize_text(text: str) -> str:
    """Normalize text to Unicode NFC with LF line endings and no UTF-8 BOM."""
    cleaned = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    return unicodedata.normalize("NFC", cleaned)


def sha256_bytes(data: bytes) -> str:
    """Return lowercase 64-char hex SHA-256 digest for raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> tuple[str, int]:
    """Return (sha256_hex, byte_size) for an existing file."""
    data = path.read_bytes()
    return sha256_bytes(data), len(data)


def write_text_lf(path: Path, text: str) -> tuple[str, int]:
    """Write UTF-8 (no BOM), NFC-normalized, LF-terminated text and return (sha256, byte_size)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = normalize_text(text)
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    raw = normalized.encode("utf-8")
    path.write_bytes(raw)
    return sha256_bytes(raw), len(raw)


def write_json_lf(path: Path, payload: Any) -> tuple[str, int]:
    """Write deterministic pretty JSON (UTF-8 no-BOM, LF, NFC) and return (sha256, byte_size)."""
    rendered = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    return write_text_lf(path, rendered)


def dump_yaml(payload: Any) -> str:
    """Serialize mapping/list to deterministic YAML 1.2-compatible text without aliases."""
    return yaml.dump(
        payload,
        Dumper=_NoAliasSafeDumper,
        sort_keys=False,
        allow_unicode=True,
        width=1000,
        default_flow_style=False,
    )


def write_yaml_lf(path: Path, payload: Any) -> tuple[str, int]:
    """Write deterministic YAML (UTF-8 no-BOM, LF, NFC) and return (sha256, byte_size)."""
    return write_text_lf(path, dump_yaml(payload))


def render_frontmatter_md(frontmatter: dict[str, Any], body: str) -> str:
    """Render an OKF v0.3 concept Markdown file with YAML frontmatter and body prose."""
    fm_yaml = dump_yaml(frontmatter).rstrip("\n")
    body_clean = normalize_text(body).strip("\n")
    return f"---\n{fm_yaml}\n---\n\n{body_clean}\n"


def copy_csv_deterministic(src: Path, dst: Path) -> tuple[str, int]:
    """Copy a processed CSV ensuring UTF-8 no-BOM, LF, NFC and return (sha256, byte_size)."""
    raw_bytes = src.read_bytes()
    text = raw_bytes.decode("utf-8")
    normalized = normalize_text(text)
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    out_bytes = normalized.encode("utf-8")
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(out_bytes)
    return sha256_bytes(out_bytes), len(out_bytes)


def load_source_extracted_at(raw_dir: Path, processed_dir: Path) -> tuple[str, datetime]:
    """Read deterministic RFC3339 UTC timestamp from raw manifest or reconciliation report."""
    raw_manifest = raw_dir / "manifest.json"
    ts_str: str | None = None
    if raw_manifest.exists():
        try:
            data = json.loads(raw_manifest.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(f"Malformed JSON in {raw_manifest}: {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"Expected JSON object in {raw_manifest}")
        val = data.get("extracted_at")
        if isinstance(val, str) and val.strip():
            ts_str = val.strip()

    if ts_str is None:
        recon_path = processed_dir / "reconciliation_report.json"
        if recon_path.exists():
            try:
                data = json.loads(recon_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise ValueError(f"Malformed JSON in {recon_path}: {exc}") from exc
            if not isinstance(data, dict):
                raise ValueError(f"Expected JSON object in {recon_path}")
            for key in ("source_extracted_at", "generated_at"):
                val = data.get(key)
                if isinstance(val, str) and val.strip():
                    ts_str = val.strip()
                    break

    if ts_str is None:
        ts_str = DEFAULT_EXTRACTED_AT

    parsed = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    try:
        parsed = parsed.astimezone(UTC)
    except OverflowError as exc:
        raise ValueError(f"Timestamp out of UTC range: {ts_str!r}") from exc
    canonical_str = (
        f"{parsed.year:04d}-{parsed.month:02d}-{parsed.day:02d}"
        f"T{parsed.hour:02d}:{parsed.minute:02d}:{parsed.second:02d}Z"
    )
    return canonical_str, parsed
