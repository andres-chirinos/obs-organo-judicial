---
okf_version: '0.3'
title: Observatorio de Justicia y Género — Órgano Judicial de Bolivia (ODKN)
description: Paquete de conocimiento abierto ODKN v0.4 / OKF v0.3 con 15 conjuntos de datos (Tier 1 estadístico + Tier 2 jurídico y directorio), 11 clasificaciones controladas, 8 crosswalks XKOS hacia INE-DPA y OBSCD y 4 cómputos verificados en DuckDB.
license: CC-BY-4.0
status: draft
generated:
  by: antigravity/obs-oj-odkn-builder-0.1
  at: '2026-12-21T02:52:43Z'
x-odkn:
  base_uri: https://andres-chirinos.github.io/obs-organo-judicial/odkn/
  tlp_ceiling: TLP:CLEAR
  trust_policy: gradual
  type_map:
    Classification: data
    Crosswalk: data
  prefixes:
    dct: http://purl.org/dc/terms/
    dcat: http://www.w3.org/ns/dcat#
    skos: http://www.w3.org/2004/02/skos/core#
    prov: http://www.w3.org/ns/prov#
    qudt: http://qudt.org/vocab/unit/
    schema: https://schema.org/
    wd: https://www.wikidata.org/wiki/
    iccs: https://unstats.un.org/unsd/classifications/Econ/iccs/
    icd10: https://icd.who.int/browse10/2019/en#
    ine-dpa: https://datos.bo/bundles/ine-dpa/
    obscd: https://andres-chirinos.github.io/obscd/odkn/
    obs-oj: https://andres-chirinos.github.io/obs-organo-judicial/odkn/
---

# Observatorio de Justicia y Género — Órgano Judicial de Bolivia (ODKN)

Paquete reproducible ODKN v0.4 / OKF v0.3 derivado de `https://obs.organojudicial.gob.bo/` (Órgano Judicial de Bolivia — Comité de Género), diseñado para interoperar con el DataMesh boliviano (`datos-bo/ine-dpa` y `andres-chirinos/obscd`).

## Navegación del paquete

- [Conjuntos de datos (`datasets/`, 15)](./datasets/index.md)
- [Clasificaciones controladas (`classifications/`, 11)](./classifications/index.md)
- [Correspondencias XKOS (`crosswalks/`, 8)](./crosswalks/index.md)
- [Variables compartidas Contract-First (`variables/`, 15)](./variables/index.md)
- [Conceptos SKOS (`concepts/`, 7)](./concepts/index.md)
- [Métricas del Observatorio (`metrics/`, 5)](./metrics/index.md)
- [Cómputos auditables DuckDB (`computations/`, 4)](./computations/index.md)
- [Reglas de calidad y gobernanza (`rules/`, 10)](./rules/index.md)
- [Bitácora de cambios (`log.md`)](./log.md)
