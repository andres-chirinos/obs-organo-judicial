---
type: Rule
title: 'Regla: Normalización de Estados Procesales y Causas de Muerte Violenta'
description: Criterios de canonización ortográfica y semántica para estados procesales y causas de muerte, preservando etiquetas crudas y marcando CIE-10 como exploratorio.
status: draft
tags:
- rule
- normalizacion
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
  relations:
  - predicate: skos:related
    path: /crosswalks/obs_estados_causa_canonico.md
  - predicate: skos:related
    path: /crosswalks/obs_causa_muerte_canonico.md
  - predicate: skos:related
    path: /classifications/causas_muerte_violenta.md
---

# Regla: Normalización de Estados Procesales y Causas de Muerte Violenta

Homologa variantes de acentuación, mayúsculas y sinonimia en [obs_estados_causa_canonico.md](/crosswalks/obs_estados_causa_canonico.md) y [obs_causa_muerte_canonico.md](/crosswalks/obs_causa_muerte_canonico.md), conservando intactas las columnas `*_raw` en todos los datasets de hechos.

La correspondencia entre `causas_muerte_violenta` y la clasificación OMS CIE-10 (`icd10:X85-Y09`) / `bo-mortalidad` se declara exclusivamente como `skos:closeMatch` (`exploratory`) y no habilita cruces `strict` automáticos.

Fuente institucional de referencia[^obs_portal].
