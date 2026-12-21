"""Tier 1 Feature Coverage Tests — Extraction & Scaffold (F01-F06 + F16 CLI).

Strictly opaque-box verification of project layout, polite HTTP raw extraction
manifest, Tier 1 media/dashboards/wpDataTables/st-v1 snapshots, Tier 2 structured
registries, Bolivian DataMesh reference snapshots, and obs-oj CLI surface.
"""

from __future__ import annotations

import json
import re
import tomllib
import zipfile
from pathlib import Path
from typing import Any

import pytest

from _helpers import (
    CANONICAL_DASHBOARD_SLUGS,
    HEX64_RE,
    NINJA_TABLE_EXPECTED_IDS,
    PROJECT_ROOT,
    RAW_DIR,
    REF_DIR,
    RFC3339_UTC_RE,
    ST_V1_EXPECTED_COLUMNS,
    assert_utf8_no_bom_lf,
    extract_manifest_entries,
    find_ref_csv,
    get_ref_commit_sha,
    load_json,
    read_csv_rows,
    run_cli,
    sha256_file,
    walk_json_dicts,
    walk_json_values,
)

pytestmark = pytest.mark.tier1


def _load_raw_manifest() -> dict[str, Any]:
    manifest = load_json(RAW_DIR / "manifest.json")
    assert isinstance(manifest, dict), "data/raw/manifest.json must be a JSON object"
    assert isinstance(manifest.get("artifacts"), list), "manifest['artifacts'] must be a list"
    return manifest


def _artifacts_by_tier(tier: str) -> list[dict[str, Any]]:
    manifest = _load_raw_manifest()
    return [a for a in manifest["artifacts"] if isinstance(a, dict) and a.get("tier") == tier]


def _collect_bj_leaf_records(node: Any) -> list[dict[str, Any]]:
    """Recursively collect Biblioteca Jurídica leaf records containing 'id_biblioteca'."""
    if isinstance(node, dict):
        if "id_biblioteca" in node:
            return [node]
        leaves: list[dict[str, Any]] = []
        for child in node.values():
            leaves.extend(_collect_bj_leaf_records(child))
        return leaves
    if isinstance(node, list):
        leaves = []
        for item in node:
            leaves.extend(_collect_bj_leaf_records(item))
        return leaves
    return []


def _extract_list_payload(obj: Any) -> list[Any]:
    """Extract primary record list from WP/Ninja/Cont JSON structures."""
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for key in ("data_complete", "collection", "data", "items", "records", "rows", "results"):
            val = obj.get(key)
            if isinstance(val, list):
                return val
            if isinstance(val, dict):
                leaves = _collect_bj_leaf_records(val)
                if leaves:
                    return leaves
    return []


# ===========================================================================
# F01 — Project Scaffold & Polite HTTP Client (5 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f01_project_directory_layout_exists() -> None:
    """Project root mirrors obscd standalone repo layout per PROJECT.md."""
    required_files = [
        "pyproject.toml",
        ".gitattributes",
        ".gitignore",
        "README.md",
        "scripts/validate_okf.py",
        "src/obs_oj/__init__.py",
        "src/obs_oj/cli.py",
        "src/obs_oj/http.py",
    ]
    required_dirs = [
        "src/obs_oj/extract",
        "src/obs_oj/transform",
        "src/obs_oj/odkn_builder",
        "data/raw",
        "data/reference",
        "data/processed",
        "odkn",
        "tests",
    ]
    assert PROJECT_ROOT.is_dir(), f"PROJECT_ROOT missing: {PROJECT_ROOT}"
    missing_files = [rel for rel in required_files if not (PROJECT_ROOT / rel).is_file()]
    missing_dirs = [rel for rel in required_dirs if not (PROJECT_ROOT / rel).is_dir()]
    assert not missing_files, f"Missing required project files: {missing_files}"
    assert not missing_dirs, f"Missing required project directories: {missing_dirs}"


@pytest.mark.tier1
def test_f01_gitattributes_enforces_lf_line_endings() -> None:
    """.gitattributes is UTF-8 no-BOM LF and enforces eol=lf."""
    content = assert_utf8_no_bom_lf(PROJECT_ROOT / ".gitattributes")
    assert "eol=lf" in content, ".gitattributes must enforce eol=lf"
    has_global = bool(re.search(r"(?m)^\*\s+.*eol=lf", content))
    has_typed = all(ext in content for ext in ("*.md", "*.csv", "*.yaml", "*.json"))
    assert has_global or has_typed, (
        ".gitattributes must enforce eol=lf globally (* text=auto eol=lf) "
        "or across *.md, *.csv, *.yaml, *.json"
    )


