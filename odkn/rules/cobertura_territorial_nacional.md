---
type: Rule
title: 'Regla: Cobertura Territorial Nacional y Anti-Doble-Conteo (1:0)'
description: Norma para codificar agregados nacionales y oficinas nacionales como 1:0 frente a INE-DPA (01-09) y prohibir la suma simultánea de niveles nacional y departamental.
status: draft
tags:
- rule
- territorio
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
    path: /crosswalks/obs_departamentos_a_ine_dpa.md
  - predicate: skos:related
    path: /datasets/delitos_ley348.md
  - predicate: skos:related
    path: /datasets/auditorias_juridicas.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
---

# Regla: Cobertura Territorial Nacional y Anti-Doble-Conteo (1:0)

Las filas etiquetadas `Bolivia` (`delitos_ley348`), `Oficina Nacional` (`auditorias_juridicas`) y `Nacional` (`directorio_atencion`, `oficina_id=109`) poseen cobertura plurinacional y carecen de un código departamental único en `ine-dpa:departamentos` (`01`–`09`).

## Reglas obligatorias

1. En [obs_departamentos_a_ine_dpa.md](/crosswalks/obs_departamentos_a_ine_dpa.md), estas tres etiquetas se codifican explícitamente con `cardinality = 1:0` y `target_code` vacío.
2. En consultas analíticas (DuckDB), usar siempre `LEFT JOIN` para no descartar silenciosamente la actuación de `Oficina Nacional` ni la línea gratuita nacional.
3. En `delitos_ley348.csv`, jamás sumar filas de `nivel_territorial = 'nacional'` junto con `nivel_territorial = 'departamento'` (ambos totalizan exactamente `552,222` denuncias).

Fuente institucional de referencia[^obs_portal].
