---
type: Classification
title: Clasificación de Instituciones Judiciales y de Atención a Víctimas
description: Catálogo controlado de 19 instituciones en 3 grupos (Órgano Judicial de Bolivia, entidades estatales de atención y órganos internacionales).
status: draft
tags:
- classification
- instituciones
- acceso-justicia
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_portal
  title: Observatorio de Justicia y Género — Órgano Judicial de Bolivia
  resource: https://obs.organojudicial.gob.bo/
  author: org:organo-judicial-bo
x-odkn:
  metadata:
  - path: /classifications/datapackage.yaml
    standard: datapackage/2.0
    sha256: 748973e868615f6523ec89f05022aa22b751990278987a6e868785d817a85521
  contracts:
  - path: /classifications/instituciones_judiciales.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/instituciones_judiciales.csv
    media_type: text/csv
    format: csv
    byte_size: 1681
    sha256: 56bba39fb5495cf91574faefbfd337f4bf0efb62474a6cbf2a704834bdcf174f
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: wd:Q105985
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
---

# Clasificación de Instituciones Judiciales y de Atención a Víctimas

- **Códigos vigentes/históricos:** `19`
- **Distribución CSV:** `/classifications/data/instituciones_judiciales.csv`

## Alcance taxonómico

Estandariza códigos institucionales como `INST_TSJ`, `INST_TCP`, `INST_FELCV`, `INST_MP`, `INST_SEPDAVI` y `INST_SEPDEP`.[^obs_portal]
