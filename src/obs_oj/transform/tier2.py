"""Tier 2 structured legal registries and victim-support directory builders (F08, F09)."""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import pyarrow as pa
from bs4 import BeautifulSoup

from obs_oj.extract.tier2_bj import BJ_LIBRARIES, resolve_bj_attachment_url
from obs_oj.extract.tier2_dlp import (
    parse_dlp_folders_config,
    parse_dlp_grid_html,
    parse_dlp_sitemap,
)
from obs_oj.extract.tier2_jurisprudencia import parse_jurisprudencia_html
from obs_oj.extract.tier2_ninja_tables import NINJA_TABLES
from obs_oj.http import validate_safe_remote_id
from obs_oj.transform.classifications import map_materia, map_sistema_ddhh
from obs_oj.transform.crosswalks import CrosswalkMaps
from obs_oj.transform.io import ReferenceData, WrittenTableMeta, write_csv_and_parquet
from obs_oj.transform.reconcile import ReconciliationContext
from obs_oj.transform.text import SPAM_REGEX, clean_text, clean_text_with_stats, strip_accents

# ---------------------------------------------------------------------------
# Explicit PyArrow Schemas for all 5 Tier 2 Registries
# ---------------------------------------------------------------------------

BIBLIOTECA_JURIDICA_SCHEMA = pa.schema(
    [
        ("record_id", pa.string()),
        ("biblioteca", pa.string()),
        ("id_biblioteca", pa.string()),
        ("subcategoria", pa.string()),
        ("titulo", pa.string()),
        ("tipo_norma", pa.string()),
        ("tema", pa.string()),
        ("tema_code", pa.string()),
        ("subtema", pa.string()),
        ("sistema_ddhh", pa.string()),
        ("sistema_ddhh_code", pa.string()),
        ("comite", pa.string()),
        ("comite_code", pa.string()),
        ("pais", pa.string()),
        ("tribunal", pa.string()),
        ("organo", pa.string()),
        ("nro_sentencia", pa.string()),
        ("fecha", pa.string()),
        ("anio", pa.int64()),
        ("resumen", pa.string()),
        ("texto_extracto", pa.string()),
        ("pdf_url", pa.string()),
        ("pdf_urls_all", pa.string()),
        ("pdf_count", pa.int64()),
        ("archivo_nombre", pa.string()),
    ]
)

CONCURSO_SENTENCIAS_SCHEMA = pa.schema(
    [
        ("id_sentencia", pa.string()),
        ("anio", pa.int64()),
        ("fecha_envio", pa.string()),
        ("estado", pa.string()),
        ("materia", pa.string()),
        ("materia_code", pa.string()),
        ("tipo_resolucion_raw", pa.string()),
        ("tipo_resolucion", pa.string()),
        ("titulo", pa.string()),
        ("descriptores", pa.string()),
        ("dictada", pa.string()),
        ("autoridades", pa.string()),
        ("resumen", pa.string()),
        ("hechos", pa.string()),
        ("analisis", pa.string()),
        ("decision_resumen", pa.string()),
        ("pdf_url", pa.string()),
        ("archivo_nombre", pa.string()),
    ]
)

JURISPRUDENCIA_TSJ_TCP_SCHEMA = pa.schema(
    [
        ("institucion", pa.string()),
        ("institucion_code", pa.string()),
        ("coleccion", pa.string()),
        ("anio", pa.int64()),
        ("departamento_raw", pa.string()),
        ("departamento", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("sala", pa.string()),
        ("codigo_resolucion", pa.string()),
        ("archivo_nombre", pa.string()),
        ("tamano_etiqueta", pa.string()),
        ("pdf_url", pa.string()),
    ]
)

PUBLICACIONES_DLP_SCHEMA = pa.schema(
    [
        ("wp_post_id", pa.string()),
        ("slug", pa.string()),
        ("titulo", pa.string()),
        ("categoria_id", pa.string()),
        ("categoria", pa.string()),
        ("resumen", pa.string()),
        ("autor", pa.string()),
        ("tamano_etiqueta", pa.string()),
        ("descargas", pa.int64()),
        ("mime_type", pa.string()),
        ("archivo_nombre", pa.string()),
        ("file_url", pa.string()),
        ("document_url", pa.string()),
        ("thumbnail_url", pa.string()),
    ]
)

DIRECTORIO_ATENCION_SCHEMA = pa.schema(
    [
        ("oficina_id", pa.string()),
        ("table_id", pa.int64()),
        ("institucion", pa.string()),
        ("institucion_code", pa.string()),
        ("tipo_registro", pa.string()),
        ("nombre_oficina_raw", pa.string()),
        ("nombre_oficina", pa.string()),
        ("departamento", pa.string()),
        ("codigo_ine_departamento", pa.string()),
        ("municipio_raw", pa.string()),
        ("codigo_ine_municipio", pa.string()),
        ("direccion", pa.string()),
        ("telefono", pa.string()),
        ("whatsapp_url", pa.string()),
        ("google_maps_url", pa.string()),
        ("lat", pa.float64()),
        ("lon", pa.float64()),
    ]
)

# Google Maps coordinate regexes (ordered by specificity; !1d is lon, !2d is lat!)
_GMAPS_3D_4D_RE = re.compile(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)")
_GMAPS_1D_2D_RE = re.compile(r"!1d(-?\d+\.\d+)!2d(-?\d+\.\d+)")
_GMAPS_AT_RE = re.compile(r"@(-?\d+\.\d+),(-?\d+\.\d+)")
_GMAPS_QUERY_RE = re.compile(r"[?&](?:q|ll|query)=(-?\d+\.\d+),(-?\d+\.\d+)")
_URI_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_GMAPS_TRUNCATED_DATA_RE = re.compile(r"^0x[0-9a-fA-F]+![0-9A-Za-z.!_?=&+-]+$")

# Bolivia geographic bounding box
_BO_LAT_MIN, _BO_LAT_MAX = -23.5, -9.5
_BO_LON_MIN, _BO_LON_MAX = -70.0, -57.0


_OBS_ALLOWED_HOSTS: frozenset[str] = frozenset({"obs.organojudicial.gob.bo"})
_WHATSAPP_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "api.whatsapp.com",
        "wa.me",
        "whatsapp.com",
        "www.whatsapp.com",
        "chat.whatsapp.com",
    }
)
_GMAPS_ALLOWED_HOSTS: frozenset[str] = frozenset(
    {
        "www.google.com",
        "google.com",
        "maps.google.com",
        "www.google.com.bo",
        "google.com.bo",
        "maps.app.goo.gl",
        "goo.gl",
    }
)


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ValueError(f"Malformed JSON in {path}: {exc}") from exc


