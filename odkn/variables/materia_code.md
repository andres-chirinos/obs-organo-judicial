---
type: Variable
title: 'Variable: Código Canónico de Materia Jurídica (materia_code)'
description: Código controlado de materia jurisdiccional o temática jurídica conforme a /classifications/materias_juridicas.md.
status: draft
resource: /datasets/datapackage.yaml#concurso_sentencias/materia_code
tags:
- variable
- jurisprudencia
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
    path: /classifications/materias_juridicas.md
---

# Variable: Código Canónico de Materia Jurídica (materia_code)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#concurso_sentencias/materia_code`[^dp_datasets]

## Semántica y uso

Clasifica las sentencias del Concurso Nacional y se enlaza con `tema_code` en la Biblioteca Jurídica.
