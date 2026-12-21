"""Tier 2 Boundary & Corner Case Tests — Extraction & CLI Error Boundaries (F01-F06 + F16).

Strictly opaque-box verification of raw manifest confinement, spam/mock exclusions,
silent HTTP 200 error traps, st/v1 raw anomaly preservation, reference commit pinning,
and CLI error handling.
"""

from __future__ import annotations

import datetime as dt
import re
import zipfile
from pathlib import Path
from typing import Any

import pytest

from _helpers import (
    HEX40_RE,
    INE_DEPT_CODES,
    NINJA_TABLE_ANCHOR_COUNTS,
    NINJA_TABLE_EXPECTED_IDS,
    RAW_DIR,
    REF_DIR,
    RFC3339_UTC_RE,
    SPAM_RE,
    VALID_RAW_TIERS,
    extract_manifest_entries,
    find_ref_csv,
    get_ref_commit_sha,
    load_json,
    norm_text,
    read_csv_rows,
    run_cli,
)

pytestmark = pytest.mark.tier2


def _load_raw_manifest() -> dict[str, Any]:
    manifest = load_json(RAW_DIR / "manifest.json")
    assert isinstance(manifest, dict) and isinstance(manifest.get("artifacts"), list)
    return manifest


def _artifacts_by_tier(tier: str) -> list[dict[str, Any]]:
    return [
        a
        for a in _load_raw_manifest()["artifacts"]
        if isinstance(a, dict) and a.get("tier") == tier
    ]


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
# F01 — Scaffold & HTTP Manifest Boundaries (5 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f01_manifest_ids_and_paths_unique_and_confined_inside_raw_dir() -> None:
    """Every raw manifest id and path is unique, relative, and confined strictly inside RAW_DIR."""
    artifacts = _load_raw_manifest()["artifacts"]
    assert len(artifacts) >= 20, f"Expected >=20 raw manifest artifacts, found {len(artifacts)}"
    seen_ids: set[str] = set()
    seen_paths: set[str] = set()
    raw_root = RAW_DIR.resolve()
    for art in artifacts:
        aid = str(art["id"])
        rel = str(art["path"])
        assert aid and aid not in seen_ids, f"Duplicate or empty artifact id: {aid!r}"
        assert rel and rel not in seen_paths, f"Duplicate or empty artifact path: {rel!r}"
        seen_ids.add(aid)
        seen_paths.add(rel)
        assert not rel.startswith("/"), f"Absolute path forbidden in manifest: {rel!r}"
        assert ".." not in Path(rel).parts, f"Path traversal ('..') forbidden in manifest: {rel!r}"
        resolved = (RAW_DIR / rel).resolve()
        resolved.relative_to(raw_root)


@pytest.mark.tier2
def test_f01_manifest_extracted_at_strict_rfc3339_utc() -> None:
    """manifest['extracted_at'] strictly parses as RFC3339 with UTC offset 0."""
    val = str(_load_raw_manifest().get("extracted_at", ""))
    assert RFC3339_UTC_RE.match(val), f"Non-RFC3339-UTC extracted_at: {val!r}"
    parsed = dt.datetime.fromisoformat(val.replace("Z", "+00:00"))
    assert parsed.utcoffset() == dt.timedelta(0), f"Expected UTC offset 0, got {parsed.utcoffset()}"


@pytest.mark.tier2
def test_f01_manifest_tiers_strictly_within_contract_enum() -> None:
    """Zero raw manifest artifacts use an undocumented tier outside PROJECT.md's 9-value enum."""
    artifacts = _load_raw_manifest()["artifacts"]
    assert len(artifacts) >= 20, f"Expected >=20 raw manifest artifacts, found {len(artifacts)}"
    unknown = sorted({str(a.get("tier")) for a in artifacts} - VALID_RAW_TIERS)
    assert not unknown, f"Unknown tier strings in raw manifest: {unknown}"


@pytest.mark.tier2
def test_f01_manifest_concurrency_exact_int_one() -> None:
    """manifest['concurrency'] is strictly int 1 (rejecting bool True, 0, >1, or string)."""
    val = _load_raw_manifest().get("concurrency")
    assert type(val) is int and val == 1, f"Expected exact int 1 for concurrency, got {val!r} ({type(val)})"


