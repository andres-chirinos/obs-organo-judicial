"""Layer 1 emitter for Variables (Contract-First), SKOS Concepts, Metrics & Rules."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from obs_oj.odkn_builder.common import (
    BOLIVIA_WIKIDATA_URI,
    GENERATOR_ACTOR,
    OBS_BASE_URL,
    PUBLISHER_ACTOR,
    TLP_CLEAR,
    render_frontmatter_md,
    write_text_lf,
)

VARIABLE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "anio",
        "title": "Variable: Año calendario (anio)",
        "description": (
            "Año calendario entero (ISO 8601 YYYY, rango 1993-2026) presente en 13 de los "
            "15 conjuntos de datos del Observatorio."
        ),
        "resource": "/datasets/datapackage.yaml#delitos_ley348/anio",
        "tags": ["variable", "temporal", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "dct:date"},
            {"predicate": "skos:exactMatch", "ref": "wd:Q577"},
        ],
        "body": (
            "Variable temporal compartida en 13 datasets (`feminicidios_series`, "
            "`huerfanos_feminicidio`, `feminicidios_microdatos_st`, `delitos_ley348`, "
            "`infanticidios`, `acoso_politico`, `trata_y_trafico`, `auditorias_juridicas`, "
            "`capacitaciones_eje`, `personal_tcp`, `biblioteca_juridica`, "
            "`concurso_sentencias` y `jurisprudencia_tsj_tcp`)."
        ),
    },
    {
        "slug": "codigo_ine_departamento",
        "title": "Variable: Código INE-DPA Departamental (codigo_ine_departamento)",
        "description": (
            "Código departamental oficial de 2 dígitos con cero inicial (01-09) conforme "
            "a datos-bo/ine-dpa, presente en 9 datasets del Observatorio."
        ),
        "resource": "/datasets/datapackage.yaml#delitos_ley348/codigo_ine_departamento",
        "tags": ["variable", "territorio", "ine-dpa", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:departamentos"},
            {"predicate": "skos:closeMatch", "path": "/crosswalks/obs_departamentos_a_ine_dpa.md"},
        ],
        "body": (
            "Debe leerse siempre como cadena (`VARCHAR`) para preservar los ceros iniciales "
            "`01`–`09`. Queda vacío únicamente en agregados nacionales o filas en cuarentena "
            "`1:0` según [cobertura_territorial_nacional.md]"
            "(/rules/cobertura_territorial_nacional.md) "
            "y [regla_calidad_feminicidios_st.md](/rules/regla_calidad_feminicidios_st.md)."
        ),
    },
    {
        "slug": "codigo_ine_municipio",
        "title": "Variable: Código INE-DPA Municipal (codigo_ine_municipio)",
        "description": (
            "Código municipal oficial de 6 dígitos DDPPMM con ceros iniciales conforme a "
            "datos-bo/ine-dpa (343 municipios), usado en feminicidios y directorio de atención."
        ),
        "resource": "/datasets/datapackage.yaml#feminicidios_series/codigo_ine_municipio",
        "tags": ["variable", "territorio", "ine-dpa", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "ine-dpa:municipios"},
            {"predicate": "skos:closeMatch", "path": "/crosswalks/obs_municipios_a_ine_dpa.md"},
        ],
        "body": (
            "Vincula las series municipales de feminicidios, microdatos `st/v1` y el "
            "directorio geolocalizado de atención con la referencia oficial de 343 municipios "
            "de Bolivia mediante "
            "[obs_municipios_a_ine_dpa.md](/crosswalks/obs_municipios_a_ine_dpa.md)."
        ),
    },
    {
        "slug": "dimension_serie",
        "title": "Variable: Dimensión Analítica de Serie (dimension)",
        "description": (
            "Discriminador de eje de desagregación en tablas largas (total_nacional, "
            "departamento, municipio, estado_causa, causa_muerte, rango_etario, relacion_agresor)."
        ),
        "resource": "/datasets/datapackage.yaml#feminicidios_series/dimension",
        "tags": ["variable", "estadistica", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:closeMatch", "path": "/concepts/violencia_de_genero.md"},
        ],
        "body": (
            "Evita el doble conteo entre cortes tabulares: toda agregación debe filtrar por "
            "una única `dimension` en `feminicidios_series`, `huerfanos_feminicidio`, "
            "`infanticidios`, `acoso_politico` y `capacitaciones_eje`."
        ),
    },
    {
        "slug": "delito_cod",
        "title": "Variable: Código Canónico de Delito (delito_cod)",
        "description": (
            "Código controlado de delito perteneciente a /classifications/delitos_genero.md, "
            "utilizado en Ley N° 348, Feminicidio st/v1 y Trata y Tráfico Ley N° 263."
        ),
        "resource": "/datasets/datapackage.yaml#delitos_ley348/delito_cod",
        "tags": ["variable", "delitos", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/delitos_genero.md"},
            {"predicate": "skos:closeMatch", "ref": "obscd:classifications/dim_delitos.md"},
        ],
        "body": (
            "Mantiene 100% de integridad referencial contra "
            "[delitos_genero.md](/classifications/delitos_genero.md) y enlaza hacia OBSCD "
            "mediante [obs_delitos_a_obscd.md](/crosswalks/obs_delitos_a_obscd.md)."
        ),
    },
    {
        "slug": "cantidad",
        "title": "Variable: Recuento Entero de Casos o Personas (cantidad)",
        "description": (
            "Medida entera no negativa de denuncias, víctimas o servidores públicos "
            "presente en los 9 conjuntos de datos estadísticos principales."
        ),
        "resource": "/datasets/datapackage.yaml#delitos_ley348/cantidad",
        "tags": ["variable", "medida", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "qudt:NUM"},
        ],
        "body": (
            "Recuento aditivo dentro de cada combinación única de año, territorio y eje "
            "analítico, tras la reparación de errores de separadores de millar documentados "
            "en [reparacion_decimales_y_tablas_horizontales.md]"
            "(/rules/reparacion_decimales_y_tablas_horizontales.md)."
        ),
    },
    {
        "slug": "estado_causa_cod",
        "title": "Variable: Código Canónico de Estado Procesal (estado_causa_cod)",
        "description": (
            "Código controlado del estado procesal de una causa judicial conforme a "
            "/classifications/estados_causa_judicial.md."
        ),
        "resource": "/datasets/datapackage.yaml#feminicidios_microdatos_st/estado_causa_cod",
        "tags": ["variable", "estado-procesal", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/estados_causa_judicial.md"},
            {"predicate": "skos:closeMatch", "path": "/crosswalks/obs_estados_causa_canonico.md"},
        ],
        "body": (
            "Homologa los estados procesales de `feminicidios_microdatos_st` y se comparte "
            "en `categoria_canonica` de `feminicidios_series`, `infanticidios` y `acoso_politico`."
        ),
    },
    {
        "slug": "causa_muerte_cod",
        "title": "Variable: Código Canónico de Causa de Muerte Violenta (causa_muerte_cod)",
        "description": (
            "Código controlado de causa de muerte violenta conforme a "
            "/classifications/causas_muerte_violenta.md."
        ),
        "resource": "/datasets/datapackage.yaml#feminicidios_microdatos_st/causa_muerte_cod",
        "tags": ["variable", "causa-muerte", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/causas_muerte_violenta.md"},
            {"predicate": "skos:closeMatch", "ref": "icd10:X85-Y09"},
        ],
        "body": (
            "Armoniza las causas de muerte violenta en feminicidios e infanticidios con "
            "alineación exploratoria `skos:closeMatch` hacia CIE-10 (`icd10:X85-Y09`)."
        ),
    },
    {
        "slug": "relacion_agresor_cod",
        "title": "Variable: Código Canónico de Relación Víctima-Agresor (relacion_agresor_cod)",
        "description": (
            "Código controlado de vínculo entre víctima y agresor conforme a "
            "/classifications/relacion_agresor.md."
        ),
        "resource": "/datasets/datapackage.yaml#feminicidios_microdatos_st/relacion_agresor_cod",
        "tags": ["variable", "relacion-agresor", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/relacion_agresor.md"},
            {"predicate": "skos:closeMatch", "ref": "obscd:classifications/dim_demografia.md"},
        ],
        "body": (
            "Se cruza hacia códigos `REL:*` de OBSCD mediante "
            "[obs_relacion_agresor_a_obscd.md](/crosswalks/obs_relacion_agresor_a_obscd.md)."
        ),
    },
    {
        "slug": "rango_etario_cod",
        "title": "Variable: Código Canónico de Rango Etario (rango_etario_cod)",
        "description": (
            "Código controlado de banda de edad conforme a /classifications/rangos_etarios.md."
        ),
        "resource": "/datasets/datapackage.yaml#feminicidios_microdatos_st/rango_etario_cod",
        "tags": ["variable", "rangos-etarios", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/rangos_etarios.md"},
            {"predicate": "skos:closeMatch", "ref": "obscd:classifications/dim_demografia.md"},
        ],
        "body": (
            "Aplica las reglas de contención estricta hacia `EDAD:*` en "
            "[obs_edad_a_obscd.md](/crosswalks/obs_edad_a_obscd.md)."
        ),
    },
    {
        "slug": "sexo_cod",
        "title": "Variable: Código Estándar de Sexo (sexo_cod)",
        "description": (
            "Código demográfico estandarizado (SEXO:F, SEXO:M, SEXO:U) alineado con "
            "obscd:classifications/dim_demografia."
        ),
        "resource": "/datasets/datapackage.yaml#personal_tcp/sexo_cod",
        "tags": ["variable", "demografia", "obscd", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "ref": "obscd:classifications/dim_demografia.md"},
        ],
        "body": (
            "Estandariza el sexo en `personal_tcp`, `feminicidios_microdatos_st` y "
            "`huerfanos_feminicidio` (`sexo_acumulado`)."
        ),
    },
    {
        "slug": "institucion_code",
        "title": "Variable: Código Canónico de Institución (institucion_code)",
        "description": (
            "Código controlado de tribunal o entidad de atención conforme a "
            "/classifications/instituciones_judiciales.md."
        ),
        "resource": "/datasets/datapackage.yaml#directorio_atencion/institucion_code",
        "tags": ["variable", "instituciones", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/instituciones_judiciales.md"},
        ],
        "body": (
            "Identifica de forma unívoca `INST_FELCV`, `INST_MP`, `INST_SEPDAVI`, "
            "`INST_SEPDEP`, `INST_TSJ` e `INST_TCP` en `directorio_atencion` y "
            "`jurisprudencia_tsj_tcp`."
        ),
    },
    {
        "slug": "materia_code",
        "title": "Variable: Código Canónico de Materia Jurídica (materia_code)",
        "description": (
            "Código controlado de materia jurisdiccional o temática jurídica conforme a "
            "/classifications/materias_juridicas.md."
        ),
        "resource": "/datasets/datapackage.yaml#concurso_sentencias/materia_code",
        "tags": ["variable", "jurisprudencia", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/materias_juridicas.md"},
        ],
        "body": (
            "Clasifica las sentencias del Concurso Nacional y se enlaza con `tema_code` "
            "en la Biblioteca Jurídica."
        ),
    },
    {
        "slug": "sistema_ddhh_code",
        "title": "Variable: Código de Sistema de Derechos Humanos (sistema_ddhh_code)",
        "description": (
            "Código controlado del sistema internacional de derechos humanos conforme a "
            "/classifications/sistemas_ddhh.md."
        ),
        "resource": "/datasets/datapackage.yaml#biblioteca_juridica/sistema_ddhh_code",
        "tags": ["variable", "derechos-humanos", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/sistemas_ddhh.md"},
        ],
        "body": (
            "Distingue los sistemas Universal, Interamericano y Europeo en "
            "`biblioteca_juridica`, emparejado con `comite_code`."
        ),
    },
    {
        "slug": "cargo_tcp_cod",
        "title": "Variable: Código de Cargo en el TCP (cargo_tcp_cod)",
        "description": (
            "Código controlado de cargo del personal del Tribunal Constitucional "
            "Plurinacional conforme a /classifications/cargos_tcp.md."
        ),
        "resource": "/datasets/datapackage.yaml#personal_tcp/cargo_tcp_cod",
        "tags": ["variable", "tcp", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:conformsTo", "path": "/classifications/cargos_tcp.md"},
        ],
        "body": "Codifica las 14 categorías de cargo del corte 2022 de `personal_tcp`.",
    },
)

CONCEPT_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "violencia_de_genero",
        "title": "Violencia en Razón de Género",
        "description": (
            "Concepto raíz SKOS para las formas de violencia basada en género tipificadas "
            "en la Ley N° 348 y normativa boliviana conexa."
        ),
        "labels": {
            "pref_label": {
                "es": "Violencia en Razón de Género",
                "en": "Gender-Based Violence",
            },
            "alt_label": {
                "es": ["Violencia contra las mujeres", "Violencia Ley N° 348"],
                "en": ["Violence against women", "Law 348 violence"],
            },
        },
        "tags": ["concept", "skos", "violencia-de-genero", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:exactMatch", "ref": "wd:Q6163243"},
            {"predicate": "skos:closeMatch", "ref": "wd:Q1800556"},
            {"predicate": "skos:closeMatch", "ref": "wd:Q156537"},
            {"predicate": "skos:closeMatch", "ref": "wd:Q558075"},
            {"predicate": "skos:closeMatch", "ref": "iccs:0201"},
            {"predicate": "skos:closeMatch", "ref": "iccs:0301"},
            {"predicate": "skos:closeMatch", "ref": "obscd:concepts/delito.md"},
            {"predicate": "skos:narrower", "path": "/concepts/feminicidio.md"},
            {"predicate": "skos:narrower", "path": "/concepts/infanticidio.md"},
            {"predicate": "skos:narrower", "path": "/concepts/acoso_politico.md"},
            {"predicate": "skos:narrower", "path": "/concepts/trata_y_trafico.md"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {
                "predicate": "skos:related",
                "path": "/concepts/jurisprudencia_perspectiva_genero.md",
            },
        ],
        "body": (
            "Abarca las violencias física, feminicida, psicológica, sexual, económica, "
            "patrimonial, laboral, obstétrica y política monitoreadas por el Observatorio de "
            "Justicia y Género del Órgano Judicial de Bolivia en el marco de la Ley N° 348."
        ),
    },
    {
        "slug": "feminicidio",
        "title": "Feminicidio",
        "description": (
            "Muerte violenta de una mujer por razones de género (Art. 252 bis del Código "
            "Penal boliviano, incorporado por la Ley N° 348)."
        ),
        "labels": {
            "pref_label": {"es": "Feminicidio", "en": "Femicide"},
            "alt_label": {
                "es": ["Femicidio", "Homicidio de mujeres por razón de género"],
                "en": ["Gender-related killing of women and girls"],
            },
        },
        "tags": ["concept", "skos", "feminicidio", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:broader", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:exactMatch", "ref": "wd:Q1342425"},
            {"predicate": "skos:broadMatch", "ref": "iccs:0101"},
            {"predicate": "skos:closeMatch", "ref": "icd10:X85-Y09"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_microdatos_st.md"},
            {"predicate": "skos:related", "path": "/datasets/huerfanos_feminicidio.md"},
            {"predicate": "skos:related", "path": "/classifications/causas_muerte_violenta.md"},
        ],
        "body": (
            "Delito de extrema violencia contra las mujeres tipificado en la legislación "
            "boliviana desde 2013. Alineado con Wikidata (`wd:Q1342425`), UNODC ICCS v1.0 "
            "(`iccs:0101`) y enlace semántico exploratorio `skos:closeMatch` hacia CIE-10 "
            "(`icd10:X85-Y09` / `bo-mortalidad`)."
        ),
    },
    {
        "slug": "infanticidio",
        "title": "Infanticidio",
        "description": (
            "Muerte violenta de niñas o niños menores de 12 años en el ordenamiento penal "
            "boliviano (Art. 258 del Código Penal, modificado por la Ley N° 548 — Código "
            "Niña, Niño y Adolescente)."
        ),
        "labels": {
            "pref_label": {"es": "Infanticidio", "en": "Infanticide"},
            "alt_label": {
                "es": [
                    "Homicidio de niñas y niños",
                    "Infanticidio (Ley N° 548)",
                    "Ley N° 548",
                ],
                "en": ["Child homicide"],
            },
        },
        "tags": ["concept", "skos", "infanticidio", "ley-548", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:broader", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:exactMatch", "ref": "wd:Q916412"},
            {"predicate": "skos:broadMatch", "ref": "iccs:0101"},
            {"predicate": "skos:closeMatch", "ref": "icd10:X85-Y09"},
            {"predicate": "skos:related", "path": "/datasets/infanticidios.md"},
            {"predicate": "skos:related", "path": "/classifications/rangos_etarios.md"},
            {"predicate": "skos:related", "path": "/classifications/relacion_agresor.md"},
        ],
        "body": (
            "Categoría delictiva monitoreada por el Observatorio desde 2014 tras la reforma "
            "del Art. 258 del Código Penal mediante la Ley N° 548 (Código Niña, Niño y "
            "Adolescente, Disposición Adicional Segunda, 17 de julio de 2014), con desgloses "
            "pediátricos, de vínculo agresor-víctima y de signos de violencia sexual."
        ),
    },
    {
        "slug": "acoso_politico",
        "title": "Acoso y Violencia Política hacia las Mujeres (Ley N° 243)",
        "description": (
            "Actos de presión, persecución, hostigamiento, amenaza o agresión contra mujeres "
            "candidatas o autoridades electas en el ejercicio de sus derechos políticos."
        ),
        "labels": {
            "pref_label": {
                "es": "Acoso y Violencia Política hacia las Mujeres (Ley N° 243)",
                "en": "Political Harassment and Violence Against Women (Law 243)",
            },
            "alt_label": {
                "es": ["Violencia política contra mujeres", "Ley N° 243"],
                "en": ["Political violence against women"],
            },
        },
        "tags": ["concept", "skos", "acoso-politico", "ley-243", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:broader", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:closeMatch", "ref": "wd:Q3399774"},
            {"predicate": "skos:closeMatch", "ref": "wd:Q3240539"},
            {"predicate": "skos:closeMatch", "ref": "iccs:0208"},
            {"predicate": "skos:related", "path": "/datasets/acoso_politico.md"},
            {"predicate": "skos:related", "path": "/classifications/cargos_autoridad_electa.md"},
            {"predicate": "skos:related", "path": "/classifications/causas_acoso_politico.md"},
            {"predicate": "skos:related", "path": "/rules/delitos_sin_equivalente_obscd.md"},
        ],
        "body": (
            "Concepto específico del marco normativo boliviano (Ley N° 243 de 2012) sin "
            "equivalente directo en OBSCD (`1:0`), monitoreado por ACOBOL, OEP y "
            "Ministerio Público."
        ),
    },
    {
        "slug": "trata_y_trafico",
        "title": "Trata y Tráfico de Personas y Delitos Conexos (Ley N° 263)",
        "description": (
            "Captación, transporte, traslado, acogida o recepción de personas con fines de "
            "explotación, tráfico ilícito de migrantes y delitos conexos bajo la Ley N° 263."
        ),
        "labels": {
            "pref_label": {
                "es": "Trata y Tráfico de Personas y Delitos Conexos (Ley N° 263)",
                "en": "Human Trafficking, Migrant Smuggling and Related Offenses (Law 263)",
            },
            "alt_label": {
                "es": ["Trata de personas", "Tráfico ilícito de migrantes"],
                "en": ["Human trafficking", "People smuggling"],
            },
        },
        "tags": ["concept", "skos", "trata-y-trafico", "ley-263", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:broader", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:exactMatch", "ref": "wd:Q181784"},
            {"predicate": "skos:exactMatch", "ref": "iccs:0204"},
            {"predicate": "skos:closeMatch", "ref": "wd:Q1854900"},
            {"predicate": "skos:closeMatch", "ref": "iccs:0302"},
            {"predicate": "skos:closeMatch", "ref": "iccs:0805"},
            {"predicate": "skos:related", "path": "/datasets/trata_y_trafico.md"},
            {"predicate": "skos:related", "path": "/classifications/delitos_genero.md"},
        ],
        "body": (
            "Alineado con Wikidata (`wd:Q181784` trata de personas y `wd:Q1854900` tráfico "
            "de migrantes) y UNODC ICCS v1.0 (`iccs:0204`, `iccs:0302`, `iccs:0805`)."
        ),
    },
    {
        "slug": "acceso_a_la_justicia",
        "title": "Acceso a la Justicia y Servicios de Atención a Víctimas",
        "description": (
            "Capacidad institucional, despliegue territorial de oficinas de atención, "
            "auditorías judiciales, formación en género y paridad en el sistema judicial."
        ),
        "labels": {
            "pref_label": {
                "es": "Acceso a la Justicia y Servicios de Atención a Víctimas",
                "en": "Access to Justice and Victim Support Services",
            },
            "alt_label": {
                "es": ["Servicios de atención a víctimas", "Capacidad judicial"],
                "en": ["Victim support infrastructure", "Judicial capacity"],
            },
        },
        "tags": ["concept", "skos", "acceso-justicia", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:exactMatch", "ref": "wd:Q28135689"},
            {"predicate": "skos:relatedMatch", "ref": "wd:Q105985"},
            {"predicate": "skos:related", "path": "/concepts/violencia_de_genero.md"},
            {
                "predicate": "skos:related",
                "path": "/concepts/jurisprudencia_perspectiva_genero.md",
            },
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
            {"predicate": "skos:related", "path": "/datasets/auditorias_juridicas.md"},
            {"predicate": "skos:related", "path": "/datasets/capacitaciones_eje.md"},
            {"predicate": "skos:related", "path": "/datasets/personal_tcp.md"},
        ],
        "body": (
            "Articula la oferta de servicios estatales (FELCV, SEPDAVI, SEPDEP y Ministerio "
            "Público) con la fiscalización del Consejo de la Magistratura, las capacitaciones "
            "de la Escuela de Jueces y la composición de género del TCP."
        ),
    },
    {
        "slug": "jurisprudencia_perspectiva_genero",
        "title": "Jurisprudencia con Perspectiva de Género y Derechos Humanos",
        "description": (
            "Cuerpo de sentencias, autos supremos, normativa nacional e internacional y "
            "recomendaciones de sistemas de derechos humanos con enfoque de género."
        ),
        "labels": {
            "pref_label": {
                "es": "Jurisprudencia con Perspectiva de Género y Derechos Humanos",
                "en": "Gender-Perspective Case Law and Human Rights Jurisprudence",
            },
            "alt_label": {
                "es": ["Sentencias con perspectiva de género", "Doctrina jurídica de género"],
                "en": ["Gender-sensitive jurisprudence"],
            },
        },
        "tags": ["concept", "skos", "jurisprudencia", "derechos-humanos", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:closeMatch", "ref": "wd:Q11022655"},
            {"predicate": "skos:closeMatch", "ref": "wd:Q5839035"},
            {"predicate": "skos:relatedMatch", "ref": "wd:Q4932206"},
            {"predicate": "skos:related", "path": "/concepts/violencia_de_genero.md"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/datasets/concurso_sentencias.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
            {"predicate": "skos:related", "path": "/datasets/publicaciones_dlp.md"},
            {"predicate": "skos:related", "path": "/classifications/materias_juridicas.md"},
            {"predicate": "skos:related", "path": "/classifications/sistemas_ddhh.md"},
        ],
        "body": (
            "Integra los cuatro repositorios documentales Tier 2 del Observatorio "
            "(Biblioteca Jurídica, Concurso de Sentencias, Índice TSJ/TCP y Document Library "
            "Pro), preservando URLs directas verificadas hacia los PDFs institucionales."
        ),
    },
)

METRIC_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "tasa_denuncias_feminicidio",
        "title": "Tasa Departamental Acumulada de Feminicidios por 100,000 Habitantes",
        "description": (
            "Indicador territorial de feminicidios acumulados (2013-2026) por cada 100,000 "
            "habitantes según población Censo 2024 de datos-bo/ine-dpa."
        ),
        "tags": ["metrica", "feminicidio", "tasa-100k", "ine-dpa", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:wasDerivedFrom"},
            {"path": "/datasets/feminicidios_microdatos_st.md", "relation": "prov:wasDerivedFrom"},
            {
                "path": "/computations/indicadores_por_departamento_ine_dpa.md",
                "relation": "prov:wasGeneratedBy",
            },
            {
                "path": "/computations/densidad_servicios_atencion_vs_denuncias.md",
                "relation": "prov:wasGeneratedBy",
            },
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "qudt:UNITLESS"},
            {"predicate": "skos:related", "path": "/concepts/feminicidio.md"},
            {"predicate": "skos:related", "path": "/rules/regla_calidad_feminicidios_st.md"},
            {"predicate": "skos:related", "path": "/rules/cobertura_territorial_nacional.md"},
        ],
        "body": (
            "Calcula `(SUM(feminicidios_dept_2013_2026) / poblacion_2024) * 100000` por "
            "departamento INE-DPA (`01`–`09`).\n\n"
            "- **Línea base verificada:** serie nacional `1,423` casos (suma departamental "
            "`1,429`). Tasas acumuladas más altas: Oruro (`18.94`), Pando (`16.82`) y La Paz "
            "(`16.24`); tasa más baja: Santa Cruz (`7.96`)."
        ),
    },
    {
        "slug": "casos_ley348_reparados",
        "title": "Denuncias de Delitos Ley N° 348 (Serie Reparada 2013-2026)",
        "description": (
            "Total anual y departamental de denuncias Ley N° 348 tras reparación de errores "
            "de decimales-millar y validación de paridad exacta nacional == suma 9 departamentos."
        ),
        "tags": ["metrica", "ley-348", "reconciliacion", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/delitos_ley348.md", "relation": "prov:wasDerivedFrom"},
            {
                "path": "/computations/reconciliar_feminicidios_ley348.md",
                "relation": "prov:wasGeneratedBy",
            },
            {
                "path": "/computations/indicadores_por_departamento_ine_dpa.md",
                "relation": "prov:wasGeneratedBy",
            },
            {
                "path": "/computations/comparar_delitos_obs_vs_obscd.md",
                "relation": "prov:wasGeneratedBy",
            },
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "qudt:NUM"},
            {"predicate": "skos:related", "path": "/concepts/violencia_de_genero.md"},
            {
                "predicate": "skos:related",
                "path": "/rules/reparacion_decimales_y_tablas_horizontales.md",
            },
            {"predicate": "skos:related", "path": "/rules/ley348_expansion_2026.md"},
            {"predicate": "skos:related", "path": "/rules/delitos_sin_equivalente_obscd.md"},
        ],
        "body": (
            "Suma `cantidad` sobre `delitos_ley348.csv` filtrando exclusivamente "
            "`nivel_territorial = 'departamento'` (anti-doble-conteo).\n\n"
            "- **Línea base verificada:** `552,222` denuncias (`511,933` en `2013–2025` con "
            "19 delitos y `40,289` en `2026` con 24 delitos), con `delta = 0` frente a "
            "`nivel_territorial = 'nacional'` en los 14 años."
        ),
    },
    {
        "slug": "cobertura_capacitacion_eje",
        "title": "Tasa de Cobertura de Capacitación Judicial en Perspectiva de Género (EJE)",
        "description": (
            "Porcentaje anual del personal judicial en funciones capacitado en perspectiva "
            "de género por la Escuela de Jueces del Estado (2016-2021)."
        ),
        "tags": ["metrica", "capacitaciones", "escuela-de-jueces", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/capacitaciones_eje.md", "relation": "prov:wasDerivedFrom"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "qudt:PERCENT"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {
                "predicate": "skos:related",
                "path": "/rules/reparacion_decimales_y_tablas_horizontales.md",
            },
            {"predicate": "skos:related", "path": "/rules/atribucion_y_licencia_fuente.md"},
        ],
        "body": (
            "Calcula `(SUM(cantidad) WHERE dimension='personal_capacitado' / "
            "SUM(cantidad) WHERE dimension='personal_en_funciones') * 100` por año "
            "en `capacitaciones_eje.csv` (con totales anuales de referencia `wdtable_29` "
            "en `total_anual_capacitado` y `total_anual_en_funciones` tras corregir los "
            "separadores españoles de millar `'1.178' -> 1178`).\n\n"
            "- **Línea base verificada por cargos (2016–2021):** `6.71%` (`79/1,178`), `3.70%` "
            "(`44/1,188`), `7.07%` (`84/1,188`), `2.95%` (`35/1,188`), `39.56%` "
            "(`470/1,188`) y `31.06%` (`369/1,188`)."
        ),
    },
    {
        "slug": "densidad_servicios_atencion",
        "title": "Densidad Territorial de Oficinas de Atención a Víctimas y Carga por Oficina",
        "description": (
            "Oficinas físicas de atención a víctimas por cada 100,000 habitantes y razón de "
            "denuncias Ley N° 348 acumuladas por oficina física por departamento INE-DPA."
        ),
        "tags": ["metrica", "acceso-justicia", "directorio-atencion", "ine-dpa", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/directorio_atencion.md", "relation": "prov:wasDerivedFrom"},
            {"path": "/datasets/delitos_ley348.md", "relation": "prov:wasDerivedFrom"},
            {"path": "/datasets/feminicidios_series.md", "relation": "prov:wasDerivedFrom"},
            {
                "path": "/computations/densidad_servicios_atencion_vs_denuncias.md",
                "relation": "prov:wasGeneratedBy",
            },
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "qudt:UNITLESS"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/rules/cobertura_territorial_nacional.md"},
        ],
        "body": (
            "Evalúa la infraestructura departamental de atención (`120` oficinas físicas y "
            "`12` líneas gratuitas = `132` puntos totales, reteniendo `oficina_id=109` como "
            "`1:0_NACIONAL`).\n\n"
            "- **Línea base verificada:** mayor carga en Santa Cruz (`6,891.7` denuncias "
            "Ley 348 por oficina física; `0.83` oficinas/100k hab) y La Paz (`5,209.7`; "
            "`0.86`/100k hab); Beni y Pando sin oficinas SEPDAVI registradas."
        ),
    },
    {
        "slug": "paridad_genero_personal_tcp",
        "title": "Índice de Participación Femenina en el Personal del TCP (2022)",
        "description": (
            "Proporción porcentual de mujeres sobre el total de servidores públicos del "
            "Tribunal Constitucional Plurinacional en 14 cargos (gestión 2022)."
        ),
        "tags": ["metrica", "paridad-genero", "tcp", TLP_CLEAR],
        "lineage": [
            {"path": "/datasets/personal_tcp.md", "relation": "prov:wasDerivedFrom"},
        ],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:relatedMatch", "ref": "qudt:PERCENT"},
            {"predicate": "skos:related", "path": "/concepts/acceso_a_la_justicia.md"},
            {"predicate": "skos:related", "path": "/rules/atribucion_y_licencia_fuente.md"},
        ],
        "body": (
            "Calcula `(SUM(cantidad WHERE sexo_cod='SEXO:F') / SUM(cantidad)) * 100`.\n\n"
            "- **Línea base verificada (2022):** `152` mujeres (`47.06%`) frente a `171` "
            "varones (`52.94%`) sobre `323` servidores en 14 categorías de cargo."
        ),
    },
)

RULE_SPECS: tuple[dict[str, Any], ...] = (
    {
        "slug": "cobertura_territorial_nacional",
        "title": "Regla: Cobertura Territorial Nacional y Anti-Doble-Conteo (1:0)",
        "description": (
            "Norma para codificar agregados nacionales y oficinas nacionales como 1:0 frente "
            "a INE-DPA (01-09) y prohibir la suma simultánea de niveles nacional y departamental."
        ),
        "tags": ["rule", "territorio", "ine-dpa", "cuarentena-1-0", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/crosswalks/obs_departamentos_a_ine_dpa.md"},
            {"predicate": "skos:related", "path": "/datasets/delitos_ley348.md"},
            {"predicate": "skos:related", "path": "/datasets/auditorias_juridicas.md"},
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
        ],
        "body": (
            "Las filas etiquetadas `Bolivia` (`delitos_ley348`), `Oficina Nacional` "
            "(`auditorias_juridicas`) y `Nacional` (`directorio_atencion`, `oficina_id=109`) "
            "poseen cobertura plurinacional y carecen de un código departamental único en "
            "`ine-dpa:departamentos` (`01`–`09`).\n\n"
            "## Reglas obligatorias\n\n"
            "1. En [obs_departamentos_a_ine_dpa.md](/crosswalks/obs_departamentos_a_ine_dpa.md), "
            "estas tres etiquetas se codifican explícitamente con `cardinality = 1:0` y "
            "`target_code` vacío.\n"
            "2. En consultas analíticas (DuckDB), usar siempre `LEFT JOIN` para no descartar "
            "silenciosamente la actuación de `Oficina Nacional` ni la línea gratuita nacional.\n"
            "3. En `delitos_ley348.csv`, jamás sumar filas de `nivel_territorial = 'nacional'` "
            "junto con `nivel_territorial = 'departamento'` (ambos totalizan exactamente "
            "`552,222` denuncias)."
        ),
    },
    {
        "slug": "delitos_sin_equivalente_obscd",
        "title": "Regla: Delitos Exclusivos del Observatorio sin Equivalente en OBSCD (1:0 / N:1)",
        "description": (
            "Política conservadora que asigna 1:0 a los 10 delitos exclusivos del Observatorio "
            "y documenta las 2 consolidaciones N:1 deterministas hacia obscd:dim_delitos."
        ),
        "tags": ["rule", "crosswalk", "obscd", "delitos", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/crosswalks/obs_delitos_a_obscd.md"},
            {"predicate": "skos:related", "path": "/classifications/delitos_genero.md"},
        ],
        "body": (
            "Diez códigos de [delitos_genero.md](/classifications/delitos_genero.md) "
            "(`DEL348_VIOLENCIA_ECONOMICA`, `DEL348_VIOLENCIA_PATRIMONIAL`, "
            "`DEL348_VIOLENCIA_LABORAL`, `DEL348_ABUSO_DESHONESTO`, `DEL348_ABUSO_OBSTETRICO`, "
            "`DEL348_CORRUPCION_MAYORES`, `DEL348_ESTERILIZACION_FORZADA`, "
            "`DEL348_PADECIMIENTOS_SEXUALES`, `DEL348_SUSTRACCION_UTILIDADES_FAM` y "
            "`LEY243_ACOSO_VIOLENCIA_POLITICA`) no tienen equivalente directo en "
            "`obscd:classifications/dim_delitos.md`.\n\n"
            "## Reglas obligatorias\n\n"
            "1. Se codifican como `1:0` en "
            "[obs_delitos_a_obscd.md](/crosswalks/obs_delitos_a_obscd.md), "
            "preservando `3,759` casos en la cubeta explícita `1:0_SIN_EQUIVALENTE_OBSCD`.\n"
            "2. Las familias de aborto y asistencia familiar se agrupan de forma determinista "
            "vía `N:1` hacia `GRUPO_DELITO:ABORTO` y "
            "`GRUPO_DELITO:DELITOS_CONTRA_LOS_DEBERES_DE_ASISTENCIA_FAMILIAR` sin pesos `1:N`."
        ),
    },
    {
        "slug": "ley348_expansion_2026",
        "title": "Regla: Expansión Taxonómica de Delitos Ley N° 348 (2013-2025 vs 2026)",
        "description": (
            "Documenta la armonización longitudinal determinista 2026 -> 2013-2025 (29 filas: "
            "18 1:1, 5 N:1 y 6 1:0) entre 19 delitos base y 24 activos en 2026 sin pesos 1:N."
        ),
        "tags": ["rule", "ley-348", "deriva-esquema", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/crosswalks/obs_ley348_2013_2025_a_2026.md"},
            {"predicate": "skos:related", "path": "/datasets/delitos_ley348.md"},
        ],
        "body": (
            "Entre `2013–2025` el tablero de delitos Ley N° 348 reporta 19 delitos nombrados "
            "(`esquema_taxonomico = ley348_2013_2025`), mientras que a partir de `2026` "
            "(`ley348_2026`) los gráficos activos se amplían a 24 delitos y la planilla maestra "
            "`3359_2026-3.xlsx` abarca 29 códigos: `14` delitos continuos, `4` códigos heredados "
            "con 0 casos omitidos de los gráficos 2026 (`ABUSO_DESHONESTO`, "
            "`ESTERILIZACION_FORZADA`, `PADECIMIENTOS_SEXUALES`, `VIOLENCIA_LABORAL`), `5` "
            "subtipos de Aborto (`DEL348_ABORTO` y sus 4 subtipos específicos `CULPOSO`, "
            "`FORZADO`, `PRETERINTENCIONAL`, `LESION_MUERTE`) y `6` delitos nuevos (`ABANDONO_"
            "FAMILIAR`, `ABANDONO_MUJER_EMBARAZADA`, `ABUSO_OBSTETRICO`, `CORRUPCION_MAYORES`, "
            "`CORRUPCION_NNA`, `INCUMPLIMIENTO_ASISTENCIA`).\n\n"
            "## Reglas obligatorias\n\n"
            "1. No se inventan pesos `1:N` hacia adelante: "
            "[obs_ley348_2013_2025_a_2026.md](/crosswalks/obs_ley348_2013_2025_a_2026.md) "
            "modela la dirección determinista `2026 -> 2013-2025` con `29` filas (`18 1:1`, "
            "`5 N:1`, `6 1:0`).\n"
            "2. Los `5` subtipos de Aborto de 2026 se agregan determinísticamente vía `N:1` "
            "hacia `DEL348_ABORTO`, y los `6` delitos nuevos sin base 2013-2025 se marcan "
            "explícitamente como `1:0`.\n"
            "3. Los `4` delitos heredados con 0 casos conservan `1:1` con intervalo de gráfico "
            "cerrado `[2013-01-01, 2026-01-01)`."
        ),
    },
    {
        "slug": "municipios_localidades_y_cuarentena",
        "title": "Regla: Resolución de Municipios, Localidades Submunicipales y Homónimos",
        "description": (
            "Criterios deterministas para mapear localidades a su municipio INE-DPA (N:1), "
            "desambiguar homónimos por departamento y aislar casos ambiguos en 1:0."
        ),
        "tags": ["rule", "municipios", "ine-dpa", "cuarentena-1-0", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/crosswalks/obs_municipios_a_ine_dpa.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/datasets/directorio_atencion.md"},
        ],
        "body": (
            "Establece los criterios deterministas aplicados en "
            "[obs_municipios_a_ine_dpa.md](/crosswalks/obs_municipios_a_ine_dpa.md):\n\n"
            "1. Las localidades submunicipales inequívocas se mapean `N:1` a su municipio "
            "INE-DPA de 6 dígitos (p. ej., `Arapata` → `021402` Coripata y sedes rurales "
            "SEPDEP Cochabamba).\n"
            "2. Los nombres municipales homónimos (`Cercado`, `Entre Ríos`, `San Pedro`, "
            "`Santa Rosa`) requieren clave compuesta `Departamento|Municipio`.\n"
            "3. Toda mención homónima sin departamento calificador o localidad sin "
            "correspondencia oficial verificable queda en `1:0` sin asignación arbitraria."
        ),
    },
    {
        "slug": "normalizacion_estados_y_causas",
        "title": "Regla: Normalización de Estados Procesales y Causas de Muerte Violenta",
        "description": (
            "Criterios de canonización ortográfica y semántica para estados procesales y "
            "causas de muerte, preservando etiquetas crudas y marcando CIE-10 como exploratorio."
        ),
        "tags": ["rule", "normalizacion", "cie-10", "exploratory", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/crosswalks/obs_estados_causa_canonico.md"},
            {"predicate": "skos:related", "path": "/crosswalks/obs_causa_muerte_canonico.md"},
            {"predicate": "skos:related", "path": "/classifications/causas_muerte_violenta.md"},
        ],
        "body": (
            "Homologa variantes de acentuación, mayúsculas y sinonimia en "
            "[obs_estados_causa_canonico.md](/crosswalks/obs_estados_causa_canonico.md) y "
            "[obs_causa_muerte_canonico.md](/crosswalks/obs_causa_muerte_canonico.md), "
            "conservando intactas las columnas `*_raw` en todos los datasets de hechos.\n\n"
            "La correspondencia entre `causas_muerte_violenta` y la clasificación OMS CIE-10 "
            "(`icd10:X85-Y09`) / `bo-mortalidad` se declara exclusivamente como "
            "`skos:closeMatch` (`exploratory`) y no habilita cruces `strict` automáticos."
        ),
    },
    {
        "slug": "rango_etario_cruce_limites",
        "title": "Regla: Contención Estricta de Rangos Etarios hacia OBSCD (EDAD:*)",
        "description": (
            "Prohíbe el prorrateo 1:N de bandas quinquenales que cruzan fronteras decenales "
            "de OBSCD, marcando 10 bandas limítrofes como 1:0 explícito."
        ),
        "tags": ["rule", "rangos-etarios", "obscd", "cuarentena-1-0", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/crosswalks/obs_edad_a_obscd.md"},
            {"predicate": "skos:related", "path": "/classifications/rangos_etarios.md"},
        ],
        "body": (
            "Solo las bandas etarias estrictamente contenidas dentro de una única banda "
            "objetivo de `obscd:classifications/dim_demografia.md` (`EDAD:00_17`, `18_29`, "
            "`30_39`, `40_49`, `50_59`, `60_69`, `70_MAS`) se mapean `N:1` (21 códigos).\n\n"
            "Las 10 bandas quinquenales que atraviesan límites decenales (como `16-20`, "
            "`26-30`, `36-40`, `46-50`, `56-60` y `66-70`) se asignan explícitamente a `1:0` "
            "en [obs_edad_a_obscd.md](/crosswalks/obs_edad_a_obscd.md) para impedir "
            "supuestos demográficos no verificados."
        ),
    },
    {
        "slug": "regla_calidad_feminicidios_st",
        "title": "Regla: Calidad, Separación Temporal y Cuarentena 1:0 en Microdatos st/v1",
        "description": (
            "Documenta los desplazamientos de columna en st/v1/obtener-dataset (21 filas en "
            "cuarentena sobre 482 filas = 1,183 casos) con cero descartes silenciosos."
        ),
        "tags": ["rule", "calidad-datos", "feminicidio", "cuarentena-1-0", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/datasets/feminicidios_microdatos_st.md"},
            {"predicate": "skos:related", "path": "/datasets/feminicidios_series.md"},
            {"predicate": "skos:related", "path": "/crosswalks/obs_departamentos_a_ine_dpa.md"},
            {"predicate": "skos:related", "path": "/crosswalks/obs_municipios_a_ine_dpa.md"},
        ],
        "body": (
            "El endpoint histórico `st/v1/obtener-dataset` (`2013`–inicios de `2024`, 482 filas "
            "agrupadas = `1,183` casos) presenta defectos de desplazamiento de columnas "
            "en origen:\n\n"
            "1. **13 filas en 2024** contienen causas o móviles en `departamento_raw` "
            "(`Agresión sexual`: 2, `Celos`: 2, `Consumo de bebidas alcoholicas`: 4, vacío "
            "`OBS_RAW_EMPTY`: 2, `Se desconoce`: 3) → mapeadas `1:0` en "
            "`obs_departamentos_a_ine_dpa`.\n"
            "2. **7 filas en 2013** contienen valores numéricos de hijos (`1`, `2`, `4`, `17`) "
            "en `municipio_raw` → mapeadas `1:0` en `obs_municipios_a_ine_dpa`.\n"
            "3. **1 fila adicional** corresponde a una localidad sin código INE oficial.\n\n"
            "Las 21 filas se preservan íntegras (`es_registro_cuarentena = true`, cero "
            "descartes) y el dataset `st/v1` se mantiene separado de `feminicidios_series` "
            "(`2013–2026`, `1,423` casos nacionales)."
        ),
    },
    {
        "slug": "relacion_agresor_coautoria_mixta",
        "title": "Regla: Consolidación de Relación Agresor y Cuarentena de Coautoría Mixta (1:0)",
        "description": (
            "Documenta la consolidación N:1 hacia REL:* en OBSCD y el aislamiento 1:0 de "
            "los vínculos compuestos de consanguinidad y afinidad."
        ),
        "tags": ["rule", "relacion-agresor", "obscd", "cuarentena-1-0", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/crosswalks/obs_relacion_agresor_a_obscd.md"},
            {"predicate": "skos:related", "path": "/classifications/relacion_agresor.md"},
        ],
        "body": (
            "En [obs_relacion_agresor_a_obscd.md](/crosswalks/obs_relacion_agresor_a_obscd.md), "
            "los vínculos consanguíneos simples consolidan vía `N:1` a `REL:OTROS_FAMILIARES` "
            "y los de afinidad a `REL:PARENTESCO_POR_AFINIDAD`.\n\n"
            "Los dos códigos compuestos de coautoría mixta (`REL_PADRASTRO_MADRE` y "
            "`REL_MADRASTRA_PADRE`, `5` casos en infanticidios) combinan consanguinidad y "
            "afinidad en un mismo registro y quedan explícitamente en `1:0` sin división `1:N`."
        ),
    },
    {
        "slug": "atribucion_y_licencia_fuente",
        "title": "Regla: Atribución Institucional, Licencia CC-BY-4.0 y Política de Borrador",
        "description": (
            "Política de atribución obligatoria al Órgano Judicial de Bolivia — Comité de "
            "Género, licencia CC-BY-4.0, TLP:CLEAR, status draft sin verified[] y política de PDFs."
        ),
        "tags": ["rule", "gobernanza", "licencia", "atribucion", TLP_CLEAR],
        "relations": [
            {"predicate": "dct:spatial", "ref": BOLIVIA_WIKIDATA_URI},
            {"predicate": "skos:related", "path": "/datasets/biblioteca_juridica.md"},
            {"predicate": "skos:related", "path": "/datasets/jurisprudencia_tsj_tcp.md"},
        ],
        "body": (
            "## Atribución de fuente primaria\n\n"
            "Todos los datos estadísticos y registros jurídicos estructurados provienen del "
            "**Órgano Judicial de Bolivia — Comité de Género** (Observatorio de Justicia y "
            "Género, `https://obs.organojudicial.gob.bo/`), integrando reportes administrativos "
            "del Ministerio Público / Fiscalía General del Estado, Policía Boliviana (FELCV), "
            "Consejo de la Magistratura, Escuela de Jueces del Estado (EJE), Tribunal Supremo "
            "de Justicia (TSJ), Tribunal Constitucional Plurinacional (TCP), ACOBOL y OEP/TSE.\n\n"
            "## Licencia y gobernanza ODKN\n\n"
            "- **Licencia del paquete curado:** `CC-BY-4.0`.\n"
            "- **Clasificación de divulgación:** `TLP:CLEAR`, `access_tier_hint: L0`, "
            "`authoritative: false` (paquete de descubrimiento curado automatizadamente).\n"
            "- **Estado de revisión:** todos los conceptos se emiten con `status: draft` y "
            "cero entradas `verified[]` hasta contar con revisión humana explícita.\n"
            "- **Política de archivos PDF:** los repositorios Tier 2 preservan exclusivamente "
            "URLs directas verificadas a los documentos PDF oficiales sin espejado binario."
        ),
    },
    {
        "slug": "reparacion_decimales_y_tablas_horizontales",
        "title": "Regla: Reparación de Errores de Millar, Tablas Horizontales y Exclusiones",
        "description": (
            "Registro normativo de todas las reparaciones numéricas verificadas, "
            "desempaquetado de tablas horizontales y exclusión de páginas rotas o no editoriales."
        ),
        "tags": ["rule", "calidad-datos", "reparacion-numerica", "exclusiones", TLP_CLEAR],
        "relations": [
            {"predicate": "skos:related", "path": "/datasets/delitos_ley348.md"},
            {"predicate": "skos:related", "path": "/datasets/infanticidios.md"},
            {"predicate": "skos:related", "path": "/datasets/capacitaciones_eje.md"},
            {"predicate": "skos:related", "path": "/datasets/auditorias_juridicas.md"},
            {"predicate": "skos:related", "path": "/datasets/publicaciones_dlp.md"},
        ],
        "body": (
            "Documenta las reglas deterministas aplicadas durante la transformación y "
            "registradas en `data/processed/reconciliation_report.json`:\n\n"
            "1. **Reparación de errores decimales/truncamiento en Ley N° 348 (7 anomalías):** "
            "`9.22 -> 9,220` (La Paz 2017, `chart_90`), `691 -> 6,910` (Cochabamba 2017, "
            "`chart_90`), `1.84 -> 1,840` (Chuquisaca 2018, `chart_101`), `17 -> 1,702` "
            "(Beni 2020, `chart_123`), `1.33 -> 1,330` (Oruro 2021, `chart_134`), "
            "`2.54 -> 2,540` (Chuquisaca 2022, `chart_285`) y `185 -> 1,850` (Bolivia "
            "Violación 2014, `chart_39`), más 4 reconciliaciones de suma nacional (`chart_67`, "
            "`chart_111`, `chart_122`, `chart_133`).\n"
            "2. **Separadores españoles de millar en EJE (`wdtable_29`):** 6 reparaciones "
            "`'1.178' -> 1178` (2016–2021), manteniendo documentada la suma de cargos activos "
            "`1,188` en 2017–2021.\n"
            "3. **Tablas horizontales y encabezados duplicados:** segmentación posicional de "
            "subtablas empaquetadas en `wdtable_25` (Infanticidios) y `wdtable_26`/`27` "
            "(Acoso Político), y desambiguación de columnas duplicadas en `wdtable_28` "
            "(Auditorías Jurídicas).\n"
            "4. **Exclusiones y saneamiento:** se excluyen 11 rutas rotas o de prueba "
            "(`/indicadores-personal-tcp/`, `/indicador-violencia-sexual/`, etc.), 3,718 "
            "entradas de noticias y 17 entradas promocionales externas ajenas al Observatorio; "
            "se depuran 32 bloques promocionales inyectados en publicaciones.html y las 5 "
            "fichas self_linked DLP y se sanean "
            "caracteres invisibles y prefijos de fórmula en `biblioteca_juridica`."
        ),
    },
)


def build_semantic_concepts(
    odkn_dir: Path,
    extracted_at: str,
) -> tuple[list[str], list[str], list[str], list[str]]:
    """Emit Variables (15), Concepts (7), Metrics (5), and Rules (10) + subdir indexes."""
    var_ids = _emit_variables(odkn_dir, extracted_at)
    concept_ids = _emit_concepts(odkn_dir, extracted_at)
    metric_ids = _emit_metrics(odkn_dir, extracted_at)
    rule_ids = _emit_rules(odkn_dir, extracted_at)
    return var_ids, concept_ids, metric_ids, rule_ids


def _emit_variables(odkn_dir: Path, extracted_at: str) -> list[str]:
    var_dir = odkn_dir / "variables"
    var_dir.mkdir(parents=True, exist_ok=True)
    emitted: list[str] = []

    for spec in VARIABLE_SPECS:
        slug = spec["slug"]
        frontmatter: dict[str, Any] = {
            "type": "Variable",
            "title": spec["title"],
            "description": spec["description"],
            "status": "draft",
            "resource": spec["resource"],
            "tags": spec["tags"],
            "generated": {
                "by": GENERATOR_ACTOR,
                "at": extracted_at,
            },
            "sources": [
                {
                    "id": "dp_datasets",
                    "title": "Frictionless Data Package — Conjuntos de Datos OBS",
                    "resource": "/datasets/datapackage.yaml",
                }
            ],
            "x-odkn": {
                "relations": spec["relations"],
            },
        }
        body = (
            f"# {spec['title']}\n\n"
            f"- **Enlace Contract-First:** `{spec['resource']}`[^dp_datasets]\n\n"
            "## Semántica y uso\n\n"
            f"{spec['body']}\n"
        )
        write_text_lf(var_dir / f"{slug}.md", render_frontmatter_md(frontmatter, body))
        emitted.append(f"variables/{slug}")

    # Initial frontmatter-free index.md; odkn.sync_schema_indexes() splices ## Schema Index below.
    initial_index = (
        "# Variables Compartidas (`variables/`)\n\n"
        "Variables Contract-First enlazadas directamente a columnas de los contratos "
        "Frictionless en `/datasets/datapackage.yaml`. La tabla `## Schema Index` es "
        "sincronizada determinísticamente mediante `odkn schema-index`.\n"
    )
    write_text_lf(var_dir / "index.md", initial_index)
    return emitted


def _emit_concepts(odkn_dir: Path, extracted_at: str) -> list[str]:
    con_dir = odkn_dir / "concepts"
    con_dir.mkdir(parents=True, exist_ok=True)
    emitted: list[str] = []
    index_lines = [
        "# Conceptos SKOS (`concepts/`)",
        "",
        "Vocabulario semántico bilingüe (`es`/`en`) vinculado a Wikidata, UNODC ICCS v1.0, "
        "CIE-10 y el ecosistema ODKN boliviano.",
        "",
    ]

    for spec in CONCEPT_SPECS:
        slug = spec["slug"]
        frontmatter: dict[str, Any] = {
            "type": "Concept",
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
                "labels": spec["labels"],
                "relations": spec["relations"],
            },
        }
        body = f"# {spec['title']}\n\n{spec['body']}[^obs_portal]\n"
        write_text_lf(con_dir / f"{slug}.md", render_frontmatter_md(frontmatter, body))
        emitted.append(f"concepts/{slug}")
        index_lines.append(f"- [{spec['title']}](./{slug}.md)")

    write_text_lf(con_dir / "index.md", "\n".join(index_lines) + "\n")
    return emitted


def _emit_metrics(odkn_dir: Path, extracted_at: str) -> list[str]:
    met_dir = odkn_dir / "metrics"
    met_dir.mkdir(parents=True, exist_ok=True)
    emitted: list[str] = []
    index_lines = [
        "# Métricas del Observatorio (`metrics/`)",
        "",
        "Indicadores analíticos clave con fórmulas operativas, líneas base verificadas y "
        "linaje hacia conjuntos de datos y cómputos DuckDB.",
        "",
    ]

    for spec in METRIC_SPECS:
        slug = spec["slug"]
        frontmatter: dict[str, Any] = {
            "type": "Metric",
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
                "lineage": spec["lineage"],
                "relations": spec["relations"],
            },
        }
        body = f"# {spec['title']}\n\n{spec['body']}[^obs_portal]\n"
        write_text_lf(met_dir / f"{slug}.md", render_frontmatter_md(frontmatter, body))
        emitted.append(f"metrics/{slug}")
        index_lines.append(f"- [{spec['title']}](./{slug}.md)")

    write_text_lf(met_dir / "index.md", "\n".join(index_lines) + "\n")
    return emitted


def _emit_rules(odkn_dir: Path, extracted_at: str) -> list[str]:
    rules_dir = odkn_dir / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    emitted: list[str] = []
    index_lines = [
        "# Reglas de Calidad, Cuarentena y Gobernanza (`rules/`)",
        "",
        "10 reglas normativas que documentan cada correspondencia `1:0` / `N:1` en los "
        "crosswalks XKOS, las reparaciones numéricas verificadas y la atribución de fuentes.",
        "",
    ]

    for spec in RULE_SPECS:
        slug = spec["slug"]
        frontmatter: dict[str, Any] = {
            "type": "Rule",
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
                "relations": spec["relations"],
            },
        }
        body = (
            f"# {spec['title']}\n\n{spec['body']}\n\n"
            "Fuente institucional de referencia[^obs_portal].\n"
        )
        write_text_lf(rules_dir / f"{slug}.md", render_frontmatter_md(frontmatter, body))
        emitted.append(f"rules/{slug}")
        index_lines.append(f"- [{spec['title']}](./{slug}.md)")

    write_text_lf(rules_dir / "index.md", "\n".join(index_lines) + "\n")
    return emitted
