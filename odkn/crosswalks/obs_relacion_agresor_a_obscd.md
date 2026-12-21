---
type: Crosswalk
title: 'Crosswalk: Relación Víctima-Agresor OBS → OBSCD (dim_demografia REL:*)'
description: Correspondencia determinista (5 1:1, 17 N:1 y 2 1:0) desde relacion_agresor hacia códigos REL:* de andres-chirinos/obscd dim_demografia.
status: draft
tags:
- crosswalk
- xkos
- obscd
- relacion-agresor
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
  metadata:
  - path: /crosswalks/datapackage.yaml
    standard: datapackage/2.0
    sha256: ce7abcbbacb57733b1744b1ac5478711ac0f06ef78351c27b3a5c72c4b8c2367
  contracts:
  - path: /crosswalks/obs_relacion_agresor_a_obscd.schema.json
    standard: tableschema/2.0
    sha256: 03e0799a3f3eb36e41275ad38b9deb2c6ddc6b98748d264b80d68ca9481cc7fb
  distributions:
  - path: /crosswalks/data/obs_relacion_agresor_a_obscd.csv
    media_type: text/csv
    format: csv
    byte_size: 2016
    sha256: 0564db2a9edda76bdea25dbb63da8b44916cd47c40511fd5ef06ed1c5e9dfd71
  lineage:
  - path: /classifications/relacion_agresor.md
    relation: prov:used
  - ref: obscd:classifications/dim_demografia.md
    relation: prov:used
  relations:
  - predicate: dct:conformsTo
    ref: obscd:classifications/dim_demografia.md
  - predicate: skos:related
    path: /rules/relacion_agresor_coautoria_mixta.md
---

# Crosswalk: Relación Víctima-Agresor OBS → OBSCD (dim_demografia REL:*)

- **Correspondencias verificadas:** `24`
- **Distribución CSV:** `/crosswalks/data/obs_relacion_agresor_a_obscd.csv`

## Reglas de correspondencia

24 filas (`5 1:1`, `17 N:1`, `2 1:0`). Mantiene en `1:0` los dos códigos de coautoría mixta (`REL_PADRASTRO_MADRE`, `REL_MADRASTRA_PADRE`).[^obs_portal]
