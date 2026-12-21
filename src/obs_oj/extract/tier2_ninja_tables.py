"""Tier 2 Ninja Tables extractor (F05): 13 institutional directory tables (132 offices)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from obs_oj.http import FetchResult, PoliteHttpClient


@dataclass(frozen=True)
class NinjaTableSpec:
    """Verified Ninja Table entry in the victim-support & judicial directory."""

    table_id: int
    institution: str
    scope: str


NINJA_TABLES: tuple[NinjaTableSpec, ...] = (
    NinjaTableSpec(329, "FELCV", "Chuquisaca"),
    NinjaTableSpec(331, "FELCV", "Tarija"),
    NinjaTableSpec(340, "FELCV", "Potosí"),
    NinjaTableSpec(461, "FELCV", "La Paz"),
    NinjaTableSpec(464, "FELCV", "Cochabamba"),
    NinjaTableSpec(467, "FELCV", "Santa Cruz"),
    NinjaTableSpec(470, "FELCV", "Oruro"),
    NinjaTableSpec(473, "FELCV", "Beni"),
    NinjaTableSpec(476, "FELCV", "Pando"),
    NinjaTableSpec(479, "FELCV", "Líneas Gratuitas"),
    NinjaTableSpec(482, "SEPDAVI", "Asistencia a la Víctima"),
    NinjaTableSpec(485, "SEPDEP", "Defensa Pública"),
    NinjaTableSpec(526, "Ministerio Público", "Fiscalías Departamentales y Municipales"),
)


def extract_ninja_tables(
    client: PoliteHttpClient,
    raw_dir: Path,
) -> list[FetchResult]:
    """Fetch all 13 public Ninja Tables via admin-ajax.php (no nonce required)."""
    nt_dir = raw_dir / "tier2_ninja_tables"
    results: list[FetchResult] = []

    for spec in NINJA_TABLES:
        url = (
            "/wp-admin/admin-ajax.php"
            f"?action=wp_ajax_ninja_tables_public_action"
            f"&table_id={spec.table_id}"
            f"&target_action=get-all-data"
            f"&default_sorting=old_first"
        )
        dest_path = nt_dir / f"ninja_table_{spec.table_id}.json"
        res = client.fetch_to_file(
            artifact_id=f"tier2_ninja_table_{spec.table_id}",
            tier="tier2_ninja_tables",
            url=url,
            dest_path=dest_path,
            raw_root=raw_dir,
            method="GET",
        )
        rows = json.loads(dest_path.read_text(encoding="utf-8"))
        if not isinstance(rows, list) or len(rows) == 0:
            raise ValueError(
                f"Ninja Table {spec.table_id} ({spec.institution} - {spec.scope}) "
                "returned empty data"
            )
        results.append(res)

    return results
