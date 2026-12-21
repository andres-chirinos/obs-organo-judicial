"""Tier 1 Feature Coverage Tests — ODKN Bundle, Computations, Sidecars & CLI (F12-F16).

Strictly opaque-box verification of Plane 0 contracts/distributions, Layer 1 semantic
graph + schema-index, 4 DuckDB Attested Computations, Layer 2/3/drift sidecars + README,
and obs-oj CLI subcommand contracts.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from _helpers import (
    CANONICAL_BASE_URI,
    CANONICAL_CLASSIFICATION_FILES,
    CANONICAL_CROSSWALK_FILES,
    CANONICAL_DATASET_FILES,
    HEX64_CI_RE,
    ODKN_DIR,
    PROJECT_ROOT,
    RFC3339_RE,
    assert_utf8_no_bom_lf,
    extract_fenced_sql,
    iter_concept_mds,
    iter_xodkn_locators,
    load_json,
    parse_frontmatter,
    read_csv_strict,
    resolve_odkn_local_path,
    run_cli,
)

pytestmark = pytest.mark.tier1


def _load_yaml(path: Path) -> Any:
    text = assert_utf8_no_bom_lf(path)
    return yaml.safe_load(text)


def _expand_curie(val: str, prefixes: dict[str, str]) -> str:
    if "://" in val:
        return val
    if ":" in val:
        pfx, local = val.split(":", 1)
        if pfx in prefixes:
            return f"{prefixes[pfx]}{local}"
    return val


# ===========================================================================
# F12 — ODKN Plane 0 Contracts & Vendored Distributions (6 tests)
# ===========================================================================


@pytest.mark.tier1
def test_t1_f12_frictionless_datapackage_yaml_present_in_all_plane0_dirs() -> None:
    """Plane 0 datapackage.yaml exists in datasets/, classifications/, crosswalks/ with resources."""
    expected_mins = {
        "datasets": 14,
        "classifications": 11,
        "crosswalks": 8,
    }
    for subdir, min_res in expected_mins.items():
        dp_path = ODKN_DIR / subdir / "datapackage.yaml"
        dp = _load_yaml(dp_path)
        assert isinstance(dp, dict), f"{dp_path} must parse as a YAML mapping"
        resources = dp.get("resources")
        assert isinstance(resources, list) and len(resources) >= min_res, (
            f"{dp_path} must declare >={min_res} resources, found {len(resources or [])}"
        )
        for res in resources:
            assert isinstance(res, dict), f"Resource must be a mapping in {dp_path}"
            assert isinstance(res.get("name"), str) and res["name"].strip()
            assert isinstance(res.get("path"), str) and res["path"].strip()
            schema = res.get("schema")
            assert (isinstance(schema, str) and schema.strip()) or (
                isinstance(schema, dict) and isinstance(schema.get("fields"), list)
            ), f"Resource {res.get('name')} missing valid schema in {dp_path}"


@pytest.mark.tier1
def test_t1_f12_table_schema_json_files_valid_and_referenced() -> None:
    """Every Plane 0 directory has valid *.schema.json files referenced by datapackage.yaml."""
    total_schemas = 0
    for subdir in ("datasets", "classifications", "crosswalks"):
        sub_path = ODKN_DIR / subdir
        schemas = sorted(sub_path.rglob("*.schema.json"))
        assert len(schemas) >= 1, f"No *.schema.json files found in {sub_path}"
        total_schemas += len(schemas)
        for sp in schemas:
            data = load_json(sp)
            assert isinstance(data, dict), f"{sp} must be a JSON object"
            fields = data.get("fields")
            assert isinstance(fields, list) and len(fields) >= 1, f"{sp} missing non-empty fields[]"
            for fld in fields:
                assert isinstance(fld, dict)
                assert isinstance(fld.get("name"), str) and fld["name"].strip()
                assert isinstance(fld.get("type"), str) and fld["type"].strip()

        dp_path = sub_path / "datapackage.yaml"
        dp = _load_yaml(dp_path)
        for res in dp.get("resources", []):
            sch = res.get("schema")
            if isinstance(sch, str):
                resolved = resolve_odkn_local_path(ODKN_DIR, dp_path, sch)
                assert resolved.is_file(), f"Missing schema referenced by {dp_path}: {sch!r}"

    assert total_schemas >= 33, f"Expected >=33 Table Schema JSON files across Plane 0, found {total_schemas}"


@pytest.mark.tier1
def test_t1_f12_primary_odcs_data_contracts_present_and_valid() -> None:
    """At least one valid ODCS v3 DataContract (*.odcs.yaml) exists and is referenced in datasets/."""
    odcs_files = sorted((ODKN_DIR / "datasets").rglob("*.odcs.yaml"))
    assert len(odcs_files) >= 1, "Expected >=1 primary *.odcs.yaml contract under odkn/datasets/"
    for ofile in odcs_files:
        doc = _load_yaml(ofile)
        assert isinstance(doc, dict), f"ODCS contract {ofile} must be a YAML mapping"
        assert doc.get("kind") == "DataContract", f"Expected kind: DataContract in {ofile}"
        api_ver = str(doc.get("apiVersion", ""))
        assert api_ver.startswith(("v3", "3")), f"Expected ODCS v3 apiVersion in {ofile}, got {api_ver!r}"
        assert doc.get("id") or doc.get("name"), f"ODCS contract {ofile} missing id/name"
        schema = doc.get("schema")
        assert isinstance(schema, (list, dict)) and len(schema) >= 1, (
            f"ODCS contract {ofile} missing non-empty schema"
        )

    referenced = False
    for md_path in iter_concept_mds(ODKN_DIR, "datasets"):
        fm, _, _ = parse_frontmatter(md_path)
        if not fm:
            continue
        for sec, loc in iter_xodkn_locators(fm):
            if sec == "contracts":
                std = str(loc.get("standard", ""))
                p = str(loc.get("path", ""))
                if std.startswith("odcs/") and p.endswith(".odcs.yaml"):
                    referenced = True
    assert referenced, "At least one Dataset .md must reference an *.odcs.yaml with standard odcs/*"


@pytest.mark.tier1
def test_t1_f12_vendored_canonical_csvs_present_utf8_no_bom_lf() -> None:
    """All 34 canonical vendored CSVs exist inside odkn/ with UTF-8 no-BOM LF and >=1 data row."""
    expected_groups = [
        (ODKN_DIR / "datasets" / "data", CANONICAL_DATASET_FILES),
        (ODKN_DIR / "classifications" / "data", CANONICAL_CLASSIFICATION_FILES),
        (ODKN_DIR / "crosswalks" / "data", CANONICAL_CROSSWALK_FILES),
    ]
    for data_dir, filenames in expected_groups:
        for fname in filenames:
            csv_path = data_dir / fname
            cols, rows = read_csv_strict(csv_path)
            assert len(cols) >= 1 and len(rows) >= 1, f"Empty vendored CSV: {csv_path}"


@pytest.mark.tier1
def test_t1_f12_sha256_digests_declared_on_contracts_and_distributions() -> None:
    """Every Dataset, Classification, and Crosswalk declares valid 64-hex SHA-256 digests."""
    digests: list[str] = []
    for subdir in ("datasets", "classifications", "crosswalks"):
        mds = list(iter_concept_mds(ODKN_DIR, subdir))
        assert len(mds) >= 1, f"No concept .md files found in odkn/{subdir}/"
        for md_path in mds:
            fm, _, _ = parse_frontmatter(md_path)
            assert fm is not None, f"Missing frontmatter in {md_path}"
            locs = list(iter_xodkn_locators(fm))
            has_contract_or_meta = any(s in ("contracts", "metadata") for s, _ in locs)
            has_dist = any(s == "distributions" for s, _ in locs)
            assert has_contract_or_meta, f"{md_path} missing x-odkn.contracts/metadata"
            assert has_dist, f"{md_path} missing x-odkn.distributions"
            for sec, loc in locs:
                if sec in ("contracts", "metadata", "distributions") and "sha256" in loc and loc["sha256"] is not None:
                    assert isinstance(loc["sha256"], str), (
                        f"Non-string YAML sha256 in {md_path} ({sec}): {loc['sha256']!r}"
                    )
                    digest = loc["sha256"]
                    assert HEX64_CI_RE.match(digest), (
                        f"Invalid sha256 in {md_path} ({sec}): {digest!r}"
                    )
                    digests.append(digest)
    assert len(digests) >= 34, f"Expected >=34 declared SHA-256 digests, found {len(digests)}"


@pytest.mark.tier1
def test_t1_f12_bundle_within_open_bundle_size_and_file_caps() -> None:
    """Total odkn/ bundle stays strictly under 50 MiB and 2,000 files (50 <= count < 2000)."""
    assert ODKN_DIR.is_dir(), f"Missing odkn/ bundle directory: {ODKN_DIR}"
    total_bytes = 0
    total_files = 0
    for fpath in ODKN_DIR.rglob("*"):
        if ".git" in fpath.relative_to(ODKN_DIR).parts:
            continue
        if fpath.is_file():
            total_files += 1
            total_bytes += fpath.stat().st_size
    assert total_bytes < 50 * 1024 * 1024, (
        f"odkn/ bundle exceeds 50 MiB cap: {total_bytes / (1024 * 1024):.2f} MiB"
    )
    assert 50 <= total_files < 2000, (
        f"odkn/ file count must be in [50, 2000), got {total_files}"
    )


# ===========================================================================
# F13 — ODKN Layer 1 Semantic Graph & schema-index (6 tests)
# ===========================================================================


@pytest.mark.tier1
def test_t1_f13_root_index_md_bundle_metadata_and_x_odkn() -> None:
    """odkn/index.md declares okf_version '0.3', CC-BY-4.0, base_uri, TLP:CLEAR, type_map, prefixes."""
    fm, _, _ = parse_frontmatter(ODKN_DIR / "index.md")
    assert fm is not None, "odkn/index.md must have YAML frontmatter"
    assert isinstance(fm.get("okf_version"), str) and fm["okf_version"] == "0.3", (
        f"okf_version must be string '0.3', got {fm.get('okf_version')!r}"
    )
    assert isinstance(fm.get("title"), str) and fm["title"].strip()
    assert isinstance(fm.get("description"), str) and fm["description"].strip()
    assert fm.get("license") == "CC-BY-4.0", f"Expected CC-BY-4.0 license, got {fm.get('license')!r}"

    xodkn = fm.get("x-odkn")
    assert isinstance(xodkn, dict), "odkn/index.md missing x-odkn mapping"
    assert xodkn.get("base_uri") == CANONICAL_BASE_URI, (
        f"Unexpected base_uri: {xodkn.get('base_uri')!r}"
    )
    assert xodkn.get("tlp_ceiling") == "TLP:CLEAR", (
        f"Expected tlp_ceiling TLP:CLEAR, got {xodkn.get('tlp_ceiling')!r}"
    )

    type_map = xodkn.get("type_map")
    assert isinstance(type_map, dict), "x-odkn missing type_map"
    tm_lower = {str(k).lower(): str(v).lower() for k, v in type_map.items()}
    assert tm_lower.get("classification") == "data", f"type_map must map Classification->data: {type_map}"
    assert tm_lower.get("crosswalk") == "data", f"type_map must map Crosswalk->data: {type_map}"

    prefixes = xodkn.get("prefixes")
    assert isinstance(prefixes, dict) and len(prefixes) >= 4, "x-odkn missing prefixes mapping"
    for pfx in ("skos", "dct", "dcat", "prov"):
        assert pfx in prefixes, f"Missing standard prefix {pfx!r} in odkn/index.md"
    for pfx, uri in prefixes.items():
        assert isinstance(uri, str) and uri.startswith(("http://", "https://")), (
            f"Prefix {pfx!r} must map to http(s) URI, got {uri!r}"
        )


@pytest.mark.tier1
def test_t1_f13_log_md_and_gitattributes_lf_enforcement() -> None:
    """odkn/log.md has no frontmatter with dated heading; odkn/.gitattributes enforces LF."""
    log_path = ODKN_DIR / "log.md"
    log_text = assert_utf8_no_bom_lf(log_path)
    log_fm, _, _ = parse_frontmatter(log_path)
    assert log_fm is None, "odkn/log.md must NOT contain YAML frontmatter"
    assert re.search(r"^##\s+\d{4}-\d{2}-\d{2}\b", log_text, re.M), (
        "odkn/log.md must contain at least one dated '## YYYY-MM-DD' changelog heading"
    )

    ga_text = assert_utf8_no_bom_lf(ODKN_DIR / ".gitattributes")
    assert "eol=lf" in ga_text, "odkn/.gitattributes must enforce eol=lf"


@pytest.mark.tier1
def test_t1_f13_domain_concept_directories_populated_with_valid_types() -> None:
    """All 8 Layer 1 concept directories meet minimum counts and valid OKF metadata."""
    expected = {
        "datasets": (14, "Dataset"),
        "classifications": (11, "Classification"),
        "crosswalks": (8, "Crosswalk"),
        "variables": (8, "Variable"),
        "concepts": (4, "Concept"),
        "metrics": (3, "Metric"),
        "rules": (4, "Rule"),
        "computations": (4, "Attested Computation"),
    }
    for subdir, (min_cnt, expected_type) in expected.items():
        mds = list(iter_concept_mds(ODKN_DIR, subdir))
        assert len(mds) >= min_cnt, (
            f"odkn/{subdir}/ requires >={min_cnt} concepts, found {len(mds)}"
        )
        for md_path in mds:
            fm, _, _ = parse_frontmatter(md_path)
            assert fm is not None, f"Missing frontmatter in {md_path}"
            assert fm.get("type") == expected_type, (
                f"{md_path} expected type={expected_type!r}, got {fm.get('type')!r}"
            )
            assert isinstance(fm.get("title"), str) and fm["title"].strip(), f"Missing title in {md_path}"
            assert isinstance(fm.get("description"), str) and fm["description"].strip(), (
                f"Missing description in {md_path}"
            )
            gen = fm.get("generated")
            assert isinstance(gen, dict), f"Missing generated block in {md_path}"
            assert isinstance(gen.get("by"), str) and gen["by"].strip(), f"Missing generated.by in {md_path}"
            assert isinstance(gen.get("at"), str) and RFC3339_RE.match(gen["at"]), (
                f"Invalid generated.at RFC3339 timestamp in {md_path}: {gen.get('at')!r}"
            )


@pytest.mark.tier1
def test_t1_f13_variables_schema_index_present_and_variable_bindings() -> None:
    """odkn/variables/index.md has Schema Index table and every Variable binds a local resource#field."""
    idx_text = assert_utf8_no_bom_lf(ODKN_DIR / "variables" / "index.md")
    assert "## Schema Index" in idx_text, "odkn/variables/index.md missing '## Schema Index'"
    table_lines = [ln for ln in idx_text.splitlines() if ln.strip().startswith("|")]
    assert len(table_lines) >= 12, (
        f"Expected GFM table with >=10 field rows in odkn/variables/index.md, found {len(table_lines)} lines"
    )
    assert re.search(r"\[[^\]]+\]\([^)]+\.md\)", idx_text), (
        "odkn/variables/index.md must link to local Variable .md files"
    )

    var_mds = list(iter_concept_mds(ODKN_DIR, "variables"))
    assert len(var_mds) >= 8
    for vp in var_mds:
        fm, _, _ = parse_frontmatter(vp)
        assert fm is not None
        res = fm.get("resource")
        assert isinstance(res, str) and "#" in res and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", res), (
            f"Variable {vp} must declare local resource with #fragment, got {res!r}"
        )
        resolve_odkn_local_path(ODKN_DIR, vp, res)