@pytest.mark.tier1
def test_f01_pyproject_declares_scaffold_metadata_and_python_version() -> None:
    """pyproject.toml declares [build-system], project metadata, Python >=3.11, and HTTP/parsing deps."""
    raw = assert_utf8_no_bom_lf(PROJECT_ROOT / "pyproject.toml")
    data = tomllib.loads(raw)
    bs = data.get("build-system")
    assert isinstance(bs, dict) and bs.get("build-backend"), (
        "pyproject.toml missing [build-system] with build-backend"
    )
    proj = data.get("project")
    assert isinstance(proj, dict), "pyproject.toml missing [project] table"
    assert isinstance(proj.get("name"), str) and proj["name"].strip(), (
        "pyproject.toml missing non-empty project.name"
    )
    req_py = str(proj.get("requires-python", ""))
    assert "3.11" in req_py or "3.12" in req_py, (
        f"requires-python must target Python >=3.11, got {req_py!r}"
    )
    deps = proj.get("dependencies")
    assert isinstance(deps, list) and len(deps) >= 3, (
        f"pyproject.toml must declare core runtime dependencies, got {deps!r}"
    )
    deps_blob = " ".join(str(d).lower() for d in deps)
    assert any(http_pkg in deps_blob for http_pkg in ("httpx", "requests", "urllib3")), (
        f"Expected HTTP client dependency (httpx/requests) in pyproject.toml: {deps_blob}"
    )


@pytest.mark.tier1
def test_f01_validate_okf_script_present_and_invocable() -> None:
    """Vendored scripts/validate_okf.py exists and responds cleanly to --help."""
    script_path = PROJECT_ROOT / "scripts" / "validate_okf.py"
    assert script_path.is_file() and script_path.stat().st_size > 0, (
        f"Missing or empty scripts/validate_okf.py: {script_path}"
    )
    res = run_cli(["python", "scripts/validate_okf.py", "--help"])
    assert res.returncode == 0, (
        f"validate_okf.py --help failed ({res.returncode}):\n{res.stdout}\n{res.stderr}"
    )
    assert "--strict" in (res.stdout + res.stderr), (
        "validate_okf.py --help should document --strict option"
    )


@pytest.mark.tier1
def test_f01_raw_manifest_schema_and_polite_concurrency() -> None:
    """data/raw/manifest.json conforms to PROJECT.md contract with concurrency=1."""
    manifest = _load_raw_manifest()
    extracted_at = str(manifest.get("extracted_at", ""))
    assert RFC3339_UTC_RE.match(extracted_at), (
        f"manifest['extracted_at'] must be RFC3339 UTC, got {extracted_at!r}"
    )
    assert manifest.get("source_base_url") == "https://obs.organojudicial.gob.bo", (
        f"Unexpected source_base_url: {manifest.get('source_base_url')!r}"
    )
    assert type(manifest.get("concurrency")) is int and manifest["concurrency"] == 1, (
        f"Polite sequential HTTP requires integer concurrency=1, got {manifest.get('concurrency')!r}"
    )
    artifacts = manifest["artifacts"]
    assert len(artifacts) >= 20, f"Expected >=20 raw artifacts, found {len(artifacts)}"
    required_keys = {"id", "tier", "url", "method", "path", "sha256", "byte_size", "http_status"}
    for idx, art in enumerate(artifacts):
        assert isinstance(art, dict), f"Artifact {idx} must be a dict"
        missing = required_keys - set(art.keys())
        assert not missing, f"Artifact {art.get('id', idx)} missing keys: {missing}"
        assert art["method"] in {"GET", "POST"}, f"Invalid HTTP method: {art['method']!r}"
        assert art["http_status"] == 200, f"Unexpected HTTP status in {art['id']}: {art['http_status']}"
        assert isinstance(art["sha256"], str) and HEX64_RE.match(art["sha256"]), (
            f"Invalid sha256 in {art['id']}: {art['sha256']!r}"
        )


# ===========================================================================
# F02 — Tier 1 Raw Media Workbooks (wp/v2/media) (5 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f02_media_tier_artifacts_present_in_raw_manifest() -> None:
    """Manifest contains tier1_media artifacts covering .xlsx workbooks and .csv/catalog."""
    media = _artifacts_by_tier("tier1_media")
    assert len(media) >= 7, f"Expected >=7 tier1_media artifacts, found {len(media)}"
    xlsx_arts = [a for a in media if str(a["path"]).lower().endswith(".xlsx")]
    csv_or_json = [
        a
        for a in media
        if str(a["path"]).lower().endswith(".csv")
        or str(a["path"]).lower().endswith(".json")
    ]
    assert len(xlsx_arts) >= 6, f"Expected >=6 .xlsx workbooks in tier1_media, found {len(xlsx_arts)}"
    assert len(csv_or_json) >= 1, "Expected at least one .csv or media catalog JSON in tier1_media"


