---
type: Dataset
title: Niñas, Niños y Adolescentes Huérfanos por Feminicidio (2020-2026)
description: Registro estadístico de víctimas secundarias (hijas e hijos huérfanos por feminicidio) por año, rango etario y sexo acumulado publicado en el Observatorio de Justicia y Género (2020-Julio 2026).
status: draft
tags:
- dataset
- tier1
- feminicidio
- huerfanos
- victimas-secundarias
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_huerf_page
  title: Observatorio OJ — Sección Huérfanos por Feminicidio
  resource: https://obs.organojudicial.gob.bo/denuncias-de-feminicidio/
  author: org:organo-judicial-bo
- id: obs_huerf_xlsx
  title: Planilla huerfanos_feminicidio_bolivia_2020_2026.xlsx
  resource: https://obs.organojudicial.gob.bo/wp-content/uploads/2026/11/huerfanos_feminicidio_bolivia_2020_2026.xlsx
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2020-01-01'
      end: '2026-07-31'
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
  - path: /datasets/huerfanos_feminicidio.schema.json
    standard: tableschema/2.0
    sha256: a84791c526c1f99c91a2857dd79fd2c0ce67520ccfda2524cb2e32a6c156d859
  distributions:
  - path: /datasets/data/huerfanos_feminicidio.csv
    media_type: text/csv
    format: csv
    byte_size: 1556
    sha256: bf83a7757dddba128b1cc68537e6174807a70d9aab609c45f1e13d6e3eeebc0e
  lineage:
  - ref: https://obs.organojudicial.gob.bo/denuncias-de-feminicidio/
    relation: prov:wasDerivedFrom
  - path: /classifications/rangos_etarios.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/feminicidio.md
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /datasets/directorio_atencion.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
---

# Niñas, Niños y Adolescentes Huérfanos por Feminicidio (2020-2026)

- **Nivel:** Tier 1
- **Filas verificadas:** `17`
- **Distribución CSV:** `/datasets/data/huerfanos_feminicidio.csv` (`1556` bytes)

## Descripción y alcance

Recoge las cifras de víctimas secundarias por feminicidio publicadas en el Observatorio (`total_anual`: `559` entre 2020 y 2026; `rango_etario` 2026: `67` según `wdtable_50`; `sexo_acumulado` 2020–Julio 2026: `536` armonizado a `SEXO:F`, `SEXO:M` y `SEXO:U`)[^obs_huerf_page][^obs_huerf_xlsx].