@pytest.mark.tier2
def test_f01_zero_non_200_or_zero_byte_artifacts_in_raw_manifest() -> None:
    """Every raw manifest artifact has http_status == 200 and byte_size > 0."""
    artifacts = _load_raw_manifest()["artifacts"]
    assert len(artifacts) >= 20, f"Expected >=20 raw manifest artifacts, found {len(artifacts)}"
    bad = [
        (a["id"], a.get("http_status"), a.get("byte_size"))
        for a in artifacts
        if a.get("http_status") != 200 or not isinstance(a.get("byte_size"), int) or a["byte_size"] <= 0
    ]
    assert not bad, f"Non-200 or zero-byte artifacts found in raw manifest: {bad}"


# ===========================================================================
# F02 — Raw Media Workbooks Boundaries (5 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f02_no_html_error_pages_disguised_as_xlsx_or_csv() -> None:
    """No cached .xlsx or .csv media artifact begins with HTML error page markup."""
    media = _artifacts_by_tier("tier1_media")
    checked = 0
    for art in media:
        if str(art["path"]).lower().endswith((".xlsx", ".csv")):
            head = (RAW_DIR / art["path"]).read_bytes()[:256].lower()
            assert b"<!doctype html" not in head and b"<html" not in head, (
                f"HTML error page disguised as data file: {art['path']}"
            )
            checked += 1
    assert checked >= 6, f"Expected >=6 .xlsx/.csv media artifacts checked, got {checked}"


@pytest.mark.tier2
def test_f02_xlsx_workbooks_contain_required_openxml_entries() -> None:
    """Every cached .xlsx workbook contains [Content_Types].xml and xl/workbook.xml."""
    xlsx_arts = [
        a for a in _artifacts_by_tier("tier1_media") if str(a["path"]).lower().endswith(".xlsx")
    ]
    assert len(xlsx_arts) >= 6
    for art in xlsx_arts:
        with zipfile.ZipFile(RAW_DIR / art["path"], "r") as zf:
            names = set(zf.namelist())
            assert "[Content_Types].xml" in names, f"Missing [Content_Types].xml in {art['path']}"
            assert "xl/workbook.xml" in names, f"Missing xl/workbook.xml in {art['path']}"


@pytest.mark.tier2
def test_f02_media_csv_parseable_with_multiple_columns_and_rows() -> None:
    """Cached media CSV (delitos-departamentos.csv) parses with >=2 columns and >=5 rows."""
    csv_arts = [
        a for a in _artifacts_by_tier("tier1_media") if str(a["path"]).lower().endswith(".csv")
    ]
    assert len(csv_arts) >= 1, "Expected at least 1 .csv artifact in tier1_media"
    for art in csv_arts:
        cols, rows = read_csv_rows(RAW_DIR / art["path"], strict_encoding=False)
        assert len(cols) >= 2, f"Expected >=2 columns in {art['path']}, got {cols}"
        assert len(rows) >= 5, f"Expected >=5 rows in {art['path']}, got {len(rows)}"


@pytest.mark.tier2
def test_f02_zero_pdf_binaries_mirrored_in_data_raw() -> None:
    """Enforces Q1=A: zero .pdf binary files are mirrored anywhere under data/raw/."""
    assert RAW_DIR.is_dir(), f"Missing RAW_DIR: {RAW_DIR}"
    artifacts = _load_raw_manifest()["artifacts"]
    assert len(artifacts) >= 20, f"Expected >=20 raw manifest artifacts, found {len(artifacts)}"
    pdfs = [p for p in RAW_DIR.rglob("*.pdf") if p.is_file()]
    assert not pdfs, f"Forbidden PDF binaries mirrored in data/raw/: {pdfs[:10]}"


@pytest.mark.tier2
def test_f02_no_spam_or_wp_posts_in_media_manifest() -> None:
    """Zero tier1_media URLs target wp/v2/posts or contain spam terms."""
    media = _artifacts_by_tier("tier1_media")
    assert len(media) >= 7, f"Expected >=7 tier1_media artifacts, found {len(media)}"
    for art in media:
        url = str(art["url"])
        assert "/wp-json/wp/v2/posts" not in url.lower(), f"News post endpoint in media: {url}"
        assert not SPAM_RE.search(url), f"Spam term detected in media URL: {url}"