@pytest.mark.tier1
def test_f02_downloaded_xlsx_workbooks_are_valid_openxml_zips() -> None:
    """Every cached tier1_media .xlsx file is a valid OpenXML ZIP archive."""
    xlsx_arts = [
        a for a in _artifacts_by_tier("tier1_media") if str(a["path"]).lower().endswith(".xlsx")
    ]
    assert len(xlsx_arts) >= 6, f"Expected >=6 .xlsx workbooks, found {len(xlsx_arts)}"
    for art in xlsx_arts:
        fpath = RAW_DIR / art["path"]
        assert fpath.is_file(), f"Missing cached workbook: {fpath}"
        header = fpath.read_bytes()[:4]
        assert header == b"PK\x03\x04", f"Workbook {fpath} lacks ZIP magic bytes: {header!r}"
        with zipfile.ZipFile(fpath, "r") as zf:
            bad = zf.testzip()
            assert bad is None, f"Corrupted ZIP member {bad!r} in {fpath}"


@pytest.mark.tier1
def test_f02_canonical_domain_workbooks_discovered_and_cached() -> None:
    """Cached tier1_media workbooks/catalog cover the core statistical domains."""
    media = _artifacts_by_tier("tier1_media")
    assert media, "No tier1_media artifacts found"
    combined_names = " ".join(
        f"{a.get('id', '')} {a.get('path', '')} {a.get('url', '')}".lower() for a in media
    )
    domain_patterns = {
        "feminicidio": r"feminicidi",
        "ley348": r"348|delito",
        "infanticidio": r"infanticidi",
        "acoso_politico": r"acoso|oep|acobol",
        "auditorias_eje_tcp": r"auditor|eje|capacitac|tcp|personal",
    }
    missing_domains = [
        dom for dom, pat in domain_patterns.items() if not re.search(pat, combined_names)
    ]
    assert not missing_domains, (
        f"tier1_media does not cover expected domains {missing_domains}; entries: {combined_names[:500]}"
    )

    # If a wp/v2/media catalog JSON was cached, check 49 xlsx + 1 csv discovery
    catalog_jsons = [
        a
        for a in media
        if str(a["path"]).lower().endswith(".json") and "media" in str(a.get("url", "")).lower()
    ]
    if catalog_jsons:
        all_urls: set[str] = set()
        for cj in catalog_jsons:
            data = load_json(RAW_DIR / cj["path"])
            for d in walk_json_dicts(data):
                src = d.get("source_url") or d.get("url")
                if isinstance(src, str):
                    all_urls.add(src.lower())
        xlsx_count = sum(1 for u in all_urls if u.endswith(".xlsx"))
        csv_count = sum(1 for u in all_urls if u.endswith(".csv"))
        assert xlsx_count >= 40, f"Expected >=40 .xlsx items in media catalog, got {xlsx_count}"
        assert csv_count >= 1, f"Expected >=1 .csv item in media catalog, got {csv_count}"


@pytest.mark.tier1
def test_f02_media_artifacts_sha256_and_byte_size_match_disk() -> None:
    """Every tier1_media artifact matches manifest sha256 and byte_size on disk."""
    media = _artifacts_by_tier("tier1_media")
    assert media, "No tier1_media artifacts in manifest"
    for art in media:
        fpath = RAW_DIR / art["path"]
        assert fpath.is_file(), f"Missing media artifact on disk: {fpath}"
        assert fpath.stat().st_size == art["byte_size"], (
            f"Size mismatch for {art['path']}: disk={fpath.stat().st_size} vs manifest={art['byte_size']}"
        )
        actual_sha = sha256_file(fpath)
        assert actual_sha == art["sha256"], (
            f"SHA-256 mismatch for {art['path']}: disk={actual_sha} vs manifest={art['sha256']}"
        )


@pytest.mark.tier1
def test_f02_media_urls_reference_obs_wp_media_or_uploads() -> None:
    """Every tier1_media artifact URL points to obs.organojudicial.gob.bo media/uploads."""
    media = _artifacts_by_tier("tier1_media")
    assert media, "No tier1_media artifacts in manifest"
    for art in media:
        url = str(art["url"])
        assert url.startswith("https://obs.organojudicial.gob.bo/"), (
            f"Unexpected host in tier1_media URL: {url!r}"
        )
        assert "/wp-json/wp/v2/media" in url or "/wp-content/uploads/" in url, (
            f"tier1_media URL must reference wp/v2/media or wp-content/uploads: {url!r}"
        )


