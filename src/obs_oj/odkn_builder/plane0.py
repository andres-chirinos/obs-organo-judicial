"""Plane 0 emitter: vendored CSVs, Frictionless Data Packages, Table Schemas & Bitol ODCS."""

from __future__ import annotations

import csv
import datetime
import io
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from odkn.domain.crosswalk_rules import is_formula_cell
from odkn.domain.security import scan_ipi

from obs_oj.odkn_builder.common import (
    BUNDLE_LICENSE,
    copy_csv_deterministic,
    write_json_lf,
    write_yaml_lf,
)

_INT_CELL_RE = re.compile(r"^-?[0-9]+$")
_INT64_MIN = -(1 << 63)
_INT64_MAX = (1 << 63) - 1
_NUMBER_CELL_RE = re.compile(r"^-?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$")
_ISO_DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")

PRIMARY_ODCS_DATASETS: tuple[str, ...] = (
    "feminicidios_series",
    "delitos_ley348",
    "infanticidios",
    "feminicidios_microdatos_st",
)

DATASET_SLUGS: tuple[str, ...] = (
    "feminicidios_series",
    "huerfanos_feminicidio",
    "feminicidios_microdatos_st",
    "delitos_ley348",
    "infanticidios",
    "acoso_politico",
    "trata_y_trafico",
    "auditorias_juridicas",
    "capacitaciones_eje",
    "personal_tcp",
    "biblioteca_juridica",
    "concurso_sentencias",
    "jurisprudencia_tsj_tcp",
    "publicaciones_dlp",
    "directorio_atencion",
)

CLASSIFICATION_SLUGS: tuple[str, ...] = (
    "delitos_genero",
    "estados_causa_judicial",
    "causas_muerte_violenta",
    "relacion_agresor",
    "rangos_etarios",
    "cargos_autoridad_electa",
    "causas_acoso_politico",
    "instituciones_judiciales",
    "cargos_tcp",
    "materias_juridicas",
    "sistemas_ddhh",
)

CROSSWALK_SLUGS: tuple[str, ...] = (
    "obs_departamentos_a_ine_dpa",
    "obs_municipios_a_ine_dpa",
    "obs_delitos_a_obscd",
    "obs_ley348_2013_2025_a_2026",
    "obs_relacion_agresor_a_obscd",
    "obs_edad_a_obscd",
    "obs_estados_causa_canonico",
    "obs_causa_muerte_canonico",
)


@dataclass(frozen=True)
class FieldSpec:
    """Declarative field contract for Frictionless Table Schema and Bitol ODCS."""

    name: str
    ftype: str  # string | integer | number | boolean | date
    required: bool
    description: str
    unique: bool = False
    enum: tuple[str, ...] | None = None


@dataclass(frozen=True)
class ResourceArtifact:
    """Emitted Plane 0 artifact digests and sizes for a single tabular resource."""

    group: str  # datasets | classifications | crosswalks
    slug: str
    csv_rel_path: str
    csv_sha256: str
    csv_byte_size: int
    row_count: int
    schema_rel_path: str
    schema_sha256: str
    schema_byte_size: int
    odcs_rel_path: str | None = None
    odcs_sha256: str | None = None
    odcs_byte_size: int | None = None


@dataclass(frozen=True)
class Plane0Manifest:
    """Complete Plane 0 inventory with exact SHA-256 digests and sizes."""

    datapackages: dict[str, tuple[str, str, int]]  # group -> (rel_path, sha256, byte_size)
    resources: dict[str, ResourceArtifact]  # f"{group}/{slug}" -> ResourceArtifact


def _classification_fields() -> tuple[FieldSpec, ...]:
    return (
        FieldSpec(
            "code", "string", True, "Código canónico único de la clasificación.", unique=True
        ),
        FieldSpec("label", "string", True, "Etiqueta legible en español de la categoría."),
        FieldSpec("parent_code", "string", False, "Código padre jerárquico (vacío en nivel raíz)."),
        FieldSpec(
            "valid_from",
            "date",
            True,
            "Inicio inclusivo de vigencia (ISO YYYY-MM-DD, intervalo [valid_from, valid_to)).",
        ),
        FieldSpec(
            "valid_to",
            "date",
            False,
            "Fin exclusivo de vigencia (ISO YYYY-MM-DD; vacío si continúa vigente).",
        ),
        FieldSpec("notes", "string", False, "Notas metodológicas y de alcance normativo."),
    )


def _crosswalk_fields() -> tuple[FieldSpec, ...]:
    return (
        FieldSpec("source_code", "string", True, "Código o etiqueta cruda de origen."),
        FieldSpec(
            "target_code",
            "string",
            False,
            "Código canónico de destino (vacío exclusivamente cuando cardinality es 1:0).",
        ),
        FieldSpec(
            "valid_from",
            "date",
            True,
            "Inicio inclusivo de vigencia de la correspondencia (ISO YYYY-MM-DD).",
        ),
        FieldSpec(
            "valid_to",
            "date",
            False,
            "Fin exclusivo de vigencia (ISO YYYY-MM-DD; vacío si está abierta).",
        ),
        FieldSpec(
            "cardinality",
            "string",
            True,
            "Cardinalidad determinista XKOS permitida (sin pesos 1:N inventados).",
            enum=("1:1", "N:1", "1:0"),
        ),
        FieldSpec(
            "rule_ref",
            "string",
            False,
            "Ruta relativa dentro del paquete hacia el concepto Rule justificativo.",
        ),
    )


