---
type: Crosswalk
title: 'Crosswalk: Municipios y Localidades OBS → INE-DPA (6 Dígitos DDPPMM)'
description: Correspondencia determinista (100 1:1, 23 N:1 y 15 1:0) entre municipios y localidades reportadas en el Observatorio y los 343 municipios oficiales INE-DPA.
status: draft
tags:
- crosswalk
- xkos
- ine-dpa
- municipios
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
  - path: /crosswalks/obs_municipios_a_ine_dpa.schema.json
    standard: tableschema/2.0
    sha256: 03e0799a3f3eb36e41275ad38b9deb2c6ddc6b98748d264b80d68ca9481cc7fb
  distributions:
  - path: /crosswalks/data/obs_municipios_a_ine_dpa.csv
    media_type: text/csv
    format: csv
    byte_size: 6261
    sha256: 013bf65d8e467600ea6b6b3e660a1402a1bf0d3e6271e0101af6cca100ecbe4e
  lineage:
  - path: /datasets/feminicidios_series.md
    relation: prov:used
  - path: /datasets/feminicidios_microdatos_st.md
    relation: prov:used
  - path: /datasets/directorio_atencion.md
    relation: prov:used
  - ref: ine-dpa:municipios
    relation: prov:used
  relations:
  - predicate: dct:conformsTo
    ref: ine-dpa:municipios
  - predicate: skos:related
    path: /rules/municipios_localidades_y_cuarentena.md
  - predicate: skos:related
    path: /rules/regla_calidad_feminicidios_st.md
---

# Crosswalk: Municipios y Localidades OBS → INE-DPA (6 Dígitos DDPPMM)

- **Correspondencias verificadas:** `138`
- **Distribución CSV:** `/crosswalks/data/obs_municipios_a_ine_dpa.csv`

## Reglas de correspondencia

138 filas (`100 1:1`, `23 N:1`, `15 1:0`). Desambigua homónimos mediante clave compuesta `Departamento|Municipio` y aísla como `1:0` los desplazamientos numéricos de `st/v1` 2013 y localidades ambiguas.[^obs_portal]
