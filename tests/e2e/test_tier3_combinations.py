"""Tier 3 Cross-Feature Combination Tests (20 pairwise interactions).

Strictly opaque-box verification of cross-stage invariants linking raw manifests,
processed tables, Parquet mirrors, external Bolivian DataMesh reference snapshots,
Plane 0 contracts/distributions, Layer 1 semantic graph/variables/rules/computations,
and Layer 2/3/drift sidecars.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import unquote

import pytest
import yaml

from _helpers import (
    CANONICAL_CLASSIFICATION_FILES,
    CANONICAL_CROSSWALK_FILES,
    CANONICAL_DATASET_FILES,
    CLASSIFICATIONS_DIR,
    CROSSWALKS_DIR,
    DATASETS_DIR,
    INE_DEPT_CODES,
    ODKN_DIR,
    PARQUET_DIR,
    PROCESSED_DIR,
    RAW_DIR,
    assert_utf8_no_bom_lf,
    contains_ipi_or_spam,
    find_col,
    find_count_col,
    find_ref_csv,
    iter_xodkn_locators,
    load_all_concepts,
    load_json,
    norm_text,
    parquet_columns,
    parquet_row_count,
    parse_frontmatter,
    parse_int_strict,
    parse_iso_date,
    read_csv_rows,
    read_csv_strict,
    resolve_odkn_local_path,
    run_cli,
    sha256_file,
)

pytestmark = pytest.mark.tier3


def _load_schema_fields(contract_path: Path, resource_name: str | None = None) -> set[str]:
    """Extract field/column names from a Frictionless datapackage, Table Schema JSON, or ODCS YAML."""
    suffix = contract_path.name.lower()
    if suffix.endswith(".schema.json"):
        data = load_json(contract_path)
        return {str(f["name"]) for f in data.get("fields", []) if isinstance(f, dict) and "name" in f}
    if suffix.endswith(("datapackage.yaml", "datapackage.yml")):
        dp = yaml.safe_load(assert_utf8_no_bom_lf(contract_path))
        fields: set[str] = set()
        for res in (dp or {}).get("resources", []):
            if resource_name is None or res.get("name") == resource_name:
                sch = res.get("schema")
                if isinstance(sch, dict):
                    fields.update(
                        str(f["name"])
                        for f in sch.get("fields", [])
                        if isinstance(f, dict) and "name" in f
                    )
                elif isinstance(sch, str):
                    sch_path = resolve_odkn_local_path(ODKN_DIR, contract_path, sch)
                    fields.update(_load_schema_fields(sch_path))
        return fields
    if suffix.endswith(".odcs.yaml") or suffix.endswith(".odcs.yml"):
        doc = yaml.safe_load(assert_utf8_no_bom_lf(contract_path))
        schema = (doc or {}).get("schema")
        fields: set[str] = set()
        if isinstance(schema, list):
            for tbl in schema:
                if not isinstance(tbl, dict):
                    continue
                if resource_name and tbl.get("name") != resource_name:
                    continue
                for prop in tbl.get("properties") or tbl.get("columns") or []:
                    if isinstance(prop, dict) and prop.get("name"):
                        fields.add(str(prop["name"]))
        elif isinstance(schema, dict):
            for tname, tbl in schema.items():
                if resource_name and tname != resource_name:
                    continue
                if isinstance(tbl, dict):
                    props = tbl.get("properties") or tbl.get("columns") or []
                    if isinstance(props, list):
                        for prop in props:
                            if isinstance(prop, dict) and prop.get("name"):
                                fields.add(str(prop["name"]))
                    elif isinstance(props, dict):
                        fields.update(str(k) for k in props.keys())
        return fields
    return set()


# ---------------------------------------------------------------------------
# 1. F01-F05 <-> F09 <-> F12: Raw -> Processed -> ODKN Traceability
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_raw_manifest_to_processed_and_odkn_traceability() -> None:
    """Raw manifest tiers verify on disk and all 15 processed datasets match odkn/ SHA-256 & rows."""
    manifest = load_json(RAW_DIR / "manifest.json")
    artifacts = manifest["artifacts"]
    tiers_present = {a["tier"] for a in artifacts}
    required_tiers = {
        "tier1_media",
        "tier1_dashboard",
        "tier1_st_v1",
        "tier2_bj",
        "tier2_sentencias",
        "tier2_jurisprudencia_pdf_index",
        "tier2_dlp",
        "tier2_ninja_tables",
    }
    assert required_tiers.issubset(tiers_present), (
        f"Missing raw manifest tiers: {sorted(required_tiers - tiers_present)}"
    )
    for art in artifacts:
        fpath = RAW_DIR / art["path"]
        assert fpath.is_file(), f"Missing raw artifact: {fpath}"
        assert fpath.stat().st_size == art["byte_size"]
        assert sha256_file(fpath) == art["sha256"]

    for fname in CANONICAL_DATASET_FILES:
        proc_csv = DATASETS_DIR / fname
        odkn_csv = ODKN_DIR / "datasets" / "data" / fname
        assert sha256_file(proc_csv) == sha256_file(odkn_csv), (
            f"SHA-256 drift between data/processed/datasets/{fname} and odkn/datasets/data/{fname}"
        )
        _, p_rows = read_csv_strict(proc_csv)
        _, o_rows = read_csv_strict(odkn_csv)
        assert len(p_rows) == len(o_rows)


# ---------------------------------------------------------------------------
# 2. F12 <-> F13: ODKN Distributions & Contracts SHA-256 Integrity
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_odkn_distributions_and_contracts_sha256_integrity() -> None:
    """Every x-odkn distribution/contract/metadata local path + sha256 (+ byte_size) matches disk."""
    concepts = load_all_concepts(ODKN_DIR)
    checked = 0
    for cid, info in concepts.items():
        fm = info["frontmatter"]
        if not fm or fm.get("type") not in ("Dataset", "Classification", "Crosswalk"):
            continue
        for sec, loc in iter_xodkn_locators(fm):
            if sec not in ("distributions", "contracts", "metadata"):
                continue
            if "sha256" in loc and loc["sha256"] is not None:
                assert isinstance(loc["sha256"], str), (
                    f"Non-string YAML sha256 in {cid} ({sec}): "
                    f"{loc['sha256']!r} ({type(loc['sha256']).__name__})"
                )
            p = loc.get("path")
            digest = loc.get("sha256")
            if isinstance(p, str) and not p.startswith(("http://", "https://")) and isinstance(digest, str):
                target = resolve_odkn_local_path(ODKN_DIR, info["path"], p)
                assert target.is_file(), f"Missing file {p!r} declared in {cid}"
                assert sha256_file(target) == digest.lower(), f"SHA-256 mismatch in {cid} ({sec}: {p})"
                if isinstance(loc.get("byte_size"), int):
                    assert target.stat().st_size == loc["byte_size"], (
                        f"byte_size mismatch in {cid} ({sec}: {p})"
                    )
                checked += 1
    assert checked >= 34, f"Expected >=34 verified local hashes across Layer 1 concepts, got {checked}"


# ---------------------------------------------------------------------------
# 3. F12 <-> F13: Variable Resource Fragments Resolve in Plane 0 Contracts
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_variable_resource_fragments_resolve_in_plane0_contracts() -> None:
    """Every Variable concept's resource#fragment resolves to an actual field in its Plane 0 contract."""
    concepts = load_all_concepts(ODKN_DIR)
    variables = {cid: c for cid, c in concepts.items() if (c["frontmatter"] or {}).get("type") == "Variable"}
    assert len(variables) >= 8, f"Expected >=8 Variable concepts, found {len(variables)}"

    for cid, info in variables.items():
        res = info["frontmatter"].get("resource")
        assert (
            isinstance(res, str)
            and "#" in res
            and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", res)
        ), f"Variable {cid} missing valid local resource#fragment: {res!r}"
        raw_path, fragment = res.split("#", 1)
        contract_path = resolve_odkn_local_path(ODKN_DIR, info["path"], raw_path)
        assert contract_path.is_file(), f"Variable {cid} points to missing contract: {raw_path!r}"

        frag_clean = fragment.lstrip("/")
        parts = [unquote(p) for p in frag_clean.split("/") if p]
        assert parts, f"Empty fragment in Variable {cid}: {res!r}"

        cname = contract_path.name.lower()
        if cname.endswith(("datapackage.yaml", "datapackage.yml")):
            if fragment.startswith("/fields/") or len(parts) == 1:
                field_name = parts[-1]
                fields = _load_schema_fields(contract_path)
            else:
                res_name, field_name = parts[0], parts[-1]
                fields = _load_schema_fields(contract_path, resource_name=res_name)
            assert field_name in fields, (
                f"Variable {cid} field {field_name!r} not found in {contract_path} ({fragment!r}): {sorted(fields)}"
            )
        elif cname.endswith(".schema.json"):
            field_name = parts[-1]
            fields = _load_schema_fields(contract_path)
            assert field_name in fields, (
                f"Variable {cid} field {field_name!r} not found in {contract_path}: {sorted(fields)}"
            )
        elif cname.endswith((".odcs.yaml", ".odcs.yml")):
            field_name = parts[-1]
            tbl_name = parts[1] if len(parts) >= 4 and parts[0] == "schema" else None
            fields = _load_schema_fields(contract_path, resource_name=tbl_name)
            assert field_name in fields, (
                f"Variable {cid} column {field_name!r} not found in {contract_path}: {sorted(fields)}"
            )
        else:
            field_name = parts[-1]
            fields = _load_schema_fields(contract_path)
            assert field_name in fields, (
                f"Variable {cid} field {field_name!r} could not be resolved in unsupported contract {contract_path}"
            )


