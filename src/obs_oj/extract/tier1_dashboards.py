"""Tier 1 Dashboards extractor (F03): 8 canonical pages, 315 wpDataCharts, 12 wpDataTables."""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

from obs_oj.http import (
    FetchResult,
    PoliteHttpClient,
    atomic_write_json,
    register_local_artifact,
)


@dataclass(frozen=True)
class DashboardPageSpec:
    """Canonical active indicator dashboard page."""

    slug: str
    path: str
    domain_label: str


CANONICAL_DASHBOARD_PAGES: tuple[DashboardPageSpec, ...] = (
    DashboardPageSpec("feminicidios", "/denuncias-de-feminicidio/", "Feminicidios y Huérfanos"),
    DashboardPageSpec(
        "ley348",
        "/https-obs-organojudicial-gob-bo-indicadores-acoso-politico/",
        "Delitos Ley N° 348",
    ),
    DashboardPageSpec("infanticidios", "/indicadores-infanticidio/", "Infanticidios"),
    DashboardPageSpec("acoso_politico", "/indicadores-acoso-politico/", "Acoso Político"),
    DashboardPageSpec("trata_y_trafico", "/trata-y-trafico/", "Trata y Tráfico Ley N° 263"),
    DashboardPageSpec(
        "auditorias_juridicas",
        "/indicadores-auditorias-juridicas/",
        "Auditorías Jurídicas 2021",
    ),
    DashboardPageSpec(
        "capacitaciones_eje",
        "/indicadores-capacitaciones-de-la-eje/",
        "Capacitaciones EJE 2016–2021",
    ),
    DashboardPageSpec("personal_tcp", "/indicadores-personal-tcp-2025/", "Personal TCP 2022"),
)

# Explicitly excluded spam, broken/miswired, stub, and hub pages (NEVER fetch or ingest)
EXCLUDED_URLS: frozenset[str] = frozenset(
    {
        "/wp-json/wp/v2/posts",
        "/wp-sitemap-posts-post-1.xml",
        "/wp-json/wp/v2/pages?per_page=100",
        "/indicadores-personal-tcp/",
        "/indicador-violencia-sexual/",
        "/https-obs-organojudicial-gob-bo-indicadores-personal-tcp/",
        "/capacitacion-al-personal-del-organo-judicial-en-perspectiva-de-genero/",
        "/prueba-n/",
        "/test22/",
        "/indicadores/",
        "/cruce-de-variables/",
    }
)


@dataclass(frozen=True)
class WpDataTableSpec:
    """Parsed metadata, headers, nonce, and inline rows for a wpDataTable in page HTML."""

    table_id: int
    html_table_id: str
    server_side: bool
    ajax_url: str | None
    nonce: str | None
    headers: list[str]
    inline_rows: list[list[str]]


