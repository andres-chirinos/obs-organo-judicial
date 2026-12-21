"""Emitter for the 4 verified DuckDB Attested Computation concepts (F14)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from obs_oj.odkn_builder.common import (
    BOLIVIA_WIKIDATA_URI,
    GENERATOR_ACTOR,
    OBS_BASE_URL,
    PUBLISHER_ACTOR,
    TLP_CLEAR,
    render_frontmatter_md,
    write_text_lf,
)

COMPUTATION_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "reconciliar_feminicidios_ley348",
        "title": (
            "Reconciliación Anual de Feminicidios (st/v1 vs Tablero), "
            "Ley N° 348, Infanticidios y Trata"
        ),
        "description": (
            "Cómputo auditable en DuckDB que reconcilia anualmente las series de feminicidios "
            "del tablero (2013-2026) frente a microdatos st/v1 (2013-2024, preservando las "
            "21 filas en cuarentena 1:0), la paridad nacional-departamental de delitos Ley N° 348 "
            "reparados, los infanticidios (2014-2026) y trata y tráfico (2026)."
        ),
        "tags": [
            "computation",
            "duckdb",
            "reconciliacion",
            "feminicidio",
            "ley-348",
            "infanticidio",
            "trata",
            TLP_CLEAR,
        ],
        "sources": [
            {
                "id": "obs_portal",
                "title": "Observatorio de Justicia y Género — Indicadores Estadísticos",
                "resource": f"{OBS_BASE_URL}/denuncias-de-feminicidio/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "ds_fem_series",
                "title": "Dataset: Series de Feminicidios 2013-2026",
                "resource": "/datasets/feminicidios_series.md",
            },
            {
                "id": "ds_fem_st",
                "title": "Dataset: Microdatos de Feminicidios st/v1 2013-2024",
                "resource": "/datasets/feminicidios_microdatos_st.md",
            },
            {
                "id": "ds_ley348",
                "title": "Dataset: Delitos Ley N° 348 (2013-2026)",
                "resource": "/datasets/delitos_ley348.md",
            },
        ],
        "lineage": [
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:used"},
            {"path": "/datasets/feminicidios_microdatos_st.md", "relation": "prov:used"},
            {"path": "/datasets/delitos_ley348.md", "relation": "prov:used"},
            {"path": "/datasets/infanticidios.md", "relation": "prov:used"},
            {"path": "/datasets/trata_y_trafico.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/rules/regla_calidad_feminicidios_st.md"},
            {
                "predicate": "skos:related",
                "path": "/rules/reparacion_decimales_y_tablas_horizontales.md",
            },
            {"predicate": "skos:related", "path": "/metrics/casos_ley348_reparados.md"},
            {"predicate": "skos:related", "path": "/concepts/feminicidio.md"},
            {"predicate": "skos:related", "path": "/concepts/violencia_de_genero.md"},
        ],
        "intro": (
            "Este cómputo ejecuta la reconciliación anual de las principales series del "
            "Observatorio de Justicia y Género[^obs_portal], contrastando las cifras "
            "nacionales y departamentales de feminicidios[^ds_fem_series] contra el "
            "conjunto histórico `st/v1`[^ds_fem_st] y verificando la paridad exacta "
            "`nacional == suma(9 departamentos)` en la serie reparada de delitos Ley N° 348"
            "[^ds_ley348]."
        ),
        "sql": """WITH fem_dash_nac AS (
    SELECT CAST(anio AS INTEGER) AS anio,
           SUM(CAST(cantidad AS BIGINT)) AS feminicidios_dashboard_nacional
    FROM read_csv('odkn/datasets/data/feminicidios_series.csv', header=true, all_varchar=true)
    WHERE dimension = 'total_nacional'
    GROUP BY 1
),
fem_dash_dept AS (
    SELECT CAST(anio AS INTEGER) AS anio,
           SUM(CAST(cantidad AS BIGINT)) AS feminicidios_dashboard_sum_dept
    FROM read_csv('odkn/datasets/data/feminicidios_series.csv', header=true, all_varchar=true)
    WHERE dimension = 'departamento'
    GROUP BY 1
),
cw_dept AS (
    SELECT source_code,
           NULLIF(TRIM(target_code), '') AS target_code,
           CAST(valid_from AS DATE) AS valid_from,
           CAST(NULLIF(TRIM(valid_to), '') AS DATE) AS valid_to,
           cardinality
    FROM read_csv(
        'odkn/crosswalks/data/obs_departamentos_a_ine_dpa.csv',
        header=true, all_varchar=true
    )
),
fem_st AS (
    SELECT CAST(s.anio AS INTEGER) AS anio,
           SUM(CAST(s.cantidad AS BIGINT)) AS feminicidios_st_v1_total,
           SUM(
               CASE WHEN s.es_registro_cuarentena = 'false'
                    THEN CAST(s.cantidad AS BIGINT) ELSE 0 END
           ) AS feminicidios_st_v1_validos,
           SUM(
               CASE WHEN s.es_registro_cuarentena = 'true'
                    THEN CAST(s.cantidad AS BIGINT) ELSE 0 END
           ) AS feminicidios_st_v1_cuarentena_total,
           SUM(
               CASE WHEN cw.cardinality = '1:0' OR cw.target_code IS NULL
                    THEN CAST(s.cantidad AS BIGINT) ELSE 0 END
           ) AS feminicidios_st_v1_depto_1_0
    FROM read_csv(
        'odkn/datasets/data/feminicidios_microdatos_st.csv',
        header=true, all_varchar=true
    ) s
    LEFT JOIN cw_dept cw
      ON cw.source_code = COALESCE(NULLIF(TRIM(s.departamento_raw), ''), 'OBS_RAW_EMPTY')
     AND MAKE_DATE(CAST(s.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(s.anio AS INTEGER), 12, 31) < cw.valid_to)
    GROUP BY 1
),
ley348 AS (
    SELECT CAST(anio AS INTEGER) AS anio,
           SUM(
               CASE WHEN nivel_territorial = 'departamento'
                    THEN CAST(cantidad AS BIGINT) ELSE 0 END
           ) AS delitos_ley348_total_reparado,
           SUM(
               CASE WHEN nivel_territorial = 'nacional'
                    THEN CAST(cantidad AS BIGINT) ELSE 0 END
           ) AS delitos_ley348_nacional_verif,
           SUM(CASE WHEN fue_reparado = 'true' THEN 1 ELSE 0 END) AS delitos_ley348_filas_reparadas
    FROM read_csv('odkn/datasets/data/delitos_ley348.csv', header=true, all_varchar=true)
    GROUP BY 1
),
infanticidios AS (
    SELECT CAST(anio AS INTEGER) AS anio,
           SUM(CAST(cantidad AS BIGINT)) AS infanticidios_nacional
    FROM read_csv('odkn/datasets/data/infanticidios.csv', header=true, all_varchar=true)
    WHERE dimension = 'total_nacional'
    GROUP BY 1
),
trata AS (
    SELECT CAST(anio AS INTEGER) AS anio,
           SUM(CAST(cantidad AS BIGINT)) AS trata_y_trafico_total
    FROM read_csv('odkn/datasets/data/trata_y_trafico.csv', header=true, all_varchar=true)
    GROUP BY 1
),
anios AS (
    SELECT anio FROM fem_dash_nac
    UNION SELECT anio FROM fem_dash_dept
    UNION SELECT anio FROM fem_st
    UNION SELECT anio FROM ley348
    UNION SELECT anio FROM infanticidios
    UNION SELECT anio FROM trata
)
SELECT a.anio,
       COALESCE(dn.feminicidios_dashboard_nacional, 0) AS fem_dash_nac,
       COALESCE(dd.feminicidios_dashboard_sum_dept, 0) AS fem_dash_dept,
       st.feminicidios_st_v1_total AS fem_st_total,
       st.feminicidios_st_v1_validos AS fem_st_validos,
       COALESCE(st.feminicidios_st_v1_cuarentena_total, 0) AS fem_st_cuarentena,
       COALESCE(st.feminicidios_st_v1_depto_1_0, 0) AS fem_st_depto_1_0,
       CASE WHEN st.feminicidios_st_v1_total IS NOT NULL
            THEN st.feminicidios_st_v1_total - COALESCE(dn.feminicidios_dashboard_nacional, 0)
            ELSE NULL END AS delta_st_vs_dash,
       COALESCE(l.delitos_ley348_total_reparado, 0) AS ley348_total,
       COALESCE(
           l.delitos_ley348_total_reparado - l.delitos_ley348_nacional_verif, 0
       ) AS delta_ley348_nac,
       COALESCE(l.delitos_ley348_filas_reparadas, 0) AS ley348_reparadas,
       COALESCE(i.infanticidios_nacional, 0) AS infanticidios_nac,
       COALESCE(t.trata_y_trafico_total, 0) AS trata_total
