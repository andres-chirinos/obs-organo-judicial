---
type: Dataset
title: Indicadores de Infanticidios en Bolivia (2014-2026)
description: Serie normalizada y segmentada de infanticidios (Art. 258 del Código Penal, modificado por la Ley N° 548 — Código Niña, Niño y Adolescente; 2014-2026) por año, departamento INE-DPA, estado procesal, causa de muerte, rango etario pediátrico, relación con el agresor y signos de violencia sexual.
status: draft
tags:
- dataset
- tier1
- infanticidio
- ley-548
- ninez
- bolivia
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_inf_page
  title: Observatorio OJ — Tablero Indicadores de Infanticidio
  resource: https://obs.organojudicial.gob.bo/indicadores-infanticidio/
  author: org:organo-judicial-bo
- id: obs_inf_xlsx
  title: Planilla INFANTICIDIO-OBSERVATORIO-COMITE.xlsx
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2025/04/INFANTICIDIO-OBSERVATORIO-COMITE.xlsx
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2014-01-01'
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
  - path: /datasets/infanticidios.schema.json
    standard: tableschema/2.0
    sha256: 544f51331ba5107bc7870a8c553f50444f8b1a54641660dd020187a2073ba2cb
  - path: /datasets/infanticidios.odcs.yaml
    standard: odcs/3.0.2
    sha256: 9b9aa4e0656c069b8463903083b4e6809290a738bc4c7b37d6150d351175c038
  distributions:
  - path: /datasets/data/infanticidios.csv
    media_type: text/csv
    format: csv
    byte_size: 22945
    sha256: 16e2a8ad7a07446d87d8d97f846eaa7f3dfe4a820ea2243160d505d323bc0477
  lineage:
  - ref: https://obs.organojudicial.gob.bo/indicadores-infanticidio/
    relation: prov:wasDerivedFrom
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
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
    path: /concepts/infanticidio.md
  - predicate: skos:related
    path: /rules/reparacion_decimales_y_tablas_horizontales.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
  - predicate: skos:related
    path: /datasets/concurso_sentencias.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
---

# Indicadores de Infanticidios en Bolivia (2014-2026)

- **Nivel:** Tier 1
- **Filas verificadas:** `382`
- **Distribución CSV:** `/datasets/data/infanticidios.csv` (`22945` bytes)

## Descripción y alcance

Integra 382 observaciones desagregadas desde las tablas horizontales segmentadas (`wdtable_25` y `wdtable_7`) y gráficos del tablero oficial en el marco del Art. 258 del Código Penal (modificado por la Ley N° 548 — Código Niña, Niño y Adolescente; `total_nacional`: `574` casos entre 2014 y 2026; `departamento`: `567`; `estado_causa`: `561`; desgloses detallados 2024–2026: `83` casos)[^obs_inf_page][^obs_inf_xlsx].
