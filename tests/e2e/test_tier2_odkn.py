"""Tier 2 Boundary, Security & Conformance Tests — ODKN Bundle & CLI (F12-F16).

Strictly opaque-box verification of ODKN-E014 BOM protection, LF enforcement,
SHA-256 integrity, path traversal prevention, OKF E004 subdir index.md rules,
status: draft / zero verified[], TLP:CLEAR ceiling, YAML 1.2 safety, DuckDB SQL
AST read-only safety, Layer 2/3 security guards, 16 KiB drift cap, IPI scanning,
and CLI error exit codes.
"""

from __future__ import annotations

import re
from pathlib import Path

import duckdb
import pytest
import yaml

from _helpers import (
    ODKN_DIR,
    PROJECT_ROOT,
    RESERVED_CURIE_PREFIXES,
    assert_utf8_no_bom_lf,
    extract_fenced_sql,
    extract_frontmatter_raw,
    find_duplicate_yaml_keys,
    find_yaml11_ambiguous_scalars,
    get_top_level_scalar_style,
    iter_concept_mds,
    iter_xodkn_locators,
    load_json,
    parse_frontmatter,
    read_csv_strict,
    resolve_odkn_local_path,
    run_cli,
    scan_ipi_text,
    sha256_file,
    strip_sql_comments_and_strings,
    walk_json_values,
)

pytestmark = pytest.mark.tier2

_CONCEPT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9/_-]*$")
_FORBIDDEN_SCHEMES = ("file://", "http://", "ftp://", "javascript:", "data:")
_FORBIDDEN_CLI_KEYS = frozenset({"env_allowlist", "secret_ref", "env", "binary_sha256"})
_SHELL_BIN_RE = re.compile(r"^(?:sh|bash|zsh|cmd|powershell)(?:\.exe)?$", re.IGNORECASE)
_DESTRUCTIVE_SQL_RE = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|ALTER|TRUNCATE|ATTACH|DETACH|INSTALL|LOAD)\b",
    re.IGNORECASE,
)
_COPY_TO_RE = re.compile(r"\bCOPY\b[\s\S]*?\bTO\b", re.IGNORECASE)
_RUNTIME_OVERRIDE_RE = re.compile(
    r"\b(PRAGMA|RESET|EXPORT|IMPORT|CALL|CREATE)\b|(?:^|;)\s*SET\b",
    re.IGNORECASE,
)
_LOCAL_DATA_REF_RE = re.compile(r"""['"]([^'"]+\.(?:csv|parquet))['"]""", re.IGNORECASE)


def _is_non_reserved_curie(val: str) -> bool:
    """Return True iff ``val`` is a valid CURIE (``prefix:local``) with non-reserved prefix."""
    if "://" in val or ":" not in val:
        return False
    pfx, local = val.split(":", 1)
    return bool(re.match(r"^[a-z][a-z0-9_-]*$", pfx)) and bool(local) and pfx not in RESERVED_CURIE_PREFIXES


# ===========================================================================
# F12 Boundaries — Plane 0 Encoding, Digests, Paths & Caps (6 tests)
# ===========================================================================


@pytest.mark.tier2
def test_t2_f12_every_csv_in_odkn_utf8_no_bom_odkn_e014() -> None:
    """Every CSV in odkn/ is strict UTF-8 without BOM (ODKN-E014 guard)."""
    csv_files = sorted(ODKN_DIR.rglob("*.csv"))
    assert len(csv_files) >= 34, f"Expected >=34 CSVs in odkn/, found {len(csv_files)}"
    for fp in csv_files:
        raw = fp.read_bytes()
        assert not raw.startswith(b"\xef\xbb\xbf"), f"ODKN-E014 UTF-8 BOM in {fp}"
        raw.decode("utf-8")


@pytest.mark.tier2
def test_t2_f12_every_csv_and_text_contract_in_odkn_lf_only_no_crlf() -> None:
    """Every .csv, .md, .yaml, .yml, .json file under odkn/ (incl. .odkn/) is strictly LF."""
    exts = {".csv", ".md", ".yaml", ".yml", ".json"}
    checked = 0
    for fp in sorted(ODKN_DIR.rglob("*")):
        if ".git" in fp.relative_to(ODKN_DIR).parts:
            continue
        if fp.is_file() and fp.suffix.lower() in exts:
            assert_utf8_no_bom_lf(fp)
            checked += 1
    assert checked >= 80, f"Expected >=80 text/contract files under odkn/, checked {checked}"


