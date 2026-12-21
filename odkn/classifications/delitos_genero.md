---
type: Classification
title: Clasificación de Delitos de Violencia de Género, Trata y Acoso Político
description: Taxonomía controlada de 43 códigos jerárquicos cubriendo Ley N° 348 (esquemas 2013-2025 y 2026), Feminicidio, Infanticidio (Ley N° 548 / Art. 258 CP), Ley N° 263 y Ley N° 243.
status: draft
tags:
- classification
- delitos
- ley-348
- ley-548
- ley-263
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
  - path: /classifications/delitos_genero.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/delitos_genero.csv
    media_type: text/csv
    format: csv
    byte_size: 3983
    sha256: 1a5d507208bf2078e0d4baf47a8954b5038c356b3b82aeb6ee1fc2e3f5154b33
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: obscd:classifications/dim_delitos.md
  - predicate: skos:relatedMatch
    ref: iccs:0101
  - predicate: skos:related
    path: /concepts/violencia_de_genero.md
  - predicate: skos:related
    path: /crosswalks/obs_delitos_a_obscd.md
  - predicate: skos:related
    path: /crosswalks/obs_ley348_2013_2025_a_2026.md
---

# Clasificación de Delitos de Violencia de Género, Trata y Acoso Político

- **Códigos vigentes/históricos:** `43`
- **Distribución CSV:** `/classifications/data/delitos_genero.csv`

## Alcance taxonómico

Agrupa 43 códigos en 6 macrogrupos (`GRP_FEMINICIDIO`, `GRP_INFANTICIDIO`, `GRP_LEY243`, `GRP_LEY263`, `GRP_LEY348` y `GRP_LEY348_ABORTO`), registrando vigencias `[valid_from, valid_to)` para los códigos retirados en la expansión 2026.[^obs_portal]
