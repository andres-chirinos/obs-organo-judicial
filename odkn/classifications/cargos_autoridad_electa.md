---
type: Classification
title: Clasificación de Cargos de Autoridades Electas (Acoso Político)
description: Catálogo controlado de 13 cargos electivos reportados por mujeres denunciantes de acoso y violencia política (ACOBOL y OEP).
status: draft
tags:
- classification
- acoso-politico
- cargos-electos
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
  - path: /classifications/cargos_autoridad_electa.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/cargos_autoridad_electa.csv
    media_type: text/csv
    format: csv
    byte_size: 756
    sha256: 6820e74f99f16a1faa9a201668b288394b8cc4fab4ddc491c2a182f33aa93bb9
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/acoso_politico.md
  - predicate: skos:related
    path: /datasets/acoso_politico.md
---

# Clasificación de Cargos de Autoridades Electas (Acoso Político)

- **Códigos vigentes/históricos:** `13`
- **Distribución CSV:** `/classifications/data/cargos_autoridad_electa.csv`

## Alcance taxonómico

Cubre concejalas, alcaldesas, asambleístas, diputadas, senadoras y suplencias.[^obs_portal]