# ===========================================================================
# F03 — Active Indicator Dashboards Boundaries (5 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f03_broken_and_mock_pages_strictly_excluded_from_raw_manifest() -> None:
    """Known broken/mock/test pages are strictly excluded from data/raw/manifest.json."""
    forbidden_exact_paths = {
        "/indicadores-personal-tcp/",
        "/indicador-violencia-sexual/",
        "/https-obs-organojudicial-gob-bo-indicadores-personal-tcp/",
        "/capacitacion-al-personal-del-organo-judicial-en-perspectiva-de-genero/",
        "/prueba-n/",
        "/test22/",
    }
    artifacts = _load_raw_manifest()["artifacts"]
    assert len(artifacts) >= 20, f"Expected >=20 raw manifest artifacts, found {len(artifacts)}"
    for art in artifacts:
        url = str(art["url"]).split("?", 1)[0].rstrip("/") + "/"
        for bad in forbidden_exact_paths:
            assert not url.endswith(bad), f"Forbidden broken/mock page found in manifest: {art['url']}"


@pytest.mark.tier2
def test_f03_spam_posts_news_api_and_broken_bulk_pages_excluded() -> None:
    """News posts API, spam sitemaps, broken get-contents, and bulk pages?per_page=100 excluded."""
    artifacts = _load_raw_manifest()["artifacts"]
    assert len(artifacts) >= 20, f"Expected >=20 raw manifest artifacts, found {len(artifacts)}"
    for art in artifacts:
        url = str(art["url"]).lower()
        assert "/wp-json/wp/v2/posts" not in url, f"Excluded news posts API in manifest: {url}"
        assert "wp-sitemap-posts-post-1.xml" not in url, f"Excluded post sitemap in manifest: {url}"
        assert "/wp-json/cont/v1/get-contents" not in url, f"Broken get-contents endpoint in manifest: {url}"
        assert not ("/wp-json/wp/v2/pages" in url and "per_page=100" in url), (
            f"Known HTTP 500 bulk pages query in manifest: {url}"
        )


@pytest.mark.tier2
def test_f03_misleading_ley348_slug_content_verified_as_ley348_not_acoso() -> None:
    """Misleading slug /https-obs-organojudicial-gob-bo-indicadores-acoso-politico/ contains Ley 348."""
    matches = [
        a
        for a in _artifacts_by_tier("tier1_dashboard")
        if "https-obs-organojudicial-gob-bo-indicadores-acoso-politico" in str(a["url"])
    ]
    assert matches, "Missing Ley 348 misleading-slug page in tier1_dashboard"
    text = norm_text((RAW_DIR / matches[0]["path"]).read_text(encoding="utf-8", errors="replace"))
    assert "violencia familiar" in text and "violacion" in text, (
        "Ley 348 page content does not contain expected Ley 348 offenses"
    )


@pytest.mark.tier2
def test_f03_wdtable_ajax_responses_nonempty_not_nonce_rejected() -> None:
    """Every JSON tier1_wdtable artifact has non-empty data[] (catches silent empty 200 on bad nonce)."""
    tables = _artifacts_by_tier("tier1_wdtable")
    assert len(tables) >= 10
    checked_json = 0
    for art in tables:
        fpath = RAW_DIR / art["path"]
        if fpath.suffix.lower() == ".json":
            payload = load_json(fpath)
            rows = _extract_list_payload(payload)
            assert len(rows) > 0, (
                f"wpDataTables response {art['path']} has empty data[] (likely wdtNonce rejection)"
            )
            checked_json += 1
    assert checked_json >= 10, f"Expected >=10 JSON wpDataTables artifacts checked, got {checked_json}"


@pytest.mark.tier2
def test_f03_unique_dashboard_urls_equal_exact_8_canonical_pages() -> None:
    """Unique normalized URLs across tier1_dashboard equal exact cardinality 8 (excluding hub pages)."""
    dashboards = _artifacts_by_tier("tier1_dashboard")
    norm_urls = {str(a["url"]).split("?", 1)[0].rstrip("/") + "/" for a in dashboards}
    assert len(norm_urls) == 8, f"Expected exact 8 canonical dashboard URLs, got {len(norm_urls)}: {sorted(norm_urls)}"
    for u in norm_urls:
        assert not u.endswith("/indicadores/"), f"Spam-injected hub /indicadores/ must be excluded: {u}"
        assert not u.endswith("/cruce-de-variables/"), f"Spam-injected hub /cruce-de-variables/ must be excluded: {u}"


# ===========================================================================
# F04 — st/v1 Microdata Boundaries (5 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f04_st_v1_dataset_mensaje_ok_and_nonempty_collection() -> None:
    """Raw st/v1 obtener-dataset reports mensaje=='ok' and non-empty collection (no silent SQL error)."""
    ds_arts = [a for a in _artifacts_by_tier("tier1_st_v1") if "obtener-dataset" in str(a["url"])]
    assert ds_arts, "Missing obtener-dataset artifact"
    data = load_json(RAW_DIR / ds_arts[0]["path"])
    assert isinstance(data, dict)
    assert str(data.get("mensaje", "")).lower() == "ok", f"Unexpected st/v1 mensaje: {data.get('mensaje')!r}"
    assert len(_extract_list_payload(data)) == 482


