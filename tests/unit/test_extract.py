"""Offline mocked extractor unit tests + live raw/reference snapshot integrity tests."""

from __future__ import annotations

import io
import json
import re
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import openpyxl
import pytest
from click.testing import CliRunner

from obs_oj.cli import cli
from obs_oj.extract.reference import (
    REFERENCE_SPECS,
    ReferenceSpec,
    extract_reference_snapshots,
)
from obs_oj.extract.tier1_dashboards import (
    CANONICAL_DASHBOARD_PAGES,
    EXCLUDED_URLS,
    extract_dashboards,
    parse_wpdatacharts,
    parse_wpdatatables_from_html,
)
from obs_oj.extract.tier1_media import (
    CANONICAL_WORKBOOKS,
    extract_media,
    validate_xlsx_file,
)
from obs_oj.extract.tier1_st_v1 import extract_st_v1
from obs_oj.extract.tier2_bj import (
    extract_biblioteca_juridica,
    extract_bj_records,
    resolve_bj_attachment_url,
)
from obs_oj.extract.tier2_dlp import (
    _extract_balanced_braces as extract_dlp_balanced_braces,
)
from obs_oj.extract.tier2_dlp import (
    extract_dlp,
    parse_dlp_folders_config,
    parse_dlp_grid_html,
)
from obs_oj.extract.tier2_jurisprudencia import parse_jurisprudencia_html
from obs_oj.extract.tier2_ninja_tables import NINJA_TABLES, extract_ninja_tables
from obs_oj.extract.tier2_sentencias import extract_concurso_sentencias
from obs_oj.http import TIER_ENUM, PoliteHttpClient, sha256_bytes, sha256_file

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LIVE_RAW_DIR = PROJECT_ROOT / "data" / "raw"
LIVE_REF_DIR = PROJECT_ROOT / "data" / "reference"


def _make_minimal_xlsx_bytes() -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Departamento", "Total"])
    ws.append(["La Paz", 42])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


def test_tier1_media_paginates_and_validates_xlsx_and_csv(tmp_path: Path) -> None:
    xlsx_bytes = _make_minimal_xlsx_bytes()
    csv_bytes = b"Departamento,2026\nBeni,10\n"

    # Split the 13 canonical xlsx specs across 2 pages to prove pagination loop works
    xlsx_specs = [s for s in CANONICAL_WORKBOOKS if s.filename.endswith(".xlsx")]
    csv_specs = [s for s in CANONICAL_WORKBOOKS if s.filename.endswith(".csv")]
    page1_items = [
        {
            "id": s.media_id,
            "source_url": f"https://obs.organojudicial.gob.bo/uploads/{s.filename}",
        }
        for s in xlsx_specs[:7]
    ]
    page2_items = [
        {
            "id": s.media_id,
            "source_url": f"https://obs.organojudicial.gob.bo/uploads/{s.filename}",
        }
        for s in xlsx_specs[7:]
    ]
    csv_items = [
        {
            "id": s.media_id,
            "source_url": f"https://obs.organojudicial.gob.bo/uploads/{s.filename}",
        }
        for s in csv_specs
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/wp-json/wp/v2/media":
            mime = request.url.params.get("mime_type", "")
            page = int(request.url.params.get("page", "1"))
            if "spreadsheetml" in mime:
                body = page1_items if page == 1 else page2_items
                return httpx.Response(200, json=body, headers={"X-WP-TotalPages": "2"})
            return httpx.Response(200, json=csv_items, headers={"X-WP-TotalPages": "1"})
        if request.url.path.endswith(".xlsx"):
            return httpx.Response(200, content=xlsx_bytes)
        if request.url.path.endswith(".csv"):
            return httpx.Response(200, content=csv_bytes)
        return httpx.Response(404)

    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(handler)) as client:
        results = extract_media(client, tmp_path)

    # 2 catalogs + 14 canonical workbooks
    assert len(results) == 16
    assert (tmp_path / "tier1_media" / "media_xlsx_catalog.json").exists()
    assert (tmp_path / "tier1_media" / "media_csv_catalog.json").exists()

    # Corrupted non-ZIP workbook fails closed
    bad_xlsx = tmp_path / "corrupt.xlsx"
    bad_xlsx.write_bytes(b"<html>not a zip</html>")
    with pytest.raises(ValueError, match="ZIP magic bytes"):
        validate_xlsx_file(bad_xlsx)


def test_wpdatacharts_balanced_brace_parser_preserves_outer_meta_and_render_data() -> None:
    render_json = json.dumps(
        {
            "wdtNumberFormat": "1",
            "options": {
                "title": {"text": ""},
                "series": [{"name": "Total", "data": [10, 20]}],
                "xAxis": {"categories": ["La Paz", "Beni"]},
            },
        }
    )
    sample_html = f"""
    <script>
    wpDataCharts[349] = {{
        render_data: {render_json},
        engine: "highcharts",
        type: "highcharts_basic_column_chart",
        title: "2026 ley 263 \\"por departamento\\"",
        container: "wpDataChart_349",
        follow_filtering: 0,
        wpdatatable_id: 41,
        group_chart: 1
    }}
    </script>
    """
    charts = parse_wpdatacharts(sample_html)
    assert list(charts.keys()) == [349]
    c = charts[349]
    assert c["engine"] == "highcharts"
    assert c["type"] == "highcharts_basic_column_chart"
    assert c["title"] == '2026 ley 263 "por departamento"'
    assert c["container"] == "wpDataChart_349"
    assert c["wpdatatable_id"] == 41
    assert c["group_chart"] == 1
    assert c["render_data"]["options"]["series"][0]["data"] == [10, 20]


def test_wpdatacharts_parser_edge_cases_quotes_ordering_and_fake_render_data() -> None:
    # (a) Single-quoted outer JS metadata with escaped quotes/newlines/tabs/backslashes
    single_quote_html = r"""
    <script>
    wpDataCharts[101] = {
        render_data: {"options": {"series": [{"data": [1, 2]}]}},
        engine: 'highcharts',
        type: 'highcharts_line_chart',
        title: 'Single \'Quoted\' \\ \n\tTitle',
        container: 'wpDataChart_101',
        follow_filtering: 0,
        wpdatatable_id: 29,
        group_chart: 1
    };
    </script>
    """
    parsed_sq = parse_wpdatacharts(single_quote_html)
    assert parsed_sq[101]["engine"] == "highcharts"
    assert parsed_sq[101]["type"] == "highcharts_line_chart"
    assert parsed_sq[101]["title"] == "Single 'Quoted' \\ \n\tTitle"
    assert parsed_sq[101]["container"] == "wpDataChart_101"
    assert parsed_sq[101]["wpdatatable_id"] == 29
    assert parsed_sq[101]["group_chart"] == 1

    # (b) Outer metadata appearing BEFORE render_data
    meta_before_html = """
    <script>
    wpDataCharts[102] = {
        engine: "highcharts",
        type: 'highcharts_bar_chart',
        title: "Before Render Data",
        wpdatatable_id: 29,
        render_data: {"ok": true},
        container: "wpDataChart_102",
        follow_filtering: 1
    };
    </script>
    """
    parsed_before = parse_wpdatacharts(meta_before_html)
    assert parsed_before[102]["engine"] == "highcharts"
    assert parsed_before[102]["type"] == "highcharts_bar_chart"
    assert parsed_before[102]["title"] == "Before Render Data"
    assert parsed_before[102]["wpdatatable_id"] == 29
    assert parsed_before[102]["container"] == "wpDataChart_102"
    assert parsed_before[102]["follow_filtering"] == 1
    assert parsed_before[102]["render_data"] == {"ok": True}

    # (c) render_data: null or [] must raise ValueError and NEVER steal a sibling {...} object
    null_rd_html = """
    <script>
    wpDataCharts[107] = {
        render_data: null,
        extra_obj: {"stolen": true}
    };
    </script>
    """
    with pytest.raises(ValueError, match="Expected JSON object for render_data"):
        parse_wpdatacharts(null_rd_html)

    array_rd_html = """
    <script>
    wpDataCharts[108] = {
        render_data: [1, 2],
        extra_obj: {"stolen": true}
    };
    </script>
    """
    with pytest.raises(ValueError, match="Expected JSON object for render_data"):
        parse_wpdatacharts(array_rd_html)

    # (d) "render_data: {fake}" inside a string literal and nested render_data before real one
    fake_in_string_html = """
    <script>
    wpDataCharts[109] = {
        title: "see render_data: {fake} and engine: 'wrong'",
        nested: { render_data: {"nested": true} },
        render_data: {"real": 42},
        engine: "highcharts"
    };
    </script>
    """
    parsed_fake = parse_wpdatacharts(fake_in_string_html)
    assert parsed_fake[109]["render_data"] == {"real": 42}
    assert parsed_fake[109]["engine"] == "highcharts"
    assert parsed_fake[109]["title"] == "see render_data: {fake} and engine: 'wrong'"