# ---------------------------------------------------------------------------
# 4. F12 <-> F13: variables/index.md Synced & odkn schema-index --check
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_variables_index_synced_with_variables_and_cli_check() -> None:
    """odkn/variables/index.md has no frontmatter, links every Variable, and passes schema-index --check."""
    idx_path = ODKN_DIR / "variables" / "index.md"
    idx_text = assert_utf8_no_bom_lf(idx_path)
    fm, _, _ = parse_frontmatter(idx_path)
    assert fm is None, "odkn/variables/index.md must have no frontmatter (OKF E004)"
    assert "## Schema Index" in idx_text

    concepts = load_all_concepts(ODKN_DIR)
    var_files = [c["path"].name for c in concepts.values() if (c["frontmatter"] or {}).get("type") == "Variable"]
    assert len(var_files) >= 8
    for vname in var_files:
        assert vname in idx_text, f"Variable {vname} missing from odkn/variables/index.md"

    res = run_cli(["odkn", "schema-index", "--check", str(ODKN_DIR)])
    assert res.returncode == 0, (
        f"odkn schema-index --check failed ({res.returncode}):\n{res.stdout}\n{res.stderr}"
    )


# ---------------------------------------------------------------------------
# 5. F06 <-> F11: obs_departamentos_a_ine_dpa <-> ine-dpa departamentos.csv
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_dept_crosswalk_targets_align_with_ine_dpa_departamentos() -> None:
    """Department crosswalk targets match ine-dpa departamentos.csv 01..09; 1:0 rows have rule_ref."""
    ref_cols, ref_rows = read_csv_rows(find_ref_csv("departamentos.csv"), strict_encoding=False)
    code_col = "codigo_ine" if "codigo_ine" in ref_cols else ref_cols[0]
    ref_codes = {r[code_col].strip() for r in ref_rows}
    assert ref_codes == INE_DEPT_CODES

    _, cw_rows = read_csv_strict(ODKN_DIR / "crosswalks" / "data" / "obs_departamentos_a_ine_dpa.csv")
    mapped_targets: set[str] = set()
    quarantined = 0
    for r in cw_rows:
        card = r["cardinality"].strip()
        tgt = r["target_code"].strip()
        if card == "1:0":
            assert tgt == "" and r["rule_ref"].strip() != ""
            quarantined += 1
        else:
            assert tgt in ref_codes, f"Department target {tgt!r} not in ine-dpa departamentos.csv"
            mapped_targets.add(tgt)
    assert mapped_targets == INE_DEPT_CODES
    assert quarantined >= 3


