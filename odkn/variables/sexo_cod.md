---
type: Variable
title: 'Variable: Código Estándar de Sexo (sexo_cod)'
description: Código demográfico estandarizado (SEXO:F, SEXO:M, SEXO:U) alineado con obscd:classifications/dim_demografia.
status: draft
resource: /datasets/datapackage.yaml#personal_tcp/sexo_cod
tags:
- variable
- demografia
- obscd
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
    ref: obscd:classifications/dim_demografia.md
---

# Variable: Código Estándar de Sexo (sexo_cod)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#personal_tcp/sexo_cod`[^dp_datasets]

## Semántica y uso

Estandariza el sexo en `personal_tcp`, `feminicidios_microdatos_st` y `huerfanos_feminicidio` (`sexo_acumulado`).