def test_wpdatacharts_parser_handles_js_comments_with_quotes_braces_and_int_meta() -> None:
    # (a) Line comment containing an apostrophe
    line_comment_apostrophe_html = """
    <script>
    wpDataCharts[103] = {
        // don't break on apostrophe in comment
        engine: 'highcharts',
        render_data: {"ok": true, "url": "https://example.com/a//b/*c*/"}
    };
    </script>
    """
    parsed_103 = parse_wpdatacharts(line_comment_apostrophe_html)
    assert parsed_103[103]["engine"] == "highcharts"
    assert parsed_103[103]["render_data"] == {
        "ok": True,
        "url": "https://example.com/a//b/*c*/",
    }

    # (b) Block comment containing a closing brace
    block_comment_brace_html = """
    <script>
    wpDataCharts[104] = {
        /* old closing brace } */
        engine: 'highcharts',
        render_data: {"ok": true}
    };
    </script>
    """
    parsed_104 = parse_wpdatacharts(block_comment_brace_html)
    assert parsed_104[104]["engine"] == "highcharts"
    assert parsed_104[104]["render_data"] == {"ok": True}

    # (c) Line comment containing a closing brace
    line_comment_brace_html = """
    <script>
    wpDataCharts[105] = {
        // brace in comment }
        engine: 'highcharts',
        render_data: {"ok": true}
    };
    </script>
    """
    parsed_105 = parse_wpdatacharts(line_comment_brace_html)
    assert parsed_105[105]["engine"] == "highcharts"
    assert parsed_105[105]["render_data"] == {"ok": True}

    # (d) Trailing block and line comments after integer metadata values
    int_meta_comments_html = """
    <script>
    wpDataCharts[106] = {
        wpdatatable_id: 29 /* table id */,
        follow_filtering: 1 // enabled
        ,
        group_chart: 0 /* off */,
        render_data: {"ok": true}
    };
    </script>
    """
    parsed_106 = parse_wpdatacharts(int_meta_comments_html)
    assert parsed_106[106]["wpdatatable_id"] == 29
    assert parsed_106[106]["follow_filtering"] == 1
    assert parsed_106[106]["group_chart"] == 0
    assert parsed_106[106]["render_data"] == {"ok": True}

    # (e) Non-integer trailing token on int metadata key is still ignored
    bad_int_meta_html = """
    <script>
    wpDataCharts[110] = {
        wpdatatable_id: 29abc,
        follow_filtering: 1.5,
        render_data: {"ok": true}
    };
    </script>
    """
    parsed_110 = parse_wpdatacharts(bad_int_meta_html)
    assert "wpdatatable_id" not in parsed_110[110]
    assert "follow_filtering" not in parsed_110[110]
    assert parsed_110[110]["render_data"] == {"ok": True}


def test_dashboards_ajax_vs_inline_table31_and_excluded_urls(tmp_path: Path) -> None:
    # Verify spam/broken/stub exclusions are codified and disjoint from canonical pages
    canonical_paths = {p.path for p in CANONICAL_DASHBOARD_PAGES}
    assert len(canonical_paths) == 8
    assert canonical_paths.isdisjoint(EXCLUDED_URLS)
    for forbidden in (
        "/wp-json/wp/v2/posts",
        "/wp-json/wp/v2/pages?per_page=100",
        "/indicadores-personal-tcp/",
        "/indicador-violencia-sexual/",
        "/prueba-n/",
        "/test22/",
        "/indicadores/",
        "/cruce-de-variables/",
    ):
        assert forbidden in EXCLUDED_URLS

    ajax_desc = json.dumps(
        {
            "tableWpId": 13,
            "serverSide": True,
            "dataTableParams": {
                "ajax": {
                    "url": "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php?action=get_wdtable&table_id=13"
                }
            },
        }
    )
    inline_desc = json.dumps({"tableWpId": 31, "serverSide": False, "dataTableParams": {}})

    fem_html = f"""
    <input type="hidden" id="table_1_desc" value='{ajax_desc}' />
    <input type="hidden" id="wdtNonceFrontendEdit_13" value="abc1234567" />
    <table id="table_1" data-wpdatatable_id="13">
      <thead><tr><th>wdt_ID</th><th>Gestión</th><th>Feminicidios</th></tr></thead>
      <tbody><tr><td>1</td><td>2013</td><td>31</td></tr></tbody>
    </table>
    """
    tcp_html = f"""
    <input type="hidden" id="table_1_desc" value='{inline_desc}' />
    <table id="table_1" data-wpdatatable_id="31">
      <thead>
        <tr><th>CARGO</th><th>MUJERES GESTIÓN 2022</th><th>VARONES GESTIÓN 2022</th></tr>
      </thead>
      <tbody>
        <tr><td>MAGISTRADAS /OS</td><td>4</td><td>5</td></tr>
        <tr><td>CONSULTORES</td><td>15</td><td>3</td></tr>
      </tbody>
    </table>
    """

    ajax_calls: list[dict[str, list[str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/denuncias-de-feminicidio/":
            return httpx.Response(200, text=fem_html)
        if request.url.path == "/indicadores-personal-tcp-2025/":
            return httpx.Response(200, text=tcp_html)
        if request.url.path == "/wp-admin/admin-ajax.php":
            table_id = request.url.params.get("table_id")
            # table_31 MUST NEVER hit admin-ajax.php!
            assert table_id != "31"
            body_params = parse_qs(request.content.decode("utf-8"))
            ajax_calls.append(body_params)
            assert body_params["length"] == ["-1"]
            assert body_params["wdtNonce"] == ["abc1234567"]
            return httpx.Response(
                200,
                json={
                    "draw": 1,
                    "recordsTotal": "2",
                    "recordsFiltered": "2",
                    "data": [["1", "2013", "31"], ["2", "2014", "103"]],
                },
            )
        return httpx.Response(200, text="<html><body>empty dashboard</body></html>")

    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(handler)) as client:
        extract_dashboards(client, tmp_path)

    assert len(ajax_calls) == 1
    wdt13 = json.loads((tmp_path / "tier1_wdtable" / "wdtable_13.json").read_text(encoding="utf-8"))
    assert wdt13["server_side"] is True
    assert wdt13["headers"] == ["wdt_ID", "Gestión", "Feminicidios"]
    assert len(wdt13["data"]) == 2

    wdt31 = json.loads((tmp_path / "tier1_wdtable" / "wdtable_31.json").read_text(encoding="utf-8"))
    assert wdt31["server_side"] is False
    assert wdt31["headers"] == ["CARGO", "MUJERES GESTIÓN 2022", "VARONES GESTIÓN 2022"]
    assert len(wdt31["data"]) == 2
    assert wdt31["data"][0] == ["MAGISTRADAS /OS", "4", "5"]

    parsed_tables = parse_wpdatatables_from_html(tcp_html)
    assert len(parsed_tables) == 1 and parsed_tables[0].server_side is False


def test_dashboards_stale_cached_nonce_recovers_by_refreshing_html(tmp_path: Path) -> None:
    ajax_desc = json.dumps(
        {
            "tableWpId": 13,
            "serverSide": True,
            "dataTableParams": {
                "ajax": {
                    "url": "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php?action=get_wdtable&table_id=13"
                }
            },
        }
    )
    stale_html = f"""
    <input type="hidden" id="table_1_desc" value='{ajax_desc}' />
    <input type="hidden" id="wdtNonceFrontendEdit_13" value="STALE_NONCE" />
    <table id="table_1" data-wpdatatable_id="13"><thead><tr><th>wdt_ID</th></tr></thead></table>
    """
    fresh_html = stale_html.replace("STALE_NONCE", "FRESH_NONCE")

    # Pre-populate cached HTML for all 8 pages, with stale nonce on feminicidios
    dash_dir = tmp_path / "tier1_dashboard"
    dash_dir.mkdir(parents=True, exist_ok=True)
    for p in CANONICAL_DASHBOARD_PAGES:
        (dash_dir / f"{p.slug}.html").write_text(
            stale_html if p.slug == "feminicidios" else "<html></html>",
            encoding="utf-8",
        )

    seen_nonces: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/denuncias-de-feminicidio/":
            return httpx.Response(200, text=fresh_html)
        if request.url.path == "/wp-admin/admin-ajax.php":
            nonce = parse_qs(request.content.decode("utf-8"))["wdtNonce"][0]
            seen_nonces.append(nonce)
            if nonce == "STALE_NONCE":
                return httpx.Response(200, content=b"")
            return httpx.Response(
                200,
                json={"draw": 1, "recordsTotal": "1", "recordsFiltered": "1", "data": [["1"]]},
            )
        return httpx.Response(404)

    with PoliteHttpClient(
        delay_seconds=0.0,
        skip_existing=True,
        transport=httpx.MockTransport(handler),
    ) as client:
        results = extract_dashboards(client, tmp_path)

    assert seen_nonces == ["STALE_NONCE", "FRESH_NONCE"]
    # Zero duplicate artifact IDs after refresh
    ids = [r.artifact_id for r in results]
    assert len(ids) == len(set(ids))


def test_dashboards_multitable_stale_cached_nonce_recovers_all_tables_with_one_refresh(
    tmp_path: Path,
) -> None:
    desc_13 = json.dumps(
        {
            "tableWpId": 13,
            "serverSide": True,
            "dataTableParams": {
                "ajax": {
                    "url": "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php?action=get_wdtable&table_id=13"
                }
            },
        }
    )
    desc_48 = json.dumps(
        {
            "tableWpId": 48,
            "serverSide": True,
            "dataTableParams": {
                "ajax": {
                    "url": "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php?action=get_wdtable&table_id=48"
                }
            },
        }
    )
    desc_inline = json.dumps({"tableWpId": 99, "serverSide": False, "dataTableParams": {}})

    stale_html = f"""
    <input type="hidden" id="table_1_desc" value='{desc_13}' />
    <input type="hidden" id="wdtNonceFrontendEdit_13" value="STALE_13" />
    <table id="table_1" data-wpdatatable_id="13">
      <thead><tr><th>wdt_ID</th><th>Val</th></tr></thead>
    </table>
    <input type="hidden" id="table_2_desc" value='{desc_48}' />
    <input type="hidden" id="wdtNonceFrontendEdit_48" value="STALE_48" />
    <table id="table_2" data-wpdatatable_id="48">
      <thead><tr><th>wdt_ID</th><th>Dept</th></tr></thead>
    </table>
    <input type="hidden" id="table_3_desc" value='{desc_inline}' />
    <table id="table_3" data-wpdatatable_id="99">
      <thead><tr><th>Label</th></tr></thead>
      <tbody><tr><td>STALE_INLINE</td></tr></tbody>
    </table>
    """
    fresh_html = (
        stale_html.replace("STALE_13", "FRESH_13")
        .replace("STALE_48", "FRESH_48")
        .replace("STALE_INLINE", "FRESH_INLINE")
    )

    dash_dir = tmp_path / "tier1_dashboard"
    dash_dir.mkdir(parents=True, exist_ok=True)
    for p in CANONICAL_DASHBOARD_PAGES:
        (dash_dir / f"{p.slug}.html").write_text(
            stale_html if p.slug == "feminicidios" else "<html></html>",
            encoding="utf-8",
        )

    html_refreshes = 0
    seen_ajax: list[tuple[str | None, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal html_refreshes
        if request.url.path == "/denuncias-de-feminicidio/":
            html_refreshes += 1
            return httpx.Response(200, text=fresh_html)
        if request.url.path == "/wp-admin/admin-ajax.php":
            tid = request.url.params.get("table_id")
            nonce = parse_qs(request.content.decode("utf-8"))["wdtNonce"][0]
            seen_ajax.append((tid, nonce))
            if tid == "13" and nonce == "FRESH_13":
                return httpx.Response(
                    200,
                    json={
                        "draw": 1,
                        "recordsTotal": "1",
                        "recordsFiltered": "1",
                        "data": [["1", "A"]],
                    },
                )
            if tid == "48" and nonce == "FRESH_48":
                return httpx.Response(
                    200,
                    json={
                        "draw": 1,
                        "recordsTotal": "1",
                        "recordsFiltered": "1",
                        "data": [["1", "LP"]],
                    },
                )
            return httpx.Response(200, content=b"")
        return httpx.Response(404)

    with PoliteHttpClient(
        delay_seconds=0.0,
        skip_existing=True,
        transport=httpx.MockTransport(handler),
    ) as client:
        results = extract_dashboards(client, tmp_path)

    assert html_refreshes == 1
    assert seen_ajax == [("13", "STALE_13"), ("13", "FRESH_13"), ("48", "FRESH_48")]
    wdt13 = json.loads((tmp_path / "tier1_wdtable" / "wdtable_13.json").read_text(encoding="utf-8"))
    wdt48 = json.loads((tmp_path / "tier1_wdtable" / "wdtable_48.json").read_text(encoding="utf-8"))
    wdt99 = json.loads((tmp_path / "tier1_wdtable" / "wdtable_99.json").read_text(encoding="utf-8"))
    assert wdt13["data"] == [["1", "A"]]
    assert wdt48["data"] == [["1", "LP"]]
    assert wdt99["data"] == [["FRESH_INLINE"]]
    ids = [r.artifact_id for r in results]
    assert len(ids) == len(set(ids))


def test_st_v1_extractor_validates_campos_and_dataset_assertions(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["content-type"].startswith("application/json")
        if request.url.path == "/wp-json/st/v1/obtener-campos":
            return httpx.Response(
                200,
                json={"status": "ok", "data": [{"nombre_columna": "gestion"}]},
            )
        if request.url.path == "/wp-json/st/v1/obtener-dataset":
            body = json.loads(request.content.decode("utf-8"))
            assert body == {"campos_dataset": ["gestion"]}
            return httpx.Response(
                200,
                json={"mensaje": "ok", "collection": [{"gestion": "2020", "cantidad": "5"}]},
            )
        return httpx.Response(404)

    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(handler)) as client:
        results = extract_st_v1(client, tmp_path)
    assert len(results) == 2


def test_bj_leaf_record_extraction_ignores_metadata_dicts() -> None:
    payload = {
        "status": "ok",
        "data_complete": {
            "nacional": {
                "categoria_config": {"id": 1, "label": "Nacional"},
                "tribunales": [{"id_tribunal": 9, "nombre": "TSJ"}],
                "sistemas": [{"id_sistema": 2, "nombre": "Universal"}],
                "data": {
                    "Penal": [
                        {"id_biblioteca": "101", "titulo": "Ley 348"},
                        {"id_biblioteca": "102", "titulo": "Ley 263"},
                    ],
                    "Constitucional": {
                        "Bolivia": [{"id_biblioteca": "103", "titulo": "SCP 001"}],
                    },
                },
            }
        },
    }
    records = extract_bj_records(payload)
    assert [r["id_biblioteca"] for r in records] == ["101", "102", "103"]
    assert (
        resolve_bj_attachment_url("../wp-content/anexos/archivos/normativa/", "doc.pdf")
        == "https://obs.organojudicial.gob.bo/wp-content/anexos/archivos/normativa/doc.pdf"
    )


def test_bj_extractor_uses_form_urlencoded_and_skips_recomendaciones_details(
    tmp_path: Path,
) -> None:
    detail_calls: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["content-type"].startswith("application/x-www-form-urlencoded")
        form = parse_qs(request.content.decode("utf-8"))
        if request.url.path == "/wp-json/gral/v1/get-parametros-from":
            return httpx.Response(200, json={"status": "ok", "data": []})
        if request.url.path == "/wp-json/cont/v1/get-paises":
            return httpx.Response(200, json={"data": [{"cod_pais": "1", "pais": "Bolivia"}]})
        if request.url.path == "/wp-json/cont/v1/contents-bj":
            lib = form["biblioteca"][0]
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "data_complete": {
                        "vacio": {"data": [{"id_biblioteca": f"{lib}_1", "titulo": "Item"}]}
                    },
                },
            )
        if request.url.path == "/wp-json/cont/v1/get-content-bj":
            lib = form["biblioteca"][0]
            rec_id = form["id_biblioteca"][0]
            assert lib != "recomendaciones"
            detail_calls.append((lib, rec_id))
            return httpx.Response(200, json={"status": "ok", "data": {"id_biblioteca": rec_id}})
        return httpx.Response(404)

    # Default mode: only jurisprudencia_relevante fetches details
    dir_default = tmp_path / "default"
    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(handler)) as client:
        extract_biblioteca_juridica(client, dir_default, fetch_all_details=False)
    assert detail_calls == [("jurisprudencia_relevante", "jurisprudencia_relevante_1")]

    # Opt-in mode: normas + jurisprudencia + jurisprudencia_relevante (still NEVER recomendaciones)
    detail_calls.clear()
    dir_all = tmp_path / "all"
    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(handler)) as client:
        extract_biblioteca_juridica(client, dir_all, fetch_all_details=True)
    assert detail_calls == [
        ("normas", "normas_1"),
        ("jurisprudencia", "jurisprudencia_1"),
        ("jurisprudencia_relevante", "jurisprudencia_relevante_1"),
    ]


