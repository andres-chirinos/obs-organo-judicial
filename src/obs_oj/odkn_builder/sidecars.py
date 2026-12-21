"""Layer 2 (.odkn/access/) and Layer 3 (.odkn/policy/) sidecar emitter (F15)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from obs_oj.odkn_builder.common import write_json_lf
from obs_oj.odkn_builder.plane0 import Plane0Manifest


def build_sidecars(odkn_dir: Path, plane0: Plane0Manifest) -> tuple[int, int]:
    """Emit Layer 2 access (0.4) and Layer 3 policy (0.3) sidecars for all 34 tabular concepts."""
    access_count = 0
    policy_count = 0

    for concept_id in sorted(plane0.resources):
        artifact = plane0.resources[concept_id]
        # Layer 2: access_kind=tabular-descriptor, schema_version=0.4, NO leading '/' on refs
        max_bytes_hint = max(artifact.csv_byte_size * 2, 65536)
        access_payload: dict[str, Any] = {
            "schema_version": "0.4",
            "concept_id": concept_id,
            "resources": [
                {
                    "id": f"{artifact.slug}_csv",
                    "access_kind": "tabular-descriptor",
                    "distribution_ref": artifact.csv_rel_path,
                    "contract_ref": artifact.schema_rel_path,
                    "connector_id": "duckdb-csv",
                    "capabilities": ["csv-read", "sql-query"],
                    "max_bytes_hint": max_bytes_hint,
                }
            ],
        }
        access_path = odkn_dir / ".odkn" / "access" / f"{concept_id}.access.json"
        write_json_lf(access_path, access_payload)
        access_count += 1

        # Layer 3: schema_version=0.3, authoritative=false, L0 open data
        policy_payload: dict[str, Any] = {
            "schema_version": "0.3",
            "concept_id": concept_id,
            "authoritative": False,
            "access_tier_hint": "L0",
            "client_guardrails": {
                "allow_external_llm_context": True,
                "has_personal_data": False,
            },
        }
        policy_path = odkn_dir / ".odkn" / "policy" / f"{concept_id}.policy.json"
        write_json_lf(policy_path, policy_payload)
        policy_count += 1

    return access_count, policy_count
