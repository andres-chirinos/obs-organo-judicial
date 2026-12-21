---
type: Rule
title: 'Regla: Delitos Exclusivos del Observatorio sin Equivalente en OBSCD (1:0 / N:1)'
description: Política conservadora que asigna 1:0 a los 10 delitos exclusivos del Observatorio y documenta las 2 consolidaciones N:1 deterministas hacia obscd:dim_delitos.
status: draft
tags:
- rule
- crosswalk
- obscd
- delitos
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
    path: /crosswalks/obs_delitos_a_obscd.md
  - predicate: skos:related
    path: /classifications/delitos_genero.md
---

# Regla: Delitos Exclusivos del Observatorio sin Equivalente en OBSCD (1:0 / N:1)

Diez códigos de [delitos_genero.md](/classifications/delitos_genero.md) (`DEL348_VIOLENCIA_ECONOMICA`, `DEL348_VIOLENCIA_PATRIMONIAL`, `DEL348_VIOLENCIA_LABORAL`, `DEL348_ABUSO_DESHONESTO`, `DEL348_ABUSO_OBSTETRICO`, `DEL348_CORRUPCION_MAYORES`, `DEL348_ESTERILIZACION_FORZADA`, `DEL348_PADECIMIENTOS_SEXUALES`, `DEL348_SUSTRACCION_UTILIDADES_FAM` y `LEY243_ACOSO_VIOLENCIA_POLITICA`) no tienen equivalente directo en `obscd:classifications/dim_delitos.md`.

## Reglas obligatorias

1. Se codifican como `1:0` en [obs_delitos_a_obscd.md](/crosswalks/obs_delitos_a_obscd.md), preservando `3,759` casos en la cubeta explícita `1:0_SIN_EQUIVALENTE_OBSCD`.
2. Las familias de aborto y asistencia familiar se agrupan de forma determinista vía `N:1` hacia `GRUPO_DELITO:ABORTO` y `GRUPO_DELITO:DELITOS_CONTRA_LOS_DEBERES_DE_ASISTENCIA_FAMILIAR` sin pesos `1:N`.

Fuente institucional de referencia[^obs_portal].
