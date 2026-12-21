---
type: Dataset
title: Microdatos Agrupados de Feminicidios — API st/v1 (2013-2024)
description: Conjunto histórico de 482 filas agrupadas (1,183 casos) extraído de /wp-json/st/v1/obtener-dataset preservando etiquetas crudas y marcando explícitamente 21 filas en cuarentena 1:0 sin descartes silenciosos.
status: draft
tags:
- dataset
- tier1
- feminicidio
- microdatos
- cuarentena-1-0
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_st_dataset
  title: API REST Observatorio OJ — st/v1/obtener-dataset
  resource: https://obs.organojudicial.gob.bo/wp-json/st/v1/obtener-dataset
  author: org:organo-judicial-bo
- id: obs_st_campos
  title: API REST Observatorio OJ — st/v1/obtener-campos
  resource: https://obs.organojudicial.gob.bo/wp-json/st/v1/obtener-campos
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2013-01-01'
      end: '2024-03-31'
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
  - path: /datasets/feminicidios_microdatos_st.schema.json
    standard: tableschema/2.0
    sha256: 0f3d36b02308ee6cae6a10c0cb789bcdc820d0d88efaa1a092a27ae660d4c618
  - path: /datasets/feminicidios_microdatos_st.odcs.yaml
    standard: odcs/3.0.2
    sha256: 83c5590c63f6ab27c6376378da46c92aea84686a52727533814b4046486351a6
  distributions:
  - path: /datasets/data/feminicidios_microdatos_st.csv
    media_type: text/csv
    format: csv
    byte_size: 70690
    sha256: fda85e87e1401b09381228664925296321134cd8161ba37161f41a752ec4f385
  lineage:
  - ref: https://obs.organojudicial.gob.bo/wp-json/st/v1/obtener-dataset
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
  - predicate: skos:related
    path: /concepts/feminicidio.md
  - predicate: skos:related
    path: /rules/regla_calidad_feminicidios_st.md
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /datasets/concurso_sentencias.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
---

# Microdatos Agrupados de Feminicidios — API st/v1 (2013-2024)

- **Nivel:** Tier 1
- **Filas verificadas:** `482`
- **Distribución CSV:** `/datasets/data/feminicidios_microdatos_st.csv` (`70690` bytes)

## Descripción y alcance

Preserva integralmente las 482 filas agrupadas (`sum(cantidad) = 1,183`) devueltas por el endpoint `st/v1`[^obs_st_dataset][^obs_st_campos], con cero filas eliminadas. Las 21 filas afectadas por desplazamientos de columna en origen (13 departamentos desplazados en 2024, 7 municipios numéricos en 2013 y 1 localidad sin código INE) quedan etiquetadas con `es_registro_cuarentena = true` y documentadas en [regla_calidad_feminicidios_st.md](/rules/regla_calidad_feminicidios_st.md).
