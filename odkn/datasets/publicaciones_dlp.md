---
type: Dataset
title: Catálogo de Publicaciones del Observatorio — Document Library Pro (228 Documentos)
description: Inventario curado y saneado de 228 publicaciones institucionales (protocolos, guías, boletines e investigaciones) con categorías NFC y URLs directas de descarga.
status: draft
tags:
- dataset
- tier2
- publicaciones
- document-library-pro
- TLP:CLEAR
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
sources:
- id: obs_pub_page
  title: Observatorio OJ — Catálogo de Publicaciones
  resource: https://obs.organojudicial.gob.bo/publicaciones/
  author: org:organo-judicial-bo
- id: obs_pub_sitemap
  title: Sitemap XML dlp_document del Observatorio OJ
  resource: https://obs.organojudicial.gob.bo/wp-sitemap-posts-dlp_document-1.xml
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
  - path: /datasets/publicaciones_dlp.schema.json
    standard: tableschema/2.0
    sha256: c5a68b52d9227f0c3755df1fd427c531695a97f5f00e40d1f3571eb4fb64090e
  distributions:
  - path: /datasets/data/publicaciones_dlp.csv
    media_type: text/csv
    format: csv
    byte_size: 170193
    sha256: 2f001363e47af2af0f262112a893623d9a7ab1f399839756bb61d71fb8b7aa50
  lineage:
  - ref: https://obs.organojudicial.gob.bo/publicaciones/
    relation: prov:wasDerivedFrom
  relations:
  - predicate: dct:spatial
    ref: https://www.wikidata.org/wiki/Q750
  - predicate: skos:related
    path: /concepts/jurisprudencia_perspectiva_genero.md
  - predicate: skos:related
    path: /concepts/acceso_a_la_justicia.md
  - predicate: skos:related
    path: /datasets/capacitaciones_eje.md
  - predicate: skos:related
    path: /datasets/auditorias_juridicas.md
  - predicate: skos:related
    path: /datasets/acoso_politico.md
  - predicate: skos:related
    path: /datasets/personal_tcp.md
  - predicate: skos:related
    path: /datasets/biblioteca_juridica.md
---

# Catálogo de Publicaciones del Observatorio — Document Library Pro (228 Documentos)

- **Nivel:** Tier 2
- **Filas verificadas:** `228`
- **Distribución CSV:** `/datasets/data/publicaciones_dlp.csv` (`170193` bytes)

## Descripción y alcance

Reúne las 228 fichas activas del catálogo Document Library Pro en cuatro categorías normalizadas NFC, depurando bloques promocionales ajenos inyectados en el HTML de origen[^obs_pub_page][^obs_pub_sitemap].
