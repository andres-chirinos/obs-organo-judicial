"""Comprehensive unit tests for the Milestone 3 ODKN v0.4 / OKF v0.3 bundle builder."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest
import yaml
from click.testing import CliRunner

from obs_oj.cli import cli
from obs_oj.odkn_builder import run_build_odkn
from obs_oj.odkn_builder.common import BASE_URI, TLP_CLEAR
from obs_oj.odkn_builder.plane0 import (
    CLASSIFICATION_SLUGS,
    CROSSWALK_SLUGS,
    DATASET_SLUGS,
    PRIMARY_ODCS_DATASETS,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
LIVE_RAW_DIR = REPO_ROOT / "data" / "raw"
LIVE_REF_DIR = REPO_ROOT / "data" / "reference"
LIVE_PROCESSED_DIR = REPO_ROOT / "data" / "processed"
LIVE_ODKN_DIR = REPO_ROOT / "odkn"
VALIDATE_OKF_SCRIPT = REPO_ROOT / "scripts" / "validate_okf.py"

FORBIDDEN_SQL_RE = re.compile(
    r"\b(PRAGMA|SET|COPY|ATTACH|DETACH|CREATE|DROP|INSERT|UPDATE|DELETE|ALTER|INSTALL|LOAD)\b",
    re.IGNORECASE,
)


def _extract_single_sql_fence(md_path: Path) -> str:
    text = md_path.read_text(encoding="utf-8")
    fences = re.findall(r"```sql\n(.*?)\n```", text, flags=re.DOTALL)
    assert len(fences) == 1, f"Expected exactly 1 SQL fence in {md_path}, found {len(fences)}"
    return fences[0].strip()


def _hash_tree(root: Path) -> dict[str, str]:
    digests: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = p.relative_to(root).as_posix()
            digests[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return digests


@pytest.mark.skipif(
    not (LIVE_ODKN_DIR / "index.md").exists(),
    reason="Live odkn/ bundle not built",
)
def test_plane0_and_layer1_inventory_and_encoding() -> None:
    assert (LIVE_ODKN_DIR / ".gitattributes").read_bytes() == b"* text=auto eol=lf\n"
    assert not (LIVE_ODKN_DIR / "README.md").exists(), "README.md must not exist inside odkn/"

    # Root index.md frontmatter checks
    root_text = (LIVE_ODKN_DIR / "index.md").read_text(encoding="utf-8")
    assert root_text.startswith("---\n")
    root_fm = yaml.safe_load(root_text.split("---\n", 2)[1])
    assert root_fm["okf_version"] == "0.3"
    assert "type" not in root_fm
    assert root_fm["license"] == "CC-BY-4.0"
    assert root_fm["status"] == "draft"
    assert root_fm["x-odkn"]["base_uri"] == BASE_URI
    assert root_fm["x-odkn"]["tlp_ceiling"] == TLP_CLEAR
    assert root_fm["x-odkn"]["type_map"] == {"Classification": "data", "Crosswalk": "data"}

    # log.md and all subdir index.md must have NO frontmatter
    assert not (LIVE_ODKN_DIR / "log.md").read_text(encoding="utf-8").startswith("---")
    for subdir in (
        "datasets",
        "classifications",
        "crosswalks",
        "variables",
        "concepts",
        "metrics",
        "computations",
        "rules",
    ):
        idx_text = (LIVE_ODKN_DIR / subdir / "index.md").read_text(encoding="utf-8")
        assert not idx_text.startswith("---"), f"{subdir}/index.md must not have frontmatter"

    # All 34 vendored CSVs + schemas + 4 ODCS contracts
    for slug in DATASET_SLUGS:
        assert (LIVE_ODKN_DIR / "datasets" / "data" / f"{slug}.csv").exists()
        assert (LIVE_ODKN_DIR / "datasets" / f"{slug}.schema.json").exists()
        assert (LIVE_ODKN_DIR / "datasets" / f"{slug}.md").exists()
    for slug in PRIMARY_ODCS_DATASETS:
        odcs_doc = yaml.safe_load(
            (LIVE_ODKN_DIR / "datasets" / f"{slug}.odcs.yaml").read_text(encoding="utf-8")
        )
        assert odcs_doc["apiVersion"] == "v3.0.2"
        assert odcs_doc["kind"] == "DataContract"
    for slug in CLASSIFICATION_SLUGS:
        assert (LIVE_ODKN_DIR / "classifications" / "data" / f"{slug}.csv").exists()
        assert (LIVE_ODKN_DIR / "classifications" / f"{slug}.schema.json").exists()
        assert (LIVE_ODKN_DIR / "classifications" / f"{slug}.md").exists()
    for slug in CROSSWALK_SLUGS:
        assert (LIVE_ODKN_DIR / "crosswalks" / "data" / f"{slug}.csv").exists()
        assert (LIVE_ODKN_DIR / "crosswalks" / f"{slug}.schema.json").exists()
        assert (LIVE_ODKN_DIR / "crosswalks" / f"{slug}.md").exists()

    # Required 10 rules
    expected_rules = {
        "cobertura_territorial_nacional.md",
        "delitos_sin_equivalente_obscd.md",
        "ley348_expansion_2026.md",
        "municipios_localidades_y_cuarentena.md",
        "normalizacion_estados_y_causas.md",
        "rango_etario_cruce_limites.md",
        "regla_calidad_feminicidios_st.md",
        "relacion_agresor_coautoria_mixta.md",
        "atribucion_y_licencia_fuente.md",
        "reparacion_decimales_y_tablas_horizontales.md",
    }
    actual_rules = {p.name for p in (LIVE_ODKN_DIR / "rules").glob("*.md") if p.name != "index.md"}
    assert actual_rules == expected_rules

    # Zero verified[] anywhere, zero BOM, zero CRLF, zero HTML comments
    all_files = [p for p in LIVE_ODKN_DIR.rglob("*") if p.is_file()]
    total_bytes = sum(p.stat().st_size for p in all_files)
    assert len(all_files) < 2_000
    assert total_bytes < 50 * 1024 * 1024
    for p in all_files:
        raw = p.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"UTF-8 BOM found in {p}"
        assert b"\r\n" not in raw, f"CRLF found in {p}"
        if p.suffix == ".md":
            txt = raw.decode("utf-8")
            assert "<!--" not in txt, f"HTML comment found in {p}"
            if txt.startswith("---\n"):
                fm = yaml.safe_load(txt.split("---\n", 2)[1])
                assert "verified" not in fm, f"Forbidden verified[] found in {p}"


@pytest.mark.skipif(
    not (LIVE_ODKN_DIR / "index.md").exists(),
    reason="Live odkn/ bundle not built",
)
def test_sidecars_and_drift_profiles() -> None:
    expected_cids = (
        [f"datasets/{s}" for s in DATASET_SLUGS]
        + [f"classifications/{s}" for s in CLASSIFICATION_SLUGS]
        + [f"crosswalks/{s}" for s in CROSSWALK_SLUGS]
    )
    assert len(expected_cids) == 34

    for cid in expected_cids:
        acc_path = LIVE_ODKN_DIR / ".odkn" / "access" / f"{cid}.access.json"
        pol_path = LIVE_ODKN_DIR / ".odkn" / "policy" / f"{cid}.policy.json"
        drift_path = LIVE_ODKN_DIR / ".odkn" / "drift" / f"{cid}.json"
        assert acc_path.exists(), f"Missing access descriptor: {acc_path}"
        assert pol_path.exists(), f"Missing policy hint: {pol_path}"
        assert drift_path.exists(), f"Missing drift profile: {drift_path}"

        acc = json.loads(acc_path.read_text(encoding="utf-8"))
        assert acc["schema_version"] == "0.4"
        assert acc["concept_id"] == cid
        res = acc["resources"][0]
        assert res["access_kind"] == "tabular-descriptor"
        assert not res["distribution_ref"].startswith("/")
        assert not res["contract_ref"].startswith("/")
        assert res["max_bytes_hint"] >= 1

        pol = json.loads(pol_path.read_text(encoding="utf-8"))
        assert pol["schema_version"] == "0.3"
        assert pol["concept_id"] == cid
        assert pol["authoritative"] is False
        assert pol["access_tier_hint"] == "L0"
        assert pol["client_guardrails"]["allow_external_llm_context"] is True
        assert pol["client_guardrails"]["has_personal_data"] is False

    assert (LIVE_ODKN_DIR / ".odkn" / "drift" / "_run.json").exists()


@pytest.mark.skipif(
    not (LIVE_ODKN_DIR / "index.md").exists(),
    reason="Live odkn/ bundle not built",
)
def test_dual_validators_schema_index_and_pack_verify(tmp_path: Path) -> None:
    okf = subprocess.run(
        [sys.executable, str(VALIDATE_OKF_SCRIPT), "--strict", str(LIVE_ODKN_DIR)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert okf.returncode == 0, f"validate_okf failed:\n{okf.stdout}\n{okf.stderr}"
    assert "0 errors, 0 warnings" in okf.stdout

    odkn_bin = Path(sys.executable).parent / "odkn"
    val = subprocess.run(
        [str(odkn_bin), "validate", "--check-crosswalk", "--strict", "--json", str(LIVE_ODKN_DIR)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert val.returncode == 0, f"odkn validate failed:\n{val.stdout}\n{val.stderr}"
    assert json.loads(val.stdout) == []

    sidx = subprocess.run(
        [str(odkn_bin), "schema-index", "--check", str(LIVE_ODKN_DIR)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert sidx.returncode == 0, f"odkn schema-index --check failed:\n{sidx.stdout}\n{sidx.stderr}"

    tar_path = tmp_path / "obs-oj-bundle.tar.gz"
    pack = subprocess.run(
        [str(odkn_bin), "pack", str(LIVE_ODKN_DIR), "-o", str(tar_path)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert pack.returncode == 0, f"odkn pack failed:\n{pack.stdout}\n{pack.stderr}"
    assert tar_path.exists()

    ver = subprocess.run(
        [
            str(odkn_bin),
            "verify",
            "--all",
            "--min-trust",
            "discovery",
            "--no-default-trust-config",
            str(tar_path),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ver.returncode == 0, f"odkn verify failed:\n{ver.stdout}\n{ver.stderr}"
    ver_items = json.loads(ver.stdout)
    assert len(ver_items) >= 70
    assert all(item["ok"] is True for item in ver_items)


@pytest.mark.skipif(
    not (LIVE_ODKN_DIR / "computations").exists(),
    reason="Live odkn/computations not built",
)
def test_live_duckdb_attested_computations() -> None:
    prev_cwd = Path.cwd()
    os.chdir(REPO_ROOT)
    try:
        con = duckdb.connect()
        try:
            # 1. reconciliar_feminicidios_ley348.md
            sql1 = _extract_single_sql_fence(
                LIVE_ODKN_DIR / "computations" / "reconciliar_feminicidios_ley348.md"
            )
            assert not FORBIDDEN_SQL_RE.search(sql1)
            rows1 = con.execute(sql1).fetchall()
            assert len(rows1) == 14
            assert sum(r[1] for r in rows1) == 1_423  # fem_dash_nac
            assert sum(r[2] for r in rows1) == 1_429  # fem_dash_dept
            assert sum(r[3] or 0 for r in rows1) == 1_183  # fem_st_total
            assert sum(r[5] for r in rows1) == 21  # fem_st_cuarentena
            assert sum(r[8] for r in rows1) == 552_222  # ley348_total
            assert all(r[9] == 0 for r in rows1)  # delta_ley348_nac == 0
            assert sum(r[11] for r in rows1) == 574  # infanticidios_nac
            assert sum(r[12] for r in rows1) == 1_279  # trata_total

            # 2. indicadores_por_departamento_ine_dpa.md
            sql2 = _extract_single_sql_fence(
                LIVE_ODKN_DIR / "computations" / "indicadores_por_departamento_ine_dpa.md"
            )
            assert not FORBIDDEN_SQL_RE.search(sql2)
            rows2 = con.execute(sql2).fetchall()
            assert len(rows2) == 11
            codes2 = [r[0] for r in rows2]
            assert codes2[:9] == [f"{i:02d}" for i in range(1, 10)]
            assert "1:0_CUARENTENA_ST" in codes2
            assert "1:0_NACIONAL" in codes2
            assert sum(r[3] or 0 for r in rows2) == 11_312_620
            assert sum(r[5] for r in rows2) == 1_183
            assert sum(r[6] for r in rows2) == 552_222

            # 3. comparar_delitos_obs_vs_obscd.md
            sql3 = _extract_single_sql_fence(
                LIVE_ODKN_DIR / "computations" / "comparar_delitos_obs_vs_obscd.md"
            )
            assert not FORBIDDEN_SQL_RE.search(sql3)
            rows3 = con.execute(sql3).fetchall()
            delito_rows = [r for r in rows3 if r[0] == "delito"]
            rel_rows = [r for r in rows3 if r[0] == "relacion_agresor"]
            assert len(delito_rows) == 22
            assert len(rel_rows) == 10
            assert sum(r[6] for r in delito_rows) == 556_682
            assert sum(r[6] for r in rel_rows) == 463

            # 4. densidad_servicios_atencion_vs_denuncias.md
            sql4 = _extract_single_sql_fence(
                LIVE_ODKN_DIR / "computations" / "densidad_servicios_atencion_vs_denuncias.md"
            )
            assert not FORBIDDEN_SQL_RE.search(sql4)
            cur4 = con.execute(sql4)
            cols4 = [desc[0] for desc in cur4.description]
            rows4 = cur4.fetchall()
            assert len(rows4) == 10
            assert "acoso_politico" not in cols4
            assert {"acoso_acobol", "acoso_oep", "acoso_mp"}.issubset(set(cols4))
            idx4 = {name: i for i, name in enumerate(cols4)}
            assert sum(r[idx4["total_puntos"]] for r in rows4) == 132
            assert sum(r[idx4["oficinas_fisicas"]] for r in rows4) == 120
            assert sum(r[idx4["lineas_gratuitas"]] for r in rows4) == 12
            assert sum(r[idx4["felcv"]] for r in rows4) == 76
            assert sum(r[idx4["sepdavi"]] for r in rows4) == 8
            assert sum(r[idx4["sepdep"]] for r in rows4) == 18
            assert sum(r[idx4["fiscalia"]] for r in rows4) == 30
            assert sum(r[idx4["acoso_acobol"]] for r in rows4) == 721
            assert sum(r[idx4["acoso_oep"]] for r in rows4) == 346
            assert sum(r[idx4["acoso_mp"]] for r in rows4) == 253
        finally:
            con.close()
    finally:
        os.chdir(prev_cwd)


@pytest.mark.skipif(
    not (LIVE_ODKN_DIR / "datasets" / "acoso_politico.md").exists(),
    reason="Live odkn/datasets/acoso_politico.md not built",
)
def test_acoso_politico_temporal_bounds_match_csv_ground_truth() -> None:
    csv_path = LIVE_ODKN_DIR / "datasets" / "data" / "acoso_politico.csv"
    md_path = LIVE_ODKN_DIR / "datasets" / "acoso_politico.md"

    by_inst_dim: dict[tuple[str, str], tuple[set[int], int]] = {}
    with csv_path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            key = (row["fuente_institucional"], row["dimension"])
            years, total = by_inst_dim.get(key, (set(), 0))
            years.add(int(row["anio"]))
            total += int(row["cantidad"])
            by_inst_dim[key] = (years, total)

    acobol_total_years, acobol_total = by_inst_dim[("ACOBOL", "total_anual")]
    acobol_dept_years, acobol_dept = by_inst_dim[("ACOBOL", "departamento")]
    oep_total_years, oep_total = by_inst_dim[("OEP", "total_anual")]
    oep_dept_years, oep_dept = by_inst_dim[("OEP", "departamento")]
    mp_dept_years, mp_dept = by_inst_dim[("Ministerio Público", "departamento")]

    assert (min(acobol_total_years), max(acobol_total_years), acobol_total) == (2018, 2024, 838)
    assert (min(acobol_dept_years), max(acobol_dept_years), acobol_dept) == (2019, 2024, 721)
    assert (min(oep_total_years), max(oep_total_years), oep_total) == (2016, 2024, 346)
    assert (min(oep_dept_years), max(oep_dept_years), oep_dept) == (2016, 2024, 346)
    assert (min(mp_dept_years), max(mp_dept_years), mp_dept) == (2025, 2026, 253)

    md_text = md_path.read_text(encoding="utf-8")
    _, fm_raw, body = md_text.split("---\n", 2)
    fm = yaml.safe_load(fm_raw)

    assert "ACOBOL (2018-2024)" in fm["description"]
    assert "Órgano Electoral Plurinacional (2016-2024)" in fm["description"]
    assert "Ministerio Público (2025-2026)" in fm["description"]
    assert "ACOBOL (2016-2024)" not in fm["description"]
    assert "Órgano Electoral Plurinacional (2018-2024)" not in fm["description"]

    assert "`ACOBOL` 2018–2024: `838`" in body
    assert "2019–2024" in body
    assert "`721`" in body
    assert "`OEP` 2016–2024: `346`" in body
    assert "`Ministerio Público` 2025–2026: `253`" in body
    assert "`ACOBOL` 2016–2024" not in body
    assert "`OEP` 2018–2024" not in body


@pytest.mark.skipif(
    not (LIVE_ODKN_DIR / "index.md").exists(),
    reason="Live odkn/ bundle not built",
)
def test_live_mcp_serve_ndjson_smoke() -> None:
    odkn_bin = Path(sys.executable).parent / "odkn"
    requests_ndjson = "\n".join(
        json.dumps(req)
        for req in (
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "list_concepts", "arguments": {}},
            },
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "get_concept",
                    "arguments": {"concept_id": "datasets/feminicidios_series"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "get_schema_markdown",
                    "arguments": {"concept_id": "datasets/feminicidios_series"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "get_access_descriptor",
                    "arguments": {"concept_id": "datasets/feminicidios_series"},
                },
            },
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "get_governance_hint",
                    "arguments": {"concept_id": "datasets/feminicidios_series"},
                },
            },
        )
    ) + "\n"

    proc = subprocess.run(
        [
            str(odkn_bin),
            "mcp",
            "serve",
            "--bundle",
            str(LIVE_ODKN_DIR),
            "--min-trust",
            "discovery",
            "--no-default-trust-config",
        ],
        input=requests_ndjson,
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"odkn mcp serve failed:\n{proc.stderr}"
    responses = [json.loads(line) for line in proc.stdout.strip().splitlines()]
    assert len(responses) == 7

    init_res = responses[0]["result"]
    assert init_res["serverInfo"]["name"] == "odkn-mcp"
    assert init_res["capabilities"]["experimental"]["odkn"]["bundle_tlp_ceiling"] == TLP_CLEAR

    tool_names = {t["name"] for t in responses[1]["result"]["tools"]}
    assert {
        "list_concepts",
        "get_concept",
        "get_schema_markdown",
        "get_access_descriptor",
        "get_governance_hint",
    }.issubset(tool_names)

    concepts = responses[2]["result"]["concepts"]
    assert "datasets/feminicidios_series" in concepts
    assert "crosswalks/obs_departamentos_a_ine_dpa" in concepts
    assert "computations/reconciliar_feminicidios_ley348" in concepts

    concept_res = responses[3]["result"]
    assert concept_res["tlp"] == TLP_CLEAR
    assert concept_res["restricted"] is False
    assert concept_res["degraded_layers"] == {}

    schema_res = responses[4]["result"]
    assert schema_res["concept_id"] == "datasets/feminicidios_series"
    assert "## Schema Index" in schema_res["markdown"]
    assert "variables/codigo_ine_municipio.md" in schema_res["markdown"]

    assert responses[5]["result"]["descriptor"]["schema_version"] == "0.4"
    assert responses[6]["result"]["hint"]["authoritative"] is False
    assert responses[6]["result"]["hint"]["access_tier_hint"] == "L0"


@pytest.mark.skipif(
    not LIVE_PROCESSED_DIR.exists(),
    reason="Processed M2 data not present",
)
def test_offline_determinism_and_clean_rebuild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
    monkeypatch.setenv("ALL_PROXY", "http://127.0.0.1:1")

    out_a = tmp_path / "odkn_a"
    out_b = tmp_path / "odkn_b"

    # Seed an orphan stale file in out_a to confirm clean-slate rebuild removes it
    out_a.mkdir(parents=True)
    orphan = out_a / "stale_orphan.md"
    orphan.write_text("stale\n", encoding="utf-8")

    summary_a = run_build_odkn(
        processed_dir=LIVE_PROCESSED_DIR,
        raw_dir=LIVE_RAW_DIR,
        ref_dir=LIVE_REF_DIR,
        odkn_dir=out_a,
    )
    summary_b = run_build_odkn(
        processed_dir=LIVE_PROCESSED_DIR,
        raw_dir=LIVE_RAW_DIR,
        ref_dir=LIVE_REF_DIR,
        odkn_dir=out_b,
    )

    assert not orphan.exists(), "Stale orphan file survived rebuild"
    assert summary_a.total_files == summary_b.total_files
    assert summary_a.total_bytes == summary_b.total_bytes
    assert _hash_tree(out_a) == _hash_tree(out_b)


@pytest.mark.skipif(
    not (LIVE_RAW_DIR / "manifest.json").exists(),
    reason="Raw snapshot not present",
)
def test_cli_all_skip_extract_end_to_end_isolated(tmp_path: Path) -> None:
    runner = CliRunner()
    proc_tmp = tmp_path / "processed"
    odkn_tmp = tmp_path / "odkn"
    result = runner.invoke(
        cli,
        [
            "all",
            "--skip-extract",
            "--raw-dir",
            str(LIVE_RAW_DIR),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--processed-dir",
            str(proc_tmp),
            "--odkn-dir",
            str(odkn_tmp),
        ],
    )
    assert result.exit_code == 0, f"obs-oj all --skip-extract failed:\n{result.output}"
    assert (odkn_tmp / "index.md").exists()
    assert (odkn_tmp / ".odkn" / "drift" / "_run.json").exists()


def test_cli_build_odkn_and_all_missing_or_non_dir_inputs_exit_cleanly(tmp_path: Path) -> None:
    """build-odkn and all --skip-extract exit cleanly without tracebacks or partial files."""
    runner = CliRunner()

    # 1. build-odkn with nonexistent --processed-dir
    out_missing = tmp_path / "odkn_missing_proc"
    res_missing = runner.invoke(
        cli,
        [
            "build-odkn",
            "--processed-dir",
            str(tmp_path / "missing_processed"),
            "--odkn-dir",
            str(out_missing),
        ],
    )
    assert res_missing.exit_code != 0
    assert "Traceback (most recent call last)" not in res_missing.output
    assert "Error:" in res_missing.output
    assert "Processed data directory not found" in res_missing.output
    assert not (out_missing / "index.md").exists()
    assert not out_missing.exists()

    # 2. build-odkn with regular file passed as --processed-dir
    regular_file = tmp_path / "not_a_dir.txt"
    regular_file.write_text("file\n", encoding="utf-8")
    out_file = tmp_path / "odkn_file_proc"
    res_file = runner.invoke(
        cli,
        [
            "build-odkn",
            "--processed-dir",
            str(regular_file),
            "--odkn-dir",
            str(out_file),
        ],
    )
    assert res_file.exit_code != 0
    assert "Traceback (most recent call last)" not in res_file.output
    assert "Error:" in res_file.output
    assert "not a directory" in res_file.output
    assert not out_file.exists()

    # 3. all --skip-extract with missing --raw-dir (invokes transform_cmd via ctx.invoke)
    proc_all = tmp_path / "all_proc"
    odkn_all = tmp_path / "all_odkn"
    res_all = runner.invoke(
        cli,
        [
            "all",
            "--skip-extract",
            "--raw-dir",
            str(tmp_path / "missing_raw_for_all"),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--processed-dir",
            str(proc_all),
            "--odkn-dir",
            str(odkn_all),
        ],
    )
    assert res_all.exit_code != 0
    assert "Traceback (most recent call last)" not in res_all.output
    assert "Error:" in res_all.output
    assert "Raw snapshot directory does not exist" in res_all.output
    assert not proc_all.exists()
    assert not odkn_all.exists()


def test_cli_build_odkn_pre_mutation_validation_and_all_fast_fail(tmp_path: Path) -> None:
    """build-odkn validates inputs before mutating odkn_dir; all fails fast on bad odkn_dir."""
    runner = CliRunner()

    # 1. Empty --processed-dir against a FRESH --odkn-dir -> 0 dirs/files created
    empty_proc = tmp_path / "empty_proc"
    empty_proc.mkdir()
    fresh_odkn = tmp_path / "fresh_odkn"
    res_fresh = runner.invoke(
        cli,
        [
            "build-odkn",
            "--processed-dir",
            str(empty_proc),
            "--raw-dir",
            str(LIVE_RAW_DIR),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--odkn-dir",
            str(fresh_odkn),
        ],
    )
    assert res_fresh.exit_code != 0
    assert "Traceback (most recent call last)" not in res_fresh.output
    assert "Error:" in res_fresh.output
    assert "Missing processed CSV required for ODKN build" in res_fresh.output
    assert not fresh_odkn.exists()

    # 2. Empty --processed-dir against a PRE-POPULATED --odkn-dir -> existing sentinel preserved!
    prepop_odkn = tmp_path / "prepop_odkn"
    prepop_odkn.mkdir()
    sentinel = prepop_odkn / "existing_marker.txt"
    sentinel.write_text("do-not-wipe\n", encoding="utf-8")
    res_prepop = runner.invoke(
        cli,
        [
            "build-odkn",
            "--processed-dir",
            str(empty_proc),
            "--raw-dir",
            str(LIVE_RAW_DIR),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--odkn-dir",
            str(prepop_odkn),
        ],
    )
    assert res_prepop.exit_code != 0
    assert "Traceback (most recent call last)" not in res_prepop.output
    assert "Error:" in res_prepop.output
    assert "Missing processed CSV required for ODKN build" in res_prepop.output
    assert sentinel.exists(), "Pre-existing file in --odkn-dir was destructively wiped!"
    assert sentinel.read_text(encoding="utf-8") == "do-not-wipe\n"
    assert [p.name for p in prepop_odkn.iterdir()] == ["existing_marker.txt"]

    # 3. Regular file passed as --raw-dir or --ref-dir to build-odkn -> clean NotADirectoryError
    file_sentinel = tmp_path / "file_sentinel.txt"
    file_sentinel.write_text("sentinel\n", encoding="utf-8")
    out_bad_raw = tmp_path / "odkn_bad_raw"
    res_bad_raw = runner.invoke(
        cli,
        [
            "build-odkn",
            "--processed-dir",
            str(LIVE_PROCESSED_DIR),
            "--raw-dir",
            str(file_sentinel),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--odkn-dir",
            str(out_bad_raw),
        ],
    )
    assert res_bad_raw.exit_code != 0
    assert "Traceback (most recent call last)" not in res_bad_raw.output
    assert "Error:" in res_bad_raw.output
    assert "not a directory" in res_bad_raw.output
    assert not out_bad_raw.exists()

    out_bad_ref = tmp_path / "odkn_bad_ref"
    res_bad_ref = runner.invoke(
        cli,
        [
            "build-odkn",
            "--processed-dir",
            str(LIVE_PROCESSED_DIR),
            "--raw-dir",
            str(LIVE_RAW_DIR),
            "--ref-dir",
            str(file_sentinel),
            "--odkn-dir",
            str(out_bad_ref),
        ],
    )
    assert res_bad_ref.exit_code != 0
    assert "Traceback (most recent call last)" not in res_bad_ref.output
    assert "Error:" in res_bad_ref.output
    assert "not a directory" in res_bad_ref.output
    assert not out_bad_ref.exists()

    # 4. obs-oj all --skip-extract --odkn-dir <file> fails fast before writing processed files
    proc_should_not_exist = tmp_path / "proc_fast_fail"
    res_all_bad_odkn = runner.invoke(
        cli,
        [
            "all",
            "--skip-extract",
            "--raw-dir",
            str(LIVE_RAW_DIR),
            "--ref-dir",
            str(LIVE_REF_DIR),
            "--processed-dir",
            str(proc_should_not_exist),
            "--odkn-dir",
            str(file_sentinel),
        ],
    )
    assert res_all_bad_odkn.exit_code != 0
    assert "Traceback (most recent call last)" not in res_all_bad_odkn.output
    assert "Error:" in res_all_bad_odkn.output
    assert "not a directory" in res_all_bad_odkn.output
    assert not proc_should_not_exist.exists()
    assert file_sentinel.read_text(encoding="utf-8") == "sentinel\n"


@pytest.mark.skipif(
    not (LIVE_ODKN_DIR / "index.md").exists(),
    reason="Live odkn/ bundle not built",
)
def test_layer1_statutory_linkage_and_biblioteca_reciprocity() -> None:
    """All 4 Bolivian violence statutes are linked in Layer 1 and infanticidios <-> BJ match."""
    layer1_texts: list[str] = []
    for subdir in ("concepts", "datasets", "classifications", "rules"):
        for md_path in sorted((LIVE_ODKN_DIR / subdir).glob("*.md")):
            if md_path.name == "index.md":
                continue
            layer1_texts.append(md_path.read_text(encoding="utf-8"))
    combined = "\n".join(layer1_texts)

    for statute in ("Ley N° 348", "Ley N° 548", "Ley N° 263", "Ley N° 243"):
        assert statute in combined, f"Expected {statute!r} in Layer 1 semantic graph"

    inf_concept_text = (LIVE_ODKN_DIR / "concepts" / "infanticidio.md").read_text(encoding="utf-8")
    _, inf_concept_fm_raw, _ = inf_concept_text.split("---\n", 2)
    inf_concept_fm = yaml.safe_load(inf_concept_fm_raw)
    assert "Ley N° 548" in inf_concept_text
    assert "ley-548" in inf_concept_fm["tags"]

    delitos_cls_text = (LIVE_ODKN_DIR / "classifications" / "delitos_genero.md").read_text(
        encoding="utf-8"
    )
    _, delitos_cls_fm_raw, _ = delitos_cls_text.split("---\n", 2)
    delitos_cls_fm = yaml.safe_load(delitos_cls_fm_raw)
    assert "Ley N° 548" in delitos_cls_fm["description"]
    assert "ley-548" in delitos_cls_fm["tags"]

    inf_ds_text = (LIVE_ODKN_DIR / "datasets" / "infanticidios.md").read_text(encoding="utf-8")
    _, inf_ds_fm_raw, _ = inf_ds_text.split("---\n", 2)
    inf_ds_fm = yaml.safe_load(inf_ds_fm_raw)
    assert "Ley N° 548" in inf_ds_text
    assert "ley-548" in inf_ds_fm["tags"]
    assert {
        "predicate": "skos:related",
        "path": "/datasets/biblioteca_juridica.md",
    } in inf_ds_fm["x-odkn"]["relations"]

    bj_ds_text = (LIVE_ODKN_DIR / "datasets" / "biblioteca_juridica.md").read_text(encoding="utf-8")
    _, bj_ds_fm_raw, _ = bj_ds_text.split("---\n", 2)
    bj_ds_fm = yaml.safe_load(bj_ds_fm_raw)
    assert {
        "predicate": "skos:related",
        "path": "/datasets/infanticidios.md",
    } in bj_ds_fm["x-odkn"]["relations"]


@pytest.mark.tier5
def test_validate_csv_against_schema_rejects_all_malformed_cases(tmp_path: Path) -> None:
    """validate_csv_against_schema enforces UTF-8, NUL, header, >=1 row, width, and FieldSpecs."""
    from obs_oj.odkn_builder.plane0 import FieldSpec, validate_csv_against_schema

    fields = (
        FieldSpec("id", "string", True, "ID", unique=True),
        FieldSpec("n", "integer", True, "Count"),
        FieldSpec("score", "number", False, "Score"),
        FieldSpec("flag", "boolean", True, "Flag"),
        FieldSpec("kind", "string", True, "Kind", enum=("a", "b")),
        FieldSpec("dt", "date", False, "Date"),
    )

    valid_csv = tmp_path / "valid.csv"
    valid_csv.write_text("id,n,score,flag,kind,dt\n1,42,3.14,true,a,2026-01-15\n", encoding="utf-8")
    assert validate_csv_against_schema(valid_csv, fields) == 1

    bad_payloads: list[tuple[str, bytes]] = [
        ("nul_byte", b"id,n,score,flag,kind,dt\n1\x00,1,1.0,true,a,\n"),
        ("bad_utf8", b"id,n,score,flag,kind,dt\n\xff\xfe,1,1.0,true,a,\n"),
        ("wrong_header", b"wrong,n,score,flag,kind,dt\n1,1,1.0,true,a,\n"),
        ("zero_rows", b"id,n,score,flag,kind,dt\n"),
        ("ragged_row", b"id,n,score,flag,kind,dt\n1,1,1.0\n"),
        ("missing_required", b"id,n,score,flag,kind,dt\n,1,1.0,true,a,\n"),
        ("bad_int", b"id,n,score,flag,kind,dt\n1,abc,1.0,true,a,\n"),
        ("bad_float", b"id,n,score,flag,kind,dt\n1,1,notnum,true,a,\n"),
        ("nan_float", b"id,n,score,flag,kind,dt\n1,1,nan,true,a,\n"),
        ("bad_bool", b"id,n,score,flag,kind,dt\n1,1,1.0,yes,a,\n"),
        ("bad_enum", b"id,n,score,flag,kind,dt\n1,1,1.0,true,z,\n"),
        ("bad_date", b"id,n,score,flag,kind,dt\n1,1,1.0,true,a,2026-13-45\n"),
        ("dup_unique", b"id,n,score,flag,kind,dt\n1,1,1.0,true,a,\n1,2,2.0,false,b,\n"),
    ]
    for name, payload in bad_payloads:
        path = tmp_path / f"{name}.csv"
        path.write_bytes(payload)
        with pytest.raises(ValueError, match=r".+"):
            validate_csv_against_schema(path, fields)


@pytest.mark.tier5
def test_load_source_extracted_at_rejects_non_object_json_and_is_tz_deterministic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Non-object JSON raises ValueError and naive ISO timestamps are TZ-independent UTC."""
    import time

    from obs_oj.odkn_builder.common import load_source_extracted_at

    # 1. Non-object raw manifest.json
    raw1 = tmp_path / "raw1"
    raw1.mkdir()
    (raw1 / "manifest.json").write_text("[]\n", encoding="utf-8")
    proc1 = tmp_path / "proc1"
    proc1.mkdir()
    with pytest.raises(ValueError, match="Expected JSON object"):
        load_source_extracted_at(raw1, proc1)

    # 2. Non-object reconciliation_report.json when raw manifest absent
    raw2 = tmp_path / "raw2"
    raw2.mkdir()
    proc2 = tmp_path / "proc2"
    proc2.mkdir()
    (proc2 / "reconciliation_report.json").write_text("[]\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Expected JSON object"):
        load_source_extracted_at(raw2, proc2)

    # 3. Naive ISO timestamp deterministic across TZ=UTC vs TZ=America/La_Paz
    raw3 = tmp_path / "raw3"
    raw3.mkdir()
    (raw3 / "manifest.json").write_text(
        '{"extracted_at": "2026-01-01T12:00:00"}\n', encoding="utf-8"
    )
    results: list[str] = []
    for tz in ("UTC", "America/La_Paz"):
        monkeypatch.setenv("TZ", tz)
        if hasattr(time, "tzset"):
            time.tzset()
        ts_str, _ = load_source_extracted_at(raw3, proc1)
        results.append(ts_str)
    if hasattr(time, "tzset"):
        monkeypatch.delenv("TZ", raising=False)
        time.tzset()
    assert results == ["2026-01-01T12:00:00Z", "2026-01-01T12:00:00Z"]


