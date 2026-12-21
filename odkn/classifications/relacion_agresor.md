---
type: Classification
title: Clasificación de Relación Víctima-Agresor
description: Catálogo controlado de 28 categorías de vínculo entre víctima y agresor en 4 grupos (pareja, consanguínea, afinidad y otros).
status: draft
tags:
- classification
- relacion-agresor
- demografia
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
  - path: /classifications/datapackage.yaml
    standard: datapackage/2.0
    sha256: 748973e868615f6523ec89f05022aa22b751990278987a6e868785d817a85521
  contracts:
  - path: /classifications/relacion_agresor.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/relacion_agresor.csv
    media_type: text/csv
    format: csv
    byte_size: 1849
    sha256: 554385bdd77267d4eac80560b563151227a01f2b1cbfee837e720f9b82067ff4
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: obscd:classifications/dim_demografia.md
  - predicate: skos:related
    path: /crosswalks/obs_relacion_agresor_a_obscd.md
  - predicate: skos:related
    path: /rules/relacion_agresor_coautoria_mixta.md
---

# Clasificación de Relación Víctima-Agresor

- **Códigos vigentes/históricos:** `28`
- **Distribución CSV:** `/classifications/data/relacion_agresor.csv`

## Alcance taxonómico

Incluye los códigos compuestos de coautoría mixta (`REL_PADRASTRO_MADRE`, `REL_MADRASTRA_PADRE`) que se aíslan como `1:0` al cruzar contra OBSCD.[^obs_portal]
