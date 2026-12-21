---
type: Dataset
title: Índice de Jurisprudencia TSJ y TCP con Perspectiva de Género (1,238 PDFs)
description: Metadatos estructurados de 1,238 resoluciones únicas (105 TSJ y 1,133 TCP, 2021-2026) indexadas por institución, departamento INE-DPA, año, sala y URL PDF.
status: draft
tags:
- dataset
- tier2
- jurisprudencia
- tsj
- tcp
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_jur_page
  title: Observatorio OJ — Repositorio Jurisprudencia TSJ/TCP
  resource: https://obs.organojudicial.gob.bo/jurisprudencia-2/
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2021-01-01'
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
  - path: /datasets/jurisprudencia_tsj_tcp.schema.json
    standard: tableschema/2.0
    sha256: 63c34d77319d2541e7f35cfd51d4ce3e7003f3f4939e678fdcbd1f64d6ef7ecb
  distributions:
  - path: /datasets/data/jurisprudencia_tsj_tcp.csv
    media_type: text/csv
    format: csv
    byte_size: 308887
    sha256: a3e390f0daf817c3e9783e55c707af56ce024c4102da666ef3bfc40b756c0b2a
  lineage:
  - ref: https://obs.organojudicial.gob.bo/jurisprudencia-2/
    relation: prov:wasDerivedFrom
  - path: /classifications/instituciones_judiciales.md
    relation: prov:used
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /concepts/jurisprudencia_perspectiva_genero.md
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /datasets/personal_tcp.md
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /datasets/feminicidios_microdatos_st.md
  - predicate: skos:related
    path: /datasets/delitos_ley348.md
  - predicate: skos:related
    path: /datasets/infanticidios.md
  - predicate: skos:related
    path: /datasets/trata_y_trafico.md
  - predicate: skos:related
    path: /datasets/auditorias_juridicas.md
  - predicate: skos:related
    path: /datasets/concurso_sentencias.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
---

# Índice de Jurisprudencia TSJ y TCP con Perspectiva de Género (1,238 PDFs)

- **Nivel:** Tier 2
- **Filas verificadas:** `1238`
- **Distribución CSV:** `/datasets/data/jurisprudencia_tsj_tcp.csv` (`308887` bytes)

## Descripción y alcance

Indexa 1,238 resoluciones únicas (`105` autos del Tribunal Supremo de Justicia y `1,133` sentencias del Tribunal Constitucional Plurinacional) extraídas de `/jurisprudencia-2/`, conservando URLs directas verificadas sin descargar binarios masivos[^obs_jur_page].