# ---------------------------------------------------------------------------
# 6. F06 <-> F11: obs_municipios_a_ine_dpa <-> ine-dpa municipios.csv
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_municipio_crosswalk_targets_align_with_ine_dpa_municipios() -> None:
    """Municipality crosswalk targets exist in ine-dpa municipios.csv; numeric st/v1 shifts are 1:0."""
    ref_cols, ref_rows = read_csv_rows(find_ref_csv("municipios.csv"), strict_encoding=False)
    code_col = "codigo_ine" if "codigo_ine" in ref_cols else ref_cols[0]
    ref_codes = {r[code_col].strip() for r in ref_rows}
    assert len(ref_codes) == 343

    _, cw_rows = read_csv_strict(ODKN_DIR / "crosswalks" / "data" / "obs_municipios_a_ine_dpa.csv")
    mapped = set()
    for r in cw_rows:
        src = r["source_code"].strip()
        tgt = r["target_code"].strip()
        card = r["cardinality"].strip()
        if src.isdigit():
            assert card == "1:0" and tgt == "", f"Numeric shifted municipio {src!r} must be 1:0"
        elif card != "1:0":
            assert re.match(r"^\d{6}$", tgt) and tgt in ref_codes, (
                f"Municipality target {tgt!r} not in ine-dpa municipios.csv"
            )
            mapped.add(tgt)
    assert len(mapped) >= 40


