"""Tier 2 Jurisprudencia TSJ/TCP PDF index extractor (F05): HTML metadata only (no downloads)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup, NavigableString, Tag

from obs_oj.http import FetchResult, PoliteHttpClient

YEAR_RE = re.compile(r"\b(20\d{2})\b")
IGNORED_SUMMARY_CLASSES = frozenset({"gbr-count", "gbr-folder-icon"})


def _summary_label(summary: Tag | None) -> str:
    """Extract clean label text from a <summary> element excluding gbr-count and icon spans."""
    if summary is None:
        return ""
    parts: list[str] = []

    def _walk(node: Tag | NavigableString) -> None:
        if isinstance(node, NavigableString):
            text = str(node).strip()
            if text:
                parts.append(text)
            return
        classes = set(node.get("class") or [])
        if classes & IGNORED_SUMMARY_CLASSES:
            return
        for child in node.children:
            if isinstance(child, (Tag, NavigableString)):
                _walk(child)

    _walk(summary)
    return " ".join(parts).strip()


def parse_jurisprudencia_html(html_text: str) -> list[dict[str, Any]]:
    """Parse /jurisprudencia-2/ DOM into deduplicated TSJ (depth-2) & TCP (depth-1) PDF metadata."""
    soup = BeautifulSoup(html_text, "lxml")
    records: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for section in soup.select("section.gbr-institution"):
        collection = str(section.get("data-gbr-collection", "")).strip()
        inst_el = section.select_one(".gbr-institution-name")
        institution = inst_el.get_text(" ", strip=True) if inst_el else collection

        for year_details in section.select("details.gbr-year"):
            year_summary = year_details.find("summary", recursive=False)
            year_text = _summary_label(year_summary)
            ym = YEAR_RE.search(year_text)
            year = int(ym.group(1)) if ym else None

            for file_li in year_details.select("li.gbr-file"):
                link = file_li.select_one("a.gbr-file-name")
                if link is None:
                    continue
                pdf_url = str(link.get("href", "")).strip()
                if not pdf_url or pdf_url in seen_urls:
                    continue
                seen_urls.add(pdf_url)

                # Collect enclosing details.gbr-group ancestors inside this details.gbr-year
                group_labels: list[str] = []
                parent = file_li.parent
                while parent is not None and parent is not year_details:
                    if isinstance(parent, Tag) and parent.name == "details":
                        classes = set(parent.get("class") or [])
                        if "gbr-group" in classes:
                            lbl = _summary_label(parent.find("summary", recursive=False))
                            if lbl:
                                group_labels.append(lbl)
                    parent = parent.parent
                group_labels.reverse()

                department = group_labels[0] if len(group_labels) >= 1 else ""
                sala = group_labels[1] if len(group_labels) >= 2 else ""

                resolution_code = link.get_text(" ", strip=True)
                meta_el = file_li.select_one("small.gbr-file-meta")
                meta_text = meta_el.get_text(" ", strip=True) if meta_el else ""
                if " · " in meta_text:
                    filename, file_size_label = (p.strip() for p in meta_text.split(" · ", 1))
                else:
                    filename = meta_text
                    file_size_label = ""

                records.append(
                    {
                        "institution": institution,
                        "collection": collection,
                        "year": year,
                        "department": department,
                        "sala": sala,
                        "resolution_code": resolution_code,
                        "filename": filename,
                        "file_size_label": file_size_label,
                        "pdf_url": pdf_url,
                    }
                )

    return records


def extract_jurisprudencia_index(
    client: PoliteHttpClient,
    raw_dir: Path,
) -> list[FetchResult]:
    """Fetch /jurisprudencia-2/ HTML once (zero PDF downloads) and verify DOM parseability."""
    dest_path = raw_dir / "tier2_jurisprudencia_pdf_index" / "jurisprudencia_2.html"
    res = client.fetch_to_file(
        artifact_id="tier2_jurisprudencia_2_html",
        tier="tier2_jurisprudencia_pdf_index",
        url="/jurisprudencia-2/",
        dest_path=dest_path,
        raw_root=raw_dir,
        method="GET",
    )

    html_text = dest_path.read_text(encoding="utf-8", errors="replace")
    records = parse_jurisprudencia_html(html_text)
    if not records:
        raise ValueError("Parsed zero PDF metadata entries from /jurisprudencia-2/")
    return [res]
