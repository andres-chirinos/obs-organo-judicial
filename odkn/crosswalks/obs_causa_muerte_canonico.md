---
type: Crosswalk
title: 'Crosswalk Interno: Causas de Muerte Crudas → causas_muerte_violenta'
description: Correspondencia determinista (7 1:1 y 31 N:1) normalizando variantes crudas de causa de muerte violenta hacia la clasificación controlada causas_muerte_violenta.
status: draft
tags:
- crosswalk
- xkos
- causa-muerte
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
  - path: /crosswalks/obs_causa_muerte_canonico.schema.json
    standard: tableschema/2.0
    sha256: 03e0799a3f3eb36e41275ad38b9deb2c6ddc6b98748d264b80d68ca9481cc7fb
  distributions:
  - path: /crosswalks/data/obs_causa_muerte_canonico.csv
    media_type: text/csv
    format: csv
    byte_size: 2902
    sha256: c1c9690edd54ec02cc7a6130cacfe9e65cc5b6761b96a4765ba5c9534f656d81
  lineage:
  - path: /datasets/feminicidios_series.md
    relation: prov:used
  - path: /datasets/feminicidios_microdatos_st.md
    relation: prov:used
  - path: /classifications/causas_muerte_violenta.md
    relation: prov:used
  relations:
  - predicate: dct:conformsTo
    path: /classifications/causas_muerte_violenta.md
  - predicate: skos:related
    path: /rules/normalizacion_estados_y_causas.md
---

# Crosswalk Interno: Causas de Muerte Crudas → causas_muerte_violenta

- **Correspondencias verificadas:** `38`
- **Distribución CSV:** `/crosswalks/data/obs_causa_muerte_canonico.csv`

## Reglas de correspondencia

38 filas (`7 1:1`, `31 N:1`) preservando las cadenas crudas en los fact tables.[^obs_portal]