# ---------------------------------------------------------------------------
# 7. F06 <-> F10 <-> F11: obs_delitos_a_obscd <-> obscd dim_delitos.csv
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_delitos_crosswalk_targets_align_with_obscd_dim_delitos() -> None:
    """Crime crosswalk targets exist in obscd dim_delitos.csv with explicit 1:0 for OBS-exclusive crimes."""
    ref_cols, ref_rows = read_csv_rows(find_ref_csv("dim_delitos.csv"), strict_encoding=False)
    code_col = "delito_concepto_id" if "delito_concepto_id" in ref_cols else ref_cols[0]
    valid_codes = {r[code_col].strip() for r in ref_rows}

    _, cw_rows = read_csv_strict(ODKN_DIR / "crosswalks" / "data" / "obs_delitos_a_obscd.csv")
    mapped = set()
    has_1_0 = False
    for r in cw_rows:
        card = r["cardinality"].strip()
        tgt = r["target_code"].strip()
        if card == "1:0":
            assert tgt == ""
            has_1_0 = True
        else:
            assert tgt in valid_codes, f"Invented obscd crime code {tgt!r} not in dim_delitos.csv"
            mapped.add(tgt)
    assert {"DELITO:FEMINICIDIO", "DELITO:INFANTICIDIO"}.issubset(mapped)
    assert has_1_0, "Expected explicit 1:0 row for OBS-exclusive crimes (e.g. Acoso Político)"


# ---------------------------------------------------------------------------
# 8. F06 <-> F10 <-> F11: obs_relacion_agresor_a_obscd <-> obscd dim_demografia
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_relacion_agresor_crosswalk_aligns_with_obscd_dim_demografia() -> None:
    """Aggressor-relation crosswalk targets are valid REL:* codes in obscd dim_demografia.csv."""
    ref_cols, ref_rows = read_csv_rows(find_ref_csv("dim_demografia.csv"), strict_encoding=False)
    code_col = "demografia_concepto_id" if "demografia_concepto_id" in ref_cols else ref_cols[0]
    valid_codes = {r[code_col].strip() for r in ref_rows}

    _, cw_rows = read_csv_strict(ODKN_DIR / "crosswalks" / "data" / "obs_relacion_agresor_a_obscd.csv")
    mapped = set()
    for r in cw_rows:
        card = r["cardinality"].strip()
        assert card in {"1:1", "N:1", "1:0"}
        tgt = r["target_code"].strip()
        if card != "1:0":
            assert tgt.startswith("REL:") and tgt in valid_codes, (
                f"Invalid REL target {tgt!r} in obs_relacion_agresor_a_obscd.csv"
            )
            mapped.add(tgt)
    assert len(mapped) >= 4


# ---------------------------------------------------------------------------
# 9. F06 <-> F10 <-> F11: obs_edad_a_obscd <-> obscd dim_demografia
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_edad_crosswalk_aligns_with_obscd_dim_demografia() -> None:
    """Age crosswalk targets are valid EDAD:* codes in obscd dim_demografia with pediatric N:1 rollup."""
    ref_cols, ref_rows = read_csv_rows(find_ref_csv("dim_demografia.csv"), strict_encoding=False)
    code_col = "demografia_concepto_id" if "demografia_concepto_id" in ref_cols else ref_cols[0]
    valid_codes = {r[code_col].strip() for r in ref_rows}

    _, cw_rows = read_csv_strict(ODKN_DIR / "crosswalks" / "data" / "obs_edad_a_obscd.csv")
    pediatric_rows = 0
    for r in cw_rows:
        card = r["cardinality"].strip()
        assert card in {"1:1", "N:1", "1:0"}
        tgt = r["target_code"].strip()
        if card != "1:0":
            assert tgt.startswith("EDAD:") and tgt in valid_codes, (
                f"Invalid EDAD target {tgt!r} in obs_edad_a_obscd.csv"
            )
            if tgt == "EDAD:00_17":
                pediatric_rows += 1
    assert pediatric_rows >= 2, "Expected >=2 pediatric bands rolling up to EDAD:00_17"


