---
type: Rule
title: 'Regla: Contención Estricta de Rangos Etarios hacia OBSCD (EDAD:*)'
description: Prohíbe el prorrateo 1:N de bandas quinquenales que cruzan fronteras decenales de OBSCD, marcando 10 bandas limítrofes como 1:0 explícito.
status: draft
tags:
- rule
- rangos-etarios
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
    path: /crosswalks/obs_edad_a_obscd.md
  - predicate: skos:related
    path: /classifications/rangos_etarios.md
---

# Regla: Contención Estricta de Rangos Etarios hacia OBSCD (EDAD:*)

Solo las bandas etarias estrictamente contenidas dentro de una única banda objetivo de `obscd:classifications/dim_demografia.md` (`EDAD:00_17`, `18_29`, `30_39`, `40_49`, `50_59`, `60_69`, `70_MAS`) se mapean `N:1` (21 códigos).

Las 10 bandas quinquenales que atraviesan límites decenales (como `16-20`, `26-30`, `36-40`, `46-50`, `56-60` y `66-70`) se asignan explícitamente a `1:0` en [obs_edad_a_obscd.md](/crosswalks/obs_edad_a_obscd.md) para impedir supuestos demográficos no verificados.

Fuente institucional de referencia[^obs_portal].
