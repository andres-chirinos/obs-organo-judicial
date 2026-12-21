---
type: Metric
title: Tasa de Cobertura de Capacitación Judicial en Perspectiva de Género (EJE)
description: Porcentaje anual del personal judicial en funciones capacitado en perspectiva de género por la Escuela de Jueces del Estado (2016-2021).
status: draft
tags:
- metrica
- capacitaciones
- escuela-de-jueces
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
  - path: /datasets/capacitaciones_eje.md
    relation: prov:wasDerivedFrom
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: qudt:PERCENT
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /rules/reparacion_decimales_y_tablas_horizontales.md
  - predicate: skos:related
    path: /rules/atribucion_y_licencia_fuente.md
---

# Tasa de Cobertura de Capacitación Judicial en Perspectiva de Género (EJE)

Calcula `(SUM(cantidad) WHERE dimension='personal_capacitado' / SUM(cantidad) WHERE dimension='personal_en_funciones') * 100` por año en `capacitaciones_eje.csv` (con totales anuales de referencia `wdtable_29` en `total_anual_capacitado` y `total_anual_en_funciones` tras corregir los separadores españoles de millar `'1.178' -> 1178`).

- **Línea base verificada por cargos (2016–2021):** `6.71%` (`79/1,178`), `3.70%` (`44/1,188`), `7.07%` (`84/1,188`), `2.95%` (`35/1,188`), `39.56%` (`470/1,188`) y `31.06%` (`369/1,188`).[^obs_portal]