@pytest.mark.tier1
def test_t1_f13_skos_concepts_wikidata_unodc_iccs_and_close_match() -> None:
    """Layer 1 links >=3 Wikidata Q-entities, UNODC ICCS, and >=1 skos:closeMatch relation."""
    root_fm, _, _ = parse_frontmatter(ODKN_DIR / "index.md")
    assert root_fm is not None
    prefixes = dict(root_fm.get("x-odkn", {}).get("prefixes", {}))

    wd_re = re.compile(r"wikidata\.org/(?:entity|wiki)/Q\d+", re.IGNORECASE)
    wd_entities: set[str] = set()
    has_iccs = False
    has_close_match = False

    for md_path in iter_concept_mds(ODKN_DIR):
        fm, body, _ = parse_frontmatter(md_path)
        if not fm:
            continue
        for sec, loc in iter_xodkn_locators(fm):
            if sec == "relations":
                pred = str(loc.get("predicate", ""))
                if pred == "skos:closeMatch" or pred.endswith("closeMatch"):
                    has_close_match = True
                target = str(
                    loc.get("ref") or loc.get("path") or loc.get("target") or loc.get("uri") or ""
                )
                expanded = _expand_curie(target, prefixes)
                m = wd_re.search(expanded)
                if m:
                    wd_entities.add(m.group(0).lower())
                if "iccs" in f"{target} {expanded}".lower():
                    has_iccs = True

        # Also inspect concept body and sources for Wikidata / ICCS citations
        full_text = f"{yaml.safe_dump(fm)} {body}"
        for m in wd_re.finditer(full_text):
            wd_entities.add(m.group(0).lower())
        if re.search(r"\bICCS\b|unodc.*iccs|iccs.*0[123]\d{2}", full_text, re.IGNORECASE):
            has_iccs = True

    assert len(wd_entities) >= 3, (
        f"Expected >=3 distinct Wikidata entity links across Layer 1, found {sorted(wd_entities)}"
    )
    assert has_iccs, "Expected UNODC ICCS reference across Layer 1 concepts/relations"
    assert has_close_match, "Expected >=1 skos:closeMatch relation in x-odkn.relations[]"