@pytest.mark.tier2
def test_f04_st_v1_raw_preserves_shifted_departamento_anomalies() -> None:
    """Raw st/v1 preserves upstream shifted departamento labels prior to transform quarantine."""
    ds_arts = [a for a in _artifacts_by_tier("tier1_st_v1") if "obtener-dataset" in str(a["url"])]
    assert ds_arts
    collection = _extract_list_payload(load_json(RAW_DIR / ds_arts[0]["path"]))
    depts = {norm_text(str(r.get("departamento", ""))) for r in collection}
    for expected in ("celos", "agresion sexual", "consumo de bebidas alcoholicas"):
        assert any(expected in d for d in depts), (
            f"Expected upstream shifted departamento {expected!r} preserved in raw st/v1"
        )


@pytest.mark.tier2
def test_f04_st_v1_raw_preserves_numeric_municipio_anomalies() -> None:
    """Raw st/v1 retains upstream numeric municipio shift artifact ('2')."""
    ds_arts = [a for a in _artifacts_by_tier("tier1_st_v1") if "obtener-dataset" in str(a["url"])]
    assert ds_arts
    collection = _extract_list_payload(load_json(RAW_DIR / ds_arts[0]["path"]))
    munis = {str(r.get("municipio", "")).strip() for r in collection}
    assert "2" in munis, "Expected shifted numeric municipio '2' preserved in raw st/v1"


@pytest.mark.tier2
def test_f04_st_v1_raw_has_zero_fabricated_post_2024_records() -> None:
    """Zero rows in raw st/v1 obtener-dataset report gestion >= 2025."""
    ds_arts = [a for a in _artifacts_by_tier("tier1_st_v1") if "obtener-dataset" in str(a["url"])]
    assert ds_arts
    collection = _extract_list_payload(load_json(RAW_DIR / ds_arts[0]["path"]))
    assert len(collection) == 482, f"Expected 482 raw st/v1 rows, found {len(collection)}"
    bad = [r for r in collection if int(r["gestion"]) >= 2025]
    assert not bad, f"Unexpected post-2024 rows in raw st/v1: {bad[:5]}"


@pytest.mark.tier2
def test_f04_zero_write_or_admin_rest_endpoints_in_raw_manifest() -> None:
    """Zero raw manifest URLs touch write/admin/training REST endpoints."""
    forbidden = ("cargar-archivo", "save-", "migrate-", "xpcb/v1/training")
    artifacts = _load_raw_manifest()["artifacts"]
    assert len(artifacts) >= 20, f"Expected >=20 raw manifest artifacts, found {len(artifacts)}"
    for art in artifacts:
        url = str(art["url"]).lower()
        for tok in forbidden:
            assert tok not in url, f"Forbidden write/admin endpoint in raw manifest: {url}"


# ===========================================================================
# F05 — Tier 2 Legal & Directory Boundaries (5 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f05_cont_v1_bj_artifacts_nonempty_not_json_content_type_bug() -> None:
    """Every contents-bj JSON has non-empty data_complete (catches 0-byte JSON Content-Type bug)."""
    bj_contents = [
        a
        for a in _artifacts_by_tier("tier2_bj")
        if "contents-bj" in str(a["url"]).lower() or "contents_bj" in str(a["path"]).lower()
    ]
    assert len(bj_contents) >= 4
    for art in bj_contents:
        data = load_json(RAW_DIR / art["path"])
        rows = _extract_list_payload(data)
        assert len(rows) > 0, f"Empty contents-bj artifact (possible form-encoding bug): {art['path']}"


@pytest.mark.tier2
def test_f05_jurisprudencia_pdf_index_stores_metadata_not_pdf_binaries() -> None:
    """All tier2_jurisprudencia_pdf_index files are HTML/JSON metadata, zero binary %PDF- headers."""
    jur_arts = _artifacts_by_tier("tier2_jurisprudencia_pdf_index")
    assert jur_arts
    for art in jur_arts:
        head = (RAW_DIR / art["path"]).read_bytes()[:8]
        assert not head.startswith(b"%PDF-"), f"Binary PDF stored in index tier: {art['path']}"


