"""Tier 2 Boundary & Security Tests — Classifications & Crosswalks (F10-F11).

Strictly opaque-box verification of half-open validity intervals, parent referential
integrity, spreadsheet formula injection (ODKN-W015), Unicode/HTML IPI, strict
1:1/N:1/1:0 cardinalities, explicit st/v1 1:0 quarantine, and bundle-confined rule_ref.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
from collections import defaultdict

import pytest

from _helpers import (
    CANONICAL_CLASSIFICATION_FILES,
    CANONICAL_CROSSWALK_FILES,
    CLASSIFICATION_SCHEMA_COLS,
    CLASSIFICATIONS_DIR,
    CROSSWALKS_DIR,
    ODKN_DIR,
    assert_utf8_no_bom_lf,
    has_ipi_or_html,
    is_formula_cell,
    norm_text,
    parse_iso_date,
    read_csv_strict,
)

pytestmark = pytest.mark.tier2

_MAX_DATE = dt.date(9999, 12, 31)
_RULE_REF_RE = re.compile(r"^/rules/[A-Za-z0-9._-]+\.md$")


def _intervals_overlap(
    a: tuple[dt.date, dt.date], b: tuple[dt.date, dt.date]
) -> bool:
    """Return True if half-open intervals [a0, a1) and [b0, b1) intersect."""
    return a[0] < b[1] and b[0] < a[1]


# ===========================================================================
# F10 — Controlled Local Classification Boundaries (6 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f10_classification_code_label_whitespace_headers_blank_lines_and_vendored_hygiene() -> None:
    """Processed & vendored classifications have trimmed code/label, clean headers, zero blank lines, unique (code, valid_from)."""
    roots = (
        ("processed", CLASSIFICATIONS_DIR),
        ("odkn", ODKN_DIR / "classifications" / "data"),
    )
    files_checked = 0
    for scope, base_dir in roots:
        assert base_dir.is_dir(), f"Missing {scope} classifications directory: {base_dir}"
        for fname in CANONICAL_CLASSIFICATION_FILES:
            fp = base_dir / fname
            text = assert_utf8_no_bom_lf(fp)
            assert not text.endswith("\n\n"), f"Trailing blank line in {scope}/{fname}"

            raw_rows = list(csv.reader(io.StringIO(text, newline="")))
            assert len(raw_rows) >= 2, f"Classification {scope}/{fname} missing header or data rows"
            header = raw_rows[0]
            assert len(header) == len(set(header)) == len(CLASSIFICATION_SCHEMA_COLS), (
                f"Duplicate or wrong-count headers in {scope}/{fname}: {header}"
            )
            for h in header:
                assert h != "" and h == h.strip(), (
                    f"Empty or whitespace-padded header {h!r} in {scope}/{fname}"
                )
            for lno, raw_row in enumerate(raw_rows[1:], start=2):
                assert any(cell.strip() for cell in raw_row), (
                    f"Blank-only row at {scope}/{fname}:{lno}"
                )

            _, rows = read_csv_strict(fp)
            assert len(rows) > 0, f"Empty classification CSV: {scope}/{fname}"
            seen_keys: set[tuple[str, str]] = set()
            for idx, r in enumerate(rows, start=2):
                code = r["code"]
                label = r["label"]
                assert code == code.strip(), (
                    f"Leading/trailing whitespace in code at {scope}/{fname}:{idx}: {code!r}"
                )
                assert label == label.strip(), (
                    f"Leading/trailing whitespace in label at {scope}/{fname}:{idx}: {label!r}"
                )
                assert "\n" not in code and "\t" not in code, (
                    f"Embedded newline/tab forbidden in code at {scope}/{fname}:{idx}: {code!r}"
                )
                key = (code, r["valid_from"].strip())
                assert key not in seen_keys, (
                    f"Duplicate (code, valid_from) key {key!r} at {scope}/{fname}:{idx}"
                )
                seen_keys.add(key)
            files_checked += 1

    assert files_checked == 2 * len(CANONICAL_CLASSIFICATION_FILES)


@pytest.mark.tier2
def test_f10_no_empty_code_or_label_across_all_classifications() -> None:
    """Every row across all 11 Classification CSVs has non-empty stripped code and label."""
    for fname in CANONICAL_CLASSIFICATION_FILES:
        _, rows = read_csv_strict(CLASSIFICATIONS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        for idx, r in enumerate(rows, start=2):
            assert r["code"].strip() != "", f"Empty code at {fname}:{idx}"
            assert r["label"].strip() != "", f"Empty label at {fname}:{idx}"


@pytest.mark.tier2
def test_f10_valid_half_open_intervals_and_zero_overlapping_codes() -> None:
    """Every classification interval [valid_from, valid_to) is valid with zero code overlaps."""
    for fname in CANONICAL_CLASSIFICATION_FILES:
        _, rows = read_csv_strict(CLASSIFICATIONS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        by_code: dict[str, list[tuple[dt.date, dt.date]]] = defaultdict(list)
        for idx, r in enumerate(rows, start=2):
            vfrom = parse_iso_date(r["valid_from"])
            vto_raw = r["valid_to"].strip()
            if vto_raw:
                vto = parse_iso_date(vto_raw)
                assert vfrom < vto, f"Invalid interval at {fname}:{idx}: {vfrom} >= {vto}"
            else:
                vto = _MAX_DATE
            by_code[r["code"].strip()].append((vfrom, vto))

        for code, intervals in by_code.items():
            intervals.sort()
            for i in range(len(intervals) - 1):
                assert not _intervals_overlap(intervals[i], intervals[i + 1]), (
                    f"Overlapping validity intervals for code {code!r} in {fname}: "
                    f"{intervals[i]} vs {intervals[i + 1]}"
                )


@pytest.mark.tier2
def test_f10_parent_code_referential_integrity_no_self_loops() -> None:
    """Every non-empty parent_code exists in the same classification and never self-loops."""
    for fname in CANONICAL_CLASSIFICATION_FILES:
        _, rows = read_csv_strict(CLASSIFICATIONS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        valid_codes = {r["code"].strip() for r in rows}
        for idx, r in enumerate(rows, start=2):
            code = r["code"].strip()
            parent = r["parent_code"].strip()
            if parent:
                assert parent != code, f"Self-loop parent_code at {fname}:{idx}: {code!r}"
                assert parent in valid_codes, (
                    f"Dangling parent_code {parent!r} at {fname}:{idx} (not in {fname})"
                )


@pytest.mark.tier2
def test_f10_zero_spreadsheet_formula_cells_in_classifications() -> None:
    """Zero cells across all 11 Classifications trigger spreadsheet formula injection (ODKN-W015)."""
    for fname in CANONICAL_CLASSIFICATION_FILES:
        _, rows = read_csv_strict(CLASSIFICATIONS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        for idx, r in enumerate(rows, start=2):
            for col, val in r.items():
                assert not is_formula_cell(val), (
                    f"Formula-trigger cell at {fname}:{idx} ({col}): {val!r}"
                )


@pytest.mark.tier2
def test_f10_zero_unicode_or_html_ipi_in_classifications() -> None:
    """Zero cells across all 11 Classifications contain invisible/BiDi IPI or HTML/JS injection."""
    for fname in CANONICAL_CLASSIFICATION_FILES:
        _, rows = read_csv_strict(CLASSIFICATIONS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        for idx, r in enumerate(rows, start=2):
            for col, val in r.items():
                assert not has_ipi_or_html(val), (
                    f"IPI/HTML hazard detected at {fname}:{idx} ({col}): {val!r}"
                )


# ===========================================================================
# F11 — Standalone XKOS Crosswalk Boundaries (8 tests)
# ===========================================================================


@pytest.mark.tier2
def test_f11_strict_cardinalities_1_1_n_1_1_0_and_zero_invented_weights() -> None:
    """Every crosswalk row uses strictly 1:1, N:1, or 1:0 (zero 1:N/M:N, zero invented weights)."""
    allowed_cards = {"1:1", "N:1", "1:0"}
    for fname in CANONICAL_CROSSWALK_FILES:
        cols, rows = read_csv_strict(CROSSWALKS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        for idx, r in enumerate(rows, start=2):
            card = r["cardinality"].strip()
            assert card in allowed_cards, (
                f"Forbidden cardinality {card!r} at {fname}:{idx} (only 1:1/N:1/1:0 allowed)"
            )
            if "weight" in cols:
                assert r["weight"].strip() == "", (
                    f"Invented weight {r['weight']!r} forbidden at {fname}:{idx}"
                )


@pytest.mark.tier2
def test_f11_source_and_target_code_emptiness_matches_cardinality() -> None:
    """source_code is never empty (ODKN-E013); target_code is empty iff cardinality == '1:0'."""
    for fname in CANONICAL_CROSSWALK_FILES:
        _, rows = read_csv_strict(CROSSWALKS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        for idx, r in enumerate(rows, start=2):
            src = r["source_code"].strip()
            tgt = r["target_code"].strip()
            card = r["cardinality"].strip()
            assert src != "", f"Empty source_code (ODKN-E013) at {fname}:{idx}"
            if card == "1:0":
                assert tgt == "", f"1:0 quarantine row must have empty target_code at {fname}:{idx}: {tgt!r}"
            else:
                assert tgt != "", f"{card} row must have non-empty target_code at {fname}:{idx}"


@pytest.mark.tier2
def test_f11_explicit_1_0_quarantine_for_shifted_st_v1_departamentos() -> None:
    """obs_departamentos_a_ine_dpa.csv explicitly quarantines shifted st/v1 labels via 1:0 + rule_ref."""
    _, rows = read_csv_strict(CROSSWALKS_DIR / "obs_departamentos_a_ine_dpa.csv")
    assert len(rows) > 0, "Empty CSV: obs_departamentos_a_ine_dpa.csv"
    required_quarantined = (
        "celos",
        "agresion sexual",
        "consumo de bebidas alcoholicas",
        "se desconoce",
    )
    for tok in required_quarantined:
        matched = [
            (idx, r)
            for idx, r in enumerate(rows, start=2)
            if tok in norm_text(r["source_code"])
        ]
        assert matched, (
            f"Missing explicit quarantine row for shifted st/v1 departamento {tok!r}"
        )
        for idx, row in matched:
            assert row["cardinality"].strip() == "1:0", (
                f"Expected 1:0 for shifted st/v1 token {tok!r} at line {idx}: {row}"
            )
            assert row["target_code"].strip() == "", (
                f"Expected empty target_code for shifted st/v1 token {tok!r} at line {idx}: {row}"
            )
            rref = row["rule_ref"].strip()
            assert rref != "" and _RULE_REF_RE.match(rref) and ".." not in rref, (
                f"Expected valid bundle-confined rule_ref for shifted st/v1 token {tok!r} at line {idx}: {row}"
            )


@pytest.mark.tier2
def test_f11_explicit_1_0_quarantine_for_shifted_st_v1_numeric_municipios() -> None:
    """obs_municipios_a_ine_dpa.csv quarantines numeric shift artifacts ('2', all digits) via 1:0."""
    _, rows = read_csv_strict(CROSSWALKS_DIR / "obs_municipios_a_ine_dpa.csv")
    has_two = False
    for idx, r in enumerate(rows, start=2):
        src = r["source_code"].strip()
        if src == "2":
            has_two = True
        if src.isdigit():
            assert r["cardinality"].strip() == "1:0", (
                f"Numeric shifted municipio {src!r} at line {idx} must be quarantined as 1:0: {r}"
            )
            assert r["target_code"].strip() == "", (
                f"Numeric shifted municipio {src!r} must have empty target_code: {r}"
            )
            assert r["rule_ref"].strip() != "", (
                f"Numeric shifted municipio {src!r} must carry non-empty rule_ref: {r}"
            )
    assert has_two, "obs_municipios_a_ine_dpa.csv must explicitly quarantine st/v1 shift artifact '2'"


@pytest.mark.tier2
def test_f11_every_1_0_row_has_valid_bundle_confined_rule_ref() -> None:
    """Every 1:0 row has non-empty rule_ref, and every rule_ref strictly matches ^/rules/[...].md$."""
    quarantine_rows = 0
    for fname in CANONICAL_CROSSWALK_FILES:
        _, rows = read_csv_strict(CROSSWALKS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        for idx, r in enumerate(rows, start=2):
            card = r["cardinality"].strip()
            rref = r["rule_ref"].strip()
            if card == "1:0":
                quarantine_rows += 1
                assert rref != "", f"1:0 row missing rule_ref at {fname}:{idx}: {r}"
            if rref:
                assert _RULE_REF_RE.match(rref), (
                    f"Invalid rule_ref {rref!r} at {fname}:{idx} (expected /rules/<slug>.md)"
                )
                assert ".." not in rref
    assert quarantine_rows >= 4, (
        f"Expected >=4 explicit 1:0 quarantine rows across crosswalks, found {quarantine_rows}"
    )


@pytest.mark.tier2
def test_f11_half_open_intervals_valid_and_zero_overlaps() -> None:
    """All crosswalk intervals are valid [valid_from, valid_to) with zero CROSSWALK_OVERLAP violations."""
    for fname in CANONICAL_CROSSWALK_FILES:
        _, rows = read_csv_strict(CROSSWALKS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        by_pair: dict[tuple[str, str], list[tuple[dt.date, dt.date]]] = defaultdict(list)
        by_src: dict[str, list[tuple[dt.date, dt.date, str]]] = defaultdict(list)

        for idx, r in enumerate(rows, start=2):
            vfrom = parse_iso_date(r["valid_from"])
            vto_raw = r["valid_to"].strip()
            if vto_raw:
                vto = parse_iso_date(vto_raw)
                assert vfrom < vto, f"Invalid interval at {fname}:{idx}: {vfrom} >= {vto}"
            else:
                vto = _MAX_DATE
            src = r["source_code"].strip()
            tgt = r["target_code"].strip()
            card = r["cardinality"].strip()
            by_pair[(src, tgt)].append((vfrom, vto))
            by_src[src].append((vfrom, vto, card))

        for pair, ivs in by_pair.items():
            ivs.sort()
            for i in range(len(ivs) - 1):
                assert not _intervals_overlap(ivs[i], ivs[i + 1]), (
                    f"Overlapping intervals for {pair} in {fname}: {ivs[i]} vs {ivs[i + 1]}"
                )

        # Exact odkn check-crosswalk invariant: for any source_code, no two rows with overlapping
        # intervals may coexist when either has 1:1, 1:0, or N:1 (single-target determinism).
        for src, items in by_src.items():
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    iv1 = (items[i][0], items[i][1])
                    iv2 = (items[j][0], items[j][1])
                    if _intervals_overlap(iv1, iv2):
                        raise AssertionError(
                            f"CROSSWALK_OVERLAP for source_code {src!r} in {fname}: "
                            f"{items[i]} overlaps {items[j]}"
                        )


@pytest.mark.tier2
def test_f11_zero_spreadsheet_formula_cells_or_ipi_in_crosswalks() -> None:
    """Zero cells across all 8 Crosswalks trigger formula injection (ODKN-W015) or IPI/HTML."""
    for fname in CANONICAL_CROSSWALK_FILES:
        _, rows = read_csv_strict(CROSSWALKS_DIR / fname)
        assert len(rows) > 0, f"Empty CSV: {fname}"
        for idx, r in enumerate(rows, start=2):
            for col, val in r.items():
                assert not is_formula_cell(val), (
                    f"Formula cell at {fname}:{idx} ({col}): {val!r}"
                )
                assert not has_ipi_or_html(val), (
                    f"IPI/HTML hazard at {fname}:{idx} ({col}): {val!r}"
                )


@pytest.mark.tier2
def test_f11_ley348_20_to_24_crosswalk_full_coverage_deterministic() -> None:
    """obs_ley348_2013_2025_a_2026.csv covers the 20->24 expansion deterministically without 1:N."""
    _, rows = read_csv_strict(CROSSWALKS_DIR / "obs_ley348_2013_2025_a_2026.csv")
    sources = {r["source_code"].strip() for r in rows if r["source_code"].strip()}
    targets = {r["target_code"].strip() for r in rows if r["target_code"].strip()}
    assert max(len(sources), len(targets)) >= 24, (
        f"Expected >=24 offenses on expanded side of Ley 348 crosswalk, got src={len(sources)}, tgt={len(targets)}"
    )
    assert min(len(sources), len(targets)) >= 18, (
        f"Expected >=18 offenses on baseline side of Ley 348 crosswalk, got src={len(sources)}, tgt={len(targets)}"
    )
    blob = norm_text(" ".join(f"{r['source_code']} {r['target_code']}" for r in rows))
    assert "aborto" in blob, "Ley 348 crosswalk must cover Aborto subtypes"
    assert "abandono" in blob, "Ley 348 crosswalk must cover Abandono additions"
    for r in rows:
        assert r["cardinality"].strip() in {"1:1", "N:1", "1:0"}
