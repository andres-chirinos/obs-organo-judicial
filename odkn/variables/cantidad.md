---
type: Variable
title: 'Variable: Recuento Entero de Casos o Personas (cantidad)'
description: Medida entera no negativa de denuncias, víctimas o servidores públicos presente en los 9 conjuntos de datos estadísticos principales.
status: draft
resource: /datasets/datapackage.yaml#delitos_ley348/cantidad
tags:
- variable
- medida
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
    ref: qudt:NUM
---

# Variable: Recuento Entero de Casos o Personas (cantidad)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#delitos_ley348/cantidad`[^dp_datasets]

## Semántica y uso

Recuento aditivo dentro de cada combinación única de año, territorio y eje analítico, tras la reparación de errores de separadores de millar documentados en [reparacion_decimales_y_tablas_horizontales.md](/rules/reparacion_decimales_y_tablas_horizontales.md).