_MAX_UNQUOTE_PASSES = 5
_PATH_SEP_RE = re.compile(r"[/\\]")


def _iter_unquote_passes(
    value: str, max_passes: int = _MAX_UNQUOTE_PASSES
) -> tuple[list[str], bool]:
    """Return progressive percent-decoded forms up to max_passes and convergence flag."""
    forms = [value]
    current = value
    for _ in range(max_passes):
        nxt = unquote(current)
        if nxt == current:
            return forms, True
        forms.append(nxt)
        current = nxt
    return forms, unquote(current) == current


def _has_dot_segment(path: str) -> bool:
    """Return True if a URL path (raw or iteratively decoded) has '.'/'..' or fails to converge."""
    if not path:
        return False
    forms, converged = _iter_unquote_passes(path)
    if not converged:
        return True
    for candidate in forms:
        parts = _PATH_SEP_RE.split(candidate)
        if ".." in parts or "." in parts:
            return True
    return False


def _sanitize_allowed_url(
    raw_url: str,
    *,
    allowed_hosts: frozenset[str],
    reject_dot_segments: bool = True,
) -> str:
    """Sanitize and validate an HTTP(S) URL against an explicit host allowlist."""
    cleaned = clean_text(raw_url, prevent_formula=True)
    if not cleaned:
        return ""
    if any(ch.isspace() for ch in cleaned):
        return ""
    url_forms, url_converged = _iter_unquote_passes(cleaned)
    if not url_converged or any("\\" in form for form in url_forms):
        return ""
    try:
        parsed = urlparse(cleaned)
    except ValueError:
        return ""
    if (
        parsed.username is not None
        or parsed.password is not None
        or "@" in parsed.netloc
        or "\\" in parsed.netloc
    ):
        return ""
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme not in ("http", "https") or not host or host not in allowed_hosts:
        return ""
    try:
        port = parsed.port
    except ValueError:
        return ""
    if port is not None and not (1 <= port <= 65535):
        return ""
    if reject_dot_segments and _has_dot_segment(parsed.path):
        return ""
    if not cleaned.startswith(f"{scheme}:"):
        cleaned = f"{scheme}{cleaned[len(scheme):]}"
    return cleaned


def _normalize_relative_attachment_path(raw_path: str) -> str:
    """Strip leading dot-segments and normalize plain POSIX path segments for attachment URLs."""
    cleaned = raw_path.strip()
    if not cleaned:
        return ""
    forms, converged = _iter_unquote_passes(cleaned)
    if not converged or any("\\" in form for form in forms):
        return ""
    for decoded in forms[1:]:
        parts = _PATH_SEP_RE.split(decoded)
        if ".." in parts or "." in parts:
            return ""
    while cleaned.startswith(("../", "./", "/")):
        if cleaned.startswith("../"):
            cleaned = cleaned[3:]
        elif cleaned.startswith("./"):
            cleaned = cleaned[2:]
        else:
            cleaned = cleaned[1:]
    if not cleaned:
        return ""
    norm = posixpath.normpath("/" + cleaned).lstrip("/")
    return "" if norm == "." else norm


def _resolve_and_sanitize_obs_attachment(url_ctx: str, archivo: str) -> str:
    """Resolve and strictly validate a relative or OBS-hosted attachment URL."""
    raw_archivo = clean_text(archivo, prevent_formula=False)
    if not raw_archivo:
        return ""
    try:
        parsed_arch = urlparse(raw_archivo)
    except ValueError:
        return ""
    if parsed_arch.scheme or raw_archivo.startswith("//"):
        return _sanitize_allowed_url(raw_archivo, allowed_hosts=_OBS_ALLOWED_HOSTS)
    norm_archivo = _normalize_relative_attachment_path(raw_archivo)
    if not norm_archivo:
        return ""
    raw_ctx = clean_text(url_ctx, prevent_formula=False)
    if raw_ctx:
        try:
            parsed_ctx = urlparse(raw_ctx)
        except ValueError:
            return ""
        if parsed_ctx.scheme or raw_ctx.startswith("//"):
            safe_ctx = _sanitize_allowed_url(raw_ctx, allowed_hosts=_OBS_ALLOWED_HOSTS)
            if not safe_ctx:
                return ""
            candidate = f"{safe_ctx.rstrip('/')}/{norm_archivo}"
            return _sanitize_allowed_url(candidate, allowed_hosts=_OBS_ALLOWED_HOSTS)
        norm_ctx = _normalize_relative_attachment_path(raw_ctx)
    else:
        norm_ctx = ""
    resolved = resolve_bj_attachment_url(norm_ctx, norm_archivo)
    return _sanitize_allowed_url(resolved, allowed_hosts=_OBS_ALLOWED_HOSTS)


def _iter_bj_leaves(node: Any) -> Iterator[dict[str, Any]]:
    """Yield every dict containing 'id_biblioteca' inside a Biblioteca Jurídica subcategory tree."""
    if isinstance(node, dict):
        if "id_biblioteca" in node:
            yield node
        else:
            for val in node.values():
                yield from _iter_bj_leaves(val)
    elif isinstance(node, list):
        for item in node:
            yield from _iter_bj_leaves(item)


def _parse_bj_attachments(raw_archivos: Any, url_ctx: str) -> tuple[str, str, int, str]:
    """Return (primary_pdf_url, pipe_joined_all_urls, count, primary_filename)."""
    items: list[dict[str, Any]] = []
    if isinstance(raw_archivos, list):
        items = [x for x in raw_archivos if isinstance(x, dict)]
    elif isinstance(raw_archivos, str):
        s = raw_archivos.strip()
        if s and s != "[]":
            try:
                parsed = json.loads(s)
                if isinstance(parsed, list):
                    items = [x for x in parsed if isinstance(x, dict)]
            except json.JSONDecodeError:
                items = []

    urls: list[str] = []
    primary_name = ""
    for item in items:
        archivo = str(item.get("archivo") or "").strip()
        if not archivo:
            continue
        resolved = _resolve_and_sanitize_obs_attachment(url_ctx, archivo)
        if not resolved:
            continue
        urls.append(resolved)
        if not primary_name:
            primary_name = clean_text(item.get("nombre") or Path(urlparse(resolved).path).name)

    primary_url = urls[0] if urls else ""
    all_urls = "|".join(urls)
    return primary_url, all_urls, len(urls), primary_name


