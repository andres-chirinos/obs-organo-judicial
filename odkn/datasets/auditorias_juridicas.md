---
type: Dataset
title: Auditorías Jurídicas y Controles de Fiscalización — Consejo de la Magistratura (2021)
description: Resultados de auditorías jurídicas y controles de fiscalización ejecutados en 2021 por departamento y Oficina Nacional, con encabezados duplicados desambiguados.
status: draft
tags:
- dataset
- tier1
- auditorias-juridicas
- consejo-magistratura
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_aud_page
  title: Observatorio OJ — Tablero Auditorías Jurídicas
  resource: https://obs.organojudicial.gob.bo/indicadores-auditorias-juridicas/
  author: org:organo-judicial-bo
- id: obs_aud_xlsx
  title: Planilla DATASET-AUDITORIAS.xlsx
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2025/04/DATASET-AUDITORIAS.xlsx
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2021-01-01'
      end: '2021-12-31'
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
  - path: /datasets/auditorias_juridicas.schema.json
    standard: tableschema/2.0
    sha256: 5c5956c84582b9ea770c874850ed68362324b9474d84ab7c70052c9a6259ad6c
  distributions:
  - path: /datasets/data/auditorias_juridicas.csv
    media_type: text/csv
    format: csv
    byte_size: 2097
    sha256: 15416a84df84a0b29a895219ce4b86b330ae2e4de7ed88f60c4052bc7a915323
  lineage:
  - ref: https://obs.organojudicial.gob.bo/indicadores-auditorias-juridicas/
    relation: prov:wasDerivedFrom
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /rules/cobertura_territorial_nacional.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
  - predicate: skos:related
    path: /datasets/publicaciones_dlp.md
---

# Auditorías Jurídicas y Controles de Fiscalización — Consejo de la Magistratura (2021)

- **Nivel:** Tier 1
- **Filas verificadas:** `20`
- **Distribución CSV:** `/datasets/data/auditorias_juridicas.csv` (`2097` bytes)

## Descripción y alcance

Desambigua posicionalmente las columnas repetidas de `wdtable_28` en dos tipos de actuación (`auditoria_juridica`: `28` actuaciones; `control_fiscalizacion`: `561` actuaciones; total `589`) cubriendo los 9 departamentos más `Oficina Nacional` (mapeo explícito `1:0`)[^obs_aud_page][^obs_aud_xlsx].