@pytest.mark.tier2
def test_t2_f12_every_declared_sha256_matches_actual_file_bytes() -> None:
    """100% of declared local SHA-256 digests across concepts, datapackages, and policies match disk."""
    verified = 0
    for md_path in iter_concept_mds(ODKN_DIR):
        fm, _, _ = parse_frontmatter(md_path)
        if not fm:
            continue
        for sec, loc in iter_xodkn_locators(fm):
            if "sha256" in loc and loc["sha256"] is not None:
                assert isinstance(loc["sha256"], str), (
                    f"Non-string YAML sha256 in {md_path} ({sec}): "
                    f"{loc['sha256']!r} ({type(loc['sha256']).__name__})"
                )
            p = loc.get("path")
            digest = loc.get("sha256")
            if isinstance(p, str) and isinstance(digest, str) and not p.startswith(("http://", "https://")):
                target = resolve_odkn_local_path(ODKN_DIR, md_path, p)
                assert target.is_file(), f"Missing SHA-256 target {p!r} from {md_path}"
                actual = sha256_file(target)
                assert actual == digest.lower(), (
                    f"SHA-256 mismatch in {md_path} ({sec} -> {p}): expected {digest.lower()}, got {actual}"
                )
                verified += 1

    for dp_path in sorted(ODKN_DIR.rglob("datapackage.yaml")):
        dp = yaml.safe_load(assert_utf8_no_bom_lf(dp_path))
        for res in (dp or {}).get("resources", []):
            for hk in ("sha256", "hash"):
                if hk in res and res[hk] is not None:
                    assert isinstance(res[hk], str), (
                        f"Non-string {hk} in {dp_path} resource {res.get('name')!r}: {res[hk]!r}"
                    )
            p = res.get("path")
            raw_hash = res.get("sha256") or res.get("hash")
            if isinstance(p, str) and isinstance(raw_hash, str):
                expected = raw_hash.split(":", 1)[-1].lower() if ":" in raw_hash else raw_hash.lower()
                if len(expected) == 64:
                    target = resolve_odkn_local_path(ODKN_DIR, dp_path, p, forbid_parent_segments=True)
                    assert sha256_file(target) == expected, f"datapackage hash mismatch for {target}"
                    verified += 1

    policy_dir = ODKN_DIR / ".odkn" / "policy"
    if policy_dir.is_dir():
        for pf in sorted(policy_dir.rglob("*.policy.json")):
            doc = load_json(pf)
            ref = doc.get("odrl_policy_ref")
            if isinstance(ref, dict) and isinstance(ref.get("path"), str):
                if "sha256" in ref and ref["sha256"] is not None:
                    assert isinstance(ref["sha256"], str), (
                        f"Non-string odrl_policy_ref.sha256 in {pf}: {ref['sha256']!r}"
                    )
                    target = resolve_odkn_local_path(
                        ODKN_DIR,
                        ODKN_DIR / "index.md",
                        "/" + ref["path"].lstrip("/"),
                        forbid_parent_segments=True,
                    )
                    assert target.is_file(), (
                        f"Missing odrl_policy_ref target {ref['path']!r} in {pf}"
                    )
                    assert sha256_file(target) == ref["sha256"].lower(), (
                        f"ODRL policy SHA-256 mismatch in {pf}: {ref['path']!r}"
                    )
                    verified += 1

    assert verified >= 34, f"Expected >=34 verified local SHA-256 digests, checked {verified}"


@pytest.mark.tier2
def test_t2_f12_zero_broken_local_path_pointers_in_frontmatter_and_datapackages() -> None:
    """Zero dangling local paths in frontmatter x-odkn/resource/sources or datapackage.yaml."""
    checked = 0
    for md_path in iter_concept_mds(ODKN_DIR):
        fm, _, _ = parse_frontmatter(md_path)
        if not fm:
            continue
        for _, loc in iter_xodkn_locators(fm):
            p = loc.get("path")
            if isinstance(p, str) and p.strip() and not p.startswith(("http://", "https://")):
                target = resolve_odkn_local_path(ODKN_DIR, md_path, p)
                assert target.is_file(), f"Broken x-odkn path {p!r} in {md_path}"
                checked += 1
        res = fm.get("resource")
        if isinstance(res, str) and res.strip() and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", res):
            target = resolve_odkn_local_path(ODKN_DIR, md_path, res)
            assert target.is_file(), f"Broken resource path {res!r} in {md_path}"
            checked += 1
        for src in fm.get("sources") or []:
            if isinstance(src, dict):
                sres = src.get("resource")
                if isinstance(sres, str) and sres.strip() and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", sres):
                    target = resolve_odkn_local_path(ODKN_DIR, md_path, sres)
                    assert target.is_file(), f"Broken source resource {sres!r} in {md_path}"
                    checked += 1

    for dp_path in sorted(ODKN_DIR.rglob("datapackage.yaml")):
        dp = yaml.safe_load(assert_utf8_no_bom_lf(dp_path))
        for res in (dp or {}).get("resources", []):
            for key in ("path", "schema"):
                val = res.get(key)
                if isinstance(val, str) and val.strip() and not val.startswith(("http://", "https://")):
                    target = resolve_odkn_local_path(ODKN_DIR, dp_path, val, forbid_parent_segments=True)
                    assert target.is_file(), f"Broken datapackage {key} {val!r} in {dp_path}"
                    checked += 1

    assert checked >= 50, f"Expected >=50 local path pointers checked, found {checked}"


