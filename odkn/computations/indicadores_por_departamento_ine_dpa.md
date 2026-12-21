---
type: Attested Computation
title: Panel Territorial de Indicadores de Género por Departamento (INE-DPA 01-09)
description: Cómputo read-only en DuckDB que integra siete datasets estadísticos del Observatorio con la referencia territorial oficial datos-bo/ine-dpa (población Censo 2024) preservando explícitamente las filas nacionales y de cuarentena st/v1 como 1:0.
status: draft
runtime: duckdb
tags:
- computation
- duckdb
- ine-dpa
- territorio
- departamentos
- strict-join
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: ine_dpa_ref
  title: Referencia INE-DPA Bolivia (departamentos y población 2024)
  resource: https://datos.bo/bundles/ine-dpa/
- id: cw_dept
  title: 'Crosswalk: OBS Departamentos a INE-DPA'
  resource: /crosswalks/obs_departamentos_a_ine_dpa.md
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
  - path: /datasets/acoso_politico.md
    relation: prov:used
  - path: /datasets/trata_y_trafico.md
    relation: prov:used
  - path: /datasets/auditorias_juridicas.md
    relation: prov:used
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /rules/cobertura_territorial_nacional.md
  - predicate: skos:related
    path: /rules/regla_calidad_feminicidios_st.md
  - predicate: skos:related
    path: /metrics/tasa_denuncias_feminicidio.md
---

# Panel Territorial de Indicadores de Género por Departamento (INE-DPA 01-09)

Consolida los siete dominios departamentales del Observatorio utilizando el crosswalk estricto hacia la División Político-Administrativa INE-DPA[^cw_dept] y la población oficial 2024 de referencia[^ine_dpa_ref], evitando el doble conteo de filas nacionales en delitos Ley N° 348[^ds_ley348] y conservando los registros `1:0` sin descartes silenciosos.

## Computation

```sql
WITH cw_dept AS (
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
ORDER BY CASE WHEN r.codigo_ine IS NOT NULL THEN 0 ELSE 1 END, c.territorio_clave;
```

## Notas metodológicas

- Produce 11 filas: los 9 departamentos oficiales INE-DPA (`01`–`09`, población `11,312,620`) más dos cubetas explícitas `1:0` (`1:0_CUARENTENA_ST` con `13` casos `st/v1` 2024 y `1:0_NACIONAL` con `1` actuación de Oficina Nacional en auditorías).
- La lectura con `all_varchar=true` protege los ceros iniciales (`01`–`09`) en todo el cruce territorial.
- Ver [cobertura_territorial_nacional.md](/rules/cobertura_territorial_nacional.md).
