---
type: Dataset
title: Series Estadísticas de Feminicidios en Bolivia (2013-2026)
description: Series reconciliadas del tablero de denuncias de feminicidio del Observatorio de Justicia y Género por año, departamento, municipio, estado procesal, causa de muerte, rango etario y relación con el agresor (2013-2026).
status: draft
tags:
- dataset
- tier1
- feminicidio
- violencia-de-genero
- bolivia
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_fem_page
  title: Observatorio OJ — Tablero Denuncias de Feminicidio
  resource: https://obs.organojudicial.gob.bo/denuncias-de-feminicidio/
  author: org:organo-judicial-bo
- id: obs_fem_xlsx
  title: Planilla FEMINICIDIO-2026-DATASET.xlsx (wp/v2/media)
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2026/11/FEMINICIDIO-2026-DATASET.xlsx
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2013-01-01'
      end: '2026-11-30'
      accrual_periodicity: P1Y
    spatial_bbox:
    - -69.64
    - -22.9
    - -57.45
    - -9.67
  metadata:
  - path: /datasets/datapackage.yaml
    standard: datapackage/2.0
    sha256: a1e8c3bd7ca598dddc71948662c14a76d91d2b0f12c509b1f66fd0566bf175c6
  contracts:
  - path: /datasets/feminicidios_series.schema.json
    standard: tableschema/2.0
    sha256: 8dad5b62f671c93dbc950704cee2491e7f3659634b4d3886da43a7f1b7c59711
  - path: /datasets/feminicidios_series.odcs.yaml
    standard: odcs/3.0.2
    sha256: 1bf95f2e1c64017e493d7b20119eebdcc9224842fb06ce683aa1c6d4f535a3aa
  distributions:
  - path: /datasets/data/feminicidios_series.csv
    media_type: text/csv
    format: csv
    byte_size: 68210
    sha256: ceb404f9839adc1c3cd3f4636bd56428600ffaae4601eb7216095855173ec408
  lineage:
  - ref: https://obs.organojudicial.gob.bo/denuncias-de-feminicidio/
    relation: prov:wasDerivedFrom
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  - path: /crosswalks/obs_municipios_a_ine_dpa.md
    relation: prov:used
  - path: /crosswalks/obs_estados_causa_canonico.md
    relation: prov:used
  - path: /crosswalks/obs_causa_muerte_canonico.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /concepts/feminicidio.md
  - predicate: skos:related
    path: /concepts/violencia_de_genero.md
  - predicate: skos:related
    path: /datasets/feminicidios_microdatos_st.md
  - predicate: skos:related
    path: /datasets/huerfanos_feminicidio.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
  - predicate: skos:related
    path: /datasets/concurso_sentencias.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
  - predicate: skos:related
    path: /rules/atribucion_y_licencia_fuente.md
---

# Series Estadísticas de Feminicidios en Bolivia (2013-2026)

- **Nivel:** Tier 1
- **Filas verificadas:** `934`
- **Distribución CSV:** `/datasets/data/feminicidios_series.csv` (`68210` bytes)

## Descripción y alcance

Consolida las 7 dimensiones publicadas en el tablero oficial de denuncias de feminicidio del Órgano Judicial de Bolivia (`total_nacional`: `1,423` casos 2013–2026; `departamento`: `1,429` casos con actualización 2025 vía `wdtable_48` y 2026 vía `wpDataChart_339`; `estado_causa`, `municipio`, `causa_muerte`, `rango_etario` y `relacion_agresor`)[^obs_fem_page][^obs_fem_xlsx].

Mantiene la serie del tablero separada de los microdatos `st/v1` ([feminicidios_microdatos_st.md](/datasets/feminicidios_microdatos_st.md)) para evitar confusión entre cortes temporales y esquemas de registro.
