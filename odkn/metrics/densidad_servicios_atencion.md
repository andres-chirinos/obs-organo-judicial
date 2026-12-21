---
type: Metric
title: Densidad Territorial de Oficinas de Atención a Víctimas y Carga por Oficina
description: Oficinas físicas de atención a víctimas por cada 100,000 habitantes y razón de denuncias Ley N° 348 acumuladas por oficina física por departamento INE-DPA.
status: draft
tags:
- metrica
- acceso-justicia
- directorio-atencion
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
  - path: /datasets/directorio_atencion.md
    relation: prov:wasDerivedFrom
  - path: /datasets/delitos_ley348.md
    relation: prov:wasDerivedFrom
  - path: /datasets/feminicidios_series.md
    relation: prov:wasDerivedFrom
  - path: /computations/densidad_servicios_atencion_vs_denuncias.md
    relation: prov:wasGeneratedBy
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: qudt:UNITLESS
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /rules/cobertura_territorial_nacional.md
---

# Densidad Territorial de Oficinas de Atención a Víctimas y Carga por Oficina

Evalúa la infraestructura departamental de atención (`120` oficinas físicas y `12` líneas gratuitas = `132` puntos totales, reteniendo `oficina_id=109` como `1:0_NACIONAL`).

- **Línea base verificada:** mayor carga en Santa Cruz (`6,891.7` denuncias Ley 348 por oficina física; `0.83` oficinas/100k hab) y La Paz (`5,209.7`; `0.86`/100k hab); Beni y Pando sin oficinas SEPDAVI registradas.[^obs_portal]