@pytest.mark.tier2
def test_t2_f12_zero_parent_directory_traversal_in_resource_or_path() -> None:
    """Zero bundle-escaping paths in frontmatter and zero '..' in datapackages or crosswalk rule_ref."""
    assert ODKN_DIR.is_dir(), f"Missing ODKN_DIR: {ODKN_DIR}"
    trav_re = re.compile(r"(^|[/\\])\.\.($|[/\\])")

    mds = list(iter_concept_mds(ODKN_DIR))
    assert len(mds) >= 40, (
        f"Expected >=40 Layer 1 concept .md files under {ODKN_DIR}, found {len(mds)}"
    )
    md_paths_checked = 0
    for md_path in mds:
        fm, _, _ = parse_frontmatter(md_path)
        if not fm:
            continue
        res = fm.get("resource")
        if isinstance(res, str) and res.strip() and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", res):
            if res.startswith("/"):
                assert not trav_re.search(res), f"Traversal in root-relative resource {res!r} ({md_path})"
            resolve_odkn_local_path(ODKN_DIR, md_path, res)
            md_paths_checked += 1
        for _, loc in iter_xodkn_locators(fm):
            p = loc.get("path")
            if isinstance(p, str) and p.strip() and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", p):
                if p.startswith("/"):
                    assert not trav_re.search(p), f"Traversal in root-relative x-odkn path {p!r} ({md_path})"
                resolve_odkn_local_path(ODKN_DIR, md_path, p)
                md_paths_checked += 1
    assert md_paths_checked >= 40, (
        f"Expected >=40 frontmatter local path pointers inspected, found {md_paths_checked}"
    )

    dp_files = sorted(ODKN_DIR.rglob("datapackage.yaml"))
    assert len(dp_files) >= 3, (
        f"Expected >=3 datapackage.yaml files under {ODKN_DIR}, found {len(dp_files)}"
    )
    dp_paths_checked = 0
    for dp_path in dp_files:
        dp = yaml.safe_load(assert_utf8_no_bom_lf(dp_path))
        for res in (dp or {}).get("resources", []):
            for key in ("path", "schema"):
                val = res.get(key)
                if isinstance(val, str) and val.strip() and not val.startswith(("http://", "https://")):
                    resolve_odkn_local_path(ODKN_DIR, dp_path, val, forbid_parent_segments=True)
                    dp_paths_checked += 1
    assert dp_paths_checked >= 33, (
        f"Expected >=33 datapackage path/schema entries inspected, found {dp_paths_checked}"
    )

    cw_dir = ODKN_DIR / "crosswalks" / "data"
    assert cw_dir.is_dir(), f"Missing crosswalks data directory: {cw_dir}"
    cw_files = sorted(cw_dir.glob("*.csv"))
    assert len(cw_files) >= 8, f"Expected >=8 crosswalk CSVs in {cw_dir}, found {len(cw_files)}"
    cw_rows_checked = 0
    rule_refs_checked = 0
    for cw in cw_files:
        _, rows = read_csv_strict(cw)
        assert len(rows) > 0, f"Empty crosswalk CSV: {cw}"
        for r in rows:
            cw_rows_checked += 1
            rr = r.get("rule_ref", "").strip()
            if rr:
                rule_refs_checked += 1
                resolve_odkn_local_path(ODKN_DIR, cw, rr, forbid_parent_segments=True)
    assert cw_rows_checked >= 50, (
        f"Expected >=50 crosswalk rows inspected, found {cw_rows_checked}"
    )
    assert rule_refs_checked >= 1, "Expected >=1 non-empty crosswalk rule_ref inspected"


@pytest.mark.tier2
def test_t2_f12_strict_bundle_caps_and_per_file_crosswalk_limits() -> None:
    """Bundle stays <50 MiB & <2000 files; every crosswalk CSV <=10 MiB and <=200,000 rows."""
    assert ODKN_DIR.is_dir(), f"Missing ODKN_DIR: {ODKN_DIR}"
    total_bytes = 0
    total_files = 0
    for fp in ODKN_DIR.rglob("*"):
        if ".git" in fp.relative_to(ODKN_DIR).parts:
            continue
        if fp.is_file():
            total_files += 1
            total_bytes += fp.stat().st_size
    assert 0 < total_bytes < 50 * 1024 * 1024
    assert 50 <= total_files < 2000

    cw_csvs = sorted((ODKN_DIR / "crosswalks").rglob("*.csv"))
    assert len(cw_csvs) >= 8
    for cw in cw_csvs:
        assert cw.stat().st_size <= 10 * 1024 * 1024, f"Crosswalk exceeds 10 MiB cap: {cw}"
        _, rows = read_csv_strict(cw)
        assert len(rows) > 0, f"Empty crosswalk CSV: {cw}"
        assert len(rows) <= 200_000, f"Crosswalk exceeds 200,000 row cap: {cw}"


# ===========================================================================
# F13 Boundaries — OKF/ODKN Conformance, Trust Hygiene & TLP (6 tests)
# ===========================================================================