def test_sentencias_extractor_fetches_summary_and_all_details(tmp_path: Path) -> None:
    seen_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["content-type"].startswith("application/x-www-form-urlencoded")
        if request.url.path == "/wp-json/cont/v1/contents-sentencias":
            return httpx.Response(
                200,
                json={"status": "ok", "data": [{"id_sentencia": "10"}, {"id_sentencia": "20"}]},
            )
        if request.url.path == "/wp-json/cont/v1/get-content-sentencia":
            sid = parse_qs(request.content.decode("utf-8"))["id_sentencia"][0]
            seen_ids.append(sid)
            return httpx.Response(200, json={"status": "ok", "data": {"id": sid, "hechos": "x"}})
        return httpx.Response(404)

    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(handler)) as client:
        results = extract_concurso_sentencias(client, tmp_path)

    assert len(results) == 3
    assert seen_ids == ["10", "20"]


def test_dlp_folders_nonce_rows_per_page_250_and_sitemap_parity(tmp_path: Path) -> None:
    sitemap_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://obs.organojudicial.gob.bo/documento/doc-pdf/</loc></url>
      <url><loc>https://obs.organojudicial.gob.bo/documento/doc-self/</loc></url>
      <url><loc>https://obs.organojudicial.gob.bo/documento/doc-missing/</loc></url>
    </urlset>
    """
    dlp_params_json = json.dumps(
        {
            "ajax_url": "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php",
            "ajax_nonce": "deadbeef01",
        }
    )
    pub_html = f"""
    <script id='dlp-folders-js-before'>
    var dlp_folders_params = {dlp_params_json}
    </script>
    <ul>
      <li class="dlp-folder" data-category-id="5">
        <span class="dlp-category-name">Investigaciones</span>
        <ul>
          <li class="dlp-folder" data-category-id="7">
            <span class="dlp-category-name">Investigaciones Nacionales</span>
          </li>
        </ul>
      </li>
    </ul>
    """
    grid_html = """
    <div class="dlp-grid-container">
      <div class="dlp-grid-card">
        <div class="dlp-grid-card-title">
          <a href="https://obs.organojudicial.gob.bo/documento/doc-pdf/">Doc PDF</a>
        </div>
        <div class="dlp-grid-card-excerpt">Resumen PDF</div>
        <div class="dlp-grid-card-file-size">4 MB</div>
        <div class="dlp-grid-card-download-count"><svg></svg>12</div>
        <div class="dlp-grid-card-document-link-wrap">
          <a data-download-id="999"
             href="https://obs.organojudicial.gob.bo/uploads/doc.pdf"
             download="doc.pdf"
             type="application/pdf">Descargar</a>
        </div>
        <div class="dlp-grid-card-featured-img">
          <img data-src="https://obs.organojudicial.gob.bo/uploads/thumb.png" />
        </div>
      </div>
      <div class="dlp-grid-card">
        <div class="dlp-grid-card-title">
          <a href="https://obs.organojudicial.gob.bo/documento/doc-self/">Doc Self</a>
        </div>
        <div class="dlp-grid-card-document-link-wrap">
          <a href="https://obs.organojudicial.gob.bo/documento/doc-self/">Ver detalle</a>
        </div>
      </div>
    </div>
    """

    nonce, folders = parse_dlp_folders_config(pub_html)
    assert nonce == "deadbeef01"
    assert [(f.category_id, f.has_children) for f in folders] == [("5", True), ("7", False)]

    cards = parse_dlp_grid_html(
        grid_html, category_id="7", category_name="Investigaciones Nacionales"
    )
    assert len(cards) == 2
    assert cards[0]["wp_post_id"] == "999"
    assert cards[0]["download_count"] == 12
    assert cards[0]["mime_type"] == "application/pdf"
    assert cards[1]["wp_post_id"] == ""
    assert cards[1]["file_url"] == cards[1]["document_url"]

    fetched_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        fetched_paths.append(request.url.path)
        assert not request.url.path.endswith(".pdf")
        if request.url.path == "/wp-sitemap-posts-dlp_document-1.xml":
            return httpx.Response(200, text=sitemap_xml)
        if request.url.path == "/publicaciones/":
            return httpx.Response(200, text=pub_html)
        if request.url.path == "/wp-admin/admin-ajax.php":
            form = parse_qs(request.content.decode("utf-8"))
            assert form["category_id"] == ["7"]  # Parent folder 5 skipped!
            assert form["action"] == ["dlp_fetch_table"]
            assert form["_ajax_nonce"] == ["deadbeef01"]
            assert form["shortcode_atts[rows_per_page]"] == ["250"]
            return httpx.Response(200, json={"html": grid_html, "layout": "grid"})
        if request.url.path in ("/documento/doc-missing/", "/documento/doc-self/"):
            return httpx.Response(200, text="<html><body>detail page</body></html>")
        return httpx.Response(404)

    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(handler)) as client:
        extract_dlp(client, tmp_path)

    assert (tmp_path / "tier2_dlp" / "category_7.json").exists()
    assert not (tmp_path / "tier2_dlp" / "category_5.json").exists()
    assert (tmp_path / "tier2_dlp" / "pages" / "doc-missing.html").exists()
    assert (tmp_path / "tier2_dlp" / "self_linked" / "doc-self.html").exists()


def test_dlp_balanced_braces_nested_params_and_stale_nonce_recovery(tmp_path: Path) -> None:
    nested_params_json = json.dumps(
        {
            "ajax_url": "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php",
            "ajax_nonce": "FRESH_DLP_NONCE",
            "nested_opts": {"label": "value with } brace", "nested": {"ok": True}},
        }
    )
    fresh_pub_html = f"""
    <script id="dlp-folders-js-before">
    var dlp_folders_params = {nested_params_json};
    </script>
    <ul>
      <li class="dlp-folder" data-category-id="7"><span class="dlp-category-name">Cat 7</span></li>
      <li class="dlp-folder" data-category-id="8"><span class="dlp-category-name">Cat 8</span></li>
    </ul>
    """
    stale_pub_html = fresh_pub_html.replace("FRESH_DLP_NONCE", "STALE_DLP_NONCE")

    parsed_nonce, parsed_folders = parse_dlp_folders_config(fresh_pub_html)
    assert parsed_nonce == "FRESH_DLP_NONCE"
    assert [f.category_id for f in parsed_folders] == ["7", "8"]

    sitemap_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://obs.organojudicial.gob.bo/documento/doc-7/</loc></url>
      <url><loc>https://obs.organojudicial.gob.bo/documento/doc-8/</loc></url>
    </urlset>
    """
    dlp_dir = tmp_path / "tier2_dlp"
    dlp_dir.mkdir(parents=True, exist_ok=True)
    (dlp_dir / "sitemap_dlp_document.xml").write_text(sitemap_xml, encoding="utf-8")
    (dlp_dir / "publicaciones.html").write_text(stale_pub_html, encoding="utf-8")

    pub_refreshes = 0
    seen_nonces: list[tuple[str, str]] = []

    def card_html(slug: str) -> str:
        return (
            f'<div class="dlp-grid-card">'
            f'<div class="dlp-grid-card-title">'
            f'<a href="https://obs.organojudicial.gob.bo/documento/{slug}/">{slug}</a>'
            f'</div>'
            f'<div class="dlp-grid-card-document-link-wrap">'
            f'<a href="https://obs.organojudicial.gob.bo/uploads/{slug}.pdf">PDF</a>'
            f'</div></div>'
        )

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal pub_refreshes
        if request.url.path == "/publicaciones/":
            pub_refreshes += 1
            return httpx.Response(200, text=fresh_pub_html)
        if request.url.path == "/wp-admin/admin-ajax.php":
            form = parse_qs(request.content.decode("utf-8"))
            cat_id = form["category_id"][0]
            nonce = form["_ajax_nonce"][0]
            seen_nonces.append((cat_id, nonce))
            if nonce != "FRESH_DLP_NONCE":
                return httpx.Response(403, text="-1")
            return httpx.Response(200, json={"html": card_html(f"doc-{cat_id}")})
        return httpx.Response(404)

    with PoliteHttpClient(
        delay_seconds=0.0,
        skip_existing=True,
        transport=httpx.MockTransport(handler),
    ) as client:
        results = extract_dlp(client, tmp_path)

    assert pub_refreshes == 1
    assert seen_nonces == [
        ("7", "STALE_DLP_NONCE"),
        ("7", "FRESH_DLP_NONCE"),
        ("8", "FRESH_DLP_NONCE"),
    ]
    assert (dlp_dir / "category_7.json").exists()
    assert (dlp_dir / "category_8.json").exists()
    ids = [r.artifact_id for r in results]
    assert len(ids) == len(set(ids))


