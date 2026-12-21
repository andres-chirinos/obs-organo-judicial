"""Polite sequential HTTP client (concurrency=1), disk cache, and raw manifest writer."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import ParseResult, unquote, urljoin, urlparse

import httpx

DEFAULT_BASE_URL = "https://obs.organojudicial.gob.bo"
DEFAULT_USER_AGENT = (
    "obs-organo-judicial/0.1 (+https://andres-chirinos.github.io/obs-organo-judicial/odkn/)"
)
DEFAULT_MAX_REDIRECTS = 5
_MAX_UNQUOTE_PASSES = 5
_REDIRECT_STATUS_CODES: frozenset[int] = frozenset({301, 302, 303, 307, 308})
_SAFE_REMOTE_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

TIER_ENUM: frozenset[str] = frozenset(
    {
        "tier1_media",
        "tier1_dashboard",
        "tier1_wdtable",
        "tier1_st_v1",
        "tier2_bj",
        "tier2_sentencias",
        "tier2_jurisprudencia_pdf_index",
        "tier2_dlp",
        "tier2_ninja_tables",
    }
)

RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
RETRYABLE_EXCEPTIONS: tuple[type[BaseException], ...] = (
    httpx.TimeoutException,
    httpx.ConnectError,
    httpx.RemoteProtocolError,
    httpx.ReadError,
)


def validate_safe_remote_id(value: str, label: str = "remote id") -> str:
    """Validate that a remote identifier is strictly [A-Za-z0-9_-]+ (no path traversal)."""
    cleaned = value.strip()
    if not cleaned or not _SAFE_REMOTE_ID_RE.fullmatch(cleaned):
        raise ValueError(
            f"Unsafe {label}: {value!r} (expected strictly [A-Za-z0-9_-]+)"
        )
    return cleaned


def sha256_bytes(data: bytes) -> str:
    """Return lowercase 64-character hex SHA-256 digest of bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Return lowercase 64-character hex SHA-256 digest of a file on disk."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_write_bytes(dest_path: Path, data: bytes) -> None:
    """Write bytes atomically using a sibling .tmp file and os.replace."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_name(f"{dest_path.name}.tmp")
    try:
        with tmp_path.open("wb") as fh:
            fh.write(data)
            fh.flush()
        os.replace(tmp_path, dest_path)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_json(dest_path: Path, payload: Any) -> bytes:
    """Serialize JSON as UTF-8 no-BOM with LF endings and write atomically."""
    raw = (json.dumps(payload, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    atomic_write_bytes(dest_path, raw)
    return raw


def _relative_posix_path(dest_path: Path, root: Path) -> str:
    rel = dest_path.resolve().relative_to(root.resolve()).as_posix()
    if rel.startswith("/") or ".." in Path(rel).parts:
        raise ValueError(f"Invalid relative artifact path: {rel!r}")
    return rel


@dataclass(frozen=True)
class FetchResult:
    """Metadata for a single fetched or locally derived raw artifact."""

    artifact_id: str
    tier: str
    url: str
    method: Literal["GET", "POST"]
    dest_path: Path
    rel_path: str
    sha256: str
    byte_size: int
    http_status: int
    from_cache: bool

    def to_manifest_entry(self) -> dict[str, Any]:
        return {
            "id": self.artifact_id,
            "tier": self.tier,
            "url": self.url,
            "method": self.method,
            "path": self.rel_path,
            "sha256": self.sha256,
            "byte_size": self.byte_size,
            "http_status": self.http_status,
        }


def register_local_artifact(
    *,
    artifact_id: str,
    tier: str,
    url: str,
    method: Literal["GET", "POST"],
    dest_path: Path,
    raw_root: Path,
    http_status: int = 200,
    from_cache: bool = False,
) -> FetchResult:
    """Create a FetchResult for a file already written atomically under raw_root."""
    if tier not in TIER_ENUM:
        raise ValueError(f"Invalid tier {tier!r}; expected one of {sorted(TIER_ENUM)}")
    if method not in ("GET", "POST"):
        raise ValueError(f"Invalid HTTP method {method!r}")
    if not dest_path.exists():
        raise FileNotFoundError(f"Artifact file does not exist: {dest_path}")
    content = dest_path.read_bytes()
    return FetchResult(
        artifact_id=artifact_id,
        tier=tier,
        url=url,
        method=method,
        dest_path=dest_path,
        rel_path=_relative_posix_path(dest_path, raw_root),
        sha256=sha256_bytes(content),
        byte_size=len(content),
        http_status=http_status,
        from_cache=from_cache,
    )


def _parse_retry_after(header_value: str | None) -> float | None:
    if not header_value:
        return None
    try:
        parsed = float(header_value.strip())
    except ValueError:
        return None
    if not math.isfinite(parsed):
        return None
    return max(0.0, parsed)


def _url_origin(parsed: ParseResult) -> tuple[str, str, int]:
    """Return canonical RFC 6454 HTTP(S) origin tuple (scheme, hostname, effective_port)."""
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme not in ("http", "https") or not host:
        raise ValueError(f"Cannot derive HTTP(S) origin from URL: {parsed.geturl()!r}")
    port = parsed.port
    if port is None:
        effective_port = 443 if scheme == "https" else 80
    else:
        if not (1 <= port <= 65535):
            raise ValueError(f"Invalid port {port!r} in URL: {parsed.geturl()!r}")
        effective_port = port
    return (scheme, host, effective_port)


def _assert_no_encoded_backslash_or_userinfo(url: str, raw_label: str) -> None:
    """Reject raw/iteratively-decoded backslashes, non-converged percent-encoding, and userinfo."""
    forms = [url]
    current = url
    converged = False
    for _ in range(_MAX_UNQUOTE_PASSES):
        nxt = unquote(current)
        if nxt == current:
            converged = True
            break
        forms.append(nxt)
        current = nxt
    if not converged and unquote(current) != current:
        raise ValueError(f"Excessive percent-encoding in URL: {raw_label!r}")
    if any("\\" in form for form in forms):
        raise ValueError(f"Backslash not allowed in URL: {raw_label!r}")
    parsed = urlparse(url)
    if (
        parsed.username is not None
        or parsed.password is not None
        or "@" in parsed.netloc
        or "\\" in parsed.netloc
    ):
        raise ValueError(f"Userinfo not allowed in URL: {raw_label!r}")


class PoliteHttpClient:
    """Strictly sequential (concurrency=1) HTTP client with pacing, retries, and caching."""

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        delay_seconds: float = 0.4,
        timeout_seconds: float = 30.0,
        read_timeout_seconds: float = 45.0,
        max_retries: int = 4,
        backoff_base: float = 1.0,
        max_redirects: int = DEFAULT_MAX_REDIRECTS,
        concurrency: int = 1,
        skip_existing: bool = False,
        user_agent: str = DEFAULT_USER_AGENT,
        transport: httpx.BaseTransport | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        monotonic_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if isinstance(concurrency, bool) or not isinstance(concurrency, int) or concurrency != 1:
            raise ValueError("PoliteHttpClient strictly requires concurrency=1")
        if isinstance(delay_seconds, bool) or not math.isfinite(delay_seconds) or delay_seconds < 0:
            raise ValueError("delay_seconds must be a finite number >= 0")
        if (
            isinstance(timeout_seconds, bool)
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
            or isinstance(read_timeout_seconds, bool)
            or not math.isfinite(read_timeout_seconds)
            or read_timeout_seconds <= 0
        ):
            raise ValueError(
                "timeout_seconds and read_timeout_seconds must be finite numbers > 0"
            )
        if isinstance(max_retries, bool) or not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be an integer >= 0")
        if isinstance(backoff_base, bool) or not math.isfinite(backoff_base) or backoff_base < 0:
            raise ValueError("backoff_base must be a finite number >= 0")
        if (
            isinstance(max_redirects, bool)
            or not isinstance(max_redirects, int)
            or max_redirects < 0
        ):
            raise ValueError("max_redirects must be an integer >= 0")
        if not isinstance(base_url, str) or not base_url.strip():
            raise ValueError("base_url must be a non-empty http:// or https:// URL")
        if any(ord(c) < 0x20 or ord(c) == 0x7F for c in base_url):
            raise ValueError(f"Control character not allowed in base_url: {base_url!r}")
        base_clean = base_url.strip()
        parsed_base = urlparse(base_clean)
        if (
            parsed_base.scheme.lower() not in ("http", "https")
            or not parsed_base.netloc
            or not parsed_base.hostname
            or not parsed_base.hostname.strip()
            or any(c.isspace() for c in parsed_base.netloc)
            or "\\" in parsed_base.netloc
        ):
            raise ValueError(
                f"base_url must use http:// or https:// with a valid host: {base_url!r}"
            )
        base_port = parsed_base.port
        if base_port is not None and not (1 <= base_port <= 65535):
            raise ValueError(f"Invalid port in base_url: {base_url!r}")
        normalized_base = f"{parsed_base.scheme.lower()}{base_clean[len(parsed_base.scheme):]}"
        try:
            httpx.URL(normalized_base)
        except httpx.InvalidURL as exc:
            raise ValueError(f"Invalid base_url {base_url!r}: {exc}") from exc

        self.base_url = normalized_base.rstrip("/")
        self.delay_seconds = delay_seconds
        self.timeout_seconds = timeout_seconds
        self.read_timeout_seconds = max(timeout_seconds, read_timeout_seconds)
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self.max_redirects = max_redirects
        self.concurrency = concurrency
        self.skip_existing = skip_existing
        self.user_agent = user_agent
        self._sleep = sleep_fn
        self._monotonic = monotonic_fn
        self._lock = threading.Lock()
        self._last_request_at: float | None = None

        self._limits = httpx.Limits(max_connections=1, max_keepalive_connections=1)
        self._timeout = httpx.Timeout(
            connect=self.timeout_seconds,
            read=self.read_timeout_seconds,
            write=self.timeout_seconds,
            pool=self.timeout_seconds,
        )
        self._client = httpx.Client(
            limits=self._limits,
            follow_redirects=False,
            headers={"User-Agent": self.user_agent},
            timeout=self._timeout,
            transport=transport,
        )

    def __enter__(self) -> PoliteHttpClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying httpx client."""
        self._client.close()

    def resolve_url(self, url: str) -> str:
        """Resolve a root-relative path against base_url, or validate an absolute http(s) URL."""
        if not isinstance(url, str):
            raise ValueError(f"URL must be a string, got {type(url).__name__}")
        if any(ord(c) < 0x20 or ord(c) == 0x7F for c in url):
            raise ValueError(f"Control character not allowed in URL: {url!r}")
        cleaned = url.strip()
        if not cleaned:
            raise ValueError("URL must not be empty")
        if cleaned.startswith("//"):
            raise ValueError(f"Protocol-relative URL is not allowed: {url!r}")
        parsed = urlparse(cleaned)
        if parsed.scheme:
            scheme = parsed.scheme.lower()
            if (
                scheme not in ("http", "https")
                or not parsed.netloc
                or not parsed.hostname
                or not parsed.hostname.strip()
                or any(c.isspace() for c in parsed.netloc)
                or "\\" in parsed.netloc
            ):
                raise ValueError(f"Unsupported or hostless URL: {url!r}")
            port = parsed.port
            if port is not None and not (1 <= port <= 65535):
                raise ValueError(f"Invalid port in URL: {url!r}")
            resolved = f"{scheme}{cleaned[len(parsed.scheme):]}"
        elif not cleaned.startswith("/"):
            resolved = f"{self.base_url}/{cleaned}"
        else:
            resolved = f"{self.base_url}{cleaned}"
        try:
            httpx.URL(resolved)
        except httpx.InvalidURL as exc:
            raise ValueError(f"Invalid URL {url!r}: {exc}") from exc
        return resolved

    def ensure_same_origin(self, url: str) -> str:
        """Resolve url and enforce exact RFC 6454 same-origin confinement against self.base_url."""
        resolved = self.resolve_url(url)
        _assert_no_encoded_backslash_or_userinfo(resolved, url)
        target_origin = _url_origin(urlparse(resolved))
        base_origin = _url_origin(urlparse(self.base_url))
        if target_origin != base_origin:
            raise ValueError(
                f"Cross-origin URL rejected (expected origin {base_origin!r}, "
                f"got {target_origin!r}): {url!r}"
            )
        return resolved

    def _validate_redirect_target(
        self,
        *,
        current_url: str,
        location: str,
        initial_origin: tuple[str, str, int],
    ) -> str:
        """Resolve and strictly validate a redirect Location against initial_origin."""
        if any(ord(c) < 0x20 or ord(c) == 0x7F for c in location):
            raise ValueError(f"Control character not allowed in redirect Location: {location!r}")
        location_clean = location.strip()
        if not location_clean:
            raise ValueError("Redirect response has empty Location header")
        _assert_no_encoded_backslash_or_userinfo(location_clean, location)
        joined = urljoin(current_url, location_clean)
        next_url = self.resolve_url(joined)
        _assert_no_encoded_backslash_or_userinfo(next_url, location)
        next_origin = _url_origin(urlparse(next_url))
        if next_origin != initial_origin:
            raise ValueError(
                f"Cross-origin redirect rejected (expected origin {initial_origin!r}, "
                f"got {next_origin!r}): {location!r}"
            )
        return next_url

    def request(
        self,
        method: Literal["GET", "POST"],
        url: str,
        *,
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Execute a serialized HTTP request with pacing, retry backoff, and safe redirects."""
        if method not in ("GET", "POST"):
            raise ValueError(f"Invalid HTTP method {method!r}; expected 'GET' or 'POST'")
        full_url = self.resolve_url(url)
        initial_origin = _url_origin(urlparse(full_url))

        current_method: Literal["GET", "POST"] = method
        current_url = full_url
        current_params = params
        current_data = data
        current_json = json_body
        current_headers = headers
        redirects_followed = 0

        with self._lock:
            while True:
                response: httpx.Response | None = None
                for attempt in range(self.max_retries + 1):
                    if (
                        attempt == 0
                        and self._last_request_at is not None
                        and self.delay_seconds > 0
                    ):
                        elapsed = self._monotonic() - self._last_request_at
                        remaining = self.delay_seconds - elapsed
                        if remaining > 0:
                            self._sleep(remaining)

                    try:
                        try:
                            response = self._client.request(
                                current_method,
                                current_url,
                                params=current_params,
                                data=current_data,
                                json=current_json,
                                headers=current_headers,
                            )
                        finally:
                            self._last_request_at = self._monotonic()
                    except RETRYABLE_EXCEPTIONS:
                        if attempt >= self.max_retries:
                            raise
                        backoff = self.backoff_base * (2**attempt)
                        self._sleep(backoff)
                        continue

                    if response.status_code in RETRYABLE_STATUS_CODES:
                        if attempt < self.max_retries:
                            backoff = self.backoff_base * (2**attempt)
                            if response.status_code == 429:
                                retry_after = _parse_retry_after(
                                    response.headers.get("Retry-After")
                                )
                                if retry_after is not None:
                                    backoff = max(retry_after, backoff)
                            self._sleep(backoff)
                            continue
                        response.raise_for_status()

                    if response.status_code >= 400:
                        response.raise_for_status()

                    break

                if response is None:
                    raise RuntimeError("Unreachable retry loop exit")

                location = response.headers.get("location")
                if response.status_code in _REDIRECT_STATUS_CODES and location is not None:
                    if redirects_followed >= self.max_redirects:
                        raise ValueError(
                            f"Exceeded maximum redirects ({self.max_redirects}) for {full_url!r}"
                        )
                    next_url = self._validate_redirect_target(
                        current_url=current_url,
                        location=location,
                        initial_origin=initial_origin,
                    )
                    redirects_followed += 1
                    current_url = next_url
                    current_params = None
                    if response.status_code == 303 or (
                        response.status_code in (301, 302) and current_method == "POST"
                    ):
                        current_method = "GET"
                        current_data = None
                        current_json = None
                        if current_headers is not None:
                            current_headers = {
                                k: v
                                for k, v in current_headers.items()
                                if k.lower() not in ("content-type", "content-length")
                            }
                    continue

                return response

    def fetch_to_file(
        self,
        *,
        artifact_id: str,
        tier: str,
        url: str,
        dest_path: Path,
        raw_root: Path,
        method: Literal["GET", "POST"] = "GET",
        params: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        allow_empty: bool = False,
        force_refresh: bool = False,
    ) -> FetchResult:
        """Fetch an HTTP resource atomically to dest_path, reusing cache if skip_existing."""
        if tier not in TIER_ENUM:
            raise ValueError(f"Invalid tier {tier!r}; expected one of {sorted(TIER_ENUM)}")
        if method not in ("GET", "POST"):
            raise ValueError(f"Invalid HTTP method {method!r}")

        full_url = self.resolve_url(url)
        rel_path = _relative_posix_path(dest_path, raw_root)

        if (
            self.skip_existing
            and not force_refresh
            and dest_path.exists()
            and (allow_empty or dest_path.stat().st_size > 0)
        ):
            cached = dest_path.read_bytes()
            return FetchResult(
                artifact_id=artifact_id,
                tier=tier,
                url=full_url,
                method=method,
                dest_path=dest_path,
                rel_path=rel_path,
                sha256=sha256_bytes(cached),
                byte_size=len(cached),
                http_status=200,
                from_cache=True,
            )

        response = self.request(
            method,
            full_url,
            params=params,
            data=data,
            json_body=json_body,
            headers=headers,
        )
        content = response.content
        if not allow_empty and len(content) == 0:
            raise ValueError(
                f"Empty HTTP response body (HTTP {response.status_code}) "
                f"for artifact {artifact_id!r} ({method} {full_url})"
            )

        atomic_write_bytes(dest_path, content)
        return FetchResult(
            artifact_id=artifact_id,
            tier=tier,
            url=full_url,
            method=method,
            dest_path=dest_path,
            rel_path=rel_path,
            sha256=sha256_bytes(content),
            byte_size=len(content),
            http_status=response.status_code,
            from_cache=False,
        )


def write_raw_manifest(
    raw_dir: Path,
    artifacts: list[FetchResult],
    *,
    source_base_url: str = DEFAULT_BASE_URL,
    concurrency: int = 1,
    extracted_at: str | None = None,
) -> Path:
    """Write data/raw/manifest.json conforming strictly to PROJECT.md § Interface Contracts."""
    if isinstance(concurrency, bool) or not isinstance(concurrency, int) or concurrency != 1:
        raise ValueError("Manifest concurrency must be 1")

    seen_ids: set[str] = set()
    for art in artifacts:
        if art.artifact_id in seen_ids:
            raise ValueError(f"Duplicate artifact id in manifest: {art.artifact_id!r}")
        if art.tier not in TIER_ENUM:
            raise ValueError(f"Invalid tier {art.tier!r} for artifact {art.artifact_id!r}")
        if art.rel_path.startswith("/") or ".." in Path(art.rel_path).parts:
            raise ValueError(f"Invalid relative path {art.rel_path!r} for {art.artifact_id!r}")
        seen_ids.add(art.artifact_id)

    sorted_artifacts = sorted(artifacts, key=lambda a: (a.tier, a.artifact_id))
    timestamp = extracted_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    manifest_payload = {
        "extracted_at": timestamp,
        "source_base_url": source_base_url.rstrip("/"),
        "concurrency": concurrency,
        "artifacts": [a.to_manifest_entry() for a in sorted_artifacts],
    }

    manifest_path = raw_dir / "manifest.json"
    atomic_write_json(manifest_path, manifest_payload)
    return manifest_path