@pytest.mark.tier2
def test_t2_f13_no_frontmatter_in_any_subdir_index_md_or_log_md_okf_e004() -> None:
    """Every subdirectory index.md (>=8) and odkn/log.md has ZERO YAML frontmatter (OKF E004)."""
    subdir_indices = sorted(
        p for p in ODKN_DIR.rglob("index.md") if p.resolve() != (ODKN_DIR / "index.md").resolve()
    )
    assert len(subdir_indices) >= 8, (
        f"Expected >=8 subdirectory index.md files, found {len(subdir_indices)}"
    )
    targets = subdir_indices + [ODKN_DIR / "log.md"]
    for fp in targets:
        text = assert_utf8_no_bom_lf(fp)
        assert not text.startswith("---"), f"OKF E004 violation: frontmatter delimiter in {fp}"
        fm, _, _ = parse_frontmatter(fp)
        assert fm is None, f"OKF E004 violation: parsed frontmatter in {fp}"


@pytest.mark.tier2
def test_t2_f13_all_ai_generated_concepts_status_draft() -> None:
    """Every Layer 1 concept has status: draft and valid generated.{by, at}."""
    mds = list(iter_concept_mds(ODKN_DIR))
    assert len(mds) >= 40
    for md_path in mds:
        fm, _, _ = parse_frontmatter(md_path)
        assert fm is not None
        assert fm.get("status") == "draft", (
            f"Concept {md_path} must remain status: 'draft' (Q7=A), got {fm.get('status')!r}"
        )
        gen = fm.get("generated")
        assert isinstance(gen, dict), f"Missing generated block in {md_path}"
        by_val = str(gen.get("by", ""))
        assert "/" in by_val and len(by_val) >= 3, (
            f"generated.by should use <tool>/<model-or-version> in {md_path}, got {by_val!r}"
        )


@pytest.mark.tier2
def test_t2_f13_zero_fabricated_verified_entries_anywhere_in_odkn() -> None:
    """Zero .md files in odkn/ contain fabricated verified[] entries or human:* generated.by."""
    assert ODKN_DIR.is_dir(), f"Missing ODKN_DIR: {ODKN_DIR}"
    concept_mds = list(iter_concept_mds(ODKN_DIR))
    assert len(concept_mds) >= 40, f"Expected >=40 concept .md files, found {len(concept_mds)}"
    all_mds = [ODKN_DIR / "index.md", *concept_mds]
    checked_fm = 0
    for md_path in all_mds:
        fm, _, _ = parse_frontmatter(md_path)
        assert fm is not None, f"Missing YAML frontmatter in {md_path}"
        checked_fm += 1
        assert not fm.get("verified"), f"Fabricated verified[] entry forbidden in {md_path}: {fm['verified']}"
        gen = fm.get("generated")
        if isinstance(gen, dict):
            assert not str(gen.get("by", "")).lower().startswith("human:"), (
                f"Impersonated human generated.by forbidden in {md_path}: {gen['by']!r}"
            )
    assert checked_fm >= 41, f"Expected >=41 frontmatter files verified, checked {checked_fm}"


@pytest.mark.tier2
def test_t2_f13_no_reserved_curie_prefixes_in_root_index() -> None:
    """odkn/index.md x-odkn.prefixes declares zero reserved URI schemes and valid namespace URIs."""
    fm, _, _ = parse_frontmatter(ODKN_DIR / "index.md")
    assert fm is not None
    prefixes = fm.get("x-odkn", {}).get("prefixes")
    assert isinstance(prefixes, dict) and len(prefixes) >= 4
    for pfx, uri in prefixes.items():
        assert str(pfx).lower() not in RESERVED_CURIE_PREFIXES, (
            f"ODKN-E002/E004 reserved CURIE prefix forbidden: {pfx!r}"
        )
        assert isinstance(uri, str) and uri.startswith(("http://", "https://")), (
            f"Prefix {pfx!r} must map to http(s) URI: {uri!r}"
        )
        assert uri.endswith(("/", "#", ":", "_")), (
            f"Prefix {pfx!r} expansion URI should end with namespace delimiter: {uri!r}"
        )


@pytest.mark.tier2
def test_t2_f13_tlp_ceiling_strict_no_tlp_red_or_exceedance() -> None:
    """Root tlp_ceiling is TLP:CLEAR; zero concepts exceed TLP:CLEAR, duplicate TLP, or set hidden."""
    root_fm, _, _ = parse_frontmatter(ODKN_DIR / "index.md")
    assert root_fm is not None
    assert root_fm.get("x-odkn", {}).get("tlp_ceiling") == "TLP:CLEAR"

    mds = list(iter_concept_mds(ODKN_DIR))
    assert len(mds) >= 40, f"Expected >=40 concept .md files, found {len(mds)}"
    for md_path in mds:
        fm, _, _ = parse_frontmatter(md_path)
        assert fm is not None
        assert fm.get("hidden") is not True, f"ODKN-W013 inline hidden: true forbidden in {md_path}"
        tags = fm.get("tags") or []
        tlp_tags = [str(t) for t in tags if str(t).upper().startswith("TLP:")]
        assert len(tlp_tags) <= 1, f"Multiple TLP tags in {md_path}: {tlp_tags}"
        for tag in tlp_tags:
            assert tag == "TLP:CLEAR", f"TLP ceiling exceeded in {md_path}: {tag!r}"