# ===========================================================================
# F03 — Tier 1 Active Indicator Dashboards Raw Acquisition (5 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f03_all_eight_canonical_dashboard_pages_captured() -> None:
    """Manifest tier1_dashboard captures all 8 canonical indicator pages."""
    dashboards = _artifacts_by_tier("tier1_dashboard")
    assert len(dashboards) >= 8, f"Expected >=8 tier1_dashboard artifacts, found {len(dashboards)}"
    urls = [str(a["url"]).rstrip("/") + "/" for a in dashboards]
    missing_slugs = [
        slug for slug in CANONICAL_DASHBOARD_SLUGS if not any(slug in u for u in urls)
    ]
    assert not missing_slugs, f"Missing canonical dashboard pages in manifest: {missing_slugs}"


@pytest.mark.tier1
def test_f03_dashboard_html_contains_wpdatacharts_payloads() -> None:
    """Raw dashboard HTML captures >=290 distinct wpDataCharts across active dashboards."""
    dashboards = _artifacts_by_tier("tier1_dashboard")
    assert len(dashboards) >= 8, "Expected all 8 dashboard artifacts"
    chart_re = re.compile(r"wpDataCharts\[(\d+)\]")
    all_ids: set[str] = set()
    per_slug: dict[str, int] = {}

    for art in dashboards:
        fpath = RAW_DIR / art["path"]
        assert fpath.is_file(), f"Missing raw dashboard file: {fpath}"
        text = fpath.read_text(encoding="utf-8", errors="replace")
        ids = set(chart_re.findall(text))
        all_ids.update(ids)
        url = str(art["url"]).rstrip("/") + "/"
        for slug in CANONICAL_DASHBOARD_SLUGS:
            if slug in url:
                per_slug[slug] = max(per_slug.get(slug, 0), len(ids))

    assert len(all_ids) >= 290, f"Expected >=290 distinct wpDataCharts IDs, found {len(all_ids)}"
    assert per_slug.get("/https-obs-organojudicial-gob-bo-indicadores-acoso-politico/", 0) >= 150, (
        f"Ley 348 dashboard chart count too low: {per_slug}"
    )
    assert per_slug.get("/denuncias-de-feminicidio/", 0) >= 40, (
        f"Feminicidios dashboard chart count too low: {per_slug}"
    )
    assert per_slug.get("/indicadores-infanticidio/", 0) >= 30, (
        f"Infanticidios dashboard chart count too low: {per_slug}"
    )
    assert per_slug.get("/indicadores-acoso-politico/", 0) >= 25, (
        f"Acoso Político dashboard chart count too low: {per_slug}"
    )


@pytest.mark.tier1
def test_f03_trata_y_trafico_raw_captures_11_wpdatacharts() -> None:
    """Raw /trata-y-trafico/ artifact captures >=11 wpDataCharts including 349, 350, 358-367."""
    matches = [
        a for a in _artifacts_by_tier("tier1_dashboard") if "/trata-y-trafico" in str(a["url"])
    ]
    assert matches, "Missing /trata-y-trafico/ artifact in tier1_dashboard"
    html_matches = [a for a in matches if str(a["path"]).endswith(".html")]
    assert html_matches, "Missing HTML /trata-y-trafico/ artifact in tier1_dashboard"
    text = (RAW_DIR / html_matches[0]["path"]).read_text(encoding="utf-8", errors="replace")
    ids = set(re.findall(r"wpDataCharts\[(\d+)\]", text))
    assert len(ids) >= 11, f"Expected >=11 wpDataCharts in /trata-y-trafico/, found {sorted(ids)}"
    assert "349" in ids and "350" in ids, f"Missing national Trata charts 349/350: {sorted(ids)}"
    assert "render_data" in text, "Expected wpDataCharts render_data payload in /trata-y-trafico/"


@pytest.mark.tier1
def test_f03_wdtable_ajax_artifacts_captured_and_verified() -> None:
    """Manifest tier1_wdtable captures >=10 active wpDataTables AJAX tables with valid hashes."""
    tables = _artifacts_by_tier("tier1_wdtable")
    assert len(tables) >= 10, f"Expected >=10 tier1_wdtable artifacts, found {len(tables)}"
    for art in tables:
        fpath = RAW_DIR / art["path"]
        assert fpath.is_file(), f"Missing wpDataTables artifact: {fpath}"
        assert fpath.stat().st_size == art["byte_size"]
        assert sha256_file(fpath) == art["sha256"]
    joined = " ".join(f"{a['id']} {a['path']} {a['url']}" for a in tables)
    for expected_tid in ("25", "26", "27", "28"):
        assert re.search(rf"(?<!\d){expected_tid}(?!\d)", joined), (
            f"Expected wpDataTables table_id {expected_tid} among tier1_wdtable artifacts"
        )


