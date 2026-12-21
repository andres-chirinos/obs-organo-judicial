---
type: Attested Computation
title: Alineación Estricta de Delitos y Relación con el Agresor (OBS vs OBSCD)
description: Cómputo en DuckDB que alinea los delitos de violencia de género, feminicidio, infanticidio, trata y acoso político —así como la relación víctima-agresor— contra las clasificaciones de andres-chirinos/obscd preservando los casos 1:0 explícitos.
status: draft
runtime: duckdb
tags:
- computation
- duckdb
- obscd
- crosswalk
- delitos
- relacion-agresor
- strict-join
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obscd_ref
  title: Referencia OBSCD Bolivia (dim_delitos y dim_demografia)
  resource: https://andres-chirinos.github.io/obscd/odkn/
- id: cw_delitos
  title: 'Crosswalk: Delitos OBS a OBSCD'
  resource: /crosswalks/obs_delitos_a_obscd.md
- id: cw_rel
  title: 'Crosswalk: Relación Agresor OBS a OBSCD'
  resource: /crosswalks/obs_relacion_agresor_a_obscd.md
x-odkn:
  lineage:
  - path: /datasets/delitos_ley348.md
    relation: prov:used
  - path: /datasets/feminicidios_series.md
    relation: prov:used
  - path: /datasets/infanticidios.md
    relation: prov:used
  - path: /datasets/trata_y_trafico.md
    relation: prov:used
  - path: /datasets/acoso_politico.md
    relation: prov:used
  - path: /crosswalks/obs_delitos_a_obscd.md
    relation: prov:used
  - path: /crosswalks/obs_relacion_agresor_a_obscd.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /rules/delitos_sin_equivalente_obscd.md
  - predicate: skos:related
    path: /rules/relacion_agresor_coautoria_mixta.md
  - predicate: skos:related
    path: /classifications/delitos_genero.md
  - predicate: skos:related
    path: /classifications/relacion_agresor.md
  - predicate: skos:relatedMatch
    ref: obscd:classifications/dim_delitos.md
  - predicate: skos:relatedMatch
    ref: obscd:classifications/dim_demografia.md
---

# Alineación Estricta de Delitos y Relación con el Agresor (OBS vs OBSCD)

Integra los cinco dominios delictivos del Observatorio con el catálogo de delitos y demografía del Observatorio Boliviano de Seguridad Ciudadana y Lucha Contra las Drogas (OBSCD)[^obscd_ref], aplicando estrictamente los crosswalks deterministas de delitos[^cw_delitos] y relación con el agresor[^cw_rel] sin inventar pesos `1:N`.

## Computation

```sql
WITH cw_delitos AS (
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
         codigo_obscd;
```

## Notas metodológicas

- Produce 32 filas deterministas: 22 filas en `eje_cruce = 'delito'` (suma exacta `556,682`, incluyendo `3,759` casos en `1:0_SIN_EQUIVALENTE_OBSCD`) y 10 filas en `eje_cruce = 'relacion_agresor'` (suma exacta `463`, incluyendo `5` casos de coautoría mixta en `1:0`).
- Ver reglas [delitos_sin_equivalente_obscd.md](/rules/delitos_sin_equivalente_obscd.md) y [relacion_agresor_coautoria_mixta.md](/rules/relacion_agresor_coautoria_mixta.md).