FROM anios a
LEFT JOIN fem_dash_nac dn ON dn.anio = a.anio
LEFT JOIN fem_dash_dept dd ON dd.anio = a.anio
LEFT JOIN fem_st st ON st.anio = a.anio
LEFT JOIN ley348 l ON l.anio = a.anio
LEFT JOIN infanticidios i ON i.anio = a.anio
LEFT JOIN trata t ON t.anio = a.anio
ORDER BY a.anio;""",
        "notes": (
            "- Produce exactamente 14 filas anuales (`2013`–`2026`) ejecutándose desde la raíz "
            "del repositorio.\n"
            "- Totales verificados: `fem_dash_nac = 1,423`, `fem_dash_dept = 1,429`, "
            "`fem_st_total = 1,183` (`1,162` válidos + `21` cuarentena, incluidos `13` casos "
            "2024 con departamento desplazado `1:0`), `ley348_total = 552,222` con "
            "`delta_ley348_nac = 0` en los 14 años, `infanticidios_nac = 574` y "
            "`trata_total = 1,279`.\n"
            "- Ver reglas "
            "[regla_calidad_feminicidios_st.md](/rules/regla_calidad_feminicidios_st.md) y "
            "[reparacion_decimales_y_tablas_horizontales.md]"
            "(/rules/reparacion_decimales_y_tablas_horizontales.md)."
        ),
    },
    {
        "slug": "indicadores_por_departamento_ine_dpa",
        "title": "Panel Territorial de Indicadores de Género por Departamento (INE-DPA 01-09)",
        "description": (
            "Cómputo read-only en DuckDB que integra siete datasets estadísticos del Observatorio "
            "con la referencia territorial oficial datos-bo/ine-dpa (población Censo 2024) "
            "preservando explícitamente las filas nacionales y de cuarentena st/v1 como 1:0."
        ),
        "tags": [
            "computation",
            "duckdb",
            "ine-dpa",
            "territorio",
            "departamentos",
            "strict-join",
            TLP_CLEAR,
        ],
        "sources": [
            {
                "id": "ine_dpa_ref",
                "title": "Referencia INE-DPA Bolivia (departamentos y población 2024)",
                "resource": "https://datos.bo/bundles/ine-dpa/",
            },
            {
                "id": "cw_dept",
                "title": "Crosswalk: OBS Departamentos a INE-DPA",
                "resource": "/crosswalks/obs_departamentos_a_ine_dpa.md",
            },
            {
                "id": "ds_ley348",
                "title": "Dataset: Delitos Ley N° 348 (2013-2026)",
                "resource": "/datasets/delitos_ley348.md",
            },
        ],
        "lineage": [
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:used"},
            {"path": "/datasets/feminicidios_microdatos_st.md", "relation": "prov:used"},
            {"path": "/datasets/delitos_ley348.md", "relation": "prov:used"},
            {"path": "/datasets/infanticidios.md", "relation": "prov:used"},
            {"path": "/datasets/acoso_politico.md", "relation": "prov:used"},
            {"path": "/datasets/trata_y_trafico.md", "relation": "prov:used"},
            {"path": "/datasets/auditorias_juridicas.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/rules/cobertura_territorial_nacional.md"},
            {"predicate": "skos:related", "path": "/rules/regla_calidad_feminicidios_st.md"},
            {"predicate": "skos:related", "path": "/metrics/tasa_denuncias_feminicidio.md"},
        ],
        "intro": (
            "Consolida los siete dominios departamentales del Observatorio utilizando el "
            "crosswalk estricto hacia la División Político-Administrativa INE-DPA[^cw_dept] y "
            "la población oficial 2024 de referencia[^ine_dpa_ref], evitando el doble conteo "
            "de filas nacionales en delitos Ley N° 348[^ds_ley348] y conservando los "
            "registros `1:0` sin descartes silenciosos."
        ),
        "sql": """WITH cw_dept AS (
    SELECT source_code,
           NULLIF(TRIM(target_code), '') AS target_code,
           CAST(valid_from AS DATE) AS valid_from,
           CAST(NULLIF(TRIM(valid_to), '') AS DATE) AS valid_to,
           cardinality,
           NULLIF(TRIM(rule_ref), '') AS rule_ref
    FROM read_csv(
        'odkn/crosswalks/data/obs_departamentos_a_ine_dpa.csv',
        header=true, all_varchar=true
    )
),
ref_dept AS (
    SELECT codigo_ine,
           departamento,
           sigla,
           CAST(superficie_km2 AS BIGINT) AS superficie_km2,
           CAST(poblacion_2024 AS BIGINT) AS poblacion_2024
    FROM read_csv('data/reference/ine_dpa/departamentos.csv', header=true, all_varchar=true)
),
fem_series AS (
    SELECT COALESCE(cw.target_code, '1:0_SIN_MAPEO') AS territorio_clave,
           SUM(CAST(f.cantidad AS BIGINT)) AS feminicidios_series_2013_2026
    FROM read_csv('odkn/datasets/data/feminicidios_series.csv', header=true, all_varchar=true) f
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(f.categoria_raw)
     AND MAKE_DATE(CAST(f.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(f.anio AS INTEGER), 12, 31) < cw.valid_to)
    WHERE f.dimension = 'departamento'
    GROUP BY 1
),
fem_st AS (
    SELECT CASE
             WHEN cw.target_code IS NOT NULL THEN cw.target_code
             WHEN cw.rule_ref = '/rules/cobertura_territorial_nacional.md' THEN '1:0_NACIONAL'
             ELSE '1:0_CUARENTENA_ST'
           END AS territorio_clave,
           SUM(CAST(s.cantidad AS BIGINT)) AS feminicidios_st_v1_2013_2024
    FROM read_csv(
        'odkn/datasets/data/feminicidios_microdatos_st.csv',
        header=true, all_varchar=true
    ) s
    LEFT JOIN cw_dept cw
      ON cw.source_code = COALESCE(NULLIF(TRIM(s.departamento_raw), ''), 'OBS_RAW_EMPTY')
     AND MAKE_DATE(CAST(s.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(s.anio AS INTEGER), 12, 31) < cw.valid_to)
    GROUP BY 1
),
ley348 AS (
    SELECT CASE
             WHEN cw.target_code IS NOT NULL THEN cw.target_code
             WHEN cw.rule_ref = '/rules/cobertura_territorial_nacional.md' THEN '1:0_NACIONAL'
             ELSE '1:0_SIN_MAPEO'
           END AS territorio_clave,
           SUM(CAST(d.cantidad AS BIGINT)) AS delitos_ley348_2013_2026
    FROM read_csv('odkn/datasets/data/delitos_ley348.csv', header=true, all_varchar=true) d
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(d.territorio_raw)
     AND MAKE_DATE(CAST(d.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(d.anio AS INTEGER), 12, 31) < cw.valid_to)
    WHERE d.nivel_territorial = 'departamento'
    GROUP BY 1
),
infanticidios AS (
    SELECT COALESCE(cw.target_code, '1:0_SIN_MAPEO') AS territorio_clave,
           SUM(CAST(i.cantidad AS BIGINT)) AS infanticidios_2014_2026
    FROM read_csv('odkn/datasets/data/infanticidios.csv', header=true, all_varchar=true) i
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(i.categoria_raw)
     AND MAKE_DATE(CAST(i.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(i.anio AS INTEGER), 12, 31) < cw.valid_to)
    WHERE i.dimension = 'departamento'
    GROUP BY 1
),
acoso AS (
    SELECT COALESCE(cw.target_code, '1:0_SIN_MAPEO') AS territorio_clave,
           SUM(
               CASE WHEN a.fuente_institucional = 'ACOBOL'
                    THEN CAST(a.cantidad AS BIGINT) ELSE 0 END
           ) AS acoso_acobol_2019_2024,
           SUM(
               CASE WHEN a.fuente_institucional = 'OEP'
                    THEN CAST(a.cantidad AS BIGINT) ELSE 0 END
           ) AS acoso_oep_2016_2024,
           SUM(
               CASE WHEN a.fuente_institucional = 'Ministerio Público'
                    THEN CAST(a.cantidad AS BIGINT) ELSE 0 END
           ) AS acoso_mp_2025_2026
    FROM read_csv('odkn/datasets/data/acoso_politico.csv', header=true, all_varchar=true) a
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(a.categoria_raw)
     AND MAKE_DATE(CAST(a.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(a.anio AS INTEGER), 12, 31) < cw.valid_to)
    WHERE a.dimension = 'departamento'
    GROUP BY 1
),
trata AS (
    SELECT COALESCE(cw.target_code, '1:0_SIN_MAPEO') AS territorio_clave,
           SUM(CAST(t.cantidad AS BIGINT)) AS trata_y_trafico_2026
    FROM read_csv('odkn/datasets/data/trata_y_trafico.csv', header=true, all_varchar=true) t
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(t.departamento_raw)
     AND MAKE_DATE(CAST(t.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(t.anio AS INTEGER), 12, 31) < cw.valid_to)
    GROUP BY 1
),
auditorias AS (
    SELECT CASE
             WHEN cw.target_code IS NOT NULL THEN cw.target_code
             WHEN cw.rule_ref = '/rules/cobertura_territorial_nacional.md' THEN '1:0_NACIONAL'
             ELSE '1:0_SIN_MAPEO'
           END AS territorio_clave,
           SUM(CAST(au.actuaciones_realizadas AS BIGINT)) AS auditorias_actuaciones_2021
    FROM read_csv('odkn/datasets/data/auditorias_juridicas.csv', header=true, all_varchar=true) au
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(au.territorio_raw)
     AND MAKE_DATE(CAST(au.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(au.anio AS INTEGER), 12, 31) < cw.valid_to)
    GROUP BY 1
),
claves AS (
    SELECT codigo_ine AS territorio_clave FROM ref_dept
    UNION SELECT territorio_clave FROM fem_series
    UNION SELECT territorio_clave FROM fem_st
    UNION SELECT territorio_clave FROM ley348
    UNION SELECT territorio_clave FROM infanticidios
    UNION SELECT territorio_clave FROM acoso
    UNION SELECT territorio_clave FROM trata
    UNION SELECT territorio_clave FROM auditorias
)
SELECT c.territorio_clave AS codigo_ine,
       CASE
         WHEN r.departamento IS NOT NULL THEN r.departamento
         WHEN c.territorio_clave = '1:0_NACIONAL' THEN 'Cobertura Nacional / Oficina Nacional (1:0)'
         WHEN c.territorio_clave = '1:0_CUARENTENA_ST'
              THEN 'Cuarentena st/v1 departamento desplazado 2024 (1:0)'
         WHEN c.territorio_clave = '1:0_SIN_MAPEO' THEN 'Sin mapeo INE-DPA (1:0)'
         ELSE 'Código INE-DPA sin etiqueta en referencia'
       END AS departamento,
       CASE
         WHEN r.sigla IS NOT NULL THEN r.sigla
         WHEN c.territorio_clave LIKE '1:0_%' THEN '1:0'
         ELSE 'N/D'
       END AS sigla,
       r.poblacion_2024,
       COALESCE(fs.feminicidios_series_2013_2026, 0) AS fem_series,
       COALESCE(st.feminicidios_st_v1_2013_2024, 0) AS fem_st_v1,
       COALESCE(l.delitos_ley348_2013_2026, 0) AS ley348,
       COALESCE(inf.infanticidios_2014_2026, 0) AS infanticidios,
       COALESCE(ac.acoso_acobol_2019_2024, 0) AS acoso_acobol,
       COALESCE(ac.acoso_oep_2016_2024, 0) AS acoso_oep,
       COALESCE(ac.acoso_mp_2025_2026, 0) AS acoso_mp,
       COALESCE(tr.trata_y_trafico_2026, 0) AS trata_2026,
       COALESCE(au.auditorias_actuaciones_2021, 0) AS auditorias_2021,
       CASE WHEN r.poblacion_2024 > 0
            THEN ROUND(COALESCE(l.delitos_ley348_2013_2026, 0) * 100000.0 / r.poblacion_2024, 2)
            ELSE NULL END AS tasa_ley348_acum_100k