DATASET_FIELDS: dict[str, tuple[FieldSpec, ...]] = {
    "feminicidios_series": (
        FieldSpec("anio", "integer", True, "Año calendario del registro estadístico (2013-2026)."),
        FieldSpec(
            "dimension",
            "string",
            True,
            "Eje de desagregación (total_nacional, departamento, municipio, estado_causa, etc.).",
        ),
        FieldSpec("categoria_raw", "string", True, "Etiqueta cruda publicada por el Observatorio."),
        FieldSpec(
            "categoria_canonica",
            "string",
            False,
            "Código canónico armonizado (vacío si la categoría cruda está en cuarentena 1:0).",
        ),
        FieldSpec(
            "codigo_ine_departamento",
            "string",
            False,
            "Código INE-DPA departamental de 2 dígitos con cero a la izquierda (01-09).",
        ),
        FieldSpec(
            "codigo_ine_municipio",
            "string",
            False,
            "Código INE-DPA municipal de 6 dígitos DDPPMM con ceros a la izquierda.",
        ),
        FieldSpec("cantidad", "integer", True, "Número de casos/víctimas registrados."),
        FieldSpec(
            "fuente_origen", "string", True, "Artefacto origen (wpDataChart, wdtable, xlsx)."
        ),
        FieldSpec("nota_corte", "string", False, "Fecha de corte o aclaración de serie temporal."),
    ),
    "huerfanos_feminicidio": (
        FieldSpec(
            "periodo", "string", True, "Año o ventana acumulada publicada (2020-Julio 2026)."
        ),
        FieldSpec(
            "anio", "integer", False, "Año calendario (vacío en filas de periodo acumulado)."
        ),
        FieldSpec(
            "dimension", "string", True, "Dimensión (total_anual, rango_etario, sexo_acumulado)."
        ),
        FieldSpec("categoria_raw", "string", True, "Etiqueta original publicada por el tablero."),
        FieldSpec("categoria_canonica", "string", True, "Código canónico de rango etario o sexo."),
        FieldSpec("cantidad", "integer", True, "Número de niñas, niños y adolescentes huérfanos."),
        FieldSpec("fuente_origen", "string", True, "Tabla o gráfico de origen en el Observatorio."),
    ),
    "feminicidios_microdatos_st": (
        FieldSpec("anio", "integer", True, "Año del registro en API st/v1 (2013-2024)."),
        FieldSpec("delito_raw", "string", True, "Etiqueta cruda del delito en st/v1."),
        FieldSpec("delito_cod", "string", True, "Código canónico de delito (FEMINICIDIO)."),
        FieldSpec("sexo_victima_raw", "string", False, "Etiqueta cruda de sexo de la víctima."),
        FieldSpec("sexo_cod", "string", True, "Código demográfico estándar (SEXO:F, SEXO:U)."),
        FieldSpec("edad_victima_raw", "string", False, "Etiqueta cruda de edad/rango etario."),
        FieldSpec("rango_etario_cod", "string", False, "Código canónico en rangos_etarios."),
        FieldSpec("relacion_agresor_raw", "string", False, "Vínculo crudo víctima-agresor."),
        FieldSpec("relacion_agresor_cod", "string", False, "Código canónico en relacion_agresor."),
        FieldSpec("numero_hijos_raw", "string", False, "Valor crudo de número de hijos."),
        FieldSpec(
            "numero_hijos_num", "integer", False, "Número entero de hijos cuando es numérico."
        ),
        FieldSpec("causa_muerte_raw", "string", False, "Causa de muerte cruda reportada en st/v1."),
        FieldSpec(
            "causa_muerte_cod", "string", False, "Código canónico en causas_muerte_violenta."
        ),
        FieldSpec(
            "departamento_raw",
            "string",
            False,
            "Departamento crudo (incluye 13 valores desplazados de 2024 preservados sin descarte).",
        ),
        FieldSpec(
            "codigo_ine_departamento",
            "string",
            False,
            "Código INE-DPA departamental 01-09 (vacío en filas desplazadas en cuarentena 1:0).",
        ),
        FieldSpec(
            "municipio_raw",
            "string",
            False,
            "Municipio crudo (incluye valores numéricos desplazados de 2013 en cuarentena).",
        ),
        FieldSpec(
            "codigo_ine_municipio",
            "string",
            False,
            "Código INE-DPA municipal de 6 dígitos (vacío cuando no existe equivalencia exacta).",
        ),
        FieldSpec("estado_causa_raw", "string", False, "Estado procesal crudo de la causa."),
        FieldSpec(
            "estado_causa_cod", "string", False, "Código canónico en estados_causa_judicial."
        ),
        FieldSpec("cantidad", "integer", True, "Cantidad de casos agrupados en la combinación."),
        FieldSpec(
            "es_registro_cuarentena",
            "boolean",
            True,
            "Indicador booleano de registro con defecto de desplazamiento o sin mapeo 1:0.",
        ),
        FieldSpec("motivo_cuarentena", "string", False, "Clasificación del motivo de cuarentena."),
        FieldSpec("fuente_origen", "string", True, "Endpoint origen (st/v1/obtener-dataset)."),
    ),
    "delitos_ley348": (
        FieldSpec("anio", "integer", True, "Año calendario de las denuncias (2013-2026)."),
        FieldSpec(
            "nivel_territorial",
            "string",
            True,
            "Nivel territorial: nacional o departamento (nunca sumar ambos niveles).",
            enum=("departamento", "nacional"),
        ),
        FieldSpec("territorio_raw", "string", True, "Nombre crudo de Bolivia o del departamento."),
        FieldSpec(
            "codigo_ine_departamento",
            "string",
            False,
            "Código INE-DPA departamental 01-09 (vacío en filas de nivel nacional).",
        ),
        FieldSpec("delito_raw", "string", True, "Denominación cruda del delito Ley N° 348."),
        FieldSpec("delito_cod", "string", True, "Código canónico en delitos_genero."),
        FieldSpec(
            "esquema_taxonomico",
            "string",
            True,
            "Versión taxonómica vigente (ley348_2013_2025 o ley348_2026).",
            enum=("ley348_2013_2025", "ley348_2026"),
        ),
        FieldSpec("cantidad", "integer", True, "Número entero reparado de denuncias registradas."),
        FieldSpec(
            "fue_reparado",
            "boolean",
            True,
            "Verdadero si la celda fue corregida por reconciliación de sumas o decimales.",
        ),
        FieldSpec("fuente_origen", "string", True, "Gráfico o planilla de origen verificada."),
    ),
    "infanticidios": (
        FieldSpec("anio", "integer", True, "Año calendario del registro (2014-2026)."),
        FieldSpec("dimension", "string", True, "Eje de desagregación del tablero de infanticidio."),
        FieldSpec("categoria_raw", "string", True, "Etiqueta original publicada."),
        FieldSpec("categoria_canonica", "string", True, "Código canónico homologado."),
        FieldSpec(
            "codigo_ine_departamento",
            "string",
            False,
            "Código INE-DPA departamental 01-09 cuando aplica desagregación territorial.",
        ),
        FieldSpec("cantidad", "integer", True, "Número entero de casos de infanticidio."),
        FieldSpec("fuente_origen", "string", True, "Tabla horizontal segmentada o gráfico fuente."),
    ),
    "acoso_politico": (
        FieldSpec("anio", "integer", True, "Año calendario del reporte (2016-2026)."),
        FieldSpec(
            "fuente_institucional",
            "string",
            True,
            "Entidad reportante (ACOBOL, OEP o Ministerio Público).",
            enum=("ACOBOL", "Ministerio Público", "OEP"),
        ),
        FieldSpec("dimension", "string", True, "Dimensión analítica reportada."),
        FieldSpec("categoria_raw", "string", True, "Etiqueta original de la categoría."),
        FieldSpec(
            "categoria_canonica", "string", True, "Código canónico de departamento/cargo/causa."
        ),
        FieldSpec(
            "codigo_ine_departamento",
            "string",
            False,
            "Código INE-DPA departamental 01-09 cuando la dimensión es departamental.",
        ),
        FieldSpec("cantidad", "integer", True, "Cantidad de denuncias o casos registrados."),
        FieldSpec("fuente_origen", "string", True, "Tabla o gráfico fuente en el Observatorio."),
    ),
    "trata_y_trafico": (
        FieldSpec("anio", "integer", True, "Año del reporte de Trata y Tráfico Ley N° 263 (2026)."),
        FieldSpec(
            "periodo_corte", "string", True, "Intervalo de corte reportado (2026-01-01/2026-11-30)."
        ),
        FieldSpec("departamento_raw", "string", True, "Nombre crudo del departamento."),
        FieldSpec("codigo_ine_departamento", "string", True, "Código INE-DPA departamental 01-09."),
        FieldSpec("delito_raw", "string", True, "Denominación cruda del delito Ley N° 263."),
        FieldSpec("delito_cod", "string", True, "Código canónico en delitos_genero."),
        FieldSpec("cantidad", "integer", True, "Número de denuncias registradas."),
        FieldSpec("fuente_origen", "string", True, "Identificador del gráfico wpDataChart origen."),
    ),
    "auditorias_juridicas": (
        FieldSpec("anio", "integer", True, "Gestión de auditorías jurídicas (2021)."),
        FieldSpec(
            "nivel_territorial",
            "string",
            True,
            "Nivel territorial: departamento o nacional (Oficina Nacional).",
            enum=("departamento", "nacional"),
        ),
        FieldSpec("territorio_raw", "string", True, "Departamento u Oficina Nacional."),
        FieldSpec(
            "codigo_ine_departamento",
            "string",
            False,
            "Código INE-DPA 01-09 (vacío en Oficina Nacional, mapeo 1:0).",
        ),
        FieldSpec(
            "tipo_actuacion",
            "string",
            True,
            "Tipo de actuación desambiguado (auditoria_juridica o control_fiscalizacion).",
            enum=("auditoria_juridica", "control_fiscalizacion"),
        ),
        FieldSpec("actuaciones_realizadas", "integer", True, "Cantidad de actuaciones ejecutadas."),
        FieldSpec(
            "servidores_resp_disciplinaria",
            "integer",
            True,
            "Servidores judiciales con indicios de responsabilidad disciplinaria.",
        ),
        FieldSpec(
            "servidores_resp_penal",
            "integer",
            True,
            "Servidores judiciales con indicios de responsabilidad penal.",
        ),
        FieldSpec("fuente_origen", "string", True, "Tabla wdtable_28 y planilla verificada."),
    ),
    "capacitaciones_eje": (
        FieldSpec("anio", "integer", True, "Año calendario de capacitación (2016-2021)."),
        FieldSpec(
            "dimension",
            "string",
            True,
            (
                "Eje de medición: personal_capacitado, personal_en_funciones "
                "(desagregado por cargo en gráficos EJE/DATASET-EJE.xlsx), "
                "total_anual_capacitado y total_anual_en_funciones (resumen anual wdtable_29)."
            ),
            enum=(
                "personal_capacitado",
                "personal_en_funciones",
                "total_anual_capacitado",
                "total_anual_en_funciones",
            ),
        ),
        FieldSpec("cargo_judicial_raw", "string", True, "Denominación cruda del cargo judicial."),
        FieldSpec(
            "cargo_judicial_cod",
            "string",
            True,
            "Código canónico del cargo en EJE (o EJE_TOTAL para totales anuales wdtable_29).",
        ),
        FieldSpec(
            "cantidad",
            "integer",
            True,
            (
                "Recuento entero no negativo de servidores judiciales capacitados o en funciones "
                "(reparados puntos de millar españoles '1.178' -> 1178 en wdtable_29)."
            ),
        ),
        FieldSpec("fuente_origen", "string", True, "Tabla wdtable_29 y gráficos/planilla EJE."),
    ),
    "personal_tcp": (
        FieldSpec("anio", "integer", True, "Año de corte del registro de personal TCP (2022)."),
        FieldSpec("cargo_tcp_raw", "string", True, "Denominación cruda del cargo en el TCP."),
        FieldSpec("cargo_tcp_cod", "string", True, "Código canónico en cargos_tcp."),
        FieldSpec("sexo_raw", "string", True, "Etiqueta original de sexo (Mujeres, Varones)."),
        FieldSpec("sexo_cod", "string", True, "Código demográfico estándar (SEXO:F, SEXO:M)."),
        FieldSpec("cantidad", "integer", True, "Número de servidores públicos en el cargo."),
        FieldSpec("fuente_origen", "string", True, "Planilla DATASET-TCP verificada."),
    ),
    "biblioteca_juridica": (
        FieldSpec(
            "record_id", "string", True, "Identificador único compuesto del registro.", unique=True
        ),
        FieldSpec(
            "biblioteca",
            "string",
            True,
            (
                "Colección documental (normas, jurisprudencia, "
                "jurisprudencia_relevante, recomendaciones)."
            ),
        ),
        FieldSpec("id_biblioteca", "string", True, "Identificador interno publicado por cont/v1."),
        FieldSpec(
            "subcategoria", "string", True, "Ámbito geográfico o institucional de la colección."
        ),
        FieldSpec("titulo", "string", True, "Título normalizado NFC del documento jurídico."),
        FieldSpec("tipo_norma", "string", False, "Clasificación de norma (Específica o General)."),
        FieldSpec("tema", "string", False, "Etiqueta temática original."),
        FieldSpec("tema_code", "string", False, "Código canónico en materias_juridicas."),
        FieldSpec("subtema", "string", False, "Subtema jurídico asignado."),
        FieldSpec("sistema_ddhh", "string", False, "Sistema de protección de derechos humanos."),
        FieldSpec("sistema_ddhh_code", "string", False, "Código canónico en sistemas_ddhh."),
        FieldSpec("comite", "string", False, "Comité u órgano internacional emisor."),
        FieldSpec("comite_code", "string", False, "Código canónico del comité en sistemas_ddhh."),
        FieldSpec("pais", "string", False, "País de origen de la norma o resolución."),
        FieldSpec("tribunal", "string", False, "Tribunal emisor cuando corresponde."),
        FieldSpec("organo", "string", False, "Órgano emisor de la resolución o norma."),
        FieldSpec("nro_sentencia", "string", False, "Número o código de sentencia."),
        FieldSpec("fecha", "date", False, "Fecha ISO YYYY-MM-DD de emisión cuando consta."),
        FieldSpec("anio", "integer", False, "Año calendario extraído del registro."),
        FieldSpec("resumen", "string", False, "Resumen analítico del documento."),
        FieldSpec(
            "texto_extracto", "string", False, "Extracto textual saneado sin IPI ni prefijos."
        ),
        FieldSpec("pdf_url", "string", False, "URL directa verificada del PDF principal."),
        FieldSpec("pdf_urls_all", "string", False, "Lista de URLs directas asociadas al registro."),
        FieldSpec("pdf_count", "integer", True, "Número de archivos PDF enlazados."),
        FieldSpec("archivo_nombre", "string", False, "Nombre del archivo PDF principal."),
    ),
    "concurso_sentencias": (
        FieldSpec(
            "id_sentencia",
            "string",
            True,
            "Identificador único de sentencia premiada.",
            unique=True,
        ),
        FieldSpec("anio", "integer", False, "Año de emisión (vacío cuando el origen registró 0)."),
        FieldSpec("fecha_envio", "string", True, "Marca temporal de envío (YYYY-MM-DD HH:MM:SS)."),
        FieldSpec("estado", "string", True, "Estado en el concurso (premiada)."),
        FieldSpec("materia", "string", True, "Materia jurisdiccional original."),
        FieldSpec("materia_code", "string", True, "Código canónico en materias_juridicas."),
        FieldSpec("tipo_resolucion_raw", "string", True, "Tipo de resolución original."),
        FieldSpec("tipo_resolucion", "string", True, "Tipo de resolución normalizado."),
        FieldSpec("titulo", "string", True, "Título de la sentencia premiada."),
        FieldSpec("descriptores", "string", False, "Descriptores jurídicos y de género."),
        FieldSpec("dictada", "string", True, "Autoridad o juzgado que dictó la resolución."),
        FieldSpec("autoridades", "string", False, "Autoridades jurisdiccionales consignadas."),
        FieldSpec("resumen", "string", False, "Síntesis jurídica de la resolución."),
        FieldSpec("hechos", "string", True, "Resumen fáctico del caso."),
        FieldSpec("analisis", "string", False, "Análisis con perspectiva de género."),
        FieldSpec("decision_resumen", "string", True, "Parte resolutiva resumida."),
        FieldSpec("pdf_url", "string", False, "URL directa verificada del PDF de la sentencia."),
        FieldSpec("archivo_nombre", "string", False, "Nombre del archivo PDF enlazado."),
    ),
    "jurisprudencia_tsj_tcp": (
        FieldSpec("institucion", "string", True, "Tribunal emisor (TSJ o TCP)."),
        FieldSpec(
            "institucion_code", "string", True, "Código canónico en instituciones_judiciales."
        ),
        FieldSpec(
            "coleccion", "string", True, "Colección documental del portal /jurisprudencia-2/."
        ),
        FieldSpec("anio", "integer", True, "Año de la resolución (2021-2026)."),
        FieldSpec("departamento_raw", "string", True, "Etiqueta original del departamento."),
        FieldSpec("departamento", "string", True, "Nombre canónico del departamento."),
        FieldSpec("codigo_ine_departamento", "string", True, "Código INE-DPA departamental 01-09."),
        FieldSpec("sala", "string", False, "Sala especializada del TSJ (vacío en TCP)."),
        FieldSpec(
            "codigo_resolucion",
            "string",
            True,
            "Código de auto supremo o sentencia constitucional.",
        ),
        FieldSpec("archivo_nombre", "string", True, "Nombre del archivo PDF indexado."),
        FieldSpec(
            "tamano_etiqueta", "string", True, "Tamaño publicado en el directorio del portal."
        ),
        FieldSpec("pdf_url", "string", True, "URL directa única verificada del PDF.", unique=True),
    ),
    "publicaciones_dlp": (
        FieldSpec(
            "wp_post_id",
            "string",
            True,
            "Identificador de entrada WordPress dlp_document.",
            unique=True,
        ),
        FieldSpec("slug", "string", True, "Slug estable de la publicación.", unique=True),
        FieldSpec("titulo", "string", True, "Título normalizado de la publicación."),
        FieldSpec("categoria_id", "string", True, "Identificador numérico de categoría DLP."),
        FieldSpec("categoria", "string", True, "Nombre de categoría documental NFC."),
        FieldSpec("resumen", "string", True, "Descripción limpia de la publicación (sin spam)."),
        FieldSpec("autor", "string", False, "Autoría institucional declarada."),
        FieldSpec("tamano_etiqueta", "string", False, "Etiqueta de tamaño de archivo."),
        FieldSpec("descargas", "integer", True, "Contador de descargas capturado en el corte."),
        FieldSpec("mime_type", "string", False, "Tipo MIME del archivo enlazado."),
        FieldSpec("archivo_nombre", "string", False, "Nombre de archivo del documento."),
        FieldSpec("file_url", "string", True, "URL directa del archivo descargable."),
        FieldSpec("document_url", "string", True, "URL de la ficha documental en el Observatorio."),
        FieldSpec("thumbnail_url", "string", True, "URL de la miniatura de portada."),
    ),
    "directorio_atencion": (
        FieldSpec(
            "oficina_id",
            "string",
            True,
            "Identificador único de oficina o línea gratuita.",
            unique=True,
        ),
        FieldSpec("table_id", "integer", True, "Identificador de Ninja Table de origen."),
        FieldSpec(
            "institucion", "string", True, "Institución de atención (FELCV, MP, SEPDAVI, SEPDEP)."
        ),
        FieldSpec(
            "institucion_code", "string", True, "Código canónico en instituciones_judiciales."
        ),
        FieldSpec(
            "tipo_registro",
            "string",
            True,
            "Tipo de punto de atención (oficina física o linea_gratuita).",
            enum=("linea_gratuita", "oficina"),
        ),
        FieldSpec("nombre_oficina_raw", "string", True, "Denominación cruda en Ninja Tables."),
        FieldSpec(
            "nombre_oficina", "string", True, "Denominación normalizada del punto de atención."
        ),
        FieldSpec("departamento", "string", True, "Departamento o cobertura Nacional."),
        FieldSpec(
            "codigo_ine_departamento",
            "string",
            False,
            "Código INE-DPA 01-09 (vacío únicamente en oficina_id=109 Nacional).",
        ),
        FieldSpec("municipio_raw", "string", False, "Municipio o localidad consignada."),
        FieldSpec(
            "codigo_ine_municipio", "string", False, "Código INE-DPA municipal de 6 dígitos."
        ),
        FieldSpec("direccion", "string", False, "Dirección física declarada."),
        FieldSpec("telefono", "string", False, "Teléfono o línea gratuita de contacto."),
        FieldSpec("whatsapp_url", "string", False, "Enlace de contacto WhatsApp cuando existe."),
        FieldSpec("google_maps_url", "string", False, "URL de ubicación en Google Maps."),
        FieldSpec("lat", "number", False, "Latitud decimal WGS84 extraída de Google Maps."),
        FieldSpec("lon", "number", False, "Longitud decimal WGS84 extraída de Google Maps."),
    ),
}