def test_dlp_rejects_null_non_string_and_blank_ajax_nonce_and_skips_js_comments() -> None:
    for bad_payload in (
        {"ajax_nonce": None},
        {"ajax_nonce": 123},
        {"ajax_nonce": True},
        {"ajax_nonce": ""},
        {"ajax_nonce": "   "},
        {},
    ):
        html_doc = f"<script>var dlp_folders_params = {json.dumps(bad_payload)};</script>"
        with pytest.raises(ValueError, match="Missing ajax_nonce"):
            parse_dlp_folders_config(html_doc)

    # End-to-end parse_dlp_folders_config with JS line, block, and trailing comments
    line_comment_html = """
    <script>
    var dlp_folders_params = {
        // don't }
        "ajax_nonce": "nonce_line_ok"
    };
    </script>
    """
    nonce_line, folders_line = parse_dlp_folders_config(line_comment_html)
    assert nonce_line == "nonce_line_ok"
    assert folders_line == []

    block_comment_html = """
    <script>
    var dlp_folders_params = {
        /* } */ "ajax_nonce": "nonce_block_ok"
    };
    </script>
    """
    nonce_block, folders_block = parse_dlp_folders_config(block_comment_html)
    assert nonce_block == "nonce_block_ok"
    assert folders_block == []

    trailing_comment_html = """
    <script>
    var dlp_folders_params = {
        "ajax_nonce": "ok" /* trailing comment */
    };
    </script>
    """
    nonce_trailing, folders_trailing = parse_dlp_folders_config(trailing_comment_html)
    assert nonce_trailing == "ok"
    assert folders_trailing == []

    # Comment-like tokens and escapes inside JSON strings remain intact verbatim
    url_params_obj = (
        "{\n"
        '    "ajax_url": "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php?q=/*}*/",\n'
        '    "note": "keep \\" // and \\\\ intact",\n'
        '    "ajax_nonce": "nonce_url_ok" /* ok */\n'
        "}"
    )
    url_comment_html = f"<script>var dlp_folders_params = {url_params_obj};</script>"
    nonce_url, folders_url = parse_dlp_folders_config(url_comment_html)
    assert nonce_url == "nonce_url_ok"
    assert folders_url == []
    parsed_obj = json.loads(extract_dlp_balanced_braces(url_params_obj, 0))
    assert (
        parsed_obj["ajax_url"]
        == "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php?q=/*}*/"
    )
    assert parsed_obj["note"] == 'keep " // and \\ intact'
    assert parsed_obj["ajax_nonce"] == "nonce_url_ok"

    # Block comment preserves token boundaries; unterminated comments/braces fail closed
    assert extract_dlp_balanced_braces('{"a": 1/*c*/2}', 0) == '{"a": 1 2}'
    for malformed_html, err_pat in (
        (
            '<script>var dlp_folders_params = { /* unterminated "ajax_nonce": "x" };</script>',
            "Unterminated block comment",
        ),
        (
            '<script>var dlp_folders_params = { /*/ "ajax_nonce": "x" };</script>',
            "Unterminated block comment",
        ),
        (
            '<script>var dlp_folders_params = { "ajax_nonce": "x" // eof',
            "Unbalanced braces",
        ),
    ):
        with pytest.raises(ValueError, match=err_pat):
            parse_dlp_folders_config(malformed_html)


