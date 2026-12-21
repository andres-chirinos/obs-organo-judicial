"""Offline unit tests for obs_oj.http (PoliteHttpClient, atomic writes, raw manifest)."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import httpx
import pytest

from obs_oj.http import (
    TIER_ENUM,
    FetchResult,
    PoliteHttpClient,
    _parse_retry_after,
    sha256_bytes,
    write_raw_manifest,
)


class FakeClock:
    """Deterministic fake monotonic clock + sleep recorder for zero-wait pacing tests."""

    def __init__(self, start: float = 100.0) -> None:
        self.now = start
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def test_rejects_concurrency_not_equal_to_one() -> None:
    with pytest.raises(ValueError, match="concurrency=1"):
        PoliteHttpClient(concurrency=2)
    with pytest.raises(ValueError, match="concurrency=1"):
        PoliteHttpClient(concurrency=0)
    with pytest.raises(ValueError, match="delay_seconds"):
        PoliteHttpClient(delay_seconds=-0.1)

    with PoliteHttpClient(concurrency=1) as client:
        assert client.concurrency == 1
        assert client._limits.max_connections == 1
        assert client._limits.max_keepalive_connections == 1


def test_monotonic_delay_enforced_between_live_requests() -> None:
    clock = FakeClock()
    hits = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal hits
        hits += 1
        return httpx.Response(200, content=f"ok-{hits}".encode())

    with PoliteHttpClient(
        delay_seconds=0.4,
        transport=httpx.MockTransport(handler),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.monotonic,
    ) as client:
        r1 = client.request("GET", "/one")
        clock.now += 0.1  # Only 0.1s elapsed -> should sleep 0.3s
        r2 = client.request("GET", "/two")
        # 0.0s elapsed -> should sleep full 0.4s
        r3 = client.request("GET", "/three")

    assert (r1.text, r2.text, r3.text) == ("ok-1", "ok-2", "ok-3")
    assert hits == 3
    assert len(clock.sleeps) == 2
    assert clock.sleeps[0] == pytest.approx(0.3, abs=1e-6)
    assert clock.sleeps[1] == pytest.approx(0.4, abs=1e-6)


def test_retry_exponential_backoff_on_timeout() -> None:
    clock = FakeClock()
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts <= 2:
            raise httpx.ReadTimeout("simulated 31s origin stall", request=request)
        return httpx.Response(200, content=b'{"ok":true}')

    with PoliteHttpClient(
        delay_seconds=0.4,
        max_retries=4,
        backoff_base=1.0,
        transport=httpx.MockTransport(handler),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.monotonic,
    ) as client:
        resp = client.request("GET", "/slow-endpoint")

    assert resp.status_code == 200
    assert attempts == 3
    assert clock.sleeps == [1.0, 2.0]


def test_retry_on_503_and_429_respects_retry_after() -> None:
    clock = FakeClock()
    responses = [
        httpx.Response(503, content=b"unavailable"),
        httpx.Response(429, headers={"Retry-After": "3"}, content=b"rate limited"),
        httpx.Response(200, content=b"recovered"),
    ]
    idx = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal idx
        resp = responses[idx]
        idx += 1
        return resp

    with PoliteHttpClient(
        delay_seconds=0.4,
        max_retries=4,
        backoff_base=1.0,
        transport=httpx.MockTransport(handler),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.monotonic,
    ) as client:
        resp = client.request("GET", "/flaky")

    assert resp.text == "recovered"
    assert idx == 3
    assert clock.sleeps == [1.0, 3.0]


def test_non_retryable_404_raises_immediately() -> None:
    clock = FakeClock()
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(404, content=b"not found")

    with PoliteHttpClient(
        delay_seconds=0.4,
        max_retries=4,
        transport=httpx.MockTransport(handler),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.monotonic,
    ) as client:
        with pytest.raises(httpx.HTTPStatusError) as exc_info:
            client.request("GET", "/missing")

    assert exc_info.value.response.status_code == 404
    assert attempts == 1
    assert clock.sleeps == []


def test_skip_existing_uses_disk_cache_without_http_or_sleep(tmp_path: Path) -> None:
    clock = FakeClock()
    hits = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal hits
        hits += 1
        return httpx.Response(200, content=b"fresh-network-body")

    dest = tmp_path / "tier1_st_v1" / "cached.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    cached_bytes = b'{"cached": true}'
    dest.write_bytes(cached_bytes)

    with PoliteHttpClient(
        delay_seconds=0.4,
        skip_existing=True,
        transport=httpx.MockTransport(handler),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.monotonic,
    ) as client:
        res = client.fetch_to_file(
            artifact_id="cached_sample",
            tier="tier1_st_v1",
            url="/wp-json/st/v1/obtener-campos",
            dest_path=dest,
            raw_root=tmp_path,
            method="POST",
        )
        assert res.from_cache is True
        assert res.sha256 == sha256_bytes(cached_bytes)
        assert res.byte_size == len(cached_bytes)
        assert hits == 0
        assert clock.sleeps == []

        # force_refresh bypasses cache cleanly
        refreshed = client.fetch_to_file(
            artifact_id="cached_sample",
            tier="tier1_st_v1",
            url="/wp-json/st/v1/obtener-campos",
            dest_path=dest,
            raw_root=tmp_path,
            method="POST",
            force_refresh=True,
        )
        assert refreshed.from_cache is False
        assert hits == 1
        assert dest.read_bytes() == b"fresh-network-body"


def test_empty_body_rejected_by_default(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"")

    with PoliteHttpClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="Empty HTTP response body"):
            client.fetch_to_file(
                artifact_id="empty_test",
                tier="tier1_wdtable",
                url="/wp-admin/admin-ajax.php",
                dest_path=tmp_path / "tier1_wdtable" / "empty.json",
                raw_root=tmp_path,
                method="POST",
            )

        ok = client.fetch_to_file(
            artifact_id="empty_allowed",
            tier="tier1_wdtable",
            url="/wp-admin/admin-ajax.php",
            dest_path=tmp_path / "tier1_wdtable" / "empty_ok.json",
            raw_root=tmp_path,
            method="POST",
            allow_empty=True,
        )
        assert ok.byte_size == 0


def test_atomic_write_leaves_no_tmp_file_on_success_or_failure(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/good":
            return httpx.Response(200, content=b'{"ok": 1}')
        return httpx.Response(200, content=b"")

    with PoliteHttpClient(
        delay_seconds=0.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        dest_good = tmp_path / "tier1_st_v1" / "good.json"
        client.fetch_to_file(
            artifact_id="good",
            tier="tier1_st_v1",
            url="/good",
            dest_path=dest_good,
            raw_root=tmp_path,
        )
        assert dest_good.exists()
        assert not dest_good.with_name("good.json.tmp").exists()

        dest_bad = tmp_path / "tier1_st_v1" / "bad.json"
        with pytest.raises(ValueError):
            client.fetch_to_file(
                artifact_id="bad",
                tier="tier1_st_v1",
                url="/bad",
                dest_path=dest_bad,
                raw_root=tmp_path,
            )
        assert not dest_bad.exists()
        assert not dest_bad.with_name("bad.json.tmp").exists()


def test_invalid_tier_rejected(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    with PoliteHttpClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="Invalid tier"):
            client.fetch_to_file(
                artifact_id="bad_tier",
                tier="tier99_unknown",
                url="/test",
                dest_path=tmp_path / "bad.txt",
                raw_root=tmp_path,
            )


def test_write_raw_manifest_conforms_to_contract(tmp_path: Path) -> None:
    f1 = tmp_path / "tier2_bj" / "paises.json"
    f1.parent.mkdir(parents=True, exist_ok=True)
    f1.write_bytes(b'{"data": []}')

    f2 = tmp_path / "tier1_media" / "media_csv_catalog.json"
    f2.parent.mkdir(parents=True, exist_ok=True)
    f2.write_bytes(b"[]")

    a1 = FetchResult(
        artifact_id="tier2_bj_paises",
        tier="tier2_bj",
        url="https://obs.organojudicial.gob.bo/wp-json/cont/v1/get-paises",
        method="POST",
        dest_path=f1,
        rel_path="tier2_bj/paises.json",
        sha256=sha256_bytes(b'{"data": []}'),
        byte_size=12,
        http_status=200,
        from_cache=False,
    )
    a2 = FetchResult(
        artifact_id="tier1_media_csv_catalog",
        tier="tier1_media",
        url="https://obs.organojudicial.gob.bo/wp-json/wp/v2/media?per_page=100&mime_type=text/csv",
        method="GET",
        dest_path=f2,
        rel_path="tier1_media/media_csv_catalog.json",
        sha256=sha256_bytes(b"[]"),
        byte_size=2,
        http_status=200,
        from_cache=False,
    )

    manifest_path = write_raw_manifest(tmp_path, [a1, a2])
    raw_bytes = manifest_path.read_bytes()
    assert not raw_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw_bytes

    data = json.loads(raw_bytes.decode("utf-8"))
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", data["extracted_at"])
    assert data["source_base_url"] == "https://obs.organojudicial.gob.bo"
    assert data["concurrency"] == 1
    assert [entry["id"] for entry in data["artifacts"]] == [
        "tier1_media_csv_catalog",
        "tier2_bj_paises",
    ]
    for entry in data["artifacts"]:
        assert entry["tier"] in TIER_ENUM
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])

    with pytest.raises(ValueError, match="Duplicate artifact id"):
        write_raw_manifest(tmp_path, [a1, a1])

    for bad_concurrency in (True, False, 1.0, 2):
        with pytest.raises(ValueError, match="concurrency"):
            write_raw_manifest(tmp_path, [a1], concurrency=bad_concurrency)  # type: ignore[arg-type]


def test_retry_after_non_finite_http_date_and_garbage_fall_back_to_backoff() -> None:
    bad_headers = [
        "inf",
        "+inf",
        "-inf",
        "1e309",
        "nan",
        "NaN",
        "Wed, 21 Oct 2015 07:28:00 GMT",
        "not-a-number",
        "",
        None,
    ]
    for raw in bad_headers:
        assert _parse_retry_after(raw) is None

    assert _parse_retry_after("-5") == 0.0
    assert _parse_retry_after("1.5") == 1.5

    # End-to-end 429 retry loop: non-finite / HTTP-date / garbage Retry-After must fall back
    # to finite exponential backoff and never pass inf or nan to sleep_fn.
    for header_val in ("inf", "1e309", "nan", "Wed, 21 Oct 2015 07:28:00 GMT", "garbage"):
        clock = FakeClock()
        responses = [
            httpx.Response(429, headers={"Retry-After": header_val}, content=b"limited"),
            httpx.Response(200, content=b"ok"),
        ]
        idx = 0

        def handler(
            request: httpx.Request, resps: list[httpx.Response] = responses
        ) -> httpx.Response:
            nonlocal idx
            resp = resps[idx]
            idx += 1
            return resp

        with PoliteHttpClient(
            delay_seconds=0.4,
            max_retries=2,
            backoff_base=1.5,
            transport=httpx.MockTransport(handler),
            sleep_fn=clock.sleep,
            monotonic_fn=clock.monotonic,
        ) as client:
            resp = client.request("GET", "/rate-limited")

        assert resp.status_code == 200
        assert len(clock.sleeps) == 1
        assert math.isfinite(clock.sleeps[0])
        assert clock.sleeps[0] == pytest.approx(1.5, abs=1e-6)


def test_constructor_rejects_bool_and_non_finite_parameters() -> None:
    for bad_concurrency in (True, False, 1.0):
        with pytest.raises(ValueError, match="concurrency=1"):
            PoliteHttpClient(concurrency=bad_concurrency)  # type: ignore[arg-type]

    for bad_delay in (float("nan"), float("inf"), float("-inf"), -0.01, True):
        with pytest.raises(ValueError, match="delay_seconds"):
            PoliteHttpClient(delay_seconds=bad_delay)

    for bad_timeout in (float("nan"), float("inf"), float("-inf"), 0.0, -1.0, True):
        with pytest.raises(ValueError, match="timeout_seconds"):
            PoliteHttpClient(timeout_seconds=bad_timeout)
        with pytest.raises(ValueError, match="timeout_seconds"):
            PoliteHttpClient(read_timeout_seconds=bad_timeout)

    for bad_backoff in (float("nan"), float("inf"), float("-inf"), -1.0, True):
        with pytest.raises(ValueError, match="backoff_base"):
            PoliteHttpClient(backoff_base=bad_backoff)

    for bad_retries in (True, False, -1, 1.0, 1.5, float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError, match="max_retries"):
            PoliteHttpClient(max_retries=bad_retries)  # type: ignore[arg-type]


def test_post_response_pacing_enforces_quiet_gap_after_slow_request() -> None:
    clock = FakeClock(start=100.0)
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            # Simulate a slow 2.5s origin response during request()
            clock.now += 2.5
        return httpx.Response(200, content=f"resp-{calls}".encode())

    with PoliteHttpClient(
        delay_seconds=0.4,
        transport=httpx.MockTransport(handler),
        sleep_fn=clock.sleep,
        monotonic_fn=clock.monotonic,
    ) as client:
        client.request("GET", "/slow")
        # Immediately issue next request: must still wait full 0.4s after slow response finished
        client.request("GET", "/fast-1")
        # Advance 0.15s after /fast-1 completed: must sleep remaining 0.25s
        clock.now += 0.15
        client.request("GET", "/fast-2")

    assert calls == 3
    assert len(clock.sleeps) == 2
    assert clock.sleeps[0] == pytest.approx(0.4, abs=1e-6)
    assert clock.sleeps[1] == pytest.approx(0.25, abs=1e-6)


@pytest.mark.tier5
def test_client_rejects_invalid_base_url_schemes_and_methods() -> None:
    for bad_base in ("", "   ", "file:///etc/passwd", "ftp://evil.com", "javascript:alert(1)"):
        with pytest.raises(ValueError, match="base_url"):
            PoliteHttpClient(base_url=bad_base)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    with PoliteHttpClient(
        base_url="HTTPS://obs.organojudicial.gob.bo/",
        delay_seconds=0.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        assert client.base_url == "https://obs.organojudicial.gob.bo"
        assert (
            client.resolve_url("HTTPS://obs.organojudicial.gob.bo/a")
            == "https://obs.organojudicial.gob.bo/a"
        )
        assert (
            client.resolve_url("HTTP://obs.organojudicial.gob.bo/b")
            == "http://obs.organojudicial.gob.bo/b"
        )
        for bad_url in (
            "",
            "   ",
            "//evil.com/x",
            "ftp://evil.com/a",
            "file:///etc/passwd",
            "javascript:alert(1)",
        ):
            with pytest.raises(ValueError):
                client.resolve_url(bad_url)

        for bad_method in ("DELETE", "PUT", "PATCH", "HEAD"):
            with pytest.raises(ValueError, match="Invalid HTTP method"):
                client.request(bad_method, "/x")  # type: ignore[arg-type]


@pytest.mark.tier5
def test_client_rejects_control_chars_and_invalid_ports_as_value_error() -> None:
    """Control characters and invalid ports raise ValueError (never raw httpx.InvalidURL)."""
    bad_bases = (
        "https://obs.organojudicial.gob.bo/\r\nX-Injected: 1",
        "https://obs.organojudicial.gob.bo/\n",
        "https://obs.organojudicial.gob.bo/\t",
        "https://obs.organojudicial.gob.bo/\x00",
        "https://obs.organojudicial.gob.bo/\x7f",
        "https://obs.organojudicial.gob.bo:99999",
    )
    for bad_base in bad_bases:
        with pytest.raises(ValueError):
            PoliteHttpClient(base_url=bad_base)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    with PoliteHttpClient(
        delay_seconds=0.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        bad_urls = (
            "https://obs.organojudicial.gob.bo/\r\nX-Bad: 1",
            "/path\r\nHeader: evil",
            "/path\nfoo",
            "/path\tbar",
            "/path\x00null",
            "/path\x7fdel",
            "https://obs.organojudicial.gob.bo:99999/page",
        )
        for bad_url in bad_urls:
            with pytest.raises(ValueError):
                client.resolve_url(bad_url)
            with pytest.raises(ValueError):
                client.request("GET", bad_url)


@pytest.mark.tier5
def test_client_rejects_hostless_urls_as_value_error() -> None:
    """Hostless URLs with truthy netloc (http://:80, http://user:pass@:80, http://@) fail."""
    hostless = (
        "http://:80",
        "https://:443",
        "http://@",
        "http://user@",
        "http://user:pass@:80",
    )
    for bad_base in hostless:
        with pytest.raises(ValueError):
            PoliteHttpClient(base_url=bad_base)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    with PoliteHttpClient(
        delay_seconds=0.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        for bad_url in (
            "http://:80/x",
            "https://:443/x",
            "http://@/x",
            "http://user@/x",
            "http://user:pass@:80/x",
        ):
            with pytest.raises(ValueError):
                client.resolve_url(bad_url)
            with pytest.raises(ValueError):
                client.request("GET", bad_url)


@pytest.mark.tier5
def test_client_rejects_whitespace_hostnames_and_authority_backslashes() -> None:
    """A4-05: Whitespace-only/padded hostnames and authority backslashes raise ValueError."""
    bad_inputs = (
        "http:// /path",
        "https://\t/path",
        "http://obs.organojudicial.gob.bo /path",
        "https://obs.organojudicial.gob.bo\\@evil.example/",
        "https://evil.example\\@obs.organojudicial.gob.bo/x",
        "https://obs.organojudicial.gob.bo\\foo",
    )
    for bad in bad_inputs:
        with pytest.raises(ValueError):
            PoliteHttpClient(base_url=bad)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    with PoliteHttpClient(
        delay_seconds=0.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        for bad in bad_inputs:
            with pytest.raises(ValueError):
                client.resolve_url(bad)
            with pytest.raises(ValueError):
                client.request("GET", bad)


@pytest.mark.tier5
def test_client_ensure_same_origin_blocks_cross_origin_userinfo_and_backslash() -> None:
    """A4-06: ensure_same_origin permits same-host URLs and blocks off-origin/userinfo/backslash."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    with PoliteHttpClient(
        base_url="https://obs.organojudicial.gob.bo",
        delay_seconds=0.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        assert (
            client.ensure_same_origin("/wp-admin/admin-ajax.php")
            == "https://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php"
        )
        assert (
            client.ensure_same_origin("HTTPS://OBS.ORGANOJUDICIAL.GOB.BO/wp-content/uploads/a.xlsx")
            == "https://OBS.ORGANOJUDICIAL.GOB.BO/wp-content/uploads/a.xlsx"
        )
        for bad in (
            "https://evil.example/steal-nonce",
            "https://obs.organojudicial.gob.bo.evil.example/a.xlsx",
            "https://evil.example@obs.organojudicial.gob.bo/a.xlsx",
            "https://user:pass@obs.organojudicial.gob.bo/a.xlsx",
            "https://evil.example\\@obs.organojudicial.gob.bo/a.xlsx",
            "https://obs.organojudicial.gob.bo/a\\b.xlsx",
            "https://obs.organojudicial.gob.bo/a%5cb.xlsx",
        ):
            with pytest.raises(ValueError):
                client.ensure_same_origin(bad)


@pytest.mark.tier5
def test_client_ensure_same_origin_enforces_scheme_port_and_iterative_unquote() -> None:
    """A5-01: ensure_same_origin enforces exact RFC 6454 origin and iterative percent-decoding."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"ok")

    for bad_max_redirects in (True, False, -1, 1.5):
        with pytest.raises(ValueError, match="max_redirects"):
            PoliteHttpClient(max_redirects=bad_max_redirects)  # type: ignore[arg-type]

    with PoliteHttpClient(
        base_url="https://obs.organojudicial.gob.bo",
        delay_seconds=0.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        # Explicit default port :443 on https matches https:// without port
        assert (
            client.ensure_same_origin(
                "https://obs.organojudicial.gob.bo:443/wp-admin/admin-ajax.php"
            )
            == "https://obs.organojudicial.gob.bo:443/wp-admin/admin-ajax.php"
        )
        # Single-encoded legitimate UTF-8 path still passes
        assert (
            client.ensure_same_origin(
                "https://obs.organojudicial.gob.bo/wp-content/uploads/Resoluci%C3%B3n.pdf"
            )
            == "https://obs.organojudicial.gob.bo/wp-content/uploads/Resoluci%C3%B3n.pdf"
        )
        # Scheme downgrades, non-default ports, double-encoded backslash, and 6x-encoded fail
        for bad in (
            "http://obs.organojudicial.gob.bo/wp-admin/admin-ajax.php",
            "http://obs.organojudicial.gob.bo:80/wp-admin/admin-ajax.php",
            "https://obs.organojudicial.gob.bo:8443/steal",
            "http://obs.organojudicial.gob.bo:8080/steal",
            "https://obs.organojudicial.gob.bo/%255cfoo",
            "https://obs.organojudicial.gob.bo/%2525252525255cfoo",
        ):
            with pytest.raises(ValueError):
                client.ensure_same_origin(bad)


@pytest.mark.tier5
def test_client_redirects_enforce_same_origin_hop_limit_and_rfc_method_semantics() -> None:
    """A5-01: PoliteHttpClient follows bounded same-origin 3xx and blocks cross-origin SSRF."""
    seen: list[tuple[str, str, bytes]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, str(request.url), request.content))
        path = request.url.path
        if path == "/same-301":
            return httpx.Response(301, headers={"Location": "/final?from=301"})
        if path == "/same-302-post":
            return httpx.Response(302, headers={"Location": "/final-get"})
        if path == "/same-303-post":
            return httpx.Response(303, headers={"Location": "/final-get"})
        if path == "/same-307-post":
            return httpx.Response(307, headers={"Location": "/final-post"})
        if path == "/same-308-post":
            return httpx.Response(308, headers={"Location": "/final-post"})
        if path == "/loop":
            return httpx.Response(302, headers={"Location": "/loop"})
        if path == "/cross-307":
            return httpx.Response(307, headers={"Location": "https://evil.example/exfil-nonce"})
        if path == "/ssrf-302":
            return httpx.Response(
                302, headers={"Location": "http://169.254.169.254/latest/meta-data/"}
            )
        if path == "/downgrade-302":
            return httpx.Response(
                302, headers={"Location": "http://obs.organojudicial.gob.bo/cleartext"}
            )
        if path == "/port-302":
            return httpx.Response(
                302, headers={"Location": "https://obs.organojudicial.gob.bo:8443/steal"}
            )
        if path == "/proto-rel-302":
            return httpx.Response(302, headers={"Location": "//evil.example/steal"})
        if path == "/backslash-302":
            return httpx.Response(302, headers={"Location": "/a%255cb"})
        if path == "/userinfo-302":
            return httpx.Response(
                302, headers={"Location": "https://user:pass@obs.organojudicial.gob.bo/x"}
            )
        if path in ("/final", "/final-get", "/final-post"):
            return httpx.Response(200, content=b"ok")
        return httpx.Response(404)

    with PoliteHttpClient(
        base_url="https://obs.organojudicial.gob.bo",
        delay_seconds=0.0,
        max_redirects=3,
        transport=httpx.MockTransport(handler),
    ) as client:
        # 1. Same-origin 301 GET follows Location without duplicating initial query params
        r301 = client.request("GET", "/same-301", params={"initial": "1"})
        assert r301.status_code == 200
        assert seen[-1] == (
            "GET",
            "https://obs.organojudicial.gob.bo/final?from=301",
            b"",
        )

        # 2. Same-origin 302 & 303 on POST switch to GET and drop request body
        for ep in ("/same-302-post", "/same-303-post"):
            r = client.request("POST", ep, data={"secret": "1"})
            assert r.status_code == 200
            assert seen[-1] == ("GET", "https://obs.organojudicial.gob.bo/final-get", b"")

        # 3. Same-origin 307 & 308 on POST preserve POST method and body
        for ep in ("/same-307-post", "/same-308-post"):
            r = client.request("POST", ep, data={"k": "v"})
            assert r.status_code == 200
            assert seen[-1] == ("POST", "https://obs.organojudicial.gob.bo/final-post", b"k=v")

        # 4. Redirect loop stops cleanly at max_redirects=3
        with pytest.raises(ValueError, match="Exceeded maximum redirects"):
            client.request("GET", "/loop")

        # 5. Cross-origin, scheme-downgrade, port-change, protocol-relative, backslash, userinfo
        for bad_ep in (
            "/cross-307",
            "/ssrf-302",
            "/downgrade-302",
            "/port-302",
            "/proto-rel-302",
            "/backslash-302",
            "/userinfo-302",
        ):
            with pytest.raises(ValueError):
                client.request("POST", bad_ep, data={"wdtNonce": "SECRET"})

    # Verify ZERO requests ever reached evil.example, 169.254.169.254, http://, or :8443
    for _, url, _ in seen:
        assert "evil.example" not in url
        assert "169.254.169.254" not in url
        assert not url.startswith("http://")
        assert ":8443" not in url



