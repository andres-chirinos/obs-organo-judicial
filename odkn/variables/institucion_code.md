---
type: Variable
title: 'Variable: Código Canónico de Institución (institucion_code)'
description: Código controlado de tribunal o entidad de atención conforme a /classifications/instituciones_judiciales.md.
status: draft
resource: /datasets/datapackage.yaml#directorio_atencion/institucion_code
tags:
- variable
- instituciones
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
    path: /classifications/instituciones_judiciales.md
---

# Variable: Código Canónico de Institución (institucion_code)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#directorio_atencion/institucion_code`[^dp_datasets]

## Semántica y uso

Identifica de forma unívoca `INST_FELCV`, `INST_MP`, `INST_SEPDAVI`, `INST_SEPDEP`, `INST_TSJ` e `INST_TCP` en `directorio_atencion` y `jurisprudencia_tsj_tcp`.