# ---------------------------------------------------------------------------
# 1. Biblioteca Jurídica (1,250 rows)
# ---------------------------------------------------------------------------


def build_biblioteca_juridica(
    raw_dir: Path,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build biblioteca_juridica.csv (exact 1,250 rows across 4 libraries + 51 details)."""
    bj_dir = raw_dir / "tier2_bj"
    details_dir = bj_dir / "details"

    # Preload 51 jurisprudencia_relevante details
    details_by_id: dict[str, dict[str, Any]] = {}
    if details_dir.exists():
        for p in sorted(details_dir.glob("jurisprudencia_relevante_*.json")):
            detail_id = p.stem.removeprefix("jurisprudencia_relevante_")
            detail_payload = _load_json(p)
            if not isinstance(detail_payload, dict):
                raise ValueError(
                    f"Expected JSON object in Biblioteca Jurídica detail {p}, "
                    f"got {type(detail_payload).__name__}"
                )
            raw_detail_data = detail_payload.get("data")
            if raw_detail_data is not None and not isinstance(raw_detail_data, dict):
                raise ValueError(
                    f"Expected JSON object for 'data' in Biblioteca Jurídica detail {p}, "
                    f"got {type(raw_detail_data).__name__}"
                )
            details_by_id[detail_id] = detail_payload

    rows: list[dict[str, Any]] = []
    lib_counts: dict[str, int] = {}
    ipi_total = 0
    formula_total = 0

    for lib in BJ_LIBRARIES:
        payload = _load_json(bj_dir / f"contents_{lib}.json")
        if not isinstance(payload, dict):
            raise ValueError(f"Expected JSON object in contents_{lib}.json")
        data_complete = payload.get("data_complete", {})
        if not isinstance(data_complete, dict):
            raise ValueError(f"Malformed data_complete in contents_{lib}.json")
        count_lib = 0

        for subcat_key, sub_obj in data_complete.items():
            if not isinstance(sub_obj, dict):
                continue
            url_ctx = str(sub_obj.get("url_archivos_ctx") or "")
            subcat_clean = clean_text(subcat_key)

            for rec in _iter_bj_leaves(sub_obj.get("data")):
                id_bib = clean_text(rec["id_biblioteca"])
                record_id = f"{lib}:{id_bib}"

                # Merge detail fields for jurisprudencia_relevante
                detail_data: dict[str, Any] = {}
                if lib == "jurisprudencia_relevante" and id_bib in details_by_id:
                    raw_detail = details_by_id[id_bib].get("data")
                    if raw_detail is None:
                        detail_data = {}
                    elif isinstance(raw_detail, dict):
                        detail_data = raw_detail
                    else:
                        raise ValueError(
                            f"Expected JSON object for 'data' in Biblioteca Jurídica detail "
                            f"{id_bib!r}, got {type(raw_detail).__name__}"
                        )

                def _clean(val: Any, *, html: bool = False) -> str:
                    nonlocal ipi_total, formula_total
                    cleaned, ipi_n, form_n = clean_text_with_stats(
                        val, strip_html=html, prevent_formula=True
                    )
                    ipi_total += ipi_n
                    formula_total += form_n
                    return cleaned

                titulo = _clean(rec.get("titulo") or "")
                tipo_raw = _clean(rec.get("tipo") or "")
                if strip_accents(tipo_raw) == "especifica":
                    tipo_raw = "Específica"
                tema = _clean(rec.get("tema") or "")
                subtema = _clean(rec.get("subtema") or "")
                sistema = _clean(rec.get("nombre_sistema") or "")
                comite = _clean(rec.get("comite") or "")
                pais = _clean(rec.get("nombre_pais") or "")
                tribunal = _clean(rec.get("nombre_tribunal") or "")
                organo = _clean(rec.get("organo") or "")
                nro_sentencia = _clean(rec.get("nro_sentencia") or "")
                fecha = _clean(rec.get("fecha") or "")
                resumen = _clean(rec.get("resumen") or "", html=True)

                # Extract anio (from recomendaciones.anio or fecha YYYY-MM-DD; '0' -> None)
                anio: int | None = None
                raw_anio = str(rec.get("anio") or "").strip()
                if raw_anio.isdigit() and int(raw_anio) > 0:
                    anio = int(raw_anio)
                elif len(fecha) >= 4 and fecha[:4].isdigit() and int(fecha[:4]) > 0:
                    anio = int(fecha[:4])

                # Build clean texto_extracto
                if lib == "recomendaciones":
                    texto_extracto = _clean(rec.get("texto") or "", html=True)
                    if not titulo:
                        titulo = f"{comite} - {tema}" if comite and tema else (tema or comite)
                elif lib == "jurisprudencia_relevante":
                    parts = []
                    for field_label, key in (
                        ("Sentencia", "sentencia"),
                        ("Razonamiento", "razonamiento"),
                        ("Decisión", "decision"),
                    ):
                        piece = _clean(detail_data.get(key) or "", html=True)
                        if piece:
                            parts.append(f"{field_label}: {piece}")
                    texto_extracto = " | ".join(parts)
                else:
                    texto_extracto = ""

                pdf_url, pdf_urls_all, pdf_count, archivo_nombre = _parse_bj_attachments(
                    rec.get("archivos"), url_ctx
                )

                rows.append(
                    {
                        "record_id": record_id,
                        "biblioteca": lib,
                        "id_biblioteca": id_bib,
                        "subcategoria": subcat_clean,
                        "titulo": titulo,
                        "tipo_norma": tipo_raw,
                        "tema": tema,
                        "tema_code": map_materia(tema),
                        "subtema": subtema,
                        "sistema_ddhh": sistema,
                        "sistema_ddhh_code": map_sistema_ddhh(sistema),
                        "comite": comite,
                        "comite_code": map_sistema_ddhh(comite),
                        "pais": pais,
                        "tribunal": tribunal,
                        "organo": organo,
                        "nro_sentencia": nro_sentencia,
                        "fecha": fecha,
                        "anio": anio,
                        "resumen": resumen,
                        "texto_extracto": texto_extracto,
                        "pdf_url": pdf_url,
                        "pdf_urls_all": pdf_urls_all,
                        "pdf_count": pdf_count,
                        "archivo_nombre": archivo_nombre,
                    }
                )
                count_lib += 1

        lib_counts[lib] = count_lib

    # Strict integrity checks
    expected = {
        "normas": 439,
        "jurisprudencia": 690,
        "jurisprudencia_relevante": 51,
        "recomendaciones": 70,
    }
    if lib_counts != expected or len(rows) != 1250:
        raise ValueError(f"BJ counts mismatch: {lib_counts} (total={len(rows)})")
    if len({r["record_id"] for r in rows}) != 1250:
        raise ValueError("Duplicate record_id detected in biblioteca_juridica")

    ctx.bj_ipi_chars_stripped = ipi_total
    ctx.bj_formula_prefixes_sanitized = formula_total
    ctx.tier2_summary["biblioteca_juridica"] = {
        "total": len(rows),
        **lib_counts,
        "with_pdf_url": sum(1 for r in rows if r["pdf_url"]),
        "ipi_chars_stripped": ipi_total,
        "formula_prefixes_sanitized": formula_total,
    }

    rows.sort(
        key=lambda r: (
            r["biblioteca"],
            int(r["id_biblioteca"]) if r["id_biblioteca"].isdigit() else 0,
            r["id_biblioteca"],
        )
    )
    return rows


# ---------------------------------------------------------------------------
# 2. Concurso de Sentencias (38 rows)
# ---------------------------------------------------------------------------


def _normalize_tipo_resolucion(raw: str) -> str:
    cleaned = clean_text(raw)
    collapsed_letters = re.sub(r"\s+", "", cleaned).lower()
    if collapsed_letters == "autointerlocutorio":
        return "Auto Interlocutorio"
    return cleaned


def build_concurso_sentencias(
    raw_dir: Path,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build concurso_sentencias.csv (exact 38 rows merging summary + detail JSONs)."""
    sent_dir = raw_dir / "tier2_sentencias"
    details_dir = sent_dir / "details"
    expected_details_dir = details_dir.resolve()
    summary_payload = _load_json(sent_dir / "contents_sentencias.json")
    if not isinstance(summary_payload, dict) or not isinstance(summary_payload.get("data"), list):
        raise ValueError("Malformed contents_sentencias.json: missing data list")
    summary_data: list[Any] = summary_payload["data"]

    rows: list[dict[str, Any]] = []
    anio_zero_ids: list[str] = []

    for rec in summary_data:
        if not isinstance(rec, dict) or "id_sentencia" not in rec:
            raise ValueError(f"Malformed record in contents_sentencias.json: {rec!r}")
        sid = validate_safe_remote_id(clean_text(rec["id_sentencia"]), "id_sentencia")
        detail_path = details_dir / f"sentencia_{sid}.json"
        if detail_path.resolve().parent != expected_details_dir:
            raise ValueError(f"Sentencia detail path escapes target directory: {detail_path}")
        if detail_path.exists():
            detail_payload = _load_json(detail_path)
            if not isinstance(detail_payload, dict) or not isinstance(
                detail_payload.get("data"), dict
            ):
                raise ValueError(f"Malformed sentencia detail JSON: {detail_path}")
            detail: dict[str, Any] = detail_payload["data"]
        else:
            detail = {}

        raw_anio = str(rec.get("anio") or "").strip()
        if raw_anio.isdigit() and int(raw_anio) > 0:
            anio: int | None = int(raw_anio)
        else:
            anio = None
            anio_zero_ids.append(sid)

        materia = clean_text(rec.get("materia") or "")
        tipo_raw = clean_text(rec.get("tipo") or "")
        tipo_norm = _normalize_tipo_resolucion(tipo_raw)

        # Resolve PDF URL from detail['archivos'] (parsed list with archivoUrl) or summary fallback
        pdf_url = ""
        archivo_nombre = ""
        detail_archivos = detail.get("archivos")
        if isinstance(detail_archivos, list) and detail_archivos:
            first = detail_archivos[0]
            if isinstance(first, dict):
                raw_url = str(first.get("archivoUrl") or "").strip()
                if raw_url:
                    pdf_url = _resolve_and_sanitize_obs_attachment("", raw_url)
                archivo_nombre = clean_text(
                    first.get("nombre") or (Path(urlparse(pdf_url).path).name if pdf_url else "")
                )
        if not pdf_url:
            raw_sum_arch = rec.get("archivos")
            if isinstance(raw_sum_arch, str) and raw_sum_arch.strip() not in ("", "[]"):
                try:
                    parsed = json.loads(raw_sum_arch)
                    if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                        arch = str(parsed[0].get("archivo") or "").strip()
                        if arch:
                            pdf_url = _resolve_and_sanitize_obs_attachment(
                                "../wp-content/anexos/archivos/sentencia/", arch
                            )
                            if pdf_url:
                                archivo_nombre = clean_text(
                                    parsed[0].get("nombre") or Path(urlparse(pdf_url).path).name
                                )
                except json.JSONDecodeError:
                    pass

        rows.append(
            {
                "id_sentencia": sid,
                "anio": anio,
                "fecha_envio": clean_text(rec.get("fechayhora_enviado") or ""),
                "estado": clean_text(rec.get("estado_contenido") or ""),
                "materia": materia,
                "materia_code": map_materia(materia),
                "tipo_resolucion_raw": tipo_raw,
                "tipo_resolucion": tipo_norm,
                "titulo": clean_text(rec.get("titulo") or "", strip_html=True),
                "descriptores": clean_text(rec.get("descriptores") or "", strip_html=True),
                "dictada": clean_text(rec.get("dictada") or "", strip_html=True),
                "autoridades": clean_text(rec.get("autoridades") or "", strip_html=True),
                "resumen": clean_text(rec.get("resumen") or "", strip_html=True),
                "hechos": clean_text(detail.get("hechos") or "", strip_html=True),
                "analisis": clean_text(detail.get("analisis") or "", strip_html=True),
                "decision_resumen": clean_text(detail.get("proceso4") or "", strip_html=True),
                "pdf_url": pdf_url,
                "archivo_nombre": archivo_nombre,
            }
        )

    if len(rows) != 38:
        raise ValueError(f"Expected 38 concurso_sentencias rows, got {len(rows)}")
    with_pdf = sum(1 for r in rows if r["pdf_url"])
    if with_pdf != 37:
        raise ValueError(f"Expected 37/38 concurso_sentencias PDF URLs, got {with_pdf}")
    for r in rows:
        if r["pdf_url"] and ("/../" in r["pdf_url"] or "/./" in r["pdf_url"]):
            raise ValueError(f"Malformed dot-segment in pdf_url: {r['pdf_url']!r}")

    ctx.tier2_summary["concurso_sentencias"] = {
        "total": len(rows),
        "with_pdf_url": with_pdf,
        "anio_zero_records": anio_zero_ids,
    }

    rows.sort(
        key=lambda r: (
            int(r["id_sentencia"]) if r["id_sentencia"].isdigit() else 0,
            r["id_sentencia"],
        )
    )
    return rows


# ---------------------------------------------------------------------------
# 3. Jurisprudencia TSJ/TCP Index (1,238 rows)
# ---------------------------------------------------------------------------


def build_jurisprudencia_tsj_tcp(
    raw_dir: Path,
    ref: ReferenceData,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build jurisprudencia_tsj_tcp.csv (1,238 unique PDFs: 105 TSJ + 1,133 TCP)."""
    html_text = (raw_dir / "tier2_jurisprudencia_pdf_index" / "jurisprudencia_2.html").read_text(
        encoding="utf-8"
    )
    entries = parse_jurisprudencia_html(html_text)

    inst_code_map = {
        "TSJ": "INST_TSJ",
        "TCP": "INST_TCP",
        "Tribunal Supremo de Justicia": "INST_TSJ",
        "Tribunal Constitucional Plurinacional": "INST_TCP",
    }

    rows: list[dict[str, Any]] = []
    tsj_count = 0
    tcp_count = 0

    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Malformed non-object entry in jurisprudencia_2.html")
        inst = clean_text(entry.get("institution") or "")
        if inst not in inst_code_map:
            raise ValueError(f"Unmapped institution in jurisprudencia_tsj_tcp: {inst!r}")
        inst_code = inst_code_map[inst]
        if inst_code == "INST_TSJ":
            tsj_count += 1
        elif inst_code == "INST_TCP":
            tcp_count += 1
        dept_raw = clean_text(entry.get("department") or "")
        dept_code = ref.resolve_department(dept_raw)
        if not dept_code:
            raise ValueError(f"Unmapped dept in jurisprudencia_tsj_tcp: {dept_raw!r}")
        try:
            anio_val = int(entry["year"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid year in jurisprudencia_tsj_tcp: {entry.get('year')!r}"
            ) from exc
        rows.append(
            {
                "institucion": inst,
                "institucion_code": inst_code,
                "coleccion": clean_text(entry.get("collection") or ""),
                "anio": anio_val,
                "departamento_raw": dept_raw,
                "departamento": ref.dept_by_code[dept_code],
                "codigo_ine_departamento": dept_code,
                "sala": clean_text(entry.get("sala") or ""),
                "codigo_resolucion": clean_text(entry.get("resolution_code") or ""),
                "archivo_nombre": clean_text(entry.get("filename") or ""),
                "tamano_etiqueta": clean_text(entry.get("file_size_label") or ""),
                "pdf_url": _sanitize_allowed_url(
                    str(entry.get("pdf_url") or ""), allowed_hosts=_OBS_ALLOWED_HOSTS
                ),
            }
        )

    if len(rows) != 1238 or tsj_count != 105 or tcp_count != 1133:
        raise ValueError(
            f"Jurisprudencia counts mismatch: total={len(rows)}, tsj={tsj_count}, tcp={tcp_count}"
        )

    ctx.tier2_summary["jurisprudencia_tsj_tcp"] = {
        "total": len(rows),
        "tsj": tsj_count,
        "tcp": tcp_count,
    }

    rows.sort(
        key=lambda r: (
            r["institucion"],
            r["anio"],
            r["codigo_ine_departamento"],
            r["sala"],
            r["codigo_resolucion"],
        )
    )
    return rows


# ---------------------------------------------------------------------------
# 4. Publicaciones DLP (228 rows, strictly spam-isolated)
# ---------------------------------------------------------------------------


def _extract_self_linked_enrichment(html_text: str) -> tuple[str, str, int]:
    """Strictly parse ONLY .entry-content a[href$='.pdf'] on obs.organojudicial.gob.bo
    uploads and Autor: inside .dlp-document-info, plus count skipped casino spam matches.
    """
    spam_hits = len(SPAM_REGEX.findall(html_text))
    soup = BeautifulSoup(html_text, "lxml")

    recovered_pdf = ""
    entry_content = soup.select_one(".entry-content")
    if entry_content is not None:
        for a in entry_content.select('a[href$=".pdf"], a[href$=".PDF"]'):
            href = (a.get("href") or "").strip()
            safe_href = _sanitize_allowed_url(href, allowed_hosts=_OBS_ALLOWED_HOSTS)
            if safe_href and urlparse(safe_href).path.startswith("/wp-content/uploads/"):
                recovered_pdf = safe_href
                break

    autor = ""
    info_block = soup.select_one(".dlp-document-info")
    if info_block is not None:
        info_text = clean_text(info_block.get_text(" ", strip=True))
        m = re.search(
            r"Autor(?:es)?\s*:\s*([^|]+?)(?:\s+(?:Fecha|Categor|Etiqueta|Descargas?)|$)",
            info_text,
            re.IGNORECASE,
        )
        if m:
            autor = clean_text(m.group(1))

    return recovered_pdf, autor, spam_hits


def build_publicaciones_dlp(
    raw_dir: Path,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build publicaciones_dlp.csv (exact 228 rows, 228/228 sitemap parity, zero spam)."""
    dlp_dir = raw_dir / "tier2_dlp"
    sitemap_urls = set(
        parse_dlp_sitemap((dlp_dir / "sitemap_dlp_document.xml").read_text(encoding="utf-8"))
    )
    pub_html = (dlp_dir / "publicaciones.html").read_text(encoding="utf-8")
    spam_blocks = len(SPAM_REGEX.findall(pub_html))

    _nonce, folders = parse_dlp_folders_config(pub_html)
    cat_names_by_id: dict[str, str] = {
        str(folder.category_id): clean_text(folder.name) for folder in folders
    }

    # Parse all 4 leaf category AJAX payloads
    records_by_slug: dict[str, dict[str, Any]] = {}
    for cat_path in sorted(dlp_dir.glob("category_*.json")):
        cat_id = cat_path.stem.removeprefix("category_")
        cat_name = cat_names_by_id.get(cat_id, f"category_{cat_id}")
        payload = _load_json(cat_path)
        if not isinstance(payload, dict):
            raise ValueError(f"Expected JSON object in DLP category file: {cat_path}")
        grid_html = payload.get("html", "")
        cards = parse_dlp_grid_html(str(grid_html), category_id=cat_id, category_name=cat_name)
        for card in cards:
            slug = clean_text(card["slug"])
            if slug in records_by_slug:
                raise ValueError(f"Duplicate DLP slug across categories: {slug!r}")
            records_by_slug[slug] = card

    # Enrich from the 5 self_linked/<slug>.html pages (strict selector isolation!)
    self_linked_dir = dlp_dir / "self_linked"
    recovered_pdf_count = 0
    self_linked_meta: dict[str, tuple[str, str]] = {}
    if self_linked_dir.exists():
        for html_path in sorted(self_linked_dir.glob("*.html")):
            slug = html_path.stem
            rec_pdf, autor, hits = _extract_self_linked_enrichment(
                html_path.read_text(encoding="utf-8")
            )
            spam_blocks += hits
            self_linked_meta[slug] = (rec_pdf, autor)
            if rec_pdf:
                recovered_pdf_count += 1

    rows: list[dict[str, Any]] = []
    for slug, card in sorted(records_by_slug.items()):
        file_url = _sanitize_allowed_url(
            str(card.get("file_url") or ""), allowed_hosts=_OBS_ALLOWED_HOSTS
        )
        file_name = clean_text(card.get("file_name") or "")
        mime_type = clean_text(card.get("mime_type") or "")
        autor = ""

        if slug in self_linked_meta:
            rec_pdf, autor = self_linked_meta[slug]
            if rec_pdf:
                file_url = _sanitize_allowed_url(rec_pdf, allowed_hosts=_OBS_ALLOWED_HOSTS)
                file_name = clean_text(Path(urlparse(file_url).path).name) if file_url else ""
                mime_type = "application/pdf"

        raw_dl = str(card.get("download_count") or "0").strip()
        descargas = int(raw_dl) if raw_dl.isdigit() else 0

        rows.append(
            {
                "wp_post_id": clean_text(card["wp_post_id"]),
                "slug": slug,
                "titulo": clean_text(card["title"]),
                "categoria_id": clean_text(card["category_id"]),
                "categoria": clean_text(card["category_name"]),
                "resumen": clean_text(card.get("summary") or "", strip_html=True),
                "autor": autor,
                "tamano_etiqueta": clean_text(card.get("file_size") or ""),
                "descargas": descargas,
                "mime_type": mime_type,
                "archivo_nombre": file_name,
                "file_url": file_url,
                "document_url": _sanitize_allowed_url(
                    str(card["document_url"]), allowed_hosts=_OBS_ALLOWED_HOSTS
                ),
                "thumbnail_url": _sanitize_allowed_url(
                    str(card.get("thumbnail_url") or ""), allowed_hosts=_OBS_ALLOWED_HOSTS
                ),
            }
        )

    doc_urls = {r["document_url"] for r in rows}
    if len(rows) != 228 or doc_urls != sitemap_urls:
        raise ValueError(
            f"DLP sitemap parity failed: rows={len(rows)}, sitemap={len(sitemap_urls)}"
        )

    ctx.dlp_spam_blocks_skipped = spam_blocks
    ctx.tier2_summary["publicaciones_dlp"] = {
        "total": len(rows),
        "sitemap_parity": True,
        "self_linked_pdf_recovered": recovered_pdf_count,
        "raw_html_spam_blocks_skipped": spam_blocks,
    }

    rows.sort(key=lambda r: (int(r["categoria_id"]), r["slug"]))
    return rows


# ---------------------------------------------------------------------------
# 5. Directorio de Atención (132 offices across 13 Ninja Tables)
# ---------------------------------------------------------------------------

# Specific SEPDEP (table 485) rural Cochabamba office prefixes inside `direccion`
# (matched strictly on explicit "oficina <municipality>" prefixes, never generic street names)
_SEPDEP_DIRECCION_MUNI_RULES: tuple[tuple[str, str, str], ...] = (
    ("oficina quillacollo", "03", "Quillacollo"),
    ("oficina sacaba", "03", "Sacaba"),
    ("oficina villa tunari", "03", "Villa Tunari"),
)

# Deterministic location inference rules for tables 479, 482, 485, 526 (order-sensitive)
_OFFICE_GEO_RULES: tuple[tuple[str, str, str], ...] = (
    ("habilitado para los 9 departamentos", "", ""),
    ("el alto", "02", "El Alto"),
    ("zona sur", "02", "Zona Sur"),
    ("plan 3000", "07", "Santa Cruz de la Sierra"),
    ("villa 1ro de mayo", "07", "Santa Cruz de la Sierra"),
    ("radial 17 1/2", "07", "Santa Cruz de la Sierra"),
    ("los tusequis", "07", "Santa Cruz de la Sierra"),
    ("pampa de la isla", "07", "Santa Cruz de la Sierra"),
    ("los lotes", "07", "Santa Cruz de la Sierra"),
    ("quillacollo", "03", "Quillacollo"),
    ("sacaba", "03", "Sacaba"),
    ("villa tunari", "03", "Villa Tunari"),
    ("huanuni", "04", "Huanuni"),
    ("challapata", "04", "Challapata"),
    ("toledo", "04", "Toledo"),
    ("caracollo", "04", "Caracollo"),
    ("llallagua", "05", "Llallagua"),
    ("padcaya", "06", "Padcaya"),
    ("villamontes", "06", "Villamontes"),
    ("bermejo", "06", "Bermejo"),
    ("yacuiba", "06", "Yacuiba"),
    ("riberalta", "08", "Riberalta"),
    ("san borja", "08", "San Borja"),
    ("trinidad", "08", "Trinidad"),
    ("cobija", "09", "Cobija"),
    ("porvenir", "09", "Porvenir"),
    ("puerto rico", "09", "Puerto Rico"),
    ("sucre", "01", "Sucre"),
    ("chuquisaca", "01", "Sucre"),
    ("la paz", "02", "La Paz"),
    ("cochabamba", "03", "Cochabamba"),
    ("oruro", "04", "Oruro"),
    ("potosi", "05", "Potosí"),
    ("tarija", "06", "Tarija"),
    ("santa cruz", "07", "Santa Cruz de la Sierra"),
    ("beni", "08", "Trinidad"),
    ("pando", "09", "Cobija"),
)

_INST_CODE_BY_NAME: dict[str, str] = {
    "FELCV": "INST_FELCV",
    "SEPDAVI": "INST_SEPDAVI",
    "SEPDEP": "INST_SEPDEP",
    "Ministerio Público": "INST_MP",
}


def _parse_phone_and_whatsapp(raw_html: str) -> tuple[str, str]:
    """Strip HTML tags/entities from Ninja Table phone field and collect WhatsApp URLs."""
    if not raw_html or not raw_html.strip():
        return "", ""
    wa_urls: list[str] = []
    if "<" in raw_html:
        soup = BeautifulSoup(raw_html, "lxml")
        for a in soup.select("a[href]"):
            href = (a.get("href") or "").strip()
            cleaned_href = _sanitize_allowed_url(href, allowed_hosts=_WHATSAPP_ALLOWED_HOSTS)
            if cleaned_href and cleaned_href not in wa_urls:
                wa_urls.append(cleaned_href)
        phone_text = clean_text(soup.get_text(" ", strip=True))
    else:
        phone_text = clean_text(raw_html)
    return phone_text, "|".join(wa_urls)


def parse_google_maps_field(raw_html: str) -> tuple[str, float | None, float | None]:
    """Extract clean Google Maps URL and Bolivia-validated (lat, lon) from Ninja Table HTML."""
    if not raw_html or not raw_html.strip():
        return "", None, None

    href = ""
    if "<" in raw_html:
        soup = BeautifulSoup(raw_html, "lxml")
        a = soup.select_one("a[href]")
        if a is not None:
            href = (a.get("href") or "").strip()
        else:
            iframe = soup.select_one("iframe[src]")
            if iframe is not None:
                href = (iframe.get("src") or "").strip()
    elif raw_html.strip().lower().startswith(("http://", "https://")):
        href = raw_html.strip()

    if not href:
        return "", None, None

    href_clean = clean_text(href, prevent_formula=False)
    clean_url = _sanitize_allowed_url(href_clean, allowed_hosts=_GMAPS_ALLOWED_HOSTS)
    if not clean_url:
        try:
            parsed_href = urlparse(href_clean)
        except ValueError:
            return "", None, None
        if (
            not href_clean
            or parsed_href.scheme
            or _URI_SCHEME_RE.match(href_clean)
            or href_clean.startswith("//")
            or "\\" in href_clean
            or "@" in href_clean
            or any(ch.isspace() for ch in href_clean)
            or not _GMAPS_TRUNCATED_DATA_RE.fullmatch(href_clean)
        ):
            return "", None, None

    lat: float | None = None
    lon: float | None = None
    m = _GMAPS_3D_4D_RE.search(href_clean)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
    else:
        m = _GMAPS_1D_2D_RE.search(href_clean)
        if m:
            # In Google Maps /dir/ data params: !1d is longitude, !2d is latitude
            lon, lat = float(m.group(1)), float(m.group(2))
        else:
            m = _GMAPS_AT_RE.search(href_clean)
            if m:
                lat, lon = float(m.group(1)), float(m.group(2))
            else:
                m = _GMAPS_QUERY_RE.search(href_clean)
                if m:
                    lat, lon = float(m.group(1)), float(m.group(2))

    if lat is not None and lon is not None:
        if not (_BO_LAT_MIN <= lat <= _BO_LAT_MAX and _BO_LON_MIN <= lon <= _BO_LON_MAX):
            raise ValueError(
                f"Extracted coordinates out of Bolivia bounds: ({lat}, {lon}) from {href!r}"
            )

    return clean_url, lat, lon


def _fix_grave_accent_typos(text: str) -> str:
    """Normalize grave-accent OCR/keyboard typos (e.g. 'Fiscalìa' -> 'Fiscalía')."""
    replacements = {
        "Fiscalìa": "Fiscalía",
        "Potosì": "Potosí",
    }
    out = text
    for bad, good in replacements.items():
        out = out.replace(bad, good)
    return out


def build_directorio_atencion(
    raw_dir: Path,
    ref: ReferenceData,
    cw_maps: CrosswalkMaps,
    ctx: ReconciliationContext,
) -> list[dict[str, Any]]:
    """Build directorio_atencion.csv (exact 132 rows across all 13 Ninja Tables)."""
    nt_dir = raw_dir / "tier2_ninja_tables"
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()

    for spec in NINJA_TABLES:
        raw_rows = _load_json(nt_dir / f"ninja_table_{spec.table_id}.json")
        if not isinstance(raw_rows, list):
            raise ValueError(f"Expected JSON list in ninja_table_{spec.table_id}.json")
        inst_code = _INST_CODE_BY_NAME[spec.institution]

        for entry in raw_rows:
            if not isinstance(entry, dict):
                raise ValueError(f"Malformed row in ninja_table_{spec.table_id}.json")
            val = entry.get("value", entry)
            if not isinstance(val, dict) or "___id___" not in val:
                raise ValueError(
                    f"Malformed row (missing ___id___) in ninja_table_{spec.table_id}.json"
                )
            oficina_id = clean_text(val["___id___"])
            if oficina_id in seen_ids:
                raise ValueError(f"Duplicate oficina_id {oficina_id!r}")
            seen_ids.add(oficina_id)

            if spec.table_id == 479:
                tipo_registro = "linea_gratuita"
                nombre_raw = clean_text(val.get("felcv") or "")
                direccion = ""
                phone_raw = str(val.get("linea_telefonica") or "")
                maps_raw = ""
                dept_raw = ""
                muni_raw = ""
            elif spec.table_id in (482, 485, 526):
                tipo_registro = "oficina"
                nombre_raw = clean_text(val.get("oficinas") or "")
                direccion = clean_text(val.get("direccion") or "", strip_html=True)
                phone_raw = str(val.get("telefono_de_contacto") or "")
                maps_raw = str(val.get("como_llegar") or "")
                dept_raw = ""
                muni_raw = ""
            else:
                # FELCV departmental office tables (329, 331, 340, 461, 464, 467, 470, 473, 476)
                tipo_registro = "oficina"
                nombre_raw = clean_text(val.get("unidad") or "")
                direccion = clean_text(val.get("direccion") or "", strip_html=True)
                phone_raw = str(val.get("telefono") or "")
                maps_raw = str(val.get("como_llegar") or "")
                dept_raw = clean_text(val.get("departamento") or "")
                muni_raw = clean_text(val.get("municipio") or "")

            nombre_clean = _fix_grave_accent_typos(nombre_raw)
            telefono, whatsapp_url = _parse_phone_and_whatsapp(phone_raw)
            maps_url, lat, lon = parse_google_maps_field(maps_raw)

            # Resolve department & municipality deterministically
            if dept_raw:
                dept_code = ref.resolve_department(dept_raw)
                if not dept_code:
                    raise ValueError(
                        f"Unmapped FELCV dept {dept_raw!r} in table {spec.table_id}"
                    )
                dept_name = ref.dept_by_code[dept_code]
            else:
                folded = strip_accents(nombre_clean)
                dept_code = ""
                inferred_muni = ""
                matched = False
                if spec.table_id == 485 and direccion:
                    folded_dir = strip_accents(direccion)
                    for dir_token, dcode, mname in _SEPDEP_DIRECCION_MUNI_RULES:
                        if dir_token in folded_dir:
                            dept_code = dcode
                            inferred_muni = mname
                            matched = True
                            break
                if not matched:
                    for token, dcode, mname in _OFFICE_GEO_RULES:
                        if token in folded:
                            dept_code = dcode
                            inferred_muni = mname
                            matched = True
                            break
                if not matched:
                    raise ValueError(
                        f"Could not infer department for office {nombre_raw!r} "
                        f"(table {spec.table_id})"
                    )
                dept_name = "Nacional" if not dept_code else ref.dept_by_code[dept_code]
                if not muni_raw and inferred_muni:
                    muni_raw = inferred_muni

            muni_code = ""
            if muni_raw and dept_code:
                muni_code = cw_maps.resolve_municipio(muni_raw, dept_name)

            rows.append(
                {
                    "oficina_id": oficina_id,
                    "table_id": spec.table_id,
                    "institucion": spec.institution,
                    "institucion_code": inst_code,
                    "tipo_registro": tipo_registro,
                    "nombre_oficina_raw": nombre_raw,
                    "nombre_oficina": nombre_clean,
                    "departamento": dept_name,
                    "codigo_ine_departamento": dept_code,
                    "municipio_raw": muni_raw,
                    "codigo_ine_municipio": muni_code,
                    "direccion": direccion,
                    "telefono": telefono,
                    "whatsapp_url": whatsapp_url,
                    "google_maps_url": maps_url,
                    "lat": lat,
                    "lon": lon,
                }
            )

    with_coords = sum(1 for r in rows if r["lat"] is not None and r["lon"] is not None)
    if len(rows) != 132 or with_coords != 89:
        raise ValueError(
            f"Directorio integrity failure: rows={len(rows)} (expected 132), "
            f"coords={with_coords} (expected 89)"
        )

    ctx.tier2_summary["directorio_atencion"] = {
        "total": len(rows),
        "with_coordinates": with_coords,
        "without_coordinates": len(rows) - with_coords,
        "with_municipio_ine": sum(1 for r in rows if r["codigo_ine_municipio"]),
    }

    rows.sort(
        key=lambda r: (r["table_id"], int(r["oficina_id"]) if r["oficina_id"].isdigit() else 0)
    )
    return rows


# ---------------------------------------------------------------------------
# Orchestrator for all 5 Tier 2 Registries
# ---------------------------------------------------------------------------


def build_all_tier2_datasets(
    *,
    raw_dir: Path,
    out_dir: Path,
    ref: ReferenceData,
    cw_maps: CrosswalkMaps,
    ctx: ReconciliationContext,
) -> list[WrittenTableMeta]:
    """Build and write all 5 Tier 2 registry CSVs + Parquet mirrors."""
    ds_dir = out_dir / "datasets"
    pq_dir = out_dir / "parquet"

    bj_rows = build_biblioteca_juridica(raw_dir, ctx)
    sent_rows = build_concurso_sentencias(raw_dir, ctx)
    jur_rows = build_jurisprudencia_tsj_tcp(raw_dir, ref, ctx)
    dlp_rows = build_publicaciones_dlp(raw_dir, ctx)
    dir_rows = build_directorio_atencion(raw_dir, ref, cw_maps, ctx)

    specs: list[tuple[str, list[dict[str, Any]], pa.Schema]] = [
        ("biblioteca_juridica", bj_rows, BIBLIOTECA_JURIDICA_SCHEMA),
        ("concurso_sentencias", sent_rows, CONCURSO_SENTENCIAS_SCHEMA),
        ("jurisprudencia_tsj_tcp", jur_rows, JURISPRUDENCIA_TSJ_TCP_SCHEMA),
        ("publicaciones_dlp", dlp_rows, PUBLICACIONES_DLP_SCHEMA),
        ("directorio_atencion", dir_rows, DIRECTORIO_ATENCION_SCHEMA),
    ]

    metas: list[WrittenTableMeta] = []
    for name, rows, schema in specs:
        meta = write_csv_and_parquet(
            kind="dataset",
            name=name,
            csv_path=ds_dir / f"{name}.csv",
            parquet_path=pq_dir / f"{name}.parquet",
            rows=rows,
            schema=schema,
        )
        metas.append(meta)
    return metas
