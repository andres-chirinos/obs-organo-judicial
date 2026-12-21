---
type: Attested Computation
title: Reconciliación Anual de Feminicidios (st/v1 vs Tablero), Ley N° 348, Infanticidios y Trata
description: Cómputo auditable en DuckDB que reconcilia anualmente las series de feminicidios del tablero (2013-2026) frente a microdatos st/v1 (2013-2024, preservando las 21 filas en cuarentena 1:0), la paridad nacional-departamental de delitos Ley N° 348 reparados, los infanticidios (2014-2026) y trata y tráfico (2026).
status: draft
runtime: duckdb
tags:
- computation
- duckdb
- reconciliacion
- feminicidio
- ley-348
- infanticidio
- trata
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_portal
  title: Observatorio de Justicia y Género — Indicadores Estadísticos
  resource: https://obs.organojudicial.gob.bo/denuncias-de-feminicidio/
  author: org:organo-judicial-bo
- id: ds_fem_series
  title: 'Dataset: Series de Feminicidios 2013-2026'
  resource: /datasets/feminicidios_series.md
- id: ds_fem_st
  title: 'Dataset: Microdatos de Feminicidios st/v1 2013-2024'
  resource: /datasets/feminicidios_microdatos_st.md
- id: ds_ley348
  title: 'Dataset: Delitos Ley N° 348 (2013-2026)'
  resource: /datasets/delitos_ley348.md
x-odkn:
  lineage:
  - path: /datasets/feminicidios_series.md
    relation: prov:used
  - path: /datasets/feminicidios_microdatos_st.md
    relation: prov:used
  - path: /datasets/delitos_ley348.md
    relation: prov:used
  - path: /datasets/infanticidios.md
    relation: prov:used
  - path: /datasets/trata_y_trafico.md
    relation: prov:used
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /rules/regla_calidad_feminicidios_st.md
  - predicate: skos:related
    path: /rules/reparacion_decimales_y_tablas_horizontales.md
  - predicate: skos:related
    path: /metrics/casos_ley348_reparados.md
  - predicate: skos:related
    path: /concepts/feminicidio.md
  - predicate: skos:related
    path: /concepts/violencia_de_genero.md
---

# Reconciliación Anual de Feminicidios (st/v1 vs Tablero), Ley N° 348, Infanticidios y Trata

Este cómputo ejecuta la reconciliación anual de las principales series del Observatorio de Justicia y Género[^obs_portal], contrastando las cifras nacionales y departamentales de feminicidios[^ds_fem_series] contra el conjunto histórico `st/v1`[^ds_fem_st] y verificando la paridad exacta `nacional == suma(9 departamentos)` en la serie reparada de delitos Ley N° 348[^ds_ley348].

## Computation

```sql
WITH fem_dash_nac AS (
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
ORDER BY a.anio;
```

## Notas metodológicas

- Produce exactamente 14 filas anuales (`2013`–`2026`) ejecutándose desde la raíz del repositorio.
- Totales verificados: `fem_dash_nac = 1,423`, `fem_dash_dept = 1,429`, `fem_st_total = 1,183` (`1,162` válidos + `21` cuarentena, incluidos `13` casos 2024 con departamento desplazado `1:0`), `ley348_total = 552,222` con `delta_ley348_nac = 0` en los 14 años, `infanticidios_nac = 574` y `trata_total = 1,279`.
- Ver reglas [regla_calidad_feminicidios_st.md](/rules/regla_calidad_feminicidios_st.md) y [reparacion_decimales_y_tablas_horizontales.md](/rules/reparacion_decimales_y_tablas_horizontales.md).