@pytest.mark.tier2
def test_t2_f13_no_yaml11_ambiguous_unquoted_scalars_or_non_string_okf_version() -> None:
    """Quoted string okf_version '0.3', zero unquoted YAML 1.1 bools, zero duplicate YAML keys."""
    root_raw = extract_frontmatter_raw(ODKN_DIR / "index.md")
    assert root_raw is not None
    root_fm, _, _ = parse_frontmatter(ODKN_DIR / "index.md")
    assert root_fm is not None
    assert isinstance(root_fm.get("okf_version"), str) and root_fm["okf_version"] == "0.3"
    style = get_top_level_scalar_style(root_raw, "okf_version")
    assert style in ('"', "'"), f"okf_version must be quoted string in odkn/index.md (got style={style!r})"

    concept_mds = list(iter_concept_mds(ODKN_DIR))
    assert len(concept_mds) >= 40, f"Expected >=40 concept .md files, found {len(concept_mds)}"
    all_mds = [ODKN_DIR / "index.md", *concept_mds]
    checked_fm = 0
    for md_path in all_mds:
        raw_fm = extract_frontmatter_raw(md_path)
        assert raw_fm is not None, f"Missing YAML frontmatter in {md_path}"
        checked_fm += 1
        dups = find_duplicate_yaml_keys(raw_fm)
        assert not dups, f"Duplicate YAML mapping keys in {md_path}: {dups}"
        amb = find_yaml11_ambiguous_scalars(raw_fm)
        assert not amb, f"ODKN-W007 YAML 1.1 ambiguous unquoted scalars in {md_path}: {amb}"
    assert checked_fm >= 41, f"Expected >=41 frontmatter files verified, checked {checked_fm}"


# ===========================================================================
# F14 Boundaries — Attested Computation SQL Safety, Parsing & Trust (6 tests)
# ===========================================================================


@pytest.mark.tier2
def test_t2_f14_zero_ddl_or_destructive_sql_in_attested_computations() -> None:
    """Every Attested Computation SQL block parses as strictly read-only SELECT statements."""
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4
    con = duckdb.connect(":memory:")
    try:
        for cp in comp_mds:
            sql = extract_fenced_sql(cp)
            stmts = con.extract_statements(sql)
            assert len(stmts) >= 1, f"No SQL statements extracted from {cp}"
            for s in stmts:
                assert s.type == duckdb.StatementType.SELECT, (
                    f"Non-SELECT SQL statement ({s.type}) forbidden in {cp}"
                )
            stripped = strip_sql_comments_and_strings(sql)
            assert _DESTRUCTIVE_SQL_RE.search(stripped) is None, (
                f"Destructive DDL/DML keyword detected in {cp}"
            )
            assert _COPY_TO_RE.search(stripped) is None, f"COPY ... TO forbidden in {cp}"
    finally:
        con.close()


@pytest.mark.tier2
def test_t2_f14_computation_sql_single_select_no_pragma_set_valid_local_refs_and_docs() -> None:
    """Computations are single-statement parameter-free SELECTs without PRAGMA/SET, referencing existing repo CSV/Parquet files with prose docs."""
    assert ODKN_DIR.is_dir(), f"Missing ODKN_DIR: {ODKN_DIR}"
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4, f"Expected >=4 Attested Computations, found {len(comp_mds)}"

    proj_root = PROJECT_ROOT.resolve()
    total_refs_verified = 0
    con = duckdb.connect(":memory:")
    try:
        for cp in comp_mds:
            _, body, _ = parse_frontmatter(cp)
            sql = extract_fenced_sql(cp)

            # 1. Single deterministic statement (single SELECT or CTE SELECT; no stacked multi-statements)
            stmts = con.extract_statements(sql)
            assert len(stmts) == 1, (
                f"Expected exactly 1 single/CTE SELECT statement in {cp.name}, found {len(stmts)}"
            )

            # 2. Zero PRAGMA / SET / runtime overrides or unbound SQL placeholders
            stripped = strip_sql_comments_and_strings(sql)
            assert _RUNTIME_OVERRIDE_RE.search(stripped) is None, (
                f"Runtime override directive (PRAGMA/SET/CREATE/EXPORT/CALL) forbidden in {cp.name}"
            )
            assert not re.search(r"\$\d+|\?", stripped), (
                f"Unbound SQL parameter placeholder forbidden in self-contained computation {cp.name}"
            )

            # 3. Every local CSV/Parquet literal resolves inside PROJECT_ROOT to an existing file
            file_refs = _LOCAL_DATA_REF_RE.findall(sql)
            assert len(file_refs) >= 1, (
                f"Computation {cp.name} must reference >=1 local .csv/.parquet file"
            )
            for ref_path in file_refs:
                assert not ref_path.startswith(("http://", "https://", "file://", "/")), (
                    f"Computation {cp.name} must use relative local data paths, got {ref_path!r}"
                )
                resolved = None
                for base_dir in (PROJECT_ROOT, ODKN_DIR, cp.parent):
                    cand = (base_dir / ref_path).resolve()
                    try:
                        cand.relative_to(proj_root)
                    except ValueError:
                        continue
                    if cand.is_file():
                        resolved = cand
                        break
                assert resolved is not None, (
                    f"Computation {cp.name} references missing or out-of-repo file {ref_path!r}"
                )
                total_refs_verified += 1

            # 4. Non-empty markdown prose documentation outside fenced SQL code blocks
            prose = re.sub(r"```[\s\S]*?```", "", body).strip()
            prose_non_heading = "\n".join(
                ln for ln in prose.splitlines() if ln.strip() and not ln.lstrip().startswith("#")
            )
            assert len(prose_non_heading.strip()) >= 40, (
                f"Computation {cp.name} must document analytical purpose/lineage in Markdown prose (>=40 chars)"
            )
    finally:
        con.close()

    assert total_refs_verified >= 4, (
        f"Expected >=4 local CSV/Parquet references verified across computations, found {total_refs_verified}"
    )


