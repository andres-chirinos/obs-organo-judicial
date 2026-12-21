"""Unit tests for obs_oj.explorer, CLI serve-explorer, GeoJSON, and synced data."""

from __future__ import annotations

import csv
import hashlib
import http.client
import json
import os
import threading
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from obs_oj.cli import cli
from obs_oj.explorer import (
    _extract_single_sql,
    _json_safe,
    _split_sql_statements,
    _validate_duckdb_single_select,
    _write_json_strict,
    compile_odkn_bundle,
    create_explorer_server,
    export_computations,
)
from obs_oj.explorer import main as explorer_main

REPO_ROOT = Path(__file__).resolve().parents[2]
DASHBOARD_DIR = REPO_ROOT / "dashboard"
PUBLIC_DATA_DIR = DASHBOARD_DIR / "public" / "data"
BOLIVIA_GEOJSON_PATH = DASHBOARD_DIR / "src" / "data" / "bolivia-deptos.json"


def _signed_area(ring: list[list[float]]) -> float:
    area = 0.0
    for idx in range(len(ring) - 1):
        x1, y1 = ring[idx]
        x2, y2 = ring[idx + 1]
        area += x1 * y2 - x2 * y1
    return area / 2.0


def _point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / (yj - yi) + xi
        ):
            inside = not inside
        j = i
    return inside


def _point_in_geometry(lon: float, lat: float, geom: dict[str, Any]) -> bool:
    if geom["type"] == "Polygon":
        return _point_in_ring(lon, lat, geom["coordinates"][0])
    if geom["type"] == "MultiPolygon":
        return any(_point_in_ring(lon, lat, poly[0]) for poly in geom["coordinates"])
    return False


