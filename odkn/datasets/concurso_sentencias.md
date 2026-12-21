---
type: Dataset
title: Concurso Nacional de Sentencias con Perspectiva de Género (38 Resoluciones)
description: Registro estructurado de las 38 sentencias premiadas en el Concurso Nacional de Sentencias con Perspectiva de Género (2017-2026), incluyendo hechos, análisis, decisión resumida, materia jurídica y enlaces directos a PDF.
status: draft
tags:
- dataset
- tier2
- concurso-sentencias
- jurisprudencia
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_sent_api
  title: API REST Observatorio OJ — cont/v1/contents-sentencias
  resource: https://obs.organojudicial.gob.bo/wp-json/cont/v1/contents-sentencias
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2017-01-01'
      end: '2026-09-01'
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
  - path: /datasets/concurso_sentencias.schema.json
    standard: tableschema/2.0
    sha256: 316ba83805fbeed89668003b9a6ca2ed4b1e5294f8d20a1ec57372866fdeb441
  distributions:
  - path: /datasets/data/concurso_sentencias.csv
    media_type: text/csv
    format: csv
    byte_size: 289460
    sha256: e69816072156ba7c997622c976ad96e87a3dbfc099a9e6d38a58fa8845c2bcaf
  lineage:
  - ref: https://obs.organojudicial.gob.bo/wp-json/cont/v1/contents-sentencias
    relation: prov:wasDerivedFrom
  - path: /classifications/materias_juridicas.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/jurisprudencia_perspectiva_genero.md
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /datasets/feminicidios_microdatos_st.md
  - predicate: skos:related
    path: /datasets/delitos_ley348.md
  - predicate: skos:related
    path: /datasets/infanticidios.md
  - predicate: skos:related
    path: /datasets/capacitaciones_eje.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
---

# Concurso Nacional de Sentencias con Perspectiva de Género (38 Resoluciones)

- **Nivel:** Tier 2
- **Filas verificadas:** `38`
- **Distribución CSV:** `/datasets/data/concurso_sentencias.csv` (`289460` bytes)

## Descripción y alcance

Compila las 38 fichas premiadas del Concurso Nacional de Sentencias con Perspectiva de Género extraídas desde `cont/v1/contents-sentencias` y `get-content-sentencia`, con 37 enlaces directos a PDF y clasificación en [materias_juridicas.md](/classifications/materias_juridicas.md)[^obs_sent_api].