@pytest.mark.tier1
def test_f03_personal_tcp_2025_raw_contains_chart_280_and_2022_table() -> None:
    """Raw /indicadores-personal-tcp-2025/ page captures chart 280, HTML table, and 2022 label."""
    matches = [
        a
        for a in _artifacts_by_tier("tier1_dashboard")
        if "/indicadores-personal-tcp-2025" in str(a["url"])
    ]
    assert matches, "Missing /indicadores-personal-tcp-2025/ artifact in tier1_dashboard"
    html_matches = [a for a in matches if str(a["path"]).endswith(".html")]
    assert html_matches, "Missing HTML /indicadores-personal-tcp-2025/ artifact in tier1_dashboard"
    text = (RAW_DIR / html_matches[0]["path"]).read_text(encoding="utf-8", errors="replace")
    assert "wpDataCharts[280]" in text, "Missing wpDataCharts[280] on Personal TCP page"
    assert "<table" in text.lower(), "Missing HTML <table> markup on Personal TCP page"
    assert "2022" in text, "Missing 2022 year label on Personal TCP page"


# ===========================================================================
# F04 — Tier 1 st/v1 Feminicidio Microdata Extraction (5 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f04_st_v1_campos_and_dataset_entries_in_manifest() -> None:
    """Manifest tier1_st_v1 records POST 200 artifacts for obtener-campos and obtener-dataset."""
    st_arts = _artifacts_by_tier("tier1_st_v1")
    assert len(st_arts) >= 2, f"Expected >=2 tier1_st_v1 artifacts, found {len(st_arts)}"
    urls = [str(a["url"]) for a in st_arts]
    assert any("obtener-campos" in u for u in urls), "Missing st/v1/obtener-campos artifact"
    assert any("obtener-dataset" in u for u in urls), "Missing st/v1/obtener-dataset artifact"
    for art in st_arts:
        assert art["method"] == "POST", f"st/v1 endpoint must use POST: {art}"
        assert art["http_status"] == 200


@pytest.mark.tier1
def test_f04_st_v1_obtener_campos_lists_exact_10_columns() -> None:
    """Raw st/v1 obtener-campos JSON lists the exact 10 microdata columns."""
    campos_arts = [
        a for a in _artifacts_by_tier("tier1_st_v1") if "obtener-campos" in str(a["url"])
    ]
    assert campos_arts, "Missing obtener-campos artifact"
    data = load_json(RAW_DIR / campos_arts[0]["path"])
    found_cols: set[str] = set()
    for val in walk_json_values(data):
        if isinstance(val, str):
            s = val.strip()
            if s in ST_V1_EXPECTED_COLUMNS:
                found_cols.add(s)
    for d in walk_json_dicts(data):
        for k in d.keys():
            if isinstance(k, str):
                s = k.strip()
                if s in ST_V1_EXPECTED_COLUMNS:
                    found_cols.add(s)
    assert found_cols == ST_V1_EXPECTED_COLUMNS, (
        f"st/v1 obtener-campos columns mismatch: got {sorted(found_cols)}, "
        f"expected {sorted(ST_V1_EXPECTED_COLUMNS)}"
    )


@pytest.mark.tier1
def test_f04_st_v1_obtener_dataset_has_482_rows_and_1183_total_cases() -> None:
    """Raw st/v1 obtener-dataset has exact 482 grouped rows summing to 1,183 cases."""
    ds_arts = [a for a in _artifacts_by_tier("tier1_st_v1") if "obtener-dataset" in str(a["url"])]
    assert ds_arts, "Missing obtener-dataset artifact"
    data = load_json(RAW_DIR / ds_arts[0]["path"])
    collection = _extract_list_payload(data)
    assert len(collection) == 482, f"Expected 482 grouped rows in st/v1, got {len(collection)}"
    total = sum(int(r["cantidad"]) for r in collection)
    assert total == 1183, f"Expected exact sum 1,183 cases in st/v1, got {total}"


@pytest.mark.tier1
def test_f04_st_v1_raw_temporal_span_2013_to_early_2024() -> None:
    """Raw st/v1 spans 2013..2024 with partial early-2024 total == 13."""
    ds_arts = [a for a in _artifacts_by_tier("tier1_st_v1") if "obtener-dataset" in str(a["url"])]
    assert ds_arts, "Missing obtener-dataset artifact"
    collection = _extract_list_payload(load_json(RAW_DIR / ds_arts[0]["path"]))
    years = [int(r["gestion"]) for r in collection]
    assert min(years) == 2013, f"Expected min year 2013, got {min(years)}"
    assert max(years) == 2024, f"Expected max year 2024, got {max(years)}"
    total_2024 = sum(int(r["cantidad"]) for r in collection if int(r["gestion"]) == 2024)
    assert total_2024 == 13, f"Expected st/v1 2024 sum == 13, got {total_2024}"


