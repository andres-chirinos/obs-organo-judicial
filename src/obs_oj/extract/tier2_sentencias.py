"""Tier 2 Concurso de Sentencias extractor (F05): summary list + all 38 full detail payloads."""

from __future__ import annotations

import json
from pathlib import Path

from obs_oj.http import FetchResult, PoliteHttpClient, validate_safe_remote_id

FORM_HEADERS: dict[str, str] = {"Content-Type": "application/x-www-form-urlencoded"}


def extract_concurso_sentencias(
    client: PoliteHttpClient,
    raw_dir: Path,
) -> list[FetchResult]:
    """Fetch cont/v1/contents-sentencias and per-ID cont/v1/get-content-sentencia details."""
    sent_dir = raw_dir / "tier2_sentencias"
    details_dir = sent_dir / "details"
    summary_path = sent_dir / "contents_sentencias.json"
    results: list[FetchResult] = []

    summary_res = client.fetch_to_file(
        artifact_id="tier2_sentencias_contents",
        tier="tier2_sentencias",
        url="/wp-json/cont/v1/contents-sentencias",
        dest_path=summary_path,
        raw_root=raw_dir,
        method="POST",
        data={},
        headers=FORM_HEADERS,
    )
    results.append(summary_res)

    try:
        payload = json.loads(summary_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Malformed JSON in cont/v1/contents-sentencias: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError("cont/v1/contents-sentencias payload must be a JSON object")
    records = payload.get("data")
    if not isinstance(records, list) or not records:
        raise ValueError("cont/v1/contents-sentencias returned empty or invalid data list")

    seen_ids: set[str] = set()
    expected_details_dir = details_dir.resolve()
    for rec in records:
        if not isinstance(rec, dict):
            raise ValueError("Malformed non-object record in cont/v1/contents-sentencias")
        raw_sid = str(rec.get("id_sentencia", "")).strip()
        if not raw_sid:
            continue
        sid = validate_safe_remote_id(raw_sid, "id_sentencia")
        if sid in seen_ids:
            continue
        seen_ids.add(sid)
        detail_path = details_dir / f"sentencia_{sid}.json"
        if detail_path.resolve().parent != expected_details_dir:
            raise ValueError(f"Sentencia detail path escapes target directory: {detail_path}")
        detail_res = client.fetch_to_file(
            artifact_id=f"tier2_sentencias_detail_{sid}",
            tier="tier2_sentencias",
            url="/wp-json/cont/v1/get-content-sentencia",
            dest_path=detail_path,
            raw_root=raw_dir,
            method="POST",
            data={"id_sentencia": sid},
            headers=FORM_HEADERS,
        )
        results.append(detail_res)

    return results