@pytest.mark.tier1
def test_t1_f13_upstream_attribution_and_data_quality_rules() -> None:
    """odkn/rules/ documents upstream attribution, st/v1 quarantine, decimal repair, and Ley 348 drift."""
    rule_mds = list(iter_concept_mds(ODKN_DIR, "rules"))
    assert len(rule_mds) >= 4, f"Expected >=4 Rule concepts in odkn/rules/, found {len(rule_mds)}"

    has_attribution = False
    combined_parts: list[str] = []
    for rp in rule_mds:
        text = assert_utf8_no_bom_lf(rp).lower()
        combined_parts.append(text)
        if ("órgano judicial" in text or "organo judicial" in text) and (
            "comité de género" in text
            or "comite de genero" in text
            or "obs.organojudicial.gob.bo" in text
        ):
            has_attribution = True

    combined = "\n".join(combined_parts)
    assert has_attribution, (
        "At least one Rule must attribute Órgano Judicial de Bolivia — Comité de Género"
    )
    assert ("st/v1" in combined or "1:0" in combined) and any(
        tok in combined for tok in ("cuarentena", "quarantine", "celos")
    ), "Rules must document st/v1 1:0 quarantine"
    assert any(tok in combined for tok in ("9.22", "9220", "decimal")) and (
        "348" in combined or "repar" in combined or "repair" in combined
    ), "Rules must document decimal-thousands repair"
    assert "348" in combined and "2026" in combined and ("24" in combined or "20" in combined), (
        "Rules must document Ley 348 longitudinal drift (20->24 offenses)"
    )


