"""Bolivian DataMesh reference snapshot fetcher (F06): pinned datos-bo/ine-dpa & obscd CSVs."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from obs_oj.http import PoliteHttpClient, atomic_write_bytes, atomic_write_json, sha256_bytes

DATOS_BO_COMMIT_SHA = "afb4147ca613e994cbfe7dad11c94448b84b2d2e"
OBSCD_COMMIT_SHA = "b6bc8af6b2f0a905c1377a96f64898d135b2d12c"

PINNED_REPOSITORIES: dict[str, dict[str, str]] = {
    "andres-chirinos/datos-bo": {
        "branch": "main",
        "commit_sha": DATOS_BO_COMMIT_SHA,
        "bundle_base_uri": "https://datos.bo/bundles/ine-dpa",
    },
    "andres-chirinos/obscd": {
        "branch": "main",
        "commit_sha": OBSCD_COMMIT_SHA,
        "bundle_base_uri": "https://andres-chirinos.github.io/obscd/odkn/",
    },
}


@dataclass(frozen=True)
class ReferenceSpec:
    """Immutable specification of a pinned external DataMesh reference CSV."""

    artifact_id: str
    repo: str
    commit_sha: str
    upstream_path: str
    local_relpath: str
    expected_sha256: str

    @property
    def raw_url(self) -> str:
        return (
            f"https://raw.githubusercontent.com/{self.repo}/{self.commit_sha}/{self.upstream_path}"
        )


REFERENCE_SPECS: tuple[ReferenceSpec, ...] = (
    ReferenceSpec(
        artifact_id="ine_dpa_departamentos",
        repo="andres-chirinos/datos-bo",
        commit_sha=DATOS_BO_COMMIT_SHA,
        upstream_path="knowledge/bundles/ine-dpa/departamentos.csv",
        local_relpath="ine_dpa/departamentos.csv",
        expected_sha256="8016640f22b7396859141910e6c6bf628e71185b6300d22644b6c6445d4f7eb6",
    ),
    ReferenceSpec(
        artifact_id="ine_dpa_provincias",
        repo="andres-chirinos/datos-bo",
        commit_sha=DATOS_BO_COMMIT_SHA,
        upstream_path="knowledge/bundles/ine-dpa/provincias.csv",
        local_relpath="ine_dpa/provincias.csv",
        expected_sha256="94b8719223520afb1b4317831f996056137d8887bf51fad89a728d7106d2d7c5",
    ),
    ReferenceSpec(
        artifact_id="ine_dpa_municipios",
        repo="andres-chirinos/datos-bo",
        commit_sha=DATOS_BO_COMMIT_SHA,
        upstream_path="knowledge/bundles/ine-dpa/municipios.csv",
        local_relpath="ine_dpa/municipios.csv",
        expected_sha256="5b6af053204393225c5d630ab4c8bdd0b0005dcbda06616b4c826d3549a506e6",
    ),
    ReferenceSpec(
        artifact_id="ine_dpa_nombres_a_ine",
        repo="andres-chirinos/datos-bo",
        commit_sha=DATOS_BO_COMMIT_SHA,
        upstream_path="knowledge/bundles/ine-dpa/crosswalks/nombres_a_ine.csv",
        local_relpath="ine_dpa/nombres_a_ine.csv",
        expected_sha256="e1d9b599d7576c68b2b68c3736060417dd21fc596c3f602028d69ef71a806d1d",
    ),
    ReferenceSpec(
        artifact_id="ine_dpa_municipios_a_ine",
        repo="andres-chirinos/datos-bo",
        commit_sha=DATOS_BO_COMMIT_SHA,
        upstream_path="knowledge/bundles/ine-dpa/crosswalks/municipios_a_ine.csv",
        local_relpath="ine_dpa/municipios_a_ine.csv",
        expected_sha256="ce47107c735152a4108813222814a4ec93faa9a6ba24e933eb6b0fb47c616027",
    ),
    ReferenceSpec(
        artifact_id="obscd_dim_territorios",
        repo="andres-chirinos/obscd",
        commit_sha=OBSCD_COMMIT_SHA,
        upstream_path="odkn/classifications/dim_territorios.csv",
        local_relpath="obscd/dim_territorios.csv",
        expected_sha256="d4a401eb217689e1505e19da0725d80021c98947f6bb9d2a6f71e1bdee7d0651",
    ),
    ReferenceSpec(
        artifact_id="obscd_dim_delitos",
        repo="andres-chirinos/obscd",
        commit_sha=OBSCD_COMMIT_SHA,
        upstream_path="odkn/classifications/dim_delitos.csv",
        local_relpath="obscd/dim_delitos.csv",
        expected_sha256="e1e15a84b7bea2b1f87ef02f4686173d552cc410f556c9038c6cde10cee2ddc2",
    ),
    ReferenceSpec(
        artifact_id="obscd_dim_demografia",
        repo="andres-chirinos/obscd",
        commit_sha=OBSCD_COMMIT_SHA,
        upstream_path="odkn/classifications/dim_demografia.csv",
        local_relpath="obscd/dim_demografia.csv",
        expected_sha256="09cfbadb12025dfae1b0c3c4026ab2585860c5358acc38e8147f032b588fa97f",
    ),
)


def _count_csv_data_rows(content: bytes) -> int:
    text = content.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text, newline=""))
    rows = list(reader)
    if not rows:
        return 0
    return max(0, len(rows) - 1)


def extract_reference_snapshots(
    client: PoliteHttpClient,
    ref_dir: Path,
    *,
    specs: tuple[ReferenceSpec, ...] = REFERENCE_SPECS,
    extracted_at: str | None = None,
) -> Path:
    """Fetch all 8 pinned reference CSVs sequentially, verify SHA-256, and emit manifest.json."""
    ref_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[dict[str, Any]] = []

    for spec in specs:
        dest_path = ref_dir / spec.local_relpath
        content: bytes | None = None
        http_status = 200
        from_cache = False

        if client.skip_existing and dest_path.exists():
            cached = dest_path.read_bytes()
            if sha256_bytes(cached) == spec.expected_sha256:
                content = cached
                from_cache = True

        if content is None:
            response = client.request("GET", spec.raw_url)
            content = response.content
            http_status = response.status_code
            actual_sha = sha256_bytes(content)
            if actual_sha != spec.expected_sha256:
                raise ValueError(
                    f"SHA-256 mismatch for reference {spec.artifact_id!r} ({spec.raw_url}): "
                    f"expected {spec.expected_sha256}, got {actual_sha}"
                )
            atomic_write_bytes(dest_path, content)
        else:
            actual_sha = spec.expected_sha256

        artifacts.append(
            {
                "id": spec.artifact_id,
                "repo": spec.repo,
                "commit_sha": spec.commit_sha,
                "upstream_path": spec.upstream_path,
                "url": spec.raw_url,
                "path": spec.local_relpath,
                "sha256": actual_sha,
                "expected_sha256": spec.expected_sha256,
                "sha256_verified": True,
                "byte_size": len(content),
                "row_count": _count_csv_data_rows(content),
                "http_status": http_status,
                "cached": from_cache,
            }
        )

    timestamp = extracted_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest_payload = {
        "schema_version": "1.0",
        "extracted_at": timestamp,
        "pinned_repositories": PINNED_REPOSITORIES,
        "artifacts": artifacts,
    }
    manifest_path = ref_dir / "manifest.json"
    atomic_write_json(manifest_path, manifest_payload)
    return manifest_path