FROM claves c
LEFT JOIN ref_dept r ON r.codigo_ine = c.territorio_clave
LEFT JOIN fem_series fs ON fs.territorio_clave = c.territorio_clave
LEFT JOIN fem_st st ON st.territorio_clave = c.territorio_clave
LEFT JOIN ley348 l ON l.territorio_clave = c.territorio_clave
LEFT JOIN infanticidios inf ON inf.territorio_clave = c.territorio_clave
LEFT JOIN acoso ac ON ac.territorio_clave = c.territorio_clave
LEFT JOIN trata tr ON tr.territorio_clave = c.territorio_clave
LEFT JOIN auditorias au ON au.territorio_clave = c.territorio_clave
ORDER BY CASE WHEN r.codigo_ine IS NOT NULL THEN 0 ELSE 1 END, c.territorio_clave;""",
        "notes": (
            "- Produce 11 filas: los 9 departamentos oficiales INE-DPA (`01`–`09`, población "
            "`11,312,620`) más dos cubetas explícitas `1:0` (`1:0_CUARENTENA_ST` con `13` casos "
            "`st/v1` 2024 y `1:0_NACIONAL` con `1` actuación de Oficina Nacional en auditorías).\n"
            "- La lectura con `all_varchar=true` protege los ceros iniciales (`01`–`09`) en todo "
            "el cruce territorial.\n"
            "- Ver [cobertura_territorial_nacional.md](/rules/cobertura_territorial_nacional.md)."
        ),
    },
    {
        "slug": "comparar_delitos_obs_vs_obscd",
        "title": "Alineación Estricta de Delitos y Relación con el Agresor (OBS vs OBSCD)",
        "description": (
            "Cómputo en DuckDB que alinea los delitos de violencia de género, feminicidio, "
            "infanticidio, trata y acoso político —así como la relación víctima-agresor— contra "
            "las clasificaciones de andres-chirinos/obscd preservando los casos 1:0 explícitos."
        ),
        "tags": [
            "computation",
            "duckdb",
            "obscd",
            "crosswalk",
            "delitos",
            "relacion-agresor",
            "strict-join",
            TLP_CLEAR,
        ],
        "sources": [
            {
                "id": "obscd_ref",
                "title": "Referencia OBSCD Bolivia (dim_delitos y dim_demografia)",
                "resource": "https://andres-chirinos.github.io/obscd/odkn/",
            },
            {
                "id": "cw_delitos",
                "title": "Crosswalk: Delitos OBS a OBSCD",
                "resource": "/crosswalks/obs_delitos_a_obscd.md",
            },
            {
                "id": "cw_rel",
                "title": "Crosswalk: Relación Agresor OBS a OBSCD",
                "resource": "/crosswalks/obs_relacion_agresor_a_obscd.md",
            },
        ],
        "lineage": [
            {"path": "/datasets/delitos_ley348.md", "relation": "prov:used"},
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:used"},
            {"path": "/datasets/infanticidios.md", "relation": "prov:used"},
            {"path": "/datasets/trata_y_trafico.md", "relation": "prov:used"},
            {"path": "/datasets/acoso_politico.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_delitos_a_obscd.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_relacion_agresor_a_obscd.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/rules/delitos_sin_equivalente_obscd.md"},
            {"predicate": "skos:related", "path": "/rules/relacion_agresor_coautoria_mixta.md"},
            {"predicate": "skos:related", "path": "/classifications/delitos_genero.md"},
            {"predicate": "skos:related", "path": "/classifications/relacion_agresor.md"},
            {"predicate": "skos:relatedMatch", "ref": "obscd:classifications/dim_delitos.md"},
            {"predicate": "skos:relatedMatch", "ref": "obscd:classifications/dim_demografia.md"},
        ],
        "intro": (
            "Integra los cinco dominios delictivos del Observatorio con el catálogo de delitos "
            "y demografía del Observatorio Boliviano de Seguridad Ciudadana y Lucha Contra las "
            "Drogas (OBSCD)[^obscd_ref], aplicando estrictamente los crosswalks deterministas "
            "de delitos[^cw_delitos] y relación con el agresor[^cw_rel] sin inventar pesos `1:N`."
        ),
        "sql": """WITH cw_delitos AS (
    SELECT source_code,
           NULLIF(TRIM(target_code), '') AS target_code,
           CAST(valid_from AS DATE) AS valid_from,
           CAST(NULLIF(TRIM(valid_to), '') AS DATE) AS valid_to,
           cardinality,
           NULLIF(TRIM(rule_ref), '') AS rule_ref
    FROM read_csv('odkn/crosswalks/data/obs_delitos_a_obscd.csv', header=true, all_varchar=true)
),
cw_rel AS (
    SELECT source_code,
           NULLIF(TRIM(target_code), '') AS target_code,
           CAST(valid_from AS DATE) AS valid_from,
           CAST(NULLIF(TRIM(valid_to), '') AS DATE) AS valid_to,
           cardinality,
           NULLIF(TRIM(rule_ref), '') AS rule_ref
    FROM read_csv(
        'odkn/crosswalks/data/obs_relacion_agresor_a_obscd.csv',
        header=true, all_varchar=true
    )
),
ref_delitos AS (
    SELECT delito_concepto_id,
           tipo_taxonomia,
           nombre_canonico,
           concepto_uri,
           CAST(observaciones AS BIGINT) AS obscd_observaciones
    FROM read_csv('data/reference/obscd/dim_delitos.csv', header=true, all_varchar=true)
),
ref_demo AS (
    SELECT demografia_concepto_id,
           dimension_id,
           nombre_canonico,
           concepto_uri,
           CAST(observaciones AS BIGINT) AS obscd_observaciones
    FROM read_csv('data/reference/obscd/dim_demografia.csv', header=true, all_varchar=true)
),
obs_delitos_union AS (
    SELECT 'delitos_ley348' AS dominio_obs,
           CAST(anio AS INTEGER) AS anio,
           delito_cod AS codigo_obs,
           CAST(cantidad AS BIGINT) AS casos
    FROM read_csv('odkn/datasets/data/delitos_ley348.csv', header=true, all_varchar=true)
    WHERE nivel_territorial = 'departamento'
    UNION ALL
    SELECT 'feminicidios_series' AS dominio_obs,
           CAST(anio AS INTEGER) AS anio,
           'FEMINICIDIO' AS codigo_obs,
           CAST(cantidad AS BIGINT) AS casos
    FROM read_csv('odkn/datasets/data/feminicidios_series.csv', header=true, all_varchar=true)
    WHERE dimension = 'total_nacional'
    UNION ALL
    SELECT 'infanticidios' AS dominio_obs,
           CAST(anio AS INTEGER) AS anio,
           'INFANTICIDIO' AS codigo_obs,
           CAST(cantidad AS BIGINT) AS casos
    FROM read_csv('odkn/datasets/data/infanticidios.csv', header=true, all_varchar=true)
    WHERE dimension = 'total_nacional'
    UNION ALL
    SELECT 'trata_y_trafico' AS dominio_obs,
           CAST(anio AS INTEGER) AS anio,
           delito_cod AS codigo_obs,
           CAST(cantidad AS BIGINT) AS casos
    FROM read_csv('odkn/datasets/data/trata_y_trafico.csv', header=true, all_varchar=true)
    UNION ALL
    SELECT 'acoso_politico_acobol' AS dominio_obs,
           CAST(anio AS INTEGER) AS anio,
           'LEY243_ACOSO_VIOLENCIA_POLITICA' AS codigo_obs,
           CAST(cantidad AS BIGINT) AS casos
    FROM read_csv('odkn/datasets/data/acoso_politico.csv', header=true, all_varchar=true)
    WHERE fuente_institucional = 'ACOBOL' AND dimension = 'total_anual'
    UNION ALL
    SELECT 'acoso_politico_oep' AS dominio_obs,
           CAST(anio AS INTEGER) AS anio,
           'LEY243_ACOSO_VIOLENCIA_POLITICA' AS codigo_obs,
           CAST(cantidad AS BIGINT) AS casos
    FROM read_csv('odkn/datasets/data/acoso_politico.csv', header=true, all_varchar=true)
    WHERE fuente_institucional = 'OEP' AND dimension = 'total_anual'
),
delitos_alineados AS (
    SELECT 'delito' AS eje_cruce,
           COALESCE(cw.target_code, '1:0_SIN_EQUIVALENTE_OBSCD') AS codigo_obscd,
           CASE
             WHEN rd.nombre_canonico IS NOT NULL THEN rd.nombre_canonico
             WHEN cw.target_code IS NULL THEN 'Sin equivalente directo en OBSCD (1:0)'
             ELSE 'Código OBSCD sin etiqueta en referencia'
           END AS nombre_obscd,
           COALESCE(cw.cardinality, 'SIN_CROSSWALK') AS cardinalidad,
           STRING_AGG(DISTINCT u.codigo_obs, '; ' ORDER BY u.codigo_obs) AS codigos_obs_fuente,
           STRING_AGG(DISTINCT u.dominio_obs, '; ' ORDER BY u.dominio_obs) AS dominios_obs,
           SUM(u.casos) AS casos_obs,
           MAX(rd.obscd_observaciones) AS obscd_observaciones_ref,
           MAX(rd.concepto_uri) AS concepto_uri_obscd,
           MAX(cw.rule_ref) AS rule_ref
    FROM obs_delitos_union u
    LEFT JOIN cw_delitos cw
      ON cw.source_code = u.codigo_obs
     AND MAKE_DATE(u.anio, 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(u.anio, 12, 31) < cw.valid_to)
    LEFT JOIN ref_delitos rd ON rd.delito_concepto_id = cw.target_code
    GROUP BY 1, 2, 3, 4
),
obs_rel_union AS (
    SELECT 'feminicidios_series' AS dominio_obs,
           CAST(anio AS INTEGER) AS anio,
           categoria_canonica AS codigo_obs,
           CAST(cantidad AS BIGINT) AS casos
    FROM read_csv('odkn/datasets/data/feminicidios_series.csv', header=true, all_varchar=true)
    WHERE dimension = 'relacion_agresor'
    UNION ALL
    SELECT 'infanticidios' AS dominio_obs,
           CAST(anio AS INTEGER) AS anio,
           categoria_canonica AS codigo_obs,
           CAST(cantidad AS BIGINT) AS casos
    FROM read_csv('odkn/datasets/data/infanticidios.csv', header=true, all_varchar=true)
    WHERE dimension = 'relacion_agresor'
),
relaciones_alineadas AS (
    SELECT 'relacion_agresor' AS eje_cruce,
           COALESCE(cw.target_code, '1:0_SIN_EQUIVALENTE_OBSCD') AS codigo_obscd,
           CASE
             WHEN rd.nombre_canonico IS NOT NULL THEN rd.nombre_canonico
             WHEN cw.target_code IS NULL THEN 'Sin equivalente directo en OBSCD (1:0)'
             ELSE 'Código OBSCD sin etiqueta en referencia'
           END AS nombre_obscd,
           COALESCE(cw.cardinality, 'SIN_CROSSWALK') AS cardinalidad,
           STRING_AGG(DISTINCT u.codigo_obs, '; ' ORDER BY u.codigo_obs) AS codigos_obs_fuente,
           STRING_AGG(DISTINCT u.dominio_obs, '; ' ORDER BY u.dominio_obs) AS dominios_obs,
           SUM(u.casos) AS casos_obs,
           MAX(rd.obscd_observaciones) AS obscd_observaciones_ref,
           MAX(rd.concepto_uri) AS concepto_uri_obscd,
           MAX(cw.rule_ref) AS rule_ref
    FROM obs_rel_union u
    LEFT JOIN cw_rel cw
      ON cw.source_code = u.codigo_obs
     AND MAKE_DATE(u.anio, 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(u.anio, 12, 31) < cw.valid_to)
    LEFT JOIN ref_demo rd ON rd.demografia_concepto_id = cw.target_code
    GROUP BY 1, 2, 3, 4
)
SELECT * FROM delitos_alineados
UNION ALL
SELECT * FROM relaciones_alineadas
ORDER BY eje_cruce,
         CASE WHEN cardinalidad = '1:0' THEN 1 ELSE 0 END,
         casos_obs DESC,
         codigo_obscd;""",
        "notes": (
            "- Produce 32 filas deterministas: 22 filas en `eje_cruce = 'delito'` (suma exacta "
            "`556,682`, incluyendo `3,759` casos en `1:0_SIN_EQUIVALENTE_OBSCD`) y 10 filas en "
            "`eje_cruce = 'relacion_agresor'` (suma exacta `463`, incluyendo `5` casos de "
            "coautoría mixta en `1:0`).\n"
            "- Ver reglas "
            "[delitos_sin_equivalente_obscd.md](/rules/delitos_sin_equivalente_obscd.md) y "
            "[relacion_agresor_coautoria_mixta.md](/rules/relacion_agresor_coautoria_mixta.md)."
        ),
    },
    {
        "slug": "densidad_servicios_atencion_vs_denuncias",
        "title": (
            "Densidad de Servicios de Atención a Víctimas (Tier 2) vs "
            "Denuncias de Violencia de Género (Tier 1)"
        ),
        "description": (
            "Cómputo read-only en DuckDB que cruza el directorio geolocalizado de 132 puntos "
            "de atención (FELCV, SEPDAVI, SEPDEP y Ministerio Público) contra denuncias Ley 348, "
            "feminicidios, infanticidios y acoso político por departamento INE-DPA y población."
        ),
        "tags": [
            "computation",
            "duckdb",
            "acceso-justicia",
            "directorio-atencion",
            "densidad",
            "ine-dpa",
            TLP_CLEAR,
        ],
        "sources": [
            {
                "id": "ds_dir",
                "title": "Dataset: Directorio de Atención a Víctimas (Tier 2)",
                "resource": "/datasets/directorio_atencion.md",
            },
            {
                "id": "ds_ley348",
                "title": "Dataset: Delitos Ley N° 348 (Tier 1)",
                "resource": "/datasets/delitos_ley348.md",
            },
            {
                "id": "ine_dpa_ref",
                "title": "Referencia INE-DPA Bolivia (departamentos y población 2024)",
                "resource": "https://datos.bo/bundles/ine-dpa/",
            },
        ],
        "lineage": [
            {"path": "/datasets/directorio_atencion.md", "relation": "prov:used"},
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:used"},
            {"path": "/datasets/delitos_ley348.md", "relation": "prov:used"},
            {"path": "/datasets/infanticidios.md", "relation": "prov:used"},
            {"path": "/datasets/acoso_politico.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/metrics/densidad_servicios_atencion.md"},
            {"predicate": "skos:related", "path": "/metrics/tasa_denuncias_feminicidio.md"},
            {"predicate": "skos:related", "path": "/rules/cobertura_territorial_nacional.md"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
        ],
        "intro": (
            "Cruza la oferta institucional de atención a víctimas (Tier 2)[^ds_dir] con la "
            "demanda acumulada de denuncias de violencia de género (Tier 1)[^ds_ley348] y la "
            "población departamental del Censo 2024[^ine_dpa_ref], reteniendo explícitamente "
            "la línea gratuita de cobertura nacional (`oficina_id=109`) bajo `1:0_NACIONAL`."
        ),
        "sql": """WITH cw_dept AS (
    SELECT source_code,
           NULLIF(TRIM(target_code), '') AS target_code,
           CAST(valid_from AS DATE) AS valid_from,
           CAST(NULLIF(TRIM(valid_to), '') AS DATE) AS valid_to,
           cardinality,
           NULLIF(TRIM(rule_ref), '') AS rule_ref
    FROM read_csv(
        'odkn/crosswalks/data/obs_departamentos_a_ine_dpa.csv',
        header=true, all_varchar=true
    )
),
cw_dept_actual AS (
    SELECT source_code,
           target_code,
           cardinality,
           rule_ref
    FROM cw_dept
    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY source_code
        ORDER BY (valid_to IS NULL) DESC, valid_from DESC
    ) = 1
),
ref_dept AS (
    SELECT codigo_ine,
           departamento,
           sigla,
           CAST(superficie_km2 AS BIGINT) AS superficie_km2,
           CAST(poblacion_2024 AS BIGINT) AS poblacion_2024
    FROM read_csv('data/reference/ine_dpa/departamentos.csv', header=true, all_varchar=true)
),
servicios AS (
    SELECT CASE
             WHEN cw.target_code IS NOT NULL THEN cw.target_code
             WHEN cw.rule_ref = '/rules/cobertura_territorial_nacional.md' THEN '1:0_NACIONAL'
             ELSE '1:0_SIN_MAPEO'
           END AS territorio_clave,
           COUNT(*) AS total_puntos_atencion,
           SUM(CASE WHEN d.tipo_registro = 'oficina' THEN 1 ELSE 0 END) AS oficinas_fisicas,
           SUM(CASE WHEN d.tipo_registro = 'linea_gratuita' THEN 1 ELSE 0 END) AS lineas_gratuitas,
           SUM(CASE WHEN d.institucion_code = 'INST_FELCV' THEN 1 ELSE 0 END) AS puntos_felcv,
           SUM(CASE WHEN d.institucion_code = 'INST_SEPDAVI' THEN 1 ELSE 0 END) AS puntos_sepdavi,
           SUM(CASE WHEN d.institucion_code = 'INST_SEPDEP' THEN 1 ELSE 0 END) AS puntos_sepdep,
           SUM(CASE WHEN d.institucion_code = 'INST_MP' THEN 1 ELSE 0 END) AS puntos_fiscalia
    FROM read_csv('odkn/datasets/data/directorio_atencion.csv', header=true, all_varchar=true) d
    LEFT JOIN cw_dept_actual cw ON cw.source_code = TRIM(d.departamento)
    GROUP BY 1
),
fem AS (
    SELECT COALESCE(cw.target_code, '1:0_SIN_MAPEO') AS territorio_clave,
           SUM(CAST(f.cantidad AS BIGINT)) AS feminicidios_2013_2026
    FROM read_csv('odkn/datasets/data/feminicidios_series.csv', header=true, all_varchar=true) f
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(f.categoria_raw)
     AND MAKE_DATE(CAST(f.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(f.anio AS INTEGER), 12, 31) < cw.valid_to)
    WHERE f.dimension = 'departamento'
    GROUP BY 1
),
ley348 AS (
    SELECT COALESCE(cw.target_code, '1:0_SIN_MAPEO') AS territorio_clave,
           SUM(CAST(l.cantidad AS BIGINT)) AS delitos_ley348_2013_2026
    FROM read_csv('odkn/datasets/data/delitos_ley348.csv', header=true, all_varchar=true) l
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(l.territorio_raw)
     AND MAKE_DATE(CAST(l.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(l.anio AS INTEGER), 12, 31) < cw.valid_to)
    WHERE l.nivel_territorial = 'departamento'
    GROUP BY 1
),
inf AS (
    SELECT COALESCE(cw.target_code, '1:0_SIN_MAPEO') AS territorio_clave,
           SUM(CAST(i.cantidad AS BIGINT)) AS infanticidios_2014_2026
    FROM read_csv('odkn/datasets/data/infanticidios.csv', header=true, all_varchar=true) i
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(i.categoria_raw)
     AND MAKE_DATE(CAST(i.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(i.anio AS INTEGER), 12, 31) < cw.valid_to)
    WHERE i.dimension = 'departamento'
    GROUP BY 1
),
acoso AS (
    SELECT COALESCE(cw.target_code, '1:0_SIN_MAPEO') AS territorio_clave,
           SUM(
               CASE WHEN a.fuente_institucional = 'ACOBOL'
                    THEN CAST(a.cantidad AS BIGINT) ELSE 0 END
           ) AS acoso_acobol_2019_2024,
           SUM(
               CASE WHEN a.fuente_institucional = 'OEP'
                    THEN CAST(a.cantidad AS BIGINT) ELSE 0 END
           ) AS acoso_oep_2016_2024,
           SUM(
               CASE WHEN a.fuente_institucional = 'Ministerio Público'
                    THEN CAST(a.cantidad AS BIGINT) ELSE 0 END
           ) AS acoso_mp_2025_2026
    FROM read_csv('odkn/datasets/data/acoso_politico.csv', header=true, all_varchar=true) a
    LEFT JOIN cw_dept cw
      ON cw.source_code = TRIM(a.categoria_raw)
     AND MAKE_DATE(CAST(a.anio AS INTEGER), 12, 31) >= cw.valid_from
     AND (cw.valid_to IS NULL OR MAKE_DATE(CAST(a.anio AS INTEGER), 12, 31) < cw.valid_to)
    WHERE a.dimension = 'departamento'
    GROUP BY 1
),
claves AS (
    SELECT codigo_ine AS territorio_clave FROM ref_dept
    UNION SELECT territorio_clave FROM servicios
    UNION SELECT territorio_clave FROM fem
    UNION SELECT territorio_clave FROM ley348
    UNION SELECT territorio_clave FROM inf
    UNION SELECT territorio_clave FROM acoso
)
SELECT c.territorio_clave AS codigo_ine,
       CASE
           WHEN r.departamento IS NOT NULL THEN r.departamento
           WHEN c.territorio_clave = '1:0_NACIONAL'
                THEN 'Cobertura Nacional — Línea gratuita (1:0, oficina_id=109)'
           WHEN c.territorio_clave = '1:0_SIN_MAPEO' THEN 'Sin mapeo INE-DPA (1:0)'
           ELSE 'Código INE-DPA sin etiqueta en referencia'
       END AS departamento,
       r.poblacion_2024,
       COALESCE(s.total_puntos_atencion, 0) AS total_puntos,
       COALESCE(s.oficinas_fisicas, 0) AS oficinas_fisicas,
       COALESCE(s.lineas_gratuitas, 0) AS lineas_gratuitas,
       COALESCE(s.puntos_felcv, 0) AS felcv,
       COALESCE(s.puntos_sepdavi, 0) AS sepdavi,
       COALESCE(s.puntos_sepdep, 0) AS sepdep,
       COALESCE(s.puntos_fiscalia, 0) AS fiscalia,
       COALESCE(f.feminicidios_2013_2026, 0) AS feminicidios,
       COALESCE(l.delitos_ley348_2013_2026, 0) AS delitos_ley348,
       COALESCE(i.infanticidios_2014_2026, 0) AS infanticidios,
       COALESCE(a.acoso_acobol_2019_2024, 0) AS acoso_acobol,
       COALESCE(a.acoso_oep_2016_2024, 0) AS acoso_oep,
       COALESCE(a.acoso_mp_2025_2026, 0) AS acoso_mp,
       CASE WHEN r.poblacion_2024 > 0
            THEN ROUND(COALESCE(s.oficinas_fisicas, 0) * 100000.0 / r.poblacion_2024, 2)
            ELSE NULL END AS oficinas_por_100k_hab,
       CASE WHEN COALESCE(s.oficinas_fisicas, 0) > 0 AND r.poblacion_2024 > 0
            THEN ROUND(r.poblacion_2024 * 1.0 / s.oficinas_fisicas, 1)
            ELSE NULL END AS habitantes_por_oficina,
       CASE WHEN COALESCE(s.oficinas_fisicas, 0) > 0
            THEN ROUND(COALESCE(l.delitos_ley348_2013_2026, 0) * 1.0 / s.oficinas_fisicas, 1)
            ELSE NULL END AS denuncias_ley348_por_oficina,
       CASE WHEN r.poblacion_2024 > 0
            THEN ROUND(COALESCE(f.feminicidios_2013_2026, 0) * 100000.0 / r.poblacion_2024, 2)
            ELSE NULL END AS feminicidios_por_100k_hab