@pytest.mark.tier2
def test_t2_f14_every_computation_exact_type_and_runtime_duckdb() -> None:
    """Every computation uses exact case-sensitive 'Attested Computation', runtime duckdb, and lineage/sources."""
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4
    for cp in comp_mds:
        fm, _, _ = parse_frontmatter(cp)
        assert fm is not None
        assert fm.get("type") == "Attested Computation"
        assert fm.get("runtime") == "duckdb"
        has_inputs = bool(fm.get("sources")) or bool((fm.get("x-odkn") or {}).get("lineage"))
        assert has_inputs, f"Computation {cp} must document input datasets in sources or x-odkn.lineage"


@pytest.mark.tier2
def test_t2_f14_zero_verified_fabrication_on_computations() -> None:
    """Computations have status: draft, zero verified[], and zero fabricated human: attesters."""
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4
    for cp in comp_mds:
        fm, _, _ = parse_frontmatter(cp)
        assert fm is not None
        assert not fm.get("verified"), f"Fabricated verified[] in {cp}"
        assert fm.get("status") == "draft", f"Expected status: draft in {cp}"
        attester = fm.get("attester")
        if attester is not None:
            assert not str(attester).lower().startswith("human:"), (
                f"Fabricated human attester forbidden in {cp}: {attester!r}"
            )


@pytest.mark.tier2
def test_t2_f14_computation_sql_no_absolute_machine_paths_or_network_urls() -> None:
    """Computation SQL blocks contain zero machine-specific absolute paths or live HTTP(S) URLs."""
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4
    win_drive_re = re.compile(r"[A-Za-z]:\\")
    for cp in comp_mds:
        sql = extract_fenced_sql(cp)
        for bad in ("/home/", "/Users/", "/tmp/", "http://", "https://"):
            assert bad not in sql, f"Non-portable path/URL {bad!r} in computation SQL {cp}"
        assert win_drive_re.search(sql) is None, f"Windows drive path in {cp}"


@pytest.mark.tier2
def test_t2_f14_computation_sql_preserves_unmapped_rows_no_silent_drop() -> None:
    """Every crosswalk-joining computation uses LEFT JOIN / UNMAPPED handling (zero silent drop)."""
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4, f"Expected >=4 computations, found {len(comp_mds)}"
    cw_tokens = (
        "obs_departamentos_a_ine_dpa",
        "obs_municipios_a_ine_dpa",
        "obs_delitos_a_obscd",
        "obs_relacion_agresor_a_obscd",
        "obs_edad_a_obscd",
    )
    cw_comps = 0
    for cp in comp_mds:
        sql = extract_fenced_sql(cp)
        if any(tok in sql for tok in cw_tokens):
            cw_comps += 1
            assert re.search(r"\bLEFT\s+(?:OUTER\s+)?JOIN\b", sql, re.IGNORECASE), (
                f"Crosswalk-joining computation {cp} must use LEFT JOIN to preserve 1:0 unmapped rows"
            )
    assert cw_comps >= 2, f"Expected >=2 computations referencing crosswalk CSVs, found {cw_comps}"


# ===========================================================================
# F15 Boundaries — Layer 2/3 Security, Sidecar Integrity, Drift Caps & IPI (6 tests)
# ===========================================================================


@pytest.mark.tier2
def test_t2_f15_every_policy_authoritative_false_l0_and_no_llm_violation() -> None:
    """Every Layer 3 policy is 0.3, authoritative=False, L0, strict client_guardrails, no E012."""
    policy_dir = ODKN_DIR / ".odkn" / "policy"
    files = sorted(policy_dir.rglob("*.policy.json"))
    assert len(files) >= 14
    for fp in files:
        doc = load_json(fp)
        assert doc.get("schema_version") == "0.3"
        assert doc.get("authoritative") is False, f"ODKN-E009 violation in {fp}"
        assert doc.get("access_tier_hint") == "L0"
        cg = doc.get("client_guardrails")
        assert isinstance(cg, dict)
        assert set(cg.keys()) == {"allow_external_llm_context", "has_personal_data"}, (
            f"Unexpected client_guardrails keys in {fp}: {cg.keys()}"
        )
        assert type(cg["allow_external_llm_context"]) is bool
        assert type(cg["has_personal_data"]) is bool
        assert not (cg["has_personal_data"] and cg["allow_external_llm_context"]), (
            f"ODKN-E012 POLICY_LLM_CONTEXT_VIOLATION in {fp}"
        )
        assert cg["has_personal_data"] is False, f"Public L0 TLP:CLEAR bundle must have has_personal_data=False: {fp}"


