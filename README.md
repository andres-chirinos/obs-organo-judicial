# `obs-organo-judicial` — Observatorio de Justicia y Género (ODKN v0.4 / OKF v0.3)

Extractor reproducible, conciliador híbrido y generador de paquete de conocimiento abierto (**ODKN v0.4 / OKF v0.3**) para el **Observatorio de Justicia y Género del Órgano Judicial de Bolivia** (`https://obs.organojudicial.gob.bo/`).

Este repositorio sigue el patrón de producción de [`andres-chirinos/obscd`](https://github.com/andres-chirinos/obscd) e interopera directamente con el DataMesh boliviano ([`datos-bo/ine-dpa`](https://github.com/andres-chirinos/datos-bo) y `obscd`) mediante correspondencias XKOS deterministas (`1:1`, `N:1` y `1:0` explícito) y cuatro cómputos auditables en **DuckDB**.

---

## Arquitectura del flujo de datos

```text
obs.organojudicial.gob.bo  (HTTP secuencial cortés: concurrency=1, 0.3–0.5s delay, caché + SHA-256)
  ├── Tier 1: wp/v2/media (.xlsx/.csv) + 8 tableros activos (wpDataCharts/wpDataTables) + API st/v1
  └── Tier 2: Biblioteca Jurídica (1,250) + Sentencias (38) + Jurisprudencia TSJ/TCP (1,238) + DLP (228) + Directorio (132)
        │
        ▼  uv run obs-oj extract
data/raw/ (snapshot inmutable + manifest.json) & data/reference/ (ine-dpa + obscd con SHA fijado)
        │
        ▼  uv run obs-oj transform
data/processed/ (34 CSV UTF-8 sin BOM/LF + 34 espejos Parquet + reconciliation_report.json)
        │
        ▼  uv run obs-oj build-odkn   [100% offline y determinista bit-a-bit]
odkn/ (paquete ODKN v0.4 / OKF v0.3 autocontenido < 5 MiB y < 300 archivos)
  ├── Plane 0: 34 CSV empaquetados + 3 datapackage.yaml + 34 *.schema.json + 4 Bitol ODCS (3.0.2)
  ├── Layer 1: index.md, log.md, .gitattributes, 15 Datasets, 11 Classifications, 8 Crosswalks,
  │            15 Variables (+ odkn schema-index), 7 Concepts SKOS, 5 Metrics, 10 Rules, 4 Computations
  ├── Layer 2: .odkn/access/<concept_id>.access.json (schema_version: "0.4", tabular-descriptor)
  ├── Layer 3: .odkn/policy/<concept_id>.policy.json (schema_version: "0.3", L0, TLP:CLEAR, authoritative: false)
  └── Profiling: .odkn/drift/ (odkn profile determinista)
```

---

## Uso del CLI (`obs-oj`)

Requisitos: Python `>= 3.12` y [`uv`](https://docs.astral.sh/uv/).

```bash
# 1. Extracción secuencial (Tier 1 + Tier 2 + referencias ine-dpa / obscd)
uv run obs-oj extract --raw-dir data/raw --ref-dir data/reference --delay 0.4

# 2. Transformación offline determinista (CSV + Parquet + reconciliación + clasificaciones + crosswalks)
uv run obs-oj transform --raw-dir data/raw --ref-dir data/reference --out-dir data/processed

# 3. Construcción del paquete ODKN v0.4 (Plane 0 + Layer 1/2/3 + schema-index + drift + validación)
uv run obs-oj build-odkn --processed-dir data/processed --raw-dir data/raw --ref-dir data/reference --odkn-dir odkn

# 4. Flujo completo desde snapshot en caché (sin acceso a red)
uv run obs-oj all --skip-extract
```

---

## Inventario del paquete `odkn/`

### 15 Conjuntos de datos (`odkn/datasets/`)

| Nivel | Dataset | Cobertura | Filas | Contratos Plane 0 |
|---|---|---|---:|---|
| Tier 1 | `feminicidios_series` | 2013–2026 | 934 | Frictionless + Bitol ODCS `3.0.2` |
| Tier 1 | `huerfanos_feminicidio` | 2020–2026 | 17 | Frictionless Table Schema `2.0` |
| Tier 1 | `feminicidios_microdatos_st` | 2013–2024 | 482 | Frictionless + Bitol ODCS `3.0.2` |
| Tier 1 | `delitos_ley348` | 2013–2026 | 2,710 | Frictionless + Bitol ODCS `3.0.2` |
| Tier 1 | `infanticidios` | 2014–2026 | 382 | Frictionless + Bitol ODCS `3.0.2` |
| Tier 1 | `acoso_politico` | 2016–2026 | 298 | Frictionless Table Schema `2.0` |
| Tier 1 | `trata_y_trafico` | 2026 | 45 | Frictionless Table Schema `2.0` |
| Tier 1 | `auditorias_juridicas` | 2021 | 20 | Frictionless Table Schema `2.0` |
| Tier 1 | `capacitaciones_eje` | 2016–2021 | 60 | Frictionless Table Schema `2.0` |
| Tier 1 | `personal_tcp` | 2022 | 28 | Frictionless Table Schema `2.0` |
| Tier 2 | `biblioteca_juridica` | 1993–2024 | 1,250 | Frictionless Table Schema `2.0` |
| Tier 2 | `concurso_sentencias` | 2017–2026 | 38 | Frictionless Table Schema `2.0` |
| Tier 2 | `jurisprudencia_tsj_tcp` | 2021–2026 | 1,238 | Frictionless Table Schema `2.0` |
| Tier 2 | `publicaciones_dlp` | Corte 2026 | 228 | Frictionless Table Schema `2.0` |
| Tier 2 | `directorio_atencion` | Corte 2026 | 132 | Frictionless Table Schema `2.0` |

> **Política de archivos PDF:** Los repositorios Tier 2 (`biblioteca_juridica`, `concurso_sentencias`, `jurisprudencia_tsj_tcp`, `publicaciones_dlp`) conservan exclusivamente URLs directas verificadas a los documentos PDF oficiales sin espejado binario local.

### 11 Clasificaciones controladas (`odkn/classifications/`)

Esquema uniforme `code,label,parent_code,valid_from,valid_to,notes` con intervalos semiabiertos `[valid_from, valid_to)`:

1. `delitos_genero` (43 códigos)
2. `estados_causa_judicial` (32 códigos)
3. `causas_muerte_violenta` (17 códigos; `skos:closeMatch` exploratorio hacia `icd10:X85-Y09`)
4. `relacion_agresor` (28 códigos)
5. `rangos_etarios` (34 códigos)
6. `cargos_autoridad_electa` (13 códigos)
7. `causas_acoso_politico` (10 códigos)
8. `instituciones_judiciales` (19 códigos)
9. `cargos_tcp` (14 códigos)
10. `materias_juridicas` (35 códigos)
11. `sistemas_ddhh` (15 códigos)

### 8 Correspondencias XKOS (`odkn/crosswalks/`)

Política estricta conservadora: únicamente cardinalidades deterministas `1:1`, `N:1` y `1:0` (cero pesos `1:N` inventados), con referencias explícitas a `odkn/rules/*.md`:

1. `obs_departamentos_a_ine_dpa` (29 filas: `21 N:1`, `8 1:0` → `ine-dpa:departamentos`)
2. `obs_municipios_a_ine_dpa` (138 filas: `100 1:1`, `23 N:1`, `15 1:0` → `ine-dpa:municipios`)
3. `obs_delitos_a_obscd` (37 filas: `19 1:1`, `8 N:1`, `10 1:0` → `obscd:classifications/dim_delitos.md`)
4. `obs_ley348_2013_2025_a_2026` (29 filas: `18 1:1`, `5 N:1`, `6 1:0`, armonización longitudinal determinista 2026 → 2013–2025)
5. `obs_relacion_agresor_a_obscd` (24 filas: `5 1:1`, `17 N:1`, `2 1:0` → `obscd:classifications/dim_demografia.md` `REL:*`)
6. `obs_edad_a_obscd` (31 filas: `21 N:1`, `10 1:0` → `obscd:classifications/dim_demografia.md` `EDAD:*`)
7. `obs_estados_causa_canonico` (50 filas: `11 1:1`, `39 N:1` → `estados_causa_judicial`)
8. `obs_causa_muerte_canonico` (38 filas: `7 1:1`, `31 N:1` → `causas_muerte_violenta`)

### 4 Cómputos auditables en DuckDB (`odkn/computations/`)

Consultas SQL de solo lectura (`WITH ... SELECT`) con lectura segura `all_varchar=true` para proteger ceros iniciales (`01`–`09`) y preservación explícita de filas `1:0`:

1. `reconciliar_feminicidios_ley348.md` — Reconciliación anual 2013–2026 (`fem_dash_nac = 1,423`, `fem_st_total = 1,183` con 21 filas en cuarentena, `ley348_total = 552,222` con `delta_ley348_nac = 0`, `infanticidios_nac = 574`, `trata_total = 1,279`).
2. `indicadores_por_departamento_ine_dpa.md` — Panel departamental INE-DPA (`01`–`09`, población Censo 2024 `11,312,620`) + filas explícitas `1:0_CUARENTENA_ST` (`13`) y `1:0_NACIONAL` (`1`).
3. `comparar_delitos_obs_vs_obscd.md` — Alineación estricta de delitos (`556,682` casos, incluidos `3,759` en `1:0_SIN_EQUIVALENTE_OBSCD`) y relación víctima-agresor (`463` casos, incluidos `5` de coautoría mixta en `1:0`).
4. `densidad_servicios_atencion_vs_denuncias.md` — Cruce del directorio Tier 2 (`132` puntos: `120` oficinas + `12` líneas gratuitas, reteniendo `oficina_id=109` como `1:0_NACIONAL`) frente a denuncias Tier 1 por departamento y población 2024.

---

## Calidad de datos, reparaciones y cuarentena `1:0`

- **Reparación de errores decimales-millar y truncamiento en Ley N° 348 (`reconciliation_report.json`):** 7 anomalías reparadas (`9.22 → 9,220` La Paz 2017, `691 → 6,910` Cochabamba 2017, `1.84 → 1,840` Chuquisaca 2018, `17 → 1,702` Beni 2020, `1.33 → 1,330` Oruro 2021, `2.54 → 2,540` Chuquisaca 2022 y `185 → 1,850` Bolivia Violación 2014), más 4 reconciliaciones de suma nacional y 6 correcciones `'1.178' → 1178` en capacitaciones EJE.
- **Tablas horizontales y encabezados repetidos:** Segmentación posicional de subtablas empaquetadas en `wdtable_25` (Infanticidios) y `wdtable_26`/`27` (Acoso Político) y desambiguación de `wdtable_28` (Auditorías Jurídicas).
- **Cuarentena `1:0` sin descartes silenciosos en `st/v1`:** Las 482 filas agrupadas (`1,183` casos) se preservan íntegramente; las 21 filas con columnas desplazadas (13 en `departamento_raw` de 2024, 7 en `municipio_raw` de 2013 y 1 localidad sin código INE) quedan marcadas con `es_registro_cuarentena = true` y documentadas en `odkn/rules/regla_calidad_feminicidios_st.md`.
- **Exclusiones editoriales:** Se excluyen 11 páginas rotas o de prueba, 3,718 entradas de noticias y 17 entradas promocionales externas ajenas al Observatorio; se sanean bloques promocionales inyectados, caracteres invisibles y prefijos de fórmula.

---

## Validación, empaquetado y MCP

```bash
# Validación estricta OKF v0.3 (0 errors, 0 warnings)
uv run python scripts/validate_okf.py --strict odkn

# Validación estricta ODKN v0.5 + crosswalks XKOS (salida: [])
uv run odkn validate --check-crosswalk --strict --json odkn

# Verificación de deriva en índice de variables Contract-First
uv run odkn schema-index --check odkn

# Empaquetado y verificación integral .tar.gz
uv run odkn pack odkn -o /tmp/obs-organo-judicial-odkn.tar.gz
uv run odkn verify --all --min-trust discovery --no-default-trust-config /tmp/obs-organo-judicial-odkn.tar.gz

# Servidor MCP por stdio (protocolo NDJSON JSON-RPC 2.0)
uv run odkn mcp serve --bundle odkn --min-trust discovery --no-default-trust-config

# Suite de pruebas unitarias y linter
uv run pytest tests/unit -v
uv run ruff check src tests/unit
```

---

## Registro en `andres-chirinos/datos-bo/bundles.yaml`

Bloque listo para incorporar en `bundles.yaml` (`schema_version: 1`):

```yaml
  - id: obs-organo-judicial
    title: Observatorio de Justicia y Género — Órgano Judicial de Bolivia (ODKN)
    repo: https://github.com/andres-chirinos/obs-organo-judicial.git
    sha: "<PINNED_40_HEX_COMMIT_SHA>"
    subpath: odkn
    status: active
    max_size_mb: 50
    attributions:
      - name: Órgano Judicial de Bolivia — Comité de Género
        role: publisher
        uri: https://obs.organojudicial.gob.bo/
      - name: Andres Chirinos
        role: curator
        uri: https://github.com/andres-chirinos/obs-organo-judicial
    notes: >-
      Paquete ODKN v0.4 / OKF v0.3 del Observatorio de Justicia y Género del Órgano Judicial
      de Bolivia (15 datasets Tier 1+2, 11 clasificaciones controladas, 8 crosswalks XKOS
      a ine-dpa y obscd, 4 cómputos DuckDB verificados; base_uri:
      https://andres-chirinos.github.io/obs-organo-judicial/odkn/).
```

---

## Licencia y atribución

- **Licencia del paquete curado:** [Creative Commons Attribution 4.0 International (`CC-BY-4.0`)](https://creativecommons.org/licenses/by/4.0/).
- **Atribución de fuente primaria:** **Órgano Judicial de Bolivia — Comité de Género** (*Observatorio de Justicia y Género*, `https://obs.organojudicial.gob.bo/`), incluyendo registros administrativos del Ministerio Público, Policía Boliviana (FELCV), Consejo de la Magistratura, Escuela de Jueces del Estado, TSJ, TCP, ACOBOL y OEP/TSE.
- **Estado del paquete:** `status: draft`, `TLP:CLEAR`, `access_tier_hint: L0`, `authoritative: false` y cero entradas `verified[]` generadas automáticamente.

---

## Explorador web (`dashboard/`)

El repositorio incluye un sitio web estático construido con **Astro 5** y **Observable JS** (`@observablehq/plot`, `@observablehq/inputs`, `d3`), con diseño editorial minimalista y operación 100 % local (sin dependencias ni CDN externos). El script de sincronización (`dashboard/scripts/sync-data.mjs`) lee `odkn/` y `data/` en modo **solo lectura** y genera `dashboard/public/data/` y `dashboard/dist/`.

- **Resumen (`/`):** Indicadores principales, evolución anual `2013–2026`, mapa de Bolivia, ranking departamental y acceso directo a las tablas temáticas.
- **Indicadores (`/indicadores/`):** Feminicidios, huérfanos, violencia de género (Ley N° 348), infanticidios, acoso político, trata y tráfico, auditorías, capacitaciones y personal del Tribunal Constitucional.
- **Territorio (`/territorio/`):** Mapa y directorio interactivo de las 132 oficinas y líneas de atención, trayectorias departamentales, cobertura por población y distribución municipal.
- **Documentos (`/repositorios/`):** Catálogo consultable de Biblioteca Jurídica, Jurisprudencia (TSJ/TCP), Publicaciones y Sentencias premiadas con enlaces oficiales.
- **Datos (`/datos/`):** Explorador tabular de los 15 conjuntos de datos temáticos con búsqueda, filtros por columna, gráficos automáticos y descarga en CSV.
- **Búsqueda (`Ctrl+K` / `Cmd+K`):** Acceso rápido a secciones y tablas desde la barra superior.

```bash
# Instalar dependencias del sitio web (requiere Node.js >= 20)
npm --prefix dashboard install

# Sincronizar datos y compilar el sitio estático
npm --prefix dashboard run build

# Servir localmente el sitio compilado en http://127.0.0.1:4321/
uv run obs-oj serve-explorer

# Ejecutar la verificación E2E con Playwright
/opt/pyenv/shims/python3 dashboard/tests/test_explorer_minimal.py
```