FROM claves c
LEFT JOIN ref_dept r ON r.codigo_ine = c.territorio_clave
LEFT JOIN servicios s ON s.territorio_clave = c.territorio_clave
LEFT JOIN fem f ON f.territorio_clave = c.territorio_clave
LEFT JOIN ley348 l ON l.territorio_clave = c.territorio_clave
LEFT JOIN inf i ON i.territorio_clave = c.territorio_clave
LEFT JOIN acoso a ON a.territorio_clave = c.territorio_clave
ORDER BY CASE WHEN r.codigo_ine IS NOT NULL THEN 0 ELSE 1 END, c.territorio_clave;""",
        "notes": (
            "- Produce 10 filas: los 9 departamentos oficiales (`01`–`09`) más la fila explícita "
            "`1:0_NACIONAL` (`oficina_id=109`), sumando exactamente `132` puntos de atención "
            "(`120` oficinas físicas y `12` líneas gratuitas: `76` FELCV, `8` SEPDAVI, `18` "
            "SEPDEP y `30` Ministerio Público).\n"
            "- Las denuncias departamentales de acoso y violencia política se presentan en "
            "columnas separadas por fuente institucional —`acoso_acobol` (2019–2024, total "
            "`721`), `acoso_oep` (2016–2024, total `346`) y `acoso_mp` (2025–2026, total "
            "`253`)— para evitar mezclar universos institucionales con períodos solapados, en "
            "consistencia con `acoso_politico.md` e `indicadores_por_departamento_ine_dpa.md`.\n"
            "- Muestra la mayor carga acumulada en Santa Cruz (`6,891.7` denuncias Ley 348 por "
            "oficina física) y La Paz (`5,209.7`), así como la ausencia de oficinas SEPDAVI "
            "reportadas en Beni y Pando.\n"
            "- Ver [densidad_servicios_atencion.md](/metrics/densidad_servicios_atencion.md)."
        ),
    },
)


def build_computations(odkn_dir: Path, extracted_at: str) -> list[str]:
    """Emit all 4 DuckDB Attested Computation concept files and computations/index.md."""
    comp_dir = odkn_dir / "computations"
    comp_dir.mkdir(parents=True, exist_ok=True)
    emitted: list[str] = []
    index_lines = [
        "# Cómputos Auditables (`Attested Computation`)",
        "",
        "Consultas analíticas de solo lectura en DuckDB (`WITH ... SELECT`) verificadas "
        "sobre los CSV empaquetados en `odkn/` y las referencias `data/reference/`.",
        "",
    ]

    for spec in COMPUTATION_SPECS:
        slug = spec["slug"]
        frontmatter: dict[str, Any] = {
            "type": "Attested Computation",
            "title": spec["title"],
            "description": spec["description"],
            "status": "draft",
            "runtime": "duckdb",
            "tags": spec["tags"],
            "generated": {
                "by": GENERATOR_ACTOR,
                "at": extracted_at,
            },
            "sources": spec["sources"],
            "x-odkn": {
                "lineage": spec["lineage"],
                "relations": spec["relations"],
            },
        }
        body = (
            f"# {spec['title']}\n\n"
            f"{spec['intro']}\n\n"
            "## Computation\n\n"
            f"```sql\n{spec['sql']}\n```\n\n"
            "## Notas metodológicas\n\n"
            f"{spec['notes']}\n"
        )
        write_text_lf(comp_dir / f"{slug}.md", render_frontmatter_md(frontmatter, body))
        emitted.append(f"computations/{slug}")
        index_lines.append(f"- [{spec['title']}](./{slug}.md)")

    write_text_lf(comp_dir / "index.md", "\n".join(index_lines) + "\n")
    return emitted
