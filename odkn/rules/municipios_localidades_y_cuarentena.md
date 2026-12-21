---
type: Rule
title: 'Regla: Resolución de Municipios, Localidades Submunicipales y Homónimos'
description: Criterios deterministas para mapear localidades a su municipio INE-DPA (N:1), desambiguar homónimos por departamento y aislar casos ambiguos en 1:0.
status: draft
tags:
- rule
- municipios
- ine-dpa
- cuarentena-1-0
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_portal
  title: Observatorio de Justicia y Género — Órgano Judicial de Bolivia
  resource: https://obs.organojudicial.gob.bo/
  author: org:organo-judicial-bo
x-odkn:
  relations:
  - predicate: skos:related
    path: /crosswalks/obs_municipios_a_ine_dpa.md
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
---

# Regla: Resolución de Municipios, Localidades Submunicipales y Homónimos

Establece los criterios deterministas aplicados en [obs_municipios_a_ine_dpa.md](/crosswalks/obs_municipios_a_ine_dpa.md):

1. Las localidades submunicipales inequívocas se mapean `N:1` a su municipio INE-DPA de 6 dígitos (p. ej., `Arapata` → `021402` Coripata y sedes rurales SEPDEP Cochabamba).
2. Los nombres municipales homónimos (`Cercado`, `Entre Ríos`, `San Pedro`, `Santa Rosa`) requieren clave compuesta `Departamento|Municipio`.
3. Toda mención homónima sin departamento calificador o localidad sin correspondencia oficial verificable queda en `1:0` sin asignación arbitraria.

Fuente institucional de referencia[^obs_portal].
