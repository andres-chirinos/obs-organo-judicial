"""Layer 1 emitter for root bundle files, 15 Datasets, 11 Classifications & 8 Crosswalks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from obs_oj.odkn_builder.common import (
    BASE_URI,
    BOLIVIA_BBOX,
    BOLIVIA_WIKIDATA_URI,
    BUNDLE_LICENSE,
    BUNDLE_PREFIXES,
    BUNDLE_TYPE_MAP,
    GENERATOR_ACTOR,
    OBS_BASE_URL,
    OKF_VERSION,
    PUBLISHER_ACTOR,
    TLP_CLEAR,
    render_frontmatter_md,
    write_text_lf,
)
from obs_oj.odkn_builder.plane0 import Plane0Manifest

DATASET_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "feminicidios_series",
        "tier": "Tier 1",
        "title": "Series Estadísticas de Feminicidios en Bolivia (2013-2026)",
        "description": (
            "Series reconciliadas del tablero de denuncias de feminicidio del Observatorio "
            "de Justicia y Género por año, departamento, municipio, estado procesal, causa "
            "de muerte, rango etario y relación con el agresor (2013-2026)."
        ),
        "temporal": {"start": "2013-01-01", "end": "2026-11-30", "accrual_periodicity": "P1Y"},
        "tags": ["dataset", "tier1", "feminicidio", "violencia-de-genero", "bolivia", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_fem_page",
                "title": "Observatorio OJ — Tablero Denuncias de Feminicidio",
                "resource": f"{OBS_BASE_URL}/denuncias-de-feminicidio/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_fem_xlsx",
                "title": "Planilla FEMINICIDIO-2026-DATASET.xlsx (wp/v2/media)",
                "resource": (
                    f"{OBS_BASE_URL}/wp-content/uploads/2026/11/FEMINICIDIO-2026-DATASET.xlsx"
                ),
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/denuncias-de-feminicidio/",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_municipios_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_estados_causa_canonico.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_causa_muerte_canonico.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/concepts/feminicidio.md"},
            {"predicate": "skos:related", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_microdatos_st.md"},
            {"predicate": "skos:related", "path": "/datasets/huerfanos_feminicidio.md"},
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/rules/atribucion_y_licencia_fuente.md"},
        ],
        "body_summary": (
            "Consolida las 7 dimensiones publicadas en el tablero oficial de denuncias de "
            "feminicidio del Órgano Judicial de Bolivia (`total_nacional`: `1,423` casos "
            "2013–2026; `departamento`: `1,429` casos con actualización 2025 vía `wdtable_48` "
            "y 2026 vía `wpDataChart_339`; `estado_causa`, `municipio`, `causa_muerte`, "
            "`rango_etario` y `relacion_agresor`)[^obs_fem_page][^obs_fem_xlsx].\n\n"
            "Mantiene la serie del tablero separada de los microdatos `st/v1` "
            "([feminicidios_microdatos_st.md](/datasets/feminicidios_microdatos_st.md)) para "
            "evitar confusión entre cortes temporales y esquemas de registro."
        ),
    },
    {
        "slug": "huerfanos_feminicidio",
        "tier": "Tier 1",
        "title": "Niñas, Niños y Adolescentes Huérfanos por Feminicidio (2020-2026)",
        "description": (
            "Registro estadístico de víctimas secundarias (hijas e hijos huérfanos por "
            "feminicidio) por año, rango etario y sexo acumulado publicado en el Observatorio "
            "de Justicia y Género (2020-Julio 2026)."
        ),
        "temporal": {"start": "2020-01-01", "end": "2026-07-31", "accrual_periodicity": "P1Y"},
        "tags": ["dataset", "tier1", "feminicidio", "huerfanos", "victimas-secundarias", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_huerf_page",
                "title": "Observatorio OJ — Sección Huérfanos por Feminicidio",
                "resource": f"{OBS_BASE_URL}/denuncias-de-feminicidio/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_huerf_xlsx",
                "title": "Planilla huerfanos_feminicidio_bolivia_2020_2026.xlsx",
                "resource": (
                    f"{OBS_BASE_URL}/wp-content/uploads/2026/11/"
                    "huerfanos_feminicidio_bolivia_2020_2026.xlsx"
                ),
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/denuncias-de-feminicidio/",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/classifications/rangos_etarios.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/feminicidio.md"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
        ],
        "body_summary": (
            "Recoge las cifras de víctimas secundarias por feminicidio publicadas en el "
            "Observatorio (`total_anual`: `559` entre 2020 y 2026; `rango_etario` 2026: `67` "
            "según `wdtable_50`; `sexo_acumulado` 2020–Julio 2026: `536` armonizado a "
            "`SEXO:F`, `SEXO:M` y `SEXO:U`)[^obs_huerf_page][^obs_huerf_xlsx]."
        ),
    },
    {
        "slug": "feminicidios_microdatos_st",
        "tier": "Tier 1",
        "title": "Microdatos Agrupados de Feminicidios — API st/v1 (2013-2024)",
        "description": (
            "Conjunto histórico de 482 filas agrupadas (1,183 casos) extraído de "
            "/wp-json/st/v1/obtener-dataset preservando etiquetas crudas y marcando "
            "explícitamente 21 filas en cuarentena 1:0 sin descartes silenciosos."
        ),
        "temporal": {"start": "2013-01-01", "end": "2024-03-31"},
        "tags": ["dataset", "tier1", "feminicidio", "microdatos", "cuarentena-1-0", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_st_dataset",
                "title": "API REST Observatorio OJ — st/v1/obtener-dataset",
                "resource": f"{OBS_BASE_URL}/wp-json/st/v1/obtener-dataset",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_st_campos",
                "title": "API REST Observatorio OJ — st/v1/obtener-campos",
                "resource": f"{OBS_BASE_URL}/wp-json/st/v1/obtener-campos",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/wp-json/st/v1/obtener-dataset",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_municipios_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_estados_causa_canonico.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_causa_muerte_canonico.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/feminicidio.md"},
            {"predicate": "skos:related", "path": "/rules/regla_calidad_feminicidios_st.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
        ],
        "body_summary": (
            "Preserva integralmente las 482 filas agrupadas (`sum(cantidad) = 1,183`) "
            "devueltas por el endpoint `st/v1`[^obs_st_dataset][^obs_st_campos], con cero "
            "filas eliminadas. Las 21 filas afectadas por desplazamientos de columna en origen "
            "(13 departamentos desplazados en 2024, 7 municipios numéricos en 2013 y 1 localidad "
            "sin código INE) quedan etiquetadas con `es_registro_cuarentena = true` y "
            "documentadas en "
            "[regla_calidad_feminicidios_st.md](/rules/regla_calidad_feminicidios_st.md)."
        ),
    },
    {
        "slug": "delitos_ley348",
        "tier": "Tier 1",
        "title": "Denuncias de Delitos Contemplados en la Ley N° 348 (2013-2026)",
        "description": (
            "Serie reconciliada y reparada de denuncias de delitos Ley N° 348 por año, "
            "nivel territorial (nacional y 9 departamentos INE-DPA) y delito bajo el esquema "
            "2013-2025 (19 tipos) y el esquema ampliado 2026 (24 tipos)."
        ),
        "temporal": {"start": "2013-01-01", "end": "2026-11-30", "accrual_periodicity": "P1Y"},
        "tags": ["dataset", "tier1", "ley-348", "violencia-de-genero", "bolivia", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_ley348_page",
                "title": "Observatorio OJ — Tablero Delitos Ley N° 348",
                "resource": (
                    f"{OBS_BASE_URL}/https-obs-organojudicial-gob-bo-indicadores-acoso-politico/"
                ),
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_ley348_xlsx",
                "title": "Planilla Delitos-348-por-departamento-2026-2.xlsx",
                "resource": (
                    f"{OBS_BASE_URL}/wp-content/uploads/2026/10/"
                    "Delitos-348-por-departamento-2026-2.xlsx"
                ),
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": (
                    f"{OBS_BASE_URL}/https-obs-organojudicial-gob-bo-indicadores-acoso-politico/"
                ),
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_ley348_2013_2025_a_2026.md", "relation": "prov:used"},
            {"path": "/classifications/delitos_genero.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:related", "path": "/rules/ley348_expansion_2026.md"},
            {
                "predicate": "skos:related",
                "path": "/rules/reparacion_decimales_y_tablas_horizontales.md",
            },
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
        ],
        "body_summary": (
            "Reúne 2,710 filas (`552,222` denuncias en el nivel departamental, con paridad "
            "exacta `delta = 0` frente a `nivel_territorial = 'nacional'` en cada par "
            "`anio, delito_cod`)[^obs_ley348_page][^obs_ley348_xlsx]. Incluye la marca "
            "`fue_reparado` y la columna `esquema_taxonomico` (`ley348_2013_2025` vs "
            "`ley348_2026`). Para totales nacionales, filtrar siempre por un solo "
            "`nivel_territorial` según "
            "[cobertura_territorial_nacional.md](/rules/cobertura_territorial_nacional.md)."
        ),
    },
    {
        "slug": "infanticidios",
        "tier": "Tier 1",
        "title": "Indicadores de Infanticidios en Bolivia (2014-2026)",
        "description": (
            "Serie normalizada y segmentada de infanticidios (Art. 258 del Código Penal, "
            "modificado por la Ley N° 548 — Código Niña, Niño y Adolescente; 2014-2026) por "
            "año, departamento INE-DPA, estado procesal, causa de muerte, rango etario "
            "pediátrico, relación con el agresor y signos de violencia sexual."
        ),
        "temporal": {"start": "2014-01-01", "end": "2026-11-30", "accrual_periodicity": "P1Y"},
        "tags": ["dataset", "tier1", "infanticidio", "ley-548", "ninez", "bolivia", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_inf_page",
                "title": "Observatorio OJ — Tablero Indicadores de Infanticidio",
                "resource": f"{OBS_BASE_URL}/indicadores-infanticidio/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_inf_xlsx",
                "title": "Planilla INFANTICIDIO-OBSERVATORIO-COMITE.xlsx",
                "resource": (
                    f"{OBS_BASE_URL}/wp-content/uploads/2025/04/"
                    "INFANTICIDIO-OBSERVATORIO-COMITE.xlsx"
                ),
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/indicadores-infanticidio/",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_estados_causa_canonico.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_causa_muerte_canonico.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/concepts/infanticidio.md"},
            {
                "predicate": "skos:related",
                "path": "/rules/reparacion_decimales_y_tablas_horizontales.md",
            },
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
        ],
        "body_summary": (
            "Integra 382 observaciones desagregadas desde las tablas horizontales segmentadas "
            "(`wdtable_25` y `wdtable_7`) y gráficos del tablero oficial en el marco del Art. 258 "
            "del Código Penal (modificado por la Ley N° 548 — Código Niña, Niño y Adolescente; "
            "`total_nacional`: `574` casos entre 2014 y 2026; `departamento`: `567`; "
            "`estado_causa`: `561`; desgloses detallados 2024–2026: `83` casos)"
            "[^obs_inf_page][^obs_inf_xlsx]."
        ),
    },
    {
        "slug": "acoso_politico",
        "tier": "Tier 1",
        "title": "Acoso y Violencia Política hacia las Mujeres — ACOBOL, OEP y MP (2016-2026)",
        "description": (
            "Serie normalizada de denuncias de acoso y violencia política (Ley N° 243) "
            "reportadas por ACOBOL (2018-2024), Órgano Electoral Plurinacional (2016-2024) "
            "y Ministerio Público (2025-2026) por departamento, cargo y causa."
        ),
        "temporal": {"start": "2016-01-01", "end": "2026-11-30", "accrual_periodicity": "P1Y"},
        "tags": ["dataset", "tier1", "acoso-politico", "ley-243", "bolivia", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_acoso_page",
                "title": "Observatorio OJ — Tablero Acoso y Violencia Política",
                "resource": f"{OBS_BASE_URL}/indicadores-acoso-politico/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_acobol_xlsx",
                "title": "Planilla ACOBOL-ACOSO-POLITICO-OBSERVATORIO.xlsx",
                "resource": (
                    f"{OBS_BASE_URL}/wp-content/uploads/2025/04/"
                    "ACOBOL-ACOSO-POLITICO-OBSERVATORIO.xlsx"
                ),
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_oep_xlsx",
                "title": "Planilla OEP-VIOLENCIA-POLITICA-1.xlsx",
                "resource": (
                    f"{OBS_BASE_URL}/wp-content/uploads/2025/04/OEP-VIOLENCIA-POLITICA-1.xlsx"
                ),
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/indicadores-acoso-politico/",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/classifications/cargos_autoridad_electa.md", "relation": "prov:used"},
            {"path": "/classifications/causas_acoso_politico.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/concepts/acoso_politico.md"},
            {"predicate": "skos:related", "path": "/rules/delitos_sin_equivalente_obscd.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/datasets/publicaciones_dlp.md"},
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
        ],
        "body_summary": (
            "Reúne 298 filas estructuradas distinguiendo explícitamente la columna "
            "`fuente_institucional` (`ACOBOL` 2018–2024: `838` casos totales y `721` en "
            "desagregación departamental 2019–2024; `OEP` 2016–2024: `346` casos totales y "
            "departamentales, con `cargo_denunciante` 2018–2024; `Ministerio Público` "
            "2025–2026: `253` casos departamentales) sin mezclar universos institucionales"
            "[^obs_acoso_page][^obs_acobol_xlsx][^obs_oep_xlsx]."
        ),
    },
    {
        "slug": "trata_y_trafico",
        "tier": "Tier 1",
        "title": "Trata y Tráfico de Personas y Delitos Conexos — Ley N° 263 (2026)",
        "description": (
            "Distribución departamental (9 departamentos INE-DPA) de 5 delitos tipificados "
            "bajo la Ley N° 263 con corte enero-noviembre 2026 (1,279 denuncias verificadas)."
        ),
        "temporal": {"start": "2026-01-01", "end": "2026-11-30"},
        "tags": ["dataset", "tier1", "trata-y-trafico", "ley-263", "bolivia", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_trata_page",
                "title": "Observatorio OJ — Tablero Trata y Tráfico de Personas",
                "resource": f"{OBS_BASE_URL}/trata-y-trafico/",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {"ref": f"{OBS_BASE_URL}/trata-y-trafico/", "relation": "prov:wasDerivedFrom"},
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/classifications/delitos_genero.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/concepts/trata_y_trafico.md"},
            {"predicate": "skos:related", "path": "/rules/atribucion_y_licencia_fuente.md"},
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
        ],
        "body_summary": (
            "Tabla completa de 45 filas (9 departamentos INE-DPA × 5 delitos Ley N° 263) con "
            "total verificado en tres vías igual a `1,279` denuncias para el corte "
            "`2026-01-01/2026-11-30`[^obs_trata_page]."
        ),
    },
    {
        "slug": "auditorias_juridicas",
        "tier": "Tier 1",
        "title": (
            "Auditorías Jurídicas y Controles de Fiscalización — Consejo de la Magistratura (2021)"
        ),
        "description": (
            "Resultados de auditorías jurídicas y controles de fiscalización ejecutados en "
            "2021 por departamento y Oficina Nacional, con encabezados duplicados desambiguados."
        ),
        "temporal": {"start": "2021-01-01", "end": "2021-12-31"},
        "tags": ["dataset", "tier1", "auditorias-juridicas", "consejo-magistratura", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_aud_page",
                "title": "Observatorio OJ — Tablero Auditorías Jurídicas",
                "resource": f"{OBS_BASE_URL}/indicadores-auditorias-juridicas/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_aud_xlsx",
                "title": "Planilla DATASET-AUDITORIAS.xlsx",
                "resource": f"{OBS_BASE_URL}/wp-content/uploads/2025/04/DATASET-AUDITORIAS.xlsx",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/indicadores-auditorias-juridicas/",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/rules/cobertura_territorial_nacional.md"},
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
            {"predicate": "skos:related", "path": "/datasets/publicaciones_dlp.md"},
        ],
        "body_summary": (
            "Desambigua posicionalmente las columnas repetidas de `wdtable_28` en dos tipos "
            "de actuación (`auditoria_juridica`: `28` actuaciones; `control_fiscalizacion`: "
            "`561` actuaciones; total `589`) cubriendo los 9 departamentos más `Oficina Nacional` "
            "(mapeo explícito `1:0`)[^obs_aud_page][^obs_aud_xlsx]."
        ),
    },
    {
        "slug": "capacitaciones_eje",
        "tier": "Tier 1",
        "title": (
            "Capacitaciones en Perspectiva de Género — Escuela de Jueces del Estado (2016-2021)"
        ),
        "description": (
            "Personal judicial capacitado frente a personal en funciones (2016-2021) por cargo "
            "judicial, con reparación verificada de separadores españoles de millar."
        ),
        "temporal": {"start": "2016-01-01", "end": "2021-12-31", "accrual_periodicity": "P1Y"},
        "tags": ["dataset", "tier1", "capacitaciones", "escuela-de-jueces", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_eje_page",
                "title": "Observatorio OJ — Tablero Capacitaciones de la EJE",
                "resource": f"{OBS_BASE_URL}/indicadores-capacitaciones-de-la-eje/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_eje_xlsx",
                "title": "Planilla DATASET-EJE.xlsx",
                "resource": f"{OBS_BASE_URL}/wp-content/uploads/2025/05/DATASET-EJE.xlsx",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/indicadores-capacitaciones-de-la-eje/",
                "relation": "prov:wasDerivedFrom",
            },
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/concepts/jurisprudencia_perspectiva_genero.md"},
            {"predicate": "skos:related", "path": "/metrics/cobertura_capacitacion_eje.md"},
            {"predicate": "skos:related", "path": "/datasets/publicaciones_dlp.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
        ],
        "body_summary": (
            "Registra 60 filas en formato largo (`dimension`, `cantidad`): 48 filas "
            "desagregadas (6 años × 4 categorías de cargo judicial × 2 dimensiones: "
            "`personal_capacitado` y `personal_en_funciones`, desde gráficos EJE y "
            "`2577_DATASET-EJE.xlsx`) más 12 filas de totales anuales (`total_anual_capacitado` "
            "y `total_anual_en_funciones`) derivadas de `wdtable_29`, preservando los 6 "
            "separadores españoles de millar reparados `'1.178' -> 1178`"
            "[^obs_eje_page][^obs_eje_xlsx]."
        ),
    },
    {
        "slug": "personal_tcp",
        "tier": "Tier 1",
        "title": (
            "Composición por Sexo del Personal del Tribunal Constitucional Plurinacional (2022)"
        ),
        "description": (
            "Distribución de 323 servidores públicos del TCP (152 mujeres y 171 varones) en "
            "14 categorías de cargo en la gestión 2022 armonizadas a códigos demográficos OBSCD."
        ),
        "temporal": {"start": "2022-01-01", "end": "2022-12-31"},
        "tags": ["dataset", "tier1", "personal-tcp", "paridad-genero", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_tcp_page",
                "title": "Observatorio OJ — Tablero Personal del TCP",
                "resource": f"{OBS_BASE_URL}/indicadores-personal-tcp-2025/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_tcp_xlsx",
                "title": "Planilla DATASET-TCP.xlsx",
                "resource": f"{OBS_BASE_URL}/wp-content/uploads/2025/05/DATASET-TCP.xlsx",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/indicadores-personal-tcp-2025/",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/classifications/cargos_tcp.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/concepts/jurisprudencia_perspectiva_genero.md"},
            {"predicate": "skos:related", "path": "/metrics/paridad_genero_personal_tcp.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
            {"predicate": "skos:related", "path": "/datasets/publicaciones_dlp.md"},
        ],
        "body_summary": (
            "Contiene 28 filas (14 cargos × 2 sexos, `SEXO:F = 152` y `SEXO:M = 171`, total "
            "`323`) procedentes del tablero activo `/indicadores-personal-tcp-2025/` y la "
            "planilla `DATASET-TCP.xlsx`[^obs_tcp_page][^obs_tcp_xlsx]. Excluye explícitamente "
            "la página rota heredada `/indicadores-personal-tcp/`."
        ),
    },
    {
        "slug": "biblioteca_juridica",
        "tier": "Tier 2",
        "title": "Biblioteca Jurídica de Género y Derechos Humanos (1,250 Registros)",
        "description": (
            "Catálogo estructurado de 1,250 normas, jurisprudencia, jurisprudencia relevante "
            "y recomendaciones internacionales con URLs directas verificadas a PDFs, "
            "clasificados por materia jurídica y sistema de derechos humanos."
        ),
        "temporal": {"start": "1993-01-01", "end": "2024-06-17"},
        "tags": ["dataset", "tier2", "biblioteca-juridica", "normativa", "ddhh", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_bj_api",
                "title": "API REST Observatorio OJ — cont/v1/contents-bj",
                "resource": f"{OBS_BASE_URL}/wp-json/cont/v1/contents-bj",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_gral_api",
                "title": "API REST Observatorio OJ — gral/v1/get-parametros-from",
                "resource": f"{OBS_BASE_URL}/wp-json/gral/v1/get-parametros-from",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/wp-json/cont/v1/contents-bj",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/classifications/materias_juridicas.md", "relation": "prov:used"},
            {"path": "/classifications/sistemas_ddhh.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/jurisprudencia_perspectiva_genero.md"},
            {"predicate": "skos:related", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:related", "path": "/datasets/delitos_ley348.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/datasets/huerfanos_feminicidio.md"},
            {"predicate": "skos:related", "path": "/datasets/infanticidios.md"},
            {"predicate": "skos:related", "path": "/datasets/acoso_politico.md"},
            {"predicate": "skos:related", "path": "/datasets/trata_y_trafico.md"},
            {"predicate": "skos:related", "path": "/datasets/capacitaciones_eje.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
            {"predicate": "skos:related", "path": "/datasets/publicaciones_dlp.md"},
        ],
        "body_summary": (
            "Indexa los 1,250 registros de las cuatro colecciones de la Biblioteca Jurídica "
            "(`normas`: `439`, `jurisprudencia`: `690`, `jurisprudencia_relevante`: `51`, "
            "`recomendaciones`: `70`), cubriendo el marco normativo y jurisprudencial de la "
            "Ley N° 348, Ley N° 548, Ley N° 263 y Ley N° 243, con `1,191` enlaces directos "
            "a documentos PDF sin espejado binario local[^obs_bj_api][^obs_gral_api]."
        ),
    },
    {
        "slug": "concurso_sentencias",
        "tier": "Tier 2",
        "title": "Concurso Nacional de Sentencias con Perspectiva de Género (38 Resoluciones)",
        "description": (
            "Registro estructurado de las 38 sentencias premiadas en el Concurso Nacional "
            "de Sentencias con Perspectiva de Género (2017-2026), incluyendo hechos, análisis, "
            "decisión resumida, materia jurídica y enlaces directos a PDF."
        ),
        "temporal": {"start": "2017-01-01", "end": "2026-09-01"},
        "tags": ["dataset", "tier2", "concurso-sentencias", "jurisprudencia", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_sent_api",
                "title": "API REST Observatorio OJ — cont/v1/contents-sentencias",
                "resource": f"{OBS_BASE_URL}/wp-json/cont/v1/contents-sentencias",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {
                "ref": f"{OBS_BASE_URL}/wp-json/cont/v1/contents-sentencias",
                "relation": "prov:wasDerivedFrom",
            },
            {"path": "/classifications/materias_juridicas.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/jurisprudencia_perspectiva_genero.md"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_microdatos_st.md"},
            {"predicate": "skos:related", "path": "/datasets/delitos_ley348.md"},
            {"predicate": "skos:related", "path": "/datasets/infanticidios.md"},
            {"predicate": "skos:related", "path": "/datasets/capacitaciones_eje.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
        ],
        "body_summary": (
            "Compila las 38 fichas premiadas del Concurso Nacional de Sentencias con "
            "Perspectiva de Género extraídas desde `cont/v1/contents-sentencias` y "
            "`get-content-sentencia`, con 37 enlaces directos a PDF y clasificación en "
            "[materias_juridicas.md](/classifications/materias_juridicas.md)[^obs_sent_api]."
        ),
    },
    {
        "slug": "jurisprudencia_tsj_tcp",
        "tier": "Tier 2",
        "title": "Índice de Jurisprudencia TSJ y TCP con Perspectiva de Género (1,238 PDFs)",
        "description": (
            "Metadatos estructurados de 1,238 resoluciones únicas (105 TSJ y 1,133 TCP, "
            "2021-2026) indexadas por institución, departamento INE-DPA, año, sala y URL PDF."
        ),
        "temporal": {"start": "2021-01-01", "end": "2026-11-30", "accrual_periodicity": "P1Y"},
        "tags": ["dataset", "tier2", "jurisprudencia", "tsj", "tcp", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_jur_page",
                "title": "Observatorio OJ — Repositorio Jurisprudencia TSJ/TCP",
                "resource": f"{OBS_BASE_URL}/jurisprudencia-2/",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {"ref": f"{OBS_BASE_URL}/jurisprudencia-2/", "relation": "prov:wasDerivedFrom"},
            {"path": "/classifications/instituciones_judiciales.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/concepts/jurisprudencia_perspectiva_genero.md"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/datasets/personal_tcp.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_microdatos_st.md"},
            {"predicate": "skos:related", "path": "/datasets/delitos_ley348.md"},
            {"predicate": "skos:related", "path": "/datasets/infanticidios.md"},
            {"predicate": "skos:related", "path": "/datasets/trata_y_trafico.md"},
            {"predicate": "skos:related", "path": "/datasets/auditorias_juridicas.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
        ],
        "body_summary": (
            "Indexa 1,238 resoluciones únicas (`105` autos del Tribunal Supremo de Justicia y "
            "`1,133` sentencias del Tribunal Constitucional Plurinacional) extraídas de "
            "`/jurisprudencia-2/`, conservando URLs directas verificadas sin descargar binarios "
            "masivos[^obs_jur_page]."
        ),
    },
    {
        "slug": "publicaciones_dlp",
        "tier": "Tier 2",
        "title": (
            "Catálogo de Publicaciones del Observatorio — Document Library Pro (228 Documentos)"
        ),
        "description": (
            "Inventario curado y saneado de 228 publicaciones institucionales (protocolos, "
            "guías, boletines e investigaciones) con categorías NFC y URLs directas de descarga."
        ),
        "temporal": {"start": "2026-12-21", "end": "2026-12-21"},
        "tags": ["dataset", "tier2", "publicaciones", "document-library-pro", TLP_CLEAR],
        "sources": [
            {
                "id": "obs_pub_page",
                "title": "Observatorio OJ — Catálogo de Publicaciones",
                "resource": f"{OBS_BASE_URL}/publicaciones/",
                "author": PUBLISHER_ACTOR,
            },
            {
                "id": "obs_pub_sitemap",
                "title": "Sitemap XML dlp_document del Observatorio OJ",
                "resource": f"{OBS_BASE_URL}/wp-sitemap-posts-dlp_document-1.xml",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {"ref": f"{OBS_BASE_URL}/publicaciones/", "relation": "prov:wasDerivedFrom"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/jurisprudencia_perspectiva_genero.md"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/datasets/capacitaciones_eje.md"},
            {"predicate": "skos:related", "path": "/datasets/auditorias_juridicas.md"},
            {"predicate": "skos:related", "path": "/datasets/acoso_politico.md"},
            {"predicate": "skos:related", "path": "/datasets/personal_tcp.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
        ],
        "body_summary": (
            "Reúne las 228 fichas activas del catálogo Document Library Pro en cuatro "
            "categorías normalizadas NFC, depurando bloques promocionales ajenos inyectados "
            "en el HTML de origen[^obs_pub_page][^obs_pub_sitemap]."
        ),
    },
    {
        "slug": "directorio_atencion",
        "tier": "Tier 2",
        "title": (
            "Directorio Geolocalizado de Oficinas y Líneas de Atención a Víctimas (132 Registros)"
        ),
        "description": (
            "Directorio nacional de 132 puntos de atención (120 oficinas físicas y 12 líneas "
            "gratuitas de FELCV, SEPDAVI, SEPDEP y Ministerio Público) con códigos INE-DPA y "
            "coordenadas WGS84 extraídas de 13 Ninja Tables."
        ),
        "temporal": {"start": "2026-12-21", "end": "2026-12-21"},
        "tags": [
            "dataset",
            "tier2",
            "directorio-atencion",
            "acceso-justicia",
            "geolocalizado",
            TLP_CLEAR,
        ],
        "sources": [
            {
                "id": "obs_dir_portal",
                "title": "Observatorio OJ — Directorio de Atención (13 Ninja Tables)",
                "resource": f"{OBS_BASE_URL}/",
                "author": PUBLISHER_ACTOR,
            },
        ],
        "lineage": [
            {"ref": f"{OBS_BASE_URL}/", "relation": "prov:wasDerivedFrom"},
            {"path": "/classifications/instituciones_judiciales.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_departamentos_a_ine_dpa.md", "relation": "prov:used"},
            {"path": "/crosswalks/obs_municipios_a_ine_dpa.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:municipios"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/rules/cobertura_territorial_nacional.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/datasets/huerfanos_feminicidio.md"},
            {"predicate": "skos:related", "path": "/datasets/delitos_ley348.md"},
            {"predicate": "skos:related", "path": "/datasets/infanticidios.md"},
            {"predicate": "skos:related", "path": "/datasets/acoso_politico.md"},
            {"predicate": "skos:related", "path": "/datasets/trata_y_trafico.md"},
            {"predicate": "skos:related", "path": "/datasets/auditorias_juridicas.md"},
        ],
        "body_summary": (
            "Consolida los 132 puntos de atención a víctimas publicados en 13 tablas Ninja "
            "Tables (`76` FELCV, `30` Ministerio Público, `18` SEPDEP y `8` SEPDAVI; `89` "
            "registros con coordenadas `lat`/`lon` WGS84 y `131` vinculados a `ine-dpa`, "
            "conservando `oficina_id=109` Nacional como `1:0`)[^obs_dir_portal]."
        ),
    },
)

CLASSIFICATION_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "delitos_genero",
        "title": "Clasificación de Delitos de Violencia de Género, Trata y Acoso Político",
        "description": (
            "Taxonomía controlada de 43 códigos jerárquicos cubriendo Ley N° 348 (esquemas "
            "2013-2025 y 2026), Feminicidio, Infanticidio (Ley N° 548 / Art. 258 CP), "
            "Ley N° 263 y Ley N° 243."
        ),
        "tags": [
            "classification",
            "delitos",
            "ley-348",
            "ley-548",
            "ley-263",
            "ley-243",
            TLP_CLEAR,
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "obscd:classifications/dim_delitos.md"},
            {"predicate": "skos:relatedMatch", "ref": "iccs:0101"},
            {"predicate": "skos:related", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:related", "path": "/crosswalks/obs_delitos_a_obscd.md"},
            {"predicate": "skos:related", "path": "/crosswalks/obs_ley348_2013_2025_a_2026.md"},
        ],
        "notes": (
            "Agrupa 43 códigos en 6 macrogrupos (`GRP_FEMINICIDIO`, `GRP_INFANTICIDIO`, "
            "`GRP_LEY243`, `GRP_LEY263`, `GRP_LEY348` y `GRP_LEY348_ABORTO`), registrando "
            "vigencias `[valid_from, valid_to)` para los códigos retirados en la expansión 2026."
        ),
    },
    {
        "slug": "estados_causa_judicial",
        "title": "Clasificación de Estados Procesales de Causas Judiciales",
        "description": (
            "Taxonomía controlada de 32 estados procesales organizados en 5 fases "
            "(investigación, juicio/sentencia, salida/extinción, vía electoral/admin y sin dato)."
        ),
        "tags": ["classification", "estado-procesal", "justicia-penal", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/crosswalks/obs_estados_causa_canonico.md"},
            {"predicate": "skos:related", "path": "/rules/normalizacion_estados_y_causas.md"},
        ],
        "notes": (
            "Homologa los estados procesales reportados en feminicidios, infanticidios y "
            "acoso político bajo 5 fases procesales canónicas."
        ),
    },
    {
        "slug": "causas_muerte_violenta",
        "title": "Clasificación de Causas de Muerte Violenta (Feminicidio e Infanticidio)",
        "description": (
            "Catálogo controlado de 17 causas de muerte violenta reportadas en feminicidios "
            "e infanticidios con correspondencia semántica exploratoria (skos:closeMatch) "
            "hacia CIE-10 / bo-mortalidad."
        ),
        "tags": ["classification", "causa-muerte", "cie-10", "exploratory", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:closeMatch", "ref": "icd10:X85-Y09"},
            {"predicate": "skos:related", "path": "/concepts/feminicidio.md"},
            {"predicate": "skos:related", "path": "/crosswalks/obs_causa_muerte_canonico.md"},
            {"predicate": "skos:related", "path": "/rules/normalizacion_estados_y_causas.md"},
        ],
        "notes": (
            "Categorías judiciales de causa de muerte violenta (*Asfixia*, *Arma blanca*, "
            "*Arma de fuego*, *Golpes/Trauma*, etc.). Su vínculo con los códigos externos de "
            "agresión OMS CIE-10 (`X85–Y09`, `icd10:X85-Y09`) y `bo-mortalidad` se modela "
            "explícitamente como `skos:closeMatch` (`exploratory`), bloqueado en cruces "
            "estrictos mientras no exista un crosswalk forense oficial."
        ),
    },
    {
        "slug": "relacion_agresor",
        "title": "Clasificación de Relación Víctima-Agresor",
        "description": (
            "Catálogo controlado de 28 categorías de vínculo entre víctima y agresor en "
            "4 grupos (pareja, consanguínea, afinidad y otros)."
        ),
        "tags": ["classification", "relacion-agresor", "demografia", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "obscd:classifications/dim_demografia.md"},
            {"predicate": "skos:related", "path": "/crosswalks/obs_relacion_agresor_a_obscd.md"},
            {"predicate": "skos:related", "path": "/rules/relacion_agresor_coautoria_mixta.md"},
        ],
        "notes": (
            "Incluye los códigos compuestos de coautoría mixta (`REL_PADRASTRO_MADRE`, "
            "`REL_MADRASTRA_PADRE`) que se aíslan como `1:0` al cruzar contra OBSCD."
        ),
    },
    {
        "slug": "rangos_etarios",
        "title": "Clasificación de Rangos Etarios del Observatorio",
        "description": (
            "Catálogo controlado de 34 bandas de edad correspondientes a los esquemas de "
            "feminicidio, huérfanos e infanticidio."
        ),
        "tags": ["classification", "rangos-etarios", "demografia", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "obscd:classifications/dim_demografia.md"},
            {"predicate": "skos:related", "path": "/crosswalks/obs_edad_a_obscd.md"},
            {"predicate": "skos:related", "path": "/rules/rango_etario_cruce_limites.md"},
        ],
        "notes": (
            "Preserva las tres particiones etarias nativas (`ESQ_FEMINICIDIO`, `ESQ_HUERFANOS` "
            "y `ESQ_INFANTICIDIO`) sin re-escalar bandas quinquenales que cruzan decenios."
        ),
    },
    {
        "slug": "cargos_autoridad_electa",
        "title": "Clasificación de Cargos de Autoridades Electas (Acoso Político)",
        "description": (
            "Catálogo controlado de 13 cargos electivos reportados por mujeres denunciantes "
            "de acoso y violencia política (ACOBOL y OEP)."
        ),
        "tags": ["classification", "acoso-politico", "cargos-electos", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/acoso_politico.md"},
            {"predicate": "skos:related", "path": "/datasets/acoso_politico.md"},
        ],
        "notes": "Cubre concejalas, alcaldesas, asambleístas, diputadas, senadoras y suplencias.",
    },
    {
        "slug": "causas_acoso_politico",
        "title": "Clasificación de Causas y Hechos de Acoso Político",
        "description": (
            "Catálogo controlado de 10 causas de acoso y violencia política tipificadas en "
            "los reportes del Observatorio (2018-2024)."
        ),
        "tags": ["classification", "acoso-politico", "ley-243", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/acoso_politico.md"},
            {"predicate": "skos:related", "path": "/datasets/acoso_politico.md"},
        ],
        "notes": "Taxonomía de causales de acoso y violencia política en ejercicio de cargo.",
    },
    {
        "slug": "instituciones_judiciales",
        "title": "Clasificación de Instituciones Judiciales y de Atención a Víctimas",
        "description": (
            "Catálogo controlado de 19 instituciones en 3 grupos (Órgano Judicial de Bolivia, "
            "entidades estatales de atención y órganos internacionales)."
        ),
        "tags": ["classification", "instituciones", "acceso-justicia", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "wd:Q105985"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
        ],
        "notes": (
            "Estandariza códigos institucionales como `INST_TSJ`, `INST_TCP`, `INST_FELCV`, "
            "`INST_MP`, `INST_SEPDAVI` y `INST_SEPDEP`."
        ),
    },
    {
        "slug": "cargos_tcp",
        "title": "Clasificación de Cargos del Tribunal Constitucional Plurinacional",
        "description": (
            "Catálogo controlado de 14 categorías de cargos del personal del TCP "
            "correspondientes al corte estadístico 2022."
        ),
        "tags": ["classification", "tcp", "recursos-humanos", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/datasets/personal_tcp.md"},
            {"predicate": "skos:related", "path": "/metrics/paridad_genero_personal_tcp.md"},
        ],
        "notes": "Cubre desde magistraturas y secretarías hasta personal técnico y administrativo.",
    },
    {
        "slug": "materias_juridicas",
        "title": "Clasificación de Materias Jurídicas y Temáticas de la Biblioteca Jurídica",
        "description": (
            "Catálogo controlado de 35 códigos en 2 macrogrupos: ramas jurisdiccionales "
            "(Concurso de Sentencias) y temáticas jurídicas (Biblioteca Jurídica)."
        ),
        "tags": ["classification", "materias-juridicas", "jurisprudencia", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/jurisprudencia_perspectiva_genero.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
        ],
        "notes": "Unifica materias procesales de sentencias premiadas y ejes temáticos de normas.",
    },
    {
        "slug": "sistemas_ddhh",
        "title": "Clasificación de Sistemas y Comités de Derechos Humanos",
        "description": (
            "Catálogo controlado de 15 códigos cubriendo los sistemas Universal, "
            "Interamericano y Europeo de Derechos Humanos y sus comités."
        ),
        "tags": ["classification", "derechos-humanos", "ddhh", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/concepts/jurisprudencia_perspectiva_genero.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
        ],
        "notes": "Incluye CEDAW, Comité de Derechos Humanos, CIDH, Corte IDH y órganos afines.",
    },
)

CROSSWALK_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "obs_departamentos_a_ine_dpa",
        "title": "Crosswalk: Etiquetas Departamentales OBS → INE-DPA (01-09)",
        "description": (
            "Correspondencia determinista (21 N:1 y 8 1:0) entre variantes crudas de "
            "departamentos del Observatorio y códigos oficiales INE-DPA 01-09."
        ),
        "tags": ["crosswalk", "xkos", "ine-dpa", "departamentos", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:used"},
            {"path": "/datasets/feminicidios_microdatos_st.md", "relation": "prov:used"},
            {"path": "/datasets/delitos_ley348.md", "relation": "prov:used"},
            {"ref": "ine-dpa:departamentos", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:related", "path": "/rules/cobertura_territorial_nacional.md"},
            {"predicate": "skos:related", "path": "/rules/regla_calidad_feminicidios_st.md"},
        ],
        "notes": (
            "29 filas (`21 N:1`, `8 1:0`). Separa explícitamente los totales nacionales "
            "(`Bolivia`, `Nacional`, `Oficina Nacional`) y los 5 valores desplazados de "
            "`st/v1` 2024 como `1:0` con `rule_ref` normativo."
        ),
    },
    {
        "slug": "obs_municipios_a_ine_dpa",
        "title": "Crosswalk: Municipios y Localidades OBS → INE-DPA (6 Dígitos DDPPMM)",
        "description": (
            "Correspondencia determinista (100 1:1, 23 N:1 y 15 1:0) entre municipios y "
            "localidades reportadas en el Observatorio y los 343 municipios oficiales INE-DPA."
        ),
        "tags": ["crosswalk", "xkos", "ine-dpa", "municipios", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:used"},
            {"path": "/datasets/feminicidios_microdatos_st.md", "relation": "prov:used"},
            {"path": "/datasets/directorio_atencion.md", "relation": "prov:used"},
            {"ref": "ine-dpa:municipios", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:municipios"},
            {"predicate": "skos:related", "path": "/rules/municipios_localidades_y_cuarentena.md"},
            {"predicate": "skos:related", "path": "/rules/regla_calidad_feminicidios_st.md"},
        ],
        "notes": (
            "138 filas (`100 1:1`, `23 N:1`, `15 1:0`). Desambigua homónimos mediante clave "
            "compuesta `Departamento|Municipio` y aísla como `1:0` los desplazamientos "
            "numéricos de `st/v1` 2013 y localidades ambiguas."
        ),
    },
    {
        "slug": "obs_delitos_a_obscd",
        "title": "Crosswalk: Delitos de Género OBS → OBSCD (dim_delitos)",
        "description": (
            "Correspondencia determinista (19 1:1, 8 N:1 y 10 1:0) desde delitos_genero "
            "hacia andres-chirinos/obscd dim_delitos sin pesos 1:N inventados."
        ),
        "tags": ["crosswalk", "xkos", "obscd", "delitos", TLP_CLEAR],
        "lineage": [
            {"path": "/classifications/delitos_genero.md", "relation": "prov:used"},
            {"ref": "obscd:classifications/dim_delitos.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "obscd:classifications/dim_delitos.md"},
            {"predicate": "skos:related", "path": "/rules/delitos_sin_equivalente_obscd.md"},
        ],
        "notes": (
            "37 filas (`19 1:1`, `8 N:1`, `10 1:0`). Consolida variantes de aborto y asistencia "
            "familiar vía `N:1` y marca explícitamente los 10 delitos exclusivos del "
            "Observatorio como `1:0`."
        ),
    },
    {
        "slug": "obs_ley348_2013_2025_a_2026",
        "title": "Crosswalk Longitudinal: Ley N° 348 Esquema 2026 → Base 2013-2025",
        "description": (
            "Armonización longitudinal determinista 2026 -> 2013-2025 (29 filas: 18 1:1, "
            "5 N:1 y 6 1:0) fundamentada en 3359_2026-3.xlsx sin pesos inventados 1:N."
        ),
        "tags": ["crosswalk", "xkos", "ley-348", "longitudinal", TLP_CLEAR],
        "lineage": [
            {"path": "/classifications/delitos_genero.md", "relation": "prov:used"},
            {"path": "/datasets/delitos_ley348.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "skos:related", "path": "/rules/ley348_expansion_2026.md"},
        ],
        "notes": (
            "29 filas (`18 1:1`, `5 N:1`, `6 1:0`) en dirección determinista `2026 -> 2013-2025` "
            "desde la planilla maestra `3359_2026-3.xlsx`: mantiene `14` delitos continuos "
            "(`1:1`), `4` delitos heredados con 0 casos retenidos en la planilla 2026 (`1:1`, "
            "ventana de gráficos `[2013-01-01, 2026-01-01)`), agrega los `5` subtipos de Aborto "
            "en `N:1 -> DEL348_ABORTO` y marca como `1:0` los `6` delitos nuevos de 2026."
        ),
    },
    {
        "slug": "obs_relacion_agresor_a_obscd",
        "title": "Crosswalk: Relación Víctima-Agresor OBS → OBSCD (dim_demografia REL:*)",
        "description": (
            "Correspondencia determinista (5 1:1, 17 N:1 y 2 1:0) desde relacion_agresor "
            "hacia códigos REL:* de andres-chirinos/obscd dim_demografia."
        ),
        "tags": ["crosswalk", "xkos", "obscd", "relacion-agresor", TLP_CLEAR],
        "lineage": [
            {"path": "/classifications/relacion_agresor.md", "relation": "prov:used"},
            {"ref": "obscd:classifications/dim_demografia.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "obscd:classifications/dim_demografia.md"},
            {"predicate": "skos:related", "path": "/rules/relacion_agresor_coautoria_mixta.md"},
        ],
        "notes": (
            "24 filas (`5 1:1`, `17 N:1`, `2 1:0`). Mantiene en `1:0` los dos códigos de "
            "coautoría mixta (`REL_PADRASTRO_MADRE`, `REL_MADRASTRA_PADRE`)."
        ),
    },
    {
        "slug": "obs_edad_a_obscd",
        "title": "Crosswalk: Rangos Etarios OBS → OBSCD (dim_demografia EDAD:*)",
        "description": (
            "Correspondencia por contención estricta (21 N:1 y 10 1:0) desde rangos_etarios "
            "hacia bandas decenales EDAD:* de OBSCD bloqueando cruces de límite."
        ),
        "tags": ["crosswalk", "xkos", "obscd", "edad", TLP_CLEAR],
        "lineage": [
            {"path": "/classifications/rangos_etarios.md", "relation": "prov:used"},
            {"ref": "obscd:classifications/dim_demografia.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "obscd:classifications/dim_demografia.md"},
            {"predicate": "skos:related", "path": "/rules/rango_etario_cruce_limites.md"},
        ],
        "notes": (
            "31 filas (`21 N:1`, `10 1:0`). Asigna `1:0` a toda banda quinquenal que cruza "
            "fronteras decenales de OBSCD sin prorrateos inventados."
        ),
    },
    {
        "slug": "obs_estados_causa_canonico",
        "title": "Crosswalk Interno: Estados Procesales Crudos → estados_causa_judicial",
        "description": (
            "Correspondencia determinista (11 1:1 y 39 N:1) normalizando variantes gráficas "
            "y sinónimos de estados procesales hacia la clasificación canónica interna."
        ),
        "tags": ["crosswalk", "xkos", "estado-procesal", "interno", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:used"},
            {"path": "/datasets/feminicidios_microdatos_st.md", "relation": "prov:used"},
            {"path": "/classifications/estados_causa_judicial.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/estados_causa_judicial.md"},
            {"predicate": "skos:related", "path": "/rules/normalizacion_estados_y_causas.md"},
        ],
        "notes": "50 filas (`11 1:1`, `39 N:1`) con cobertura íntegra de las variantes crudas.",
    },
    {
        "slug": "obs_causa_muerte_canonico",
        "title": "Crosswalk Interno: Causas de Muerte Crudas → causas_muerte_violenta",
        "description": (
            "Correspondencia determinista (7 1:1 y 31 N:1) normalizando variantes crudas de "
            "causa de muerte violenta hacia la clasificación controlada causas_muerte_violenta."
        ),
        "tags": ["crosswalk", "xkos", "causa-muerte", "interno", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:used"},
            {"path": "/datasets/feminicidios_microdatos_st.md", "relation": "prov:used"},
            {"path": "/classifications/causas_muerte_violenta.md", "relation": "prov:used"},
        ],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/causas_muerte_violenta.md"},
            {"predicate": "skos:related", "path": "/rules/normalizacion_estados_y_causas.md"},
        ],
        "notes": "38 filas (`7 1:1`, `31 N:1`) preservando las cadenas crudas en los fact tables.",
    },
)


def build_root_files(odkn_dir: Path, extracted_at: str) -> None:
    """Emit odkn/.gitattributes, root odkn/index.md (OKF v0.3), and frontmatter-free odkn/log.md."""
    write_text_lf(odkn_dir / ".gitattributes", "* text=auto eol=lf\n")

    root_fm: dict[str, Any] = {
        "okf_version": OKF_VERSION,
        "title": "Observatorio de Justicia y Género — Órgano Judicial de Bolivia (ODKN)",
        "description": (
            "Paquete de conocimiento abierto ODKN v0.4 / OKF v0.3 con 15 conjuntos de datos "
            "(Tier 1 estadístico + Tier 2 jurídico y directorio), 11 clasificaciones controladas, "
            "8 crosswalks XKOS hacia INE-DPA y OBSCD y 4 cómputos verificados en DuckDB."
        ),
        "license": BUNDLE_LICENSE,
        "status": "draft",
        "generated": {
            "by": GENERATOR_ACTOR,
            "at": extracted_at,
        },
        "x-odkn": {
            "base_uri": BASE_URI,
            "tlp_ceiling": TLP_CLEAR,
            "trust_policy": "gradual",
            "type_map": BUNDLE_TYPE_MAP,
            "prefixes": BUNDLE_PREFIXES,
        },
    }
    root_body = (
        "# Observatorio de Justicia y Género — Órgano Judicial de Bolivia (ODKN)\n\n"
        "Paquete reproducible ODKN v0.4 / OKF v0.3 derivado de "
        "`https://obs.organojudicial.gob.bo/` (Órgano Judicial de Bolivia — Comité de Género), "
        "diseñado para interoperar con el DataMesh boliviano (`datos-bo/ine-dpa` y "
        "`andres-chirinos/obscd`).\n\n"
        "## Navegación del paquete\n\n"
        "- [Conjuntos de datos (`datasets/`, 15)](./datasets/index.md)\n"
        "- [Clasificaciones controladas (`classifications/`, 11)](./classifications/index.md)\n"
        "- [Correspondencias XKOS (`crosswalks/`, 8)](./crosswalks/index.md)\n"
        "- [Variables compartidas Contract-First (`variables/`, 15)](./variables/index.md)\n"
        "- [Conceptos SKOS (`concepts/`, 7)](./concepts/index.md)\n"
        "- [Métricas del Observatorio (`metrics/`, 5)](./metrics/index.md)\n"
        "- [Cómputos auditables DuckDB (`computations/`, 4)](./computations/index.md)\n"
        "- [Reglas de calidad y gobernanza (`rules/`, 10)](./rules/index.md)\n"
        "- [Bitácora de cambios (`log.md`)](./log.md)\n"
    )
    write_text_lf(odkn_dir / "index.md", render_frontmatter_md(root_fm, root_body))

    date_only = extracted_at[:10]
    log_md = (
        "# Bitácora del paquete ODKN (`obs-organo-judicial`)\n\n"
        f"## {date_only}\n\n"
        "- Generación inicial determinista del paquete ODKN v0.4 / OKF v0.3 a partir del "
        f"corte verificado `{extracted_at}`.\n"
        "- Empaquetado Plane 0 de 34 CSV UTF-8 sin BOM/LF (15 datasets Tier 1+2, 11 "
        "clasificaciones controladas, 8 crosswalks XKOS), 3 Frictionless `datapackage.yaml`, "
        "34 esquemas `*.schema.json` y 4 contratos Bitol ODCS `3.0.2`.\n"
        "- Publicación de 4 cómputos auditables DuckDB read-only, 15 variables Contract-First "
        "con `schema-index`, 7 conceptos SKOS bilingües, 5 métricas y 10 reglas normativas.\n"
        "- Generación de descriptores Layer 2 (`.odkn/access/` v0.4), políticas Layer 3 "
        "(`.odkn/policy/` v0.3, `L0`, `TLP:CLEAR`, `authoritative: false`) y perfiles de "
        "deriva `.odkn/drift/`.\n"
    )
    write_text_lf(odkn_dir / "log.md", log_md)


def build_tabular_concepts(
    odkn_dir: Path,
    plane0: Plane0Manifest,
    extracted_at: str,
) -> tuple[list[str], list[str], list[str]]:
    """Emit all 15 Dataset, 11 Classification, and 8 Crosswalk Markdown concepts + indexes."""
    ds_ids = _emit_datasets(odkn_dir, plane0, extracted_at)
    cls_ids = _emit_classifications(odkn_dir, plane0, extracted_at)
    cw_ids = _emit_crosswalks(odkn_dir, plane0, extracted_at)
    return ds_ids, cls_ids, cw_ids


def _emit_datasets(
    odkn_dir: Path,
    plane0: Plane0Manifest,
    extracted_at: str,
) -> list[str]:
    ds_dir = odkn_dir / "datasets"
    dp_rel, dp_sha, _ = plane0.datapackages["datasets"]
    emitted: list[str] = []
    index_lines = [
        "# Conjuntos de Datos (`datasets/`)",
        "",
        "Los 15 conjuntos de datos normalizados del Observatorio de Justicia y Género "
        "(10 tableros y microdatos Tier 1 + 5 registros jurídicos y directorio Tier 2).",
        "",
    ]

    for spec in DATASET_SPECS:
        slug = spec["slug"]
        cid = f"datasets/{slug}"
        art = plane0.resources[cid]
        contracts: list[dict[str, Any]] = [
            {
                "path": f"/{art.schema_rel_path}",
                "standard": "tableschema/2.0",
                "sha256": art.schema_sha256,
            }
        ]
        if art.odcs_rel_path and art.odcs_sha256:
            contracts.append(
                {
                    "path": f"/{art.odcs_rel_path}",
                    "standard": "odcs/3.0.2",
                    "sha256": art.odcs_sha256,
                }
            )

        frontmatter: dict[str, Any] = {
            "type": "Dataset",
            "title": spec["title"],
            "description": spec["description"],
            "status": "draft",
            "tags": spec["tags"],
            "generated": {
                "by": GENERATOR_ACTOR,
                "at": extracted_at,
            },
            "sources": spec["sources"],
            "x-odkn": {
                "coverage": {
                    "temporal": spec["temporal"],
                    "spatial_bbox": BOLIVIA_BBOX,
                },
                "metadata": [
                    {
                        "path": f"/{dp_rel}",
                        "standard": "datapackage/2.0",
                        "sha256": dp_sha,
                    }
                ],
                "contracts": contracts,
                "distributions": [
                    {
                        "path": f"/{art.csv_rel_path}",
                        "media_type": "text/csv",
                        "format": "csv",
                        "byte_size": art.csv_byte_size,
                        "sha256": art.csv_sha256,
                    }
                ],
                "lineage": spec["lineage"],
                "relations": spec["relations"],
            },
        }
        body = (
            f"# {spec['title']}\n\n"
            f"- **Nivel:** {spec['tier']}\n"
            f"- **Filas verificadas:** `{art.row_count}`\n"
            f"- **Distribución CSV:** `/{art.csv_rel_path}` (`{art.csv_byte_size}` bytes)\n\n"
            "## Descripción y alcance\n\n"
            f"{spec['body_summary']}\n"
        )
        write_text_lf(ds_dir / f"{slug}.md", render_frontmatter_md(frontmatter, body))
        emitted.append(cid)
        index_lines.append(
            f"- [{spec['title']}](./{slug}.md) ({spec['tier']}, {art.row_count} filas)"
        )

    write_text_lf(ds_dir / "index.md", "\n".join(index_lines) + "\n")
    return emitted


def _emit_classifications(
    odkn_dir: Path,
    plane0: Plane0Manifest,
    extracted_at: str,
) -> list[str]:
    cls_dir = odkn_dir / "classifications"
    dp_rel, dp_sha, _ = plane0.datapackages["classifications"]
    emitted: list[str] = []
    index_lines = [
        "# Clasificaciones Controladas (`classifications/`)",
        "",
        "11 taxonomías controladas con intervalos semiabiertos `[valid_from, valid_to)` "
        "y esquemas Frictionless Table Schema.",
        "",
    ]

    for spec in CLASSIFICATION_SPECS:
        slug = spec["slug"]
        cid = f"classifications/{slug}"
        art = plane0.resources[cid]
        frontmatter: dict[str, Any] = {
            "type": "Classification",
            "title": spec["title"],
            "description": spec["description"],
            "status": "draft",
            "tags": spec["tags"],
            "generated": {
                "by": GENERATOR_ACTOR,
                "at": extracted_at,
            },
            "sources": [
                {
                    "id": "obs_portal",
                    "title": "Observatorio de Justicia y Género — Órgano Judicial de Bolivia",
                    "resource": f"{OBS_BASE_URL}/",
                    "author": PUBLISHER_ACTOR,
                }
            ],
            "x-odkn": {
                "metadata": [
                    {
                        "path": f"/{dp_rel}",
                        "standard": "datapackage/2.0",
                        "sha256": dp_sha,
                    }
                ],
                "contracts": [
                    {
                        "path": f"/{art.schema_rel_path}",
                        "standard": "tableschema/2.0",
                        "sha256": art.schema_sha256,
                    }
                ],
                "distributions": [
                    {
                        "path": f"/{art.csv_rel_path}",
                        "media_type": "text/csv",
                        "format": "csv",
                        "byte_size": art.csv_byte_size,
                        "sha256": art.csv_sha256,
                    }
                ],
                "relations": spec["relations"],
            },
        }
        body = (
            f"# {spec['title']}\n\n"
            f"- **Códigos vigentes/históricos:** `{art.row_count}`\n"
            f"- **Distribución CSV:** `/{art.csv_rel_path}`\n\n"
            "## Alcance taxonómico\n\n"
            f"{spec['notes']}[^obs_portal]\n"
        )
        write_text_lf(cls_dir / f"{slug}.md", render_frontmatter_md(frontmatter, body))
        emitted.append(cid)
        index_lines.append(f"- [{spec['title']}](./{slug}.md) ({art.row_count} códigos)")

    write_text_lf(cls_dir / "index.md", "\n".join(index_lines) + "\n")
    return emitted


def _emit_crosswalks(
    odkn_dir: Path,
    plane0: Plane0Manifest,
    extracted_at: str,
) -> list[str]:
    cw_dir = odkn_dir / "crosswalks"
    dp_rel, dp_sha, _ = plane0.datapackages["crosswalks"]
    emitted: list[str] = []
    index_lines = [
        "# Correspondencias XKOS (`crosswalks/`)",
        "",
        "8 tablas deterministas (`1:1`, `N:1` y `1:0` explícito; cero pesos `1:N` "
        "inventados) que enlazan el Observatorio con `datos-bo/ine-dpa`, `obscd` y "
        "clasificaciones canónicas internas.",
        "",
    ]

    for spec in CROSSWALK_SPECS:
        slug = spec["slug"]
        cid = f"crosswalks/{slug}"
        art = plane0.resources[cid]
        frontmatter: dict[str, Any] = {
            "type": "Crosswalk",
            "title": spec["title"],
            "description": spec["description"],
            "status": "draft",
            "tags": spec["tags"],
            "generated": {
                "by": GENERATOR_ACTOR,
                "at": extracted_at,
            },
            "sources": [
                {
                    "id": "obs_portal",
                    "title": "Observatorio de Justicia y Género — Órgano Judicial de Bolivia",
                    "resource": f"{OBS_BASE_URL}/",
                    "author": PUBLISHER_ACTOR,
                }
            ],
            "x-odkn": {
                "metadata": [
                    {
                        "path": f"/{dp_rel}",
                        "standard": "datapackage/2.0",
                        "sha256": dp_sha,
                    }
                ],
                "contracts": [
                    {
                        "path": f"/{art.schema_rel_path}",
                        "standard": "tableschema/2.0",
                        "sha256": art.schema_sha256,
                    }
                ],
                "distributions": [
                    {
                        "path": f"/{art.csv_rel_path}",
                        "media_type": "text/csv",
                        "format": "csv",
                        "byte_size": art.csv_byte_size,
                        "sha256": art.csv_sha256,
                    }
                ],
                "lineage": spec["lineage"],
                "relations": spec["relations"],
            },
        }
        body = (
            f"# {spec['title']}\n\n"
            f"- **Correspondencias verificadas:** `{art.row_count}`\n"
            f"- **Distribución CSV:** `/{art.csv_rel_path}`\n\n"
            "## Reglas de correspondencia\n\n"
            f"{spec['notes']}[^obs_portal]\n"
        )
        write_text_lf(cw_dir / f"{slug}.md", render_frontmatter_md(frontmatter, body))
        emitted.append(cid)
        index_lines.append(f"- [{spec['title']}](./{slug}.md) ({art.row_count} filas)")

    write_text_lf(cw_dir / "index.md", "\n".join(index_lines) + "\n")
    return emitted
