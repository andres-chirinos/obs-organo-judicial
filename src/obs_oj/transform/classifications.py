"""Controlled local Classification tables (F10) and canonical code lookup helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pyarrow as pa

from obs_oj.transform.io import WrittenTableMeta, write_csv_and_parquet
from obs_oj.transform.text import clean_text, strip_accents

CLASSIFICATION_SCHEMA = pa.schema(
    [
        ("code", pa.string()),
        ("label", pa.string()),
        ("parent_code", pa.string()),
        ("valid_from", pa.string()),
        ("valid_to", pa.string()),
        ("notes", pa.string()),
    ]
)

CLASSIFICATION_NAMES: tuple[str, ...] = (
    "delitos_genero",
    "estados_causa_judicial",
    "causas_muerte_violenta",
    "relacion_agresor",
    "rangos_etarios",
    "cargos_autoridad_electa",
    "causas_acoso_politico",
    "instituciones_judiciales",
    "cargos_tcp",
    "materias_juridicas",
    "sistemas_ddhh",
)


def _row(
    code: str,
    label: str,
    parent_code: str = "",
    valid_from: str = "2013-01-01",
    valid_to: str = "",
    notes: str = "",
) -> dict[str, str]:
    return {
        "code": clean_text(code),
        "label": clean_text(label),
        "parent_code": clean_text(parent_code),
        "valid_from": clean_text(valid_from),
        "valid_to": clean_text(valid_to),
        "notes": clean_text(notes),
    }


def get_delitos_genero_rows() -> list[dict[str, str]]:
    """Return canonical rows for delitos_genero.csv (6 group parents + 37 leaf offenses)."""
    return [
        # Group parents
        _row("GRP_FEMINICIDIO", "Feminicidio (Ley N° 348 Art. 252 bis)", "", "2013-01-01"),
        _row("GRP_INFANTICIDIO", "Infanticidio (Código Penal Art. 258)", "", "2014-01-01"),
        _row(
            "GRP_LEY348", "Delitos de Violencia contra las Mujeres (Ley N° 348)", "", "2013-01-01"
        ),
        _row(
            "GRP_LEY348_ABORTO",
            "Delitos de Aborto (Ley N° 348 / Código Penal)",
            "GRP_LEY348",
            "2013-01-01",
            "",
            "Agrupa Aborto agregado 2013-2025 y sus 5 subtipos desagregados desde 2026.",
        ),
        _row(
            "GRP_LEY263",
            "Trata y Tráfico de Personas y Delitos Conexos (Ley N° 263)",
            "",
            "2012-07-31",
        ),
        _row(
            "GRP_LEY243",
            "Acoso y Violencia Política contra las Mujeres (Ley N° 243)",
            "",
            "2016-01-01",
            "",
            (
                "Comprende acoso político (Art. 7 inc. a) y violencia política "
                "(Art. 7 inc. b) de la Ley N° 243."
            ),
        ),
        # Standalone domain leaves
        _row("FEMINICIDIO", "Feminicidio", "GRP_FEMINICIDIO", "2013-01-01"),
        _row("INFANTICIDIO", "Infanticidio", "GRP_INFANTICIDIO", "2014-01-01"),
        _row(
            "LEY243_ACOSO_VIOLENCIA_POLITICA",
            "Acoso y Violencia Política contra las Mujeres",
            "GRP_LEY243",
            "2016-01-01",
            "",
            (
                "Comprende acoso político (Art. 7 inc. a) y violencia política "
                "(Art. 7 inc. b) de la Ley N° 243."
            ),
        ),
        # Ley 263 leaves (5)
        _row("LEY263_TRATA_PERSONAS", "Trata de Personas", "GRP_LEY263", "2012-07-31"),
        _row("LEY263_TRAFICO_PERSONAS", "Tráfico de Personas", "GRP_LEY263", "2012-07-31"),
        _row("LEY263_PORNOGRAFIA", "Pornografía", "GRP_LEY263", "2012-07-31"),
        _row("LEY263_PROXENETISMO", "Proxenetismo", "GRP_LEY263", "2012-07-31"),
        _row(
            "LEY263_VIOLENCIA_SEXUAL_COMERCIAL",
            "Violencia Sexual Comercial",
            "GRP_LEY263",
            "2012-07-31",
        ),
        # Ley 348 continuous 2013-2026 (14)
        _row("DEL348_ABUSO_SEXUAL", "Abuso sexual", "GRP_LEY348", "2013-01-01"),
        _row("DEL348_ACOSO_SEXUAL", "Acoso sexual", "GRP_LEY348", "2013-01-01"),
        _row(
            "DEL348_ACTOS_SEXUALES_ABUSIVOS", "Actos sexuales abusivos", "GRP_LEY348", "2013-01-01"
        ),
        _row("DEL348_ESTUPRO", "Estupro", "GRP_LEY348", "2013-01-01"),
        _row("DEL348_LESIONES_GRAVES_LEVES", "Lesiones graves y leves", "GRP_LEY348", "2013-01-01"),
        _row("DEL348_LESIONES_GRAVISIMAS", "Lesiones gravísimas", "GRP_LEY348", "2013-01-01"),
        _row("DEL348_RAPTO", "Rapto", "GRP_LEY348", "2013-01-01"),
        _row(
            "DEL348_SUBSTRACCION_MENOR",
            "Substracción de un menor o incapaz",
            "GRP_LEY348",
            "2013-01-01",
        ),
        _row(
            "DEL348_SUSTRACCION_UTILIDADES_FAM",
            "Sustracción de utilidades de actividades económicas familiares",
            "GRP_LEY348",
            "2013-01-01",
        ),
        _row("DEL348_VIOLACION", "Violación", "GRP_LEY348", "2013-01-01"),
        _row(
            "DEL348_VIOLACION_NNA",
            "Violación de infante, niña, niño o adolescente",
            "GRP_LEY348",
            "2013-01-01",
        ),
        _row("DEL348_VIOLENCIA_ECONOMICA", "Violencia económica", "GRP_LEY348", "2013-01-01"),
        _row(
            "DEL348_VIOLENCIA_FAMILIAR",
            "Violencia familiar o doméstica",
            "GRP_LEY348",
            "2013-01-01",
        ),
        _row("DEL348_VIOLENCIA_PATRIMONIAL", "Violencia patrimonial", "GRP_LEY348", "2013-01-01"),
        # Ley 348 Aborto base (aggregate 2013-2025; base subtype 2026)
        _row(
            "DEL348_ABORTO",
            "Aborto",
            "GRP_LEY348_ABORTO",
            "2013-01-01",
            "",
            (
                "Categoría agregada en 2013-2025; categoría base tras desagregación "
                "en 5 subtipos en 2026."
            ),
        ),
        # Ley 348 legacy 2013-2025 omitted from 2026 active 24-category charts (4)
        _row(
            "DEL348_ABUSO_DESHONESTO",
            "Abuso deshonesto",
            "GRP_LEY348",
            "2013-01-01",
            "2026-01-01",
            "Retirado de los gráficos activos de 24 categorías en 2026 (0 casos).",
        ),
        _row(
            "DEL348_ESTERILIZACION_FORZADA",
            "Esterilización forzada",
            "GRP_LEY348",
            "2013-01-01",
            "2026-01-01",
            "Retirado de los gráficos activos de 24 categorías en 2026 (0 casos).",
        ),
        _row(
            "DEL348_PADECIMIENTOS_SEXUALES",
            "Padecimientos sexuales",
            "GRP_LEY348",
            "2013-01-01",
            "2026-01-01",
            "Retirado de los gráficos activos de 24 categorías en 2026 (0 casos).",
        ),
        _row(
            "DEL348_VIOLENCIA_LABORAL",
            "Violencia laboral",
            "GRP_LEY348",
            "2013-01-01",
            "2026-01-01",
            "Retirado de los gráficos activos de 24 categorías en 2026 (0 casos).",
        ),
        # Ley 348 newly tracked in 2026 (10: 4 Aborto subtypes + 6 new offenses)
        _row("DEL348_ABORTO_CULPOSO", "Aborto culposo", "GRP_LEY348_ABORTO", "2026-01-01"),
        _row("DEL348_ABORTO_FORZADO", "Aborto forzado", "GRP_LEY348_ABORTO", "2026-01-01"),
        _row(
            "DEL348_ABORTO_PRETERINTENCIONAL",
            "Aborto preterintencional",
            "GRP_LEY348_ABORTO",
            "2026-01-01",
        ),
        _row(
            "DEL348_ABORTO_LESION_MUERTE",
            "Aborto seguido de lesión o muerte",
            "GRP_LEY348_ABORTO",
            "2026-01-01",
        ),
        _row(
            "DEL348_ABANDONO_MUJER_EMBARAZADA",
            "Abandono de mujer embarazada",
            "GRP_LEY348",
            "2026-01-01",
        ),
        _row("DEL348_ABANDONO_FAMILIAR", "Abandono familiar", "GRP_LEY348", "2026-01-01"),
        _row(
            "DEL348_ABUSO_OBSTETRICO",
            "Abuso obstétrico",
            "GRP_LEY348",
            "2026-01-01",
            "",
            "Presente en libro de trabajo 3359_2026-3.xlsx (11 casos al corte oct 2026).",
        ),
        _row("DEL348_CORRUPCION_MAYORES", "Corrupción de mayores", "GRP_LEY348", "2026-01-01"),
        _row(
            "DEL348_CORRUPCION_NNA",
            "Corrupción de niña, niño o adolescente",
            "GRP_LEY348",
            "2026-01-01",
        ),
        _row(
            "DEL348_INCUMPLIMIENTO_ASISTENCIA",
            "Incumplimiento de deberes de asistencia",
            "GRP_LEY348",
            "2026-01-01",
        ),
    ]


def get_estados_causa_rows() -> list[dict[str, str]]:
    """Return canonical rows for estados_causa_judicial.csv (5 phase parents + 27 leaves)."""
    return [
        # Parents
        _row("FASE_INVESTIGACION", "Investigación y trámite inicial"),
        _row("FASE_JUICIO_SENTENCIA", "Juicio, sentencia y recursos"),
        _row("FASE_SALIDA_EXTINCION", "Salidas procesales, rechazo y extinción"),
        _row(
            "FASE_VIA_ELECTORAL_ADMIN", "Remisión a vía administrativa, constitucional o electoral"
        ),
        _row("FASE_SIN_DATO", "Otras situaciones o sin información"),
        # Investigación
        _row("EST_PRELIMINAR", "Etapa preliminar", "FASE_INVESTIGACION"),
        _row("EST_PREPARATORIA", "Etapa preparatoria", "FASE_INVESTIGACION"),
        _row("EST_ACUSACION", "Acusación formal", "FASE_INVESTIGACION"),
        _row("EST_ABIERTO", "Proceso abierto", "FASE_INVESTIGACION"),
        _row("EST_REBELDIA", "En rebeldía", "FASE_INVESTIGACION"),
        _row("EST_DECLINATORIA", "Declinatoria de competencia", "FASE_INVESTIGACION"),
        _row("EST_CONEXITUD", "Conexitud o acumulación", "FASE_INVESTIGACION"),
        # Juicio y sentencia
        _row("EST_JUICIO", "Etapa de juicio", "FASE_JUICIO_SENTENCIA"),
        _row("EST_SENTENCIA", "Con sentencia", "FASE_JUICIO_SENTENCIA"),
        _row("EST_CONDENA", "Con condena", "FASE_JUICIO_SENTENCIA"),
        _row("EST_ABSOLUCION", "Con absolución", "FASE_JUICIO_SENTENCIA"),
        _row("EST_APELACIONES", "Apelaciones", "FASE_JUICIO_SENTENCIA"),
        _row("EST_PROC_ABREVIADO", "Procedimiento abreviado", "FASE_JUICIO_SENTENCIA"),
        # Salidas y extinción
        _row("EST_RECHAZADO", "Rechazado", "FASE_SALIDA_EXTINCION"),
        _row("EST_SOBRESEIDO", "Sobreseimiento / sobreseído", "FASE_SALIDA_EXTINCION"),
        _row("EST_DESESTIMADO", "Desestimado", "FASE_SALIDA_EXTINCION"),
        _row("EST_EXTINGUIDO", "Extinguido", "FASE_SALIDA_EXTINCION"),
        _row(
            "EST_EXTINCION_MUERTE_AUTOR",
            "Extinción por muerte del autor",
            "FASE_SALIDA_EXTINCION",
        ),
        _row(
            "EST_TERMINACION_MENOR",
            "Terminación anticipada por ser el autor menor de edad",
            "FASE_SALIDA_EXTINCION",
        ),
        _row("EST_SALIDA_ALTERNATIVA", "Salida alternativa", "FASE_SALIDA_EXTINCION"),
        _row("EST_CERRADO", "Cerrado", "FASE_SALIDA_EXTINCION"),
        # Vía electoral / administrativa (ACOBOL Ley 243)
        _row("EST_REMITIDO_MP", "Remitido al Ministerio Público", "FASE_VIA_ELECTORAL_ADMIN"),
        _row(
            "EST_VIA_ADMINISTRATIVA",
            "Remitido a la vía administrativa",
            "FASE_VIA_ELECTORAL_ADMIN",
        ),
        _row(
            "EST_VIA_CONSTITUCIONAL",
            "Remitido a la vía constitucional",
            "FASE_VIA_ELECTORAL_ADMIN",
        ),
        _row("EST_INSTANCIA_ELECTORAL", "Instancia electoral", "FASE_VIA_ELECTORAL_ADMIN"),
        # Sin dato / Otra
        _row("EST_OTRA", "Otra situación procesal", "FASE_SIN_DATO"),
        _row("EST_DESCONOCIDO", "Se desconoce / sin datos", "FASE_SIN_DATO"),
    ]


def get_causas_muerte_rows() -> list[dict[str, str]]:
    """Return canonical rows for causas_muerte_violenta.csv (17 canonical causes)."""
    return [
        _row("CAUSA_ASFIXIA", "Asfixia (mecánica o secundaria)"),
        _row("CAUSA_ARMA_BLANCA", "Arma blanca / objeto punzocortante"),
        _row("CAUSA_ARMA_FUEGO", "Arma de fuego"),
        _row("CAUSA_TRAUMA", "Trauma / traumatismo"),
        _row("CAUSA_TCE", "Traumatismo cráneo encefálico"),
        _row("CAUSA_POLITRAUMA", "Policontusiones / politraumatismo"),
        _row("CAUSA_SHOCK_HIPOVOLEMICO", "Shock hipovolémico"),
        _row("CAUSA_SHOCK_SEPTICO", "Shock séptico"),
        _row("CAUSA_ENVENENAMIENTO", "Envenenamiento"),
        _row("CAUSA_INTOXICACION", "Intoxicación"),
        _row("CAUSA_QUEMADURAS", "Quemaduras"),
        _row("CAUSA_ACIDO", "Ataque con ácido"),
        _row("CAUSA_PARO_CARDIACO", "Paro cardíaco"),
        _row("CAUSA_AGRESION_FISICA", "Agresión física"),
        _row("CAUSA_ABORTO", "Aborto"),
        _row("CAUSA_OTRO", "Otra causa de muerte"),
        _row("CAUSA_DESCONOCIDO", "Se desconoce / sin determinar"),
    ]


def get_relacion_agresor_rows() -> list[dict[str, str]]:
    """Return canonical rows for relacion_agresor.csv (4 parents + 24 leaves)."""
    return [
        # Parents
        _row("GRP_REL_PAREJA", "Relación de pareja o expareja"),
        _row("GRP_REL_CONSANGUINEA", "Parentesco consanguíneo"),
        _row("GRP_REL_AFINIDAD", "Parentesco por afinidad o familia ensamblada"),
        _row("GRP_REL_OTROS", "Coautoría mixta, amistad, ninguna u otra relación"),
        # Pareja
        _row("REL_PAREJA", "Pareja", "GRP_REL_PAREJA"),
        _row("REL_ENAMORADO", "Enamorado/a", "GRP_REL_PAREJA"),
        _row("REL_CONCUBINO", "Concubino/a", "GRP_REL_PAREJA"),
        _row("REL_CONYUGE", "Cónyuge / esposo", "GRP_REL_PAREJA"),
        _row("REL_EX_PAREJA", "Ex pareja", "GRP_REL_PAREJA"),
        _row("REL_EX_CONCUBINO", "Ex concubino/a", "GRP_REL_PAREJA"),
        _row("REL_EX_CONYUGE", "Ex cónyuge / ex esposo", "GRP_REL_PAREJA"),
        # Consanguínea
        _row("REL_MADRE", "Madre", "GRP_REL_CONSANGUINEA"),
        _row("REL_PADRE", "Padre", "GRP_REL_CONSANGUINEA"),
        _row("REL_MADRE_PADRE", "Madre y padre", "GRP_REL_CONSANGUINEA"),
        _row("REL_ABUELO", "Abuela/o", "GRP_REL_CONSANGUINEA"),
        _row("REL_TIO", "Tía/o", "GRP_REL_CONSANGUINEA"),
        _row("REL_PRIMO", "Primo/a", "GRP_REL_CONSANGUINEA"),
        # Afinidad
        _row("REL_PADRASTRO", "Padrastro", "GRP_REL_AFINIDAD"),
        _row("REL_MADRASTRA", "Madrastra", "GRP_REL_AFINIDAD"),
        _row("REL_HERMANASTRO", "Hermanastra/o", "GRP_REL_AFINIDAD"),
        _row("REL_SOBRINO_POLITICO", "Sobrino político", "GRP_REL_AFINIDAD"),
        _row("REL_HIJASTRA_YERNO", "Hijastra / yerno", "GRP_REL_AFINIDAD"),
        # Otros y coautoría mixta
        _row(
            "REL_PADRASTRO_MADRE",
            "Padrastro y madre (coautoría mixta)",
            "GRP_REL_OTROS",
            "2013-01-01",
            "",
            "Coautoría que combina vínculo por afinidad y consanguíneo.",
        ),
        _row(
            "REL_MADRASTRA_PADRE",
            "Madrastra y padre (coautoría mixta)",
            "GRP_REL_OTROS",
            "2013-01-01",
            "",
            "Coautoría que combina vínculo por afinidad y consanguíneo.",
        ),
        _row("REL_AMISTAD", "Amistad / amigo", "GRP_REL_OTROS"),
        _row("REL_NINGUNA", "Ninguna relación", "GRP_REL_OTROS"),
        _row("REL_OTRO", "Otra relación", "GRP_REL_OTROS"),
        _row("REL_DESCONOCIDO", "Se desconoce", "GRP_REL_OTROS"),
    ]


def get_rangos_etarios_rows() -> list[dict[str, str]]:
    """Return canonical rows for rangos_etarios.csv (3 scheme parents + 31 leaf bands)."""
    return [
        # Scheme parents
        _row("ESQ_INFANTICIDIO", "Esquema etario Infanticidios (OBS)", "", "2014-01-01"),
        _row("ESQ_HUERFANOS", "Esquema etario Huérfanos de Feminicidio (OBS)", "", "2020-01-01"),
        _row(
            "ESQ_FEMINICIDIO",
            "Esquema etario Feminicidios y microdatos st/v1 (OBS)",
            "",
            "2013-01-01",
        ),
        # Infanticidio (11)
        _row("EDAD_FETO", "Feto", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_RECIEN_NACIDO", "Recién nacido/a", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_MENOR_1_ANIO", "Menor de 1 año (meses)", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_INF_00_02", "0 a 2 años (Infanticidio)", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_INF_03_04", "3 a 4 años (Infanticidio)", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_INF_05_06", "5 a 6 años (Infanticidio)", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_INF_07_08", "7 a 8 años (Infanticidio)", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_INF_09_10", "9 a 10 años (Infanticidio)", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_INF_11_12", "11 a 12 años (Infanticidio)", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row("EDAD_INF_OTRO", "Otro rango etario (Infanticidio)", "ESQ_INFANTICIDIO", "2014-01-01"),
        _row(
            "EDAD_NN", "Edad no determinada / NN (Infanticidio)", "ESQ_INFANTICIDIO", "2014-01-01"
        ),
        # Huérfanos (7)
        _row("EDAD_HUE_00_01", "0 a 1 año (Huérfanos)", "ESQ_HUERFANOS", "2020-01-01"),
        _row("EDAD_HUE_01_03", "1 a 3 años (Huérfanos)", "ESQ_HUERFANOS", "2020-01-01"),
        _row("EDAD_HUE_03_06", "3 a 6 años (Huérfanos)", "ESQ_HUERFANOS", "2020-01-01"),
        _row("EDAD_HUE_06_12", "6 a 12 años (Huérfanos)", "ESQ_HUERFANOS", "2020-01-01"),
        _row("EDAD_HUE_12_15", "12 a 15 años (Huérfanos)", "ESQ_HUERFANOS", "2020-01-01"),
        _row(
            "EDAD_HUE_15_18",
            "15 a 18 años (Huérfanos menores de edad)",
            "ESQ_HUERFANOS",
            "2020-01-01",
            "",
            "Intervalo semiabierto [15, 18) correspondiente a menores huérfanos.",
        ),
        _row(
            "EDAD_HUE_SIN_REGISTRO",
            "Sin registro de edad (Huérfanos)",
            "ESQ_HUERFANOS",
            "2020-01-01",
        ),
        # Feminicidios + st/v1 (13)
        _row("EDAD_FEM_10_15", "10 a 15 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row("EDAD_FEM_16_20", "16 a 20 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row("EDAD_FEM_21_25", "21 a 25 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row("EDAD_FEM_26_30", "26 a 30 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row("EDAD_FEM_31_35", "31 a 35 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row("EDAD_FEM_36_40", "36 a 40 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row("EDAD_FEM_41_45", "41 a 45 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row(
            "EDAD_ST_40_45",
            "40 a 45 años (microdato st/v1)",
            "ESQ_FEMINICIDIO",
            "2013-01-01",
            "",
            "Valor literal '40 - 45' observado en st/v1; contenido en [40, 49].",
        ),
        _row("EDAD_FEM_46_50", "46 a 50 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row("EDAD_FEM_51_55", "51 a 55 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row("EDAD_FEM_56_60", "56 a 60 años (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"),
        _row(
            "EDAD_FEM_60_MAS", "60 años en adelante (Feminicidio)", "ESQ_FEMINICIDIO", "2013-01-01"
        ),
        _row(
            "EDAD_FEM_OTRO",
            "Otro o sin dato de edad (Feminicidio)",
            "ESQ_FEMINICIDIO",
            "2013-01-01",
        ),
    ]


def get_cargos_autoridad_electa_rows() -> list[dict[str, str]]:
    """Return canonical rows for cargos_autoridad_electa.csv (13 OEP Ley 243 positions)."""
    return [
        _row("CARGO_ALCALDESA", "Alcaldesa", "", "2016-01-01"),
        _row("CARGO_ASAMB_DEP_NPIOC", "Asambleísta Departamental NPIOC", "", "2016-01-01"),
        _row(
            "CARGO_ASAMB_DEP_POBLACION",
            "Asambleísta Departamental por Población",
            "",
            "2016-01-01",
        ),
        _row(
            "CARGO_ASAMB_DEP_TERRITORIO",
            "Asambleísta Departamental por Territorio",
            "",
            "2016-01-01",
        ),
        _row("CARGO_CONCEJAL", "Concejal", "", "2016-01-01"),
        _row("CARGO_MIEMBRO_SINDICAL", "Miembro Sindical", "", "2016-01-01"),
        _row("CARGO_ASAMB_GAIOC", "Asambleísta GAIOC", "", "2016-01-01"),
        _row("CARGO_VICEPRESIDENTA", "Vicepresidenta", "", "2016-01-01"),
        _row("CARGO_SENADORA", "Senadora", "", "2016-01-01"),
        _row("CARGO_GOBERNADORA", "Gobernadora", "", "2016-01-01"),
        _row("CARGO_DIPUTADA_PLURINOMINAL", "Diputada Plurinominal", "", "2016-01-01"),
        _row("CARGO_EX_CANDIDATA", "Ex candidata", "", "2016-01-01"),
        _row("CARGO_OTRA", "Otra autoridad o cargo", "", "2016-01-01"),
    ]


def get_causas_acoso_politico_rows() -> list[dict[str, str]]:
    """Return canonical rows for causas_acoso_politico.csv (10 ACOBOL Ley 243 causes)."""
    return [
        _row("CAUSA_AP_DISCRIMINACION", "Discriminación", "", "2018-01-01"),
        _row("CAUSA_AP_FISCALIZACION", "Fiscalización", "", "2018-01-01"),
        _row(
            "CAUSA_AP_PRESION_RENUNCIA",
            "Presión para renunciar",
            "",
            "2018-01-01",
            "",
            "Normaliza errata de origen 'Presión para remunciar'.",
        ),
        _row("CAUSA_AP_LIMITACION_FUNCIONES", "Limitación de funciones", "", "2018-01-01"),
        _row(
            "CAUSA_AP_DIVULGACION_FALSA",
            "Divulgación de información falsa para desprestigiar a la autoridad",
            "",
            "2018-01-01",
        ),
        _row(
            "CAUSA_AP_RETENCION_SALARIOS",
            "Retención y descuento de salarios",
            "",
            "2018-01-01",
            "",
            "Normaliza errata de origen 'Retención y decuento de salarios'.",
        ),
        _row("CAUSA_AP_GESTION_COMPARTIDA", "Gestión compartida", "", "2018-01-01"),
        _row("CAUSA_AP_CONFLICTO_ATRIBUCIONES", "Conflicto de atribuciones", "", "2018-01-01"),
        _row("CAUSA_AP_AFINIDAD_POLITICA", "Conflictos por afinidad política", "", "2018-01-01"),
        _row("CAUSA_AP_OTROS", "Otros motivos de acoso político", "", "2018-01-01"),
    ]


def get_instituciones_judiciales_rows() -> list[dict[str, str]]:
    """Return canonical rows for instituciones_judiciales.csv (3 parents + 16 institutions)."""
    return [
        # Parents
        _row("GRP_OJ_BOLIVIA", "Órgano Judicial y Justicia Constitucional de Bolivia"),
        _row("GRP_ATENCION_ESTADO", "Instituciones de atención, investigación y defensa"),
        _row("GRP_ORGANOS_INTL", "Órganos internacionales de derechos humanos"),
        # Órgano Judicial & Justicia Constitucional
        _row("INST_TSJ", "Tribunal Supremo de Justicia (TSJ)", "GRP_OJ_BOLIVIA"),
        _row("INST_TCP", "Tribunal Constitucional Plurinacional (TCP)", "GRP_OJ_BOLIVIA"),
        _row("INST_TA", "Tribunal Agroambiental (TA)", "GRP_OJ_BOLIVIA"),
        _row("INST_CM", "Consejo de la Magistratura", "GRP_OJ_BOLIVIA"),
        _row("INST_EJE", "Escuela de Jueces del Estado (EJE)", "GRP_OJ_BOLIVIA"),
        _row("INST_TDJ", "Tribunales Departamentales de Justicia (TDJ)", "GRP_OJ_BOLIVIA"),
        _row(
            "INST_COMITE_GENERO",
            "Comité de Género del Órgano Judicial y TCP",
            "GRP_OJ_BOLIVIA",
        ),
        # Estado / atención / electoral / asociativo
        _row("INST_MP", "Ministerio Público / Fiscalía General del Estado", "GRP_ATENCION_ESTADO"),
        _row(
            "INST_FELCV",
            "Fuerza Especial de Lucha Contra la Violencia (FELCV)",
            "GRP_ATENCION_ESTADO",
        ),
        _row(
            "INST_SEPDAVI",
            "Servicio Plurinacional de Asistencia a la Víctima (SEPDAVI)",
            "GRP_ATENCION_ESTADO",
        ),
        _row(
            "INST_SEPDEP",
            "Servicio Plurinacional de Defensa Pública (SEPDEP)",
            "GRP_ATENCION_ESTADO",
        ),
        _row("INST_OEP", "Órgano Electoral Plurinacional (OEP / TSE)", "GRP_ATENCION_ESTADO"),
        _row(
            "INST_ACOBOL",
            "Asociación de Concejalas y Alcaldesas de Bolivia (ACOBOL)",
            "GRP_ATENCION_ESTADO",
        ),
        # Órganos internacionales
        _row("INST_CIDH", "Comisión Interamericana de Derechos Humanos (CIDH)", "GRP_ORGANOS_INTL"),
        _row(
            "INST_CORTE_IDH",
            "Corte Interamericana de Derechos Humanos (Corte IDH)",
            "GRP_ORGANOS_INTL",
        ),
        _row("INST_TEDH", "Tribunal Europeo de Derechos Humanos (TEDH)", "GRP_ORGANOS_INTL"),
    ]


def get_cargos_tcp_rows() -> list[dict[str, str]]:
    """Return canonical rows for cargos_tcp.csv (14 TCP 2022 positions)."""
    return [
        _row("TCP_MAGISTRADO", "Magistradas/os", "", "2022-01-01"),
        _row("TCP_LETRADO", "Letradas/os", "", "2022-01-01"),
        _row("TCP_ASISTENTE_NORMATIVO", "Asistentes normativos", "", "2022-01-01"),
        _row("TCP_ASISTENTE_TUTELAR", "Asistente tutelar", "", "2022-01-01"),
        _row("TCP_ABOGADO_JURISPRUDENCIA", "Abogados de jurisprudencia", "", "2022-01-01"),
        _row("TCP_ANALISTA", "Analistas", "", "2022-01-01"),
        _row("TCP_ESPECIALISTA", "Especialistas", "", "2022-01-01"),
        _row("TCP_COORDINADOR", "Coordinadores", "", "2022-01-01"),
        _row("TCP_RESPONSABLE", "Responsables", "", "2022-01-01"),
        _row("TCP_TECNICO", "Técnicos", "", "2022-01-01"),
        _row("TCP_TECNICO_II", "Técnico II", "", "2022-01-01"),
        _row("TCP_TECNICO_III", "Técnico III", "", "2022-01-01"),
        _row("TCP_AUXILIAR", "Auxiliar", "", "2022-01-01"),
        _row("TCP_CONSULTOR", "Consultores", "", "2022-01-01"),
    ]


def get_materias_juridicas_rows() -> list[dict[str, str]]:
    """Return canonical rows for materias_juridicas.csv (2 parents + 33 leaves)."""
    return [
        # Parents
        _row("GRP_RAMA_JURISDICCIONAL", "Ramas jurisdiccionales y salas"),
        _row("GRP_TEMATICA_BJ", "Temáticas jurídicas y de derechos humanos (Biblioteca Jurídica)"),
        # Ramas jurisdiccionales (Concurso de Sentencias + TSJ Salas)
        _row("MAT_PENAL", "Penal", "GRP_RAMA_JURISDICCIONAL"),
        _row("MAT_CIVIL", "Civil", "GRP_RAMA_JURISDICCIONAL"),
        _row("MAT_FAMILIAR", "Familiar", "GRP_RAMA_JURISDICCIONAL"),
        _row("MAT_AGROAMBIENTAL", "Agroambiental", "GRP_RAMA_JURISDICCIONAL"),
        _row("MAT_CONSTITUCIONAL", "Constitucional", "GRP_RAMA_JURISDICCIONAL"),
        _row("MAT_LABORAL", "Laboral", "GRP_RAMA_JURISDICCIONAL"),
        _row("MAT_PLENA", "Sala Plena / competencia general", "GRP_RAMA_JURISDICCIONAL"),
        # Temáticas Biblioteca Jurídica (all 26 observed themes)
        _row("MAT_VIOLENCIA_GENERO", "Violencia en razón de género", "GRP_TEMATICA_BJ"),
        _row("MAT_IGUALDAD_NO_DISC", "Igualdad y no discriminación", "GRP_TEMATICA_BJ"),
        _row(
            "MAT_DERECHOS_SEXUALES_REP",
            "Derechos sexuales y derechos reproductivos",
            "GRP_TEMATICA_BJ",
        ),
        _row("MAT_NORMATIVA_NACIONAL", "Normativa nacional", "GRP_TEMATICA_BJ"),
        _row("MAT_ACCESO_JUSTICIA", "Acceso a la justicia", "GRP_TEMATICA_BJ"),
        _row("MAT_DISC_INTERSECCIONAL", "Discriminación interseccional", "GRP_TEMATICA_BJ"),
        _row("MAT_OBLIGACIONES_ESTADO", "Obligaciones del Estado", "GRP_TEMATICA_BJ"),
        _row("MAT_INTERES_SUPERIOR_NNA", "Interés superior del niño", "GRP_TEMATICA_BJ"),
        _row("MAT_DEBIDA_DILIGENCIA", "Debida diligencia", "GRP_TEMATICA_BJ"),
        _row("MAT_VIOLENCIA_SEXUAL", "Violencia sexual", "GRP_TEMATICA_BJ"),
        _row("MAT_VIOLENCIA_OBSTETRICA", "Violencia obstétrica", "GRP_TEMATICA_BJ"),
        _row(
            "MAT_DISC_ORIENTACION_SEXUAL",
            "Discriminación por orientación sexual",
            "GRP_TEMATICA_BJ",
        ),
        _row("MAT_IDENTIDADES_DIVERSAS", "Identidades diversas", "GRP_TEMATICA_BJ"),
        _row("MAT_ACOSO_SEXUAL", "Acoso sexual", "GRP_TEMATICA_BJ"),
        _row("MAT_DECLARACION_VICTIMA", "Declaración de la víctima", "GRP_TEMATICA_BJ"),
        _row("MAT_DERECHO_SALUD", "Derecho a la salud", "GRP_TEMATICA_BJ"),
        _row("MAT_RECURSO_EFECTIVO", "Acceso a un recurso efectivo", "GRP_TEMATICA_BJ"),
        _row("MAT_MUJERES_PRIVADAS_LIBERTAD", "Mujeres privadas de libertad", "GRP_TEMATICA_BJ"),
        _row("MAT_TRATA_TRAFICO", "Trata y tráfico", "GRP_TEMATICA_BJ"),
        _row("MAT_VIOLENCIA_INSTITUCIONAL", "Violencia institucional", "GRP_TEMATICA_BJ"),
        _row("MAT_VIOLENCIA_POLITICA", "Violencia política", "GRP_TEMATICA_BJ"),
        _row("MAT_FEMINICIDIO", "Feminicidio", "GRP_TEMATICA_BJ"),
        _row("MAT_ACOSO_DIGITAL", "Acoso digital", "GRP_TEMATICA_BJ"),
        _row("MAT_ACTOS_CORRUPCION", "Actos de corrupción", "GRP_TEMATICA_BJ"),
        _row("MAT_DERECHO_PROPIEDAD", "Derecho a la propiedad", "GRP_TEMATICA_BJ"),
        _row("MAT_VIOLENCIA_ECONOMICA", "Violencia económica", "GRP_TEMATICA_BJ"),
    ]


def get_sistemas_ddhh_rows() -> list[dict[str, str]]:
    """Return canonical rows for sistemas_ddhh.csv (4 system roots + 11 organs/committees)."""
    return [
        # System roots
        _row("SIS_UNIVERSAL", "Sistema Universal de Derechos Humanos (ONU)"),
        _row("SIS_INTERAMERICANO", "Sistema Interamericano de Derechos Humanos (OEA)"),
        _row("SIS_EUROPEO", "Sistema Europeo de Derechos Humanos (Consejo de Europa)"),
        _row("SIS_NACIONAL_BO", "Sistema Constitucional y Judicial Boliviano"),
        # Universal treaty bodies
        _row(
            "COM_CEDAW",
            "Comité para la Eliminación de la Discriminación contra la Mujer (CEDAW)",
            "SIS_UNIVERSAL",
        ),
        _row("COM_CCPR", "Comité de Derechos Humanos (CCPR)", "SIS_UNIVERSAL"),
        _row("COM_CRC", "Comité de los Derechos del Niño (CRC)", "SIS_UNIVERSAL"),
        _row(
            "COM_CESCR",
            "Comité de Derechos Económicos, Sociales y Culturales (CESCR)",
            "SIS_UNIVERSAL",
        ),
        _row("COM_CAT", "Comité contra la Tortura (CAT)", "SIS_UNIVERSAL"),
        _row(
            "COM_CERD",
            "Comité para la Eliminación de la Discriminación Racial (CERD)",
            "SIS_UNIVERSAL",
        ),
        _row("COM_CED", "Comité contra la Desaparición Forzada (CED)", "SIS_UNIVERSAL"),
        # Inter-American organs
        _row(
            "ORG_CIDH", "Comisión Interamericana de Derechos Humanos (CIDH)", "SIS_INTERAMERICANO"
        ),
        _row(
            "ORG_CORTE_IDH",
            "Corte Interamericana de Derechos Humanos (Corte IDH)",
            "SIS_INTERAMERICANO",
        ),
        _row("ORG_OEA", "Organización de los Estados Americanos (OEA)", "SIS_INTERAMERICANO"),
        # European organ
        _row("ORG_TEDH", "Tribunal Europeo de Derechos Humanos (TEDH)", "SIS_EUROPEO"),
    ]


def build_all_classifications(
    out_dir: Path,
) -> tuple[dict[str, list[dict[str, str]]], list[WrittenTableMeta]]:
    """Generate and write all 11 Classification CSVs and Parquet mirrors."""
    cls_dir = out_dir / "classifications"
    pq_dir = out_dir / "parquet"

    builders = {
        "delitos_genero": get_delitos_genero_rows,
        "estados_causa_judicial": get_estados_causa_rows,
        "causas_muerte_violenta": get_causas_muerte_rows,
        "relacion_agresor": get_relacion_agresor_rows,
        "rangos_etarios": get_rangos_etarios_rows,
        "cargos_autoridad_electa": get_cargos_autoridad_electa_rows,
        "causas_acoso_politico": get_causas_acoso_politico_rows,
        "instituciones_judiciales": get_instituciones_judiciales_rows,
        "cargos_tcp": get_cargos_tcp_rows,
        "materias_juridicas": get_materias_juridicas_rows,
        "sistemas_ddhh": get_sistemas_ddhh_rows,
    }

    tables: dict[str, list[dict[str, str]]] = {}
    metas: list[WrittenTableMeta] = []

    for name in CLASSIFICATION_NAMES:
        rows = builders[name]()
        # Internal integrity assertion: unique codes & valid parent_code
        codes = [r["code"] for r in rows]
        if len(codes) != len(set(codes)):
            raise AssertionError(f"Duplicate code in classification {name}")
        code_set = set(codes)
        for r in rows:
            if r["parent_code"] and r["parent_code"] not in code_set:
                raise AssertionError(
                    f"Classification {name}: unknown parent_code {r['parent_code']!r}"
                )
        tables[name] = rows
        meta = write_csv_and_parquet(
            kind="classification",
            name=name,
            csv_path=cls_dir / f"{name}.csv",
            parquet_path=pq_dir / f"{name}.parquet",
            rows=rows,
            schema=CLASSIFICATION_SCHEMA,
        )
        metas.append(meta)

    return tables, metas


# ---------------------------------------------------------------------------
# Deterministic raw-label -> canonical classification code lookup maps
# ---------------------------------------------------------------------------

_LEY348_RAW_TO_CODE: dict[str, str] = {
    "aborto": "DEL348_ABORTO",
    "aborto culposo": "DEL348_ABORTO_CULPOSO",
    "aborto forzado": "DEL348_ABORTO_FORZADO",
    "aborto preterintencional": "DEL348_ABORTO_PRETERINTENCIONAL",
    "aborto seguido de lesion o muerte": "DEL348_ABORTO_LESION_MUERTE",
    "abandono de mujer embarazada": "DEL348_ABANDONO_MUJER_EMBARAZADA",
    "abandono familiar": "DEL348_ABANDONO_FAMILIAR",
    "abuso deshonesto": "DEL348_ABUSO_DESHONESTO",
    "abuso obstetrico": "DEL348_ABUSO_OBSTETRICO",
    "abuso sexual": "DEL348_ABUSO_SEXUAL",
    "acoso sexual": "DEL348_ACOSO_SEXUAL",
    "actos sexuales abusivos": "DEL348_ACTOS_SEXUALES_ABUSIVOS",
    "corrupcion de mayores": "DEL348_CORRUPCION_MAYORES",
    "corrupcion nino/nina adolecente": "DEL348_CORRUPCION_NNA",
    "corrupcion de nina, nino o adolescente": "DEL348_CORRUPCION_NNA",
    "esterilizacion forzada": "DEL348_ESTERILIZACION_FORZADA",
    "estupro": "DEL348_ESTUPRO",
    "incumplimiento de deberes de asistencia": "DEL348_INCUMPLIMIENTO_ASISTENCIA",
    "lesiones graves y leves": "DEL348_LESIONES_GRAVES_LEVES",
    "lesiones gravisimas": "DEL348_LESIONES_GRAVISIMAS",
    "padecimientos sexuales": "DEL348_PADECIMIENTOS_SEXUALES",
    "rapto": "DEL348_RAPTO",
    "substraccion de un menor o incapaz": "DEL348_SUBSTRACCION_MENOR",
    "sustraccion de utilidades de actividades economicas familiares": (
        "DEL348_SUSTRACCION_UTILIDADES_FAM"
    ),
    "violacion": "DEL348_VIOLACION",
    "violacion de infante, nina, nino o adolescente": "DEL348_VIOLACION_NNA",
    "violacion de infante nina nino o adolescente": "DEL348_VIOLACION_NNA",
    "violencia economica": "DEL348_VIOLENCIA_ECONOMICA",
    "violencia familiar o domestica": "DEL348_VIOLENCIA_FAMILIAR",
    "violencia laboral": "DEL348_VIOLENCIA_LABORAL",
    "violencia patrimonial": "DEL348_VIOLENCIA_PATRIMONIAL",
}

_LEY263_RAW_TO_CODE: dict[str, str] = {
    "pornografia": "LEY263_PORNOGRAFIA",
    "proxenetismo": "LEY263_PROXENETISMO",
    "trafico de personas": "LEY263_TRAFICO_PERSONAS",
    "trata de personas": "LEY263_TRATA_PERSONAS",
    "violencia sexual comercial": "LEY263_VIOLENCIA_SEXUAL_COMERCIAL",
}

_ESTADO_CAUSA_RAW_TO_CODE: dict[str, str] = {
    "abierto": "EST_ABIERTO",
    "abreviado": "EST_PROC_ABREVIADO",
    "acusacion": "EST_ACUSACION",
    "acusacion formal": "EST_ACUSACION",
    "apelaciones": "EST_APELACIONES",
    "cerrado": "EST_CERRADO",
    "con absolucion": "EST_ABSOLUCION",
    "con condena": "EST_CONDENA",
    "con sentencia": "EST_SENTENCIA",
    "condena": "EST_CONDENA",
    "conexitud o acumulacion": "EST_CONEXITUD",
    "declinatoria competencia": "EST_DECLINATORIA",
    "declinatoria de competencias": "EST_DECLINATORIA",
    "desestimado": "EST_DESESTIMADO",
    "en blanco": "EST_DESCONOCIDO",
    "en rebeldia": "EST_REBELDIA",
    "etapa de juicio": "EST_JUICIO",
    "etapa preliminar": "EST_PRELIMINAR",
    "etapa preparatoria": "EST_PREPARATORIA",
    "exinguido": "EST_EXTINGUIDO",
    "extincion por muerte del autor": "EST_EXTINCION_MUERTE_AUTOR",
    "extinguido": "EST_EXTINGUIDO",
    "instancia electoral": "EST_INSTANCIA_ELECTORAL",
    "juicio": "EST_JUICIO",
    "otra": "EST_OTRA",
    "preliminar": "EST_PRELIMINAR",
    "preparatoria": "EST_PREPARATORIA",
    "preparatorio": "EST_PREPARATORIA",
    "procedimiento abreviado": "EST_PROC_ABREVIADO",
    "rechazado": "EST_RECHAZADO",
    "rechazo": "EST_RECHAZADO",
    "remitido a la via administrativa": "EST_VIA_ADMINISTRATIVA",
    "remitido a la via constitucional": "EST_VIA_CONSTITUCIONAL",
    "remitido al ministerio publico": "EST_REMITIDO_MP",
    "salida alternativa": "EST_SALIDA_ALTERNATIVA",
    "salida altternativa": "EST_SALIDA_ALTERNATIVA",
    "se desconoce": "EST_DESCONOCIDO",
    "sentencia": "EST_SENTENCIA",
    "sin datos": "EST_DESCONOCIDO",
    "sobreseido": "EST_SOBRESEIDO",
    "sobreseimiento": "EST_SOBRESEIDO",
    "terminacion anticipada por ser el autor menor de edad": "EST_TERMINACION_MENOR",
    "terminacion anticipada, por ser el autor menor de edad": "EST_TERMINACION_MENOR",
}

_CAUSA_MUERTE_RAW_TO_CODE: dict[str, str] = {
    "aborto": "CAUSA_ABORTO",
    "agresion fisica": "CAUSA_AGRESION_FISICA",
    "arma blanca": "CAUSA_ARMA_BLANCA",
    "arma de fuego": "CAUSA_ARMA_FUEGO",
    "asfixia": "CAUSA_ASFIXIA",
    "asfixia mecanica": "CAUSA_ASFIXIA",
    "asfixia secundaria": "CAUSA_ASFIXIA",
    "ataque con acido": "CAUSA_ACIDO",
    "degollado": "CAUSA_ARMA_BLANCA",
    "envenenamiento": "CAUSA_ENVENENAMIENTO",
    "herida punzocortante": "CAUSA_ARMA_BLANCA",
    "intoxicacion": "CAUSA_INTOXICACION",
    "objeto punzocortante": "CAUSA_ARMA_BLANCA",
    "organos fosforados": "CAUSA_ENVENENAMIENTO",
    "otro": "CAUSA_OTRO",
    "paro cardiaco": "CAUSA_PARO_CARDIACO",
    "poli traumatismo": "CAUSA_POLITRAUMA",
    "poli traumatismo - violacion": "CAUSA_POLITRAUMA",
    "policontusiones": "CAUSA_POLITRAUMA",
    "por determinar": "CAUSA_DESCONOCIDO",
    "quemaduras": "CAUSA_QUEMADURAS",
    "se desconoce": "CAUSA_DESCONOCIDO",
    "shok hipovolemico": "CAUSA_SHOCK_HIPOVOLEMICO",
    "shok septico": "CAUSA_SHOCK_SEPTICO",
    "sin determinar": "CAUSA_DESCONOCIDO",
    "trauma": "CAUSA_TRAUMA",
    "trauma toraxico cerrado": "CAUSA_TRAUMA",
    "traumatismo": "CAUSA_TRAUMA",
    "traumatismo abdominal": "CAUSA_TRAUMA",
    "traumatismo craneo encefalico": "CAUSA_TCE",
    "traumatismo craneoencefalico": "CAUSA_TCE",
    "traumatismo toraxico cervical": "CAUSA_TRAUMA",
}

_RELACION_RAW_TO_CODE: dict[str, str] = {
    "abuela/o": "REL_ABUELO",
    "amigo": "REL_AMISTAD",
    "amistad": "REL_AMISTAD",
    "concubina": "REL_CONCUBINO",
    "concubino": "REL_CONCUBINO",
    "conyugue": "REL_CONYUGE",
    "enamorado": "REL_ENAMORADO",
    "esposo": "REL_CONYUGE",
    "ex concubino": "REL_EX_CONCUBINO",
    "ex esposo": "REL_EX_CONYUGE",
    "ex pareja": "REL_EX_PAREJA",
    "exconcubina": "REL_EX_CONCUBINO",
    "hermanastra": "REL_HERMANASTRO",
    "hermanastra/o": "REL_HERMANASTRO",
    "hijastra yerno": "REL_HIJASTRA_YERNO",
    "madrastra": "REL_MADRASTRA",
    "madrastra y padre": "REL_MADRASTRA_PADRE",
    "madre": "REL_MADRE",
    "madre - padrastro": "REL_PADRASTRO_MADRE",
    "madre - padre": "REL_MADRE_PADRE",
    "madre y padastro": "REL_PADRASTRO_MADRE",
    "madre y padrastro": "REL_PADRASTRO_MADRE",
    "madre y padre": "REL_MADRE_PADRE",
    "ninguna": "REL_NINGUNA",
    "ninguno": "REL_NINGUNA",
    "otra": "REL_OTRO",
    "otro": "REL_OTRO",
    "padrastro": "REL_PADRASTRO",
    "padrastro y madre": "REL_PADRASTRO_MADRE",
    "padre": "REL_PADRE",
    "padrtastro": "REL_PADRASTRO",
    "pareja": "REL_PAREJA",
    "primo": "REL_PRIMO",
    "se desconoce": "REL_DESCONOCIDO",
    "sobrino politico": "REL_SOBRINO_POLITICO",
    "tia/o": "REL_TIO",
}

_CARGO_OEP_RAW_TO_CODE: dict[str, str] = {
    "alcaldesa": "CARGO_ALCALDESA",
    "asambleista departamental npioc": "CARGO_ASAMB_DEP_NPIOC",
    "asambleista departamental por poblacion": "CARGO_ASAMB_DEP_POBLACION",
    "asambleista departamental por territorio": "CARGO_ASAMB_DEP_TERRITORIO",
    "concejal": "CARGO_CONCEJAL",
    "miembro sindical": "CARGO_MIEMBRO_SINDICAL",
    "asambleista gaioc": "CARGO_ASAMB_GAIOC",
    "vicepresidenta": "CARGO_VICEPRESIDENTA",
    "senadora": "CARGO_SENADORA",
    "gobernadora": "CARGO_GOBERNADORA",
    "diputada plurinominal": "CARGO_DIPUTADA_PLURINOMINAL",
    "ex candidata": "CARGO_EX_CANDIDATA",
    "otra": "CARGO_OTRA",
}

_CAUSA_ACOSO_RAW_TO_CODE: dict[str, str] = {
    "discriminacion": "CAUSA_AP_DISCRIMINACION",
    "fiscalizacion": "CAUSA_AP_FISCALIZACION",
    "presion para remunciar": "CAUSA_AP_PRESION_RENUNCIA",
    "presion para renunciar": "CAUSA_AP_PRESION_RENUNCIA",
    "limitacion de funciones": "CAUSA_AP_LIMITACION_FUNCIONES",
    "divulgacion de informacion falsa para desprestigiar a la autoridad": (
        "CAUSA_AP_DIVULGACION_FALSA"
    ),
    "retencion y decuento de salarios": "CAUSA_AP_RETENCION_SALARIOS",
    "retencion y descuento de salarios": "CAUSA_AP_RETENCION_SALARIOS",
    "gestion compartida": "CAUSA_AP_GESTION_COMPARTIDA",
    "conflicto de atribuciones": "CAUSA_AP_CONFLICTO_ATRIBUCIONES",
    "conflictos por afinidad politica": "CAUSA_AP_AFINIDAD_POLITICA",
    "otros": "CAUSA_AP_OTROS",
}

_CARGO_TCP_RAW_TO_CODE: dict[str, str] = {
    "magistradas /os": "TCP_MAGISTRADO",
    "letradas/os": "TCP_LETRADO",
    "asistentes normativos": "TCP_ASISTENTE_NORMATIVO",
    "asistente tutelar": "TCP_ASISTENTE_TUTELAR",
    "abogados jurisprudencia": "TCP_ABOGADO_JURISPRUDENCIA",
    "analistas": "TCP_ANALISTA",
    "especialistas": "TCP_ESPECIALISTA",
    "coordinadores": "TCP_COORDINADOR",
    "responsables": "TCP_RESPONSABLE",
    "tecnicos": "TCP_TECNICO",
    "tecnico ii": "TCP_TECNICO_II",
    "tecnico iii": "TCP_TECNICO_III",
    "auxiliar": "TCP_AUXILIAR",
    "consultores": "TCP_CONSULTOR",
}

_MATERIA_RAW_TO_CODE: dict[str, str] = {
    "penal": "MAT_PENAL",
    "civil": "MAT_CIVIL",
    "familiar": "MAT_FAMILIAR",
    "agroambiental": "MAT_AGROAMBIENTAL",
    "constitucional": "MAT_CONSTITUCIONAL",
    "laboral": "MAT_LABORAL",
    "sala penal": "MAT_PENAL",
    "sala civil": "MAT_CIVIL",
    "sala plena": "MAT_PLENA",
    "violencia en razon de genero": "MAT_VIOLENCIA_GENERO",
    "igualdad y no discriminacion": "MAT_IGUALDAD_NO_DISC",
    "derechos sexuales y derechos reproductivos": "MAT_DERECHOS_SEXUALES_REP",
    "normativa nacional": "MAT_NORMATIVA_NACIONAL",
    "acceso a la justicia": "MAT_ACCESO_JUSTICIA",
    "discriminacion interseccional": "MAT_DISC_INTERSECCIONAL",
    "obligaciones del estado": "MAT_OBLIGACIONES_ESTADO",
    "interes superior del nino": "MAT_INTERES_SUPERIOR_NNA",
    "debida diligencia": "MAT_DEBIDA_DILIGENCIA",
    "violencia sexual": "MAT_VIOLENCIA_SEXUAL",
    "violencia obstetrica": "MAT_VIOLENCIA_OBSTETRICA",
    "discriminacion por orientacion sexual": "MAT_DISC_ORIENTACION_SEXUAL",
    "identidades diversas": "MAT_IDENTIDADES_DIVERSAS",
    "acoso sexual": "MAT_ACOSO_SEXUAL",
    "declaracion de la victima": "MAT_DECLARACION_VICTIMA",
    "derecho a la salud": "MAT_DERECHO_SALUD",
    "acceso a un recurso efectivo": "MAT_RECURSO_EFECTIVO",
    "mujeres privadas de libertad": "MAT_MUJERES_PRIVADAS_LIBERTAD",
    "trata y trafico": "MAT_TRATA_TRAFICO",
    "violencia institucional": "MAT_VIOLENCIA_INSTITUCIONAL",
    "violencia politica": "MAT_VIOLENCIA_POLITICA",
    "feminicidio": "MAT_FEMINICIDIO",
    "acoso digital": "MAT_ACOSO_DIGITAL",
    "actos de corrupcion": "MAT_ACTOS_CORRUPCION",
    "derecho a la propiedad": "MAT_DERECHO_PROPIEDAD",
    "violencia economica": "MAT_VIOLENCIA_ECONOMICA",
}

_SISTEMA_DDHH_RAW_TO_CODE: dict[str, str] = {
    "sistema universal de derechos humanos": "SIS_UNIVERSAL",
    "sistema interamericano de derechos humanos": "SIS_INTERAMERICANO",
    "sistema europeo de derechos humanos": "SIS_EUROPEO",
    "comite para la eliminacion de la discriminacion contra la mujer (cedaw)": "COM_CEDAW",
    "comite de derechos humanos (ccpr)": "COM_CCPR",
    "comite de los derechos del nino (crc)": "COM_CRC",
    "comite de derechos economicos, sociales y culturales (cescr)": "COM_CESCR",
    "comite contra la tortura (cat)": "COM_CAT",
    "comite para la eliminacion de la discriminacion racial (cerd)": "COM_CERD",
    "comite contra la desaparicion forzada (ced)": "COM_CED",
    "organizacion de los estados americanos": "ORG_OEA",
}


def map_ley348_offense(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if key not in _LEY348_RAW_TO_CODE:
        raise ValueError(f"Unmapped Ley 348 offense: {raw!r} (normalized: {key!r})")
    return _LEY348_RAW_TO_CODE[key]


def map_ley263_offense(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if key not in _LEY263_RAW_TO_CODE:
        raise ValueError(f"Unmapped Ley 263 offense: {raw!r}")
    return _LEY263_RAW_TO_CODE[key]


def map_estado_causa(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if not key:
        return ""
    if key not in _ESTADO_CAUSA_RAW_TO_CODE:
        raise ValueError(f"Unmapped estado_causa: {raw!r}")
    return _ESTADO_CAUSA_RAW_TO_CODE[key]


def map_causa_muerte(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if not key:
        return ""
    if key not in _CAUSA_MUERTE_RAW_TO_CODE:
        raise ValueError(f"Unmapped causa_muerte: {raw!r}")
    return _CAUSA_MUERTE_RAW_TO_CODE[key]


def map_relacion_agresor(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if not key:
        return ""
    if key not in _RELACION_RAW_TO_CODE:
        raise ValueError(f"Unmapped relacion_agresor: {raw!r}")
    return _RELACION_RAW_TO_CODE[key]


def map_rango_etario_feminicidio(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False)).replace(" ", "")
    mapping = {
        "10-15": "EDAD_FEM_10_15",
        "16-20": "EDAD_FEM_16_20",
        "21-25": "EDAD_FEM_21_25",
        "26-30": "EDAD_FEM_26_30",
        "31-35": "EDAD_FEM_31_35",
        "36-40": "EDAD_FEM_36_40",
        "41-45": "EDAD_FEM_41_45",
        "40-45": "EDAD_ST_40_45",
        "46-50": "EDAD_FEM_46_50",
        "51-55": "EDAD_FEM_51_55",
        "56-60": "EDAD_FEM_56_60",
        "60enadelante": "EDAD_FEM_60_MAS",
        "otro": "EDAD_FEM_OTRO",
    }
    if key in mapping:
        return mapping[key]
    raise ValueError(f"Unmapped feminicidio age band: {raw!r}")


def map_edad_st_v1(raw: str) -> str:
    """Map st/v1 raw edad_victima (single int or '40 - 45' or '') to rangos_etarios code."""
    text = clean_text(raw, prevent_formula=False)
    if not text:
        return ""
    compact = text.replace(" ", "")
    if compact == "40-45":
        return "EDAD_ST_40_45"
    if compact.isdigit():
        age = int(compact)
        if age <= 15:
            return "EDAD_FEM_10_15"
        if age <= 20:
            return "EDAD_FEM_16_20"
        if age <= 25:
            return "EDAD_FEM_21_25"
        if age <= 30:
            return "EDAD_FEM_26_30"
        if age <= 35:
            return "EDAD_FEM_31_35"
        if age <= 40:
            return "EDAD_FEM_36_40"
        if age <= 45:
            return "EDAD_FEM_41_45"
        if age <= 50:
            return "EDAD_FEM_46_50"
        if age <= 55:
            return "EDAD_FEM_51_55"
        if age <= 60:
            return "EDAD_FEM_56_60"
        return "EDAD_FEM_60_MAS"
    return "EDAD_FEM_OTRO"


def map_rango_etario_huerfanos(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False)).replace("–", "-").replace(" ", "")
    mapping = {
        "0-1ano": "EDAD_HUE_00_01",
        "1-3anos": "EDAD_HUE_01_03",
        "3-6anos": "EDAD_HUE_03_06",
        "6-12anos": "EDAD_HUE_06_12",
        "12-15anos": "EDAD_HUE_12_15",
        "15-18anos": "EDAD_HUE_15_18",
        "sinregistrodeedad": "EDAD_HUE_SIN_REGISTRO",
    }
    if key not in mapping:
        raise ValueError(f"Unmapped huerfanos age band: {raw!r}")
    return mapping[key]


def map_rango_etario_infanticidio(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False)).replace(" ", "")
    mapping = {
        "0-2": "EDAD_INF_00_02",
        "3_4": "EDAD_INF_03_04",
        "5_6": "EDAD_INF_05_06",
        "7_8": "EDAD_INF_07_08",
        "9_10": "EDAD_INF_09_10",
        "11_12": "EDAD_INF_11_12",
        "otro": "EDAD_INF_OTRO",
    }
    if key not in mapping:
        raise ValueError(f"Unmapped infanticidio age band: {raw!r}")
    return mapping[key]


def map_cargo_oep(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if key not in _CARGO_OEP_RAW_TO_CODE:
        raise ValueError(f"Unmapped OEP cargo: {raw!r}")
    return _CARGO_OEP_RAW_TO_CODE[key]


def map_causa_acoso(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if key not in _CAUSA_ACOSO_RAW_TO_CODE:
        raise ValueError(f"Unmapped ACOBOL causa_acoso: {raw!r}")
    return _CAUSA_ACOSO_RAW_TO_CODE[key]


def map_cargo_tcp(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if key not in _CARGO_TCP_RAW_TO_CODE:
        raise ValueError(f"Unmapped TCP cargo: {raw!r}")
    return _CARGO_TCP_RAW_TO_CODE[key]


def map_materia(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if not key:
        return ""
    return _MATERIA_RAW_TO_CODE.get(key, "")


def map_sistema_ddhh(raw: str) -> str:
    key = strip_accents(clean_text(raw, prevent_formula=False))
    if not key:
        return ""
    return _SISTEMA_DDHH_RAW_TO_CODE.get(key, "")


def extract_classification_codes(
    tables: dict[str, list[dict[str, Any]]], name: str
) -> frozenset[str]:
    return frozenset(row["code"] for row in tables[name])
