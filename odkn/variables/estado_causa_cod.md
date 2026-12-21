---
type: Variable
title: 'Variable: Código Canónico de Estado Procesal (estado_causa_cod)'
description: Código controlado del estado procesal de una causa judicial conforme a /classifications/estados_causa_judicial.md.
status: draft
resource: /datasets/datapackage.yaml#feminicidios_microdatos_st/estado_causa_cod
tags:
- variable
- estado-procesal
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
    path: /classifications/estados_causa_judicial.md
  - predicate: skos:closeMatch
    path: /crosswalks/obs_estados_causa_canonico.md
---

# Variable: Código Canónico de Estado Procesal (estado_causa_cod)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#feminicidios_microdatos_st/estado_causa_cod`[^dp_datasets]

## Semántica y uso

Homologa los estados procesales de `feminicidios_microdatos_st` y se comparte en `categoria_canonica` de `feminicidios_series`, `infanticidios` y `acoso_politico`.
