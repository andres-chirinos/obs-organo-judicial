---
type: Metric
title: Índice de Participación Femenina en el Personal del TCP (2022)
description: Proporción porcentual de mujeres sobre el total de servidores públicos del Tribunal Constitucional Plurinacional en 14 cargos (gestión 2022).
status: draft
tags:
- metrica
- paridad-genero
- tcp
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
  - path: /datasets/personal_tcp.md
    relation: prov:wasDerivedFrom
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: qudt:PERCENT
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /rules/atribucion_y_licencia_fuente.md
---

# Índice de Participación Femenina en el Personal del TCP (2022)

Calcula `(SUM(cantidad WHERE sexo_cod='SEXO:F') / SUM(cantidad)) * 100`.

- **Línea base verificada (2022):** `152` mujeres (`47.06%`) frente a `171` varones (`52.94%`) sobre `323` servidores en 14 categorías de cargo.[^obs_portal]
