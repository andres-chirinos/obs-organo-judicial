"""Tier 2 Biblioteca Jurídica extractor (F05): gral/v1 + cont/v1 form-encoded APIs."""

from __future__ import annotations

import json
import posixpath
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from obs_oj.http import (
    DEFAULT_BASE_URL,
    FetchResult,
    PoliteHttpClient,
    validate_safe_remote_id,
)

PARAMETROS_DOMINIOS: tuple[str, ...] = (
    "biblioteca_juridica",
    "categoria_normas",
    "categoria_jurisprudencia",
    "categoria_jurisprudencia_relevante",
    "categoria_recomendaciones",
)

BJ_LIBRARIES: tuple[str, ...] = (
    "normas",
    "jurisprudencia",
    "jurisprudencia_relevante",
    "recomendaciones",
)

# Libraries eligible for get-content-bj detail enrichment (recomendaciones returns [] -> NEVER call)
BJ_DEFAULT_DETAIL_LIBRARIES: frozenset[str] = frozenset({"jurisprudencia_relevante"})
BJ_ALL_DETAIL_LIBRARIES: frozenset[str] = frozenset(
    {"jurisprudencia_relevante", "normas", "jurisprudencia"}
)

FORM_HEADERS: dict[str, str] = {"Content-Type": "application/x-www-form-urlencoded"}


def _collect_bj_leaves(node: Any, out: list[dict[str, Any]]) -> None:
    if isinstance(node, dict):
        if "id_biblioteca" in node:
            out.append(node)
            return
        for value in node.values():
            _collect_bj_leaves(value, out)
    elif isinstance(node, list):
        for item in node:
            _collect_bj_leaves(item, out)


def extract_bj_records(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract all leaf records with 'id_biblioteca' strictly under data_complete[*]['data']."""
    if not isinstance(payload, dict):
        return []
    data_complete = payload.get("data_complete")
    if not isinstance(data_complete, dict):
        return []

    records: list[dict[str, Any]] = []
    for subcat_obj in data_complete.values():
        if not isinstance(subcat_obj, dict):
            continue
        subcat_data = subcat_obj.get("data")
        if subcat_data is not None:
            _collect_bj_leaves(subcat_data, records)
    return records


_MAX_UNQUOTE_PASSES = 5
_PATH_SEP_RE = re.compile(r"[/\\]")


def _normalize_rel_url_path(raw_path: str) -> str:
    """Strip leading dot-segments/slashes and collapse plain POSIX dot-segments."""
    cleaned = raw_path.strip()
    if not cleaned:
        return ""
    forms = [cleaned]
    current = cleaned
    for _ in range(_MAX_UNQUOTE_PASSES):
        nxt = unquote(current)
        if nxt == current:
            break
        forms.append(nxt)
        current = nxt
    else:
        if unquote(current) != current:
            return ""
    if any("\\" in form for form in forms):
        return ""
    for decoded in forms[1:]:
        parts = _PATH_SEP_RE.split(decoded)
        if ".." in parts or "." in parts:
            return ""
    while cleaned.startswith(("../", "./", "/")):
        if cleaned.startswith("../"):
            cleaned = cleaned[3:]
        elif cleaned.startswith("./"):
            cleaned = cleaned[2:]
        else:
            cleaned = cleaned[1:]
    if not cleaned:
        return ""
    norm = posixpath.normpath("/" + cleaned).lstrip("/")
    return "" if norm == "." else norm


def resolve_bj_attachment_url(
    url_archivos_ctx: str,
    archivo: str,
    *,
    base_url: str = DEFAULT_BASE_URL,
) -> str:
    """Resolve a Biblioteca Jurídica relative url_archivos_ctx + archivo to an absolute URL."""
    ctx = _normalize_rel_url_path(url_archivos_ctx)
    clean_file = _normalize_rel_url_path(archivo)
    if not clean_file:
        return ""
    if not ctx:
        return f"{base_url.rstrip('/')}/{clean_file}"
    return f"{base_url.rstrip('/')}/{ctx}/{clean_file}"


def extract_biblioteca_juridica(
    client: PoliteHttpClient,
    raw_dir: Path,
    *,
    fetch_all_details: bool = False,
) -> list[FetchResult]:
    """Fetch gral/v1 catalogs, get-paises, 4 contents-bj libraries, and get-content-bj details."""
    bj_dir = raw_dir / "tier2_bj"
    details_dir = bj_dir / "details"
    results: list[FetchResult] = []

    # 1. Five gral/v1 parameter catalogs (form-encoded POST)
    for dominio in PARAMETROS_DOMINIOS:
        res = client.fetch_to_file(
            artifact_id=f"tier2_bj_parametros_{dominio}",
            tier="tier2_bj",
            url="/wp-json/gral/v1/get-parametros-from",
            dest_path=bj_dir / f"parametros_{dominio}.json",
            raw_root=raw_dir,
            method="POST",
            data={"dominio": dominio},
            headers=FORM_HEADERS,
        )
        results.append(res)

    # 2. Country lookup (cont/v1/get-paises)
    paises_res = client.fetch_to_file(
        artifact_id="tier2_bj_paises",
        tier="tier2_bj",
        url="/wp-json/cont/v1/get-paises",
        dest_path=bj_dir / "paises.json",
        raw_root=raw_dir,
        method="POST",
        data={},
        headers=FORM_HEADERS,
    )
    results.append(paises_res)

    # 3. All 4 Biblioteca Jurídica libraries (MUST be form-encoded POST!)
    detail_libraries = BJ_ALL_DETAIL_LIBRARIES if fetch_all_details else BJ_DEFAULT_DETAIL_LIBRARIES

    for library in BJ_LIBRARIES:
        dest_path = bj_dir / f"contents_{library}.json"
        res = client.fetch_to_file(
            artifact_id=f"tier2_bj_contents_{library}",
            tier="tier2_bj",
            url="/wp-json/cont/v1/contents-bj",
            dest_path=dest_path,
            raw_root=raw_dir,
            method="POST",
            data={"biblioteca": library},
            headers=FORM_HEADERS,
        )
        results.append(res)

        try:
            payload = json.loads(dest_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(
                f"Malformed JSON in Biblioteca Jurídica {library!r} payload: {exc}"
            ) from exc
        if not isinstance(payload, dict):
            raise ValueError(f"Expected JSON object in Biblioteca Jurídica {library!r} payload")
        records = extract_bj_records(payload)
        if not records:
            raise ValueError(f"Biblioteca Jurídica library {library!r} yielded zero records")

        # NEVER call get-content-bj on recomendaciones
        if library == "recomendaciones" or library not in detail_libraries:
            continue

        seen_record_ids: set[str] = set()
        expected_details_dir = details_dir.resolve()
        for rec in records:
            raw_id = str(rec.get("id_biblioteca", "")).strip()
            if not raw_id:
                continue
            rec_id = validate_safe_remote_id(raw_id, "id_biblioteca")
            if rec_id in seen_record_ids:
                continue
            seen_record_ids.add(rec_id)
            detail_path = details_dir / f"{library}_{rec_id}.json"
            if detail_path.resolve().parent != expected_details_dir:
                raise ValueError(f"Detail path escapes target directory: {detail_path}")
            detail_res = client.fetch_to_file(
                artifact_id=f"tier2_bj_detail_{library}_{rec_id}",
                tier="tier2_bj",
                url="/wp-json/cont/v1/get-content-bj",
                dest_path=detail_path,
                raw_root=raw_dir,
                method="POST",
                data={"biblioteca": library, "id_biblioteca": rec_id},
                headers=FORM_HEADERS,
            )
            results.append(detail_res)

    return results
