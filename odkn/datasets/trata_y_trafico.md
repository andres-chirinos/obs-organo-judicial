---
type: Dataset
title: Trata y Tráfico de Personas y Delitos Conexos — Ley N° 263 (2026)
description: Distribución departamental (9 departamentos INE-DPA) de 5 delitos tipificados bajo la Ley N° 263 con corte enero-noviembre 2026 (1,279 denuncias verificadas).
status: draft
tags:
- dataset
- tier1
- trata-y-trafico
- ley-263
- bolivia
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_trata_page
  title: Observatorio OJ — Tablero Trata y Tráfico de Personas
  resource: https://obs.organojudicial.gob.bo/trata-y-trafico/
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2026-01-01'
      end: '2026-11-30'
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
  - path: /datasets/trata_y_trafico.schema.json
    standard: tableschema/2.0
    sha256: 53320e6e3561aad0ef74fb356f901b6384fe1b3b415849c881240eb060debf80
  distributions:
  - path: /datasets/data/trata_y_trafico.csv
    media_type: text/csv
    format: csv
    byte_size: 4544
    sha256: 0aaf57858a031942bc715c36529fc6bd7dba887f89f8c39a46cdb3c01424c99a
  lineage:
  - ref: https://obs.organojudicial.gob.bo/trata-y-trafico/
    relation: prov:wasDerivedFrom
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  - path: /classifications/delitos_genero.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /concepts/trata_y_trafico.md
  - predicate: skos:related
    path: /rules/atribucion_y_licencia_fuente.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
---

# Trata y Tráfico de Personas y Delitos Conexos — Ley N° 263 (2026)

- **Nivel:** Tier 1
- **Filas verificadas:** `45`
- **Distribución CSV:** `/datasets/data/trata_y_trafico.csv` (`4544` bytes)

## Descripción y alcance

Tabla completa de 45 filas (9 departamentos INE-DPA × 5 delitos Ley N° 263) con total verificado en tres vías igual a `1,279` denuncias para el corte `2026-01-01/2026-11-30`[^obs_trata_page].
