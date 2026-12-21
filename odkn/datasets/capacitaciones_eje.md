---
type: Dataset
title: Capacitaciones en Perspectiva de Género — Escuela de Jueces del Estado (2016-2021)
description: Personal judicial capacitado frente a personal en funciones (2016-2021) por cargo judicial, con reparación verificada de separadores españoles de millar.
status: draft
tags:
- dataset
- tier1
- capacitaciones
- escuela-de-jueces
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_eje_page
  title: Observatorio OJ — Tablero Capacitaciones de la EJE
  resource: https://obs.organojudicial.gob.bo/indicadores-capacitaciones-de-la-eje/
  author: org:organo-judicial-bo
- id: obs_eje_xlsx
  title: Planilla DATASET-EJE.xlsx
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2025/05/DATASET-EJE.xlsx
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2016-01-01'
      end: '2021-12-31'
      accrual_periodicity: P1Y
    spatial_bbox:
    - -69.64
    - -22.9
    - -57.45
    - -9.67
  metadata:
  - path: /datasets/datapackage.yaml
    standard: datapackage/2.0
    sha256: a1e8c3bd7ca598dddc71948662c14a76d91d2b0f12c509b1f66fd0566bf175c6
  contracts:
  - path: /datasets/capacitaciones_eje.schema.json
    standard: tableschema/2.0
    sha256: 9a984d3304e31d8a55661aa90e9d995c3e4fd8718f1f833d2016be5baf67c3e7
  distributions:
  - path: /datasets/data/capacitaciones_eje.csv
    media_type: text/csv
    format: csv
    byte_size: 5956
    sha256: 418e55fb3aeac93099034b6eb651bab6955ace6b001dd2e579825182f5f26fc4
  lineage:
  - ref: https://obs.organojudicial.gob.bo/indicadores-capacitaciones-de-la-eje/
    relation: prov:wasDerivedFrom
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /concepts/jurisprudencia_perspectiva_genero.md
  - predicate: skos:related
    path: /metrics/cobertura_capacitacion_eje.md
  - predicate: skos:related
    path: /datasets/publicaciones_dlp.md
  - predicate: skos:related
    path: /datasets/concurso_sentencias.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
---

# Capacitaciones en Perspectiva de Género — Escuela de Jueces del Estado (2016-2021)

- **Nivel:** Tier 1
- **Filas verificadas:** `60`
- **Distribución CSV:** `/datasets/data/capacitaciones_eje.csv` (`5956` bytes)

## Descripción y alcance

Registra 60 filas en formato largo (`dimension`, `cantidad`): 48 filas desagregadas (6 años × 4 categorías de cargo judicial × 2 dimensiones: `personal_capacitado` y `personal_en_funciones`, desde gráficos EJE y `2577_DATASET-EJE.xlsx`) más 12 filas de totales anuales (`total_anual_capacitado` y `total_anual_en_funciones`) derivadas de `wdtable_29`, preservando los 6 separadores españoles de millar reparados `'1.178' -> 1178`[^obs_eje_page][^obs_eje_xlsx].
