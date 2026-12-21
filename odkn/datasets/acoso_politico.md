---
type: Dataset
title: Acoso y Violencia Política hacia las Mujeres — ACOBOL, OEP y MP (2016-2026)
description: Serie normalizada de denuncias de acoso y violencia política (Ley N° 243) reportadas por ACOBOL (2018-2024), Órgano Electoral Plurinacional (2016-2024) y Ministerio Público (2025-2026) por departamento, cargo y causa.
status: draft
tags:
- dataset
- tier1
- acoso-politico
- ley-243
- bolivia
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_acoso_page
  title: Observatorio OJ — Tablero Acoso y Violencia Política
  resource: https://obs.organojudicial.gob.bo/indicadores-acoso-politico/
  author: org:organo-judicial-bo
- id: obs_acobol_xlsx
  title: Planilla ACOBOL-ACOSO-POLITICO-OBSERVATORIO.xlsx
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2025/04/ACOBOL-ACOSO-POLITICO-OBSERVATORIO.xlsx
  author: org:organo-judicial-bo
- id: obs_oep_xlsx
  title: Planilla OEP-VIOLENCIA-POLITICA-1.xlsx
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2025/04/OEP-VIOLENCIA-POLITICA-1.xlsx
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2016-01-01'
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
  - path: /datasets/acoso_politico.schema.json
    standard: tableschema/2.0
    sha256: 77249f0a891f14978f6ea69b8977fa14ddc8e6812e78d18451155cc7ce06a709
  distributions:
  - path: /datasets/data/acoso_politico.csv
    media_type: text/csv
    format: csv
    byte_size: 20805
    sha256: 8ec36dd9312a3bdf051e59f0631c997c07fc8245010cd51c0ae3ce72d388cc00
  lineage:
  - ref: https://obs.organojudicial.gob.bo/indicadores-acoso-politico/
    relation: prov:wasDerivedFrom
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  - path: /classifications/cargos_autoridad_electa.md
    relation: prov:used
  - path: /classifications/causas_acoso_politico.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:departamentos
  - predicate: skos:related
    path: /concepts/acoso_politico.md
  - predicate: skos:related
    path: /rules/delitos_sin_equivalente_obscd.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
  - predicate: skos:related
    path: /datasets/publicaciones_dlp.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
---

# Acoso y Violencia Política hacia las Mujeres — ACOBOL, OEP y MP (2016-2026)

- **Nivel:** Tier 1
- **Filas verificadas:** `298`
- **Distribución CSV:** `/datasets/data/acoso_politico.csv` (`20805` bytes)

## Descripción y alcance

Reúne 298 filas estructuradas distinguiendo explícitamente la columna `fuente_institucional` (`ACOBOL` 2018–2024: `838` casos totales y `721` en desagregación departamental 2019–2024; `OEP` 2016–2024: `346` casos totales y departamentales, con `cargo_denunciante` 2018–2024; `Ministerio Público` 2025–2026: `253` casos departamentales) sin mezclar universos institucionales[^obs_acoso_page][^obs_acobol_xlsx][^obs_oep_xlsx].