# ===========================================================================
# F14 — Tested DuckDB Attested Computations (6 tests)
# ===========================================================================


@pytest.mark.tier1
def test_t1_f14_four_attested_computation_concepts_present() -> None:
    """odkn/computations/ contains >=4 Attested Computation concepts with runtime: duckdb."""
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4, (
        f"Expected >=4 Attested Computation concepts, found {len(comp_mds)}"
    )
    for cp in comp_mds:
        fm, _, _ = parse_frontmatter(cp)
        assert fm is not None
        assert fm.get("type") == "Attested Computation", f"Wrong type in {cp}: {fm.get('type')!r}"
        assert fm.get("runtime") == "duckdb", f"Expected runtime: duckdb in {cp}: {fm.get('runtime')!r}"


@pytest.mark.tier1
def test_t1_f14_every_computation_has_fenced_sql_under_computation_heading() -> None:
    """Every Attested Computation exposes a non-trivial fenced SELECT SQL block under # Computation."""
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4
    for cp in comp_mds:
        sql = extract_fenced_sql(cp)
        assert len(sql) >= 50, f"SQL block in {cp} is too short ({len(sql)} chars)"
        assert re.search(r"\bSELECT\b", sql, re.IGNORECASE), f"SQL block in {cp} missing SELECT"
        assert re.search(r"read_csv|read_parquet|FROM\s+['\"]", sql, re.IGNORECASE), (
            f"SQL block in {cp} should read local CSV/Parquet tables"
        )