@pytest.mark.tier2
def test_t2_f15_every_access_descriptor_v04_valid_concept_id_no_forbidden_refs() -> None:
    """Every Layer 2 descriptor is 0.4, maps 1:1 to existing .md, and has zero forbidden URI schemes."""
    access_dir = ODKN_DIR / ".odkn" / "access"
    files = sorted(access_dir.rglob("*.access.json"))
    assert len(files) >= 14
    for fp in files:
        doc = load_json(fp)
        assert doc.get("schema_version") == "0.4"
        cid = str(doc.get("concept_id", ""))
        assert _CONCEPT_ID_RE.match(cid), f"Invalid concept_id {cid!r} in {fp}"
        expected_cid = fp.relative_to(access_dir).as_posix()[: -len(".access.json")]
        assert cid == expected_cid, f"concept_id mismatch in {fp}: {cid!r} != {expected_cid!r}"
        assert (ODKN_DIR / f"{cid}.md").is_file(), f"Orphaned access descriptor {fp}: missing {cid}.md"

        for val in walk_json_values(doc):
            if isinstance(val, str):
                low = val.lower()
                for scheme in _FORBIDDEN_SCHEMES:
                    assert not low.startswith(scheme), (
                        f"ODKN-E003 forbidden URI scheme {scheme!r} in {fp}: {val!r}"
                    )
                assert not re.search(r"(^|[/\\])\.\.($|[/\\])", val), (
                    f"Path traversal forbidden in {fp}: {val!r}"
                )


@pytest.mark.tier2
def test_t2_f15_access_descriptors_no_forbidden_cli_sandbox_keys() -> None:
    """Zero Layer 2 resources carry forbidden ODKN-E010 keys, shell binaries, or dangling refs."""
    access_dir = ODKN_DIR / ".odkn" / "access"
    files = sorted(access_dir.rglob("*.access.json"))
    assert len(files) >= 14
    for fp in files:
        doc = load_json(fp)
        for res in doc.get("resources", []):
            assert isinstance(res, dict)
            bad_keys = _FORBIDDEN_CLI_KEYS.intersection(res.keys())
            assert not bad_keys, f"ODKN-E010 forbidden keys {bad_keys} in {fp}"
            if res.get("access_kind") == "cli-sandbox":
                cmd = str(res.get("binary_id") or res.get("binary") or res.get("command") or "")
                assert cmd.strip(), f"Missing binary_id in cli-sandbox resource {fp}"
                assert not _SHELL_BIN_RE.match(Path(cmd).name), (
                    f"Forbidden shell binary in cli-sandbox resource {fp}: {cmd!r}"
                )
                argv_tpl = res.get("argv_template")
                if isinstance(argv_tpl, list) and argv_tpl and isinstance(argv_tpl[0], str):
                    assert not _SHELL_BIN_RE.match(Path(argv_tpl[0]).name), (
                        f"Forbidden shell binary in cli-sandbox argv_template[0] in {fp}: {argv_tpl[0]!r}"
                    )
            if res.get("access_kind") == "tabular-descriptor":
                dist_ref = res.get("distribution_ref")
                assert isinstance(dist_ref, str) and dist_ref.strip(), (
                    f"Missing normative distribution_ref in tabular-descriptor {fp}"
                )
                for ref_key in ("distribution_ref", "contract_ref"):
                    ref_val = res.get(ref_key)
                    if ref_val is None:
                        continue
                    assert isinstance(ref_val, str) and ref_val.strip(), (
                        f"Invalid {ref_key} in tabular-descriptor {fp}: {ref_val!r}"
                    )
                    if not ref_val.startswith("https://") and not _is_non_reserved_curie(ref_val):
                        resolved = resolve_odkn_local_path(
                            ODKN_DIR,
                            ODKN_DIR / "index.md",
                            "/" + ref_val.lstrip("/"),
                            forbid_parent_segments=True,
                        )
                        assert resolved.is_file(), (
                            f"Dangling tabular-descriptor {ref_key} {ref_val!r} in {fp} "
                            f"(resolved: {resolved})"
                        )


@pytest.mark.tier2
def test_t2_f15_every_policy_concept_id_points_to_existing_md() -> None:
    """Every Layer 3 policy concept_id matches its relative path and resolves to an existing .md."""
    policy_dir = ODKN_DIR / ".odkn" / "policy"
    files = sorted(policy_dir.rglob("*.policy.json"))
    assert len(files) >= 14
    for fp in files:
        doc = load_json(fp)
        cid = str(doc.get("concept_id", ""))
        assert _CONCEPT_ID_RE.match(cid), f"Invalid concept_id {cid!r} in {fp}"
        expected_cid = fp.relative_to(policy_dir).as_posix()[: -len(".policy.json")]
        assert cid == expected_cid, f"concept_id mismatch in {fp}: {cid!r} != {expected_cid!r}"
        assert (ODKN_DIR / f"{cid}.md").is_file(), f"Orphaned policy {fp}: missing {cid}.md"


