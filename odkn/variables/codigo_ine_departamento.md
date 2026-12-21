---
type: Variable
title: 'Variable: Código INE-DPA Departamental (codigo_ine_departamento)'
description: Código departamental oficial de 2 dígitos con cero inicial (01-09) conforme a datos-bo/ine-dpa, presente en 9 datasets del Observatorio.
status: draft
resource: /datasets/datapackage.yaml#delitos_ley348/codigo_ine_departamento
tags:
- variable
- territorio
- ine-dpa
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
    ref: ine-dpa:departamentos
  - predicate: skos:closeMatch
    path: /crosswalks/obs_departamentos_a_ine_dpa.md
---

# Variable: Código INE-DPA Departamental (codigo_ine_departamento)

- **Enlace Contract-First:** `/datasets/datapackage.yaml#delitos_ley348/codigo_ine_departamento`[^dp_datasets]

## Semántica y uso

Debe leerse siempre como cadena (`VARCHAR`) para preservar los ceros iniciales `01`–`09`. Queda vacío únicamente en agregados nacionales o filas en cuarentena `1:0` según [cobertura_territorial_nacional.md](/rules/cobertura_territorial_nacional.md) y [regla_calidad_feminicidios_st.md](/rules/regla_calidad_feminicidios_st.md).