def _load_computation_texts() -> list[tuple[Path, str]]:
    comp_mds = list(iter_concept_mds(ODKN_DIR, "computations"))
    assert len(comp_mds) >= 4, f"Expected >=4 computations, found {len(comp_mds)}"
    return [(cp, assert_utf8_no_bom_lf(cp).lower()) for cp in comp_mds]


@pytest.mark.tier1
def test_t1_f14_computation_covers_obs_internal_reconciliation() -> None:
    """At least one Attested Computation reconciles internal OBS sources (st/v1 vs dashboard/Ley 348)."""
    comps = _load_computation_texts()
    matched = any(
        ("feminicidios_microdatos_st" in txt or "st/v1" in txt)
        and ("feminicidios_series" in txt or "delitos_ley348" in txt)
        and any(tok in txt for tok in ("obs_departamentos_a_ine_dpa", "1:0", "unmapped", "gestion"))
        for _, txt in comps
    )
    assert matched, "Missing Attested Computation covering internal OBS reconciliation"


@pytest.mark.tier1
def test_t1_f14_computation_covers_ine_dpa_territorial_join() -> None:
    """At least one Attested Computation joins OBS data to ine-dpa departments/municipalities."""
    comps = _load_computation_texts()
    matched = any(
        ("obs_departamentos_a_ine_dpa" in txt or "obs_municipios_a_ine_dpa" in txt)
        and any(tok in txt for tok in ("ine-dpa", "ine_dpa", "departamentos.csv", "municipios.csv"))
        for _, txt in comps
    )
    assert matched, "Missing Attested Computation covering ine-dpa territorial cross-join"


