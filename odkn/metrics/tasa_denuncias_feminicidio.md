---
type: Metric
title: Tasa Departamental Acumulada de Feminicidios por 100,000 Habitantes
description: Indicador territorial de feminicidios acumulados (2013-2026) por cada 100,000 habitantes según población Censo 2024 de datos-bo/ine-dpa.
status: draft
tags:
- metrica
- feminicidio
- tasa-100k
- ine-dpa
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
  - path: /datasets/feminicidios_series.md
    relation: prov:wasDerivedFrom
  - path: /datasets/feminicidios_microdatos_st.md
    relation: prov:wasDerivedFrom
  - path: /computations/indicadores_por_departamento_ine_dpa.md
    relation: prov:wasGeneratedBy
  - path: /computations/densidad_servicios_atencion_vs_denuncias.md
    relation: prov:wasGeneratedBy
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: qudt:UNITLESS
  - predicate: skos:related
    path: /concepts/feminicidio.md
  - predicate: skos:related
    path: /rules/regla_calidad_feminicidios_st.md
  - predicate: skos:related
    path: /rules/cobertura_territorial_nacional.md
---

# Tasa Departamental Acumulada de Feminicidios por 100,000 Habitantes

Calcula `(SUM(feminicidios_dept_2013_2026) / poblacion_2024) * 100000` por departamento INE-DPA (`01`–`09`).

- **Línea base verificada:** serie nacional `1,423` casos (suma departamental `1,429`). Tasas acumuladas más altas: Oruro (`18.94`), Pando (`16.82`) y La Paz (`16.24`); tasa más baja: Santa Cruz (`7.96`).[^obs_portal]
