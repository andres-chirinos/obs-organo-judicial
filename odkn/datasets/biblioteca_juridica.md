---
type: Dataset
title: Biblioteca Jurídica de Género y Derechos Humanos (1,250 Registros)
description: Catálogo estructurado de 1,250 normas, jurisprudencia, jurisprudencia relevante y recomendaciones internacionales con URLs directas verificadas a PDFs, clasificados por materia jurídica y sistema de derechos humanos.
status: draft
tags:
- dataset
- tier2
- biblioteca-juridica
- normativa
- ddhh
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_bj_api
  title: API REST Observatorio OJ — cont/v1/contents-bj
  resource: https://obs.organojudicial.gob.bo/wp-json/cont/v1/contents-bj
  author: org:organo-judicial-bo
- id: obs_gral_api
  title: API REST Observatorio OJ — gral/v1/get-parametros-from
  resource: https://obs.organojudicial.gob.bo/wp-json/gral/v1/get-parametros-from
  author: org:organo-judicial-bo
x-odkn:
  coverage:
    temporal:
      start: '1993-01-01'
      end: '2024-06-17'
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
  - path: /datasets/biblioteca_juridica.schema.json
    standard: tableschema/2.0
    sha256: 8ac8e087860d4ab7d854bbc814bcaeb2aaf885f3bfce1509f69868e5feb2214e
  distributions:
  - path: /datasets/data/biblioteca_juridica.csv
    media_type: text/csv
    format: csv
    byte_size: 1034598
    sha256: f89451ba574efa0e8e908b0f2b42c0921b60830b46f33bcb70f4fbd6afc49258
  lineage:
  - ref: https://obs.organojudicial.gob.bo/wp-json/cont/v1/contents-bj
    relation: prov:wasDerivedFrom
  - path: /classifications/materias_juridicas.md
    relation: prov:used
  - path: /classifications/sistemas_ddhh.md
    relation: prov:used
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/jurisprudencia_perspectiva_genero.md
  - predicate: skos:related
    path: /concepts/violencia_de_genero.md
  - predicate: skos:related
    path: /datasets/delitos_ley348.md
  - predicate: skos:related
    path: /datasets/feminicidios_series.md
  - predicate: skos:related
    path: /datasets/huerfanos_feminicidio.md
  - predicate: skos:related
    path: /datasets/infanticidios.md
  - predicate: skos:related
    path: /datasets/acoso_politico.md
  - predicate: skos:related
    path: /datasets/trata_y_trafico.md
  - predicate: skos:related
    path: /datasets/capacitaciones_eje.md
  - predicate: skos:related
    path: /datasets/concurso_sentencias.md
  - predicate: skos:related
    path: /datasets/jurisprudencia_tsj_tcp.md
  - predicate: skos:related
    path: /datasets/publicaciones_dlp.md
---

# Biblioteca Jurídica de Género y Derechos Humanos (1,250 Registros)

- **Nivel:** Tier 2
- **Filas verificadas:** `1250`
- **Distribución CSV:** `/datasets/data/biblioteca_juridica.csv` (`1034598` bytes)

## Descripción y alcance

Indexa los 1,250 registros de las cuatro colecciones de la Biblioteca Jurídica (`normas`: `439`, `jurisprudencia`: `690`, `jurisprudencia_relevante`: `51`, `recomendaciones`: `70`), cubriendo el marco normativo y jurisprudencial de la Ley N° 348, Ley N° 548, Ley N° 263 y Ley N° 243, con `1,191` enlaces directos a documentos PDF sin espejado binario local[^obs_bj_api][^obs_gral_api].
