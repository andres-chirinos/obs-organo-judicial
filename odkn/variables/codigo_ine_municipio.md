---
type: Variable
title: 'Variable: Código INE-DPA Municipal (codigo_ine_municipio)'
description: Código municipal oficial de 6 dígitos DDPPMM con ceros iniciales conforme a datos-bo/ine-dpa (343 municipios), usado en feminicidios y directorio de atención.
status: draft
resource: /datasets/datapackage.yaml#feminicidios_series/codigo_ine_municipio
tags:
- variable
- territorio
- ine-dpa
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: dp_datasets
  title: Frictionless Data Package — Conjuntos de Datos OBS
  resource: /datasets/datapackage.yaml
x-odkn:
  relations:
  - predicate: dct:conformsTo
    ref: ine-dpa:municipios
  - predicate: skos:closeMatch
    path: /crosswalks/obs_municipios_a_ine_dpa.md
---

# Variable: Código INE-DPA Municipal (codigo_ine_municipio)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#feminicidios_series/codigo_ine_municipio`[^dp_datasets]

## Semántica y uso

Vincula las series municipales de feminicidios, microdatos `st/v1` y el directorio geolocalizado de atención con la referencia oficial de 343 municipios de Bolivia mediante [obs_municipios_a_ine_dpa.md](/crosswalks/obs_municipios_a_ine_dpa.md).