@pytest.mark.tier2
def test_t2_f15_every_drift_json_under_16kib_odkn_w014() -> None:
    """Every JSON in odkn/.odkn/drift/ is <=16 KiB (ODKN-W014) and references a valid concept_id."""
    drift_dir = ODKN_DIR / ".odkn" / "drift"
    files = sorted(drift_dir.rglob("*.json"))
    assert len(files) >= 15, f"Expected _run.json + >=14 concept drift JSONs, found {len(files)}"
    for fp in files:
        size = fp.stat().st_size
        assert size <= 16 * 1024, f"ODKN-W014 DRIFT_TOO_LARGE: {fp} is {size} bytes (>16,384)"
        doc = load_json(fp)
        if fp.name != "_run.json":
            cid = str(doc.get("concept_id", ""))
            assert cid and (ODKN_DIR / f"{cid}.md").is_file(), (
                f"Orphaned drift profile {fp}: concept_id {cid!r} does not exist"
            )


@pytest.mark.tier2
def test_t2_f15_zero_ipi_unicode_or_hidden_html_in_md_and_odkn_sidecars() -> None:
    """Zero invisible Unicode tags, BiDi controls, zero-width chars, or HTML comments in odkn/."""
    checked = 0
    for md_path in sorted(ODKN_DIR.rglob("*.md")):
        if ".git" in md_path.relative_to(ODKN_DIR).parts:
            continue
        text = assert_utf8_no_bom_lf(md_path)
        finding = scan_ipi_text(text)
        assert finding == "", f"IPI hazard in {md_path}: {finding}"
        checked += 1

    dot_odkn = ODKN_DIR / ".odkn"
    assert dot_odkn.is_dir()
    for fp in sorted(dot_odkn.rglob("*")):
        if fp.is_file() and fp.suffix.lower() in (".json", ".jsonld", ".yaml", ".yml", ".md", ".txt"):
            text = assert_utf8_no_bom_lf(fp)
            finding = scan_ipi_text(text)
            assert finding == "", f"IPI hazard in sidecar {fp}: {finding}"
            if fp.suffix.lower() in (".json", ".jsonld"):
                doc = load_json(fp)
                for val in walk_json_values(doc):
                    if isinstance(val, str):
                        val_finding = scan_ipi_text(val)
                        assert val_finding == "", (
                            f"Decoded JSON IPI hazard in sidecar {fp}: {val_finding}"
                        )
            checked += 1

    assert checked >= 80


# ===========================================================================
# F16 Boundaries — CLI Error Handling, Exit Codes & Defensive Guards (4 tests)
# ===========================================================================


@pytest.mark.tier2
def test_t2_f16_obs_oj_invalid_subcommand_exits_nonzero() -> None:
    """obs-oj exits non-zero cleanly without Python traceback on invalid subcommand."""
    res = run_cli(["obs-oj", "nonexistent-subcommand-xyz"])
    assert res.returncode != 0
    combined = res.stdout + res.stderr
    assert combined.strip() != ""
    assert "Traceback (most recent call last)" not in combined


@pytest.mark.tier2
def test_t2_f16_obs_oj_build_odkn_nonexistent_processed_dir_exits_nonzero_cleanly(
    tmp_path: Path,
) -> None:
    """obs-oj build-odkn fails cleanly without traceback on missing --processed-dir without emitting partial index.md."""
    out_odkn = tmp_path / "odkn_out"
    res = run_cli(
        [
            "obs-oj",
            "build-odkn",
            "--processed-dir",
            str(tmp_path / "missing_processed"),
            "--odkn-dir",
            str(out_odkn),
        ]
    )
    assert res.returncode != 0
    combined = res.stdout + res.stderr
    assert combined.strip() != ""
    assert "Traceback (most recent call last)" not in combined
    assert not (out_odkn / "index.md").exists(), (
        "build-odkn must not emit partial odkn/index.md when --processed-dir is missing"
    )


@pytest.mark.tier2
def test_t2_f16_odkn_validate_nonexistent_path_exits_2() -> None:
    """uv run odkn validate exits with exact code 2 on a nonexistent bundle path."""
    res = run_cli(["odkn", "validate", "--json", "/nonexistent/path/obs_oj_bundle_xyz"])
    assert res.returncode == 2, (
        f"Expected odkn validate exit code 2 on missing path, got {res.returncode}\n"
        f"STDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    )
    combined = (res.stdout + res.stderr).lower()
    assert any(tok in combined for tok in ("not found", "does not exist", "error", "no such"))


@pytest.mark.tier2
def test_t2_f16_obs_oj_all_invalid_flag_exits_nonzero() -> None:
    """obs-oj all exits non-zero cleanly without Python traceback on unknown flag."""
    res = run_cli(["obs-oj", "all", "--totally-invalid-flag-xyz"])
    assert res.returncode != 0
    combined = res.stdout + res.stderr
    assert combined.strip() != ""
    assert "Traceback (most recent call last)" not in combined
