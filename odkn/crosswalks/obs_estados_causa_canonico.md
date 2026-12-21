---
type: Crosswalk
title: 'Crosswalk Interno: Estados Procesales Crudos → estados_causa_judicial'
description: Correspondencia determinista (11 1:1 y 39 N:1) normalizando variantes gráficas y sinónimos de estados procesales hacia la clasificación canónica interna.
status: draft
tags:
- crosswalk
- xkos
- estado-procesal
- interno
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
  - path: /crosswalks/obs_estados_causa_canonico.schema.json
    standard: tableschema/2.0
    sha256: 03e0799a3f3eb36e41275ad38b9deb2c6ddc6b98748d264b80d68ca9481cc7fb
  distributions:
  - path: /crosswalks/data/obs_estados_causa_canonico.csv
    media_type: text/csv
    format: csv
    byte_size: 3565
    sha256: bab4b0e00aa4000367ebd8416a9ab8d634453e6f9328765eb72ab626a405bba0
  lineage:
  - path: /datasets/feminicidios_series.md
    relation: prov:used
  - path: /datasets/feminicidios_microdatos_st.md
    relation: prov:used
  - path: /classifications/estados_causa_judicial.md
    relation: prov:used
  relations:
  - predicate: dct:conformsTo
    path: /classifications/estados_causa_judicial.md
  - predicate: skos:related
    path: /rules/normalizacion_estados_y_causas.md
---

# Crosswalk Interno: Estados Procesales Crudos → estados_causa_judicial

- **Correspondencias verificadas:** `50`
- **Distribución CSV:** `/crosswalks/data/obs_estados_causa_canonico.csv`

## Reglas de correspondencia

50 filas (`11 1:1`, `39 N:1`) con cobertura íntegra de las variantes crudas.[^obs_portal]
