---
type: Rule
title: 'Regla: Expansión Taxonómica de Delitos Ley N° 348 (2013-2025 vs 2026)'
description: 'Documenta la armonización longitudinal determinista 2026 -> 2013-2025 (29 filas: 18 1:1, 5 N:1 y 6 1:0) entre 19 delitos base y 24 activos en 2026 sin pesos 1:N.'
status: draft
tags:
- rule
- ley-348
- deriva-esquema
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
    path: /crosswalks/obs_ley348_2013_2025_a_2026.md
  - predicate: skos:related
    path: /datasets/delitos_ley348.md
---

# Regla: Expansión Taxonómica de Delitos Ley N° 348 (2013-2025 vs 2026)

Entre `2013–2025` el tablero de delitos Ley N° 348 reporta 19 delitos nombrados (`esquema_taxonomico = ley348_2013_2025`), mientras que a partir de `2026` (`ley348_2026`) los gráficos activos se amplían a 24 delitos y la planilla maestra `3359_2026-3.xlsx` abarca 29 códigos: `14` delitos continuos, `4` códigos heredados con 0 casos omitidos de los gráficos 2026 (`ABUSO_DESHONESTO`, `ESTERILIZACION_FORZADA`, `PADECIMIENTOS_SEXUALES`, `VIOLENCIA_LABORAL`), `5` subtipos de Aborto (`DEL348_ABORTO` y sus 4 subtipos específicos `CULPOSO`, `FORZADO`, `PRETERINTENCIONAL`, `LESION_MUERTE`) y `6` delitos nuevos (`ABANDONO_FAMILIAR`, `ABANDONO_MUJER_EMBARAZADA`, `ABUSO_OBSTETRICO`, `CORRUPCION_MAYORES`, `CORRUPCION_NNA`, `INCUMPLIMIENTO_ASISTENCIA`).

## Reglas obligatorias

1. No se inventan pesos `1:N` hacia adelante: [obs_ley348_2013_2025_a_2026.md](/crosswalks/obs_ley348_2013_2025_a_2026.md) modela la dirección determinista `2026 -> 2013-2025` con `29` filas (`18 1:1`, `5 N:1`, `6 1:0`).
2. Los `5` subtipos de Aborto de 2026 se agregan determinísticamente vía `N:1` hacia `DEL348_ABORTO`, y los `6` delitos nuevos sin base 2013-2025 se marcan explícitamente como `1:0`.
3. Los `4` delitos heredados con 0 casos conservan `1:1` con intervalo de gráfico cerrado `[2013-01-01, 2026-01-01)`.

Fuente institucional de referencia[^obs_portal].