def test_jurisprudencia_dom_parser_deduplicates_3x_links_and_extracts_tsj_tcp() -> None:
    fixture = """
    <section class="gbr-institution" data-gbr-collection="resoluciones-genesis">
      <span class="gbr-institution-name">Tribunal Supremo de Justicia</span>
      <details class="gbr-year">
        <summary>
          <span class="gbr-folder-icon">📁</span>
          <span>Gestión 2026</span>
          <span class="gbr-count">1 documentos</span>
        </summary>
        <details class="gbr-group">
          <summary>Beni<span class="gbr-count">1 documentos</span></summary>
          <details class="gbr-group">
            <summary>Sala Penal<span class="gbr-count">1 documentos</span></summary>
            <ul class="gbr-files">
              <li class="gbr-file">
                <a class="gbr-file-name" href="https://obs.organojudicial.gob.bo/wp-content/uploads/AS-1.pdf">AS-1</a>
                <small class="gbr-file-meta">AS-1.pdf · 3.26 MB</small>
                <div class="gbr-actions">
                  <a class="gbr-action" href="https://obs.organojudicial.gob.bo/wp-content/uploads/AS-1.pdf">Abrir</a>
                  <a class="gbr-action" href="https://obs.organojudicial.gob.bo/wp-content/uploads/AS-1.pdf">Descargar</a>
                </div>
              </li>
            </ul>
          </details>
        </details>
      </details>
    </section>
    <section class="gbr-institution" data-gbr-collection="tribunal-constitucional">
      <span class="gbr-institution-name">Tribunal Constitucional Plurinacional</span>
      <details class="gbr-year">
        <summary><span>Gestión 2025</span><span class="gbr-count">1 documentos</span></summary>
        <details class="gbr-group">
          <summary>La Paz<span class="gbr-count">1 documentos</span></summary>
          <ul class="gbr-files">
            <li class="gbr-file">
              <a class="gbr-file-name" href="https://obs.organojudicial.gob.bo/wp-content/uploads/SCP-9.pdf">SCP-9</a>
              <small class="gbr-file-meta">SCP-9.pdf · 1.10 MB</small>
              <a class="gbr-action" href="https://obs.organojudicial.gob.bo/wp-content/uploads/SCP-9.pdf">Abrir</a>
            </li>
          </ul>
        </details>
      </details>
    </section>
    """
    rows = parse_jurisprudencia_html(fixture)
    assert len(rows) == 2
    assert rows[0] == {
        "institution": "Tribunal Supremo de Justicia",
        "collection": "resoluciones-genesis",
        "year": 2026,
        "department": "Beni",
        "sala": "Sala Penal",
        "resolution_code": "AS-1",
        "filename": "AS-1.pdf",
        "file_size_label": "3.26 MB",
        "pdf_url": "https://obs.organojudicial.gob.bo/wp-content/uploads/AS-1.pdf",
    }
    assert rows[1]["collection"] == "tribunal-constitucional"
    assert rows[1]["department"] == "La Paz"
    assert rows[1]["sala"] == ""
    assert rows[1]["year"] == 2025


def test_ninja_tables_extractor_fetches_all_13_tables_no_nonce(tmp_path: Path) -> None:
    seen_ids: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.params["action"] == "wp_ajax_ninja_tables_public_action"
        assert request.url.params["target_action"] == "get-all-data"
        tid = int(request.url.params["table_id"])
        seen_ids.append(tid)
        return httpx.Response(200, json=[{"value": {"___id___": 1, "oficinas": "Test"}}])

    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(handler)) as client:
        results = extract_ninja_tables(client, tmp_path)

    assert len(results) == 13
    assert seen_ids == [t.table_id for t in NINJA_TABLES]


def test_reference_extractor_verifies_sha256_and_fails_closed_on_mismatch(tmp_path: Path) -> None:
    csv_payload = b"codigo_ine,departamento\r\n01,Chuquisaca\r\n02,La Paz\r\n"
    spec = ReferenceSpec(
        artifact_id="test_depts",
        repo="andres-chirinos/datos-bo",
        commit_sha="a" * 40,
        upstream_path="knowledge/bundles/ine-dpa/departamentos.csv",
        local_relpath="ine_dpa/departamentos.csv",
        expected_sha256=sha256_bytes(csv_payload),
    )

    hits = 0

    def ok_handler(request: httpx.Request) -> httpx.Response:
        nonlocal hits
        hits += 1
        return httpx.Response(200, content=csv_payload)

    with PoliteHttpClient(
        delay_seconds=0.0,
        transport=httpx.MockTransport(ok_handler),
    ) as client:
        manifest_path = extract_reference_snapshots(client, tmp_path, specs=(spec,))

    assert hits == 1
    # Raw CRLF bytes preserved unmodified!
    assert (tmp_path / "ine_dpa" / "departamentos.csv").read_bytes() == csv_payload
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["artifacts"][0]["row_count"] == 2
    assert manifest["artifacts"][0]["sha256_verified"] is True

    # --skip-existing reuses verified file without HTTP calls
    with PoliteHttpClient(
        delay_seconds=0.0,
        skip_existing=True,
        transport=httpx.MockTransport(ok_handler),
    ) as client:
        extract_reference_snapshots(client, tmp_path, specs=(spec,))
    assert hits == 1

    # Tampered upstream bytes fail closed
    def bad_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"tampered,csv\n")

    bad_dir = tmp_path / "bad"
    with PoliteHttpClient(
        delay_seconds=0.0,
        transport=httpx.MockTransport(bad_handler),
    ) as client:
        with pytest.raises(ValueError, match="SHA-256 mismatch"):
            extract_reference_snapshots(client, bad_dir, specs=(spec,))


def test_cli_help_options_and_placeholder_stubs() -> None:
    runner = CliRunner()

    res_root = runner.invoke(cli, ["--help"])
    assert res_root.exit_code == 0
    for cmd in ("extract", "transform", "build-odkn", "all"):
        assert cmd in res_root.output

    res_extract = runner.invoke(cli, ["extract", "--help"])
    assert res_extract.exit_code == 0
    for opt in ("--raw-dir", "--ref-dir", "--skip-existing", "--delay", "--all-media"):
        assert opt in res_extract.output

    res_transform = runner.invoke(cli, ["transform", "--help"])
    assert res_transform.exit_code == 0
    for opt in ("--raw-dir", "--ref-dir", "--out-dir"):
        assert opt in res_transform.output

    res_build = runner.invoke(cli, ["build-odkn", "--help"])
    assert res_build.exit_code == 0
    for opt in ("--processed-dir", "--raw-dir", "--ref-dir", "--odkn-dir"):
        assert opt in res_build.output

    res_all = runner.invoke(cli, ["all", "--help"])
    assert res_all.exit_code == 0
    for opt in ("--skip-extract", "--raw-dir", "--ref-dir", "--processed-dir", "--odkn-dir"):
        assert opt in res_all.output

    # Clean Click BadParameter rejection for invalid --delay / --timeout values
    for bad_args in (
        ["extract", "--delay", "-1"],
        ["extract", "--delay", "nan"],
        ["extract", "--delay", "inf"],
        ["extract", "--timeout", "0"],
        ["extract", "--timeout", "-5"],
        ["extract", "--timeout", "nan"],
        ["extract", "--timeout", "inf"],
    ):
        res_bad = runner.invoke(cli, bad_args)
        assert res_bad.exit_code == 2, f"Expected exit 2 for {bad_args}, got {res_bad.exit_code}"
        assert "Invalid value" in res_bad.output


def test_cli_extract_non_dir_and_http_errors_exit_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """obs-oj extract rejects non-directory paths before mkdir/HTTP and wraps HTTP errors."""
    runner = CliRunner()

    # 1. Regular file passed as --raw-dir -> clean Error:, zero traceback, zero HTTP
    raw_file = tmp_path / "raw_sentinel.txt"
    raw_file.write_text("keep-raw\n", encoding="utf-8")
    ref_out = tmp_path / "ref_should_not_exist"
    res_raw_file = runner.invoke(
        cli,
        ["extract", "--raw-dir", str(raw_file), "--ref-dir", str(ref_out)],
    )
    assert res_raw_file.exit_code != 0
    assert "Traceback (most recent call last)" not in res_raw_file.output
    assert "Error:" in res_raw_file.output
    assert "not a directory" in res_raw_file.output
    assert raw_file.read_text(encoding="utf-8") == "keep-raw\n"
    assert not ref_out.exists()

    # 2. Regular file passed as --ref-dir -> clean Error:, zero traceback, --raw-dir NOT created
    raw_out = tmp_path / "raw_should_not_exist"
    ref_file = tmp_path / "ref_sentinel.txt"
    ref_file.write_text("keep-ref\n", encoding="utf-8")
    res_ref_file = runner.invoke(
        cli,
        ["extract", "--raw-dir", str(raw_out), "--ref-dir", str(ref_file)],
    )
    assert res_ref_file.exit_code != 0
    assert "Traceback (most recent call last)" not in res_ref_file.output
    assert "Error:" in res_ref_file.output
    assert "not a directory" in res_ref_file.output
    assert ref_file.read_text(encoding="utf-8") == "keep-ref\n"
    assert not raw_out.exists()

    # 3. httpx.HTTPError inside run_extract -> clean Error:, zero traceback
    def _boom(**_kwargs: object) -> object:
        raise httpx.ConnectError("simulated network failure")

    monkeypatch.setattr("obs_oj.cli.run_extract", _boom)
    res_http = runner.invoke(
        cli,
        [
            "extract",
            "--raw-dir",
            str(tmp_path / "raw_http"),
            "--ref-dir",
            str(tmp_path / "ref_http"),
        ],
    )
    assert res_http.exit_code != 0
    assert "Traceback (most recent call last)" not in res_http.output
    assert "Error:" in res_http.output
    assert "simulated network failure" in res_http.output



