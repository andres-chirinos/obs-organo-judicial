---
type: Variable
title: 'Variable: Código Canónico de Rango Etario (rango_etario_cod)'
description: Código controlado de banda de edad conforme a /classifications/rangos_etarios.md.
status: draft
resource: /datasets/datapackage.yaml#feminicidios_microdatos_st/rango_etario_cod
tags:
- variable
- rangos-etarios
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
    path: /classifications/rangos_etarios.md
  - predicate: skos:closeMatch
    ref: obscd:classifications/dim_demografia.md
---

# Variable: Código Canónico de Rango Etario (rango_etario_cod)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#feminicidios_microdatos_st/rango_etario_cod`[^dp_datasets]

## Semántica y uso

Aplica las reglas de contención estricta hacia `EDAD:*` en [obs_edad_a_obscd.md](/crosswalks/obs_edad_a_obscd.md).