def _extract_balanced_braces(text: str, start_idx: int) -> tuple[str, int]:
    brace_start = text.find("{", start_idx)
    if brace_start == -1:
        raise ValueError(f"Opening '{{' not found after index {start_idx}")
    n = len(text)
    depth = 0
    in_str = False
    esc = False
    quote_char = ""
    i = brace_start
    while i < n:
        ch = text[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote_char:
                in_str = False
            i += 1
        else:
            if ch == "/" and i + 1 < n and text[i + 1] in ("/", "*"):
                i = _skip_ws_and_comments(text, i, n)
                continue
            if ch in ('"', "'"):
                in_str = True
                quote_char = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[brace_start : i + 1], i + 1
            i += 1
    raise ValueError(f"Unbalanced braces starting at index {brace_start}")


_JS_SIMPLE_ESCAPES: dict[str, str] = {
    '"': '"',
    "'": "'",
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "v": "\v",
    "0": "\0",
}


def _skip_ws_and_comments(text: str, idx: int, limit: int | None = None) -> int:
    end = len(text) if limit is None else limit
    while idx < end:
        ch = text[idx]
        if ch.isspace():
            idx += 1
        elif ch == "/" and idx + 1 < end and text[idx + 1] == "/":
            nl = text.find("\n", idx + 2, end)
            idx = end if nl == -1 else nl + 1
        elif ch == "/" and idx + 1 < end and text[idx + 1] == "*":
            close = text.find("*/", idx + 2, end)
            if close == -1:
                raise ValueError(f"Unterminated block comment starting at index {idx}")
            idx = close + 2
        else:
            break
    return idx


def _decode_js_string(text: str, start_idx: int) -> tuple[str, int]:
    """Decode a single- or double-quoted JS string literal starting at start_idx."""
    quote = text[start_idx]
    if quote not in ('"', "'"):
        raise ValueError(f"Expected JS string literal at index {start_idx}")
    n = len(text)
    i = start_idx + 1
    chars: list[str] = []
    while i < n:
        ch = text[i]
        if ch == quote:
            return "".join(chars), i + 1
        if ch == "\\":
            i += 1
            if i >= n:
                raise ValueError(f"Unterminated escape in JS string at index {start_idx}")
            esc = text[i]
            if esc in _JS_SIMPLE_ESCAPES:
                chars.append(_JS_SIMPLE_ESCAPES[esc])
                i += 1
            elif esc == "\n":
                i += 1
            elif esc == "\r":
                i += 2 if (i + 1 < n and text[i + 1] == "\n") else 1
            elif esc == "u":
                if i + 4 >= n:
                    raise ValueError(f"Invalid \\u escape in JS string at index {i}")
                code = int(text[i + 1 : i + 5], 16)
                i += 5
                if 0xD800 <= code <= 0xDBFF and i + 5 < n and text[i : i + 2] == "\\u":
                    low = int(text[i + 2 : i + 6], 16)
                    if 0xDC00 <= low <= 0xDFFF:
                        code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                        i += 6
                chars.append(chr(code))
            elif esc == "x":
                if i + 2 >= n:
                    raise ValueError(f"Invalid \\x escape in JS string at index {i}")
                chars.append(chr(int(text[i + 1 : i + 3], 16)))
                i += 3
            else:
                chars.append(esc)
                i += 1
        else:
            chars.append(ch)
            i += 1
    raise ValueError(f"Unterminated JS string literal starting at index {start_idx}")


def _iter_top_level_js_properties(outer_block: str) -> list[tuple[str, int, int]]:
    """Scan top-level (depth == 1) key:value properties of a balanced JS object literal."""
    if len(outer_block) < 2 or outer_block[0] != "{" or outer_block[-1] != "}":
        raise ValueError("Expected balanced JS object literal delimited by '{' and '}'")

    limit = len(outer_block) - 1
    i = 1
    props: list[tuple[str, int, int]] = []

    while i < limit:
        i = _skip_ws_and_comments(outer_block, i, limit)
        if i >= limit:
            break
        if outer_block[i] == ",":
            i += 1
            continue

        # Parse property key (single/double quoted string or unquoted identifier/number)
        if outer_block[i] in ('"', "'"):
            key, i = _decode_js_string(outer_block, i)
        else:
            key_start = i
            while i < limit and (outer_block[i].isalnum() or outer_block[i] in ("_", "$")):
                i += 1
            if i == key_start:
                raise ValueError(f"Unexpected token while parsing JS property key at index {i}")
            key = outer_block[key_start:i]

        i = _skip_ws_and_comments(outer_block, i, limit)
        if i >= limit or outer_block[i] != ":":
            raise ValueError(f"Expected ':' after JS property key {key!r} at index {i}")
        i += 1

        val_start = _skip_ws_and_comments(outer_block, i, limit)
        j = val_start
        brace_d = 0
        bracket_d = 0
        paren_d = 0
        while j < limit:
            ch = outer_block[j]
            if brace_d == 0 and bracket_d == 0 and paren_d == 0 and ch == ",":
                break
            if ch in ('"', "'"):
                _, j = _decode_js_string(outer_block, j)
                continue
            if ch == "/" and j + 1 < limit and outer_block[j + 1] in ("/", "*"):
                j = _skip_ws_and_comments(outer_block, j, limit)
                continue
            if ch == "{":
                brace_d += 1
            elif ch == "}":
                brace_d -= 1
            elif ch == "[":
                bracket_d += 1
            elif ch == "]":
                bracket_d -= 1
            elif ch == "(":
                paren_d += 1
            elif ch == ")":
                paren_d -= 1
            j += 1

        props.append((key, val_start, j))
        i = j + 1 if (j < limit and outer_block[j] == ",") else j

    return props


def parse_wpdatacharts(html_text: str) -> dict[int, dict[str, Any]]:
    """Extract all wpDataCharts[<id>] blocks with outer metadata + strict render_data JSON."""
    string_meta_keys = frozenset({"engine", "type", "title", "container"})
    int_meta_keys = frozenset({"follow_filtering", "wpdatatable_id", "group_chart"})

    charts: dict[int, dict[str, Any]] = {}
    for match in re.finditer(r"wpDataCharts\[(\d+)\]\s*=\s*\{", html_text):
        chart_id = int(match.group(1))
        outer_block, _ = _extract_balanced_braces(html_text, match.start())

        render_data: Any = None
        has_render_data = False
        meta: dict[str, Any] = {}

        for key, val_start, val_end in _iter_top_level_js_properties(outer_block):
            if key == "render_data":
                has_render_data = True
                if val_start >= val_end or outer_block[val_start] != "{":
                    val_preview = outer_block[val_start:val_end].strip()
                    raise ValueError(
                        f"Expected JSON object for render_data in wpDataCharts[{chart_id}], "
                        f"got {val_preview!r}"
                    )
                rd_str, rd_end = _extract_balanced_braces(outer_block, val_start)
                if _skip_ws_and_comments(outer_block, rd_end, val_end) < val_end:
                    raise ValueError(
                        f"Unexpected trailing tokens after render_data object in "
                        f"wpDataCharts[{chart_id}]"
                    )
                render_data = json.loads(rd_str)
            elif key in string_meta_keys:
                if val_start < val_end and outer_block[val_start] in ('"', "'"):
                    decoded, str_end = _decode_js_string(outer_block, val_start)
                    if _skip_ws_and_comments(outer_block, str_end, val_end) >= val_end:
                        meta[key] = decoded
            elif key in int_meta_keys:
                int_match = re.match(r"\d+", outer_block[val_start:val_end])
                if (
                    int_match is not None
                    and _skip_ws_and_comments(outer_block, val_start + int_match.end(), val_end)
                    >= val_end
                ):
                    meta[key] = int(int_match.group(0))

        if not has_render_data:
            raise ValueError(f"Missing render_data in wpDataCharts[{chart_id}]")

        charts[chart_id] = {
            "chart_id": chart_id,
            **meta,
            "render_data": render_data,
        }
    return charts


def parse_wpdatatables_from_html(html_text: str) -> list[WpDataTableSpec]:
    """Parse all wpDataTable descriptors, headers, nonces, and inline tbody rows from page HTML."""
    soup = BeautifulSoup(html_text, "lxml")
    tables: list[WpDataTableSpec] = []

    desc_inputs = soup.find_all("input", id=re.compile(r"^table_\d+_desc$"))
    for inp in desc_inputs:
        input_id = str(inp.get("id", ""))
        html_table_id = input_id.removesuffix("_desc")
        raw_val = inp.get("value")
        if not isinstance(raw_val, str) or not raw_val.strip():
            continue

        try:
            desc = json.loads(html.unescape(raw_val))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Malformed wpDataTable descriptor JSON for {html_table_id}: {exc}"
            ) from exc
        if not isinstance(desc, dict) or "tableWpId" not in desc:
            raise ValueError(
                f"Malformed wpDataTable descriptor (missing tableWpId): {html_table_id}"
            )
        try:
            wp_id = int(desc["tableWpId"])
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid tableWpId {desc.get('tableWpId')!r} in {html_table_id}"
            ) from exc
        server_side = bool(desc.get("serverSide", False))

        ajax_url: str | None = None
        dt_params = desc.get("dataTableParams")
        if isinstance(dt_params, dict):
            ajax_cfg = dt_params.get("ajax")
            if isinstance(ajax_cfg, dict) and ajax_cfg.get("url"):
                ajax_url = str(ajax_cfg["url"])
            elif isinstance(ajax_cfg, str) and ajax_cfg:
                ajax_url = ajax_cfg

        nonce_input = soup.find("input", id=f"wdtNonceFrontendEdit_{wp_id}")
        nonce: str | None = None
        if nonce_input is not None and isinstance(nonce_input.get("value"), str):
            nonce = str(nonce_input["value"]).strip() or None

        table_el = soup.find("table", id=html_table_id)
        if table_el is None:
            table_el = soup.find("table", attrs={"data-wpdatatable_id": str(wp_id)})

        headers: list[str] = []
        inline_rows: list[list[str]] = []
        if table_el is not None:
            thead = table_el.find("thead")
            if thead is not None:
                headers = [th.get_text(" ", strip=True) for th in thead.find_all("th")]
            tbody = table_el.find("tbody")
            if tbody is not None:
                for tr in tbody.find_all("tr"):
                    cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
                    if cells:
                        inline_rows.append(cells)

        tables.append(
            WpDataTableSpec(
                table_id=wp_id,
                html_table_id=html_table_id,
                server_side=server_side,
                ajax_url=ajax_url,
                nonce=nonce,
                headers=headers,
                inline_rows=inline_rows,
            )
        )

    return tables


