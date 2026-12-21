---
type: Rule
title: 'Regla: Consolidación de Relación Agresor y Cuarentena de Coautoría Mixta (1:0)'
description: Documenta la consolidación N:1 hacia REL:* en OBSCD y el aislamiento 1:0 de los vínculos compuestos de consanguinidad y afinidad.
status: draft
tags:
- rule
- relacion-agresor
- obscd
- cuarentena-1-0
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
    path: /crosswalks/obs_relacion_agresor_a_obscd.md
  - predicate: skos:related
    path: /classifications/relacion_agresor.md
---

# Regla: Consolidación de Relación Agresor y Cuarentena de Coautoría Mixta (1:0)

En [obs_relacion_agresor_a_obscd.md](/crosswalks/obs_relacion_agresor_a_obscd.md), los vínculos consanguíneos simples consolidan vía `N:1` a `REL:OTROS_FAMILIARES` y los de afinidad a `REL:PARENTESCO_POR_AFINIDAD`.

Los dos códigos compuestos de coautoría mixta (`REL_PADRASTRO_MADRE` y `REL_MADRASTRA_PADRE`, `5` casos en infanticidios) combinan consanguinidad y afinidad en un mismo registro y quedan explícitamente en `1:0` sin división `1:N`.

Fuente institucional de referencia[^obs_portal].
