---
type: Dataset
title: Directorio Geolocalizado de Oficinas y Líneas de Atención a Víctimas (132 Registros)
description: Directorio nacional de 132 puntos de atención (120 oficinas físicas y 12 líneas gratuitas de FELCV, SEPDAVI, SEPDEP y Ministerio Público) con códigos INE-DPA y coordenadas WGS84 extraídas de 13 Ninja Tables.
status: draft
tags:
- dataset
- tier2
- directorio-atencion
- acceso-justicia
- geolocalizado
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_dir_portal
  title: Observatorio OJ — Directorio de Atención (13 Ninja Tables)
  resource: https://obs.organojudicial.gob.bo/
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '2026-12-21'
      end: '2026-12-21'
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
  - path: /datasets/directorio_atencion.schema.json
    standard: tableschema/2.0
    sha256: 8e09272682341cf56b2248f0f0081dd6faa9a492ba0cfa19fc45d365037205f0
  distributions:
  - path: /datasets/data/directorio_atencion.csv
    media_type: text/csv
    format: csv
    byte_size: 44871
    sha256: 70896b4587cdfe29f85d60cd0fa0e12234a960a5aa0c6df69f74ace1d9163422
  lineage:
  - ref: https://obs.organojudicial.gob.bo/
    relation: prov:wasDerivedFrom
  - path: /classifications/instituciones_judiciales.md
    relation: prov:used
  - path: /crosswalks/obs_departamentos_a_ine_dpa.md
    relation: prov:used
  - path: /crosswalks/obs_municipios_a_ine_dpa.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: dct:conformsTo
    ref: ine-dpa:municipios
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /rules/cobertura_territorial_nacional.md
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /datasets/huerfanos_feminicidio.md
  - predicate: skos:related
    path: /datasets/delitos_ley348.md
  - predicate: skos:related
    path: /datasets/infanticidios.md
  - predicate: skos:related
    path: /datasets/acoso_politico.md
  - predicate: skos:related
    path: /datasets/trata_y_trafico.md
  - predicate: skos:related
    path: /datasets/auditorias_juridicas.md
---

# Directorio Geolocalizado de Oficinas y Líneas de Atención a Víctimas (132 Registros)

- **Nivel:** Tier 2
- **Filas verificadas:** `132`
- **Distribución CSV:** `/datasets/data/directorio_atencion.csv` (`44871` bytes)

## Descripción y alcance

Consolida los 132 puntos de atención a víctimas publicados en 13 tablas Ninja Tables (`76` FELCV, `30` Ministerio Público, `18` SEPDEP y `8` SEPDAVI; `89` registros con coordenadas `lat`/`lon` WGS84 y `131` vinculados a `ine-dpa`, conservando `oficina_id=109` Nacional como `1:0`)[^obs_dir_portal].