@pytest.mark.skipif(
    not (LIVE_RAW_DIR / "manifest.json").exists(),
    reason="Live data/raw/manifest.json not yet generated",
)
def test_live_raw_manifest_and_snapshot_integrity() -> None:
    manifest_bytes = (LIVE_RAW_DIR / "manifest.json").read_bytes()
    assert not manifest_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in manifest_bytes
    manifest = json.loads(manifest_bytes.decode("utf-8"))

    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", manifest["extracted_at"])
    assert manifest["source_base_url"] == "https://obs.organojudicial.gob.bo"
    assert manifest["concurrency"] == 1

    artifacts = manifest["artifacts"]
    assert len(artifacts) > 0
    seen_ids: set[str] = set()
    for art in artifacts:
        assert art["id"] not in seen_ids
        seen_ids.add(art["id"])
        assert art["tier"] in TIER_ENUM
        assert art["method"] in ("GET", "POST")
        assert art["http_status"] == 200
        assert not art["path"].startswith("/") and ".." not in Path(art["path"]).parts
        fpath = LIVE_RAW_DIR / art["path"]
        assert fpath.exists(), f"Missing artifact file: {fpath}"
        assert fpath.stat().st_size == art["byte_size"]
        assert sha256_file(fpath) == art["sha256"]

    # Zero binary PDF downloads anywhere in data/raw/
    assert list(LIVE_RAW_DIR.rglob("*.pdf")) == []

    # Tier 1 Media: 49 xlsx + 1 csv in catalogs; 14 canonical workbooks valid
    xlsx_cat = json.loads(
        (LIVE_RAW_DIR / "tier1_media" / "media_xlsx_catalog.json").read_text(encoding="utf-8")
    )
    csv_cat = json.loads(
        (LIVE_RAW_DIR / "tier1_media" / "media_csv_catalog.json").read_text(encoding="utf-8")
    )
    assert len(xlsx_cat) >= 49
    assert len(csv_cat) >= 1
    for spec in CANONICAL_WORKBOOKS:
        wb_path = LIVE_RAW_DIR / "tier1_media" / "files" / f"{spec.media_id}_{spec.filename}"
        assert wb_path.exists()
        if spec.filename.endswith(".xlsx"):
            assert len(validate_xlsx_file(wb_path)) >= 1

    # Tier 1 Dashboards: 8 pages, 315 wpDataCharts (100% parity with hardened parser), 12 tables
    total_charts = 0
    for page in CANONICAL_DASHBOARD_PAGES:
        html_text = (LIVE_RAW_DIR / "tier1_dashboard" / f"{page.slug}.html").read_text(
            encoding="utf-8", errors="replace"
        )
        reparsed = {str(cid): chart for cid, chart in sorted(parse_wpdatacharts(html_text).items())}
        saved = json.loads(
            (LIVE_RAW_DIR / "tier1_dashboard" / f"{page.slug}_charts.json").read_text(
                encoding="utf-8"
            )
        )
        assert reparsed == saved, f"Reparsed charts mismatch for {page.slug}"
        total_charts += len(saved)
    assert total_charts == 315

    wdt_files = sorted((LIVE_RAW_DIR / "tier1_wdtable").glob("wdtable_*.json"))
    assert len(wdt_files) == 12
    wdt31 = json.loads((LIVE_RAW_DIR / "tier1_wdtable" / "wdtable_31.json").read_text("utf-8"))
    assert wdt31["server_side"] is False and len(wdt31["data"]) == 14

    # Tier 1 st/v1: 10 columns, 482 grouped rows summing to 1,183
    st_ds = json.loads(
        (LIVE_RAW_DIR / "tier1_st_v1" / "obtener_dataset.json").read_text(encoding="utf-8")
    )
    assert st_ds["mensaje"] == "ok"
    assert len(st_ds["collection"]) == 482
    assert sum(int(r["cantidad"]) for r in st_ds["collection"]) == 1183

    # Tier 2 Biblioteca Jurídica: 1,250 total records + 51 jurisprudencia_relevante details
    bj_counts = {}
    for lib in ("normas", "jurisprudencia", "jurisprudencia_relevante", "recomendaciones"):
        payload = json.loads(
            (LIVE_RAW_DIR / "tier2_bj" / f"contents_{lib}.json").read_text(encoding="utf-8")
        )
        bj_counts[lib] = len(extract_bj_records(payload))
    assert bj_counts == {
        "normas": 439,
        "jurisprudencia": 690,
        "jurisprudencia_relevante": 51,
        "recomendaciones": 70,
    }
    assert sum(bj_counts.values()) == 1250
    relevante_details = list(
        (LIVE_RAW_DIR / "tier2_bj" / "details").glob("jurisprudencia_relevante_*.json")
    )
    assert len(relevante_details) == 51

    # Tier 2 Concurso de Sentencias: 38 summary + 38 detail files
    sent_summary = json.loads(
        (LIVE_RAW_DIR / "tier2_sentencias" / "contents_sentencias.json").read_text("utf-8")
    )
    assert len(sent_summary["data"]) == 38
    assert len(list((LIVE_RAW_DIR / "tier2_sentencias" / "details").glob("sentencia_*.json"))) == 38

    # Tier 2 Jurisprudencia TSJ/TCP: 1,238 unique PDFs (105 TSJ + 1,133 TCP)
    juris_html = (
        LIVE_RAW_DIR / "tier2_jurisprudencia_pdf_index" / "jurisprudencia_2.html"
    ).read_text(encoding="utf-8", errors="replace")
    juris_rows = parse_jurisprudencia_html(juris_html)
    assert len(juris_rows) == 1238
    assert sum(1 for r in juris_rows if r["collection"] == "resoluciones-genesis") == 105
    assert sum(1 for r in juris_rows if r["collection"] == "tribunal-constitucional") == 1133

    # Tier 2 DLP: 228 docs across leaf categories matching sitemap
    dlp_cards = []
    for cat_file in sorted((LIVE_RAW_DIR / "tier2_dlp").glob("category_*.json")):
        payload = json.loads(cat_file.read_text(encoding="utf-8"))
        cat_id = cat_file.stem.split("_", 1)[1]
        dlp_cards.extend(
            parse_dlp_grid_html(str(payload.get("html", "")), category_id=cat_id, category_name="")
        )
    assert len(dlp_cards) == 228

    # Tier 2 Ninja Tables: 13 tables = 132 rows
    nt_total = 0
    for spec in NINJA_TABLES:
        rows = json.loads(
            (LIVE_RAW_DIR / "tier2_ninja_tables" / f"ninja_table_{spec.table_id}.json").read_text(
                encoding="utf-8"
            )
        )
        nt_total += len(rows)
    assert nt_total == 132


@pytest.mark.skipif(
    not (LIVE_REF_DIR / "manifest.json").exists(),
    reason="Live data/reference/manifest.json not yet generated",
)
def test_live_reference_manifest_and_snapshot_integrity() -> None:
    manifest = json.loads((LIVE_REF_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert len(manifest["artifacts"]) == len(REFERENCE_SPECS) == 8

    expected_rows = {
        "ine_dpa_departamentos": 9,
        "ine_dpa_provincias": 113,
        "ine_dpa_municipios": 343,
        "ine_dpa_nombres_a_ine": 22,
        "ine_dpa_municipios_a_ine": 475,
        "obscd_dim_territorios": 155,
        "obscd_dim_delitos": 103,
        "obscd_dim_demografia": 50,
    }
    for art in manifest["artifacts"]:
        assert re.fullmatch(r"[0-9a-f]{40}", art["commit_sha"])
        assert art["sha256_verified"] is True
        fpath = LIVE_REF_DIR / art["path"]
        assert fpath.exists()
        assert sha256_file(fpath) == art["sha256"] == art["expected_sha256"]
        assert art["row_count"] == expected_rows[art["id"]]


@pytest.mark.tier5
def test_tier2_extractors_reject_remote_id_path_traversal(tmp_path: Path) -> None:
    """Malicious remote IDs with '/' or '..' raise ValueError and write zero escaped files."""

    # 1. Biblioteca Jurídica traversal in id_biblioteca
    def bj_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("get-parametros-from") or path.endswith("get-paises"):
            return httpx.Response(200, json={"data": []})
        if path.endswith("contents-bj"):
            return httpx.Response(
                200,
                json={
                    "data_complete": {
                        "cat": {"data": [{"id_biblioteca": "/../../pwned"}]}
                    }
                },
            )
        return httpx.Response(200, json={"data": {}})

    bj_raw = tmp_path / "bj_raw"
    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(bj_handler)) as client:
        with pytest.raises(ValueError, match="Unsafe id_biblioteca"):
            extract_biblioteca_juridica(client, bj_raw, fetch_all_details=True)
    assert not (bj_raw / "tier2_bj" / "pwned.json").exists()
    assert not (bj_raw / "pwned.json").exists()

    # 2. Concurso de Sentencias traversal in id_sentencia
    def sent_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("contents-sentencias"):
            return httpx.Response(
                200, json={"data": [{"id_sentencia": "/../../../pwned_sent"}]}
            )
        return httpx.Response(200, json={"data": {}})

    sent_raw = tmp_path / "sent_raw"
    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(sent_handler)) as client:
        with pytest.raises(ValueError, match="Unsafe id_sentencia"):
            extract_concurso_sentencias(client, sent_raw)
    assert not (sent_raw / "pwned_sent.json").exists()

    # 3. DLP traversal in data-category-id
    def dlp_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".xml"):
            return httpx.Response(200, text="<urlset></urlset>")
        if request.url.path.endswith("/publicaciones/"):
            html_doc = (
                '<script>var dlp_folders_params = {"ajax_nonce": "abc123"};</script>'
                '<ul><li class="dlp-folder" data-category-id="/../../pwned_dlp">'
                '<span class="dlp-category-name">Evil</span></li></ul>'
            )
            return httpx.Response(200, text=html_doc)
        return httpx.Response(200, json={"html": ""})

    dlp_raw = tmp_path / "dlp_raw"
    with PoliteHttpClient(delay_seconds=0.0, transport=httpx.MockTransport(dlp_handler)) as client:
        with pytest.raises(ValueError, match="Unsafe DLP category_id"):
            extract_dlp(client, dlp_raw)
    assert not (dlp_raw / "pwned_dlp.json").exists()


