"""Standalone XKOS Crosswalk CSV generators (F11) with strict 1:1 / N:1 / 1:0 policy."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa

from obs_oj.transform.classifications import extract_classification_codes
from obs_oj.transform.io import ReferenceData, WrittenTableMeta, write_csv_and_parquet
from obs_oj.transform.text import clean_text

CROSSWALK_SCHEMA = pa.schema(
    [
        ("source_code", pa.string()),
        ("target_code", pa.string()),
        ("valid_from", pa.string()),
        ("valid_to", pa.string()),
        ("cardinality", pa.string()),
        ("rule_ref", pa.string()),
    ]
)

CROSSWALK_NAMES: tuple[str, ...] = (
    "obs_departamentos_a_ine_dpa",
    "obs_municipios_a_ine_dpa",
    "obs_delitos_a_obscd",
    "obs_ley348_2013_2025_a_2026",
    "obs_relacion_agresor_a_obscd",
    "obs_edad_a_obscd",
    "obs_estados_causa_canonico",
    "obs_causa_muerte_canonico",
)

RULE_CUARENTENA_ST = "/rules/regla_calidad_feminicidios_st.md"
RULE_COBERTURA_NACIONAL = "/rules/cobertura_territorial_nacional.md"
RULE_MUNICIPIOS = "/rules/municipios_localidades_y_cuarentena.md"
RULE_DELITOS_OBSCD = "/rules/delitos_sin_equivalente_obscd.md"
RULE_LEY348_2026 = "/rules/ley348_expansion_2026.md"
RULE_RELACION_COAUTORIA = "/rules/relacion_agresor_coautoria_mixta.md"
RULE_EDAD_LIMITES = "/rules/rango_etario_cruce_limites.md"
RULE_ESTADOS_CAUSAS = "/rules/normalizacion_estados_y_causas.md"

_SUB_MUNICIPAL_LOCALITIES: frozenset[str] = frozenset(
    {"Arapata", "Ivirgarzama", "Misicuni", "Coña coña", "Zona Sur"}
)

ALLOWED_CARDINALITIES = frozenset({"1:1", "N:1", "1:0"})


@dataclass(frozen=True)
class CrosswalkMaps:
    """In-memory lookup helpers derived from the built crosswalks."""

    dept_to_ine: dict[str, str]
    muni_to_ine: dict[str, str]
    muni_quarantined: frozenset[str]
    dept_quarantined: frozenset[str]

    def resolve_municipio(self, raw_muni: str, raw_dept: str = "") -> str:
        """Resolve a raw municipality name (with optional department context) to 6-digit INE."""
        cleaned_muni = clean_text(raw_muni, prevent_formula=False)
        if not cleaned_muni:
            return ""
        # Try department-qualified composite key first if department is known
        cleaned_dept = clean_text(raw_dept, prevent_formula=False)
        if cleaned_dept:
            comp_key = f"{cleaned_dept}|{cleaned_muni}"
            if comp_key in self.muni_to_ine:
                return self.muni_to_ine[comp_key]
        return self.muni_to_ine.get(cleaned_muni, "")


def _finalize_crosswalk(
    name: str,
    entries: list[tuple[str, str, str, str, str]],
    *,
    valid_targets: frozenset[str],
    valid_sources: frozenset[str] | None = None,
    force_n_to_1: frozenset[str] = frozenset(),
) -> list[dict[str, str]]:
    """Assign mathematically consistent 1:1 / N:1 / 1:0 cardinalities and verify integrity.

    Each entry is (source_code, target_code, valid_from, valid_to, rule_ref).
    `force_n_to_1` marks strict proper-subset / narrower-to-broader containment rows
    that must emit `N:1` even when `target_counts[tgt] == 1`.
    """
    seen_sources: set[tuple[str, str]] = set()
    target_counts = Counter(tgt for _, tgt, _, _, _ in entries if tgt)

    rows: list[dict[str, str]] = []
    for src_raw, tgt_raw, vf, vt, rr in entries:
        src = clean_text(src_raw, prevent_formula=False)
        tgt = clean_text(tgt_raw, prevent_formula=False)
        if not src:
            raise ValueError(f"Crosswalk {name}: empty source_code is forbidden by odkn")
        if not vf:
            raise ValueError(f"Crosswalk {name}: empty valid_from for {src!r}")
        if vt and vf >= vt:
            raise ValueError(f"Crosswalk {name}: invalid interval [{vf}, {vt}) for {src!r}")
        key = (src, vf)
        if key in seen_sources:
            raise ValueError(f"Crosswalk {name}: duplicate (source_code, valid_from) {key!r}")
        seen_sources.add(key)

        if valid_sources is not None and src not in valid_sources:
            raise ValueError(f"Crosswalk {name}: source_code {src!r} not in source classification")

        if tgt == "":
            card = "1:0"
        else:
            if tgt not in valid_targets:
                raise ValueError(
                    f"Crosswalk {name}: target_code {tgt!r} for {src!r} not in target domain"
                )
            card = "N:1" if (target_counts[tgt] > 1 or src in force_n_to_1) else "1:1"

        if card not in ALLOWED_CARDINALITIES:
            raise AssertionError(f"Forbidden cardinality {card!r}")
        if rr and (not rr.startswith("/rules/") or not rr.endswith(".md") or ".." in rr):
            raise ValueError(f"Invalid rule_ref {rr!r} in {name}")

        rows.append(
            {
                "source_code": src,
                "target_code": tgt,
                "valid_from": vf,
                "valid_to": vt,
                "cardinality": card,
                "rule_ref": rr,
            }
        )

    rows.sort(key=lambda r: (r["source_code"], r["valid_from"]))
    return rows


def _build_departamentos_entries() -> list[tuple[str, str, str, str, str]]:
    vf = "2013-01-01"
    valid_variants = [
        ("Chuquisaca", "01", vf, "", ""),
        ("CHUQUISACA", "01", vf, "", ""),
        ("La Paz", "02", vf, "", ""),
        ("LA PAZ", "02", vf, "", ""),
        ("La paz", "02", vf, "", ""),
        ("Cochabamba", "03", vf, "", ""),
        ("COCHABAMBA", "03", vf, "", ""),
        ("Oruro", "04", vf, "", ""),
        ("ORURO", "04", vf, "", ""),
        ("Potosí", "05", vf, "", ""),
        ("Potosi", "05", vf, "", ""),
        ("POTOSI", "05", vf, "", ""),
        ("POTOSÍ", "05", vf, "", ""),
        ("Tarija", "06", vf, "", ""),
        ("TARIJA", "06", vf, "", ""),
        ("Santa Cruz", "07", vf, "", ""),
        ("SANTA CRUZ", "07", vf, "", ""),
        ("Beni", "08", vf, "", ""),
        ("BENI", "08", vf, "", ""),
        ("Pando", "09", vf, "", ""),
        ("PANDO", "09", vf, "", ""),
    ]
    quarantined_1_to_0 = [
        ("OBS_RAW_EMPTY", "", vf, "", RULE_CUARENTENA_ST),
        ("Bolivia", "", vf, "", RULE_COBERTURA_NACIONAL),
        ("Nacional", "", vf, "", RULE_COBERTURA_NACIONAL),
        ("Oficina Nacional", "", vf, "", RULE_COBERTURA_NACIONAL),
        ("Agresión sexual", "", vf, "", RULE_CUARENTENA_ST),
        ("Celos", "", vf, "", RULE_CUARENTENA_ST),
        ("Consumo de bebidas alcoholicas", "", vf, "", RULE_CUARENTENA_ST),
        ("Se desconoce", "", vf, "", RULE_CUARENTENA_ST),
    ]
    return valid_variants + quarantined_1_to_0


def _build_municipios_entries() -> list[tuple[str, str, str, str, str]]:
    vf = "2013-01-01"
    # 98 direct matches + 5 Ninja Table 526 municipalities = 103 exact INE matches
    direct_matches = [
        ("Achacachi", "020201"),
        ("Achocalla", "020104"),
        ("Arampampa", "051301"),
        ("Atocha", "050802"),
        ("Bermejo", "060202"),
        ("Cabezas", "070703"),
        ("Calamarca", "021304"),
        ("Camiri", "070706"),
        ("Capinota", "030701"),
        ("Caracollo", "040102"),
        ("Caranavi", "022001"),
        ("Carapari", "060302"),
        ("Challapata", "040201"),
        ("Chimore", "031204"),
        ("Chulumani", "021101"),
        ("Cliza", "030801"),
        ("Cobija", "090101"),
        ("Cochabamba", "030101"),
        ("Concepción", "071101"),
        ("Copacabana", "021701"),
        ("Coro Coro", "020301"),
        ("Coroico", "021401"),
        ("Corque", "040301"),
        ("Cotagaita", "050601"),
        ("Cotoca", "070102"),
        ("El Alto", "020105"),
        ("El Torno", "070105"),
        ("El torno", "070105"),
        ("Guanay", "020602"),
        ("Guayaramerin", "080202"),
        ("Huanuni", "040701"),
        ("Incahuasi", "010703"),
        ("La Asunta", "021105"),
        ("La Guardia", "070104"),
        ("La Paz", "020101"),
        ("la Paz", "020101"),
        ("Laja", "021202"),
        ("Llallagua", "050203"),
        ("Machacamarca", "040702"),
        ("Mapiri", "020607"),
        ("Mizque", "031301"),
        ("Monteagudo", "010501"),
        ("Montero", "071001"),
        ("Oruro", "040101"),
        ("Padcaya", "060201"),
        ("Padilla", "010401"),
        ("Pailon", "070502"),
        ("Palos Blancos", "021104"),
        ("Pocoata", "050403"),
        ("pocoata", "050403"),
        ("Pocona", "031203"),
        ("Pojo", "031202"),
        ("Porongo", "070103"),
        ("Portachuelo", "070601"),
        ("Porvenir", "090102"),
        ("Potosí", "050101"),
        ("Pucarani", "021201"),
        ("Puerto Acosta", "020401"),
        ("Puerto Quijarro", "071402"),
        ("Puerto Rico", "090201"),
        ("Puerto Suarez", "071401"),
        ("Puerto Villarroel", "031205"),
        ("Punata", "031401"),
        ("Quillacollo", "030901"),
        ("Riberalta", "080201"),
        ("Rurrenabaque", "080304"),
        ("Sacaba", "031001"),
        ("Samaipata", "070901"),
        ("San Borja", "080302"),
        ("San Buena Ventura", "021502"),
        ("San Ignacio de Moxos", "080501"),
        ("San Ignacio de Velasco", "070301"),
        ("San Julian", "071103"),
        ("San Lucas", "010702"),
        ("San Pedro de Macha", "050405"),
        ("Santa Cruz", "070101"),
        ("Santa Cruz de la Sierra", "070101"),
        ("Shinaota", "031602"),
        ("Sica Sica", "021301"),
        ("Sipe Sipe", "030902"),
        ("Sorata", "020601"),
        ("Sucre", "010101"),
        ("Tarija", "060101"),
        ("Teoponte", "020608"),
        ("Tinguipaya", "050102"),
        ("Tiquipaya", "030903"),
        ("Toledo", "041001"),
        ("Trinidad", "080101"),
        ("Tupiza", "050801"),
        ("Uncia", "050201"),
        ("Uriondo", "060401"),
        ("Uyuni", "051201"),
        ("Viacha", "020801"),
        ("Villa Charcas", "010704"),
        ("Villa Tunari", "031003"),
        ("Villazòn", "051501"),
        ("Villazón", "051501"),
        ("Vinto", "030904"),
        ("Vitichi", "050602"),
        ("Warnes", "070201"),
        ("Yacuiba", "060301"),
        ("Yapacani", "070403"),
        ("Yocalla", "050103"),
    ]
    # 10 deterministic spelling/typo variants
    spelling_variants = [
        ("Esmoruco", "051003"),
        ("Exaltación de la Santa Cruz", "080402"),
        ("Minero", "071003"),
        ("Puerto Villarruel", "031205"),
        ("Quillacolllo", "030901"),
        ("Santa Ana de Yacuma", "080401"),
        ("Saphaqui", "020902"),
        ("Tiwanacu", "020803"),
        ("Villa Mojocoya", "010303"),
        ("Villamontes", "060303"),
    ]
    # 5 unambiguous sub-municipal localities / urban macrodistricts (documented containment)
    localities = [
        ("Ivirgarzama", "031205"),
        ("Misicuni", "030901"),
        ("Coña coña", "030101"),
        ("Zona Sur", "020101"),
        ("Arapata", "021402"),
    ]
    # 5 department-qualified composite keys for disambiguating homonyms when dept is known
    composite_keys = [
        ("Cochabamba|Cercado", "030101"),
        ("Tarija|Cercado", "060101"),
        ("Santa Cruz|El Puente", "071503"),
        ("Cochabamba|Entre Rios", "031206"),
        ("Santa Cruz|San Pedro", "071005"),
    ]
    # 5 st/v1 quarantine rows (OBS_RAW_EMPTY + 4 numeric shift artifacts from 2013)
    st_v1_quarantined = [
        "OBS_RAW_EMPTY",
        "1",
        "2",
        "4",
        "17",
    ]
    # 10 unresolvable / homonym municipality labels
    homonym_or_unknown_quarantined = [
        "Sin información",
        "Tomás Frias",
        "Cercado",
        "El Puente",
        "Entre Rios",
        "San Lorenzo",
        "San Pedro",
        "Totoral",
        "Tres Cruces",
        "Tres cruces",
    ]

    entries: list[tuple[str, str, str, str, str]] = []
    for src, tgt in direct_matches:
        entries.append((src, tgt, vf, "", ""))
    for src, tgt in spelling_variants:
        entries.append((src, tgt, vf, "", RULE_MUNICIPIOS))
    for src, tgt in localities:
        entries.append((src, tgt, vf, "", RULE_MUNICIPIOS))
    for src, tgt in composite_keys:
        entries.append((src, tgt, vf, "", RULE_MUNICIPIOS))
    for src in st_v1_quarantined:
        entries.append((src, "", vf, "", RULE_CUARENTENA_ST))
    for src in homonym_or_unknown_quarantined:
        entries.append((src, "", vf, "", RULE_MUNICIPIOS))
    return entries


def _build_delitos_a_obscd_entries() -> list[tuple[str, str, str, str, str]]:
    return [
        # 1:1 exact matches (19)
        ("FEMINICIDIO", "DELITO:FEMINICIDIO", "2013-01-01", "", ""),
        ("INFANTICIDIO", "DELITO:INFANTICIDIO", "2014-01-01", "", ""),
        ("LEY263_TRATA_PERSONAS", "DELITO:TRATA_DE_PERSONAS", "2012-07-31", "", ""),
        ("LEY263_TRAFICO_PERSONAS", "DELITO:TRAFICO_DE_PERSONAS", "2012-07-31", "", ""),
        ("LEY263_PORNOGRAFIA", "DELITO:PORNOGRAFIA", "2012-07-31", "", ""),
        ("LEY263_PROXENETISMO", "DELITO:PROXENETISMO", "2012-07-31", "", ""),
        (
            "LEY263_VIOLENCIA_SEXUAL_COMERCIAL",
            "DELITO:VIOLENCIA_SEXUAL_COMERCIAL",
            "2012-07-31",
            "",
            "",
        ),
        ("DEL348_ABUSO_SEXUAL", "DELITO:ABUSO_SEXUAL", "2013-01-01", "", ""),
        ("DEL348_ACOSO_SEXUAL", "DELITO:ACOSO_SEXUAL", "2013-01-01", "", ""),
        (
            "DEL348_ACTOS_SEXUALES_ABUSIVOS",
            "GRUPO_DELITO:ACTOS_SEXUALES_ABUSIVOS",
            "2013-01-01",
            "",
            "",
        ),
        ("DEL348_ESTUPRO", "DELITO:ESTUPRO", "2013-01-01", "", ""),
        ("DEL348_LESIONES_GRAVES_LEVES", "DELITO:LESIONES_GRAVES_Y_LEVES", "2013-01-01", "", ""),
        ("DEL348_LESIONES_GRAVISIMAS", "DELITO:LESIONES_GRAVISIMAS", "2013-01-01", "", ""),
        ("DEL348_RAPTO", "DELITO:RAPTO", "2013-01-01", "", ""),
        (
            "DEL348_SUBSTRACCION_MENOR",
            "DELITO:SUBSTRACCION_DE_UN_MENOR_O_INCAPAZ",
            "2013-01-01",
            "",
            "",
        ),
        ("DEL348_VIOLACION", "DELITO:VIOLACION", "2013-01-01", "", ""),
        (
            "DEL348_VIOLACION_NNA",
            "DELITO:VIOLACION_DE_INFANTE_NINA_NINO_O_ADOLESCENTE",
            "2013-01-01",
            "",
            "",
        ),
        ("DEL348_VIOLENCIA_FAMILIAR", "GRUPO_DELITO:VIOLENCIA_FAMILIAR", "2013-01-01", "", ""),
        (
            "DEL348_CORRUPCION_NNA",
            "DELITO:CORRUPCION_DE_NINA_NINO_O_ADOLESCENTE",
            "2026-01-01",
            "",
            "",
        ),
        # N:1 rollups (8: 5 Aborto subtypes + 3 family-duty abandonment offenses)
        ("DEL348_ABORTO", "GRUPO_DELITO:ABORTO", "2013-01-01", "", RULE_DELITOS_OBSCD),
        ("DEL348_ABORTO_CULPOSO", "GRUPO_DELITO:ABORTO", "2026-01-01", "", RULE_DELITOS_OBSCD),
        ("DEL348_ABORTO_FORZADO", "GRUPO_DELITO:ABORTO", "2026-01-01", "", RULE_DELITOS_OBSCD),
        (
            "DEL348_ABORTO_PRETERINTENCIONAL",
            "GRUPO_DELITO:ABORTO",
            "2026-01-01",
            "",
            RULE_DELITOS_OBSCD,
        ),
        (
            "DEL348_ABORTO_LESION_MUERTE",
            "GRUPO_DELITO:ABORTO",
            "2026-01-01",
            "",
            RULE_DELITOS_OBSCD,
        ),
        (
            "DEL348_ABANDONO_MUJER_EMBARAZADA",
            "GRUPO_DELITO:DELITOS_CONTRA_LOS_DEBERES_DE_ASISTENCIA_FAMILIAR",
            "2026-01-01",
            "",
            RULE_DELITOS_OBSCD,
        ),
        (
            "DEL348_ABANDONO_FAMILIAR",
            "GRUPO_DELITO:DELITOS_CONTRA_LOS_DEBERES_DE_ASISTENCIA_FAMILIAR",
            "2026-01-01",
            "",
            RULE_DELITOS_OBSCD,
        ),
        (
            "DEL348_INCUMPLIMIENTO_ASISTENCIA",
            "GRUPO_DELITO:DELITOS_CONTRA_LOS_DEBERES_DE_ASISTENCIA_FAMILIAR",
            "2026-01-01",
            "",
            RULE_DELITOS_OBSCD,
        ),
        # 1:0 OBS-exclusive offenses (10)
        ("LEY243_ACOSO_VIOLENCIA_POLITICA", "", "2016-01-01", "", RULE_DELITOS_OBSCD),
        ("DEL348_ABUSO_DESHONESTO", "", "2013-01-01", "2026-01-01", RULE_DELITOS_OBSCD),
        ("DEL348_ESTERILIZACION_FORZADA", "", "2013-01-01", "2026-01-01", RULE_DELITOS_OBSCD),
        ("DEL348_PADECIMIENTOS_SEXUALES", "", "2013-01-01", "2026-01-01", RULE_DELITOS_OBSCD),
        ("DEL348_VIOLENCIA_LABORAL", "", "2013-01-01", "2026-01-01", RULE_DELITOS_OBSCD),
        ("DEL348_SUSTRACCION_UTILIDADES_FAM", "", "2013-01-01", "", RULE_DELITOS_OBSCD),
        ("DEL348_VIOLENCIA_ECONOMICA", "", "2013-01-01", "", RULE_DELITOS_OBSCD),
        ("DEL348_VIOLENCIA_PATRIMONIAL", "", "2013-01-01", "", RULE_DELITOS_OBSCD),
        ("DEL348_ABUSO_OBSTETRICO", "", "2026-01-01", "", RULE_DELITOS_OBSCD),
        ("DEL348_CORRUPCION_MAYORES", "", "2026-01-01", "", RULE_DELITOS_OBSCD),
    ]


def _build_ley348_2013_2025_a_2026_entries() -> list[tuple[str, str, str, str, str]]:
    """Build 29-row deterministic 2026 -> 2013-2025 Ley 348 longitudinal harmonization.

    Grounded in official 2026 master workbook 3359_2026-3.xlsx (29 rows) and 2013-2025
    baseline (19 named offenses), with zero invented 1:N weights:
    - 14 continuous active offenses (1:1, open interval [2013-01-01, ))
    - 4 legacy zero-case offenses retained in 3359_2026-3.xlsx (1:1, closed chart window
      [2013-01-01, 2026-01-01))
    - 5 Aborto subtypes in 2026 deterministically rolled up (N:1 -> DEL348_ABORTO)
    - 6 brand-new 2026 offenses with no 2013-2025 baseline equivalent (1:0)
    """
    continuous_active = [
        "DEL348_ABUSO_SEXUAL",
        "DEL348_ACOSO_SEXUAL",
        "DEL348_ACTOS_SEXUALES_ABUSIVOS",
        "DEL348_ESTUPRO",
        "DEL348_LESIONES_GRAVES_LEVES",
        "DEL348_LESIONES_GRAVISIMAS",
        "DEL348_RAPTO",
        "DEL348_SUBSTRACCION_MENOR",
        "DEL348_SUSTRACCION_UTILIDADES_FAM",
        "DEL348_VIOLACION",
        "DEL348_VIOLACION_NNA",
        "DEL348_VIOLENCIA_ECONOMICA",
        "DEL348_VIOLENCIA_FAMILIAR",
        "DEL348_VIOLENCIA_PATRIMONIAL",
    ]
    legacy_zero_case = [
        "DEL348_ABUSO_DESHONESTO",
        "DEL348_ESTERILIZACION_FORZADA",
        "DEL348_PADECIMIENTOS_SEXUALES",
        "DEL348_VIOLENCIA_LABORAL",
    ]
    aborto_2026_subtypes = [
        "DEL348_ABORTO",
        "DEL348_ABORTO_CULPOSO",
        "DEL348_ABORTO_FORZADO",
        "DEL348_ABORTO_PRETERINTENCIONAL",
        "DEL348_ABORTO_LESION_MUERTE",
    ]
    new_2026_offenses = [
        "DEL348_ABANDONO_FAMILIAR",
        "DEL348_ABANDONO_MUJER_EMBARAZADA",
        "DEL348_ABUSO_OBSTETRICO",
        "DEL348_CORRUPCION_MAYORES",
        "DEL348_CORRUPCION_NNA",
        "DEL348_INCUMPLIMIENTO_ASISTENCIA",
    ]

    entries: list[tuple[str, str, str, str, str]] = [
        (code, code, "2013-01-01", "", "") for code in continuous_active
    ]
    entries.extend(
        (code, code, "2013-01-01", "2026-01-01", RULE_LEY348_2026) for code in legacy_zero_case
    )
    entries.extend(
        (code, "DEL348_ABORTO", "2026-01-01", "", RULE_LEY348_2026)
        for code in aborto_2026_subtypes
    )
    entries.extend(
        (code, "", "2026-01-01", "", RULE_LEY348_2026) for code in new_2026_offenses
    )
    return entries


def _build_relacion_agresor_a_obscd_entries() -> list[tuple[str, str, str, str, str]]:
    vf = "2013-01-01"
    return [
        # 1:1
        ("REL_CONCUBINO", "REL:CONCUBINAO", vf, "", ""),
        ("REL_CONYUGE", "REL:CONYUGE", vf, "", ""),
        ("REL_EX_CONYUGE", "REL:EX_CONYUGE", vf, "", ""),
        ("REL_NINGUNA", "REL:NINGUNA", vf, "", ""),
        ("REL_DESCONOCIDO", "REL:INDETERMINADO", vf, "", ""),
        # N:1
        ("REL_PAREJA", "REL:PAREJA", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_ENAMORADO", "REL:PAREJA", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_EX_PAREJA", "REL:EX_PAREJA", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_EX_CONCUBINO", "REL:EX_PAREJA", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_MADRE", "REL:OTROS_FAMILIARES", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_PADRE", "REL:OTROS_FAMILIARES", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_MADRE_PADRE", "REL:OTROS_FAMILIARES", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_ABUELO", "REL:OTROS_FAMILIARES", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_TIO", "REL:OTROS_FAMILIARES", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_PRIMO", "REL:OTROS_FAMILIARES", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_PADRASTRO", "REL:PARENTESCO_POR_AFINIDAD", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_MADRASTRA", "REL:PARENTESCO_POR_AFINIDAD", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_HERMANASTRO", "REL:PARENTESCO_POR_AFINIDAD", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_SOBRINO_POLITICO", "REL:PARENTESCO_POR_AFINIDAD", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_HIJASTRA_YERNO", "REL:PARENTESCO_POR_AFINIDAD", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_AMISTAD", "REL:OTROS", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_OTRO", "REL:OTROS", vf, "", RULE_RELACION_COAUTORIA),
        # 1:0 mixed co-perpetration
        ("REL_PADRASTRO_MADRE", "", vf, "", RULE_RELACION_COAUTORIA),
        ("REL_MADRASTRA_PADRE", "", vf, "", RULE_RELACION_COAUTORIA),
    ]


def _build_edad_a_obscd_entries() -> list[tuple[str, str, str, str, str]]:
    vf = "2013-01-01"
    return [
        # Strictly contained inside EDAD:00_17 (16 bands)
        ("EDAD_FETO", "EDAD:00_17", vf, "", ""),
        ("EDAD_RECIEN_NACIDO", "EDAD:00_17", vf, "", ""),
        ("EDAD_MENOR_1_ANIO", "EDAD:00_17", vf, "", ""),
        ("EDAD_INF_00_02", "EDAD:00_17", vf, "", ""),
        ("EDAD_INF_03_04", "EDAD:00_17", vf, "", ""),
        ("EDAD_INF_05_06", "EDAD:00_17", vf, "", ""),
        ("EDAD_INF_07_08", "EDAD:00_17", vf, "", ""),
        ("EDAD_INF_09_10", "EDAD:00_17", vf, "", ""),
        ("EDAD_INF_11_12", "EDAD:00_17", vf, "", ""),
        ("EDAD_HUE_00_01", "EDAD:00_17", vf, "", ""),
        ("EDAD_HUE_01_03", "EDAD:00_17", vf, "", ""),
        ("EDAD_HUE_03_06", "EDAD:00_17", vf, "", ""),
        ("EDAD_HUE_06_12", "EDAD:00_17", vf, "", ""),
        ("EDAD_HUE_12_15", "EDAD:00_17", vf, "", ""),
        ("EDAD_HUE_15_18", "EDAD:00_17", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_FEM_10_15", "EDAD:00_17", vf, "", ""),
        # Adult strictly contained bands (5)
        ("EDAD_FEM_21_25", "EDAD:18_29", vf, "", ""),
        ("EDAD_FEM_31_35", "EDAD:30_39", vf, "", ""),
        ("EDAD_FEM_41_45", "EDAD:40_49", vf, "", ""),
        ("EDAD_ST_40_45", "EDAD:40_49", vf, "", ""),
        ("EDAD_FEM_51_55", "EDAD:50_59", vf, "", ""),
        # 1:0 boundary-crossing or unknown/other (10 — no standalone EDAD:INDETERMINADO in obscd)
        ("EDAD_FEM_16_20", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_FEM_26_30", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_FEM_36_40", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_FEM_46_50", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_FEM_56_60", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_FEM_60_MAS", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_INF_OTRO", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_NN", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_HUE_SIN_REGISTRO", "", vf, "", RULE_EDAD_LIMITES),
        ("EDAD_FEM_OTRO", "", vf, "", RULE_EDAD_LIMITES),
    ]


def _build_estados_causa_canonico_entries() -> list[tuple[str, str, str, str, str]]:
    vf = "2013-01-01"
    pairs = [
        ("Abierto", "EST_ABIERTO", ""),
        ("Abreviado", "EST_PROC_ABREVIADO", RULE_ESTADOS_CAUSAS),
        ("Acusación", "EST_ACUSACION", RULE_ESTADOS_CAUSAS),
        ("Acusación formal", "EST_ACUSACION", ""),
        ("Apelaciones", "EST_APELACIONES", ""),
        ("Cerrado", "EST_CERRADO", ""),
        ("Con Absolución", "EST_ABSOLUCION", RULE_ESTADOS_CAUSAS),
        ("Con Sentencia", "EST_SENTENCIA", RULE_ESTADOS_CAUSAS),
        ("Con absolución", "EST_ABSOLUCION", ""),
        ("Con condena", "EST_CONDENA", ""),
        ("Con sentencia", "EST_SENTENCIA", ""),
        ("Condena", "EST_CONDENA", RULE_ESTADOS_CAUSAS),
        ("Conexitud o acumulación", "EST_CONEXITUD", ""),
        ("Declinatoria competencia", "EST_DECLINATORIA", RULE_ESTADOS_CAUSAS),
        ("Declinatoria de competencias", "EST_DECLINATORIA", ""),
        ("Desestimado", "EST_DESESTIMADO", ""),
        ("En Rebeldía", "EST_REBELDIA", ""),
        ("En blanco", "EST_DESCONOCIDO", RULE_ESTADOS_CAUSAS),
        ("Etapa Preliminar", "EST_PRELIMINAR", ""),
        ("Etapa Preparatoria", "EST_PREPARATORIA", ""),
        ("Etapa de Juicio", "EST_JUICIO", ""),
        ("Etapa preliminar", "EST_PRELIMINAR", RULE_ESTADOS_CAUSAS),
        ("Etapa preparatoria", "EST_PREPARATORIA", RULE_ESTADOS_CAUSAS),
        ("Exinguido", "EST_EXTINGUIDO", RULE_ESTADOS_CAUSAS),
        ("Extinciòn por muerte del autor", "EST_EXTINCION_MUERTE_AUTOR", RULE_ESTADOS_CAUSAS),
        ("Extinción por muerte del autor", "EST_EXTINCION_MUERTE_AUTOR", ""),
        ("Extinguido", "EST_EXTINGUIDO", ""),
        ("Instancia Electoral", "EST_INSTANCIA_ELECTORAL", ""),
        ("Juicio", "EST_JUICIO", RULE_ESTADOS_CAUSAS),
        ("Otra", "EST_OTRA", ""),
        ("Preliminar", "EST_PRELIMINAR", RULE_ESTADOS_CAUSAS),
        ("Preparatoria", "EST_PREPARATORIA", RULE_ESTADOS_CAUSAS),
        ("Preparatorio", "EST_PREPARATORIA", RULE_ESTADOS_CAUSAS),
        ("Procedimiento Abreviado", "EST_PROC_ABREVIADO", ""),
        ("Procedimiento abreviado", "EST_PROC_ABREVIADO", RULE_ESTADOS_CAUSAS),
        ("Rechazado", "EST_RECHAZADO", ""),
        ("Rechazo", "EST_RECHAZADO", RULE_ESTADOS_CAUSAS),
        ("Remitido a la Vía Administrativa", "EST_VIA_ADMINISTRATIVA", ""),
        ("Remitido a la Vía Constitucional", "EST_VIA_CONSTITUCIONAL", ""),
        ("Remitido al Ministerio Público", "EST_REMITIDO_MP", ""),
        ("Salida Alternativa", "EST_SALIDA_ALTERNATIVA", ""),
        ("Salida Altternativa", "EST_SALIDA_ALTERNATIVA", RULE_ESTADOS_CAUSAS),
        ("Salida alternativa", "EST_SALIDA_ALTERNATIVA", RULE_ESTADOS_CAUSAS),
        ("Se desconoce", "EST_DESCONOCIDO", ""),
        ("Sentencia", "EST_SENTENCIA", RULE_ESTADOS_CAUSAS),
        ("Sobreseido", "EST_SOBRESEIDO", RULE_ESTADOS_CAUSAS),
        ("Sobreseimiento", "EST_SOBRESEIDO", ""),
        ("Terminación anticipada por ser el autor menor de edad", "EST_TERMINACION_MENOR", ""),
        (
            "Terminación anticipada, por ser el autor menor de edad",
            "EST_TERMINACION_MENOR",
            RULE_ESTADOS_CAUSAS,
        ),
        ("sin datos", "EST_DESCONOCIDO", RULE_ESTADOS_CAUSAS),
    ]
    return [(src, tgt, vf, "", rr) for src, tgt, rr in pairs]


def _build_causa_muerte_canonico_entries() -> list[tuple[str, str, str, str, str]]:
    vf = "2013-01-01"
    pairs = [
        ("Aborto", "CAUSA_ABORTO", ""),
        ("Agresión física", "CAUSA_AGRESION_FISICA", ""),
        ("Arma Blanca", "CAUSA_ARMA_BLANCA", RULE_ESTADOS_CAUSAS),
        ("Arma blanca", "CAUSA_ARMA_BLANCA", ""),
        ("Arma de Fuego", "CAUSA_ARMA_FUEGO", RULE_ESTADOS_CAUSAS),
        ("Arma de fuego", "CAUSA_ARMA_FUEGO", ""),
        ("Asfixia", "CAUSA_ASFIXIA", ""),
        ("Asfixia Mecánica", "CAUSA_ASFIXIA", RULE_ESTADOS_CAUSAS),
        ("Asfixia mecánica", "CAUSA_ASFIXIA", RULE_ESTADOS_CAUSAS),
        ("Asfixia secundaria", "CAUSA_ASFIXIA", RULE_ESTADOS_CAUSAS),
        ("Ataque con ácido", "CAUSA_ACIDO", ""),
        ("Degollado", "CAUSA_ARMA_BLANCA", RULE_ESTADOS_CAUSAS),
        ("Envenenamiento", "CAUSA_ENVENENAMIENTO", ""),
        ("Herida Punzocortante", "CAUSA_ARMA_BLANCA", RULE_ESTADOS_CAUSAS),
        ("Intoxicación", "CAUSA_INTOXICACION", ""),
        ("Objeto punzocortante", "CAUSA_ARMA_BLANCA", RULE_ESTADOS_CAUSAS),
        ("Organos fosforados", "CAUSA_ENVENENAMIENTO", RULE_ESTADOS_CAUSAS),
        ("Otro", "CAUSA_OTRO", ""),
        ("Paro cardiaco", "CAUSA_PARO_CARDIACO", ""),
        ("Poli traumatismo", "CAUSA_POLITRAUMA", RULE_ESTADOS_CAUSAS),
        ("Poli traumatismo - violación", "CAUSA_POLITRAUMA", RULE_ESTADOS_CAUSAS),
        ("Policontusiones", "CAUSA_POLITRAUMA", ""),
        ("Por determinar", "CAUSA_DESCONOCIDO", RULE_ESTADOS_CAUSAS),
        ("Quemaduras", "CAUSA_QUEMADURAS", ""),
        ("Se desconoce", "CAUSA_DESCONOCIDO", ""),
        ("Shok hipovolemico", "CAUSA_SHOCK_HIPOVOLEMICO", RULE_ESTADOS_CAUSAS),
        ("Shok hipovolémico", "CAUSA_SHOCK_HIPOVOLEMICO", RULE_ESTADOS_CAUSAS),
        ("Shok septico", "CAUSA_SHOCK_SEPTICO", RULE_ESTADOS_CAUSAS),
        ("Shok séptico", "CAUSA_SHOCK_SEPTICO", RULE_ESTADOS_CAUSAS),
        ("Sin determinar", "CAUSA_DESCONOCIDO", RULE_ESTADOS_CAUSAS),
        ("Trauma", "CAUSA_TRAUMA", ""),
        ("Trauma toraxico cerrado", "CAUSA_TRAUMA", RULE_ESTADOS_CAUSAS),
        ("Traumatismo", "CAUSA_TRAUMA", RULE_ESTADOS_CAUSAS),
        ("Traumatismo Craneoencefálico", "CAUSA_TCE", ""),
        ("Traumatismo abdominal", "CAUSA_TRAUMA", RULE_ESTADOS_CAUSAS),
        ("Traumatismo craneo encefalico", "CAUSA_TCE", RULE_ESTADOS_CAUSAS),
        ("Traumatismo cráneo encefálico", "CAUSA_TCE", RULE_ESTADOS_CAUSAS),
        ("Traumatismo toraxico cervical", "CAUSA_TRAUMA", RULE_ESTADOS_CAUSAS),
    ]
    return [(src, tgt, vf, "", rr) for src, tgt, rr in pairs]


def build_all_crosswalks(
    *,
    out_dir: Path,
    ref: ReferenceData,
    classifications: dict[str, list[dict[str, str]]],
) -> tuple[CrosswalkMaps, list[WrittenTableMeta]]:
    """Generate, validate referential integrity, and write all 8 Crosswalk CSVs + Parquets."""
    cw_dir = out_dir / "crosswalks"
    pq_dir = out_dir / "parquet"

    delitos_codes = extract_classification_codes(classifications, "delitos_genero")
    estados_codes = extract_classification_codes(classifications, "estados_causa_judicial")
    causas_codes = extract_classification_codes(classifications, "causas_muerte_violenta")
    relacion_codes = extract_classification_codes(classifications, "relacion_agresor")
    edad_codes = extract_classification_codes(classifications, "rangos_etarios")

    ine_dept_codes = frozenset(ref.dept_by_code.keys())
    ine_muni_codes = frozenset(ref.muni_by_code.keys())

    edad_entries = _build_edad_a_obscd_entries()
    edad_contained_sources = frozenset(src for src, tgt, *_ in edad_entries if tgt)

    specs: list[
        tuple[
            str,
            list[tuple[str, str, str, str, str]],
            frozenset[str],
            frozenset[str] | None,
            frozenset[str],
        ]
    ] = [
        (
            "obs_departamentos_a_ine_dpa",
            _build_departamentos_entries(),
            ine_dept_codes,
            None,
            frozenset(),
        ),
        (
            "obs_municipios_a_ine_dpa",
            _build_municipios_entries(),
            ine_muni_codes,
            None,
            _SUB_MUNICIPAL_LOCALITIES,
        ),
        (
            "obs_delitos_a_obscd",
            _build_delitos_a_obscd_entries(),
            ref.obscd_delitos,
            delitos_codes,
            frozenset(),
        ),
        (
            "obs_ley348_2013_2025_a_2026",
            _build_ley348_2013_2025_a_2026_entries(),
            delitos_codes,
            delitos_codes,
            frozenset(),
        ),
        (
            "obs_relacion_agresor_a_obscd",
            _build_relacion_agresor_a_obscd_entries(),
            ref.obscd_demografia,
            relacion_codes,
            frozenset(),
        ),
        (
            "obs_edad_a_obscd",
            edad_entries,
            ref.obscd_demografia,
            edad_codes,
            edad_contained_sources,
        ),
        (
            "obs_estados_causa_canonico",
            _build_estados_causa_canonico_entries(),
            estados_codes,
            None,
            frozenset(),
        ),
        (
            "obs_causa_muerte_canonico",
            _build_causa_muerte_canonico_entries(),
            causas_codes,
            None,
            frozenset(),
        ),
    ]

    metas: list[WrittenTableMeta] = []
    dept_to_ine: dict[str, str] = {}
    dept_quarantined: set[str] = set()
    muni_to_ine: dict[str, str] = {}
    muni_quarantined: set[str] = set()

    for name, entries, valid_targets, valid_sources, force_n_to_1 in specs:
        rows = _finalize_crosswalk(
            name,
            entries,
            valid_targets=valid_targets,
            valid_sources=valid_sources,
            force_n_to_1=force_n_to_1,
        )
        if name == "obs_departamentos_a_ine_dpa":
            for r in rows:
                if r["target_code"]:
                    dept_to_ine[r["source_code"]] = r["target_code"]
                else:
                    dept_quarantined.add(r["source_code"])
        elif name == "obs_municipios_a_ine_dpa":
            for r in rows:
                if r["target_code"]:
                    muni_to_ine[r["source_code"]] = r["target_code"]
                else:
                    muni_quarantined.add(r["source_code"])

        meta = write_csv_and_parquet(
            kind="crosswalk",
            name=name,
            csv_path=cw_dir / f"{name}.csv",
            parquet_path=pq_dir / f"{name}.parquet",
            rows=rows,
            schema=CROSSWALK_SCHEMA,
        )
        metas.append(meta)

    cw_maps = CrosswalkMaps(
        dept_to_ine=dept_to_ine,
        muni_to_ine=muni_to_ine,
        muni_quarantined=frozenset(muni_quarantined),
        dept_quarantined=frozenset(dept_quarantined),
    )
    return cw_maps, metas