def _build_table_schema(fields: tuple[FieldSpec, ...]) -> dict[str, Any]:
    schema_fields: list[dict[str, Any]] = []
    for f in fields:
        entry: dict[str, Any] = {
            "name": f.name,
            "type": f.ftype,
            "description": f.description,
        }
        constraints: dict[str, Any] = {}
        if f.required:
            constraints["required"] = True
        if f.unique:
            constraints["unique"] = True
        if f.enum:
            constraints["enum"] = list(f.enum)
        if constraints:
            entry["constraints"] = constraints
        schema_fields.append(entry)
    return {
        "fields": schema_fields,
        "missingValues": [""],
    }


def _odcs_types(ftype: str) -> tuple[str, str]:
    mapping = {
        "string": ("string", "VARCHAR"),
        "integer": ("integer", "BIGINT"),
        "number": ("number", "DOUBLE"),
        "boolean": ("boolean", "BOOLEAN"),
        "date": ("date", "DATE"),
    }
    return mapping[ftype]


def _build_odcs_contract(slug: str, fields: tuple[FieldSpec, ...]) -> dict[str, Any]:
    props: list[dict[str, Any]] = []
    for f in fields:
        logical, physical = _odcs_types(f.ftype)
        prop: dict[str, Any] = {
            "name": f.name,
            "logicalType": logical,
            "physicalType": physical,
            "required": f.required,
            "description": f.description,
        }
        if f.unique:
            prop["unique"] = True
        props.append(prop)
    return {
        "apiVersion": "v3.0.2",
        "kind": "DataContract",
        "id": f"urn:obs-oj:contract:{slug}",
        "version": "1.0.0",
        "status": "active",
        "name": slug,
        "schema": [
            {
                "name": slug,
                "logicalType": "object",
                "physicalType": "table",
                "physicalName": f"data/{slug}.csv",
                "properties": props,
            }
        ],
    }


