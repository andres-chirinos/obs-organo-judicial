---
type: Variable
title: 'Variable: Dimensión Analítica de Serie (dimension)'
description: Discriminador de eje de desagregación en tablas largas (total_nacional, departamento, municipio, estado_causa, causa_muerte, rango_etario, relacion_agresor).
status: draft
resource: /datasets/datapackage.yaml#feminicidios_series/dimension
tags:
- variable
- estadistica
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
  - predicate: skos:closeMatch
    path: /concepts/violencia_de_genero.md
---

# Variable: Dimensión Analítica de Serie (dimension)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#feminicidios_series/dimension`[^dp_datasets]

## Semántica y uso

Evita el doble conteo entre cortes tabulares: toda agregación debe filtrar por una única `dimension` en `feminicidios_series`, `huerfanos_feminicidio`, `infanticidios`, `acoso_politico` y `capacitaciones_eje`.