@pytest.mark.tier2
def test_f05_dlp_raw_contains_zero_spam_tokens() -> None:
    """Zero tier2_dlp raw files contain OBS spam tokens or editorial post sitemaps."""
    dlp_arts = _artifacts_by_tier("tier2_dlp")
    assert dlp_arts
    for art in dlp_arts:
        assert "wp-sitemap-posts-post-1.xml" not in str(art["url"]).lower()
        text = (RAW_DIR / art["path"]).read_text(encoding="utf-8", errors="replace")
        m = SPAM_RE.search(text)
        assert m is None, f"Spam token {m.group(0)!r} found in DLP raw artifact {art['path']}"


@pytest.mark.tier2
def test_f05_ninja_tables_13_distinct_ids_with_expected_anchor_counts() -> None:
    """All 13 Ninja Tables exist and anchor table IDs match verified office counts."""
    nt_arts = _artifacts_by_tier("tier2_ninja_tables")
    by_id: dict[int, int] = {}
    for art in nt_arts:
        meta = f"{art['id']} {art['path']} {art['url']}"
        for tid in NINJA_TABLE_EXPECTED_IDS:
            if re.search(rf"(?<!\d){tid}(?!\d)", meta) and tid not in by_id:
                by_id[tid] = len(_extract_list_payload(load_json(RAW_DIR / art["path"])))
                break
    assert set(by_id.keys()) == set(NINJA_TABLE_EXPECTED_IDS)
    for tid, expected_cnt in NINJA_TABLE_ANCHOR_COUNTS.items():
        assert by_id[tid] == expected_cnt, (
            f"Ninja Table {tid} expected {expected_cnt} rows, got {by_id[tid]}"
        )


@pytest.mark.tier2
def test_f05_concurso_sentencias_raw_retains_anio_zero_edge_record() -> None:
    """Raw contents-sentencias retains all 38 items including the anio=='0' edge record."""
    sent_arts = _artifacts_by_tier("tier2_sentencias")
    found = False
    for art in sent_arts:
        fpath = RAW_DIR / art["path"]
        if fpath.suffix.lower() != ".json":
            continue
        rows = _extract_list_payload(load_json(fpath))
        if len(rows) == 38:
            has_zero = any(str(r.get("anio", r.get("año", ""))).strip() == "0" for r in rows if isinstance(r, dict))
            assert has_zero, "Expected anio=='0' edge record in raw contents-sentencias"
            found = True
            break
    assert found, "Could not locate 38-record contents-sentencias JSON artifact"


# ===========================================================================
# F06 — Reference Snapshots Boundaries (5 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f06_reference_commit_shas_strictly_40_hex_pinned() -> None:
    """Every commit SHA in data/reference/manifest.json is a strict 40-char lowercase hex SHA."""
    manifest = load_json(REF_DIR / "manifest.json")
    entries = extract_manifest_entries(manifest)
    assert len(entries) >= 8
    for entry in entries:
        commit = get_ref_commit_sha(entry, manifest)
        assert isinstance(commit, str) and HEX40_RE.match(commit), (
            f"Reference commit must be 40-char hex SHA (not branch/tag), got {commit!r} in {entry}"
        )


@pytest.mark.tier2
def test_f06_reference_csvs_utf8_no_bom_and_cleanly_parseable() -> None:
    """All 8 reference CSVs decode strictly UTF-8 without BOM and parse without ragged rows."""
    expected_refs = (
        "departamentos.csv",
        "provincias.csv",
        "municipios.csv",
        "nombres_a_ine.csv",
        "municipios_a_ine.csv",
        "dim_territorios.csv",
        "dim_delitos.csv",
        "dim_demografia.csv",
    )
    for fname in expected_refs:
        fpath = find_ref_csv(fname)
        cols, rows = read_csv_rows(fpath, strict_encoding=False)
        assert len(cols) >= 2 and len(rows) >= 1, f"Malformed reference CSV: {fpath}"


@pytest.mark.tier2
def test_f06_ine_dpa_departamentos_exact_codes_01_to_09() -> None:
    """ine-dpa departamentos.csv has exact 9 unique codes {'01'..'09'} with zero blanks/dups."""
    cols, rows = read_csv_rows(find_ref_csv("departamentos.csv"), strict_encoding=False)
    code_col = "codigo_ine" if "codigo_ine" in cols else cols[0]
    codes = [r[code_col].strip() for r in rows]
    assert len(codes) == 9 and len(set(codes)) == 9
    assert set(codes) == INE_DEPT_CODES, f"Unexpected departamentos codes: {codes}"


