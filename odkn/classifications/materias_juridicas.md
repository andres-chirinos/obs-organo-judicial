---
type: Classification
title: Clasificación de Materias Jurídicas y Temáticas de la Biblioteca Jurídica
description: 'Catálogo controlado de 35 códigos en 2 macrogrupos: ramas jurisdiccionales (Concurso de Sentencias) y temáticas jurídicas (Biblioteca Jurídica).'
status: draft
tags:
- classification
- materias-juridicas
- jurisprudencia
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
  - path: /classifications/materias_juridicas.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/materias_juridicas.csv
    media_type: text/csv
    format: csv
    byte_size: 2611
    sha256: 87ad301cb2bc693dafc96adb0b9fd46015e9538bf6070208e9c94da620d44675
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/jurisprudencia_perspectiva_genero.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
  - predicate: skos:related
    path: /datasets/concurso_sentencias.md
---

# Clasificación de Materias Jurídicas y Temáticas de la Biblioteca Jurídica

- **Códigos vigentes/históricos:** `35`
- **Distribución CSV:** `/classifications/data/materias_juridicas.csv`

## Alcance taxonómico

Unifica materias procesales de sentencias premiadas y ejes temáticos de normas.[^obs_portal]