# ---------------------------------------------------------------------------
# 10. F10 <-> F11: Internal Canonical Crosswalks <-> Local Classifications
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_internal_canonical_crosswalks_align_with_local_classifications() -> None:
    """Internal procedural-status and cause-of-death crosswalks target 100% valid local Classification codes."""
    pairs = [
        ("obs_estados_causa_canonico.csv", "estados_causa_judicial.csv"),
        ("obs_causa_muerte_canonico.csv", "causas_muerte_violenta.csv"),
    ]
    for cw_name, cls_name in pairs:
        _, cls_rows = read_csv_strict(ODKN_DIR / "classifications" / "data" / cls_name)
        valid = {r["code"].strip() for r in cls_rows}
        _, cw_rows = read_csv_strict(ODKN_DIR / "crosswalks" / "data" / cw_name)
        mapped = 0
        for r in cw_rows:
            if r["cardinality"].strip() != "1:0":
                tgt = r["target_code"].strip()
                assert tgt in valid, f"{cw_name} target {tgt!r} missing from {cls_name}"
                mapped += 1
        assert mapped >= 5


# ---------------------------------------------------------------------------
# 11. F07/F09 <-> F10 <-> F11: Ley 348 Longitudinal Crosswalk <-> Dataset
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_ley348_longitudinal_crosswalk_consistent_with_dataset() -> None:
    """delitos_ley348.csv (2013-2026 repaired integers) aligns with obs_ley348_2013_2025_a_2026.csv."""
    cols, rows = read_csv_strict(ODKN_DIR / "datasets" / "data" / "delitos_ley348.csv")
    ycol = find_col(cols, ["gestion", "anio", "year"], contains=["gestion", "anio", "year"])
    cnt_col = find_count_col(cols)
    off_col = find_col(cols, ["delito", "delito_raw", "tipo_delito"], contains=["delito"])
    assert ycol and cnt_col
    years: set[int] = set()
    dataset_offenses: set[str] = set()
    for r in rows:
        m = re.search(r"\b(20\d{2})\b", r[ycol])
        if m:
            years.add(int(m.group(1)))
        if r[cnt_col].strip():
            parse_int_strict(r[cnt_col])
        if off_col:
            off_norm = norm_text(r[off_col])
            if off_norm and off_norm not in ("total", "todos", "all", "total general"):
                dataset_offenses.add(off_norm)
    assert years == set(range(2013, 2027))

    _, cw_rows = read_csv_strict(ODKN_DIR / "crosswalks" / "data" / "obs_ley348_2013_2025_a_2026.csv")
    assert len(cw_rows) >= 20
    sources: set[str] = set()
    targets: set[str] = set()
    for r in cw_rows:
        card = r["cardinality"].strip()
        assert card in {"1:1", "N:1", "1:0"}
        src = r["source_code"].strip()
        tgt = r["target_code"].strip()
        assert src, "Empty source_code in obs_ley348_2013_2025_a_2026.csv"
        sources.add(src)
        if card == "1:0":
            assert tgt == "", f"1:0 row must have empty target_code in Ley 348 crosswalk, got {tgt!r}"
        else:
            assert tgt, f"Non-1:0 row missing target_code in Ley 348 crosswalk for {src!r}"
            targets.add(tgt)
        vfrom = parse_iso_date(r["valid_from"])
        if r["valid_to"].strip():
            assert vfrom < parse_iso_date(r["valid_to"])

    assert max(len(sources), len(targets)) >= 24, (
        f"Expected >=24 distinct offenses on expanded 2026 side of Ley 348 crosswalk, "
        f"got sources={len(sources)}, targets={len(targets)}"
    )
    assert min(len(sources), len(targets)) >= 18, (
        f"Expected >=18 distinct offenses on 2013-2025 baseline side of Ley 348 crosswalk, "
        f"got sources={len(sources)}, targets={len(targets)}"
    )

    if off_col:
        assert len(dataset_offenses) >= 20, (
            f"Expected >=20 distinct offenses in delitos_ley348.csv, found {len(dataset_offenses)}"
        )
        ds_blob = " ".join(dataset_offenses)
        cw_blob = norm_text(" ".join(sources | targets))
        core_stems = ("feminicidio", "violencia", "violacion", "aborto", "estupro", "acoso")
        linked = [stem for stem in core_stems if stem in ds_blob and stem in cw_blob]
        assert len(linked) >= 5, (
            f"Expected >=5 shared Ley 348 statutory offense stems between delitos_ley348.csv "
            f"and obs_ley348_2013_2025_a_2026.csv, matched only {linked}"
        )