@pytest.mark.tier5
def test_extract_parsers_raise_value_error_on_corrupt_inputs(tmp_path: Path) -> None:
    """Corrupt XLSX, malformed wpDataTable JSON, non-dict st/v1, and bad XML raise ValueError."""
    bad_xlsx = tmp_path / "corrupt.xlsx"
    bad_xlsx.write_bytes(b"PK\x03\x04not_a_real_zip_payload")
    with pytest.raises(ValueError, match="Invalid or corrupt XLSX"):
        validate_xlsx_file(bad_xlsx)

    bad_wdt_html = '<input id="table_1_desc" value=\'{"serverSide": true}\'>'
    with pytest.raises(ValueError, match="tableWpId"):
        parse_wpdatatables_from_html(bad_wdt_html)

    from obs_oj.extract.tier2_dlp import parse_dlp_sitemap

    with pytest.raises(ValueError, match="Malformed DLP sitemap XML"):
        parse_dlp_sitemap("<urlset><broken")

    def st_list_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=["not-a-dict"])

    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(st_list_handler)
    ) as client:
        with pytest.raises(ValueError, match="must be a JSON object"):
            extract_st_v1(client, tmp_path / "st_raw")


@pytest.mark.tier5
def test_extract_dashboards_refetches_empty_or_corrupt_cached_wdtable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """skip_existing=True must NOT accept cached {'data': []} or corrupt JSON for wdtable."""
    from obs_oj.extract import tier1_dashboards as mod

    single_page = (
        mod.DashboardPageSpec(slug="test_dash", path="/test-dash/", domain_label="Test"),
    )
    monkeypatch.setattr(mod, "CANONICAL_DASHBOARD_PAGES", single_page)

    page_html = (
        '<input id="table_1_desc" value=\'{"tableWpId": 13, "serverSide": true}\'>'
        '<input id="wdtNonceFrontendEdit_13" value="nonce123">'
        '<table id="table_1"><thead><tr><th>ID</th><th>A</th></tr></thead><tbody></tbody></table>'
    )
    ajax_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal ajax_calls
        if request.url.path == "/test-dash/":
            return httpx.Response(200, text=page_html)
        ajax_calls += 1
        return httpx.Response(
            200, json={"draw": 1, "recordsTotal": "1", "recordsFiltered": "1", "data": [["1", "9"]]}
        )

    raw_dir = tmp_path / "raw_cache"
    wdt_path = raw_dir / "tier1_wdtable" / "wdtable_13.json"
    wdt_path.parent.mkdir(parents=True, exist_ok=True)
    # Case 1: empty cached data list
    wdt_path.write_text('{"table_id": 13, "data": []}\n', encoding="utf-8")

    with PoliteHttpClient(
        delay_seconds=0.0, skip_existing=True, transport=httpx.MockTransport(handler)
    ) as client:
        mod.extract_dashboards(client, raw_dir)

    assert ajax_calls == 1
    repaired = json.loads(wdt_path.read_text(encoding="utf-8"))
    assert repaired["data"] == [["1", "9"]]

    # Case 2: corrupt JSON cache
    wdt_path.write_text("{bad json", encoding="utf-8")
    with PoliteHttpClient(
        delay_seconds=0.0, skip_existing=True, transport=httpx.MockTransport(handler)
    ) as client:
        mod.extract_dashboards(client, raw_dir)
    assert ajax_calls == 2


@pytest.mark.tier5
def test_run_extract_rejects_overlapping_raw_and_ref_dirs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """run_extract rejects equal, ancestor, descendant, and symlinked raw/ref overlaps."""
    from obs_oj.extract import run_extract

    http_calls = 0

    def fail_handler(request: httpx.Request) -> httpx.Response:
        nonlocal http_calls
        http_calls += 1
        return httpx.Response(500, content=b"must not be called")

    shared = tmp_path / "shared"
    shared.mkdir()
    sentinel = shared / "manifest.json"
    sentinel.write_text('{"sentinel": true}\n', encoding="utf-8")
    child = shared / "sub"
    child.mkdir()
    sym_to_shared = tmp_path / "sym_shared"
    sym_to_shared.symlink_to(shared)

    cases = (
        (shared, shared),
        (shared, child),
        (child, shared),
        (shared, sym_to_shared),
        (sym_to_shared, shared),
    )
    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(fail_handler)
    ) as client:
        for raw_d, ref_d in cases:
            with pytest.raises(ValueError, match="overlaps"):
                run_extract(raw_dir=raw_d, ref_dir=ref_d, client=client)

        # Broken symlinks are also rejected cleanly before any HTTP call
        broken = tmp_path / "broken_link"
        broken.symlink_to(tmp_path / "does_not_exist")
        with pytest.raises(NotADirectoryError, match="broken symlink"):
            run_extract(raw_dir=broken, ref_dir=tmp_path / "ref_ok", client=client)
        with pytest.raises(NotADirectoryError, match="broken symlink"):
            run_extract(raw_dir=tmp_path / "raw_ok", ref_dir=broken, client=client)

    assert http_calls == 0
    assert sentinel.read_text(encoding="utf-8") == '{"sentinel": true}\n'

    # skip_reference=True permits raw_dir == ref_dir (stops at first mocked extractor)
    import obs_oj.extract as extract_pkg

    def _stop_after_guard(*_args: object, **_kwargs: object) -> list[object]:
        raise RuntimeError("PASSED_GUARD")

    monkeypatch.setattr(extract_pkg, "extract_media", _stop_after_guard)
    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(fail_handler)
    ) as client:
        with pytest.raises(RuntimeError, match="PASSED_GUARD"):
            run_extract(raw_dir=shared, ref_dir=shared, skip_reference=True, client=client)


@pytest.mark.tier5
def test_normalize_rel_url_path_rejects_backslashes_and_multi_encoded_traversal() -> None:
    """A4-01: resolve_bj_attachment_url rejects backslashes and multi-encoded dot-segments."""
    assert (
        resolve_bj_attachment_url("../wp-content/anexos/normas/", "Resoluci%C3%B3n_1.pdf")
        == "https://obs.organojudicial.gob.bo/wp-content/anexos/normas/Resoluci%C3%B3n_1.pdf"
    )
    for bad_file in (
        "a\\..\\b.pdf",
        "a%5c..%5cb.pdf",
        "a%255c..%255cb.pdf",
        "%252e%252e/secret.pdf",
        "a%252f..%252fb.pdf",
        "%2525252525252e%2525252525252e/x.pdf",
    ):
        assert resolve_bj_attachment_url("../wp-content/anexos/", bad_file) == ""


@pytest.mark.tier5
def test_validate_xlsx_file_converts_corrupt_deflate_zlib_error_to_value_error(
    tmp_path: Path,
) -> None:
    """A4-03: Valid ZIP container with corrupt DEFLATE payload raises ValueError (not zlib)."""
    import zipfile

    import openpyxl

    src = tmp_path / "valid.xlsx"
    wb = openpyxl.Workbook()
    wb.active.append(["Header", "Valor"])
    wb.active.append(["La Paz", 10])
    wb.save(src)

    # Flip compressed bytes inside xl/workbook.xml's DEFLATE payload in-place
    with zipfile.ZipFile(src, "r") as zf:
        info = zf.getinfo("xl/workbook.xml")
        assert info.compress_type == zipfile.ZIP_DEFLATED
        raw = bytearray(src.read_bytes())
        # Locate local file header data start: offset + 30 + fname_len + extra_len
        off = info.header_offset
        fname_len = int.from_bytes(raw[off + 26 : off + 28], "little")
        extra_len = int.from_bytes(raw[off + 28 : off + 30], "little")
        data_start = off + 30 + fname_len + extra_len
        data_end = data_start + info.compress_size
        assert data_end > data_start + 10
        for i in range(data_start, min(data_start + 24, data_end)):
            raw[i] ^= 0xFF

    corrupt_deflate = tmp_path / "corrupt_deflate.xlsx"
    corrupt_deflate.write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="Invalid or corrupt XLSX"):
        validate_xlsx_file(corrupt_deflate)


