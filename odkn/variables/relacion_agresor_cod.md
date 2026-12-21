---
type: Variable
title: 'Variable: Código Canónico de Relación Víctima-Agresor (relacion_agresor_cod)'
description: Código controlado de vínculo entre víctima y agresor conforme a /classifications/relacion_agresor.md.
status: draft
resource: /datasets/datapackage.yaml#feminicidios_microdatos_st/relacion_agresor_cod
tags:
- variable
- relacion-agresor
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
    path: /classifications/relacion_agresor.md
  - predicate: skos:closeMatch
    ref: obscd:classifications/dim_demografia.md
---

# Variable: Código Canónico de Relación Víctima-Agresor (relacion_agresor_cod)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#feminicidios_microdatos_st/relacion_agresor_cod`[^dp_datasets]

## Semántica y uso

Se cruza hacia códigos `REL:*` de OBSCD mediante [obs_relacion_agresor_a_obscd.md](/crosswalks/obs_relacion_agresor_a_obscd.md).