@pytest.mark.tier1
def test_t1_f14_computation_covers_obscd_crime_and_relation_comparison() -> None:
    """At least one Attested Computation joins OBS data to obscd dim_delitos / dim_demografia."""
    comps = _load_computation_texts()
    matched = any(
        ("obs_delitos_a_obscd" in txt or "obs_relacion_agresor_a_obscd" in txt)
        and any(tok in txt for tok in ("obscd", "dim_delitos", "dim_demografia"))
        for _, txt in comps
    )
    assert matched, "Missing Attested Computation covering obscd crime/relation cross-join"


@pytest.mark.tier1
def test_t1_f14_computation_covers_victim_support_density_vs_reports() -> None:
    """At least one Attested Computation compares directorio_atencion.csv density vs violence reports."""
    comps = _load_computation_texts()
    matched = any(
        "directorio_atencion" in txt
        and any(
            ds in txt
            for ds in ("feminicidios", "delitos_ley348", "infanticidios", "trata_y_trafico")
        )
        for _, txt in comps
    )
    assert matched, "Missing Attested Computation covering victim-support density vs violence reports"


# ===========================================================================
# F15 — ODKN Layer 2/3 Sidecars, Profiling, Packaging & Docs (6 tests)
# ===========================================================================


@pytest.mark.tier1
def test_t1_f15_layer2_access_descriptors_present_schema_v04() -> None:
    """odkn/.odkn/access/ has >=14 schema_version '0.4' descriptors with valid access_kind."""
    access_dir = ODKN_DIR / ".odkn" / "access"
    assert access_dir.is_dir(), f"Missing Layer 2 access dir: {access_dir}"
    files = sorted(access_dir.rglob("*.access.json"))
    assert len(files) >= 14, f"Expected >=14 .access.json descriptors, found {len(files)}"
    valid_kinds = {"tabular-descriptor", "server-sql", "api-stream", "cli-sandbox", "data-service"}
    for fp in files:
        doc = load_json(fp)
        assert doc.get("schema_version") == "0.4", f"Expected schema_version '0.4' in {fp}"
        assert isinstance(doc.get("concept_id"), str) and doc["concept_id"].strip()
        resources = doc.get("resources")
        assert isinstance(resources, list) and len(resources) >= 1, f"Empty resources in {fp}"
        for res in resources:
            assert res.get("access_kind") in valid_kinds, (
                f"Invalid access_kind {res.get('access_kind')!r} in {fp}"
            )


@pytest.mark.tier1
def test_t1_f15_layer3_policy_hints_present_schema_v03_l0_non_authoritative() -> None:
    """odkn/.odkn/policy/ has >=14 schema_version '0.3' L0 non-authoritative policy hints."""
    policy_dir = ODKN_DIR / ".odkn" / "policy"
    assert policy_dir.is_dir(), f"Missing Layer 3 policy dir: {policy_dir}"
    files = sorted(policy_dir.rglob("*.policy.json"))
    assert len(files) >= 14, f"Expected >=14 .policy.json files, found {len(files)}"
    for fp in files:
        doc = load_json(fp)
        assert doc.get("schema_version") == "0.3", f"Expected schema_version '0.3' in {fp}"
        assert doc.get("authoritative") is False, f"Policy must have authoritative: false in {fp}"
        assert doc.get("access_tier_hint") == "L0", f"Expected access_tier_hint 'L0' in {fp}"
        cg = doc.get("client_guardrails")
        assert isinstance(cg, dict), f"Missing client_guardrails in {fp}"
        assert isinstance(cg.get("allow_external_llm_context"), bool)
        assert isinstance(cg.get("has_personal_data"), bool)