@pytest.mark.tier1
def test_f04_st_v1_artifacts_sha256_and_size_match_disk() -> None:
    """Every tier1_st_v1 artifact matches manifest sha256 and byte_size on disk."""
    st_arts = _artifacts_by_tier("tier1_st_v1")
    assert st_arts, "No tier1_st_v1 artifacts in manifest"
    for art in st_arts:
        fpath = RAW_DIR / art["path"]
        assert fpath.is_file(), f"Missing st/v1 file: {fpath}"
        assert fpath.stat().st_size == art["byte_size"]
        assert sha256_file(fpath) == art["sha256"]


# ===========================================================================
# F05 — Tier 2 Structured Legal & Directory Raw Extraction (5 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f05_biblioteca_juridica_raw_all_4_libraries_total_1250() -> None:
    """Raw tier2_bj captures all 4 Biblioteca Jurídica libraries totaling 1,250 records."""
    bj_arts = _artifacts_by_tier("tier2_bj")
    assert bj_arts, "Missing tier2_bj artifacts in manifest"
    contents_arts = [
        a
        for a in bj_arts
        if "contents-bj" in str(a["url"]).lower() or "contents_bj" in str(a["path"]).lower()
    ]
    assert len(contents_arts) >= 4, (
        f"Expected >=4 contents-bj raw artifacts (4 libraries), found {len(contents_arts)}"
    )
    lib_counts: list[int] = []
    for art in contents_arts:
        data = load_json(RAW_DIR / art["path"])
        rows = _extract_list_payload(data)
        if rows:
            lib_counts.append(len(rows))
    assert sorted(lib_counts) == sorted([439, 690, 51, 70]) or sum(lib_counts) == 1250, (
        f"Expected 4 Biblioteca Jurídica library counts {{439, 690, 51, 70}} summing to 1250, "
        f"got {lib_counts} (sum={sum(lib_counts)})"
    )
    assert sum(lib_counts) == 1250, f"Expected total 1,250 BJ records, got {sum(lib_counts)}"


@pytest.mark.tier1
def test_f05_concurso_sentencias_raw_has_38_records() -> None:
    """Raw tier2_sentencias captures all 38 Concurso de Sentencias records."""
    sent_arts = _artifacts_by_tier("tier2_sentencias")
    assert sent_arts, "Missing tier2_sentencias artifacts in manifest"
    list_arts = [
        a
        for a in sent_arts
        if "contents-sentencias" in str(a["url"]).lower()
        or "sentencias" in str(a["path"]).lower()
    ]
    assert list_arts, "Missing contents-sentencias JSON artifact"
    counts = []
    for art in list_arts:
        fpath = RAW_DIR / art["path"]
        if fpath.suffix.lower() == ".json":
            rows = _extract_list_payload(load_json(fpath))
            counts.append(len(rows))
    assert 38 in counts, f"Expected a sentencias list of length 38, got lengths {counts}"


@pytest.mark.tier1
def test_f05_jurisprudencia_tsj_tcp_raw_index_has_1238_unique_pdfs() -> None:
    """Raw tier2_jurisprudencia_pdf_index captures 1,238 unique TSJ/TCP PDF URLs."""
    jur_arts = _artifacts_by_tier("tier2_jurisprudencia_pdf_index")
    assert jur_arts, "Missing tier2_jurisprudencia_pdf_index artifacts in manifest"
    pdf_re = re.compile(
        r"https://obs\.organojudicial\.gob\.bo/wp-content/uploads/[^\s\"'<>]+\.pdf",
        re.IGNORECASE,
    )
    unique_pdfs: set[str] = set()
    for art in jur_arts:
        text = (RAW_DIR / art["path"]).read_text(encoding="utf-8", errors="replace")
        unique_pdfs.update(pdf_re.findall(text))
    assert len(unique_pdfs) == 1238, (
        f"Expected exact 1,238 unique TSJ/TCP PDF URLs, found {len(unique_pdfs)}"
    )
    assert any("resoluciones-genesis" in u.lower() for u in unique_pdfs), (
        "Expected TSJ resoluciones-genesis PDF URLs"
    )
    assert any("tribunal-constitucional" in u.lower() for u in unique_pdfs), (
        "Expected TCP tribunal-constitucional PDF URLs"
    )


