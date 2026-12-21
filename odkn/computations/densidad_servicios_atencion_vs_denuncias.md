---
type: Attested Computation
title: Densidad de Servicios de Atención a Víctimas (Tier 2) vs Denuncias de Violencia de Género (Tier 1)
description: Cómputo read-only en DuckDB que cruza el directorio geolocalizado de 132 puntos de atención (FELCV, SEPDAVI, SEPDEP y Ministerio Público) contra denuncias Ley 348, feminicidios, infanticidios y acoso político por departamento INE-DPA y población.
status: draft
runtime: duckdb
tags:
- computation
- duckdb
- acceso-justicia
- directorio-atencion
- densidad
- ine-dpa
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: ds_dir
  title: 'Dataset: Directorio de Atención a Víctimas (Tier 2)'
  resource: /datasets/directorio_atencion.md
- id: ds_ley348
  title: 'Dataset: Delitos Ley N° 348 (Tier 1)'
  resource: /datasets/delitos_ley348.md
- id: ine_dpa_ref
  title: Referencia INE-DPA Bolivia (departamentos y población 2024)
  resource: https://datos.bo/bundles/ine-dpa/
x-odkn:
  lineage:
  - path: /datasets/directorio_atencion.md
    relation: prov:used
  - path: /datasets/feminicidios_series.md
    relation: prov:used
  - path: /datasets/delitos_ley348.md
    relation: prov:used
  - path: /datasets/infanticidios.md
    relation: prov:used
  - path: /datasets/acoso_politico.md
    relation: prov:used
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /metrics/densidad_servicios_atencion.md
  - predicate: skos:related
    path: /metrics/tasa_denuncias_feminicidio.md
  - predicate: skos:related
    path: /rules/cobertura_territorial_nacional.md
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
---

# Densidad de Servicios de Atención a Víctimas (Tier 2) vs Denuncias de Violencia de Género (Tier 1)

Cruza la oferta institucional de atención a víctimas (Tier 2)[^ds_dir] con la demanda acumulada de denuncias de violencia de género (Tier 1)[^ds_ley348] y la población departamental del Censo 2024[^ine_dpa_ref], reteniendo explícitamente la línea gratuita de cobertura nacional (`oficina_id=109`) bajo `1:0_NACIONAL`.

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
ORDER BY CASE WHEN r.codigo_ine IS NOT NULL THEN 0 ELSE 1 END, c.territorio_clave;
```

## Notas metodológicas

- Produce 10 filas: los 9 departamentos oficiales (`01`–`09`) más la fila explícita `1:0_NACIONAL` (`oficina_id=109`), sumando exactamente `132` puntos de atención (`120` oficinas físicas y `12` líneas gratuitas: `76` FELCV, `8` SEPDAVI, `18` SEPDEP y `30` Ministerio Público).
- Las denuncias departamentales de acoso y violencia política se presentan en columnas separadas por fuente institucional —`acoso_acobol` (2019–2024, total `721`), `acoso_oep` (2016–2024, total `346`) y `acoso_mp` (2025–2026, total `253`)— para evitar mezclar universos institucionales con períodos solapados, en consistencia con `acoso_politico.md` e `indicadores_por_departamento_ine_dpa.md`.
- Muestra la mayor carga acumulada en Santa Cruz (`6,891.7` denuncias Ley 348 por oficina física) y La Paz (`5,209.7`), así como la ausencia de oficinas SEPDAVI reportadas en Beni y Pando.
- Ver [densidad_servicios_atencion.md](/metrics/densidad_servicios_atencion.md).