def _fetch_ajax_wdtable_payload(
    client: PoliteHttpClient,
    *,
    table: WpDataTableSpec,
) -> tuple[dict[str, Any], str, int]:
    ajax_url = client.ensure_same_origin(
        table.ajax_url
        or f"/wp-admin/admin-ajax.php?action=get_wdtable&table_id={table.table_id}"
    )
    if not table.nonce:
        raise ValueError(f"Missing wdtNonceFrontendEdit_{table.table_id} for AJAX wpDataTable")

    resp = client.request(
        "POST",
        ajax_url,
        data={
            "draw": "1",
            "start": "0",
            "length": "-1",
            "wdtNonce": table.nonce,
        },
    )
    if not resp.content or not resp.content.strip():
        raise ValueError(
            f"Empty AJAX response body for wpDataTable {table.table_id} (stale or invalid nonce)"
        )
    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError(f"Unexpected AJAX JSON structure for wpDataTable {table.table_id}")
    return payload, ajax_url, resp.status_code


def extract_dashboards(
    client: PoliteHttpClient,
    raw_dir: Path,
) -> list[FetchResult]:
    """Fetch 8 canonical dashboard HTMLs, parse wpDataCharts, and extract all 12 wpDataTables."""
    dash_dir = raw_dir / "tier1_dashboard"
    wdt_dir = raw_dir / "tier1_wdtable"
    results_by_id: dict[str, FetchResult] = {}

    for page in CANONICAL_DASHBOARD_PAGES:
        if page.path in EXCLUDED_URLS:
            raise ValueError(f"Canonical dashboard path {page.path!r} is in EXCLUDED_URLS")

        page_url = client.resolve_url(page.path)
        html_path = dash_dir / f"{page.slug}.html"
        charts_path = dash_dir / f"{page.slug}_charts.json"

        html_res = client.fetch_to_file(
            artifact_id=f"tier1_dashboard_{page.slug}_html",
            tier="tier1_dashboard",
            url=page_url,
            dest_path=html_path,
            raw_root=raw_dir,
            method="GET",
        )
        results_by_id[html_res.artifact_id] = html_res

        html_text = html_path.read_text(encoding="utf-8", errors="replace")
        charts = parse_wpdatacharts(html_text)
        charts_payload = {str(cid): charts[cid] for cid in sorted(charts)}
        atomic_write_json(charts_path, charts_payload)
        charts_res = register_local_artifact(
            artifact_id=f"tier1_dashboard_{page.slug}_charts",
            tier="tier1_dashboard",
            url=page_url,
            method="GET",
            dest_path=charts_path,
            raw_root=raw_dir,
            http_status=html_res.http_status,
            from_cache=html_res.from_cache,
        )
        results_by_id[charts_res.artifact_id] = charts_res

        tables = parse_wpdatatables_from_html(html_text)
        refreshed_html = False
        refreshed_tables: dict[int, WpDataTableSpec] | None = None

        for table in tables:
            if refreshed_tables is not None:
                if table.table_id not in refreshed_tables:
                    raise ValueError(
                        f"wpDataTable {table.table_id} disappeared after refreshing {page.path}"
                    )
                active_table = refreshed_tables[table.table_id]
            else:
                active_table = table

            wdt_path = wdt_dir / f"wdtable_{active_table.table_id}.json"
            wdt_art_id = f"tier1_wdtable_{active_table.table_id}"

            if not active_table.server_side:
                # Client-side table (e.g., table_31 on personal_tcp): NEVER call admin-ajax.php!
                inline_envelope = {
                    "table_id": active_table.table_id,
                    "page_slug": page.slug,
                    "server_side": False,
                    "headers": active_table.headers,
                    "recordsTotal": str(len(active_table.inline_rows)),
                    "recordsFiltered": str(len(active_table.inline_rows)),
                    "data": active_table.inline_rows,
                }
                atomic_write_json(wdt_path, inline_envelope)
                wdt_res = register_local_artifact(
                    artifact_id=wdt_art_id,
                    tier="tier1_wdtable",
                    url=page_url,
                    method="GET",
                    dest_path=wdt_path,
                    raw_root=raw_dir,
                    http_status=html_res.http_status,
                    from_cache=html_res.from_cache,
                )
                results_by_id[wdt_art_id] = wdt_res
                continue

            # Server-side AJAX table
            ajax_url = client.ensure_same_origin(
                active_table.ajax_url
                or f"/wp-admin/admin-ajax.php?action=get_wdtable&table_id={active_table.table_id}"
            )
            if client.skip_existing and wdt_path.exists() and wdt_path.stat().st_size > 0:
                try:
                    cached_obj = json.loads(wdt_path.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    cached_obj = None
                if (
                    isinstance(cached_obj, dict)
                    and isinstance(cached_obj.get("data"), list)
                    and len(cached_obj["data"]) > 0
                ):
                    wdt_res = register_local_artifact(
                        artifact_id=wdt_art_id,
                        tier="tier1_wdtable",
                        url=ajax_url,
                        method="POST",
                        dest_path=wdt_path,
                        raw_root=raw_dir,
                        http_status=200,
                        from_cache=True,
                    )
                    results_by_id[wdt_art_id] = wdt_res
                    continue

            try:
                ajax_payload, used_url, status_code = _fetch_ajax_wdtable_payload(
                    client, table=active_table
                )
            except ValueError:
                if not html_res.from_cache or refreshed_html:
                    raise
                # Cached HTML had a stale WordPress nonce: refresh HTML once and retry AJAX.
                html_res = client.fetch_to_file(
                    artifact_id=f"tier1_dashboard_{page.slug}_html",
                    tier="tier1_dashboard",
                    url=page_url,
                    dest_path=html_path,
                    raw_root=raw_dir,
                    method="GET",
                    force_refresh=True,
                )
                results_by_id[html_res.artifact_id] = html_res
                refreshed_html = True

                html_text = html_path.read_text(encoding="utf-8", errors="replace")
                charts = parse_wpdatacharts(html_text)
                atomic_write_json(charts_path, {str(cid): charts[cid] for cid in sorted(charts)})
                charts_res = register_local_artifact(
                    artifact_id=f"tier1_dashboard_{page.slug}_charts",
                    tier="tier1_dashboard",
                    url=page_url,
                    method="GET",
                    dest_path=charts_path,
                    raw_root=raw_dir,
                    http_status=html_res.http_status,
                    from_cache=False,
                )
                results_by_id[charts_res.artifact_id] = charts_res

                refreshed_tables = {t.table_id: t for t in parse_wpdatatables_from_html(html_text)}
                if table.table_id not in refreshed_tables:
                    raise ValueError(
                        f"wpDataTable {table.table_id} disappeared after refreshing {page.path}"
                    ) from None
                active_table = refreshed_tables[table.table_id]
                ajax_payload, used_url, status_code = _fetch_ajax_wdtable_payload(
                    client, table=active_table
                )

            if not ajax_payload["data"]:
                raise ValueError(f"AJAX wpDataTable {active_table.table_id} returned zero rows")

            envelope = {
                "table_id": active_table.table_id,
                "page_slug": page.slug,
                "server_side": True,
                "headers": active_table.headers,
                "draw": ajax_payload.get("draw"),
                "recordsTotal": ajax_payload.get("recordsTotal"),
                "recordsFiltered": ajax_payload.get("recordsFiltered"),
                "data": ajax_payload["data"],
            }
            atomic_write_json(wdt_path, envelope)
            wdt_res = register_local_artifact(
                artifact_id=wdt_art_id,
                tier="tier1_wdtable",
                url=used_url,
                method="POST",
                dest_path=wdt_path,
                raw_root=raw_dir,
                http_status=status_code,
                from_cache=False,
            )
            results_by_id[wdt_art_id] = wdt_res

    return list(results_by_id.values())
