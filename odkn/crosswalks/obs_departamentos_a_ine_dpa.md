---
type: Crosswalk
title: 'Crosswalk: Etiquetas Departamentales OBS → INE-DPA (01-09)'
description: Correspondencia determinista (21 N:1 y 8 1:0) entre variantes crudas de departamentos del Observatorio y códigos oficiales INE-DPA 01-09.
status: draft
tags:
- crosswalk
- xkos
- ine-dpa
- departamentos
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
  - path: /crosswalks/obs_departamentos_a_ine_dpa.schema.json
    standard: tableschema/2.0
    sha256: 03e0799a3f3eb36e41275ad38b9deb2c6ddc6b98748d264b80d68ca9481cc7fb
  distributions:
  - path: /crosswalks/data/obs_departamentos_a_ine_dpa.csv
    media_type: text/csv
    format: csv
    byte_size: 1224
    sha256: a43ed7efb35580bd68d0a2a9b5cc2c52043aa4079adc5c6ef7bf6d4ade9b9706
  lineage:
  - path: /datasets/feminicidios_series.md
    relation: prov:used
  - path: /datasets/feminicidios_microdatos_st.md
    relation: prov:used
  - path: /datasets/delitos_ley348.md
    relation: prov:used
  - ref: ine-dpa:departamentos
    relation: prov:used
  relations:
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /rules/cobertura_territorial_nacional.md
  - predicate: skos:related
    path: /rules/regla_calidad_feminicidios_st.md
---

# Crosswalk: Etiquetas Departamentales OBS → INE-DPA (01-09)

- **Correspondencias verificadas:** `29`
- **Distribución CSV:** `/crosswalks/data/obs_departamentos_a_ine_dpa.csv`

## Reglas de correspondencia

29 filas (`21 N:1`, `8 1:0`). Separa explícitamente los totales nacionales (`Bolivia`, `Nacional`, `Oficina Nacional`) y los 5 valores desplazados de `st/v1` 2024 como `1:0` con `rule_ref` normativo.[^obs_portal]
