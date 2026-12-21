---
type: Classification
title: Clasificación de Causas y Hechos de Acoso Político
description: Catálogo controlado de 10 causas de acoso y violencia política tipificadas en los reportes del Observatorio (2018-2024).
status: draft
tags:
- classification
- acoso-politico
- ley-243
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
  - path: /classifications/causas_acoso_politico.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/causas_acoso_politico.csv
    media_type: text/csv
    format: csv
    byte_size: 862
    sha256: 20f598702ce94b8370cfba3c10dc5cd4f4149d4bed8fb9486998e02158a5a01b
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/acoso_politico.md
  - predicate: skos:related
    path: /datasets/acoso_politico.md
---

# Clasificación de Causas y Hechos de Acoso Político

- **Códigos vigentes/históricos:** `10`
- **Distribución CSV:** `/classifications/data/causas_acoso_politico.csv`

## Alcance taxonómico

Taxonomía de causales de acoso y violencia política en ejercicio de cargo.[^obs_portal]
