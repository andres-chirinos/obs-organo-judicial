---
type: Variable
title: 'Variable: Código Canónico de Delito (delito_cod)'
description: Código controlado de delito perteneciente a /classifications/delitos_genero.md, utilizado en Ley N° 348, Feminicidio st/v1 y Trata y Tráfico Ley N° 263.
status: draft
resource: /datasets/datapackage.yaml#delitos_ley348/delito_cod
tags:
- variable
- delitos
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
    path: /classifications/delitos_genero.md
  - predicate: skos:closeMatch
    ref: obscd:classifications/dim_delitos.md
---

# Variable: Código Canónico de Delito (delito_cod)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#delitos_ley348/delito_cod`[^dp_datasets]

## Semántica y uso

Mantiene 100% de integridad referencial contra [delitos_genero.md](/classifications/delitos_genero.md) y enlaza hacia OBSCD mediante [obs_delitos_a_obscd.md](/crosswalks/obs_delitos_a_obscd.md).