@pytest.mark.tier5
def test_validate_csv_against_schema_rejects_non_ascii_digits_formula_ipi_and_non_iso_dates(
    tmp_path: Path,
) -> None:
    """Strict ASCII int/float/date regexes, IPI scan, and string formula checks block bypasses."""
    from obs_oj.odkn_builder.plane0 import FieldSpec, validate_csv_against_schema

    fields = (
        FieldSpec("id", "string", True, "Identifier", unique=True),
        FieldSpec("n", "integer", True, "Count"),
        FieldSpec("lat", "number", False, "Latitude"),
        FieldSpec("label", "string", False, "Label"),
        FieldSpec("dt", "date", False, "Date"),
    )

    # Legitimate negative coordinate (-16.5) and ISO date pass
    good = tmp_path / "good.csv"
    good.write_text("id,n,lat,label,dt\n1,2026,-16.5,Mujeres,2026-01-15\n", encoding="utf-8")
    assert validate_csv_against_schema(good, fields) == 1

    bad_cases: list[tuple[str, str]] = [
        ("arabic_int", "id,n,lat,label,dt\n1,٢٠٢٦,-16.5,Mujeres,2026-01-15\n"),
        ("underscore_float", "id,n,lat,label,dt\n1,2026,-1_6.5,Mujeres,2026-01-15\n"),
        ("space_float", "id,n,lat,label,dt\n1,2026, -16.5 ,Mujeres,2026-01-15\n"),
        ("compact_date", "id,n,lat,label,dt\n1,2026,-16.5,Mujeres,20260101\n"),
        ("week_date", "id,n,lat,label,dt\n1,2026,-16.5,Mujeres,2026-W01-1\n"),
        ("formula_string", "id,n,lat,label,dt\n1,2026,-16.5,=CMD|' /C calc'!A0,2026-01-15\n"),
        ("ipi_string", "id,n,lat,label,dt\n1,2026,-16.5,Mujeres\u200b,2026-01-15\n"),
    ]
    for name, content in bad_cases:
        p = tmp_path / f"{name}.csv"
        p.write_text(content, encoding="utf-8")
        with pytest.raises(ValueError, match=r".+"):
            validate_csv_against_schema(p, fields)


