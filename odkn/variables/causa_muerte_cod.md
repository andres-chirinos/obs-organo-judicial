---
type: Variable
title: 'Variable: Código Canónico de Causa de Muerte Violenta (causa_muerte_cod)'
description: Código controlado de causa de muerte violenta conforme a /classifications/causas_muerte_violenta.md.
status: draft
resource: /datasets/datapackage.yaml#feminicidios_microdatos_st/causa_muerte_cod
tags:
- variable
- causa-muerte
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
    path: /classifications/causas_muerte_violenta.md
  - predicate: skos:closeMatch
    ref: icd10:X85-Y09
---

# Variable: Código Canónico de Causa de Muerte Violenta (causa_muerte_cod)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#feminicidios_microdatos_st/causa_muerte_cod`[^dp_datasets]

## Semántica y uso

Armoniza las causas de muerte violenta en feminicidios e infanticidios con alineación exploratoria `skos:closeMatch` hacia CIE-10 (`icd10:X85-Y09`).