# ---------------------------------------------------------------------------
# 12. F07 <-> F13 <-> F14: Reconciliation Report <-> Rules <-> Computations
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_reconciliation_report_aligned_with_rules_and_computations() -> None:
    """reconciliation_report.json anomalies align with Layer 1 Rules and Reconciliation Computation."""
    report = load_json(PROCESSED_DIR / "reconciliation_report.json")
    rblob = json.dumps(report, ensure_ascii=False).lower()
    assert "9220" in rblob and "1183" in rblob

    concepts = load_all_concepts(ODKN_DIR)
    rules = [c for c in concepts.values() if (c["frontmatter"] or {}).get("type") == "Rule"]
    comps = [c for c in concepts.values() if (c["frontmatter"] or {}).get("type") == "Attested Computation"]
    assert len(rules) >= 4
    assert len(comps) >= 4

    rules_blob = "\n".join(c["body"].lower() for c in rules)
    assert "1:0" in rules_blob or "cuarentena" in rules_blob or "quarantine" in rules_blob
    assert "348" in rules_blob

    comps_blob = "\n".join(c["body"].lower() for c in comps)
    assert "feminicidios_microdatos_st" in comps_blob
    assert "feminicidios_series" in comps_blob or "delitos_ley348" in comps_blob


# ---------------------------------------------------------------------------
# 13. F13 <-> F15: Layer 1 Datasets <-> Layer 2 Access Sidecars (1:1 Parity)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_layer1_datasets_covered_by_layer2_access_sidecars() -> None:
    """Every Layer 1 Dataset has a v0.4 .access.json sidecar and zero orphan access sidecars exist."""
    concepts = load_all_concepts(ODKN_DIR)
    dataset_ids = {cid for cid, c in concepts.items() if (c["frontmatter"] or {}).get("type") == "Dataset"}
    assert len(dataset_ids) >= 14

    access_dir = ODKN_DIR / ".odkn" / "access"
    access_files = sorted(access_dir.rglob("*.access.json"))
    access_ids: set[str] = set()
    for fp in access_files:
        doc = load_json(fp)
        assert doc.get("schema_version") == "0.4"
        cid = doc["concept_id"]
        assert cid in concepts, f"Orphan Layer 2 sidecar {fp}: concept_id {cid!r} not in Layer 1"
        access_ids.add(cid)

    missing = dataset_ids - access_ids
    assert not missing, f"Layer 1 Datasets missing Layer 2 .access.json sidecars: {sorted(missing)}"


# ---------------------------------------------------------------------------
# 14. F13 <-> F15: Layer 1 Datasets <-> Layer 3 Policy Sidecars (1:1 Parity)
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_layer1_datasets_covered_by_layer3_policy_sidecars() -> None:
    """Every Layer 1 Dataset has a v0.3 L0 non-authoritative .policy.json and zero orphans exist."""
    concepts = load_all_concepts(ODKN_DIR)
    dataset_ids = {cid for cid, c in concepts.items() if (c["frontmatter"] or {}).get("type") == "Dataset"}
    assert len(dataset_ids) >= 14

    policy_dir = ODKN_DIR / ".odkn" / "policy"
    policy_files = sorted(policy_dir.rglob("*.policy.json"))
    policy_ids: set[str] = set()
    for fp in policy_files:
        doc = load_json(fp)
        assert doc.get("schema_version") == "0.3"
        assert doc.get("authoritative") is False
        assert doc.get("access_tier_hint") == "L0"
        assert doc["client_guardrails"]["allow_external_llm_context"] is True
        cid = doc["concept_id"]
        assert cid in concepts, f"Orphan Layer 3 policy {fp}: concept_id {cid!r} not in Layer 1"
        policy_ids.add(cid)

    missing = dataset_ids - policy_ids
    assert not missing, f"Layer 1 Datasets missing Layer 3 .policy.json sidecars: {sorted(missing)}"


