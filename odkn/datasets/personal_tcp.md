---
type: Dataset
title: Composición por Sexo del Personal del Tribunal Constitucional Plurinacional (2022)
description: Distribución de 323 servidores públicos del TCP (152 mujeres y 171 varones) en 14 categorías de cargo en la gestión 2022 armonizadas a códigos demográficos OBSCD.
status: draft
tags:
- dataset
- tier1
- personal-tcp
- paridad-genero
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_tcp_page
  title: Observatorio OJ — Tablero Personal del TCP
  resource: https://obs.organojudicial.gob.bo/indicadores-personal-tcp-2025/
  author: org:organo-judicial-bo
- id: obs_tcp_xlsx
  title: Planilla DATASET-TCP.xlsx
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2025/05/DATASET-TCP.xlsx
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2022-01-01'
      end: '2022-12-31'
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
  - path: /datasets/personal_tcp.schema.json
    standard: tableschema/2.0
    sha256: fcb7cfd2390c7c901e8b26a8b8821114e5f2a991d83e14511b14026cd16a3ab5
  distributions:
  - path: /datasets/data/personal_tcp.csv
    media_type: text/csv
    format: csv
    byte_size: 2935
    sha256: dcd6b2a95fe471a67e4413077a1f61a91cdfa99d1a689698b341078475dfff6a
  lineage:
  - ref: https://obs.organojudicial.gob.bo/indicadores-personal-tcp-2025/
    relation: prov:wasDerivedFrom
  - path: /classifications/cargos_tcp.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /concepts/jurisprudencia_perspectiva_genero.md
  - predicate: skos:related
    path: /metrics/paridad_genero_personal_tcp.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
  - predicate: skos:related
    path: /datasets/publicaciones_dlp.md
---

# Composición por Sexo del Personal del Tribunal Constitucional Plurinacional (2022)

- **Nivel:** Tier 1
- **Filas verificadas:** `28`
- **Distribución CSV:** `/datasets/data/personal_tcp.csv` (`2935` bytes)

## Descripción y alcance

Contiene 28 filas (14 cargos × 2 sexos, `SEXO:F = 152` y `SEXO:M = 171`, total `323`) procedentes del tablero activo `/indicadores-personal-tcp-2025/` y la planilla `DATASET-TCP.xlsx`[^obs_tcp_page][^obs_tcp_xlsx]. Excluye explícitamente la página rota heredada `/indicadores-personal-tcp/`.
