"""Tier 2 Document Library Pro (DLP) extractor (F05): sitemap + folder AJAX + parity fallback."""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from obs_oj.http import (
    FetchResult,
    PoliteHttpClient,
    atomic_write_bytes,
    register_local_artifact,
    validate_safe_remote_id,
)

DLP_PARAMS_START_RE = re.compile(r"var\s+dlp_folders_params\s*=\s*\{")
DOWNLOAD_COUNT_RE = re.compile(r"(\d+)\s*$")


def _extract_balanced_braces(text: str, brace_start: int) -> str:
    if brace_start < 0 or brace_start >= len(text) or text[brace_start] != "{":
        raise ValueError(f"Expected '{{' at index {brace_start}")
    n = len(text)
    depth = 0
    in_str = False
    esc = False
    quote_char = ""
    chunks: list[str] = []
    seg_start = brace_start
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
            if ch == "/" and i + 1 < n and text[i + 1] == "/":
                if i > seg_start:
                    chunks.append(text[seg_start:i])
                nl = text.find("\n", i + 2, n)
                if nl == -1:
                    i = n
                    seg_start = n
                else:
                    chunks.append("\n")
                    i = nl + 1
                    seg_start = i
                continue
            if ch == "/" and i + 1 < n and text[i + 1] == "*":
                close = text.find("*/", i + 2, n)
                if close == -1:
                    raise ValueError(f"Unterminated block comment starting at index {i}")
                if i > seg_start:
                    chunks.append(text[seg_start:i])
                chunks.append(" ")
                i = close + 2
                seg_start = i
                continue
            if ch in ('"', "'"):
                in_str = True
                quote_char = ch
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    chunks.append(text[seg_start : i + 1])
                    return "".join(chunks)
            i += 1
    raise ValueError(f"Unbalanced braces starting at index {brace_start}")


@dataclass(frozen=True)
class DlpFolder:
    """Folder entry parsed from /publicaciones/ li.dlp-folder[data-category-id]."""

    category_id: str
    name: str
    has_children: bool


def _normalize_url(url: str) -> str:
    return url.strip().rstrip("/")


def _slug_from_url(url: str) -> str:
    parts = [p for p in urlparse(url).path.split("/") if p]
    return parts[-1] if parts else "unknown"