@pytest.mark.tier1
def test_t1_f15_drift_run_heartbeat_json_valid() -> None:
    """odkn/.odkn/drift/_run.json exists and matches odkn-drift runHeartbeat schema."""
    run_path = ODKN_DIR / ".odkn" / "drift" / "_run.json"
    doc = load_json(run_path)
    assert isinstance(doc, dict), "_run.json must be a JSON object"
    assert isinstance(doc.get("run_at"), str) and RFC3339_RE.match(doc["run_at"]), (
        f"Invalid run_at timestamp: {doc.get('run_at')!r}"
    )
    sha = doc.get("git_main_sha")
    assert isinstance(sha, str) and re.match(r"^[a-fA-F0-9]{40,64}$", sha), (
        f"Invalid git_main_sha in _run.json: {sha!r}"
    )
    assert isinstance(doc.get("concepts_checked"), int) and doc["concepts_checked"] > 0
    assert isinstance(doc.get("drifted_count"), int) and doc["drifted_count"] >= 0
    assert doc.get("error_count") == 0, f"Expected error_count == 0 in _run.json, got {doc.get('error_count')}"


@pytest.mark.tier1
def test_t1_f15_drift_concept_profiles_present_with_observed_profile() -> None:
    """odkn/.odkn/drift/ contains >=14 valid concept profiles with >=10 observed_profile blocks."""
    drift_dir = ODKN_DIR / ".odkn" / "drift"
    assert drift_dir.is_dir(), f"Missing drift directory: {drift_dir}"
    files = sorted(p for p in drift_dir.rglob("*.json") if p.name != "_run.json")
    assert len(files) >= 14, f"Expected >=14 concept drift files, found {len(files)}"
    observed_count = 0
    for fp in files:
        doc = load_json(fp)
        assert isinstance(doc.get("concept_id"), str) and doc["concept_id"].strip()
        assert isinstance(doc.get("checked_at"), str) and RFC3339_RE.match(doc["checked_at"])
        assert doc.get("status") == "ok", f"Unexpected drift status in {fp}: {doc.get('status')!r}"
        assert doc.get("evidence_class") == "observed_attestation", (
            f"Unexpected evidence_class in {fp}: {doc.get('evidence_class')!r}"
        )
        dists = doc.get("distributions")
        assert isinstance(dists, list) and len(dists) >= 1, (
            f"Expected non-empty distributions[] in {fp}"
        )
        for dist in dists:
            assert isinstance(dist, dict), f"Invalid distribution entry in {fp}: {dist!r}"
            assert isinstance(dist.get("target_ref"), str) and dist["target_ref"].strip(), (
                f"Missing target_ref in {fp}: {dist!r}"
            )
            obs = dist.get("observed_profile")
            if isinstance(obs, dict):
                assert isinstance(obs.get("profiled_at"), str) and RFC3339_RE.match(
                    obs["profiled_at"]
                ), f"Invalid observed_profile.profiled_at in {fp}: {obs.get('profiled_at')!r}"
                rc = obs.get("row_count")
                if rc is not None:
                    assert type(rc) is int and rc >= 0, (
                        f"Invalid observed_profile.row_count in {fp}: {rc!r}"
                    )
                    observed_count += 1
    assert observed_count >= 10, f"Expected >=10 observed_profile blocks, found {observed_count}"


@pytest.mark.tier1
def test_t1_f15_readme_documents_pipeline_and_datos_bo_bundles_yaml_snippet() -> None:
    """README.md is UTF-8 no-BOM LF, documents obs-oj CLI, and includes datos-bo bundles.yaml snippet."""
    readme = assert_utf8_no_bom_lf(PROJECT_ROOT / "README.md")
    assert len(readme) >= 500, f"README.md too short ({len(readme)} chars)"
    for tok in ("obs-oj", "extract", "transform", "build-odkn"):
        assert tok in readme, f"README.md missing pipeline token {tok!r}"
    assert "bundles.yaml" in readme, "README.md missing datos-bo/bundles.yaml registration snippet"
    assert "obs-organo-judicial" in readme, "README.md missing obs-organo-judicial repo reference"
    assert "subpath: odkn" in readme, "README.md missing 'subpath: odkn' in bundles.yaml snippet"