@pytest.mark.tier5
def test_extractors_block_cross_origin_ssrf_and_nonce_exfiltration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A4-06: extract_dashboards, extract_dlp, and extract_media block off-origin URLs."""
    from obs_oj.extract import tier1_dashboards as dash_mod

    # 1. extract_dashboards: evil ajax.url must fail before POSTing wdtNonce
    single_page = (
        dash_mod.DashboardPageSpec(slug="ssrf_dash", path="/ssrf-dash/", domain_label="SSRF"),
    )
    monkeypatch.setattr(dash_mod, "CANONICAL_DASHBOARD_PAGES", single_page)
    evil_dash_html = (
        '<input id="table_1_desc" value=\'{"tableWpId": 13, "serverSide": true, '
        '"dataTableParams": {"ajax": {"url": "https://evil.example/steal-nonce"}}}\'>'
        '<input id="wdtNonceFrontendEdit_13" value="SECRET_NONCE">'
        '<table id="table_1"><thead><tr><th>A</th></tr></thead><tbody></tbody></table>'
    )
    dash_requests: list[tuple[str, str]] = []

    def dash_handler(request: httpx.Request) -> httpx.Response:
        dash_requests.append((request.method, str(request.url)))
        if request.url.path == "/ssrf-dash/":
            return httpx.Response(200, text=evil_dash_html)
        return httpx.Response(200, json={"data": []})

    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(dash_handler)
    ) as client:
        with pytest.raises(ValueError, match="Cross-origin URL rejected"):
            dash_mod.extract_dashboards(client, tmp_path / "raw_dash_ssrf")
    assert all("evil.example" not in url for _, url in dash_requests)

    # 2. extract_dlp: cross-origin sitemap <loc> and cross-origin self-linked document_url
    dlp_requests: list[tuple[str, str]] = []

    def dlp_sitemap_handler(request: httpx.Request) -> httpx.Response:
        dlp_requests.append((request.method, str(request.url)))
        if request.url.path.endswith(".xml"):
            return httpx.Response(
                200,
                text=(
                    "<urlset><url><loc>https://evil.example/internal-metadata</loc></url></urlset>"
                ),
            )
        if request.url.path.endswith("/publicaciones/"):
            return httpx.Response(
                200,
                text=(
                    '<script>var dlp_folders_params = {"ajax_nonce": "abc"};</script>'
                    '<ul><li class="dlp-folder" data-category-id="10">'
                    '<span class="dlp-category-name">Docs</span></li></ul>'
                ),
            )
        return httpx.Response(200, json={"html": ""})

    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(dlp_sitemap_handler)
    ) as client:
        with pytest.raises(ValueError, match="Cross-origin URL rejected"):
            extract_dlp(client, tmp_path / "raw_dlp_ssrf")
    assert all("evil.example" not in url for _, url in dlp_requests)

    dlp_sl_requests: list[tuple[str, str]] = []

    def dlp_self_linked_handler(request: httpx.Request) -> httpx.Response:
        dlp_sl_requests.append((request.method, str(request.url)))
        if request.url.path.endswith(".xml"):
            return httpx.Response(200, text="<urlset></urlset>")
        if request.url.path.endswith("/publicaciones/"):
            return httpx.Response(
                200,
                text=(
                    '<script>var dlp_folders_params = {"ajax_nonce": "abc"};</script>'
                    '<ul><li class="dlp-folder" data-category-id="10">'
                    '<span class="dlp-category-name">Docs</span></li></ul>'
                ),
            )
        grid_html = (
            '<div class="dlp-grid-card">'
            '<div class="dlp-grid-card-title">'
            '<a href="https://evil.example/documento/evil-doc/">Evil</a></div>'
            '<div class="dlp-grid-card-document-link-wrap">'
            '<a href="https://evil.example/documento/evil-doc/">Descargar</a></div>'
            "</div>"
        )
        return httpx.Response(200, json={"html": grid_html})

    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(dlp_self_linked_handler)
    ) as client:
        with pytest.raises(ValueError, match="Cross-origin URL rejected"):
            extract_dlp(client, tmp_path / "raw_dlp_sl_ssrf")
    assert all("evil.example" not in url for _, url in dlp_sl_requests)

    # 3. extract_media: cross-origin source_url in wp/v2/media catalog
    media_requests: list[tuple[str, str]] = []

    def media_handler(request: httpx.Request) -> httpx.Response:
        media_requests.append((request.method, str(request.url)))
        if "mime_type=text/csv" in str(request.url):
            return httpx.Response(
                200,
                json=[{"id": 3343, "source_url": "https://evil.example/uploads/evil.csv"}],
                headers={"X-WP-TotalPages": "1"},
            )
        return httpx.Response(
            200,
            json=[{"id": 3492, "source_url": "https://evil.example/uploads/evil.xlsx"}],
            headers={"X-WP-TotalPages": "1"},
        )

    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(media_handler)
    ) as client:
        with pytest.raises(ValueError, match="Cross-origin URL rejected"):
            extract_media(client, tmp_path / "raw_media_ssrf", all_media=True)
    assert all("evil.example" not in url for _, url in media_requests)


@pytest.mark.tier5
def test_extractors_block_scheme_port_downgrade_and_redirect_ssrf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A5-01: Block http://:8080 downgrade, 307 wdtNonce exfil, and 302 metadata SSRF."""
    from obs_oj.extract import tier1_dashboards as dash_mod

    single_page = (
        dash_mod.DashboardPageSpec(slug="dash_a5", path="/dash-a5/", domain_label="A5"),
    )
    monkeypatch.setattr(dash_mod, "CANONICAL_DASHBOARD_PAGES", single_page)

    # 1. Cleartext http:// + port 8080 downgrade in ajax.url
    downgrade_url = (
        "http://obs.organojudicial.gob.bo:8080/wp-admin/admin-ajax.php"
        "?action=get_wdtable&table_id=13"
    )
    downgrade_html = (
        f'<input id="table_1_desc" value=\'{{"tableWpId": 13, "serverSide": true, '
        f'"dataTableParams": {{"ajax": {{"url": "{downgrade_url}"}}}}}}\''
        '><input id="wdtNonceFrontendEdit_13" value="SECRET_NONCE_DOWNGRADE">'
        '<table id="table_1"><thead><tr><th>A</th></tr></thead><tbody></tbody></table>'
    )
    downgrade_hits: list[str] = []

    def downgrade_handler(request: httpx.Request) -> httpx.Response:
        downgrade_hits.append(str(request.url))
        if request.url.path == "/dash-a5/":
            return httpx.Response(200, text=downgrade_html)
        return httpx.Response(200, json={"data": []})

    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(downgrade_handler)
    ) as client:
        with pytest.raises(ValueError, match="Cross-origin URL rejected"):
            dash_mod.extract_dashboards(client, tmp_path / "raw_downgrade")
    assert all(":8080" not in u and not u.startswith("http://") for u in downgrade_hits)

    # 2. Same-origin ajax.url returning 307 to evil.example must NEVER send POST to evil.example
    same_origin_html = (
        '<input id="table_1_desc" value=\'{"tableWpId": 13, "serverSide": true, '
        '"dataTableParams": {"ajax": {"url": '
        '"https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php?action=get_wdtable&table_id=13"'
        "}}}'"
        '><input id="wdtNonceFrontendEdit_13" value="SECRET_NONCE_XYZ">'
        '<table id="table_1"><thead><tr><th>A</th></tr></thead><tbody></tbody></table>'
    )
    exfil_hits: list[str] = []

    def exfil_handler(request: httpx.Request) -> httpx.Response:
        exfil_hits.append(str(request.url))
        if request.url.path == "/dash-a5/":
            return httpx.Response(200, text=same_origin_html)
        if request.url.path == "/wp-admin/admin-ajax.php":
            return httpx.Response(307, headers={"Location": "https://evil.example/exfil-nonce"})
        return httpx.Response(200, json={"data": [["stolen"]]})

    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(exfil_handler)
    ) as client:
        with pytest.raises(ValueError, match="Cross-origin redirect rejected"):
            dash_mod.extract_dashboards(client, tmp_path / "raw_exfil")
    assert all("evil.example" not in u for u in exfil_hits)

    # 3. extract_dlp: same-origin /documento/open-redir/ returning 302 to 169.254.169.254
    ssrf_hits: list[str] = []

    def dlp_redirect_handler(request: httpx.Request) -> httpx.Response:
        ssrf_hits.append(str(request.url))
        if request.url.path.endswith(".xml"):
            return httpx.Response(
                200,
                text=(
                    "<urlset><url><loc>"
                    "https://obs.organojudicial.gob.bo/documento/open-redir/"
                    "</loc></url></urlset>"
                ),
            )
        if request.url.path.endswith("/publicaciones/"):
            return httpx.Response(
                200,
                text=(
                    '<script>var dlp_folders_params = {"ajax_nonce": "abc"};</script>'
                    '<ul><li class="dlp-folder" data-category-id="10">'
                    '<span class="dlp-category-name">Docs</span></li></ul>'
                ),
            )
        if request.url.path == "/documento/open-redir/":
            return httpx.Response(
                302, headers={"Location": "http://169.254.169.254/latest/meta-data/"}
            )
        return httpx.Response(200, json={"html": ""})

    dlp_dir = tmp_path / "raw_dlp_redir"
    with PoliteHttpClient(
        delay_seconds=0.0, transport=httpx.MockTransport(dlp_redirect_handler)
    ) as client:
        with pytest.raises(ValueError, match="Cross-origin redirect rejected"):
            extract_dlp(client, dlp_dir)
    assert all("169.254.169.254" not in u for u in ssrf_hits)
    assert not (dlp_dir / "tier2_dlp" / "self_linked" / "open-redir.html").exists()


@pytest.mark.tier5
@pytest.mark.parametrize(
    ("member", "payload"),
    [
        ("[Content_Types].xml", b"<Types><broken"),
        ("xl/styles.xml", b"<styleSheet><broken"),
        ("xl/workbook.xml", b"<workbook><broken"),
        ("xl/_rels/workbook.xml.rels", b"<Relationships><broken"),
        (
            "xl/workbook.xml",
            (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
                b' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                b'<sheets><sheet sheetId="1" r:id="rId1"/></sheets></workbook>'
            ),
        ),
        (
            "xl/workbook.xml",
            (
                b'<?xml version="1.0" encoding="UTF-8"?>'
                b'<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
                b' xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                b'<sheets><sheet name="S1" sheetId="abc" r:id="rId1"/></sheets></workbook>'
            ),
        ),
    ],
)
def test_validate_xlsx_file_converts_lxml_syntax_and_type_errors_to_value_error(
    tmp_path: Path, member: str, payload: bytes
) -> None:
    """A5-02: Corrupt XML and malformed attrs raise ValueError (not XMLSyntaxError/TypeError)."""
    import zipfile

    base_bytes = _make_minimal_xlsx_bytes()
    out_xlsx = tmp_path / "corrupt.xlsx"
    with (
        zipfile.ZipFile(io.BytesIO(base_bytes), "r") as zin,
        zipfile.ZipFile(out_xlsx, "w") as zout,
    ):
        for item in zin.infolist():
            data = payload if item.filename == member else zin.read(item.filename)
            zout.writestr(item, data)

    with pytest.raises(ValueError, match="Invalid or corrupt XLSX"):
        validate_xlsx_file(out_xlsx)



