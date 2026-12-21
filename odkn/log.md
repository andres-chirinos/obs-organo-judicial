# Bitácora del paquete ODKN (`obs-organo-judicial`)

## 2026-12-21

- Generación inicial determinista del paquete ODKN v0.4 / OKF v0.3 a partir del corte verificado `2026-12-21T02:52:43Z`.
- Empaquetado Plane 0 de 34 CSV UTF-8 sin BOM/LF (15 datasets Tier 1+2, 11 clasificaciones controladas, 8 crosswalks XKOS), 3 Frictionless `datapackage.yaml`, 34 esquemas `*.schema.json` y 4 contratos Bitol ODCS `3.0.2`.
- Publicación de 4 cómputos auditables DuckDB read-only, 15 variables Contract-First con `schema-index`, 7 conceptos SKOS bilingües, 5 métricas y 10 reglas normativas.
- Generación de descriptores Layer 2 (`.odkn/access/` v0.4), políticas Layer 3 (`.odkn/policy/` v0.3, `L0`, `TLP:CLEAR`, `authoritative: false`) y perfiles de deriva `.odkn/drift/`.
