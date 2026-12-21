---
type: Rule
title: 'Regla: Calidad, Separación Temporal y Cuarentena 1:0 en Microdatos st/v1'
description: Documenta los desplazamientos de columna en st/v1/obtener-dataset (21 filas en cuarentena sobre 482 filas = 1,183 casos) con cero descartes silenciosos.
status: draft
tags:
- rule
- calidad-datos
- feminicidio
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
    path: /datasets/feminicidios_microdatos_st.md
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /crosswalks/obs_departamentos_a_ine_dpa.md
  - predicate: skos:related
    path: /crosswalks/obs_municipios_a_ine_dpa.md
---

# Regla: Calidad, Separación Temporal y Cuarentena 1:0 en Microdatos st/v1

El endpoint histórico `st/v1/obtener-dataset` (`2013`–inicios de `2024`, 482 filas agrupadas = `1,183` casos) presenta defectos de desplazamiento de columnas en origen:

1. **13 filas en 2024** contienen causas o móviles en `departamento_raw` (`Agresión sexual`: 2, `Celos`: 2, `Consumo de bebidas alcoholicas`: 4, vacío `OBS_RAW_EMPTY`: 2, `Se desconoce`: 3) → mapeadas `1:0` en `obs_departamentos_a_ine_dpa`.
2. **7 filas en 2013** contienen valores numéricos de hijos (`1`, `2`, `4`, `17`) en `municipio_raw` → mapeadas `1:0` en `obs_municipios_a_ine_dpa`.
3. **1 fila adicional** corresponde a una localidad sin código INE oficial.

Las 21 filas se preservan íntegras (`es_registro_cuarentena = true`, cero descartes) y el dataset `st/v1` se mantiene separado de `feminicidios_series` (`2013–2026`, `1,423` casos nacionales).

Fuente institucional de referencia[^obs_portal].