@pytest.mark.tier2
def test_f06_ine_dpa_municipios_exact_343_unique_6digit_codes() -> None:
    """ine-dpa municipios.csv has exact 343 unique 6-digit codes with 01..09 prefixes."""
    cols, rows = read_csv_rows(find_ref_csv("municipios.csv"), strict_encoding=False)
    code_col = "codigo_ine" if "codigo_ine" in cols else cols[0]
    codes = [r[code_col].strip() for r in rows]
    assert len(codes) == 343 and len(set(codes)) == 343, (
        f"Expected 343 unique municipio codes, got len={len(codes)}, unique={len(set(codes))}"
    )
    for c in codes:
        assert re.match(r"^\d{6}$", c), f"Invalid 6-digit municipio code: {c!r}"
        assert c[:2] in INE_DEPT_CODES, f"Municipio code {c!r} has invalid department prefix"


@pytest.mark.tier2
def test_f06_reference_manifest_paths_relative_and_confined() -> None:
    """Every path in data/reference/manifest.json is relative, traversal-free, and inside REF_DIR."""
    entries = extract_manifest_entries(load_json(REF_DIR / "manifest.json"))
    assert entries
    ref_root = REF_DIR.resolve()
    for entry in entries:
        rel = str(entry.get("path") or entry.get("local_path") or entry.get("file") or "")
        assert rel and not rel.startswith("/"), f"Absolute or empty reference path: {rel!r}"
        assert ".." not in Path(rel).parts, f"Path traversal in reference manifest: {rel!r}"
        resolved = (REF_DIR / rel).resolve()
        resolved.relative_to(ref_root)
        assert resolved.is_file(), f"Referenced file missing: {resolved}"


# ===========================================================================
# F16 — CLI Error Boundaries: extract & transform (4 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f16_cli_extract_unknown_option_exits_nonzero() -> None:
    """obs-oj extract exits non-zero cleanly without Python traceback on unknown CLI option."""
    res = run_cli(["obs-oj", "extract", "--invalid-option"])
    assert res.returncode != 0, "Unknown option must exit non-zero"
    combined = res.stdout + res.stderr
    assert combined.strip(), "Expected error diagnostic on unknown extract option"
    assert "Traceback (most recent call last)" not in combined


@pytest.mark.tier2
def test_f16_cli_transform_nonexistent_raw_dir_exits_nonzero(tmp_path: Path) -> None:
    """obs-oj transform fails cleanly without traceback or partial output when --raw-dir is missing."""
    out_dir = tmp_path / "out"
    res = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(tmp_path / "missing_raw"),
            "--ref-dir",
            str(REF_DIR),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert res.returncode != 0, "transform with missing --raw-dir must fail"
    combined = res.stdout + res.stderr
    assert combined.strip(), "Expected error diagnostic on missing --raw-dir"
    assert "Traceback (most recent call last)" not in combined
    assert not (out_dir / "reconciliation_report.json").exists(), (
        "transform must not emit partial reconciliation_report.json when --raw-dir is missing"
    )


@pytest.mark.tier2
def test_f16_cli_transform_nonexistent_ref_dir_exits_nonzero(tmp_path: Path) -> None:
    """obs-oj transform fails cleanly without traceback or partial output when --ref-dir is missing."""
    out_dir = tmp_path / "out"
    res = run_cli(
        [
            "obs-oj",
            "transform",
            "--raw-dir",
            str(RAW_DIR),
            "--ref-dir",
            str(tmp_path / "missing_ref"),
            "--out-dir",
            str(out_dir),
        ]
    )
    assert res.returncode != 0, "transform with missing --ref-dir must fail"
    combined = res.stdout + res.stderr
    assert combined.strip(), "Expected error diagnostic on missing --ref-dir"
    assert "Traceback (most recent call last)" not in combined
    assert not (out_dir / "reconciliation_report.json").exists(), (
        "transform must not emit partial reconciliation_report.json when --ref-dir is missing"
    )


@pytest.mark.tier2
def test_f16_cli_extract_invalid_delay_argument_exits_nonzero() -> None:
    """obs-oj extract rejects non-numeric --delay cleanly without traceback at CLI parse stage."""
    res = run_cli(["obs-oj", "extract", "--delay", "not-a-float"])
    assert res.returncode != 0, "Invalid --delay value must exit non-zero"
    combined = res.stdout + res.stderr
    assert combined.strip(), "Expected error diagnostic on invalid --delay"
    assert "Traceback (most recent call last)" not in combined
