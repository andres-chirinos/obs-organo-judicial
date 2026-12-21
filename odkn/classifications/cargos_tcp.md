---
type: Classification
title: Clasificación de Cargos del Tribunal Constitucional Plurinacional
description: Catálogo controlado de 14 categorías de cargos del personal del TCP correspondientes al corte estadístico 2022.
status: draft
tags:
- classification
- tcp
- recursos-humanos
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
  - path: /classifications/cargos_tcp.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/cargos_tcp.csv
    media_type: text/csv
    format: csv
    byte_size: 678
    sha256: 46b4893fec2a9ae72d628a3dc8a128433b804838307656d3e252586a398695c8
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /datasets/personal_tcp.md
  - predicate: skos:related
    path: /metrics/paridad_genero_personal_tcp.md
---

# Clasificación de Cargos del Tribunal Constitucional Plurinacional

- **Códigos vigentes/históricos:** `14`
- **Distribución CSV:** `/classifications/data/cargos_tcp.csv`

## Alcance taxonómico

Cubre desde magistraturas y secretarías hasta personal técnico y administrativo.[^obs_portal]
