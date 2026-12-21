---
type: Classification
title: Clasificación de Causas de Muerte Violenta (Feminicidio e Infanticidio)
description: Catálogo controlado de 17 causas de muerte violenta reportadas en feminicidios e infanticidios con correspondencia semántica exploratoria (skos:closeMatch) hacia CIE-10 / bo-mortalidad.
status: draft
tags:
- classification
- causa-muerte
- cie-10
- exploratory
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
  - path: /classifications/causas_muerte_violenta.schema.json
    standard: tableschema/2.0
    sha256: 9be5d8094b156e6591adca05e8ae948f0845a456dd59d341608a06d6be59aa8d
  distributions:
  - path: /classifications/data/causas_muerte_violenta.csv
    media_type: text/csv
    format: csv
    byte_size: 927
    sha256: f5a62ef272db0c555418dade1a2fb2f429e42d1e5025953bbf341f26a8a3286d
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:closeMatch
    ref: icd10:X85-Y09
  - predicate: skos:related
    path: /concepts/feminicidio.md
  - predicate: skos:related
    path: /crosswalks/obs_causa_muerte_canonico.md
  - predicate: skos:related
    path: /rules/normalizacion_estados_y_causas.md
---

# Clasificación de Causas de Muerte Violenta (Feminicidio e Infanticidio)

- **Códigos vigentes/históricos:** `17`
- **Distribución CSV:** `/classifications/data/causas_muerte_violenta.csv`

## Alcance taxonómico

Categorías judiciales de causa de muerte violenta (*Asfixia*, *Arma blanca*, *Arma de fuego*, *Golpes/Trauma*, etc.). Su vínculo con los códigos externos de agresión OMS CIE-10 (`X85–Y09`, `icd10:X85-Y09`) y `bo-mortalidad` se modela explícitamente como `skos:closeMatch` (`exploratory`), bloqueado en cruces estrictos mientras no exista un crosswalk forense oficial.[^obs_portal]
