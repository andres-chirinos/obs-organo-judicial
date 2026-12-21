---
type: Classification
title: Clasificación de Rangos Etarios del Observatorio
description: Catálogo controlado de 34 bandas de edad correspondientes a los esquemas de feminicidio, huérfanos e infanticidio.
status: draft
tags:
- classification
- rangos-etarios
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
  - path: /classifications/rangos_etarios.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/rangos_etarios.csv
    media_type: text/csv
    format: csv
    byte_size: 2645
    sha256: 69682e6bbfdc2100047de87a55264086714aeeb18ae000d28c594f50f0355105
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:relatedMatch
    ref: obscd:classifications/dim_demografia.md
  - predicate: skos:related
    path: /crosswalks/obs_edad_a_obscd.md
  - predicate: skos:related
    path: /rules/rango_etario_cruce_limites.md
---

# Clasificación de Rangos Etarios del Observatorio

- **Códigos vigentes/históricos:** `34`
- **Distribución CSV:** `/classifications/data/rangos_etarios.csv`

## Alcance taxonómico

Preserva las tres particiones etarias nativas (`ESQ_FEMINICIDIO`, `ESQ_HUERFANOS` y `ESQ_INFANTICIDIO`) sin re-escalar bandas quinquenales que cruzan decenios.[^obs_portal]