def get_resource_fields(group: str, slug: str) -> tuple[FieldSpec, ...]:
    """Return the canonical Plane 0 FieldSpec tuple for a given (group, slug)."""
    if group == "datasets":
        if slug not in DATASET_FIELDS:
            raise ValueError(f"Unknown dataset slug for Plane 0 schema: {slug!r}")
        return DATASET_FIELDS[slug]
    if group == "classifications":
        return _classification_fields()
    if group == "crosswalks":
        return _crosswalk_fields()
    raise ValueError(f"Unknown Plane 0 resource group: {group!r}")


def validate_csv_against_schema(csv_path: Path, fields: tuple[FieldSpec, ...]) -> int:
    """Validate UTF-8, NUL-free, header, row width, non-empty, and all FieldSpec cell rules."""
    raw_bytes = csv_path.read_bytes()
    if b"\x00" in raw_bytes:
        raise ValueError(f"NUL byte detected in CSV {csv_path}")
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8 in CSV {csv_path}: {exc}") from exc

    ipi_hit = scan_ipi(text)
    if ipi_hit:
        raise ValueError(f"IPI artifact detected in CSV {csv_path}: {ipi_hit}")

    expected = [f.name for f in fields]
    field_index = {f.name: idx for idx, f in enumerate(fields)}
    vf_idx = field_index.get("valid_from")
    vt_idx = field_index.get("valid_to")
    check_interval = vf_idx is not None and vt_idx is not None
    card_idx = field_index.get("cardinality")
    tgt_idx = field_index.get("target_code")
    rule_idx = field_index.get("rule_ref")
    check_crosswalk_semantics = card_idx is not None and tgt_idx is not None

    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader, None)
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV in {csv_path}: {exc}") from exc
    if header != expected:
        raise ValueError(
            f"CSV header mismatch for {csv_path}: expected {expected}, got {header}"
        )

    unique_seen: dict[int, set[str]] = {idx: set() for idx, f in enumerate(fields) if f.unique}
    row_count = 0
    try:
        for line_no, row in enumerate(reader, start=2):
            row_count += 1
            if len(row) != len(fields):
                raise ValueError(
                    f"Ragged CSV row in {csv_path} at line {line_no}: "
                    f"expected {len(fields)} columns, got {len(row)}"
                )
            parsed_dates: dict[int, datetime.date] = {}
            for col_idx, (cell, fspec) in enumerate(zip(row, fields, strict=True)):
                if cell == "" or (fspec.required and cell.strip() == ""):
                    if fspec.required:
                        raise ValueError(
                            f"Missing required value for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        )
                    continue
                if fspec.enum and cell not in fspec.enum:
                    raise ValueError(
                        f"Invalid enum value {cell!r} for {fspec.name!r} "
                        f"in {csv_path} line {line_no} (allowed: {list(fspec.enum)})"
                    )
                if fspec.unique:
                    seen = unique_seen[col_idx]
                    if cell in seen:
                        raise ValueError(
                            f"Duplicate unique key {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        )
                    seen.add(cell)
                if fspec.ftype == "string":
                    if is_formula_cell(cell):
                        raise ValueError(
                            f"Formula-like cell {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        )
                elif fspec.ftype == "integer":
                    if not _INT_CELL_RE.fullmatch(cell):
                        raise ValueError(
                            f"Invalid integer {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        )
                    ival = int(cell)
                    if not (_INT64_MIN <= ival <= _INT64_MAX):
                        raise ValueError(
                            f"Integer {cell!r} out of signed 64-bit BIGINT range for "
                            f"{fspec.name!r} in {csv_path} line {line_no}"
                        )
                elif fspec.ftype == "number":
                    if not _NUMBER_CELL_RE.fullmatch(cell):
                        raise ValueError(
                            f"Invalid number {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        )
                    try:
                        num = float(cell)
                    except ValueError as exc:
                        raise ValueError(
                            f"Invalid number {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        ) from exc
                    if not math.isfinite(num):
                        raise ValueError(
                            f"Non-finite number {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        )
                elif fspec.ftype == "boolean":
                    if cell not in ("true", "false"):
                        raise ValueError(
                            f"Invalid boolean {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        )
                elif fspec.ftype == "date":
                    if not _ISO_DATE_RE.fullmatch(cell):
                        raise ValueError(
                            f"Invalid ISO date {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        )
                    try:
                        parsed_dates[col_idx] = datetime.date.fromisoformat(cell)
                    except ValueError as exc:
                        raise ValueError(
                            f"Invalid ISO date {cell!r} for {fspec.name!r} "
                            f"in {csv_path} line {line_no}"
                        ) from exc

            if check_interval and vf_idx in parsed_dates and vt_idx in parsed_dates:
                vf_date = parsed_dates[vf_idx]
                vt_date = parsed_dates[vt_idx]
                if vt_date <= vf_date:
                    raise ValueError(
                        f"Invalid half-open interval [{vf_date.isoformat()}, "
                        f"{vt_date.isoformat()}) in {csv_path} line {line_no}"
                    )

            if check_crosswalk_semantics:
                assert card_idx is not None and tgt_idx is not None
                cardinality = row[card_idx]
                target_code = row[tgt_idx]
                if cardinality == "1:0":
                    if target_code != "":
                        raise ValueError(
                            f"Crosswalk 1:0 row must have empty target_code "
                            f"(got {target_code!r}) in {csv_path} line {line_no}"
                        )
                    if rule_idx is not None and not row[rule_idx].strip():
                        raise ValueError(
                            f"Crosswalk 1:0 row requires non-empty rule_ref "
                            f"in {csv_path} line {line_no}"
                        )
                elif cardinality in ("1:1", "N:1") and not target_code.strip():
                    raise ValueError(
                        f"Crosswalk {cardinality} row requires non-empty target_code "
                        f"in {csv_path} line {line_no}"
                    )
    except csv.Error as exc:
        raise ValueError(f"Malformed CSV in {csv_path}: {exc}") from exc

    if row_count < 1:
        raise ValueError(f"CSV {csv_path} contains zero data rows")
    return row_count


def _verify_csv_header_and_count(csv_path: Path, fields: tuple[FieldSpec, ...]) -> int:
    return validate_csv_against_schema(csv_path, fields)


def _emit_group(
    processed_dir: Path,
    odkn_dir: Path,
    group: str,
    slugs: tuple[str, ...],
    field_lookup: dict[str, tuple[FieldSpec, ...]],
    package_name: str,
    package_title: str,
    package_description: str,
    odcs_slugs: frozenset[str] = frozenset(),
) -> tuple[tuple[str, str, int], dict[str, ResourceArtifact]]:
    group_dir = odkn_dir / group
    data_dir = group_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    resources_meta: list[dict[str, Any]] = []
    artifacts: dict[str, ResourceArtifact] = {}

    for slug in slugs:
        fields = field_lookup[slug]
        src_csv = processed_dir / group / f"{slug}.csv"
        if not src_csv.exists():
            raise FileNotFoundError(f"Missing processed CSV required for ODKN build: {src_csv}")

        dst_csv = data_dir / f"{slug}.csv"
        csv_sha, csv_size = copy_csv_deterministic(src_csv, dst_csv)
        row_count = _verify_csv_header_and_count(dst_csv, fields)

        schema_path = group_dir / f"{slug}.schema.json"
        schema_sha, schema_size = write_json_lf(schema_path, _build_table_schema(fields))

        odcs_rel: str | None = None
        odcs_sha: str | None = None
        odcs_size: int | None = None
        if slug in odcs_slugs:
            odcs_path = group_dir / f"{slug}.odcs.yaml"
            odcs_sha, odcs_size = write_yaml_lf(odcs_path, _build_odcs_contract(slug, fields))
            odcs_rel = f"{group}/{slug}.odcs.yaml"

        resources_meta.append(
            {
                "name": slug,
                "path": f"data/{slug}.csv",
                "format": "csv",
                "mediatype": "text/csv",
                "encoding": "utf-8",
                "bytes": csv_size,
                "hash": f"sha256:{csv_sha}",
                "schema": f"{slug}.schema.json",
            }
        )

        artifacts[f"{group}/{slug}"] = ResourceArtifact(
            group=group,
            slug=slug,
            csv_rel_path=f"{group}/data/{slug}.csv",
            csv_sha256=csv_sha,
            csv_byte_size=csv_size,
            row_count=row_count,
            schema_rel_path=f"{group}/{slug}.schema.json",
            schema_sha256=schema_sha,
            schema_byte_size=schema_size,
            odcs_rel_path=odcs_rel,
            odcs_sha256=odcs_sha,
            odcs_byte_size=odcs_size,
        )

    datapackage_doc: dict[str, Any] = {
        "$schema": "https://datapackage.org/profiles/2.0/datapackage.json",
        "name": package_name,
        "title": package_title,
        "description": package_description,
        "licenses": [
            {
                "name": BUNDLE_LICENSE,
                "path": "https://creativecommons.org/licenses/by/4.0/",
                "title": "Creative Commons Attribution 4.0 International",
            }
        ],
        "resources": resources_meta,
    }
    dp_path = group_dir / "datapackage.yaml"
    dp_sha, dp_size = write_yaml_lf(dp_path, datapackage_doc)
    return (f"{group}/datapackage.yaml", dp_sha, dp_size), artifacts


def build_plane0(processed_dir: Path, odkn_dir: Path) -> Plane0Manifest:
    """Emit all Plane 0 CSV distributions, Frictionless Data Packages, schemas, and ODCS files."""
    datapackages: dict[str, tuple[str, str, int]] = {}
    all_resources: dict[str, ResourceArtifact] = {}

    dp_ds, res_ds = _emit_group(
        processed_dir=processed_dir,
        odkn_dir=odkn_dir,
        group="datasets",
        slugs=DATASET_SLUGS,
        field_lookup=DATASET_FIELDS,
        package_name="obs-organo-judicial-datasets",
        package_title="Observatorio de Justicia y Género — Conjuntos de Datos (Tier 1 + Tier 2)",
        package_description=(
            "15 tablas normalizadas (UTF-8 sin BOM, LF) derivadas de tableros estadísticos, "
            "microdatos st/v1 y registros jurídicos/directorio del Órgano Judicial de Bolivia."
        ),
        odcs_slugs=frozenset(PRIMARY_ODCS_DATASETS),
    )
    datapackages["datasets"] = dp_ds
    all_resources.update(res_ds)

    cls_fields = _classification_fields()
    dp_cls, res_cls = _emit_group(
        processed_dir=processed_dir,
        odkn_dir=odkn_dir,
        group="classifications",
        slugs=CLASSIFICATION_SLUGS,
        field_lookup={slug: cls_fields for slug in CLASSIFICATION_SLUGS},
        package_name="obs-organo-judicial-classifications",
        package_title="Observatorio de Justicia y Género — Clasificaciones Controladas",
        package_description=(
            "11 clasificaciones controladas con vigencia temporal semiabierta "
            "[valid_from, valid_to) para delitos, estados, causas y taxonomías jurídicas."
        ),
    )
    datapackages["classifications"] = dp_cls
    all_resources.update(res_cls)

    cw_fields = _crosswalk_fields()
    dp_cw, res_cw = _emit_group(
        processed_dir=processed_dir,
        odkn_dir=odkn_dir,
        group="crosswalks",
        slugs=CROSSWALK_SLUGS,
        field_lookup={slug: cw_fields for slug in CROSSWALK_SLUGS},
        package_name="obs-organo-judicial-crosswalks",
        package_title="Observatorio de Justicia y Género — Correspondencias XKOS (Crosswalks)",
        package_description=(
            "8 tablas de correspondencia determinista (1:1, N:1 y 1:0 explícito) hacia "
            "datos-bo/ine-dpa, obscd y taxonomías canónicas internas."
        ),
    )
    datapackages["crosswalks"] = dp_cw
    all_resources.update(res_cw)

    return Plane0Manifest(datapackages=datapackages, resources=all_resources)