# ---------------------------------------------------------------------------
# 15. F12 <-> F13 <-> F15: Drift Profiles <-> Layer 1 Concepts & Row Counts
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_drift_profiles_aligned_with_layer1_concepts_and_row_counts() -> None:
    """Drift profiles map to valid Layer 1 concepts, stay <=16 KiB, and match CSV row counts."""
    concepts = load_all_concepts(ODKN_DIR)
    drift_dir = ODKN_DIR / ".odkn" / "drift"
    run_doc = load_json(drift_dir / "_run.json")
    assert run_doc.get("error_count") == 0

    drift_files = sorted(p for p in drift_dir.rglob("*.json") if p.name != "_run.json")
    assert len(drift_files) >= 14
    checked_row_counts = 0
    for fp in drift_files:
        assert fp.stat().st_size <= 16 * 1024
        doc = load_json(fp)
        cid = doc["concept_id"]
        assert cid in concepts, f"Orphan drift profile {fp}: {cid!r}"

        dists = doc.get("distributions")
        assert isinstance(dists, list) and len(dists) >= 1, (
            f"Drift profile {fp} missing distributions[]"
        )

        # Pre-resolve local CSV distributions declared by this Layer 1 concept for fallback matching
        concept_csvs = [
            resolve_odkn_local_path(ODKN_DIR, concepts[cid]["path"], loc["path"])
            for sec, loc in iter_xodkn_locators(concepts[cid]["frontmatter"])
            if sec == "distributions"
            and isinstance(loc.get("path"), str)
            and not loc["path"].startswith(("http://", "https://"))
            and loc["path"].lower().endswith(".csv")
        ]

        for dist in dists:
            if not isinstance(dist, dict):
                continue
            obs = dist.get("observed_profile")
            if not isinstance(obs, dict) or type(obs.get("row_count")) is not int:
                continue

            csv_target: Path | None = None
            tref = dist.get("target_ref")
            if (
                isinstance(tref, str)
                and tref.strip()
                and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", tref)
            ):
                cand = resolve_odkn_local_path(
                    ODKN_DIR, ODKN_DIR / "index.md", "/" + tref.lstrip("/")
                )
                if cand.is_file() and cand.suffix.lower() == ".csv":
                    csv_target = cand

            if csv_target is None:
                tsha = dist.get("target_sha256")
                if isinstance(tsha, str) and tsha.strip():
                    for cand in concept_csvs:
                        if cand.is_file() and sha256_file(cand) == tsha.lower():
                            csv_target = cand
                            break
                if csv_target is None and len(concept_csvs) == 1 and concept_csvs[0].is_file():
                    csv_target = concept_csvs[0]

            if csv_target is not None:
                _, rows = read_csv_strict(csv_target)
                assert obs["row_count"] == len(rows), (
                    f"Drift row_count mismatch for {cid} ({csv_target.name}): "
                    f"profile={obs['row_count']} vs csv={len(rows)}"
                )
                checked_row_counts += 1

    assert checked_row_counts >= 10, (
        f"Expected >=10 drift profiles verified against CSV row counts, checked {checked_row_counts}"
    )


# ---------------------------------------------------------------------------
# 16. F09 <-> F10 <-> F11: Processed CSV <-> Parquet Schema & Row Parity
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_processed_csv_and_parquet_schema_and_row_parity() -> None:
    """Every processed CSV (15 datasets + 11 classifications + 8 crosswalks) matches Parquet rows & cols."""
    all_csvs = (
        [DATASETS_DIR / f for f in CANONICAL_DATASET_FILES]
        + [CLASSIFICATIONS_DIR / f for f in CANONICAL_CLASSIFICATION_FILES]
        + [CROSSWALKS_DIR / f for f in CANONICAL_CROSSWALK_FILES]
    )
    for csv_path in all_csvs:
        cols, rows = read_csv_strict(csv_path)
        pq_path = PARQUET_DIR / f"{csv_path.stem}.parquet"
        assert parquet_row_count(pq_path) == len(rows), (
            f"Row count mismatch between {csv_path.name} and {pq_path.name}"
        )
        assert parquet_columns(pq_path) == cols, (
            f"Ordered column mismatch between {csv_path.name} ({cols}) and {pq_path.name} ({parquet_columns(pq_path)})"
        )


# ---------------------------------------------------------------------------
# 17. F10/F11 <-> F12: Processed Classifications & Crosswalks <-> ODKN Vendored
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_processed_classifications_and_crosswalks_match_odkn_vendored() -> None:
    """All 11 Classifications and 8 Crosswalks match their odkn/ vendored twins by SHA-256 & rows."""
    for fname in CANONICAL_CLASSIFICATION_FILES:
        p = CLASSIFICATIONS_DIR / fname
        o = ODKN_DIR / "classifications" / "data" / fname
        assert sha256_file(p) == sha256_file(o), f"SHA-256 drift on classification {fname}"
        assert len(read_csv_strict(p)[1]) == len(read_csv_strict(o)[1])

    for fname in CANONICAL_CROSSWALK_FILES:
        p = CROSSWALKS_DIR / fname
        o = ODKN_DIR / "crosswalks" / "data" / fname
        assert sha256_file(p) == sha256_file(o), f"SHA-256 drift on crosswalk {fname}"
        assert len(read_csv_strict(p)[1]) == len(read_csv_strict(o)[1])


