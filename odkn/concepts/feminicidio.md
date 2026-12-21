---
type: Concept
title: Feminicidio
description: Muerte violenta de una mujer por razones de género (Art. 252 bis del Código Penal boliviano, incorporado por la Ley N° 348).
status: draft
tags:
- concept
- skos
- feminicidio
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
  labels:
    pref_label:
      es: Feminicidio
      en: Femicide
    alt_label:
      es:
      - Femicidio
      - Homicidio de mujeres por razón de género
      en:
      - Gender-related killing of women and girls
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:broader
    path: /concepts/violencia_de_genero.md
  - predicate: skos:exactMatch
    ref: wd:Q1342425
  - predicate: skos:broadMatch
    ref: iccs:0101
  - predicate: skos:closeMatch
    ref: icd10:X85-Y09
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /datasets/feminicidios_microdatos_st.md
  - predicate: skos:related
    path: /datasets/huerfanos_feminicidio.md
  - predicate: skos:related
    path: /classifications/causas_muerte_violenta.md
---

# Feminicidio

Delito de extrema violencia contra las mujeres tipificado en la legislación boliviana desde 2013. Alineado con Wikidata (`wd:Q1342425`), UNODC ICCS v1.0 (`iccs:0101`) y enlace semántico exploratorio `skos:closeMatch` hacia CIE-10 (`icd10:X85-Y09` / `bo-mortalidad`).[^obs_portal]
