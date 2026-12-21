"""Tier 4 Real-World End-User Application Scenarios (10 end-to-end workflows).

Executes complete researcher and datos-bo maintainer workflows against public
CLI, DuckDB, tarfile, and MCP stdio interfaces. All mutating commands write
strictly inside pytest's ``tmp_path`` so the repository working tree is never
dirtied.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import tarfile
from pathlib import Path
from typing import Any

import duckdb
import pytest

from _helpers import (
    BOLIVIA_9_DEPT_NORMS,
    CANONICAL_BASE_URI,
    CANONICAL_CLASSIFICATION_FILES,
    CANONICAL_CROSSWALK_FILES,
    CANONICAL_DATASET_FILES,
    INE_DEPT_CODES,
    ODKN_DIR,
    PROJECT_ROOT,
    RAW_DIR,
    REF_DIR,
    assert_utf8_no_bom_lf,
    contains_ipi_or_spam,
    extract_fenced_sql,
    find_count_col,
    find_dept_label_col,
    find_ref_csv,
    iter_concept_mds,
    load_all_concepts,
    load_json,
    mcp_stdio_session,
    norm_text,
    parse_frontmatter,
    parse_int_strict,
    read_csv_strict,
    run_cli,
    sha256_file,
)

pytestmark = pytest.mark.tier4


# ===========================================================================
# Scenario 1 — Offline Deterministic Rebuild
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario1_offline_deterministic_rebuild(tmp_path: Path) -> None:
    """Rebuilding transform + build-odkn offline in tmp_path yields byte-identical CSVs & valid bundle."""
    tmp_processed = tmp_path / "processed"
    tmp_odkn = tmp_path / "odkn"

    res_t = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(tmp_processed),
        ],
        timeout=240,
    )
    assert res_t.returncode == 0, (
        f"obs-oj transform failed ({res_t.returncode}):\nSTDOUT:\n{res_t.stdout}\nSTDERR:\n{res_t.stderr}"
    )

    res_b = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(tmp_processed),
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--odkn-dir",
            str(tmp_odkn),
        ],
        timeout=240,
    )
    assert res_b.returncode == 0, (
        f"obs-oj build-odkn failed ({res_b.returncode}):\nSTDOUT:\n{res_b.stdout}\nSTDERR:\n{res_b.stderr}"
    )

    # All 34 canonical vendored CSVs must be byte-identical to PROJECT_ROOT/odkn/
    groups = [
        ("datasets/data", CANONICAL_DATASET_FILES),
        ("classifications/data", CANONICAL_CLASSIFICATION_FILES),
        ("crosswalks/data", CANONICAL_CROSSWALK_FILES),
    ]
    for rel_dir, files in groups:
        for fname in files:
            orig = ODKN_DIR / rel_dir / fname
            rebuilt = tmp_odkn / rel_dir / fname
            assert sha256_file(rebuilt) == sha256_file(orig), (
                f"Non-deterministic CSV output on rebuild: {rel_dir}/{fname}"
            )

    # Concept ID sets must match
    orig_concepts = set(load_all_concepts(ODKN_DIR).keys())
    rebuilt_concepts = set(load_all_concepts(tmp_odkn).keys())
    assert rebuilt_concepts == orig_concepts, (
        f"Concept set drift on rebuild: diff={rebuilt_concepts ^ orig_concepts}"
    )

    # Reconciliation report emitted & valid
    rebuilt_report = load_json(tmp_processed / "reconciliation_report.json")
    assert "1183" in json.dumps(rebuilt_report) and "9220" in json.dumps(rebuilt_report)

    # Strict ODKN validation passes on rebuilt bundle
    res_v = run_cli(["odkn", "validate", "--check-crosswalk", "--strict", "--json", str(tmp_odkn)])
    assert res_v.returncode == 0, (
        f"odkn validate failed on rebuilt bundle:\nSTDOUT:\n{res_v.stdout}\nSTDERR:\n{res_v.stderr}"
    )
    assert json.loads(res_v.stdout) == []


# ===========================================================================
# Scenario 2 — Dual Strict Validation (OKF + ODKN + Schema Index)
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario2_dual_strict_validation() -> None:
    """Bundle passes validate_okf.py --strict, odkn validate --check-crosswalk --strict, and schema-index --check."""
    res_okf = run_cli(["python", "scripts/validate_okf.py", "--strict", str(ODKN_DIR)])
    assert res_okf.returncode == 0, (
        f"validate_okf.py --strict failed ({res_okf.returncode}):\n"
        f"STDOUT:\n{res_okf.stdout}\nSTDERR:\n{res_okf.stderr}"
    )
    okf_out = (res_okf.stdout + res_okf.stderr).lower()
    assert "0 error" in okf_out and "0 warning" in okf_out, (
        f"Expected '0 errors, 0 warnings' from validate_okf.py --strict, got:\n{okf_out}"
    )

    res_odkn = run_cli(["odkn", "validate", "--check-crosswalk", "--strict", "--json", str(ODKN_DIR)])
    assert res_odkn.returncode == 0, (
        f"odkn validate --check-crosswalk --strict failed ({res_odkn.returncode}):\n"
        f"STDOUT:\n{res_odkn.stdout}\nSTDERR:\n{res_odkn.stderr}"
    )
    findings = json.loads(res_odkn.stdout)
    assert findings == [], f"Expected zero ODKN strict validation findings, got: {findings}"

    res_idx = run_cli(["odkn", "schema-index", "--check", str(ODKN_DIR)])
    assert res_idx.returncode == 0, (
        f"odkn schema-index --check failed ({res_idx.returncode}):\n{res_idx.stdout}\n{res_idx.stderr}"
    )


# ===========================================================================
# Scenario 3 — Live DuckDB Execution of All 4 Attested Computation Queries
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario3_live_duckdb_attested_computations() -> None:
    """All >=4 Attested Computation SQL blocks execute live in DuckDB returning verified analytical results."""
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4, f"Expected >=4 Attested Computations, found {len(comp_mds)}"

    executed_results: dict[str, tuple[list[str], list[tuple[Any, ...]]]] = {}
    prev_cwd = Path.cwd()
    for cp in comp_mds:
        fm, _, _ = parse_frontmatter(cp)
        assert fm is not None and fm.get("type") == "Attested Computation"
        assert fm.get("runtime") == "duckdb"
        sql = extract_fenced_sql(cp)

        # Select working directory matching SQL's relative paths without modifying the SQL
        if "../../data/reference/" in sql or "../datasets/" in sql or "../crosswalks/" in sql:
            exec_cwd = cp.parent
        elif "odkn/" in sql or ("data/reference/" in sql and "../data/reference/" not in sql):
            exec_cwd = PROJECT_ROOT
        else:
            exec_cwd = ODKN_DIR
        search_dirs = list(
            dict.fromkeys([str(exec_cwd), str(PROJECT_ROOT), str(ODKN_DIR), str(cp.parent)])
        )
        search_path_sql = ",".join(search_dirs).replace("'", "''")

        con = duckdb.connect(":memory:")
        try:
            os.chdir(exec_cwd)
            con.execute(f"SET file_search_path = '{search_path_sql}'")
            cur = con.execute(sql)
            cols = [d[0] for d in (cur.description or [])]
            rows = cur.fetchall()
        finally:
            os.chdir(prev_cwd)
            con.close()

        assert len(cols) >= 2, f"Computation {cp.name} returned <2 columns: {cols}"
        assert len(rows) >= 1, f"Computation {cp.name} returned 0 rows"
        executed_results[cp.name] = (cols, rows)

    # Verify core analytical invariants across the underlying vendored bundle tables
    # 1. Trata y Tráfico total == 1,279 across all 9 departments
    trata_cols, trata_rows = read_csv_strict(ODKN_DIR / "datasets" / "data" / "trata_y_trafico.csv")
    td_col = find_dept_label_col(trata_cols)
    tc_col = find_count_col(trata_cols)
    assert td_col and tc_col
    trata_dept_sum = sum(
        parse_int_strict(r[tc_col]) for r in trata_rows if norm_text(r[td_col]) in BOLIVIA_9_DEPT_NORMS
    )
    assert trata_dept_sum == 1279

    # 2. st/v1 total == 1,183 with explicit UNMAPPED/1:0 preservation
    st_cols, st_rows = read_csv_strict(ODKN_DIR / "datasets" / "data" / "feminicidios_microdatos_st.csv")
    sc_col = find_count_col(st_cols)
    assert sc_col and sum(parse_int_strict(r[sc_col]) for r in st_rows) == 1183

    # 3. Victim-support offices >= 120 across all 9 departments
    dir_cols, dir_rows = read_csv_strict(ODKN_DIR / "datasets" / "data" / "directorio_atencion.csv")
    dd_col = find_dept_label_col(dir_cols)
    assert dd_col
    assert len(dir_rows) >= 120
    dir_depts = {norm_text(r[dd_col]) for r in dir_rows if norm_text(r[dd_col]) in BOLIVIA_9_DEPT_NORMS}
    assert dir_depts == BOLIVIA_9_DEPT_NORMS

    # Confirm 9-department INE codes (01..09) appear in at least one executed computation output
    all_output_tokens = {
        str(cell).strip()
        for _, rows in executed_results.values()
        for row in rows
        for cell in row
    }
    assert INE_DEPT_CODES.issubset(all_output_tokens), (
        f"Expected all 9 INE codes 01..09 across executed computation results; missing {INE_DEPT_CODES - all_output_tokens}"
    )


# ===========================================================================
# Scenario 4 — Portable Release Packaging & Verification (odkn pack + verify)
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario4_pack_and_verify_tarball(tmp_path: Path) -> None:
    """odkn pack produces a portable <50 MiB, <2,000-member .tar.gz passing odkn verify discovery."""
    archive = tmp_path / "obs-oj.tar.gz"
    res_pack = run_cli(["odkn", "pack", str(ODKN_DIR), "-o", str(archive)])
    assert res_pack.returncode == 0, (
        f"odkn pack failed ({res_pack.returncode}):\n{res_pack.stdout}\n{res_pack.stderr}"
    )
    assert archive.is_file()
    assert archive.stat().st_size < 50 * 1024 * 1024

    with tarfile.open(archive, "r:gz") as tf:
        members = tf.getmembers()
        file_members = [m for m in members if m.isfile()]
        assert 30 < len(file_members) < 2000, f"Unexpected member count: {len(file_members)}"
        total_uncompressed = sum(m.size for m in file_members)
        assert total_uncompressed < 50 * 1024 * 1024, (
            f"Uncompressed archive exceeds 50 MiB: {total_uncompressed}"
        )
        names = [m.name.lstrip("./") for m in file_members]
        assert not any(n.startswith(".git/") or "/.git/" in n for n in names), (
            "Packed tarball must not contain .git/ entries"
        )
        manifest_members = [m for m in file_members if m.name.endswith(".odkn/manifest.json")]
        assert len(manifest_members) == 1, f"Missing .odkn/manifest.json in tarball: {names[:20]}"
        mf_fh = tf.extractfile(manifest_members[0])
        assert mf_fh is not None
        mf_doc = json.loads(mf_fh.read().decode("utf-8"))
        assert isinstance(mf_doc, dict)

    res_ver = run_cli(
        [
            "odkn",
            "verify",
            "--all",
            "--min-trust",
            "discovery",
            "--no-default-trust-config",
            "--json",
            str(archive),
        ]
    )
    assert res_ver.returncode == 0, (
        f"odkn verify --min-trust discovery failed ({res_ver.returncode}):\n"
        f"STDOUT:\n{res_ver.stdout}\nSTDERR:\n{res_ver.stderr}"
    )
    results = json.loads(res_ver.stdout)
    assert isinstance(results, list) and len(results) >= 30
    failed = [r for r in results if r.get("ok") is not True]
    assert not failed, f"odkn verify failed on concepts: {failed[:5]}"


# ===========================================================================
# Scenario 5 — Live MCP Stdio Agent Consumption (odkn mcp serve)
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario5_live_mcp_stdio_agent_consumption() -> None:
    """Live odkn mcp serve handles initialize, tools/list, list_concepts, get_concept, schema, governance."""
    concepts = load_all_concepts(ODKN_DIR)
    dataset_ids = sorted(
        cid for cid, c in concepts.items() if (c["frontmatter"] or {}).get("type") == "Dataset"
    )
    assert dataset_ids, "No Dataset concepts found for MCP query"
    sample_cid = dataset_ids[0]

    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "obs-oj-e2e", "version": "1.0"},
            },
        },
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
            "params": {"name": "get_concept", "arguments": {"concept_id": sample_cid}},
        },
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "get_schema_markdown", "arguments": {"concept_id": sample_cid}},
        },
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "get_governance_hint", "arguments": {"concept_id": sample_cid}},
        },
    ]

    responses = mcp_stdio_session(ODKN_DIR, requests, min_trust="discovery")
    for resp in responses:
        assert "error" not in resp, f"JSON-RPC error from odkn mcp serve: {resp}"
        assert "result" in resp, f"Missing result in JSON-RPC response: {resp}"

    init_res = responses[0]["result"]
    assert init_res.get("protocolVersion") == "2024-11-05"
    assert init_res.get("serverInfo", {}).get("name") == "odkn-mcp"
    odkn_caps = init_res["capabilities"]["experimental"]["odkn"]
    assert odkn_caps["bundle_tlp_ceiling"] == "TLP:CLEAR", (
        f"Expected MCP bundle_tlp_ceiling == 'TLP:CLEAR', got {odkn_caps!r}"
    )
    assert odkn_caps["restricted"] is False, (
        f"Expected MCP restricted is False, got {odkn_caps!r}"
    )

    tools = responses[1]["result"].get("tools", [])
    tool_names = {t["name"] for t in tools}
    for req_tool in ("list_concepts", "get_concept", "get_schema_markdown", "get_governance_hint"):
        assert req_tool in tool_names, f"Missing MCP tool {req_tool!r}: {tool_names}"

    list_res = responses[2]["result"]
    listed = list_res.get("concepts", [])
    assert len(listed) >= 30, f"Expected >=30 concepts via MCP list_concepts, got {len(listed)}"

    get_res = responses[3]["result"]
    body = str(get_res.get("body", ""))
    assert len(body.strip()) > 0, f"Empty body returned for {sample_cid}"
    assert contains_ipi_or_spam(body) == [], f"IPI/spam in MCP get_concept body for {sample_cid}"
    assert get_res.get("tlp") == "TLP:CLEAR"
    assert get_res.get("allow_external_llm_context") is True

    schema_res = responses[4]["result"]
    assert schema_res.get("derived") is True
    md_tbl = str(schema_res.get("markdown", ""))
    assert "|" in md_tbl and len(md_tbl) > 20

    gov_res = responses[5]["result"]
    hint = gov_res.get("hint", gov_res)
    assert hint.get("authoritative") is False


# ===========================================================================
# Scenario 6 — Cross-Bundle Bolivian DataMesh Strict Join (ine-dpa + obscd)
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario6_datamesh_strict_join_ine_dpa_and_obscd() -> None:
    """Strict DuckDB LEFT JOIN preserves exact row/sum conservation and 100% target alignment."""
    con = duckdb.connect(":memory:")
    try:
        st_csv = ODKN_DIR / "datasets" / "data" / "feminicidios_microdatos_st.csv"
        cw_dept = ODKN_DIR / "crosswalks" / "data" / "obs_departamentos_a_ine_dpa.csv"
        ref_dept = find_ref_csv("departamentos.csv")
        st_cols, _ = read_csv_strict(st_csv)
        st_dcol = find_dept_label_col(st_cols)
        st_ccol = find_count_col(st_cols)
        assert st_dcol and st_ccol

        # Verify case-folded source_code keys never map to conflicting target_code values
        cw_conflicts = con.execute(
            """
            SELECT
                lower(trim(source_code)) AS src_norm,
                COUNT(DISTINCT COALESCE(target_code, '')) AS n_targets
            FROM read_csv_auto(?, all_varchar=true)
            WHERE valid_to = '' OR valid_to IS NULL
            GROUP BY 1
            HAVING COUNT(DISTINCT COALESCE(target_code, '')) <> 1
            """,
            [str(cw_dept)],
        ).fetchall()
        assert cw_conflicts == [], (
            f"Conflicting target_code across case variants in {cw_dept.name}: {cw_conflicts}"
        )

        # Strict LEFT JOIN of st/v1 -> deduplicated obs_departamentos_a_ine_dpa -> ine-dpa departamentos.csv
        q_st = f"""
        WITH st AS (
            SELECT "{st_dcol}" AS raw_dept, CAST("{st_ccol}" AS BIGINT) AS casos
            FROM read_csv_auto(?, all_varchar=true)
        ),
        cw AS (
            SELECT
                lower(trim(source_code)) AS src_norm,
                MIN(COALESCE(target_code, '')) AS target_code
            FROM read_csv_auto(?, all_varchar=true)
            WHERE valid_to = '' OR valid_to IS NULL
            GROUP BY 1
        ),
        dpa AS (
            SELECT codigo_ine, departamento
            FROM read_csv_auto(?, all_varchar=true)
        )
        SELECT
            COALESCE(NULLIF(cw.target_code, ''), 'UNMAPPED') AS dept_code,
            dpa.departamento,
            COUNT(*) AS n_rows,
            SUM(st.casos) AS total_casos
        FROM st
        LEFT JOIN cw ON lower(trim(st.raw_dept)) = cw.src_norm
        LEFT JOIN dpa ON NULLIF(cw.target_code, '') = dpa.codigo_ine
        GROUP BY 1, 2
        """
        st_res = con.execute(q_st, [str(st_csv), str(cw_dept), str(ref_dept)]).fetchall()
        total_rows = sum(r[2] for r in st_res)
        total_cases = sum(r[3] for r in st_res)
        assert total_rows == 482, f"Fan-out or drop on st/v1 LEFT JOIN: rows={total_rows} (expected 482)"
        assert total_cases == 1183, f"Sum conservation broken on st/v1 LEFT JOIN: sum={total_cases} (expected 1183)"
        codes_found = {r[0] for r in st_res}
        assert INE_DEPT_CODES.issubset(codes_found), f"Missing INE codes in st/v1 join: {INE_DEPT_CODES - codes_found}"
        assert "UNMAPPED" in codes_found, "Expected explicit UNMAPPED bucket for quarantined 1:0 st/v1 rows"
        for code, dpa_name, _, _ in st_res:
            if code != "UNMAPPED":
                assert code in INE_DEPT_CODES and dpa_name is not None

        # Cross-bundle strict alignment check against obscd dim_delitos and dim_demografia
        cw_del = ODKN_DIR / "crosswalks" / "data" / "obs_delitos_a_obscd.csv"
        ref_del = find_ref_csv("dim_delitos.csv")
        unmatched_del = con.execute(
            """
            SELECT cw.target_code
            FROM read_csv_auto(?, all_varchar=true) cw
            LEFT JOIN read_csv_auto(?, all_varchar=true) d
              ON cw.target_code = d.delito_concepto_id
            WHERE cw.cardinality <> '1:0' AND d.delito_concepto_id IS NULL
            """,
            [str(cw_del), str(ref_del)],
        ).fetchall()
        assert unmatched_del == [], f"Unmatched obscd dim_delitos codes: {unmatched_del}"

        cw_rel = ODKN_DIR / "crosswalks" / "data" / "obs_relacion_agresor_a_obscd.csv"
        cw_edad = ODKN_DIR / "crosswalks" / "data" / "obs_edad_a_obscd.csv"
        ref_dem = find_ref_csv("dim_demografia.csv")
        for cw_path in (cw_rel, cw_edad):
            unmatched_dem = con.execute(
                """
                SELECT cw.target_code
                FROM read_csv_auto(?, all_varchar=true) cw
                LEFT JOIN read_csv_auto(?, all_varchar=true) d
                  ON cw.target_code = d.demografia_concepto_id
                WHERE cw.cardinality <> '1:0' AND d.demografia_concepto_id IS NULL
                """,
                [str(cw_path), str(ref_dem)],
            ).fetchall()
            assert unmatched_dem == [], f"Unmatched obscd dim_demografia codes in {cw_path.name}: {unmatched_dem}"
    finally:
        con.close()


# ===========================================================================
# Scenario 7 — datos-bo/bundles.yaml Federation Readiness
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario7_datos_bo_federation_readiness() -> None:
    """Bundle meets all datos-bo/bundles.yaml federation & catalog-export invariants."""
    fm, _, _ = parse_frontmatter(ODKN_DIR / "index.md")
    assert fm is not None
    assert fm.get("okf_version") == "0.3"
    assert fm.get("license") == "CC-BY-4.0"
    xodkn = fm.get("x-odkn", {})
    assert xodkn.get("base_uri") == CANONICAL_BASE_URI
    assert xodkn.get("tlp_ceiling") == "TLP:CLEAR"
    tm = {str(k).lower(): str(v).lower() for k, v in xodkn.get("type_map", {}).items()}
    assert tm.get("classification") == "data" and tm.get("crosswalk") == "data"
    assert {"skos", "dct", "dcat", "prov"}.issubset(set(xodkn.get("prefixes", {}).keys()))

    assert "eol=lf" in assert_utf8_no_bom_lf(PROJECT_ROOT / ".gitattributes")
    assert "eol=lf" in assert_utf8_no_bom_lf(ODKN_DIR / ".gitattributes")

    csv_files = sorted(ODKN_DIR.rglob("*.csv"))
    assert len(csv_files) >= 34
    for fp in csv_files:
        assert_utf8_no_bom_lf(fp)

    readme = assert_utf8_no_bom_lf(PROJECT_ROOT / "README.md")
    assert contains_ipi_or_spam(readme) == []
    assert "bundles.yaml" in readme
    assert "subpath: odkn" in readme
    assert "obs-organo-judicial" in readme


# ===========================================================================
# Scenario 8 — Legal-to-Indicator Cross-Referencing
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario8_legal_to_indicator_cross_referencing() -> None:
    """Tier 2 legal registries match exact volumes, clean OBS HTTPS URLs, zero PDFs, statute linkage."""
    expected_volumes = {
        "biblioteca_juridica.csv": 1250,
        "concurso_sentencias.csv": 38,
        "jurisprudencia_tsj_tcp.csv": 1238,
        "publicaciones_dlp.csv": 228,
    }
    for fname, exp_len in expected_volumes.items():
        cols, rows = read_csv_strict(ODKN_DIR / "datasets" / "data" / fname)
        assert len(rows) == exp_len, f"{fname} expected {exp_len} rows, got {len(rows)}"
        url_cols = [c for c in cols if any(tok in norm_text(c) for tok in ("url", "enlace", "link"))]
        assert url_cols, f"Missing URL column in {fname}"
        for idx, r in enumerate(rows, start=2):
            for uc in url_cols:
                u = r[uc].strip()
                if not u:
                    continue
                assert u.startswith("https://obs.organojudicial.gob.bo/"), (
                    f"Unexpected non-OBS URL at {fname}:{idx}: {u!r}"
                )
                assert contains_ipi_or_spam(u) == []

    # Zero PDF binaries vendored inside odkn/
    vendored_pdfs = [p for p in ODKN_DIR.rglob("*.pdf") if p.is_file()]
    assert not vendored_pdfs, f"PDF binaries must not be vendored in odkn/: {vendored_pdfs[:5]}"

    # Core legal statutes linked across Layer 1 concepts/rules/datasets
    concepts = load_all_concepts(ODKN_DIR)
    graph_text = norm_text(
        "\n".join(f"{c['frontmatter']} {c['body']}" for c in concepts.values())
    )
    for statute in ("ley 348", "ley 548", "ley 263", "ley 243"):
        assert re.search(statute.replace(" ", r"(?:\s+n[°o.]*)?\s+"), graph_text), (
            f"Expected statutory linkage to {statute!r} in Layer 1 semantic graph"
        )


# ===========================================================================
# Scenario 9 — Freshness / Drift Profiling Integrity (odkn profile)
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario9_freshness_drift_profiling_integrity(tmp_path: Path) -> None:
    """odkn profile updates .odkn/drift/ cleanly without mutating any .md file or fabricating verified[]."""
    odkn_copy = tmp_path / "odkn_copy"
    shutil.copytree(ODKN_DIR, odkn_copy)

    md_hashes_before = {
        p.relative_to(odkn_copy).as_posix(): sha256_file(p)
        for p in sorted(odkn_copy.rglob("*.md"))
    }
    assert len(md_hashes_before) >= 50

    res = run_cli(["odkn", "profile", "--json", str(odkn_copy)], timeout=240)
    assert res.returncode == 0, (
        f"odkn profile failed ({res.returncode}):\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    )
    profile_summary = json.loads(res.stdout)
    assert isinstance(profile_summary, (dict, list))

    # Anti-trust-washing invariant: ZERO .md files mutated
    md_hashes_after = {
        p.relative_to(odkn_copy).as_posix(): sha256_file(p)
        for p in sorted(odkn_copy.rglob("*.md"))
    }
    assert md_hashes_after == md_hashes_before, (
        "odkn profile mutated Layer 1 .md files (violates ADR D10/D14 anti-trust-washing)"
    )

    drift_dir = odkn_copy / ".odkn" / "drift"
    run_doc = load_json(drift_dir / "_run.json")
    assert run_doc.get("error_count") == 0
    drift_files = sorted(p for p in drift_dir.rglob("*.json") if p.name != "_run.json")
    assert len(drift_files) >= 14
    for fp in drift_files:
        assert fp.stat().st_size <= 16 * 1024
        assert contains_ipi_or_spam(assert_utf8_no_bom_lf(fp)) == []

    # Zero fabricated verified[] entries
    for c in load_all_concepts(odkn_copy).values():
        assert not (c["frontmatter"] or {}).get("verified")

    res_val = run_cli(["odkn", "validate", "--check-crosswalk", "--strict", "--json", str(odkn_copy)])
    assert res_val.returncode == 0
    assert json.loads(res_val.stdout) == []


# ===========================================================================
# Scenario 10 — Packed Tarball MCP + Fail-Closed Production Trust Gate
# ===========================================================================


@pytest.mark.tier4
def test_t4_scenario10_packed_tarball_mcp_and_fail_closed_production_trust(tmp_path: Path) -> None:
    """MCP serves directly from packed .tar.gz while production trust gate fails closed on unsigned draft."""
    archive = tmp_path / "release.tar.gz"
    res_pack = run_cli(["odkn", "pack", str(ODKN_DIR), "-o", str(archive)])
    assert res_pack.returncode == 0, f"odkn pack failed:\n{res_pack.stdout}\n{res_pack.stderr}"

    concepts = load_all_concepts(ODKN_DIR)
    sample_cid = sorted(
        cid for cid, c in concepts.items() if (c["frontmatter"] or {}).get("type") == "Dataset"
    )[0]

    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "tarball-e2e", "version": "1.0"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "list_concepts", "arguments": {}},
        },
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_concept", "arguments": {"concept_id": sample_cid}},
        },
    ]
    responses = mcp_stdio_session(archive, requests, min_trust="discovery")
    assert responses[0]["result"]["protocolVersion"] == "2024-11-05"
    assert len(responses[1]["result"]["concepts"]) >= 30
    assert len(str(responses[2]["result"].get("body", "")).strip()) > 0

    # Unsigned status: draft bundle MUST fail closed at --min-trust production
    res_prod = run_cli(
        [
            "odkn",
            "verify",
            "--all",
            "--min-trust",
            "production",
            "--no-default-trust-config",
            "--json",
            str(archive),
        ]
    )
    assert res_prod.returncode == 1, (
        f"Expected fail-closed exit code 1 under --min-trust production, got {res_prod.returncode}\n"
        f"STDOUT:\n{res_prod.stdout}\nSTDERR:\n{res_prod.stderr}"
    )
    prod_results = json.loads(res_prod.stdout)
    assert isinstance(prod_results, list) and len(prod_results) >= 30
    assert all(r.get("ok") is False for r in prod_results), (
        "Unsigned draft concepts must never verify ok=True under --min-trust production"
    )