# ---------------------------------------------------------------------------
# 18. F12 <-> F13: All x-odkn Lineage & Relation Local Paths Exist
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_x_odkn_lineage_and_relations_local_paths_exist() -> None:
    """Every local path across x-odkn.{lineage,relations,contracts,metadata,distributions,in_series} exists."""
    concepts = load_all_concepts(ODKN_DIR)
    checked = 0
    for cid, info in concepts.items():
        fm = info["frontmatter"]
        if not fm:
            continue
        for sec, loc in iter_xodkn_locators(fm):
            p = loc.get("path")
            if isinstance(p, str) and p.strip() and not p.startswith(("http://", "https://")):
                target = resolve_odkn_local_path(ODKN_DIR, info["path"], p)
                assert target.is_file(), f"Dangling local path in {cid} ({sec}): {p!r}"
                checked += 1
    assert checked >= 60, f"Expected >=60 local x-odkn paths verified, got {checked}"


# ---------------------------------------------------------------------------
# 19. F11 <-> F13: Crosswalk rule_ref Cells Resolve to Valid Rule Concepts
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_crosswalk_rule_refs_resolve_to_valid_rule_concepts() -> None:
    """Every non-empty rule_ref in odkn/crosswalks/data/*.csv resolves to a clean type: Rule .md."""
    resolved_refs: set[str] = set()
    for fname in CANONICAL_CROSSWALK_FILES:
        cw_path = ODKN_DIR / "crosswalks" / "data" / fname
        _, rows = read_csv_strict(cw_path)
        for idx, r in enumerate(rows, start=2):
            rref = r["rule_ref"].strip()
            if not rref:
                continue
            assert rref.startswith("/rules/") and rref.endswith(".md"), (
                f"Invalid rule_ref format at {fname}:{idx}: {rref!r}"
            )
            target = resolve_odkn_local_path(ODKN_DIR, cw_path, rref, forbid_parent_segments=True)
            assert target.is_file(), f"Dangling rule_ref {rref!r} at {fname}:{idx}"
            fm, body, _ = parse_frontmatter(target)
            assert fm is not None and fm.get("type") == "Rule", (
                f"rule_ref {rref!r} does not point to a type: Rule concept"
            )
            assert contains_ipi_or_spam(body) == [], f"IPI/spam detected in {target}"
            resolved_refs.add(rref)
    assert len(resolved_refs) >= 1, "Expected at least one resolved crosswalk rule_ref"


# ---------------------------------------------------------------------------
# 20. F11 <-> F12 <-> F13: Crosswalk Concepts Declare Source/Target Lineage & Distribution
# ---------------------------------------------------------------------------


@pytest.mark.tier3
def test_t3_crosswalk_concepts_declare_source_target_lineage_and_distribution() -> None:
    """Every Crosswalk .md declares a verified local CSV distribution and >=2 lineage/relation edges."""
    concepts = load_all_concepts(ODKN_DIR)
    cw_concepts = {cid: c for cid, c in concepts.items() if (c["frontmatter"] or {}).get("type") == "Crosswalk"}
    assert len(cw_concepts) >= 8, f"Expected >=8 Crosswalk concepts, found {len(cw_concepts)}"

    for cid, info in cw_concepts.items():
        fm = info["frontmatter"]
        locs = list(iter_xodkn_locators(fm))
        csv_dists = [
            loc
            for sec, loc in locs
            if sec in ("distributions", "contracts") and str(loc.get("path", "")).endswith(".csv")
        ]
        assert csv_dists, f"Crosswalk concept {cid} missing local CSV distribution/contract"
        for loc in csv_dists:
            target = resolve_odkn_local_path(ODKN_DIR, info["path"], loc["path"])
            assert target.is_file()
            if "sha256" in loc and loc["sha256"] is not None:
                assert isinstance(loc["sha256"], str), (
                    f"Non-string YAML sha256 in {cid}: {loc['sha256']!r}"
                )
                assert sha256_file(target) == loc["sha256"].lower()

        graph_edges = [loc for sec, loc in locs if sec in ("lineage", "relations")]
        assert len(graph_edges) >= 2, (
            f"Crosswalk concept {cid} must declare >=2 source/target lineage/relation edges, found {len(graph_edges)}"
        )