def test_export_computations_live_and_cwd_isolated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    out_dir = tmp_path / "out"
    payload = export_computations(REPO_ROOT, out_dir)

    assert Path.cwd() == tmp_path
    comps = payload["computations"]
    assert [c["slug"] for c in comps] == [
        "reconciliar_feminicidios_ley348",
        "indicadores_por_departamento_ine_dpa",
        "comparar_delitos_obs_vs_obscd",
        "densidad_servicios_atencion_vs_denuncias",
    ]
    assert [c["row_count"] for c in comps] == [14, 11, 32, 10]

    by_slug = {c["slug"]: c for c in comps}
    rec_rows = by_slug["reconciliar_feminicidios_ley348"]["rows"]
    assert sum(r["ley348_total"] for r in rec_rows) == 552_222
    assert sum(r["fem_dash_nac"] for r in rec_rows) == 1_423
    assert sum(r["infanticidios_nac"] for r in rec_rows) == 574
    assert sum(r["trata_total"] for r in rec_rows) == 1_279

    dept_rows = by_slug["indicadores_por_departamento_ine_dpa"]["rows"]
    dept_codes = [r["codigo_ine"] for r in dept_rows if r["codigo_ine"].isdigit()]
    assert dept_codes == [f"{i:02d}" for i in range(1, 10)]
    assert all(isinstance(code, str) for code in dept_codes)

    dens_rows = by_slug["densidad_servicios_atencion_vs_denuncias"]["rows"]
    assert sum(r["total_puntos"] for r in dens_rows) == 132

    json_bytes = (out_dir / "computations.json").read_bytes()
    assert not json_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in json_bytes
    parsed = json.loads(json_bytes.decode("utf-8"))
    assert len(parsed["computations"]) == 4

    for comp in comps:
        csv_path = out_dir / comp["csv_path"]
        assert csv_path.is_file()
        raw_csv = csv_path.read_bytes()
        assert not raw_csv.startswith(b"\xef\xbb\xbf")
        assert b"\r" not in raw_csv
        with csv_path.open("r", encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        assert len(rows) == comp["row_count"]
        if comp["slug"] == "indicadores_por_departamento_ine_dpa":
            csv_codes = [r["codigo_ine"] for r in rows if r["codigo_ine"].isdigit()]
            assert csv_codes == [f"{i:02d}" for i in range(1, 10)]


@pytest.mark.parametrize(
    "sql_body",
    [
        "COPY (SELECT 1) TO 'evil.csv';",
        "CREATE TABLE evil (x INT); SELECT 1;",
        "PRAGMA version;",
        "EXPORT DATABASE 'exfil_dir';",
        "IMPORT DATABASE 'import_dir';",
        "CALL pragma_version();",
        "TRUNCATE TABLE foo;",
        "VACUUM;",
        "CHECKPOINT;",
        "USE main;",
        "SHOW TABLES;",
        "VALUES (1, 2);",
        "DESCRIBE SELECT 1;",
        "SELECT 1; EXPORT DATABASE 'exfil_dir';",
        "SELECT 1; SELECT 2;",
        "/* leading comment */\n-- another\nSHOW ALL TABLES;",
        "SELECT $$'$$; SELECT 2;",
        "SELECT $$'$$; EXPLAIN SELECT 1;",
        "SELECT $$'$$; PREPARE p AS SELECT 1;",
        "SELECT $tag$'$tag$; SELECT 2;",
        r"SELECT E'a\''; SELECT 2;",
        "SELECT 1 AS `a'b`; SELECT 2;",
        "RESET threads;",
        "SELECT $é$'$é$; SELECT 2 -- '",
        "SELECT $ñ$'$ñ$; SHOW TABLES -- '",
        "SELECT $α$'$α$; RESET threads -- '",
        "SELECT $🔥$'$🔥$; SELECT 77 -- '",
    ],
)
def test_export_computations_rejects_forbidden_sql(
    tmp_path: Path, sql_body: str
) -> None:
    comp_dir = tmp_path / "odkn" / "computations"
    comp_dir.mkdir(parents=True)
    bad_md = comp_dir / "bad.md"
    bad_md.write_text(
        "---\n"
        "type: Attested Computation\n"
        "title: Bad\n"
        "---\n\n"
        f"```sql\n{sql_body}\n```\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Forbidden SQL"):
        export_computations(tmp_path, tmp_path / "out")
    assert not (tmp_path / "exfil_dir").exists()


@pytest.mark.parametrize(
    "sql_body",
    [
        "SELECT 'unterminated",
        'SELECT "unterminated',
        "SELECT `unterminated",
        "SELECT $$unterminated",
        "SELECT $tag$unterminated",
        "SELECT $é$abc",
        r"SELECT E'a\'",
        "/* unclosed */ /* still open SELECT 1",
        "/* outer /* inner */ still open SELECT 1",
    ],
)
def test_export_computations_rejects_unterminated_sql(
    tmp_path: Path, sql_body: str
) -> None:
    comp_dir = tmp_path / "odkn" / "computations"
    comp_dir.mkdir(parents=True)
    bad_md = comp_dir / "unterminated.md"
    bad_md.write_text(
        "---\n"
        "type: Attested Computation\n"
        "title: Unterminated\n"
        "---\n\n"
        f"```sql\n{sql_body}\n```\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unterminated SQL string or comment"):
        export_computations(tmp_path, tmp_path / "out")


@pytest.mark.parametrize(
    ("sql_body", "expected"),
    [
        (
            "/* leading block comment */\n-- leading line comment\nSELECT 'a;b' AS val;",
            [{"val": "a;b"}],
        ),
        (
            "SELECT $$a;b'c$$ AS txt;",
            [{"txt": "a;b'c"}],
        ),
        (
            "SELECT $tag$a;b'c$tag$ AS txt;",
            [{"txt": "a;b'c"}],
        ),
        (
            r"SELECT E'a\'b;c' AS txt;",
            [{"txt": "a'b;c"}],
        ),
        (
            "SELECT $ñ$a;b'c$ñ$ AS txt;",
            [{"txt": "a;b'c"}],
        ),
    ],
)
def test_export_computations_allows_valid_quoted_select_with_semicolon(
    tmp_path: Path, sql_body: str, expected: list[dict[str, Any]]
) -> None:
    comp_dir = tmp_path / "odkn" / "computations"
    comp_dir.mkdir(parents=True)
    ok_md = comp_dir / "ok.md"
    ok_md.write_text(
        "---\n"
        "type: Attested Computation\n"
        "title: Ok\n"
        "---\n\n"
        f"```sql\n{sql_body}\n```\n",
        encoding="utf-8",
    )
    payload = export_computations(tmp_path, tmp_path / "out")
    assert payload["computations"][0]["rows"] == expected


def test_bare_cr_line_comment_multi_statement_rejected_directly(tmp_path: Path) -> None:
    sql = "SELECT 1 -- comment\r; SELECT 2"
    statements = _split_sql_statements(sql)
    assert len(statements) == 2

    md_path = tmp_path / "cr.md"
    body = f"```sql\n{sql}\n```\n"
    with pytest.raises(ValueError, match="Forbidden SQL"):
        _extract_single_sql(md_path, body)


def test_validate_duckdb_single_select_ast_guard(tmp_path: Path) -> None:
    md_path = tmp_path / "ast.md"
    _validate_duckdb_single_select("SELECT * FROM nonexistent_table_xyz;", md_path)

    with pytest.raises(ValueError, match="Forbidden SQL"):
        _validate_duckdb_single_select("SELECT 1; SELECT 2", md_path)

    with pytest.raises(ValueError, match="Forbidden SQL"):
        _validate_duckdb_single_select("EXPLAIN SELECT 1", md_path)

    with pytest.raises(ValueError, match="Invalid SQL syntax"):
        _validate_duckdb_single_select("SELECT FROM ;", md_path)


def test_compile_odkn_bundle_live_and_deterministic(tmp_path: Path) -> None:
    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    bundle_a = compile_odkn_bundle(REPO_ROOT, out_a)
    compile_odkn_bundle(REPO_ROOT, out_b)

    bytes_a = (out_a / "odkn-bundle.json").read_bytes()
    bytes_b = (out_b / "odkn-bundle.json").read_bytes()
    assert bytes_a == bytes_b
    assert not bytes_a.startswith(b"\xef\xbb\xbf")
    assert b"\r" not in bytes_a

    assert len(bundle_a["nodes"]) == 75
    assert len(bundle_a["edges"]) == 483
    by_kind: dict[str, int] = {}
    for edge in bundle_a["edges"]:
        by_kind[edge["kind"]] = by_kind.get(edge["kind"], 0) + 1
    assert by_kind == {"relation": 360, "lineage": 108, "resource": 15}

    assert len(bundle_a["schemas"]) == 34
    assert sorted(bundle_a["odcs"].keys()) == [
        "delitos_ley348",
        "feminicidios_microdatos_st",
        "feminicidios_series",
        "infanticidios",
    ]
    assert len(bundle_a["access"]) == 34
    assert len(bundle_a["policy"]) == 34
    assert bundle_a["drift"]["_run"]["concepts_checked"] == 34
    assert len(bundle_a["drift"]["profiles"]) == 34
    assert len(bundle_a["crosswalk_stats"]) == 8

    meta = bundle_a["bundle_meta"]
    assert meta["okf_version"] == "0.3"
    assert meta["tlp_ceiling"] == "TLP:CLEAR"
    assert meta["index_markdown"]
    assert meta["log_markdown"]
    assert meta["variables_schema_index_markdown"]


def test_serve_explorer_ephemeral_port_mime_types_and_cwd_unchanged(
    tmp_path: Path,
) -> None:
    fixtures: dict[str, tuple[str, str]] = {
        "index.html": ("<!doctype html><h1>OBS</h1>", "text/html"),
        "mod.mjs": ("export const x = 1;", "application/javascript"),
        "style.css": ("body { margin: 0; }", "text/css"),
        "data.json": ('{"ok": true}\n', "application/json"),
        "table.csv": ("codigo_ine,valor\n01,10\n", "text/csv"),
        "icon.svg": ('<svg xmlns="http://www.w3.org/2000/svg"></svg>', "image/svg+xml"),
    }
    for name, (body, _mime) in fixtures.items():
        (tmp_path / name).write_text(body, encoding="utf-8")

    cwd_before = Path.cwd()
    server = create_explorer_server(tmp_path, host="127.0.0.1", port=0, quiet=True)
    bound_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        for name, (expected_body, expected_mime) in fixtures.items():
            url = f"http://127.0.0.1:{bound_port}/{name}"
            with opener.open(url, timeout=5) as resp:
                assert resp.status == 200
                assert resp.read().decode("utf-8") == expected_body
                content_type = resp.headers.get("Content-Type", "")
                assert expected_mime in content_type
                assert resp.headers.get("Cache-Control") == "no-cache"
                assert resp.headers.get("X-Content-Type-Options") == "nosniff"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    assert Path.cwd() == cwd_before


def test_serve_explorer_blocks_symlink_escape_with_403(tmp_path: Path) -> None:
    outside_secret = tmp_path / "outside_secret.txt"
    outside_secret.write_text("TOP_SECRET_OUTSIDE_DIST", encoding="utf-8")

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
    (dist_dir / "escape.txt").symlink_to(outside_secret)

    sub_dir = dist_dir / "sub"
    sub_dir.mkdir()
    (sub_dir / "index.html").symlink_to(outside_secret)

    # Adversarial fallthrough 1: broken index.html symlink (inside dist_dir) + escaping index.htm
    sub_broken = dist_dir / "sub_broken_html_evil_htm"
    sub_broken.mkdir()
    (sub_broken / "index.html").symlink_to(dist_dir / "nonexistent_inside.html")
    (sub_broken / "index.htm").symlink_to(outside_secret)

    # Adversarial fallthrough 2: index.html subdirectory + escaping index.htm
    sub_dir_html = dist_dir / "sub_dir_html_evil_htm"
    sub_dir_html.mkdir()
    (sub_dir_html / "index.html").mkdir()
    (sub_dir_html / "index.htm").symlink_to(outside_secret)

    # Adversarial circular symlink loop (raises RuntimeError in Python 3.12 Path.resolve)
    (dist_dir / "loop_a").symlink_to(dist_dir / "loop_b")
    (dist_dir / "loop_b").symlink_to(dist_dir / "loop_a")

    sub_loop_idx = dist_dir / "sub_loop_idx"
    sub_loop_idx.mkdir()
    (sub_loop_idx / "index.html").symlink_to(sub_loop_idx / "index.html")

    server = create_explorer_server(dist_dir, host="127.0.0.1", port=0, quiet=True)
    bound_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{bound_port}/", timeout=5) as resp:
            assert resp.status == 200
            assert resp.read().decode("utf-8") == "<h1>OK</h1>"

        blocked_paths = (
            "/escape.txt",
            "/sub/",
            "/sub",
            "/sub_broken_html_evil_htm/",
            "/sub_broken_html_evil_htm",
            "/sub_dir_html_evil_htm/",
            "/sub_dir_html_evil_htm",
            "/loop_a",
            "/sub_loop_idx/",
        )
        for escaped_path in blocked_paths:
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                opener.open(f"http://127.0.0.1:{bound_port}{escaped_path}", timeout=5)
            assert exc_info.value.code == 403, f"Expected 403 for {escaped_path}"
            body = exc_info.value.read().decode("utf-8", errors="replace")
            assert "TOP_SECRET_OUTSIDE_DIST" not in body

        with pytest.raises(urllib.error.HTTPError) as exc_info:
            opener.open(f"http://127.0.0.1:{bound_port}/%00", timeout=5)
        assert exc_info.value.code == 403

        with opener.open(f"http://127.0.0.1:{bound_port}/", timeout=5) as resp:
            assert resp.status == 200
            assert resp.read().decode("utf-8") == "<h1>OK</h1>"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_serve_explorer_handles_enametoolong_and_eacces_without_dropping(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    (dist_dir / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")

    locked_dir = dist_dir / "locked"
    locked_dir.mkdir()
    locked_dir.chmod(0o000)

    server = create_explorer_server(dist_dir, host="127.0.0.1", port=0, quiet=True)
    bound_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    long_path = "/" + ("a" * 256)
    try:
        for method in ("GET", "HEAD"):
            req = urllib.request.Request(
                f"http://127.0.0.1:{bound_port}{long_path}",
                method=method,
            )
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                opener.open(req, timeout=5)
            assert exc_info.value.code == 404, f"Expected 404 for {method} {long_path}"
            assert exc_info.value.headers.get("Cache-Control") == "no-cache"
            assert exc_info.value.headers.get("X-Content-Type-Options") == "nosniff"
            exc_info.value.close()

        with opener.open(f"http://127.0.0.1:{bound_port}/", timeout=5) as resp:
            assert resp.status == 200
            assert resp.read().decode("utf-8") == "<h1>OK</h1>"

        expected_locked_status = 404 if hasattr(os, "geteuid") and os.geteuid() == 0 else 403
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            opener.open(f"http://127.0.0.1:{bound_port}/locked/child.txt", timeout=5)
        assert exc_info.value.code == expected_locked_status
        assert exc_info.value.headers.get("Cache-Control") == "no-cache"
        assert exc_info.value.headers.get("X-Content-Type-Options") == "nosniff"
        exc_info.value.close()

        with opener.open(f"http://127.0.0.1:{bound_port}/", timeout=5) as resp:
            assert resp.status == 200
            assert resp.read().decode("utf-8") == "<h1>OK</h1>"
    finally:
        locked_dir.chmod(0o755)
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)

    captured = capsys.readouterr()
    assert "Traceback" not in captured.err
    assert "OSError" not in captured.err


def test_serve_explorer_invalid_dist_dir_and_port(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist"
    with pytest.raises(FileNotFoundError):
        create_explorer_server(missing, host="127.0.0.1", port=0, quiet=True)

    regular_file = tmp_path / "file.txt"
    regular_file.write_text("not a dir", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        create_explorer_server(regular_file, host="127.0.0.1", port=0, quiet=True)

    with pytest.raises(ValueError, match="Port"):
        create_explorer_server(tmp_path, host="127.0.0.1", port=-1, quiet=True)

    with pytest.raises(ValueError, match="Port"):
        create_explorer_server(tmp_path, host="127.0.0.1", port=70000, quiet=True)

    with pytest.raises(ValueError, match="Port"):
        create_explorer_server(tmp_path, host="127.0.0.1", port=True, quiet=True)

    with pytest.raises(ValueError, match="Host"):
        create_explorer_server(tmp_path, host="   ", port=0, quiet=True)


def test_cli_serve_explorer_help_and_missing_dir(tmp_path: Path) -> None:
    runner = CliRunner()

    root_help = runner.invoke(cli, ["--help"])
    assert root_help.exit_code == 0
    for cmd_name in ("extract", "transform", "build-odkn", "all", "serve-explorer"):
        assert cmd_name in root_help.output

    sub_help = runner.invoke(cli, ["serve-explorer", "--help"])
    assert sub_help.exit_code == 0
    for opt in ("--dist-dir", "--host", "--port"):
        assert opt in sub_help.output

    missing = tmp_path / "missing-dist"
    res = runner.invoke(cli, ["serve-explorer", "--dist-dir", str(missing)])
    assert res.exit_code != 0
    assert "Traceback" not in res.output
    assert "not found" in res.output.lower()


def test_bolivia_deptos_geojson_and_point_in_polygon() -> None:
    assert BOLIVIA_GEOJSON_PATH.is_file()
    size = BOLIVIA_GEOJSON_PATH.stat().st_size
    assert 10 * 1024 <= size <= 25 * 1024

    geo = json.loads(BOLIVIA_GEOJSON_PATH.read_text(encoding="utf-8"))
    assert geo["type"] == "FeatureCollection"
    features = geo["features"]
    assert len(features) == 9
    assert [f["properties"]["codigo_ine"] for f in features] == [
        f"{i:02d}" for i in range(1, 10)
    ]

    geom_by_code: dict[str, dict[str, Any]] = {}
    for feat in features:
        props = feat["properties"]
        assert {"codigo_ine", "departamento", "sigla", "centroid"} <= set(props.keys())
        geom = feat["geometry"]
        geom_by_code[props["codigo_ine"]] = geom
        polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
        for poly in polys:
            ext_ring = poly[0]
            assert len(ext_ring) >= 4
            assert ext_ring[0] == ext_ring[-1]
            assert _signed_area(ext_ring) > 0

    dir_csv = REPO_ROOT / "odkn" / "datasets" / "data" / "directorio_atencion.csv"
    total_geo = 0
    in_bolivia = 0
    in_own_dept = 0
    with dir_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            if row["lat"].strip() and row["lon"].strip():
                total_geo += 1
                lat = float(row["lat"])
                lon = float(row["lon"])
                if any(_point_in_geometry(lon, lat, g) for g in geom_by_code.values()):
                    in_bolivia += 1
                dept_code = row["codigo_ine_departamento"]
                if _point_in_geometry(lon, lat, geom_by_code[dept_code]):
                    in_own_dept += 1

    assert total_geo == 89
    assert in_bolivia == 89
    assert in_own_dept >= 88


@pytest.mark.skipif(
    not (PUBLIC_DATA_DIR / "manifest.json").is_file(),
    reason="dashboard/public/data/ has not been synced yet",
)
def test_synced_dashboard_public_data_invariants() -> None:
    manifest = json.loads((PUBLIC_DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_odkn_files"] == 264
    assert manifest["total_tables"] == 34
    assert manifest["total_rows"] == 8_498
    assert manifest["total_csv_bytes"] == 2_406_778

    odcs_tables = sorted(t["id"] for t in manifest["tables"] if t["has_odcs"])
    assert odcs_tables == [
        "delitos_ley348",
        "feminicidios_microdatos_st",
        "feminicidios_series",
        "infanticidios",
    ]

    for tbl in manifest["tables"]:
        synced_csv = PUBLIC_DATA_DIR / tbl["path"]
        assert synced_csv.is_file()
        folder = tbl["path"].split("/")[0]
        odkn_csv = REPO_ROOT / "odkn" / folder / "data" / f"{tbl['id']}.csv"
        synced_bytes = synced_csv.read_bytes()
        assert synced_bytes == odkn_csv.read_bytes()
        assert len(synced_bytes) == tbl["bytes"]
        assert hashlib.sha256(synced_bytes).hexdigest() == tbl["sha256"]

    summary = json.loads((PUBLIC_DATA_DIR / "summary.json").read_text(encoding="utf-8"))
    kpis = summary["kpis"]
    assert kpis == {
        "ley348_total_cases": 552_222,
        "feminicidios_total": 1_423,
        "feminicidios_st_total": 1_183,
        "feminicidios_st_quarantined_rows": 21,
        "infanticidios_total": 574,
        "huerfanos_total": 559,
        "trata_2026_total": 1_279,
        "tier2_documents_total": 2_754,
        "tier2_pdf_links_total": 2_694,
        "directorio_total": 132,
        "directorio_geolocated": 89,
        "odkn_datasets": 15,
        "odkn_classifications": 11,
        "odkn_crosswalks": 8,
        "odkn_total_tables": 34,
        "odkn_total_rows": 8_498,
        "odkn_concepts_nodes": 75,
        "odkn_graph_edges": 483,
        "odkn_computations": 4,
        "odkn_rules": 10,
    }
    assert summary["reconciliation_highlights"] == {
        "decimal_repairs": 7,
        "bolivia_sum_discrepancies": 4,
        "eje_dot_thousands_repairs": 6,
        "workbook_anomalies": 10,
        "st_v1_quarantined_rows": 21,
        "excluded_news_posts": 3_718,
        "excluded_spam_posts": 17,
    }
    assert len(summary["datasets_catalog"]) == 15

    # Regression check: cross-folder slug collisions (datasets/ vs concepts/) must
    # preserve Dataset titles and descriptions, never Concept metadata.
    manifest_by_id = {t["id"]: t for t in manifest["tables"] if t["category"] == "dataset"}
    catalog_by_id = {d["id"]: d for d in summary["datasets_catalog"]}

    expected_acoso_title = (
        "Acoso y Violencia Política hacia las Mujeres — ACOBOL, OEP y MP (2016-2026)"
    )
    expected_trata_title = (
        "Trata y Tráfico de Personas y Delitos Conexos — Ley N° 263 (2026)"
    )
    assert manifest_by_id["acoso_politico"]["title"] == expected_acoso_title
    assert catalog_by_id["acoso_politico"]["title"] == expected_acoso_title
    assert "Serie normalizada de denuncias de acoso" in catalog_by_id["acoso_politico"][
        "description"
    ]
    assert "Actos de presión" not in catalog_by_id["acoso_politico"]["description"]

    assert manifest_by_id["trata_y_trafico"]["title"] == expected_trata_title
    assert catalog_by_id["trata_y_trafico"]["title"] == expected_trata_title
    assert "Distribución departamental" in catalog_by_id["trata_y_trafico"]["description"]
    assert "Captación, transporte" not in catalog_by_id["trata_y_trafico"]["description"]

    bundle = json.loads((PUBLIC_DATA_DIR / "odkn-bundle.json").read_text(encoding="utf-8"))
    assert len(bundle["nodes"]) == 75
    assert len(bundle["edges"]) == 483
    assert len(bundle["schemas"]) == 34
    assert len(bundle["odcs"]) == 4
    assert len(bundle["access"]) == 34
    assert len(bundle["policy"]) == 34
    assert len(bundle["drift"]["profiles"]) == 34
    assert len(bundle["crosswalk_stats"]) == 8

    comps = json.loads((PUBLIC_DATA_DIR / "computations.json").read_text(encoding="utf-8"))
    assert [c["row_count"] for c in comps["computations"]] == [14, 11, 32, 10]
    for comp in comps["computations"]:
        assert (PUBLIC_DATA_DIR / comp["csv_path"]).is_file()


def test_serve_explorer_disables_directory_listing_with_404(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    (dist_dir / "_astro").mkdir(parents=True)
    (dist_dir / "data" / "datasets").mkdir(parents=True)
    (dist_dir / "empty_subdir").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<!doctype html><h1>OK</h1>", encoding="utf-8")
    (dist_dir / "_astro" / "app.js").write_text("console.log(1);", encoding="utf-8")
    (dist_dir / "data" / "datasets" / "x.csv").write_text("a,b\n1,2\n", encoding="utf-8")

    server = create_explorer_server(dist_dir, host="127.0.0.1", port=0, quiet=True)
    bound_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        checks = (
            ("GET", "/_astro/"),
            ("GET", "/data/"),
            ("GET", "/data/datasets/"),
            ("HEAD", "/data/"),
            ("GET", "/empty_subdir/"),
        )
        for method, path in checks:
            conn = http.client.HTTPConnection("127.0.0.1", bound_port, timeout=5)
            try:
                conn.request(method, path)
                resp = conn.getresponse()
                body = resp.read().decode("utf-8", errors="replace")
                assert resp.status == 404, f"Expected 404 for {method} {path}, got {resp.status}"
                assert "Directory listing for" not in body
                assert resp.getheader("Cache-Control") == "no-cache"
                assert resp.getheader("X-Content-Type-Options") == "nosniff"
            finally:
                conn.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_serve_explorer_rejects_dist_dir_without_index_html(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_dist"
    empty_dir.mkdir()
    with pytest.raises(FileNotFoundError, match="index.html"):
        create_explorer_server(empty_dir, host="127.0.0.1", port=0, quiet=True)

    # Escaping index.html symlink must also be rejected at startup
    outside = tmp_path / "outside.html"
    outside.write_text("<h1>OUTSIDE</h1>", encoding="utf-8")
    sym_dist = tmp_path / "sym_dist"
    sym_dist.mkdir()
    (sym_dist / "index.html").symlink_to(outside)
    with pytest.raises(FileNotFoundError, match="escapes"):
        create_explorer_server(sym_dist, host="127.0.0.1", port=0, quiet=True)

    # Invalid port/host checks must still raise ValueError even if dir lacks index.html
    with pytest.raises(ValueError, match="Port"):
        create_explorer_server(empty_dir, host="127.0.0.1", port=-1, quiet=True)
    with pytest.raises(ValueError, match="Host"):
        create_explorer_server(empty_dir, host=" ", port=0, quiet=True)

    runner = CliRunner()
    res = runner.invoke(cli, ["serve-explorer", "--dist-dir", str(empty_dir)])
    assert res.exit_code != 0
    assert "Traceback" not in res.output
    assert "index.html" in res.output


def test_serve_explorer_methods_and_open_redirect_safety(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    (dist_dir / "indicadores").mkdir(parents=True)
    (dist_dir / "datos").mkdir(parents=True)
    (dist_dir / "data").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<!doctype html><h1>Home</h1>", encoding="utf-8")
    (dist_dir / "indicadores" / "index.html").write_text("<h1>Ind</h1>", encoding="utf-8")
    (dist_dir / "datos" / "index.html").write_text("<h1>Datos</h1>", encoding="utf-8")
    (dist_dir / "data" / "summary.json").write_text('{"ok": true}\n', encoding="utf-8")

    server = create_explorer_server(dist_dir, host="127.0.0.1", port=0, quiet=True)
    bound_port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        def raw_req(method: str, path: str) -> tuple[int, dict[str, str], bytes]:
            conn = http.client.HTTPConnection("127.0.0.1", bound_port, timeout=5)
            try:
                conn.request(method, path)
                resp = conn.getresponse()
                headers = {k.lower(): v for k, v in resp.getheaders()}
                return resp.status, headers, resp.read()
            finally:
                conn.close()

        for path in ("/", "/data/summary.json"):
            status, headers, _body = raw_req("HEAD", path)
            assert status == 200, f"HEAD {path} returned {status}"
            assert headers.get("cache-control") == "no-cache"
            assert headers.get("x-content-type-options") == "nosniff"

        for method in ("POST", "PUT", "DELETE", "OPTIONS"):
            status, _headers, _body = raw_req(method, "/")
            assert status == 501, f"{method} / returned {status}"

        for evil_path in ("//evil.com/", "///evil.com", "//datos", "/indicadores?x=1"):
            status, headers, _body = raw_req("GET", evil_path)
            loc = headers.get("location", "")
            assert not loc.startswith("//"), (
                f"Protocol-relative open redirect on {evil_path}: Location={loc!r}"
            )
            if evil_path in ("//datos", "/indicadores?x=1"):
                assert status == 301
                assert loc.startswith("/") and not loc.startswith("//")

        for traversal in (
            "/%2e%2e/pyproject.toml",
            "/%252e%252e/pyproject.toml",
            "/..%5cpyproject.toml",
            "/datos/../../pyproject.toml",
        ):
            status, _headers, _body = raw_req("GET", traversal)
            assert status in (403, 404), f"Traversal {traversal} returned {status}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_explorer_module_cli_clean_errors_without_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing = tmp_path / "does_not_exist"
    cases = (
        ["serve", "--dist-dir", str(missing)],
        ["serve", "--dist-dir", str(tmp_path), "--port", "-1"],
        ["serve", "--dist-dir", str(tmp_path), "--port", "99999"],
        [
            "export-computations",
            "--repo-root",
            str(missing),
            "--out-dir",
            str(tmp_path / "out"),
        ],
    )
    for argv in cases:
        rc = explorer_main(argv)
        captured = capsys.readouterr()
        assert rc == 1, f"Expected exit code 1 for {argv}, got {rc}"
        assert "Traceback" not in captured.err
        assert "Traceback" not in captured.out
        assert "Error:" in captured.err


def test_json_safe_and_export_computations_edge_types_and_stale_cleanup(
    tmp_path: Path,
) -> None:
    # Large finite Decimal overflowing IEEE-754 double must serialize cleanly to None
    huge_dec = Decimal("1" + "0" * 309 + ".5")
    assert _json_safe(huge_dec) is None
    out_json = tmp_path / "safe.json"
    _write_json_strict(out_json, {"huge": _json_safe(huge_dec)})
    assert json.loads(out_json.read_text(encoding="utf-8")) == {"huge": None}

    # Build a synthetic mini-repo with edge DuckDB types + SQL comment containing DDL keywords
    fake_repo = tmp_path / "fake_repo"
    comp_dir = fake_repo / "odkn" / "computations"
    comp_dir.mkdir(parents=True)
    (fake_repo / "odkn" / "index.md").write_text(
        "---\nupdated: '2026-12-21T02:52:43Z'\n---\n# Index\n",
        encoding="utf-8",
    )
    comp_md = comp_dir / "edge_types.md"
    comp_md.write_text(
        "---\n"
        "type: Attested Computation\n"
        "title: Edge Types Probe\n"
        "description: Edge types & comment SQL guard probe\n"
        "---\n"
        "```sql\n"
        "-- create summary table and update 2026 counts\n"
        "/* set baseline */\n"
        "SELECT\n"
        "  '01' AS codigo_ine,\n"
        "  CAST(NULL AS INTEGER) AS null_val,\n"
        "  CAST('NaN' AS DOUBLE) AS nan_val,\n"
        "  CAST('Infinity' AS DOUBLE) AS inf_val,\n"
        "  CAST('-Infinity' AS DOUBLE) AS ninf_val,\n"
        "  CAST(123.45 AS DECIMAL(10, 2)) AS dec_val,\n"
        "  DATE '2026-01-15' AS date_val,\n"
        "  TIMESTAMP '2026-01-15 10:20:30' AS ts_val,\n"
        "  TRUE AS bool_val\n"
        ";\n"
        "```\n",
        encoding="utf-8",
    )

    out_dir = tmp_path / "out"
    stale_dir = out_dir / "computations"
    stale_dir.mkdir(parents=True)
    stale_csv = stale_dir / "stale_old.csv"
    stale_csv.write_text("col\nold\n", encoding="utf-8")

    payload = export_computations(fake_repo, out_dir)
    assert len(payload["computations"]) == 1
    row = payload["computations"][0]["rows"][0]
    assert row["codigo_ine"] == "01"
    assert row["null_val"] is None
    assert row["nan_val"] is None
    assert row["inf_val"] is None
    assert row["ninf_val"] is None
    assert row["dec_val"] == pytest.approx(123.45)
    assert row["date_val"] == "2026-01-15"
    assert row["ts_val"].startswith("2026-01-15T10:20:30")
    assert row["bool_val"] is True

    # Stale CSV from previous run must be purged
    assert not stale_csv.exists()
    assert (stale_dir / "edge_types.csv").is_file()

    # Actual DDL/DML remains blocked even when preceded by benign comments
    with pytest.raises(ValueError, match="Forbidden SQL"):
        _extract_single_sql(
            comp_md,
            "```sql\n-- benign comment\nCREATE TABLE evil(x INT);\n```",
        )
    with pytest.raises(ValueError, match="Forbidden SQL"):
        _extract_single_sql(
            comp_md,
            "```sql\n/* comment */\nUPDATE t SET a = 1;\n```",
        )