@pytest.mark.tier1
def test_f05_dlp_raw_captures_228_documents() -> None:
    """Raw tier2_dlp captures all 228 Document Library Pro /documento/ entries."""
    dlp_arts = _artifacts_by_tier("tier2_dlp")
    assert dlp_arts, "Missing tier2_dlp artifacts in manifest"
    doc_re = re.compile(
        r"https://obs\.organojudicial\.gob\.bo/documento/[^\s\"'<>]+",
        re.IGNORECASE,
    )
    found_docs: set[str] = set()
    for art in dlp_arts:
        text = (RAW_DIR / art["path"]).read_text(encoding="utf-8", errors="replace")
        found_docs.update(u.rstrip("/") + "/" for u in doc_re.findall(text))
    assert len(found_docs) == 228, (
        f"Expected 228 unique DLP /documento/ URLs, found {len(found_docs)}"
    )


@pytest.mark.tier1
def test_f05_ninja_tables_raw_all_13_tables_sum_132_offices() -> None:
    """Raw tier2_ninja_tables captures all 13 Ninja Tables summing to 132 offices."""
    nt_arts = _artifacts_by_tier("tier2_ninja_tables")
    assert len(nt_arts) >= 13, f"Expected >=13 tier2_ninja_tables artifacts, found {len(nt_arts)}"
    found_ids: set[int] = set()
    total_offices = 0
    for art in nt_arts:
        meta = f"{art['id']} {art['path']} {art['url']}"
        matched_id = None
        for tid in NINJA_TABLE_EXPECTED_IDS:
            if re.search(rf"(?<!\d){tid}(?!\d)", meta):
                matched_id = tid
                break
        if matched_id is not None and matched_id not in found_ids:
            found_ids.add(matched_id)
            rows = _extract_list_payload(load_json(RAW_DIR / art["path"]))
            assert len(rows) > 0, f"Ninja Table {matched_id} is empty"
            total_offices += len(rows)
    assert found_ids == set(NINJA_TABLE_EXPECTED_IDS), (
        f"Missing Ninja Table IDs: {sorted(set(NINJA_TABLE_EXPECTED_IDS) - found_ids)}"
    )
    assert total_offices == 132, f"Expected 132 total Ninja Table offices, got {total_offices}"


# ===========================================================================
# F06 — Bolivian DataMesh Reference Snapshots (5 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f06_reference_manifest_present_with_commit_shas_and_digests() -> None:
    """data/reference/manifest.json records ine-dpa and obscd with commit SHAs and SHA-256."""
    manifest = load_json(REF_DIR / "manifest.json")
    entries = extract_manifest_entries(manifest)
    assert len(entries) >= 8, f"Expected >=8 reference snapshot entries, found {len(entries)}"
    blob = json.dumps(manifest).lower()
    assert "datos-bo" in blob or "ine-dpa" in blob, "Reference manifest missing datos-bo/ine-dpa"
    assert "obscd" in blob, "Reference manifest missing obscd"
    for entry in entries:
        sha = entry.get("sha256")
        assert isinstance(sha, str) and HEX64_RE.match(sha), f"Invalid reference sha256: {entry}"
        commit = get_ref_commit_sha(entry, manifest)
        assert isinstance(commit, str) and len(commit) == 40, (
            f"Missing 40-char pinned commit SHA for reference entry: {entry}"
        )


@pytest.mark.tier1
def test_f06_ine_dpa_territorial_csvs_present_with_exact_counts() -> None:
    """Reference ine-dpa CSVs exist with exact counts: 9 deptos, 113 provincias, 343 municipios."""
    _, dept_rows = read_csv_rows(find_ref_csv("departamentos.csv"), strict_encoding=False)
    _, prov_rows = read_csv_rows(find_ref_csv("provincias.csv"), strict_encoding=False)
    _, muni_rows = read_csv_rows(find_ref_csv("municipios.csv"), strict_encoding=False)
    assert len(dept_rows) == 9, f"Expected 9 departamentos, got {len(dept_rows)}"
    assert len(prov_rows) == 113, f"Expected 113 provincias, got {len(prov_rows)}"
    assert len(muni_rows) == 343, f"Expected 343 municipios, got {len(muni_rows)}"


@pytest.mark.tier1
def test_f06_ine_dpa_crosswalk_reference_csvs_present() -> None:
    """Reference ine-dpa nombres_a_ine.csv and municipios_a_ine.csv are cached and populated."""
    _, nom_rows = read_csv_rows(find_ref_csv("nombres_a_ine.csv"), strict_encoding=False)
    _, mun_rows = read_csv_rows(find_ref_csv("municipios_a_ine.csv"), strict_encoding=False)
    assert len(nom_rows) >= 9, f"Expected >=9 rows in nombres_a_ine.csv, got {len(nom_rows)}"
    assert len(mun_rows) >= 100, f"Expected >=100 rows in municipios_a_ine.csv, got {len(mun_rows)}"


