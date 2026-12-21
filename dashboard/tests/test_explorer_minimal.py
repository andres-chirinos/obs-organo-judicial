"""End-to-end Playwright verification for the minimalist OBS Bolivia web explorer."""

from __future__ import annotations

import http.server
import re
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

DIST_DIR = Path(__file__).resolve().parents[1] / "dist"

ROUTES = ("/", "/indicadores/", "/territorio/", "/repositorios/", "/datos/")

EXPECTED_NAV = ["Resumen", "Indicadores", "Territorio", "Documentos", "Datos"]

FORBIDDEN_JARGON = (
    r"\bODKN\b",
    r"\bOKF\b",
    r"\bODCS\b",
    r"\bXKOS\b",
    r"\bPlane 0\b",
    r"\bDuckDB\b",
    r"\bst/v1\b",
    r"\bine-dpa\b",
    r"\bTier 1\b",
    r"\bTier 2\b",
    r"\bTLP:CLEAR\b",
    r"\bCrosswalk",
    r"\b1:0\b",
    r"\bfue_reparado\b",
    r"\bcuarentena\b",
    r"\bSHA-256\b",
    r"\bRFC-4180\b",
    r"\bOBSCD\b",
)


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST_DIR), **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def _assert_single_word(label: str, context: str) -> None:
    words = label.strip().split()
    assert len(words) == 1, f"Expected single-word title for {context}, got {label!r}"


def run_suite() -> None:
    assert (DIST_DIR / "index.html").is_file(), f"Missing built site at {DIST_DIR}"
    assert not (DIST_DIR / "conocimiento").exists(), (
        "Non-domain /conocimiento/ route must not exist"
    )

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()

            external_requests: list[str] = []
            page.on(
                "request",
                lambda req: (
                    external_requests.append(req.url)
                    if not req.url.startswith((f"http://127.0.0.1:{port}", "data:", "blob:"))
                    else None
                ),
            )

            for route in ROUTES:
                errors: list[str] = []

                def on_console(msg, bucket=errors):
                    if msg.type == "error":
                        bucket.append(f"console: {msg.text}")

                def on_pageerror(exc, bucket=errors):
                    bucket.append(f"pageerror: {exc}")

                page.on("console", on_console)
                page.on("pageerror", on_pageerror)

                resp = page.goto(f"http://127.0.0.1:{port}{route}", wait_until="networkidle")
                assert resp is not None and resp.status == 200, f"{route} returned {resp}"
                page.wait_for_timeout(1000)

                nav_labels = [
                    el.inner_text().strip() for el in page.locator(".obs-nav-desktop a").all()
                ]
                assert nav_labels == EXPECTED_NAV, f"Unexpected nav on {route}: {nav_labels}"
                for lbl in nav_labels:
                    _assert_single_word(lbl, f"nav on {route}")

                h1s = [el.inner_text().strip() for el in page.locator("main h1").all()]
                assert len(h1s) == 1, f"Expected one h1 on {route}, got {h1s}"
                _assert_single_word(h1s[0], f"h1 on {route}")

                h2s = [el.inner_text().strip() for el in page.locator("main h2").all()]
                for heading in h2s:
                    _assert_single_word(heading, f"h2 on {route}")

                assert page.locator("main svg").count() >= 1, f"Expected rendered SVG on {route}"
                overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                assert not overflow, f"Horizontal overflow on desktop {route}"

                body_text = page.locator("body").inner_text()
                for pattern in FORBIDDEN_JARGON:
                    assert not re.search(pattern, body_text, re.I), (
                        f"Jargon {pattern!r} leaked into visible text on {route}"
                    )
                assert not errors, f"Runtime errors on {route}: {errors}"

                page.remove_listener("console", on_console)
                page.remove_listener("pageerror", on_pageerror)

            # Interactive check: Global Search modal on /
            page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
            page.click('[data-testid="global-search-open"]')
            page.fill('[data-testid="global-search-input"]', "Feminicidios")
            page.wait_for_timeout(300)
            assert page.locator('[data-testid="global-search-results"] a').count() >= 1
            page.keyboard.press("Escape")

            # Interactive check: Datos explorer table + domain tabs + detail dialog
            page.goto(f"http://127.0.0.1:{port}/datos/", wait_until="networkidle")
            page.wait_for_timeout(1000)
            options_count = page.locator("#datos-table-select option").count()
            assert options_count == 15, (
                f"Expected 15 domain datasets in /datos/, got {options_count}"
            )
            page.click('#datos-category-tabs button[data-category="documentos"]')
            page.wait_for_timeout(600)
            assert page.locator("#datos-table-select option").count() == 4
            page.locator('[data-testid="datos-table-container"] tbody tr').first.click()
            page.wait_for_timeout(300)
            assert page.locator('[data-testid="row-detail-dialog"][open]').count() == 1
            page.keyboard.press("Escape")

            # Interactive check: Documentos tabs
            page.goto(f"http://127.0.0.1:{port}/repositorios/", wait_until="networkidle")
            page.wait_for_timeout(800)
            page.click('[data-testid="repo-tab-concurso"]')
            page.wait_for_timeout(500)
            assert page.locator('[data-testid="repo-table-container"] tbody tr').count() >= 1

            # Mobile responsive check (390x844) across all 5 routes
            mobile = browser.new_context(viewport={"width": 390, "height": 844})
            mpage = mobile.new_page()
            for route in ROUTES:
                mpage.goto(f"http://127.0.0.1:{port}{route}", wait_until="networkidle")
                mpage.wait_for_timeout(700)
                m_overflow = mpage.evaluate(
                    "document.documentElement.scrollWidth > window.innerWidth"
                )
                assert not m_overflow, f"Horizontal overflow on mobile (390px) for {route}"
            mobile.close()

            assert not external_requests, f"Unexpected external network calls: {external_requests}"
            browser.close()
    finally:
        server.shutdown()

    print(
        "ALL PLAYWRIGHT MINIMALIST EXPLORER CHECKS PASSED "
        "(5 routes, desktop+mobile, 0 jargon, 0 errors)."
    )


if __name__ == "__main__":
    run_suite()
    sys.exit(0)
