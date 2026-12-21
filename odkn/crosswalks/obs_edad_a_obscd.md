---
type: Crosswalk
title: 'Crosswalk: Rangos Etarios OBS → OBSCD (dim_demografia EDAD:*)'
description: Correspondencia por contención estricta (21 N:1 y 10 1:0) desde rangos_etarios hacia bandas decenales EDAD:* de OBSCD bloqueando cruces de límite.
status: draft
tags:
- crosswalk
- xkos
- obscd
- edad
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
  - path: /crosswalks/obs_edad_a_obscd.schema.json
    standard: tableschema/2.0
    sha256: 03e0799a3f3eb36e41275ad38b9deb2c6ddc6b98748d264b80d68ca9481cc7fb
  distributions:
  - path: /crosswalks/data/obs_edad_a_obscd.csv
    media_type: text/csv
    format: csv
    byte_size: 1694
    sha256: 81ed633403977b74f5ba131f71488288a51fa56197d79d5e14895073cc0b6ac3
  lineage:
  - path: /classifications/rangos_etarios.md
    relation: prov:used
  - ref: obscd:classifications/dim_demografia.md
    relation: prov:used
  relations:
  - predicate: dct:conformsTo
    ref: obscd:classifications/dim_demografia.md
  - predicate: skos:related
    path: /rules/rango_etario_cruce_limites.md
---

# Crosswalk: Rangos Etarios OBS → OBSCD (dim_demografia EDAD:*)

- **Correspondencias verificadas:** `31`
- **Distribución CSV:** `/crosswalks/data/obs_edad_a_obscd.csv`

## Reglas de correspondencia

31 filas (`21 N:1`, `10 1:0`). Asigna `1:0` a toda banda quinquenal que cruza fronteras decenales de OBSCD sin prorrateos inventados.[^obs_portal]