@pytest.mark.tier1
def test_f06_obscd_reference_csvs_present_with_expected_vocabularies() -> None:
    """Reference obscd CSVs exist with expected territorial, crime, and demographic codes."""
    _, terr_rows = read_csv_rows(find_ref_csv("dim_territorios.csv"), strict_encoding=False)
    del_cols, del_rows = read_csv_rows(find_ref_csv("dim_delitos.csv"), strict_encoding=False)
    dem_cols, dem_rows = read_csv_rows(find_ref_csv("dim_demografia.csv"), strict_encoding=False)

    assert len(terr_rows) >= 100, f"Expected >=100 rows in dim_territorios.csv, got {len(terr_rows)}"

    del_code_col = "delito_concepto_id" if "delito_concepto_id" in del_cols else del_cols[0]
    del_codes = {r[del_code_col].strip() for r in del_rows}
    for req in (
        "DELITO:FEMINICIDIO",
        "DELITO:INFANTICIDIO",
        "DELITO:PORNOGRAFIA",
        "DELITO:PROXENETISMO",
        "DELITO:TRAFICO_DE_PERSONAS",
    ):
        assert req in del_codes, f"Expected {req!r} in dim_delitos.csv"

    dem_code_col = "demografia_concepto_id" if "demografia_concepto_id" in dem_cols else dem_cols[0]
    dem_codes = {r[dem_code_col].strip() for r in dem_rows}
    for req in ("SEXO:F", "SEXO:M", "EDAD:00_17", "REL:CONYUGE", "REL:CONCUBINAO"):
        assert req in dem_codes, f"Expected {req!r} in dim_demografia.csv"


@pytest.mark.tier1
def test_f06_reference_manifest_sha256_matches_files_on_disk() -> None:
    """Every file listed in data/reference/manifest.json matches its SHA-256 on disk."""
    manifest = load_json(REF_DIR / "manifest.json")
    entries = extract_manifest_entries(manifest)
    assert entries, "data/reference/manifest.json contains no file entries"
    for entry in entries:
        rel_path = entry.get("path") or entry.get("local_path") or entry.get("file")
        assert isinstance(rel_path, str) and rel_path.strip(), f"Entry missing path: {entry}"
        fpath = REF_DIR / rel_path
        assert fpath.is_file(), f"Missing reference file on disk: {fpath}"
        assert sha256_file(fpath) == entry["sha256"], (
            f"SHA-256 mismatch on reference file {fpath}"
        )


# ===========================================================================
# F16 — Reproducible CLI (obs-oj extract/transform surface) (3 tests)
# ===========================================================================


@pytest.mark.tier1
def test_f16_cli_extract_help_documents_contract_options() -> None:
    """obs-oj extract --help documents --raw-dir, --ref-dir, --skip-existing, --delay."""
    res = run_cli(["obs-oj", "extract", "--help"])
    assert res.returncode == 0, f"obs-oj extract --help failed:\n{res.stdout}\n{res.stderr}"
    for opt in ("--raw-dir", "--ref-dir", "--skip-existing", "--delay"):
        assert opt in res.stdout, f"Option {opt!r} missing from obs-oj extract --help"


@pytest.mark.tier1
def test_f16_cli_transform_help_documents_contract_options() -> None:
    """obs-oj transform --help documents --raw-dir, --ref-dir, --out-dir."""
    res = run_cli(["obs-oj", "transform", "--help"])
    assert res.returncode == 0, f"obs-oj transform --help failed:\n{res.stdout}\n{res.stderr}"
    for opt in ("--raw-dir", "--ref-dir", "--out-dir"):
        assert opt in res.stdout, f"Option {opt!r} missing from obs-oj transform --help"


@pytest.mark.tier1
def test_f16_cli_transform_runs_offline_into_isolated_tmp_dir(tmp_path: Path) -> None:
    """obs-oj transform executes offline into tmp_path without mutating the workspace."""
    out_dir = tmp_path / "processed"
    res = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ],
        timeout=240,
    )
    assert res.returncode == 0, (
        f"obs-oj transform failed ({res.returncode}):\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    )
    assert (out_dir / "reconciliation_report.json").is_file()
    for sub in ("datasets", "classifications", "crosswalks", "parquet"):
        sub_dir = out_dir / sub
        assert sub_dir.is_dir() and any(sub_dir.iterdir()), (
            f"Expected non-empty output subdirectory: {sub_dir}"
        )
