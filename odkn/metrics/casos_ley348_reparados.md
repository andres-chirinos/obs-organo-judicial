---
type: Metric
title: Denuncias de Delitos Ley N° 348 (Serie Reparada 2013-2026)
description: Total anual y departamental de denuncias Ley N° 348 tras reparación de errores de decimales-millar y validación de paridad exacta nacional == suma 9 departamentos.
status: draft
tags:
- metrica
- ley-348
- reconciliacion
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
  lineage:
  - path: /datasets/delitos_ley348.md
    relation: prov:wasDerivedFrom
  - path: /computations/reconciliar_feminicidios_ley348.md
    relation: prov:wasGeneratedBy
  - path: /computations/indicadores_por_departamento_ine_dpa.md
    relation: prov:wasGeneratedBy
  - path: /computations/comparar_delitos_obs_vs_obscd.md
    relation: prov:wasGeneratedBy
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: qudt:NUM
  - predicate: skos:related
    path: /concepts/violencia_de_genero.md
  - predicate: skos:related
    path: /rules/reparacion_decimales_y_tablas_horizontales.md
  - predicate: skos:related
    path: /rules/ley348_expansion_2026.md
  - predicate: skos:related
    path: /rules/delitos_sin_equivalente_obscd.md
---

# Denuncias de Delitos Ley N° 348 (Serie Reparada 2013-2026)

Suma `cantidad` sobre `delitos_ley348.csv` filtrando exclusivamente `nivel_territorial = 'departamento'` (anti-doble-conteo).

- **Línea base verificada:** `552,222` denuncias (`511,933` en `2013–2025` con 19 delitos y `40,289` en `2026` con 24 delitos), con `delta = 0` frente a `nivel_territorial = 'nacional'` en los 14 años.[^obs_portal]