def parse_dlp_sitemap(xml_text: str) -> list[str]:
    """Parse canonical document URLs from wp-sitemap-posts-dlp_document-1.xml."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"Malformed DLP sitemap XML: {exc}") from exc
    urls: list[str] = []
    for elem in root.iter():
        if elem.tag.endswith("loc") and elem.text and elem.text.strip():
            urls.append(elem.text.strip())
    return urls


def parse_dlp_folders_config(html_text: str) -> tuple[str, list[DlpFolder]]:
    """Extract dlp_folders_params.ajax_nonce and li.dlp-folder categories from /publicaciones/."""
    match = DLP_PARAMS_START_RE.search(html_text)
    if not match:
        raise ValueError("Could not find dlp_folders_params in /publicaciones/ HTML")
    params_json = _extract_balanced_braces(html_text, match.end() - 1)
    try:
        params = json.loads(params_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed dlp_folders_params JSON: {exc}") from exc
    if not isinstance(params, dict):
        raise ValueError("dlp_folders_params must be a JSON object")
    raw_nonce = params.get("ajax_nonce")
    nonce = raw_nonce.strip() if isinstance(raw_nonce, str) else ""
    if not nonce:
        raise ValueError("Missing ajax_nonce inside dlp_folders_params")

    soup = BeautifulSoup(html_text, "lxml")
    folders: list[DlpFolder] = []
    seen_ids: set[str] = set()

    for li in soup.select("li.dlp-folder[data-category-id]"):
        raw_cat_id = str(li.get("data-category-id", "")).strip()
        if not raw_cat_id:
            continue
        cat_id = validate_safe_remote_id(raw_cat_id, "DLP category_id")
        if cat_id in seen_ids:
            continue
        seen_ids.add(cat_id)

        name_el = li.select_one(".dlp-category-name")
        name = name_el.get_text(" ", strip=True) if name_el else f"category_{cat_id}"
        has_children = li.find("li", class_="dlp-folder") is not None
        folders.append(DlpFolder(category_id=cat_id, name=name, has_children=has_children))

    return nonce, folders


def parse_dlp_grid_html(
    html_text: str,
    *,
    category_id: str,
    category_name: str,
) -> list[dict[str, Any]]:
    """Parse .dlp-grid-card items from a DLP AJAX response HTML fragment."""
    if not html_text.strip():
        return []

    soup = BeautifulSoup(html_text, "lxml")
    cards: list[dict[str, Any]] = []

    for card in soup.select(".dlp-grid-card"):
        title_link = card.select_one(".dlp-grid-card-title a")
        title = title_link.get_text(" ", strip=True) if title_link else ""
        document_url = str(title_link.get("href", "")).strip() if title_link else ""
        slug = _slug_from_url(document_url) if document_url else ""

        excerpt_el = card.select_one(".dlp-grid-card-excerpt")
        summary = " ".join(excerpt_el.get_text(" ", strip=True).split()) if excerpt_el else ""

        size_el = card.select_one(".dlp-grid-card-file-size")
        file_size = size_el.get_text(" ", strip=True) if size_el else ""

        dl_count_el = card.select_one(".dlp-grid-card-download-count")
        download_count: int | None = None
        if dl_count_el is not None:
            dl_text = dl_count_el.get_text(" ", strip=True)
            cm = DOWNLOAD_COUNT_RE.search(dl_text)
            if cm:
                download_count = int(cm.group(1))

        doc_link = card.select_one(".dlp-grid-card-document-link-wrap a")
        wp_post_id = ""
        file_url = ""
        file_name = ""
        mime_type = ""
        if doc_link is not None:
            wp_post_id = str(doc_link.get("data-download-id", "")).strip()
            file_url = str(doc_link.get("href", "")).strip()
            file_name = str(doc_link.get("download", "")).strip()
            mime_type = str(doc_link.get("type", "")).strip()

        thumb_img = card.select_one(".dlp-grid-card-featured-img img")
        thumbnail_url = ""
        if thumb_img is not None:
            thumbnail_url = str(thumb_img.get("data-src") or thumb_img.get("src") or "").strip()

        cards.append(
            {
                "wp_post_id": wp_post_id,
                "title": title,
                "document_url": document_url,
                "slug": slug,
                "category_id": category_id,
                "category_name": category_name,
                "summary": summary,
                "file_size": file_size,
                "download_count": download_count,
                "file_url": file_url,
                "file_name": file_name,
                "mime_type": mime_type,
                "thumbnail_url": thumbnail_url,
            }
        )

    return cards


def _fetch_dlp_category_ajax(
    client: PoliteHttpClient,
    *,
    category_id: str,
    nonce: str,
) -> tuple[bytes, dict[str, Any], int]:
    resp = client.request(
        "POST",
        "/wp-admin/admin-ajax.php",
        data={
            "category_id": category_id,
            "action": "dlp_fetch_table",
            "_ajax_nonce": nonce,
            "shortcode_atts[rows_per_page]": "250",
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    raw_bytes = resp.content
    text = raw_bytes.decode("utf-8", errors="replace").strip()
    if not text or text in ("-1", "0"):
        raise ValueError(f"Invalid/empty DLP AJAX response ({text!r}) for category {category_id}")
    payload = json.loads(text)
    if not isinstance(payload, dict) or "html" not in payload:
        raise ValueError(f"Unexpected DLP AJAX JSON shape for category {category_id}")
    return raw_bytes, payload, resp.status_code


def extract_dlp(client: PoliteHttpClient, raw_dir: Path) -> list[FetchResult]:
    """Extract DLP sitemap, /publicaciones/, leaf AJAX grids, fallbacks, and self-linked pages."""
    dlp_dir = raw_dir / "tier2_dlp"
    results_by_id: dict[str, FetchResult] = {}

    # 1. Fetch DLP sitemap for completeness verification
    sitemap_path = dlp_dir / "sitemap_dlp_document.xml"
    sitemap_res = client.fetch_to_file(
        artifact_id="tier2_dlp_sitemap",
        tier="tier2_dlp",
        url="/wp-sitemap-posts-dlp_document-1.xml",
        dest_path=sitemap_path,
        raw_root=raw_dir,
        method="GET",
    )
    results_by_id[sitemap_res.artifact_id] = sitemap_res
    sitemap_urls = parse_dlp_sitemap(sitemap_path.read_text(encoding="utf-8"))

    # 2. Fetch /publicaciones/ HTML to parse fresh nonce + folder hierarchy
    pub_path = dlp_dir / "publicaciones.html"
    pub_res = client.fetch_to_file(
        artifact_id="tier2_dlp_publicaciones_html",
        tier="tier2_dlp",
        url="/publicaciones/",
        dest_path=pub_path,
        raw_root=raw_dir,
        method="GET",
    )
    results_by_id[pub_res.artifact_id] = pub_res

    pub_html = pub_path.read_text(encoding="utf-8", errors="replace")
    nonce, folders = parse_dlp_folders_config(pub_html)
    leaf_folders = [f for f in folders if not f.has_children]
    if not leaf_folders:
        leaf_folders = folders

    ajax_url = client.resolve_url("/wp-admin/admin-ajax.php")
    refreshed_pub = False
    all_cards: list[dict[str, Any]] = []

    # 3. Fetch leaf folders via AJAX (rows_per_page=250) with stale-nonce recovery
    expected_dlp_dir = dlp_dir.resolve()
    for folder in leaf_folders:
        safe_cat_id = validate_safe_remote_id(folder.category_id, "DLP category_id")
        cat_path = dlp_dir / f"category_{safe_cat_id}.json"
        if cat_path.resolve().parent != expected_dlp_dir:
            raise ValueError(f"DLP category path escapes target directory: {cat_path}")
        cat_art_id = f"tier2_dlp_category_{safe_cat_id}"

        if client.skip_existing and cat_path.exists() and cat_path.stat().st_size > 0:
            try:
                payload = json.loads(cat_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                payload = None
            if isinstance(payload, dict) and "html" in payload:
                cat_res = register_local_artifact(
                    artifact_id=cat_art_id,
                    tier="tier2_dlp",
                    url=ajax_url,
                    method="POST",
                    dest_path=cat_path,
                    raw_root=raw_dir,
                    http_status=200,
                    from_cache=True,
                )
                results_by_id[cat_art_id] = cat_res
                all_cards.extend(
                    parse_dlp_grid_html(
                        str(payload.get("html", "")),
                        category_id=safe_cat_id,
                        category_name=folder.name,
                    )
                )
                continue

        try:
            raw_bytes, payload, status_code = _fetch_dlp_category_ajax(
                client, category_id=folder.category_id, nonce=nonce
            )
        except (ValueError, httpx.HTTPStatusError):
            if not pub_res.from_cache or refreshed_pub:
                raise
            # Refresh /publicaciones/ once to obtain a fresh WP nonce and retry
            pub_res = client.fetch_to_file(
                artifact_id="tier2_dlp_publicaciones_html",
                tier="tier2_dlp",
                url="/publicaciones/",
                dest_path=pub_path,
                raw_root=raw_dir,
                method="GET",
                force_refresh=True,
            )
            results_by_id[pub_res.artifact_id] = pub_res
            refreshed_pub = True
            nonce, _ = parse_dlp_folders_config(
                pub_path.read_text(encoding="utf-8", errors="replace")
            )
            raw_bytes, payload, status_code = _fetch_dlp_category_ajax(
                client, category_id=folder.category_id, nonce=nonce
            )

        html_fragment = str(payload.get("html", ""))
        if not html_fragment.strip():
            # Empty container category: skip cleanly without writing an empty stub
            continue

        atomic_write_bytes(cat_path, raw_bytes)
        cat_res = register_local_artifact(
            artifact_id=cat_art_id,
            tier="tier2_dlp",
            url=ajax_url,
            method="POST",
            dest_path=cat_path,
            raw_root=raw_dir,
            http_status=status_code,
            from_cache=False,
        )
        results_by_id[cat_art_id] = cat_res
        all_cards.extend(
            parse_dlp_grid_html(
                html_fragment,
                category_id=folder.category_id,
                category_name=folder.name,
            )
        )

    # 4. Sitemap parity safeguard: fetch any /documento/<slug>/ URL missing from AJAX grid
    ajax_doc_urls = {_normalize_url(c["document_url"]) for c in all_cards if c.get("document_url")}
    for url in sitemap_urls:
        if _normalize_url(url) not in ajax_doc_urls:
            safe_url = client.ensure_same_origin(url)
            slug = _slug_from_url(safe_url)
            page_res = client.fetch_to_file(
                artifact_id=f"tier2_dlp_fallback_{slug}",
                tier="tier2_dlp",
                url=safe_url,
                dest_path=dlp_dir / "pages" / f"{slug}.html",
                raw_root=raw_dir,
                method="GET",
            )
            results_by_id[page_res.artifact_id] = page_res

    # 5. Fetch HTML detail pages for self-linked cards (file_url == document_url; NO PDF downloads!)
    seen_self_linked: set[str] = set()
    for card in all_cards:
        doc_url = card.get("document_url", "")
        file_url = card.get("file_url", "")
        if not doc_url or not file_url:
            continue
        if _normalize_url(file_url) == _normalize_url(doc_url):
            safe_doc_url = client.ensure_same_origin(doc_url)
            slug = card.get("slug") or _slug_from_url(safe_doc_url)
            if slug in seen_self_linked:
                continue
            seen_self_linked.add(slug)
            sl_res = client.fetch_to_file(
                artifact_id=f"tier2_dlp_self_linked_{slug}",
                tier="tier2_dlp",
                url=safe_doc_url,
                dest_path=dlp_dir / "self_linked" / f"{slug}.html",
                raw_root=raw_dir,
                method="GET",
            )
            results_by_id[sl_res.artifact_id] = sl_res

    return list(results_by_id.values())
