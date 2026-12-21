"""Tier 1 st/v1 microdata API extractor (F04): Feminicidios 2013–2024 10-column cross-tab."""

from __future__ import annotations

import json
from pathlib import Path

from obs_oj.http import FetchResult, PoliteHttpClient


def extract_st_v1(client: PoliteHttpClient, raw_dir: Path) -> list[FetchResult]:
    """Fetch st/v1/obtener-campos and st/v1/obtener-dataset with strict payload assertions."""
    st_dir = raw_dir / "tier1_st_v1"
    campos_path = st_dir / "obtener_campos.json"
    dataset_path = st_dir / "obtener_dataset.json"

    campos_res = client.fetch_to_file(
        artifact_id="tier1_st_v1_obtener_campos",
        tier="tier1_st_v1",
        url="/wp-json/st/v1/obtener-campos",
        dest_path=campos_path,
        raw_root=raw_dir,
        method="POST",
        json_body={},
    )

    try:
        campos_payload = json.loads(campos_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Malformed JSON in st/v1/obtener-campos: {exc}") from exc
    if not isinstance(campos_payload, dict):
        raise ValueError("st/v1/obtener-campos payload must be a JSON object")
    if campos_payload.get("status") != "ok":
        status = campos_payload.get("status")
        raise ValueError(f"Unexpected st/v1/obtener-campos status: {status!r}")
    data_list = campos_payload.get("data")
    if not isinstance(data_list, list) or not data_list:
        raise ValueError("st/v1/obtener-campos returned empty data list")

    columns: list[str] = []
    for item in data_list:
        if not isinstance(item, dict):
            raise ValueError("Malformed non-object item in st/v1/obtener-campos data")
        if item.get("nombre_columna"):
            columns.append(str(item["nombre_columna"]))
    if not columns:
        raise ValueError("No column names parsed from st/v1/obtener-campos")

    dataset_res = client.fetch_to_file(
        artifact_id="tier1_st_v1_obtener_dataset",
        tier="tier1_st_v1",
        url="/wp-json/st/v1/obtener-dataset",
        dest_path=dataset_path,
        raw_root=raw_dir,
        method="POST",
        json_body={"campos_dataset": columns},
    )

    try:
        dataset_payload = json.loads(dataset_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Malformed JSON in st/v1/obtener-dataset: {exc}") from exc
    if not isinstance(dataset_payload, dict):
        raise ValueError("st/v1/obtener-dataset payload must be a JSON object")
    if dataset_payload.get("mensaje") != "ok":
        raise ValueError(
            f"Unexpected st/v1/obtener-dataset mensaje: {dataset_payload.get('mensaje')!r}"
        )
    collection = dataset_payload.get("collection")
    if not isinstance(collection, list) or len(collection) == 0:
        raise ValueError("st/v1/obtener-dataset returned empty collection")

    total_cases = 0
    for row in collection:
        if not isinstance(row, dict) or "cantidad" not in row:
            raise ValueError("Malformed row in st/v1/obtener-dataset collection")
        try:
            total_cases += int(row["cantidad"])
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Non-integer cantidad in st/v1/obtener-dataset: {row.get('cantidad')!r}"
            ) from exc
    if total_cases <= 0:
        raise ValueError(f"st/v1/obtener-dataset summed to non-positive total_cases={total_cases}")

    return [campos_res, dataset_res]
