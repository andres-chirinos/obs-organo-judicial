---
type: Crosswalk
title: 'Crosswalk: Delitos de Género OBS → OBSCD (dim_delitos)'
description: Correspondencia determinista (19 1:1, 8 N:1 y 10 1:0) desde delitos_genero hacia andres-chirinos/obscd dim_delitos sin pesos 1:N inventados.
status: draft
tags:
- crosswalk
- xkos
- obscd
- delitos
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
  - path: /crosswalks/datapackage.yaml
    standard: datapackage/2.0
    sha256: ce7abcbbacb57733b1744b1ac5478711ac0f06ef78351c27b3a5c72c4b8c2367
  contracts:
  - path: /crosswalks/obs_delitos_a_obscd.schema.json
    standard: tableschema/2.0
    sha256: 03e0799a3f3eb36e41275ad38b9deb2c6ddc6b98748d264b80d68ca9481cc7fb
  distributions:
  - path: /crosswalks/data/obs_delitos_a_obscd.csv
    media_type: text/csv
    format: csv
    byte_size: 3151
    sha256: 2a354c458cb93aeb25528f4625874f3722b6d2120157f4df18c0038822631bc3
  lineage:
  - path: /classifications/delitos_genero.md
    relation: prov:used
  - ref: obscd:classifications/dim_delitos.md
    relation: prov:used
  relations:
  - predicate: dct:conformsTo
    ref: obscd:classifications/dim_delitos.md
  - predicate: skos:related
    path: /rules/delitos_sin_equivalente_obscd.md
---

# Crosswalk: Delitos de Género OBS → OBSCD (dim_delitos)

- **Correspondencias verificadas:** `37`
- **Distribución CSV:** `/crosswalks/data/obs_delitos_a_obscd.csv`

## Reglas de correspondencia

37 filas (`19 1:1`, `8 N:1`, `10 1:0`). Consolida variantes de aborto y asistencia familiar vía `N:1` y marca explícitamente los 10 delitos exclusivos del Observatorio como `1:0`.[^obs_portal]
