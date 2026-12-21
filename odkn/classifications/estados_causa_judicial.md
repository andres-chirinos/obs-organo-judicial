---
type: Classification
title: Clasificación de Estados Procesales de Causas Judiciales
description: Taxonomía controlada de 32 estados procesales organizados en 5 fases (investigación, juicio/sentencia, salida/extinción, vía electoral/admin y sin dato).
status: draft
tags:
- classification
- estado-procesal
- justicia-penal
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
  - path: /classifications/estados_causa_judicial.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/estados_causa_judicial.csv
    media_type: text/csv
    format: csv
    byte_size: 2368
    sha256: abfdf5b2a74219932b43a64940d661c04518e005cbd1f730f4cf69543c100b3c
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /crosswalks/obs_estados_causa_canonico.md
  - predicate: skos:related
    path: /rules/normalizacion_estados_y_causas.md
---

# Clasificación de Estados Procesales de Causas Judiciales

- **Códigos vigentes/históricos:** `32`
- **Distribución CSV:** `/classifications/data/estados_causa_judicial.csv`

## Alcance taxonómico

Homologa los estados procesales reportados en feminicidios, infanticidios y acoso político bajo 5 fases procesales canónicas.[^obs_portal]
