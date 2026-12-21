---
type: Dataset
title: Denuncias de Delitos Contemplados en la Ley N° 348 (2013-2026)
description: Serie reconciliada y reparada de denuncias de delitos Ley N° 348 por año, nivel territorial (nacional y 9 departamentos INE-DPA) y delito bajo el esquema 2013-2025 (19 tipos) y el esquema ampliado 2026 (24 tipos).
status: draft
tags:
- dataset
- tier1
- ley-348
- violencia-de-genero
- bolivia
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_ley348_page
  title: Observatorio OJ — Tablero Delitos Ley N° 348
  resource: https://obs.organojudicial.gob.bo/https-obs-organojudicial-gob-bo-indicadores-acoso-politico/
  author: org:organo-judicial-bo
- id: obs_ley348_xlsx
  title: Planilla Delitos-348-por-departamento-2026-2.xlsx
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2026/10/Delitos-348-por-departamento-2026-2.xlsx
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2013-01-01'
      end: '2026-11-30'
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
  - path: /datasets/delitos_ley348.schema.json
    standard: tableschema/2.0
    sha256: 398d66064bf7d59b7f5c324344d309a7deb62d936a26ab2150ae4026d8f7f872
  - path: /datasets/delitos_ley348.odcs.yaml
    standard: odcs/3.0.2
    sha256: 6c67ad3f20da5ca1109b6840923934fca5259aa721185ff8defc5ad1d95a8b57
  distributions:
  - path: /datasets/data/delitos_ley348.csv
    media_type: text/csv
    format: csv
    byte_size: 316226
    sha256: 91e68828a4b34c87d9fc4d28b3cb1b35cdf93fd7f5caf8aa5358e319eb6c6dde
  lineage:
  - ref: https://obs.organojudicial.gob.bo/https-obs-organojudicial-gob-bo-indicadores-acoso-politico/
    relation: prov:wasDerivedFrom
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  - path: /crosswalks/obs_ley348_2013_2025_a_2026.md
    relation: prov:used
  - path: /classifications/delitos_genero.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /concepts/violencia_de_genero.md
  - predicate: skos:related
    path: /rules/ley348_expansion_2026.md
  - predicate: skos:related
    path: /rules/reparacion_decimales_y_tablas_horizontales.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
  - predicate: skos:related
    path: /datasets/concurso_sentencias.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
---

# Denuncias de Delitos Contemplados en la Ley N° 348 (2013-2026)

- **Nivel:** Tier 1
- **Filas verificadas:** `2710`
- **Distribución CSV:** `/datasets/data/delitos_ley348.csv` (`316226` bytes)

## Descripción y alcance

Reúne 2,710 filas (`552,222` denuncias en el nivel departamental, con paridad exacta `delta = 0` frente a `nivel_territorial = 'nacional'` en cada par `anio, delito_cod`)[^obs_ley348_page][^obs_ley348_xlsx]. Incluye la marca `fue_reparado` y la columna `esquema_taxonomico` (`ley348_2013_2025` vs `ley348_2026`). Para totales nacionales, filtrar siempre por un solo `nivel_territorial` según [cobertura_territorial_nacional.md](/rules/cobertura_territorial_nacional.md).