@pytest.mark.tier1
def test_t1_f15_odkn_cli_and_validate_okf_script_available() -> None:
    """scripts/validate_okf.py exists and uv run odkn --help exposes all required commands."""
    assert (PROJECT_ROOT / "scripts" / "validate_okf.py").is_file()
    res = run_cli(["odkn", "--help"])
    assert res.returncode == 0, f"odkn --help failed:\n{res.stdout}\n{res.stderr}"
    for cmd in ("validate", "check-crosswalk", "schema-index", "profile", "pack", "verify", "mcp"):
        assert cmd in res.stdout, f"Expected command {cmd!r} in odkn --help"


# ===========================================================================
# F16 — Reproducible CLI Pipeline (obs-oj) (4 tests)
# ===========================================================================


@pytest.mark.tier1
def test_t1_f16_obs_oj_root_help_lists_all_four_subcommands() -> None:
    """uv run obs-oj --help exits 0 and lists extract, transform, build-odkn, all."""
    res = run_cli(["obs-oj", "--help"])
    assert res.returncode == 0, f"obs-oj --help failed:\n{res.stdout}\n{res.stderr}"
    for sub in ("extract", "transform", "build-odkn", "all"):
        assert sub in res.stdout, f"Missing subcommand {sub!r} in obs-oj --help"


@pytest.mark.tier1
def test_t1_f16_obs_oj_build_odkn_help_documents_options() -> None:
    """uv run obs-oj build-odkn --help documents --processed-dir, --raw-dir, --ref-dir, --odkn-dir."""
    res = run_cli(["obs-oj", "build-odkn", "--help"])
    assert res.returncode == 0, f"obs-oj build-odkn --help failed:\n{res.stdout}\n{res.stderr}"
    for opt in ("--processed-dir", "--raw-dir", "--ref-dir", "--odkn-dir"):
        assert opt in res.stdout, f"Missing option {opt!r} in build-odkn --help"


@pytest.mark.tier1
def test_t1_f16_obs_oj_all_help_documents_skip_extract() -> None:
    """uv run obs-oj all --help documents --skip-extract."""
    res = run_cli(["obs-oj", "all", "--help"])
    assert res.returncode == 0, f"obs-oj all --help failed:\n{res.stdout}\n{res.stderr}"
    assert "--skip-extract" in res.stdout, "Missing '--skip-extract' in all --help"


@pytest.mark.tier1
def test_t1_f16_pyproject_declares_obs_oj_console_script() -> None:
    """pyproject.toml exposes obs-oj console script pointing to an existing src/ module with odkn & duckdb deps."""
    raw = assert_utf8_no_bom_lf(PROJECT_ROOT / "pyproject.toml")
    data = tomllib.loads(raw)
    proj = data.get("project", {})
    scripts = proj.get("scripts", {})
    assert isinstance(scripts, dict) and "obs-oj" in scripts, (
        "pyproject.toml missing [project.scripts] entry for 'obs-oj'"
    )
    target = str(scripts["obs-oj"]).strip()
    assert ":" in target, f"Invalid console script target for obs-oj: {target!r}"
    mod_path, attr = target.split(":", 1)
    assert mod_path.strip() and attr.strip(), f"Malformed obs-oj entry point: {target!r}"
    candidate_mod = PROJECT_ROOT / "src" / Path(*mod_path.split(".")).with_suffix(".py")
    candidate_pkg = PROJECT_ROOT / "src" / Path(*mod_path.split(".")) / "__init__.py"
    assert candidate_mod.is_file() or candidate_pkg.is_file(), (
        f"obs-oj entry point module {mod_path!r} not found under {PROJECT_ROOT / 'src'}"
    )
    deps_blob = " ".join(str(d).lower() for d in proj.get("dependencies", []))
    assert "odkn" in deps_blob, f"odkn dependency missing from pyproject.toml: {deps_blob}"
    assert "duckdb" in deps_blob, f"duckdb dependency missing from pyproject.toml: {deps_blob}"