@pytest.mark.tier5
@pytest.mark.skipif(
    not LIVE_PROCESSED_DIR.exists(),
    reason="Processed M2 data not present",
)
def test_run_build_odkn_atomic_staging_preserves_existing_dir_on_late_validation_failure(
    tmp_path: Path,
) -> None:
    """Late validation failure (overlapping crosswalk intervals) leaves existing odkn_dir intact."""
    import shutil

    proc_copy = tmp_path / "processed"
    shutil.copytree(LIVE_PROCESSED_DIR, proc_copy)

    # Inject overlapping temporal interval that passes CSV schema but fails odkn validate
    cw_path = proc_copy / "crosswalks" / "obs_estados_causa_canonico.csv"
    lines = cw_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) >= 2
    lines.append(lines[1])  # exact duplicate overlapping interval for same source_code
    cw_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 1. Pre-existing directory with sentinel
    existing = tmp_path / "existing_odkn"
    existing.mkdir()
    sentinel = existing / "sentinel.txt"
    sentinel.write_text("KEEP_ME\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="ODKN strict validation failed"):
        run_build_odkn(
            processed_dir=proc_copy,
            raw_dir=LIVE_RAW_DIR,
            ref_dir=LIVE_REF_DIR,
            odkn_dir=existing,
        )
    assert sentinel.read_text(encoding="utf-8") == "KEEP_ME\n"
    assert [p.name for p in existing.iterdir()] == ["sentinel.txt"]

    # 2. Nonexistent target must not be created
    nonexistent = tmp_path / "never_created"
    with pytest.raises(RuntimeError, match="ODKN strict validation failed"):
        run_build_odkn(
            processed_dir=proc_copy,
            raw_dir=LIVE_RAW_DIR,
            ref_dir=LIVE_REF_DIR,
            odkn_dir=nonexistent,
        )
    assert not nonexistent.exists()

    # 3. No leftover .obs_oj_odkn_* staging directories
    assert list(tmp_path.glob(".obs_oj_odkn_*")) == []


@pytest.mark.tier5
def test_validate_csv_against_schema_rejects_csv_error_int64_overflow_and_invalid_intervals(
    tmp_path: Path,
) -> None:
    """B3-03: csv.Error, BIGINT overflow, and valid_to <= valid_from raise ValueError."""
    from obs_oj.odkn_builder.plane0 import FieldSpec, validate_csv_against_schema

    fields = (
        FieldSpec("code", "string", True, "Code", unique=True),
        FieldSpec("n", "integer", True, "Count"),
        FieldSpec("valid_from", "date", True, "Valid from"),
        FieldSpec("valid_to", "date", False, "Valid to"),
    )

    # Valid boundary BIGINT values and valid half-open interval pass
    ok_csv = tmp_path / "ok.csv"
    ok_csv.write_text(
        "code,n,valid_from,valid_to\n"
        f"A,{(1 << 63) - 1},2013-01-01,2026-01-01\n"
        f"B,{-(1 << 63)},2026-01-01,\n",
        encoding="utf-8",
    )
    assert validate_csv_against_schema(ok_csv, fields) == 2

    # 1. Oversized CSV cell (>131,072 bytes) -> ValueError (never raw _csv.Error)
    huge_csv = tmp_path / "huge.csv"
    huge_csv.write_text(
        "code,n,valid_from,valid_to\n" + ("X" * 140_000) + ",1,2020-01-01,\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Malformed CSV"):
        validate_csv_against_schema(huge_csv, fields)

    # 2. Signed 64-bit BIGINT overflows
    for bad_int in ("99999999999999999999999", str(1 << 63), str(-(1 << 63) - 1)):
        ov_csv = tmp_path / f"ov_{abs(hash(bad_int))}.csv"
        ov_csv.write_text(
            f"code,n,valid_from,valid_to\nA,{bad_int},2020-01-01,\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="BIGINT"):
            validate_csv_against_schema(ov_csv, fields)

    # 3. Inverted and zero-width half-open [valid_from, valid_to) intervals
    for label, vf, vt in (
        ("inverted", "2026-01-01", "2020-01-01"),
        ("zero_width", "2026-01-01", "2026-01-01"),
    ):
        iv_csv = tmp_path / f"{label}.csv"
        iv_csv.write_text(
            f"code,n,valid_from,valid_to\nA,1,{vf},{vt}\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="Invalid half-open interval"):
            validate_csv_against_schema(iv_csv, fields)


@pytest.mark.tier5
def test_publish_staged_dir_rolls_back_on_mid_swap_failure_and_readonly_subdir(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """B3-01: _publish_staged_dir preserves 100% of existing files on permission or swap error."""
    import os

    from obs_oj.odkn_builder.pipeline import _publish_staged_dir

    # Case 1: Pre-flight catches read-only subdirectory before mutating any of 20 writable files
    target = tmp_path / "target_ro"
    target.mkdir()
    for i in range(20):
        (target / f"file_{i:02d}.txt").write_text(f"keep-{i}\n", encoding="utf-8")
    locked = target / "locked_sub"
    locked.mkdir()
    (locked / "inner.txt").write_text("inner\n", encoding="utf-8")
    locked.chmod(0o555)

    stage = tmp_path / "stage_ro"
    stage.mkdir()
    (stage / "new.txt").write_text("new\n", encoding="utf-8")

    try:
        with pytest.raises(PermissionError):
            _publish_staged_dir(stage, target)
        for i in range(20):
            assert (target / f"file_{i:02d}.txt").read_text(encoding="utf-8") == f"keep-{i}\n"
        assert list(tmp_path.glob(".obs_oj_odkn_bak_*")) == []
    finally:
        locked.chmod(0o755)

    # Case 2: Simulated failure mid-swap restores every backed-up child and cleans up backup_dir
    target2 = tmp_path / "target_mid"
    target2.mkdir()
    (target2 / "a.txt").write_text("orig-a\n", encoding="utf-8")
    (target2 / "b.txt").write_text("orig-b\n", encoding="utf-8")

    stage2 = tmp_path / "stage_mid"
    stage2.mkdir()
    (stage2 / "x.txt").write_text("new-x\n", encoding="utf-8")
    (stage2 / "y.txt").write_text("new-y\n", encoding="utf-8")

    real_replace = os.replace
    calls = 0

    def flaky_replace(src: object, dst: object) -> None:
        nonlocal calls
        calls += 1
        # Fail after backing up a.txt + b.txt and moving x.txt into target2 (4th call = y.txt)
        if calls == 4:
            raise OSError("Simulated I/O failure mid-swap")
        real_replace(src, dst)  # type: ignore[arg-type]

    monkeypatch.setattr(os, "replace", flaky_replace)
    with pytest.raises(OSError, match="Simulated I/O failure mid-swap"):
        _publish_staged_dir(stage2, target2)

    assert sorted(p.name for p in target2.iterdir()) == ["a.txt", "b.txt"]
    assert (target2 / "a.txt").read_text(encoding="utf-8") == "orig-a\n"
    assert (target2 / "b.txt").read_text(encoding="utf-8") == "orig-b\n"
    assert list(tmp_path.glob(".obs_oj_odkn_bak_*")) == []


@pytest.mark.tier5
def test_load_source_extracted_at_handles_utc_overflow_and_four_digit_sub_1000_year(
    tmp_path: Path,
) -> None:
    """B4-02: Out-of-range UTC offsets raise ValueError; year < 1000 formats as 4-digit RFC3339."""
    from obs_oj.odkn_builder.common import load_source_extracted_at

    proc_dir = tmp_path / "proc"
    proc_dir.mkdir()

    for bad_ts in ("9999-12-31T23:59:59-10:00", "0001-01-01T00:00:00+10:00"):
        raw_dir = tmp_path / f"raw_{abs(hash(bad_ts))}"
        raw_dir.mkdir()
        (raw_dir / "manifest.json").write_text(
            json.dumps({"extracted_at": bad_ts}), encoding="utf-8"
        )
        with pytest.raises(ValueError, match="out of UTC range"):
            load_source_extracted_at(raw_dir, proc_dir)

    raw_old = tmp_path / "raw_old"
    raw_old.mkdir()
    (raw_old / "manifest.json").write_text(
        json.dumps({"extracted_at": "0999-01-01T00:00:00Z"}), encoding="utf-8"
    )
    ts_str, ts_dt = load_source_extracted_at(raw_old, proc_dir)
    assert ts_str == "0999-01-01T00:00:00Z"
    assert ts_dt.year == 999


@pytest.mark.tier5
def test_validate_csv_against_schema_enforces_crosswalk_1_0_and_mapped_semantics(
    tmp_path: Path,
) -> None:
    """B4-03: 1:0 rows need empty target_code & rule_ref; 1:1/N:1 need target_code."""
    from obs_oj.odkn_builder.plane0 import _crosswalk_fields, validate_csv_against_schema

    cw_fields = _crosswalk_fields()
    ok_cw = tmp_path / "ok_cw.csv"
    ok_cw.write_text(
        "source_code,target_code,valid_from,valid_to,cardinality,rule_ref\n"
        "La Paz,02,2013-01-01,,1:1,\n"
        "LPZ,02,2013-01-01,,N:1,\n"
        "Celos,,2013-01-01,,1:0,/rules/cuarentena_st_v1.md\n",
        encoding="utf-8",
    )
    assert validate_csv_against_schema(ok_cw, cw_fields) == 3

    bad_cases = (
        (
            "1_0_nonempty_target",
            "BAD_SRC,01,2013-01-01,,1:0,/rules/cuarentena_st_v1.md\n",
            "must have empty target_code",
        ),
        (
            "1_0_empty_rule_ref",
            "BAD_SRC,,2013-01-01,,1:0,\n",
            "requires non-empty rule_ref",
        ),
        (
            "1_1_empty_target",
            "BAD_SRC,,2013-01-01,,1:1,\n",
            "requires non-empty target_code",
        ),
        (
            "N_1_empty_target",
            "BAD_SRC,,2013-01-01,,N:1,\n",
            "requires non-empty target_code",
        ),
    )
    for label, row_line, expected_err in bad_cases:
        p = tmp_path / f"{label}.csv"
        p.write_text(
            "source_code,target_code,valid_from,valid_to,cardinality,rule_ref\n" + row_line,
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match=expected_err):
            validate_csv_against_schema(p, cw_fields)


@pytest.mark.tier5
def test_layer1_rule_reparacion_dlp_spam_count_matches_reconciliation_report(
    tmp_path: Path,
) -> None:
    """B4-04: Layer 1 rule prose matches the 32 DLP spam blocks in reconciliation_report.json."""
    from obs_oj.odkn_builder.layer1_semantic import build_semantic_concepts

    build_semantic_concepts(tmp_path, "2026-12-21T02:52:43Z")
    rule_text = (
        tmp_path / "rules" / "reparacion_decimales_y_tablas_horizontales.md"
    ).read_text(encoding="utf-8")
    expected_phrase = (
        "32 bloques promocionales inyectados en publicaciones.html y las 5 fichas self_linked"
    )
    assert expected_phrase in rule_text
    assert "5 bloques promocionales" not in rule_text


@pytest.mark.tier5
def test_validate_csv_against_schema_rejects_whitespace_only_required_and_crosswalk_cells(
    tmp_path: Path,
) -> None:
    """B5-01: Whitespace-only rule_ref on 1:0, target_code on 1:1/N:1, and required cells fail."""
    from obs_oj.odkn_builder.plane0 import (
        DATASET_FIELDS,
        _classification_fields,
        _crosswalk_fields,
        validate_csv_against_schema,
    )

    cw_fields = _crosswalk_fields()
    cw_cases = (
        (
            "1_0_whitespace_rule_ref",
            "BAD_SRC,,2013-01-01,,1:0,   \n",
            "requires non-empty rule_ref",
        ),
        (
            "1_0_nbsp_rule_ref",
            "BAD_SRC,,2013-01-01,,1:0,\u00a0\n",
            "requires non-empty rule_ref",
        ),
        (
            "1_0_tab_rule_ref",
            "BAD_SRC,,2013-01-01,,1:0,\t\n",
            "Formula-like cell",
        ),
        (
            "1_0_whitespace_target",
            "BAD_SRC,   ,2013-01-01,,1:0,/rules/cuarentena_st_v1.md\n",
            "must have empty target_code",
        ),
        (
            "1_1_whitespace_target",
            "BAD_SRC,   ,2013-01-01,,1:1,\n",
            "requires non-empty target_code",
        ),
        (
            "N_1_whitespace_target",
            "BAD_SRC,   ,2013-01-01,,N:1,\n",
            "requires non-empty target_code",
        ),
        (
            "whitespace_source_code",
            "   ,01,2013-01-01,,1:1,\n",
            "Missing required value for 'source_code'",
        ),
    )
    for label, row_line, expected_err in cw_cases:
        p = tmp_path / f"cw_{label}.csv"
        p.write_text(
            "source_code,target_code,valid_from,valid_to,cardinality,rule_ref\n" + row_line,
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match=expected_err):
            validate_csv_against_schema(p, cw_fields)

    cls_fields = _classification_fields()
    for label, row_line, expected_col in (
        ("whitespace_code", "   ,Label,,2022-01-01,,\n", "code"),
        ("whitespace_label", "TCP_TEST,   ,,2022-01-01,,\n", "label"),
    ):
        p = tmp_path / f"cls_{label}.csv"
        p.write_text(
            "code,label,parent_code,valid_from,valid_to,notes\n" + row_line,
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match=f"Missing required value for '{expected_col}'"):
            validate_csv_against_schema(p, cls_fields)

    ds_p = tmp_path / "personal_tcp_ws.csv"
    ds_p.write_text(
        "anio,cargo_tcp_raw,cargo_tcp_cod,sexo_raw,sexo_cod,cantidad,fuente_origen\n"
        "2022,   ,TCP_01,Mujeres,SEXO:F,1,test\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Missing required value for 'cargo_tcp_raw'"):
        validate_csv_against_schema(ds_p, DATASET_FIELDS["personal_tcp"])




