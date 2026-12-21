---
type: Classification
title: Clasificación de Sistemas y Comités de Derechos Humanos
description: Catálogo controlado de 15 códigos cubriendo los sistemas Universal, Interamericano y Europeo de Derechos Humanos y sus comités.
status: draft
tags:
- classification
- derechos-humanos
- ddhh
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
  - path: /classifications/sistemas_ddhh.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/sistemas_ddhh.csv
    media_type: text/csv
    format: csv
    byte_size: 1324
    sha256: cd54470cbaee0988152175f0beb1edd803d120c0738406e314f7547a947f3f25
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/jurisprudencia_perspectiva_genero.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
---

# Clasificación de Sistemas y Comités de Derechos Humanos

- **Códigos vigentes/históricos:** `15`
- **Distribución CSV:** `/classifications/data/sistemas_ddhh.csv`

## Alcance taxonómico

Incluye CEDAW, Comité de Derechos Humanos, CIDH, Corte IDH y órganos afines.[^obs_portal]
