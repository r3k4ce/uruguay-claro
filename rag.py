"""Hybrid Agentic RAG orchestrator using DeepSeek V4.1 Flash 1214 via OpenRouter.

Supports:
- Source scope filtering: all | leyes | presupuesto | catalogo
- Numbered 1-based inline citations [1], [2] linked to exact IMPO/MEF/CKAN sources
- Real-time SSE streaming with step progress, tool-call accumulation, and follow-up parsing
- Safe fallback non-streaming entrypoint run_rag_chat()
"""

from __future__ import annotations

import concurrent.futures
import csv
import html
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

from env_loader import load_dotenv

load_dotenv()

from db import (
    PRESUPUESTO_GASTOS_SOURCE_URL,
    _norm_text,
    clean_html,
    get_article_neighbors,
    get_conn,
    query_budget,
    query_compras_estatales,
    query_headcount,
    query_parlamento_comisiones,
    query_parlamento_diputados,
    query_parlamento_remuneraciones,
    query_salud_prestadores,
    search_articles,
    search_articles_hybrid,
    search_cached_catalog,
    search_datasets_hybrid,
    search_jutep,
    search_parlamento_diarios,
    search_parlamento_pedidos,
    search_tramites_hybrid,
)
from calculos_uy import ejecutar_calculo_uruguay
from economia import fetch_bcu_rates, fetch_macro_indicators
from fuentes_estado import (
    fetch_arce_rss_live,
    fetch_diario_oficial_live,
    get_uruguay_concursa_detail,
    read_jutep_pdf_live,
    search_bjn_live,
    search_uruguay_concursa_live,
)
from fuentes_institucionales import (
    fetch_parametros_oficiales_live,
    find_and_read_impo_norm_live,
    search_consejos_salarios_live,
    search_defensa_consumidor_live,
    search_tcr_live,
    search_uaip_live,
)
from documentos_oficiales import read_official_document_live
from escritos_uy import redactar_escrito_oficial
from fuentes_servicios import (
    fetch_inumet_alertas_live,
    fetch_tarifas_publicas_live,
    search_centros_anep_live,
    search_cobertura_salud_live,
    search_rupe_live,
    search_seguridad_mi_live,
)
from mapa_estado import lookup_mapa_estado, lookup_mecanismo_politico
from radiografia_uy import analizar_incentivos_publicos

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = os.environ.get("OPENROUTER_MODEL", "deepseek/deepseek-v4.1-flash-1214")
USER_AGENT = "Mozilla/5.0 (compatible; UruguayClaro/4.0; +civic-open-data)"
FOLLOWUP_MARKER = "---PREGUNTAS---"

TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "explorar_fuentes_oficiales",
            "description": (
                "Búsqueda panorámica en paralelo sobre TODAS las fuentes oficiales a la vez "
                "(leyes IMPO híbrido, presupuesto 2026, pedidos de informes y proyectos del Parlamento). "
                "Usala como primer paso cuando la pregunta ciudadana sea ambigua, amplia o pueda tocar "
                "más de un área (ej.: '¿cuánto es la multa?', '¿qué pasa con la seguridad?', '¿qué plazo tengo?')."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Tema o pregunta corta en español (acepta siglas uruguayas como MSP, MEF, ASSE, BPS, LUC).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_normativa",
            "description": (
                "Usa búsqueda híbrida (palabras clave BM25 + embeddings semánticos vectoriales) para encontrar "
                "artículos exactos dentro de la Constitución de la República y las leyes uruguayas "
                "ya indexadas desde IMPO — funciona tanto con términos jurídicos exactos como con descripciones "
                "cotidianas del ciudadano (por ejemplo: 18381 Acceso a la Información Pública, 18331 Datos Personales, "
                "17250 Defensa del Consumidor, 19823 Ética Pública, 17060 JUTEP, 19580 Violencia de Género, "
                "18191 Tránsito, 14219 Alquileres, 19210 Inclusión Financiera, 18566 Negociación Colectiva, "
                "19889 LUC, 20446 Presupuesto Nacional 2025-2029, 20130 Reforma Previsional, "
                "y leyes laborales clave: 12590 Licencia Anual, 12840 Aguinaldo, 10489/10570 Despido, "
                "15996 Horas Extras, 16101 Salario Vacacional, 18345 Licencias Especiales, "
                "18065 Trabajo Doméstico, 18561 Acoso Sexual Laboral, 5350 8 Horas, 18091 Prescripción Laboral)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Palabras clave o concepto jurídico a buscar (en español).",
                    },
                    "nro_norma": {
                        "type": "string",
                        "description": "Opcional: número de ley sin puntos (ej: '18381').",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de artículos a devolver (por defecto 8).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_presupuesto",
            "description": (
                "Ejecuta consultas SQL exactas sobre el Presupuesto Nacional de Uruguay 2025-2029 (MEF/CGN). "
                "Permite consultar gastos (2026-2029) o recursos/ingresos proyectados (2025-2029), agrupando "
                "por área programática, institución, tipo de gasto, programa o clase de ingreso."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "area": {
                        "type": "string",
                        "description": "Área programática exacta para desglosar por institución o programa sin mezclar otras áreas (ej: 'Educación', 'Salud', 'Vivienda', 'Seguridad Pública').",
                    },
                    "filtro": {
                        "type": "string",
                        "description": "Texto para filtrar (ej: 'Educación', 'Salud', 'ASSE', 'ANEP', 'Interior', 'IVA'). Vacío para ver todo.",
                    },
                    "agrupar_por": {
                        "type": "string",
                        "enum": [
                            "area",
                            "institucion",
                            "tipo_gasto",
                            "programa",
                            "unidad_ejecutora",
                            "capitulo",
                            "clase",
                            "agrupador",
                            "destino",
                        ],
                        "description": "Campo por el cual agrupar los montos.",
                    },
                    "anio": {
                        "type": "integer",
                        "description": "Año a consultar: 2026, 2027, 2028 o 2029 (y 2025 para recursos).",
                    },
                    "tabla": {
                        "type": "string",
                        "enum": ["gastos", "recursos"],
                        "description": "'gastos' (por defecto) o 'recursos' (ingresos fiscales).",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad de grupos a devolver (por defecto 12).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_puestos_publicos",
            "description": (
                "Consulta exacta sobre puestos de trabajo y salarios mensuales brutos en $U de la Administración Central "
                "y organismos del Presupuesto Nacional 2025 (`importe_mensual_uyu` y `promedio_por_puesto_uyu`). "
                "Incluye cargos políticos (Escalafón 'P': Presidente de la República, Ministros de Estado, Subsecretarios, "
                "Director de OPP) y de particular confianza (Escalafón 'Q'). "
                "Tip: para saber cuánto cobran cargos políticos, usá escalafon='P' o 'Q' con agrupar_por='denominacion'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filtro": {
                        "type": "string",
                        "description": "Texto opcional para filtrar por organismo, unidad ejecutora, programa o cargo.",
                    },
                    "escalafon": {
                        "type": "string",
                        "description": "Código exacto de escalafón opcional: 'P' (políticos), 'Q' (particular confianza), 'A' (profesional), 'L' (policial), 'K' (militar), etc.",
                    },
                    "agrupar_por": {
                        "type": "string",
                        "enum": ["institucion", "ue", "programa", "escalafon", "regimen", "denominacion"],
                        "description": "Campo para agrupar los puestos (por defecto 'institucion'; usá 'denominacion' para ver sueldos por cargo).",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de resultados (por defecto 15).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_catalogo_datos",
            "description": (
                "Busca en vivo en el Catálogo Nacional de Datos Abiertos de Uruguay (catalogodatos.gub.uy) "
                "más de 2.700 conjuntos de datos publicados por organismos públicos (ARCE, UAIP, JUTEP, OSE, "
                "Intendencia de Montevideo, SENACLAFT, BCU, INE, etc.)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Tema o institución a buscar (ej: 'proveedores RUPE', 'declaraciones juradas', 'reclamos').",
                    },
                    "solo_transparencia": {
                        "type": "boolean",
                        "description": "Si es true, restringe la búsqueda a la categoría Transparencia.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de datasets a devolver (por defecto 6).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_norma_impo",
            "description": (
                "Busca y consulta EN VIVO cualquier ley, código, decreto o la Constitución de Uruguay directamente en IMPO "
                "(impo.com.uy) aunque NO esté en las 36 normas locales. Acepta número y año (`nro`, `anio`) o simplemente el "
                "tema/nombre (`query`, ej: 'teletrabajo', 'alquileres', 'defensa del consumidor', 'propiedad horizontal'). "
                "Siempre devuelve las **notas de vigencia, reformas y derogaciones** (`notas_vigencia` y `referencias_norma`)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tipo": {
                        "type": "string",
                        "enum": ["leyes", "decretos", "decretos-ley", "codigos", "constitucion"],
                        "description": "Tipo de norma en IMPO (por defecto 'leyes').",
                    },
                    "nro": {
                        "type": "string",
                        "description": "Opcional: número de la norma sin puntos (ej: '19978', '17250', '150').",
                    },
                    "anio": {
                        "type": "integer",
                        "description": "Opcional: año de la norma de 4 dígitos (ej: 2021, 2000, 2012).",
                    },
                    "articulo": {
                        "type": "string",
                        "description": "Opcional: número de artículo exacto a leer (ej: '5', '15').",
                    },
                    "query": {
                        "type": "string",
                        "description": "Tema o nombre de la ley si no conocés el número, o término para filtrar los artículos más relevantes.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_recurso_datos",
            "description": (
                "Consulta FILAS REALES dentro de un conjunto de datos abiertos oficial de Uruguay "
                "(por ejemplo RUPE proveedores del Estado, vínculos laborales ONSC, misiones oficiales JUTEP, "
                "asistencias del Senado o reclamos). Usala después de `buscar_catalogo_datos` pasando el "
                "`resource_id` de un recurso con `datastore_active: true` (o `url` oficial para archivos chicos)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "resource_id": {
                        "type": "string",
                        "description": "ID del recurso devuelto por `buscar_catalogo_datos` cuando `datastore_active` es true.",
                    },
                    "url": {
                        "type": "string",
                        "description": "Opcional: URL oficial directa (.gub.uy o catalogodatos.gub.uy) para leer archivos CSV/JSON chicos (<= 2 MB) si no tiene datastore_active.",
                    },
                    "q": {
                        "type": "string",
                        "description": "Texto a buscar dentro de las filas (ej: nombre de empresa, departamento, organismo).",
                    },
                    "filters": {
                        "type": "object",
                        "description": "Opcional: diccionario columna -> valor exacto (ej: {'departamento_prov': 'MONTEVIDEO'}).",
                    },
                    "titulo_recurso": {
                        "type": "string",
                        "description": "Nombre legible del conjunto de datos para la cita oficial.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de filas a devolver (por defecto 8, máx 20).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_parlamento",
            "description": (
                "Consulta datos abiertos oficiales del **Parlamento del Uruguay** (Poder Legislativo): "
                "remuneraciones nominales de Vicepresidente, Senadores, Diputados y funcionarios (`tipo='remuneraciones'`), "
                "proyectos de ley y resolución ingresados recientes (`tipo='proyectos'`, Legislatura 50), "
                "leyes promulgadas recientes con enlace directo a IMPO (`tipo='leyes_promulgadas'`), "
                "pedidos de informes recientes en vivo de AMBAS cámaras Senado y Diputados (`tipo='pedidos_en_vivo'`), "
                "llamados a sala / interpelaciones ministeriales recientes (`tipo='llamados_a_sala'`), "
                "búsqueda histórica sobre 2.858 pedidos de informes de Diputados con PDFs (`tipo='pedidos_informes'`), "
                "nómina de Diputados (`tipo='diputados'`), "
                "diarios de sesiones (`tipo='diarios_sesiones'`), "
                "y comisiones parlamentarias vigentes (`tipo='comisiones'`)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tipo": {
                        "type": "string",
                        "enum": [
                            "proyectos",
                            "leyes_promulgadas",
                            "pedidos_en_vivo",
                            "llamados_a_sala",
                            "pedidos_informes",
                            "remuneraciones",
                            "diputados",
                            "diarios_sesiones",
                            "comisiones",
                        ],
                        "description": "Tipo de información legislativa a consultar.",
                    },
                    "query": {
                        "type": "string",
                        "description": "Texto o palabras clave para buscar (ej: 'salud', 'licencias', 'Senador').",
                    },
                    "organismo": {
                        "type": "string",
                        "description": "Para pedidos_informes: organismo destinatario (ej: 'MSP', 'MEF', 'ASSE').",
                    },
                    "autor": {
                        "type": "string",
                        "description": "Para pedidos_informes: nombre o apellido del legislador autor.",
                    },
                    "camara": {
                        "type": "string",
                        "description": "Opcional: 'senado', 'diputados', 'asamblea' o 'All'.",
                    },
                    "partido": {
                        "type": "string",
                        "description": "Para diputados: partido político (ej: 'Frente Amplio', 'Nacional', 'Colorado').",
                    },
                    "departamento": {
                        "type": "string",
                        "description": "Para diputados: departamento (ej: 'Montevideo', 'Canelones', 'Maldonado').",
                    },
                    "asunto": {
                        "type": "string",
                        "description": "Para proyectos: número de asunto parlamentario opcional (ej: '176494').",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de resultados (por defecto 10).",
                    },
                },
                "required": ["tipo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_web",
            "description": (
                "Busca información actualizada en la web de Uruguay (sitios oficiales .gub.uy, entes públicos y prensa local). "
                "Usala cuando el ciudadano lo pida explícitamente (ej. 'buscá en la web', 'qué dice la prensa'), "
                "o cuando falte un dato vigente o contexto práctico que no esté en el corpus oficial "
                "(ej. valor actual de BPC/UR/UI, tarifas de UTE/OSE/ANTEL, trámites departamentales, comunicados recientes "
                "de BPS/DGI/MTSS, o cobertura de prensa local que aclare el estado real de una ley o noticia)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Consulta corta y clara en español (ej: 'valor BPC 2026 Uruguay BPS', 'Parlamento cierre año legislativo diciembre 2026').",
                    },
                    "enfoque": {
                        "type": "string",
                        "enum": ["mixto", "oficial", "prensa"],
                        "description": "'mixto' (por defecto: combina sitios oficiales y prensa local), 'oficial' (solo Estado y entes públicos) o 'prensa' (solo medios de prensa local uruguaya).",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Cantidad máxima de resultados (entre 3 y 6, por defecto 5).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_tramites_estado",
            "description": (
                "Búsqueda híbrida (palabras clave + semántica) sobre los ~2.000 trámites y servicios oficiales "
                "del Estado uruguayo (gub.uy / AGESIC). Devuelve qué es el trámite, requisitos exactos, "
                "costos, canales de atención, enlace directo para hacerlo en línea y organismo responsable "
                "(ej.: renovar cédula, pasaporte, partidas, jubilación BPS, carné de salud, libreta, trámites DGI/MTSS)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Nombre o descripción del trámite en español (ej: 'renovar cédula de identidad', 'partida de nacimiento', 'seguro de paro').",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de trámites a devolver (por defecto 5).",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_bcu",
            "description": (
                "Consulta cotizaciones OFICIALES en vivo e históricas directamente en el Banco Central del Uruguay (BCU): "
                "Dólar USA (billete e interbancario), Euro, Real brasileño, Peso argentino, "
                "Unidad Indexada (UI) y Unidad Reajustable (UR). "
                "Calcula variación porcentual entre dos fechas y conversión exacta a pesos uruguayos ($U) si indicás monto y moneda_origen."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "monedas": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Lista opcional de monedas/índices: 'USD', 'EUR', 'BRL', 'ARS', 'UI', 'UR', 'USD_INTERBANCARIO' o 'todas'.",
                    },
                    "fecha_desde": {
                        "type": "string",
                        "description": "Opcional: fecha inicial YYYY-MM-DD (vacío = último cierre oficial).",
                    },
                    "fecha_hasta": {
                        "type": "string",
                        "description": "Opcional: fecha final YYYY-MM-DD.",
                    },
                    "monto": {
                        "type": "number",
                        "description": "Opcional: monto numérico a convertir a pesos uruguayos ($U) con exactitud.",
                    },
                    "moneda_origen": {
                        "type": "string",
                        "description": "Opcional: moneda o unidad del monto ('UI', 'UR', 'USD', 'EUR', 'BRL', 'ARS').",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_indicadores_economia",
            "description": (
                "Consulta indicadores macroeconómicos OFICIALES en vivo de Uruguay desde el INE "
                "(inflación / IPC 12 meses, Índice Medio de Salarios IMS, costo de la construcción ICCV, etc.), "
                "el MEF (resultado fiscal del sector público en % del PIB) y el cierre diario del BCU."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tema": {
                        "type": "string",
                        "enum": ["general", "inflacion", "salarios", "fiscal", "cotizaciones"],
                        "description": "Enfoque del indicador económico solicitado (por defecto 'general').",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_compras_estatales",
            "description": (
                "Consulta las compras oficiales del Estado uruguayo 2026 (ARCE, actualizado hasta diciembre 2026): "
                "adjudicaciones (qué compró cada organismo, qué empresa ganó, monto y moneda original: $U, USD, UI, etc., "
                "nunca mezclando monedas) y llamados vigentes. Usala para rankings por organismo, proveedor o tipo de compra, "
                "compras recientes o búsquedas puntuales. Si piden llamados o licitaciones ABIERTAS de hoy, pasá `incluir_hoy=true`."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Texto o producto/servicio a buscar (ej: 'ambulancias', 'medicamentos', 'software')."},
                    "organismo": {"type": "string", "description": "Organismo comprador (acepta siglas: ASSE, MTOP, UTE, ANEP, MSP, Interior, BSE)."},
                    "proveedor": {"type": "string", "description": "Nombre o RUT de empresa proveedora."},
                    "tipo_compra": {"type": "string", "description": "Tipo de procedimiento (ej: 'Licitación Pública', 'Licitación Abreviada', 'Compra Directa')."},
                    "estado": {
                        "type": "string",
                        "enum": ["adjudicada", "vigente"],
                        "description": "Filtrar por 'adjudicada' (compras cerradas con proveedor/monto) o 'vigente' (llamados abiertos recientes).",
                    },
                    "incluir_hoy": {
                        "type": "boolean",
                        "description": "Si es true, además busca llamados y licitaciones abiertas de hoy directamente en Compras Estatales.",
                    },
                    "agrupar_por": {
                        "type": "string",
                        "enum": ["organismo", "proveedor", "tipo_compra", "moneda"],
                        "description": "Agrupación opcional para ver totales y rankings.",
                    },
                    "ordenar_por": {
                        "type": "string",
                        "enum": ["monto", "fecha", "cantidad"],
                        "description": "Orden de resultados ('monto' por defecto; usá 'fecha' para las más recientes).",
                    },
                    "limit": {"type": "integer", "description": "Cantidad máxima de resultados (por defecto 12)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "comparar_salud_msp",
            "description": (
                "Consulta datos oficiales del MSP 'A tu Servicio' sobre mutualistas (IAMC) y ASSE en Uruguay: "
                "cantidad de usuarios (FONASA y no FONASA), tiempos de espera en días por especialidad, "
                "precios de tickets de medicamentos, órdenes y estudios en $U, metas asistenciales (%) y recursos humanos. "
                "Ideal para comparar 2 o 3 prestadores o armar rankings."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "prestadores": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Nombres o alias coloquiales (ej: ['CASMU', 'Asociación Española', 'Médica Uruguaya', 'ASSE']).",
                    },
                    "categoria": {
                        "type": "string",
                        "enum": ["all", "espera", "tasas", "metas", "rrhh"],
                        "description": "Categoría de indicadores a devolver ('all' por defecto).",
                    },
                    "indicador": {
                        "type": "string",
                        "description": "Opcional: filtro de indicador (ej: 'cardiologia', 'pediatria', 'medicamentos', 'urgencia', 'resonancia').",
                    },
                    "ordenar_por": {
                        "type": "string",
                        "enum": ["espera_asc", "precio_asc", "usuarios_desc", "valor_asc", "valor_desc"],
                        "description": "Orden opcional para rankings.",
                    },
                    "limit": {"type": "integer", "description": "Cantidad máxima de prestadores/filas (por defecto 12)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_concursos_publicos",
            "description": (
                "Busca EN VIVO llamados y concursos de empleo público en **Uruguay Concursa (ONSC)**: "
                "cargo, organismo, estado, sueldo nominal, carga horaria, lugar, fechas de apertura y cierre, "
                "y enlace oficial directo. Si pasás `llamado_id`, devuelve el detalle completo con requisitos excluyentes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Puesto, profesión u organismo (ej: 'enfermería', 'informática', 'abogado', 'ASSE')."},
                    "estado": {
                        "type": "string",
                        "enum": ["Abierto", "todos"],
                        "description": "'Abierto' (por defecto) para llamados vigentes, o 'todos'.",
                    },
                    "anio": {"type": "integer", "description": "Año opcional (ej: 2026)."},
                    "categoria_especial": {
                        "type": "string",
                        "enum": ["", "afro", "discapacidad", "trans", "violencia"],
                        "description": "Cupo legal opcional.",
                    },
                    "llamado_id": {"type": "string", "description": "Opcional: ID numérico para leer requisitos completos de un llamado."},
                    "limit": {"type": "integer", "description": "Máximo de llamados (por defecto 10)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_jurisprudencia",
            "description": (
                "Busca EN VIVO sentencias judiciales públicas en la **Base de Jurisprudencia Nacional del Poder Judicial (BJN)** "
                "(Suprema Corte de Justicia y Tribunales de Apelaciones). Útil para ver cómo fallan realmente los jueces "
                "en Uruguay (despidos, alquileres, accidentes, consumidor, familia, etc.)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Términos jurídicos o tema (ej: 'despido abusivo', 'accidente transito dano moral')."},
                    "sede": {"type": "string", "description": "Opcional: nombre exacto de la sede (ej: 'Suprema Corte de Justicia')."},
                    "limit": {"type": "integer", "description": "Cantidad máxima de sentencias (por defecto 6, máx 10)."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_diario_oficial_y_departamental",
            "description": (
                "Consulta (a) `modo='diario_oficial'`: la última edición publicada (o una fecha YYYY-MM-DD) del "
                "**Diario Oficial del IMPO** (índice, documentos o último momento), o "
                "(b) `modo='departamental'`: trámites, datos abiertos y normativa departamental de intendencias "
                "(ej. Digesto Departamental de Montevideo, ruidos molestos, habilitaciones, patente SUCIVE, contribución)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "modo": {
                        "type": "string",
                        "enum": ["diario_oficial", "departamental"],
                        "description": "'diario_oficial' o 'departamental'.",
                    },
                    "query": {"type": "string", "description": "Tema o palabra clave a filtrar."},
                    "fecha": {"type": "string", "description": "Para diario_oficial: fecha opcional YYYY-MM-DD (vacío = última edición)."},
                    "seccion": {
                        "type": "string",
                        "enum": ["indice", "documentos", "um"],
                        "description": "Para diario_oficial: 'indice' (por defecto), 'documentos' o 'um' (último momento).",
                    },
                    "departamento": {"type": "string", "description": "Para departamental: ej. 'Montevideo', 'Canelones', 'Maldonado'."},
                },
                "required": ["modo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_jutep",
            "description": (
                "Busca en el índice oficial de la **JUTEP**: declaraciones juradas de bienes e ingresos de jerarcas "
                "públicos (Presidente, Ministros, Senadores, Diputados, Intendentes, etc.) con enlaces directos a sus PDFs, "
                "y listas de funcionarios omisos o candidatos en incumplimiento. "
                "Si `leer_pdf` es true (o se pasa `url_pdf`), lee el contenido real del PDF oficial."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Nombre o apellido del funcionario/legislador, o palabra clave."},
                    "organismo": {"type": "string", "description": "Opcional: ej. 'Senadores', 'Representantes', 'Transporte', 'Ambiente'."},
                    "anio": {"type": "integer", "description": "Año opcional (ej: 2025, 2026)."},
                    "tipo": {
                        "type": "string",
                        "enum": ["todos", "declaraciones", "omisos", "candidatos"],
                        "description": "'todos' (por defecto), 'declaraciones', 'omisos' o 'candidatos'.",
                    },
                    "leer_pdf": {"type": "boolean", "description": "Si es true, intenta leer el texto del primer PDF coincidente."},
                    "url_pdf": {"type": "string", "description": "Opcional: URL exacta del PDF oficial de JUTEP a leer."},
                    "limit": {"type": "integer", "description": "Cantidad máxima de resultados (por defecto 10)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calcular_uruguay",
            "description": (
                "Calculadora EXACTA uruguaya con valores oficiales en vivo del BPS, BCU, INE, UTE y SUCIVE (NUNCA hagas estas cuentas de cabeza). "
                "Soporta: `sueldo_liquido` (BPS 15%, FONASA, FRL, IRPF con hijos/cónyuge/hipoteca), "
                "`iass` (jubilaciones), `liquidacion_laboral` (aguinaldo, licencia, salario vacacional, despido común y especial), "
                "`plazo_habil` (días hábiles excluyendo fines de semana, Carnaval, Turismo, feriados y ferias judiciales si es judicial), "
                "`conversion_actualizacion` (UI, UR, USD, EUR, BRL, ARS a $U y variación histórica / IPC), "
                "`tarifa_ute` (Residencial Simple vs Doble Horario con Pliego 2026 en vivo), "
                "`reajuste_alquiler` (Ley 14.219 URA/UR o LUC IPC/UI/UR), "
                "`edad_jubilatoria` (Ley 20.130 convergencia por año de nacimiento + hijos), "
                "`regimen_independiente` (Monotributo vs Literal E vs Unipersonal Servicios Personales vs SAS), "
                "y `multa_sucive` (multas en UR a $U + bonificaciones y calendario de Patente SUCIVE)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tipo": {
                        "type": "string",
                        "enum": [
                            "sueldo_liquido", "iass", "liquidacion_laboral", "plazo_habil",
                            "conversion_actualizacion", "tarifa_ute", "reajuste_alquiler",
                            "edad_jubilatoria", "regimen_independiente", "multa_sucive",
                        ],
                        "description": "Tipo de cálculo determinista.",
                    },
                    "nominal_uyu": {"type": "number", "description": "Sueldo o jubilación nominal mensual en $U."},
                    "hijos": {"type": "integer", "description": "Cantidad de hijos a cargo (sin discapacidad)."},
                    "hijos_discapacidad": {"type": "integer", "description": "Cantidad de hijos con discapacidad a cargo."},
                    "conyuge_a_cargo": {"type": "boolean", "description": "Si tiene cónyuge/concubino a cargo en FONASA."},
                    "cuota_hipoteca_mensual_uyu": {"type": "number", "description": "Cuota mensual de préstamo hipotecario para deducción IRPF."},
                    "otros_aportes_uyu": {"type": "number", "description": "Otros aportes jubilatorios deducibles (ej. Caja Profesional)."},
                    "anios_antiguedad": {"type": "number", "description": "Años trabajados (para liquidación laboral / despido)."},
                    "meses_semestre": {"type": "integer", "description": "Meses trabajados en el semestre para aguinaldo (1 a 6)."},
                    "despido_especial": {
                        "type": "string",
                        "enum": ["embarazo", "enfermedad", "accidente_trabajo"],
                        "description": "Causal especial de despido si aplica.",
                    },
                    "fecha_inicio": {"type": "string", "description": "Fecha inicio YYYY-MM-DD (por defecto hoy en Uruguay)."},
                    "dias_habiles": {"type": "integer", "description": "Cantidad de días hábiles a contar (ej. 20)."},
                    "tipo_plazo": {
                        "type": "string",
                        "enum": ["administrativo", "judicial"],
                        "description": "'administrativo' o 'judicial' (excluye ferias judiciales).",
                    },
                    "monto": {"type": "number", "description": "Monto a convertir o actualizar."},
                    "unidad_origen": {"type": "string", "description": "UYU, UI, UR, USD, EUR, BRL, ARS o IPC."},
                    "unidad_destino": {"type": "string", "description": "UYU, UI, UR, USD, EUR, BRL o ARS."},
                    "fecha_desde": {"type": "string", "description": "Fecha histórica YYYY-MM-DD para calcular variación."},
                    "fecha_hasta": {"type": "string", "description": "Fecha final YYYY-MM-DD opcional."},
                    "consumo_kwh": {"type": "number", "description": "Consumo mensual en kWh (para tarifa_ute)."},
                    "potencia_kw": {"type": "number", "description": "Potencia contratada en kW (ej. 3.7, 4.6, 6.0)."},
                    "pct_punta": {"type": "number", "description": "Porcentaje estimado de consumo entre 17:00 y 23:00 (0 a 100, por defecto 25)."},
                    "alquiler_actual_uyu": {"type": "number", "description": "Alquiler mensual actual en $U (para reajuste_alquiler)."},
                    "regimen": {"type": "string", "description": "ley_14219, luc_ipc, luc_ui o luc_ur."},
                    "porcentaje_variacion": {"type": "number", "description": "Porcentaje anual manual si se conoce (opcional)."},
                    "anio_nacimiento": {"type": "integer", "description": "Año de nacimiento (para edad_jubilatoria Ley 20.130)."},
                    "anios_servicios": {"type": "number", "description": "Años de aportes registrados."},
                    "hijos_computados": {"type": "integer", "description": "Hijos para cómputo ficto (máx. 5, mujeres)."},
                    "causal": {"type": "string", "description": "comun, anticipada o edad_avanzada."},
                    "facturacion_mensual_uyu": {"type": "number", "description": "Facturación mensual estimada en $U (para regimen_independiente)."},
                    "actividad": {"type": "string", "description": "comercio_oficio o servicios_personales."},
                    "unidades_ur": {"type": "number", "description": "Cantidad de UR de la multa (para multa_sucive)."},
                    "patente_anual_uyu": {"type": "number", "description": "Patente anual en $U para calcular bonificaciones SUCIVE."},
                },
                "required": ["tipo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_parametros_oficiales",
            "description": (
                "Trae EN VIVO los valores oficiales vigentes en Uruguay: **BPC**, **Salario Mínimo Nacional (SMN)**, "
                "BFC, Cuota Mutual, CPE, topes jubilatorios Ley 16.713/20.130, timbre profesional (BPS), "
                "**precios de combustibles** (Gasolina Súper 95, Premium 97, Gas Oil 50S/10S, GLP — URSEA/ANCAP) "
                "y cotizaciones **BCU** (Dólar, Euro, UI, UR)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "categoria": {
                        "type": "string",
                        "enum": ["todos", "bps", "combustibles", "cotizaciones"],
                        "description": "'todos' por defecto, o categoría puntual.",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_mapa_estado",
            "description": (
                "Mapa institucional de competencias Y mecanismos políticos del Estado uruguayo: "
                "(1) Ante un problema ciudadano ('mi mutualista no me da hora', 'me echaron', 'clearing', 'estafa bancaria'), "
                "indica qué organismo se encarga, pasos, plazos y leyes. "
                "(2) Ante preguntas de poder, control o incentivos (reiteración de gastos ante el TCR, compras directas TOCAF, "
                "presupuesto y freno en año electoral, venias y cargos de confianza P/Q, pedidos sin respuesta, censura/disolución, "
                "LUC, financiamiento de partidos y listas bloqueadas, reservas UAIP, JUTEP, empresas públicas y tarifas), "
                "devuelve la regla oficial, quién decide, los incentivos estructurales y el límite real del control."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Situación o pregunta del ciudadano."},
                    "limit": {"type": "integer", "description": "Máximo de cadenas institucionales (por defecto 3)."},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_consejos_salarios",
            "description": (
                "Consulta EN VIVO los **Consejos de Salarios del MTSS** en Uruguay: los 24 grupos de actividad "
                "(comercio, construcción, software/servicios, salud, gastronomía, transporte, banca, educación, "
                "doméstica, rural, etc.), subgrupos, actas, laudos y rondas salariales."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Rubro, sector o actividad (ej: 'comercio', 'construcción', 'software', 'salud')."},
                    "grupo": {"type": "integer", "description": "Opcional: número de grupo del Consejo de Salarios (1 al 24)."},
                    "limit": {"type": "integer", "description": "Máximo de resultados (por defecto 8)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_control_publico",
            "description": (
                "Consulta EN VIVO organismos de control del Estado uruguayo: "
                "**Tribunal de Cuentas (TCR)** (resoluciones, observaciones de gastos y reiteraciones) y "
                "**UAIP** (resoluciones y dictámenes de acceso a la información pública + registro de información reservada por organismos)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "fuente": {
                        "type": "string",
                        "enum": ["todos", "tcr", "uaip"],
                        "description": "'todos' por defecto, 'tcr' (Tribunal de Cuentas) o 'uaip'.",
                    },
                    "query": {"type": "string", "description": "Tema o palabra clave (ej: 'silencio positivo', 'licitación', 'reservada')."},
                    "organismo": {"type": "string", "description": "Organismo opcional (ej: 'ASSE', 'Intendencia', 'MTOP')."},
                    "solo_urgente": {"type": "boolean", "description": "Si es true, prioriza resoluciones de urgente consideración del TCR."},
                    "incluir_reservada": {"type": "boolean", "description": "Si es true, consulta también el registro de información reservada de UAIP."},
                    "limit": {"type": "integer", "description": "Máximo de resultados (por defecto 8)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_defensa_consumidor",
            "description": (
                "Consulta EN VIVO **Defensa del Consumidor (MEF)** y el **Sistema de Información de Precios al Consumidor (SIPC 2026)**: "
                "catálogo de productos de la canasta, establecimientos monitoreados, noticias/alertas recientes y vías oficiales de reclamo (0800 7005, Ley 17.250)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Producto o tema de consumo (ej: 'yerba', 'aceite', 'garantía', 'devolución')."},
                    "modo": {
                        "type": "string",
                        "enum": ["todos", "precios", "derechos"],
                        "description": "'todos' por defecto.",
                    },
                    "limit": {"type": "integer", "description": "Máximo de resultados (por defecto 8)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "leer_documento_oficial",
            "description": (
                "Lector universal seguro de documentos oficiales HTTPS de Uruguay (.gub.uy, impo.com.uy, ute.com.uy, ose.com.uy, antel.com.uy, ancap.com.uy, precios.uy). "
                "Abre tanto **PDFs** (laudos MTSS, resoluciones TCR, proyectos de ley, pliegos, informes — incluso escaneados) como **páginas web oficiales** "
                "para responder con el texto literal exacto."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "URL HTTPS exacta devuelta por otra herramienta oficial."},
                    "query": {"type": "string", "description": "Término opcional para enfocar el extracto en la parte relevante."},
                    "allow_ocr": {"type": "boolean", "description": "Permitir lectura visual si el PDF está escaneado (true por defecto)."},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "redactar_escrito_oficial",
            "description": (
                "Genera borradores formales listos para copiar y presentar en Uruguay, con las leyes vigentes y plazos en días hábiles ya calculados: "
                "`acceso_informacion` (Ley 18.381 — 20 días hábiles), `defensa_consumidor` (Ley 17.250), "
                "`reclamo_laboral` (audiencia MTSS con liquidación orientativa si pasan sueldo y antigüedad), "
                "`peticion_administrativa` (Constitución Art. 318) y `reclamo_regulador` (URSEA, URSEC, MSP o BCU)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tipo": {
                        "type": "string",
                        "enum": ["acceso_informacion", "defensa_consumidor", "reclamo_laboral", "peticion_administrativa", "reclamo_regulador"],
                    },
                    "organismo_o_empresa": {"type": "string", "description": "Organismo público o empresa destinataria."},
                    "asunto": {"type": "string", "description": "Motivo corto del escrito."},
                    "hechos": {"type": "string", "description": "Hechos relevantes relatados por el ciudadano."},
                    "solicitud": {"type": "string", "description": "Qué se pide concretamente."},
                    "nombre_solicitante": {"type": "string", "description": "Nombre opcional del ciudadano."},
                    "departamento": {"type": "string", "description": "Departamento (por defecto Montevideo)."},
                    "sector": {
                        "type": "string",
                        "enum": ["energia_agua", "telecomunicaciones", "salud", "bancos_financiero"],
                        "description": "Solo si tipo='reclamo_regulador'.",
                    },
                    "sueldo_nominal_uyu": {"type": "number", "description": "Opcional para reclamo_laboral."},
                    "anios_antiguedad": {"type": "number", "description": "Opcional para reclamo_laboral."},
                    "meses_semestre": {"type": "integer", "description": "Opcional para reclamo_laboral (1 a 6)."},
                },
                "required": ["tipo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_proveedores_y_tarifas",
            "description": (
                "Consulta EN VIVO **RUPE 2026** (proveedores del Estado, estado ACTIVO/BAJA DGI, RUT y cruce con adjudicaciones ARCE 2026) "
                "o **Tarifas públicas** (UTE 2026 Residencial Simple y Doble Horario, calendario Patente SUCIVE 2026, combustibles URSEA y canales oficiales)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "modo": {
                        "type": "string",
                        "enum": ["rupe", "tarifas"],
                        "description": "'rupe' para proveedores del Estado, 'tarifas' para UTE/SUCIVE/combustibles.",
                    },
                    "query": {"type": "string", "description": "Nombre de empresa o término (para modo='rupe')."},
                    "rut": {"type": "string", "description": "RUT opcional (para modo='rupe')."},
                    "departamento": {"type": "string", "description": "Departamento opcional (para modo='rupe')."},
                    "estado": {"type": "string", "description": "ACTIVO, EN INGRESO, BAJA DGI o BAJA VOLUNTARIA."},
                    "limit": {"type": "integer", "description": "Máximo de proveedores (por defecto 10)."},
                },
                "required": ["modo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_servicios_ciudadanos",
            "description": (
                "Consulta EN VIVO servicios y estadísticas públicas cotidianas de Uruguay: "
                "`cobertura_salud` (PIAS 3.211 prestaciones SNIS/FNR + ordenanzas FTM 2026), "
                "`educacion` (centros ANEP: escuelas DGEIP, liceos DGES, UTU DGETP, CFE), "
                "`seguridad` (estadísticas del Ministerio del Interior: homicidios, delitos sexuales, sistema carcelario por año/depto), "
                "y `clima` (advertencias meteorológicas activas o cese en INUMET)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "categoria": {
                        "type": "string",
                        "enum": ["cobertura_salud", "educacion", "seguridad", "clima"],
                    },
                    "query": {"type": "string", "description": "Medicamento, estudio, nombre de liceo/escuela o localidad."},
                    "departamento": {"type": "string", "description": "Departamento opcional (ej: 'Montevideo', 'Canelones')."},
                    "subsistema": {
                        "type": "string",
                        "enum": ["todos", "dgeip", "dges", "dgetp", "cfe"],
                        "description": "Solo para categoria='educacion'.",
                    },
                    "anio": {"type": "integer", "description": "Año opcional para categoria='seguridad'."},
                    "tipo": {
                        "type": "string",
                        "enum": ["homicidios", "delitos_sexuales", "sistema_carcelario"],
                        "description": "Solo para categoria='seguridad'.",
                    },
                    "limit": {"type": "integer", "description": "Máximo de resultados (por defecto 10)."},
                },
                "required": ["categoria"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analizar_incentivos_publicos",
            "description": (
                "Radiografía con **datos reales oficiales** sobre incentivos, discrecionalidad y límites del control en el Estado uruguayo: "
                "`compras_discrecionalidad` (Compras Directas/Excepción vs. licitaciones 2026 y concentración de proveedores por moneda sin mezclar), "
                "`cargos_confianza` (escalafones políticos P y particular confianza Q ocupados, vacantes y costo mensual), "
                "`pedidos_sin_respuesta` (tasa de vencimiento/no respuesta en pedidos de informes parlamentarios por organismo), "
                "`control_y_transparencia` (omisos e incumplimientos JUTEP, información reservada UAIP en vivo y actuaciones recientes TCR), "
                "o `panoramica` (todos los bloques juntos)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "enfoque": {
                        "type": "string",
                        "enum": [
                            "panoramica",
                            "compras_discrecionalidad",
                            "cargos_confianza",
                            "pedidos_sin_respuesta",
                            "control_y_transparencia",
                        ],
                        "description": "Dimensión a radiografiar (por defecto 'panoramica').",
                    },
                    "organismo": {
                        "type": "string",
                        "description": "Organismo opcional para filtrar (ej: 'OSE', 'MSP', 'Hospital Maciel', 'UTE', 'ANCAP').",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de filas por ranking (por defecto 8).",
                    },
                },
                "required": [],
            },
        },
    },
]

SCOPE_TOOL_NAMES: dict[str, set[str]] = {
    "all": {t["function"]["name"] for t in TOOLS_SCHEMA},
    "leyes": {"buscar_normativa", "consultar_norma_impo", "consultar_diario_oficial_y_departamental", "consultar_mapa_estado", "analizar_incentivos_publicos", "calcular_uruguay", "leer_documento_oficial", "redactar_escrito_oficial"},
    "tramites": {"buscar_tramites_estado", "buscar_normativa", "consultar_mapa_estado", "consultar_defensa_consumidor", "redactar_escrito_oficial", "consultar_servicios_ciudadanos", "calcular_uruguay"},
    "presupuesto": {"consultar_presupuesto", "consultar_puestos_publicos", "consultar_control_publico", "consultar_mapa_estado", "analizar_incentivos_publicos", "calcular_uruguay", "leer_documento_oficial"},
    "economia": {"consultar_bcu", "consultar_indicadores_economia", "consultar_parametros_oficiales", "calcular_uruguay", "consultar_presupuesto", "consultar_proveedores_y_tarifas"},
    "salud": {"comparar_salud_msp", "consultar_servicios_ciudadanos", "buscar_tramites_estado", "buscar_normativa", "consultar_mapa_estado", "redactar_escrito_oficial"},
    "compras": {"consultar_compras_estatales", "consultar_proveedores_y_tarifas", "consultar_control_publico", "consultar_mapa_estado", "analizar_incentivos_publicos", "buscar_catalogo_datos", "consultar_recurso_datos", "leer_documento_oficial", "buscar_web"},
    "empleo": {"buscar_concursos_publicos", "consultar_consejos_salarios", "calcular_uruguay", "buscar_tramites_estado", "leer_documento_oficial", "redactar_escrito_oficial"},
    "jurisprudencia": {"buscar_jurisprudencia", "buscar_normativa", "consultar_norma_impo", "consultar_mapa_estado", "leer_documento_oficial"},
    "jutep": {"consultar_jutep", "consultar_control_publico", "consultar_mapa_estado", "analizar_incentivos_publicos", "buscar_normativa", "leer_documento_oficial"},
    "parlamento": {"consultar_parlamento", "consultar_norma_impo", "consultar_control_publico", "consultar_mapa_estado", "analizar_incentivos_publicos", "leer_documento_oficial"},
    "catalogo": {"buscar_catalogo_datos", "consultar_recurso_datos", "consultar_defensa_consumidor", "consultar_servicios_ciudadanos", "consultar_proveedores_y_tarifas"},
    "web": {"buscar_web", "leer_documento_oficial"},
}


def _normalize_scope(scope: str | None) -> str:
    s = (scope or "all").strip().lower()
    if s in SCOPE_TOOL_NAMES:
        return s
    return "all"


def _tools_for_scope(scope: str) -> list[dict[str, Any]]:
    allowed = SCOPE_TOOL_NAMES.get(scope, SCOPE_TOOL_NAMES["all"])
    return [t for t in TOOLS_SCHEMA if t["function"]["name"] in allowed]


def _fmt_uyu(val: float) -> str:
    if abs(val) >= 1_000_000_000:
        return f"$U {val / 1_000_000_000:,.2f} mil millones".replace(",", "X").replace(".", ",").replace("X", ".")
    if abs(val) >= 1_000_000:
        return f"$U {val / 1_000_000:,.1f} millones".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"$U {val:,.0f}".replace(",", ".")


_STEP_CATEGORY_MAP: dict[str, str] = {
    "buscar_normativa": "leyes",
    "consultar_norma_impo": "leyes",
    "buscar_jurisprudencia": "leyes",
    "consultar_diario_oficial_y_departamental": "leyes",
    "consultar_presupuesto": "datos",
    "consultar_puestos_publicos": "datos",
    "consultar_bcu": "datos",
    "consultar_indicadores_economia": "datos",
    "consultar_parametros_oficiales": "datos",
    "calcular_uruguay": "datos",
    "analizar_incentivos_publicos": "datos",
    "consultar_compras_estatales": "datos",
    "consultar_proveedores_y_tarifas": "datos",
    "consultar_parlamento": "parlamento",
    "consultar_mapa_estado": "parlamento",
    "consultar_control_publico": "control",
    "consultar_jutep": "control",
    "consultar_defensa_consumidor": "control",
    "comparar_salud_msp": "control",
    "leer_documento_oficial": "documento",
    "redactar_escrito_oficial": "documento",
    "buscar_tramites_estado": "documento",
    "buscar_concursos_publicos": "documento",
    "consultar_consejos_salarios": "documento",
    "buscar_web": "web",
    "explorar_fuentes_oficiales": "web",
    "buscar_catalogo_datos": "web",
    "consultar_recurso_datos": "web",
    "consultar_servicios_ciudadanos": "web",
}


def _step_category(fn_name: str) -> str:
    return _STEP_CATEGORY_MAP.get((fn_name or "").strip(), "web")


_ROUND_INTENT_LABELS: dict[str, str] = {
    "buscar_normativa": "leyes vigentes",
    "consultar_norma_impo": "el Digesto IMPO",
    "buscar_jurisprudencia": "jurisprudencia",
    "consultar_diario_oficial_y_departamental": "el Diario Oficial",
    "consultar_presupuesto": "el Presupuesto Nacional",
    "consultar_puestos_publicos": "puestos públicos",
    "consultar_bcu": "cotizaciones del BCU",
    "consultar_indicadores_economia": "indicadores económicos",
    "consultar_parametros_oficiales": "parámetros oficiales",
    "calcular_uruguay": "cálculos oficiales",
    "analizar_incentivos_publicos": "incentivos institucionales",
    "consultar_compras_estatales": "compras estatales",
    "consultar_proveedores_y_tarifas": "proveedores estatales",
    "consultar_parlamento": "el Parlamento",
    "consultar_mapa_estado": "el mapa del Estado",
    "consultar_control_publico": "órganos de control",
    "consultar_jutep": "declaraciones juradas",
    "consultar_defensa_consumidor": "Defensa del Consumidor",
    "comparar_salud_msp": "indicadores de salud",
    "leer_documento_oficial": "documentos oficiales",
    "redactar_escrito_oficial": "modelos de escritos",
    "buscar_tramites_estado": "trámites del Estado",
    "buscar_concursos_publicos": "concursos públicos",
    "consultar_consejos_salarios": "Consejos de Salarios",
    "buscar_web": "prensa local",
    "explorar_fuentes_oficiales": "fuentes oficiales",
    "buscar_catalogo_datos": "el catálogo público",
    "consultar_recurso_datos": "registros públicos",
    "consultar_servicios_ciudadanos": "servicios ciudadanos",
}


def _describe_round_intent(
    round_num: int, tool_names: list[str], cits_so_far: int, prev_text: str = ""
) -> str:
    phrases: list[str] = []
    for name in tool_names:
        lbl = _ROUND_INTENT_LABELS.get((name or "").strip(), "fuentes oficiales")
        if lbl not in phrases:
            phrases.append(lbl)
    if not phrases:
        return "Analizando fuentes oficiales…"
    shown = phrases[:3]
    if len(shown) == 1:
        joined = shown[0]
    elif len(shown) == 2:
        joined = f"{shown[0]} y {shown[1]}"
    else:
        joined = f"{shown[0]}, {shown[1]} y {shown[2]}"
    if round_num <= 1:
        suffix = " en paralelo…" if len(tool_names) >= 2 else "…"
        note = f"Consultando {joined}{suffix}"
    elif cits_so_far > 0:
        f_word = "fuente reunida" if cits_so_far == 1 else "fuentes reunidas"
        note = f"Con {cits_so_far} {f_word}, profundizando en {joined}…"
    else:
        note = f"Profundizando en {joined}…"
    if prev_text and note == prev_text:
        note = f"Verificando detalles adicionales en {joined}…"
    return note


def _describe_step(fn_name: str, args: dict[str, Any]) -> tuple[str, str]:
    if fn_name == "explorar_fuentes_oficiales":
        q = (args.get("query") or "").strip()
        return ("Explorando todas las fuentes oficiales", f'"{q}"' if q else "Búsqueda panorámica")
    if fn_name == "buscar_normativa":
        q = (args.get("query") or "").strip()
        nro = args.get("nro_norma")
        detail = f'"{q}"' + (f" en Ley {nro}" if nro else "")
        return ("Buscando en leyes oficiales", detail)
    if fn_name == "consultar_norma_impo":
        nro = args.get("nro") or ""
        anio = args.get("anio") or ""
        art = args.get("articulo") or ""
        detail = f"N° {nro}/{anio}" + (f" · Art. {art}" if art else "")
        return ("Consultando norma oficial en IMPO", detail)
    if fn_name == "buscar_tramites_estado":
        q = (args.get("query") or "").strip()
        return ("Buscando trámites oficiales del Estado", f'"{q}"' if q else "Catálogo gub.uy")
    if fn_name == "consultar_bcu":
        monto = args.get("monto")
        orig = (args.get("moneda_origen") or "").strip().upper()
        if monto is not None and orig:
            return ("Consultando cotizaciones oficiales del BCU", f"Convirtiendo {monto} {orig}")
        fd = (args.get("fecha_desde") or "").strip()
        return ("Consultando cotizaciones oficiales del BCU", f"Desde {fd}" if fd else "Último cierre oficial")
    if fn_name == "consultar_indicadores_economia":
        tema = (args.get("tema") or "general").strip().capitalize()
        return ("Consultando indicadores económicos (INE / MEF / BCU)", tema)
    if fn_name == "consultar_compras_estatales":
        q = (args.get("organismo") or args.get("proveedor") or args.get("query") or args.get("agrupar_por") or "").strip()
        if args.get("incluir_hoy") or args.get("estado") == "vigente":
            return ("Consultando Compras Estatales (ARCE 2026 + hoy)", f'"{q}"' if q else "Llamados vigentes")
        return ("Consultando Compras Estatales (ARCE 2026)", f'"{q}"' if q else "Adjudicaciones y llamados")
    if fn_name == "comparar_salud_msp":
        prests = args.get("prestadores") or []
        ind = (args.get("indicador") or "").strip()
        detail = ", ".join(prests[:3]) if prests else (ind or "Prestadores MSP")
        return ("Consultando MSP — A tu Servicio", detail)
    if fn_name == "buscar_concursos_publicos":
        lid = str(args.get("llamado_id") or "").strip()
        q = (args.get("query") or "").strip()
        return ("Consultando Uruguay Concursa (ONSC)", f"Llamado {lid}" if lid else (f'"{q}"' if q else "Llamados abiertos"))
    if fn_name == "buscar_jurisprudencia":
        q = (args.get("query") or "").strip()
        return ("Buscando sentencias del Poder Judicial", f'"{q}"' if q else "Jurisprudencia nacional")
    if fn_name == "consultar_diario_oficial_y_departamental":
        modo = (args.get("modo") or "diario_oficial").strip().lower()
        q = (args.get("query") or args.get("departamento") or args.get("fecha") or "").strip()
        if modo == "departamental":
            return ("Consultando normativa y trámites departamentales", f'"{q}"' if q else "Intendencias")
        return ("Consultando Diario Oficial (IMPO)", f'"{q}"' if q else "Última edición publicada")
    if fn_name == "consultar_jutep":
        q = (args.get("query") or args.get("organismo") or "").strip()
        return ("Consultando declaraciones juradas (JUTEP)", f'"{q}"' if q else "Índice oficial JUTEP")
    if fn_name == "calcular_uruguay":
        lbl_map = {
            "sueldo_liquido": "Sueldo líquido e IRPF",
            "iass": "IASS / jubilación",
            "liquidacion_laboral": "Liquidación laboral y despido",
            "plazo_habil": "Plazo en días hábiles",
            "conversion_actualizacion": "Conversión y actualización",
            "tarifa_ute": "Comparativa UTE 2026",
            "reajuste_alquiler": "Reajuste de alquiler",
            "edad_jubilatoria": "Edad jubilatoria (Ley 20.130)",
            "regimen_independiente": "Comparativa independientes",
            "multa_sucive": "Multas y Patente SUCIVE",
        }
        t = str(args.get("tipo") or "").strip()
        return ("Calculando con valores oficiales", lbl_map.get(t, t or "Cálculo oficial"))
    if fn_name == "consultar_parametros_oficiales":
        cat = (args.get("categoria") or "todos").strip()
        return ("Consultando valores oficiales (BPS / URSEA / BCU)", cat.capitalize())
    if fn_name == "consultar_mapa_estado":
        q = (args.get("query") or "").strip()
        return ("Ubicando organismo competente", f'"{q}"' if q else "Mapa del Estado")
    if fn_name == "consultar_consejos_salarios":
        g = args.get("grupo")
        q = (args.get("query") or "").strip()
        det = f"Grupo {g}" if g else (f'"{q}"' if q else "Grupos salariales")
        return ("Consultando Consejos de Salarios (MTSS)", det)
    if fn_name == "consultar_control_publico":
        f = (args.get("fuente") or "todos").strip().upper()
        q = (args.get("query") or args.get("organismo") or "").strip()
        return (f"Consultando control público ({f})", f'"{q}"' if q else "Resoluciones recientes")
    if fn_name == "consultar_defensa_consumidor":
        q = (args.get("query") or "").strip()
        return ("Consultando Defensa del Consumidor y precios", f'"{q}"' if q else "SIPC 2026 / MEF")
    if fn_name == "leer_documento_oficial":
        q = (args.get("query") or "").strip()
        return ("Leyendo documento oficial en vivo", f'"{q}"' if q else "Extracción literal")
    if fn_name == "redactar_escrito_oficial":
        t = (args.get("tipo") or "escrito").replace("_", " ").capitalize()
        org = (args.get("organismo_o_empresa") or "").strip()
        return ("Redactando borrador oficial", f"{t} · {org}" if org else t)
    if fn_name == "consultar_proveedores_y_tarifas":
        m = (args.get("modo") or "rupe").strip().lower()
        q = (args.get("query") or args.get("rut") or "").strip()
        if m == "tarifas":
            return ("Consultando tarifas públicas (UTE / SUCIVE)", "Valores vigentes 2026")
        return ("Consultando proveedores RUPE 2026", f'"{q}"' if q else "ARCE / RUPE")
    if fn_name == "consultar_servicios_ciudadanos":
        cat = (args.get("categoria") or "").strip().lower()
        q = (args.get("query") or args.get("departamento") or "").strip()
        labels_sc = {
            "cobertura_salud": "Consultando cobertura PIAS / FTM / FNR",
            "educacion": "Buscando centros educativos (ANEP)",
            "seguridad": "Consultando estadísticas de seguridad (MI)",
            "clima": "Consultando advertencias meteorológicas (INUMET)",
        }
        return (labels_sc.get(cat, "Consultando servicios públicos"), f'"{q}"' if q else "En vivo")
    if fn_name == "analizar_incentivos_publicos":
        enf = (args.get("enfoque") or "panoramica").strip().lower()
        org = (args.get("organismo") or "").strip()
        enf_labels = {
            "compras_discrecionalidad": "Analizando compras directas vs. licitaciones",
            "cargos_confianza": "Analizando cargos políticos y de confianza",
            "pedidos_sin_respuesta": "Analizando pedidos de informes sin respuesta",
            "control_y_transparencia": "Revisando omisos JUTEP, reservas UAIP y TCR",
            "panoramica": "Radiografiando incentivos y control estatal",
        }
        return (enf_labels.get(enf, "Analizando incentivos públicos"), f'"{org}"' if org else "Datos oficiales")
    if fn_name == "consultar_presupuesto":
        tabla = "recursos" if str(args.get("tabla") or "").lower().startswith("rec") else "gastos"
        anio = args.get("anio") or 2026
        filtro = (args.get("filtro") or "").strip()
        detail = f"{tabla} {anio}" + (f" · filtro \"{filtro}\"" if filtro else " · total general")
        return ("Consultando Presupuesto Nacional", detail)
    if fn_name == "consultar_puestos_publicos":
        filtro = (args.get("filtro") or "").strip()
        esc = (args.get("escalafon") or "").strip().upper()
        parts = []
        if esc:
            parts.append(f"Escalafón {esc}")
        if filtro:
            parts.append(filtro)
        return ("Consultando puestos públicos 2025", " · ".join(parts) or "Resumen por institución")
    if fn_name == "buscar_catalogo_datos":
        q = (args.get("query") or "").strip()
        solo = " (solo Transparencia)" if args.get("solo_transparencia") else ""
        return ("Buscando en datos abiertos", f'"{q}"{solo}')
    if fn_name == "consultar_recurso_datos":
        q = (args.get("q") or "").strip()
        tit = (args.get("titulo_recurso") or "").strip()
        detail = f'"{q}"' if q else (tit[:48] if tit else "Consulta de registros")
        return ("Consultando datos dentro del registro oficial", detail)
    if fn_name == "consultar_parlamento":
        tipo = (args.get("tipo") or "").strip()
        q = (args.get("query") or args.get("organismo") or args.get("partido") or args.get("autor") or "").strip()
        labels = {
            "proyectos": "Buscando proyectos en el Parlamento",
            "leyes_promulgadas": "Consultando leyes promulgadas recientes",
            "pedidos_en_vivo": "Consultando pedidos de informes recientes",
            "llamados_a_sala": "Consultando llamados a sala en el Parlamento",
            "pedidos_informes": "Buscando pedidos de informes",
            "remuneraciones": "Consultando remuneraciones del Parlamento",
            "diputados": "Consultando nómina de Diputados",
            "diarios_sesiones": "Buscando diarios de sesiones",
            "comisiones": "Consultando comisiones parlamentarias",
        }
        return (labels.get(tipo, "Consultando Parlamento"), f'"{q}"' if q else "Resumen oficial")
    if fn_name == "buscar_web":
        q = (args.get("query") or "").strip()
        enfoque = (args.get("enfoque") or "mixto").strip().lower()
        if enfoque == "prensa":
            return ("Consultando prensa local", f'"{q}"' if q else "Prensa uruguaya")
        if enfoque == "oficial":
            return ("Buscando en sitios oficiales", f'"{q}"' if q else "Sitios oficiales")
        return ("Buscando en la web", f'"{q}"' if q else "Web de Uruguay")
    return (f"Consultando {fn_name}", "")


def _summarize_tool_result(fn_name: str, result: dict[str, Any]) -> str:
    if result.get("error"):
        return f"Error: {str(result['error'])[:90]}"
    if fn_name == "explorar_fuentes_oficiales":
        n_ley = len(result.get("leyes") or [])
        n_tr = len(result.get("tramites") or [])
        n_pre = len((result.get("presupuesto") or {}).get("items") or [])
        n_ped = len((result.get("pedidos_parlamento") or {}).get("items") or [])
        n_pro = len(result.get("proyectos_parlamento") or [])
        extra = " · econ." if result.get("economia") else ""
        return f"{n_ley} leyes · {n_tr} trám. · {n_pre} presup. · {n_ped} ped. · {n_pro} proy.{extra}"
    if fn_name == "buscar_normativa":
        n = int(result.get("total_encontrados") or 0)
        return f"{n} artículo{'s' if n != 1 else ''} encontrado{'s' if n != 1 else ''}"
    if fn_name == "consultar_norma_impo":
        n = len(result.get("articulos") or [])
        return f"{n} artículo{'s' if n != 1 else ''} leído{'s' if n != 1 else ''}"
    if fn_name == "buscar_tramites_estado":
        n = len(result.get("tramites") or [])
        return f"{n} trámite{'s' if n != 1 else ''} encontrado{'s' if n != 1 else ''}"
    if fn_name == "consultar_bcu":
        conv = result.get("conversion")
        if conv:
            return f"{_fmt_uyu(float(conv['resultado_uyu']))} (cierre {conv['fecha_cotizacion']})"
        n = len(result.get("cotizaciones") or [])
        return f"{n} cotización{'es' if n != 1 else ''} · cierre {result.get('fecha_cierre', '')}"
    if fn_name == "consultar_indicadores_economia":
        n_ine = len((result.get("ine") or {}).get("indicadores") or [])
        has_mef = bool((result.get("mef") or {}).get("resumen"))
        return f"{n_ine} indic. INE" + (" · MEF fiscal" if has_mef else "") + " · BCU"
    if fn_name == "consultar_compras_estatales":
        n = int(result.get("total_coincidentes") or 0)
        n_hoy = len(result.get("llamados_hoy") or [])
        base = f"{n:,} compras/llamados".replace(",", ".")
        return f"{base} · {n_hoy} de hoy" if n_hoy else base
    if fn_name == "comparar_salud_msp":
        if result.get("modo") == "ranking_indicador":
            n = len(result.get("items") or [])
            return f"{n} prestadores rankeados"
        n = len(result.get("prestadores") or [])
        return f"{n} prestador{'es' if n != 1 else ''} de salud"
    if fn_name == "buscar_concursos_publicos":
        if result.get("llamado"):
            return f"Detalle llamado {result['llamado'].get('numero') or ''}".strip()
        n = len(result.get("llamados") or [])
        tot = int(result.get("total") or n)
        return f"{n} de {tot:,} llamados".replace(",", ".")
    if fn_name == "buscar_jurisprudencia":
        n = len(result.get("sentencias") or [])
        tot = int(result.get("total") or n)
        return f"{n} sentencia{'s' if n != 1 else ''} (de {tot:,}+)".replace(",", ".") if result.get("total_aproximado") else f"{n} sentencia{'s' if n != 1 else ''}"
    if fn_name == "consultar_diario_oficial_y_departamental":
        if result.get("modo") == "departamental":
            n_t = len(result.get("tramites") or [])
            n_w = len(result.get("normativa_web") or [])
            return f"{n_t} trám. · {n_w} fuentes dept."
        n = len(result.get("items") or [])
        return f"Ed. {result.get('fecha_edicion', '')} · {n} ítems"
    if fn_name == "consultar_jutep":
        if result.get("pdf_leido"):
            pl = result["pdf_leido"]
            if pl.get("sin_texto_extraible"):
                return "PDF escaneado (link directo)"
            return "PDF oficial leído (escaneado)" if pl.get("metodo_lectura") == "ocr_visual" else "PDF oficial leído"
        n_d = len(result.get("declaraciones") or [])
        n_o = len(result.get("omisos") or [])
        return f"{n_d} decl. · {n_o} omisos"
    if fn_name == "calcular_uruguay":
        if result.get("sueldo_liquido") is not None:
            return f"Líquido {_fmt_uyu(float(result['sueldo_liquido']))}"
        if result.get("liquido_estimado") is not None:
            return f"IASS {_fmt_uyu(float(result.get('iass') or 0))}"
        if result.get("fecha_vencimiento"):
            return f"Vence {result['fecha_vencimiento']}"
        if result.get("resultado_actualizado") is not None:
            return f"{result['resultado_actualizado']} {result.get('unidad_destino', '')}"
        if result.get("ipd_base") is not None:
            return f"IPD base {_fmt_uyu(float(result['ipd_base']))}"
        return "Cálculo completado"
    if fn_name == "consultar_parametros_oficiales":
        parts = []
        if result.get("bps"):
            parts.append("BPS")
        if result.get("combustibles"):
            parts.append("URSEA/ANCAP")
        if result.get("cotizaciones"):
            parts.append("BCU")
        return " · ".join(parts) or "Valores oficiales"
    if fn_name == "consultar_mapa_estado":
        n = len(result.get("competencias") or [])
        return f"{n} vía{'s' if n != 1 else ''} institucional{'es' if n != 1 else ''}"
    if fn_name == "consultar_consejos_salarios":
        n = len(result.get("grupos_encontrados") or [])
        return f"{n} grupo{'s' if n != 1 else ''} MTSS"
    if fn_name == "consultar_control_publico":
        n_t = len((result.get("tcr") or {}).get("items") or []) + len((result.get("tcr") or {}).get("web_oficial") or [])
        n_u = len((result.get("uaip") or {}).get("items") or [])
        return f"{n_t} TCR · {n_u} UAIP"
    if fn_name == "consultar_defensa_consumidor":
        sipc_obj = result.get("sipc") or {}
        n_p = len(sipc_obj.get("productos") or [])
        n_n = len(result.get("noticias_mef") or [])
        return f"{n_p} prod. SIPC · {n_n} avisos"
    if fn_name == "leer_documento_oficial":
        pags = result.get("paginas")
        return f"{pags} pág. leídas" if pags else "Página leída"
    if fn_name == "redactar_escrito_oficial":
        return "Borrador listo"
    if fn_name == "consultar_proveedores_y_tarifas":
        if "proveedores" in result:
            return f"{len(result.get('proveedores') or [])} proveedores"
        return "UTE / SUCIVE / combustibles"
    if fn_name == "consultar_servicios_ciudadanos":
        if "prestaciones" in result:
            return f"{len(result.get('prestaciones') or [])} prestaciones"
        if "centros" in result:
            return f"{len(result.get('centros') or [])} centros ANEP"
        if "total_registros" in result:
            return f"{int(result.get('total_registros') or 0):,} registros".replace(",", ".")
        if "activo" in result:
            return "Advertencia activa" if result.get("activo") else "Sin advertencia activa"
        return "Datos actualizados"
    if fn_name == "analizar_incentivos_publicos":
        enf = result.get("enfoque") or ""
        if enf == "compras_discrecionalidad":
            return f"{result.get('directa_y_excepcion_pct', 0)}% directa/excepción".replace(".", ",")
        if enf == "cargos_confianza":
            return f"{int(result.get('total_ocupados_p_y_q') or 0):,} cargos P/Q ocupados".replace(",", ".")
        if enf == "pedidos_sin_respuesta":
            return f"{result.get('tasa_no_respuesta_pct', 0)}% sin respuesta/vencidos".replace(".", ",")
        if enf == "control_y_transparencia":
            jo = int((result.get("jutep_omisos") or {}).get("total_registros") or 0)
            ur = int((result.get("uaip_informacion_reservada") or {}).get("total_reservada") or 0)
            return f"{jo:,} omisos JUTEP · {ur:,} reservas UAIP".replace(",", ".")
        return f"{len(result.get('resumen_ejecutivo') or [])} bloques analizados"
    if fn_name == "consultar_presupuesto":
        anio = result.get("anio") or 2026
        tot = float(result.get("total_filtrado_uyu") or 0.0)
        return f"{_fmt_uyu(tot)} en {anio}"
    if fn_name == "consultar_puestos_publicos":
        rs = result.get("resumen") or {}
        occ = f"{int(rs.get('ocupados') or 0):,}".replace(",", ".")
        vac = f"{int(rs.get('vacantes') or 0):,}".replace(",", ".")
        return f"{occ} ocupados · {vac} vacantes"
    if fn_name == "buscar_catalogo_datos":
        items = result.get("datasets") or []
        return f"{len(items)} registro{'s' if len(items) != 1 else ''}"
    if fn_name == "consultar_recurso_datos":
        n_ret = len(result.get("filas") or [])
        if result.get("es_total_filtrado") and result.get("total_coincidencias_filtro") is not None:
            n_match = int(result.get("total_coincidencias_filtro") or 0)
            return f"{n_ret} de {n_match:,} coincidencias".replace(",", ".")
        n_tot = int(result.get("total_registros") or 0)
        if n_tot:
            return f"{n_ret} de {n_tot:,} filas".replace(",", ".")
        return f"{n_ret} fila{'s' if n_ret != 1 else ''}"
    if fn_name == "consultar_parlamento":
        items = result.get("items") or result.get("proyectos") or result.get("leyes") or []
        n = len(items)
        return f"{n} resultado{'s' if n != 1 else ''}"
    if fn_name == "buscar_web":
        n = len(result.get("resultados") or [])
        return f"{n} fuente{'s' if n != 1 else ''} encontrada{'s' if n != 1 else ''}"
    return "Completado"


_FINDING_JARGON_RE = re.compile(r"\b(?:sqlite|sql|ckan|datastore|ocds|soap|fts5|rag|ocr|json|csv|xml|base64|openrouter|deepseek|perplexity)\b", re.I)


def _clean_finding(text: Any, max_len: int = 48) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip(" ·—-:,;")
    if not s or _FINDING_JARGON_RE.search(s):
        return ""
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def _extract_step_findings(fn_name: str, result: dict[str, Any]) -> list[str]:
    """Return up to 3 short, citizen-friendly highlight pills from a tool result."""
    if not isinstance(result, dict) or result.get("error"):
        return []
    raw: list[str] = []
    try:
        if fn_name == "buscar_normativa":
            for it in (result.get("resultados") or result.get("articulos") or [])[:4]:
                norma = it.get("norma_titulo") or it.get("titulo_norma") or ""
                nro = it.get("nro_norma") or it.get("norma_nro") or ""
                art_raw = str(it.get("articulo") or it.get("nro_articulo") or "").strip()
                art_clean = re.sub(r"^(?:art[ií]culo|art\.?)\s*", "", art_raw, flags=re.I).strip()
                lbl = f"Ley {nro}" if nro and str(nro).isdigit() else norma[:26].strip()
                if art_clean:
                    lbl = f"{lbl} · Art. {art_clean}" if lbl else f"Art. {art_clean}"
                if lbl:
                    raw.append(lbl)
        elif fn_name == "consultar_norma_impo":
            titulo = result.get("titulo") or ""
            nro = result.get("nro") or ""
            tipo = str(result.get("tipo") or "").rstrip("s").title()
            if nro and tipo:
                raw.append(f"{tipo} {nro}")
            elif titulo:
                raw.append(titulo[:42])
            arts = result.get("articulos") or []
            if len(arts) == 1 and arts[0].get("articulo"):
                art_clean = re.sub(r"^(?:art[ií]culo|art\.?)\s*", "", str(arts[0]["articulo"]), flags=re.I).strip()
                raw.append(f"Art. {art_clean}")
                if arts[0].get("notas_vigencia"):
                    raw.append("Con nota de vigencia")
            elif arts:
                raw.append(f"{len(arts)} artículos leídos")
        elif fn_name == "analizar_incentivos_publicos":
            def _pct_es(v: Any) -> str:
                return f"{float(v or 0):.1f}%".replace(".", ",")
            enf = result.get("enfoque") or ""
            if enf == "compras_discrecionalidad":
                if result.get("total_procedimientos_clasificados"):
                    raw.append(f"{_pct_es(result.get('directa_y_excepcion_pct'))} directa/excepción")
                    raw.append(f"{_pct_es(result.get('licitaciones_pct'))} licitaciones")
                top_o = (result.get("top_organismos_mayor_compra_directa") or [])
                if top_o:
                    o_name = str(top_o[0]["organismo"])
                    if len(o_name) > 28:
                        o_name = o_name[:28].rsplit(" ", 1)[0] + "…"
                    raw.append(f"{o_name}: {_pct_es(top_o[0]['pct_directa_y_excepcion'])}")
            elif enf == "cargos_confianza":
                raw.append(f"{result.get('total_ocupados_p_y_q', 0)} cargos P/Q")
                if result.get("importe_mensual_total_uyu"):
                    raw.append(f"{_fmt_uyu(float(result['importe_mensual_total_uyu']))}/mes")
            elif enf == "pedidos_sin_respuesta":
                raw.append(f"{_pct_es(result.get('tasa_no_respuesta_pct'))} sin respuesta")
                top_p = (result.get("top_organismos_sin_respuesta") or [])
                if top_p:
                    p_name = str(top_p[0]["organismo"])
                    if len(p_name) > 24:
                        p_name = p_name[:24].rsplit(" ", 1)[0] + "…"
                    raw.append(f"{p_name}: {_pct_es(top_p[0]['tasa_no_respuesta_pct'])}")
            elif enf == "control_y_transparencia":
                jo = (result.get("jutep_omisos") or {}).get("total_registros", 0)
                ur = (result.get("uaip_informacion_reservada") or {}).get("total_reservada", 0)
                if jo:
                    raw.append(f"{jo:,} omisos JUTEP".replace(",", "."))
                if ur:
                    raw.append(f"{ur:,} reservas UAIP".replace(",", "."))
            else:
                c = result.get("compras_discrecionalidad") or {}
                p = result.get("pedidos_sin_respuesta") or {}
                ca = result.get("cargos_confianza") or {}
                if c.get("directa_y_excepcion_pct"):
                    raw.append(f"{_pct_es(c['directa_y_excepcion_pct'])} directa/exc.")
                if p.get("tasa_no_respuesta_pct"):
                    raw.append(f"{_pct_es(p['tasa_no_respuesta_pct'])} sin respuesta")
                if ca.get("total_ocupados_p_y_q"):
                    raw.append(f"{ca['total_ocupados_p_y_q']} cargos P/Q")
        elif fn_name == "consultar_mapa_estado":
            for m in (result.get("mecanismos_politicos") or [])[:2]:
                raw.append(m.get("tema") or "")
            for c in (result.get("competencias") or [])[:2]:
                raw.append(c.get("organismo_primario") or c.get("tema") or "")
        elif fn_name == "consultar_control_publico":
            tcr_items = (result.get("tcr") or {}).get("items") or result.get("items") or []
            tcr_web = (result.get("tcr") or {}).get("web_oficial") or []
            uaip_items = (result.get("uaip") or {}).get("items") or []
            res_n = (result.get("uaip") or {}).get("total_reservada") or result.get("total_reservada") or 0
            for it in (tcr_items or tcr_web)[:2]:
                if it.get("titulo"):
                    raw.append(str(it["titulo"]))
            if not tcr_items and not tcr_web and (result.get("tcr") or {}).get("total"):
                raw.append(f"{result['tcr']['total']} resoluciones TCR")
            if uaip_items:
                raw.append(f"{len(uaip_items)} dictámenes UAIP")
            if res_n:
                raw.append(f"{int(res_n):,} reservas".replace(",", "."))
        elif fn_name == "consultar_compras_estatales":
            if result.get("fecha_mas_reciente"):
                raw.append(f"Hasta {result['fecha_mas_reciente']}")
            tpm = result.get("totales_por_moneda") or []
            if isinstance(tpm, dict):
                tpm_items = list(tpm.items())[:2]
                for mon, tot_raw in tpm_items:
                    try:
                        tot = float(tot_raw or 0)
                    except (TypeError, ValueError):
                        tot = 0.0
                    if mon and tot > 0:
                        raw.append(_fmt_uyu(tot) if str(mon).upper() == "UYU" else f"{mon} {tot:,.0f}".replace(",", "."))
            elif isinstance(tpm, list):
                for m in tpm[:2]:
                    if not isinstance(m, dict):
                        continue
                    mon = m.get("moneda") or ""
                    try:
                        tot = float(m.get("total") or 0)
                    except (TypeError, ValueError):
                        tot = 0.0
                    if mon and tot > 0:
                        raw.append(_fmt_uyu(tot) if str(mon).upper() == "UYU" else f"{mon} {tot:,.0f}".replace(",", "."))
            for it in (result.get("items") or [])[:1]:
                if isinstance(it, dict) and it.get("organismo"):
                    raw.append(str(it["organismo"]))
        elif fn_name == "consultar_parlamento":
            for key in ("leyes", "proyectos", "llamados", "pedidos", "items"):
                lst = result.get(key) or []
                if isinstance(lst, list) and lst:
                    for it in lst[:2]:
                        t = it.get("titulo") or it.get("tema") or it.get("cargo") or ""
                        if t:
                            raw.append(str(t))
                    break
            if result.get("total_coincidentes"):
                raw.append(f"{int(result['total_coincidentes']):,} registros".replace(",", "."))
        elif fn_name == "consultar_presupuesto":
            for it in (result.get("desglose") or result.get("items") or [])[:3]:
                lbl = it.get("categoria") or it.get("area") or it.get("institucion") or ""
                val = float(it.get("total_uyu") or it.get("monto") or 0)
                if lbl and val > 0:
                    raw.append(f"{lbl[:22]}: {_fmt_uyu(val)}")
        elif fn_name == "calcular_uruguay":
            if result.get("tarifa_recomendada"):
                rec = "Doble Horario" if result["tarifa_recomendada"] == "doble_horario" else "Simple"
                raw.append(f"Conviene: {rec}")
                if result.get("ahorro_mensual_uyu"):
                    raw.append(f"Ahorro: {_fmt_uyu(float(result['ahorro_mensual_uyu']))}/mes")
            elif result.get("sueldo_liquido_uyu") is not None:
                raw.append(f"Líquido: {_fmt_uyu(float(result['sueldo_liquido_uyu']))}")
            elif result.get("fecha_vencimiento"):
                raw.append(f"Vence: {result['fecha_vencimiento']}")
            elif result.get("nuevo_alquiler_uyu") is not None:
                raw.append(f"Nuevo: {_fmt_uyu(float(result['nuevo_alquiler_uyu']))}")
            elif result.get("edad_minima_comun") is not None:
                raw.append(f"{result['edad_minima_comun']} años · {result.get('anio_estimado_retiro', '')}")
            elif result.get("multa_uyu") is not None:
                raw.append(f"Multa: {_fmt_uyu(float(result['multa_uyu']))}")
        elif fn_name == "leer_documento_oficial":
            if result.get("paginas"):
                raw.append(f"{result['paginas']} páginas")
            if result.get("titulo"):
                raw.append(str(result["titulo"]))
        elif fn_name == "redactar_escrito_oficial":
            if result.get("titulo"):
                raw.append(str(result["titulo"]))
            vb = (result.get("plazos") or {}).get("vencimiento_base")
            if vb:
                raw.append(f"Vence: {vb}")
        elif fn_name == "buscar_web":
            seen_dom: set[str] = set()
            for it in (result.get("resultados") or [])[:5]:
                dom = str(it.get("etiqueta") or it.get("dominio") or "").strip()
                if dom and dom.lower() not in seen_dom:
                    seen_dom.add(dom.lower())
                    raw.append(dom)
        elif fn_name == "buscar_tramites_estado":
            for it in (result.get("tramites") or result.get("items") or [])[:3]:
                if it.get("titulo"):
                    raw.append(str(it["titulo"]))
        elif fn_name == "consultar_bcu":
            for c in (result.get("cotizaciones") or [])[:3]:
                iso = c.get("iso") or ""
                val = c.get("valor_uyu")
                if iso and val is not None:
                    raw.append(f"{iso}: $U {val}")
        elif fn_name == "consultar_parametros_oficiales":
            bps = (result.get("bps") or {}).get("valores") or {}
            if bps.get("bpc"):
                raw.append(f"BPC: {_fmt_uyu(float(bps['bpc']))}")
            if bps.get("smn"):
                raw.append(f"SMN: {_fmt_uyu(float(bps['smn']))}")
        elif fn_name == "consultar_jutep":
            for d in (result.get("declaraciones") or [])[:2]:
                if d.get("nombre"):
                    raw.append(str(d["nombre"]))
            if result.get("total_omisos_indice"):
                raw.append(f"{int(result['total_omisos_indice']):,} omisos".replace(",", "."))

    except Exception:
        pass
    out: list[str] = []
    seen_out: set[str] = set()
    for item in raw:
        cleaned = _clean_finding(item)
        if cleaned and cleaned.lower() not in seen_out:
            seen_out.add(cleaned.lower())
            out.append(cleaned)
        if len(out) >= 3:
            break
    return out


_DEEP_DEPTH_RE = re.compile(
    r"\b(por qu[eé]|incentiv|mecanism|radiograf|compar[aáeé]|compras directas|"
    r"tribunal de cuentas|tcr|reiteraci[oó]n|sin respuesta|omisos|evoluci[oó]n|"
    r"presupuesto completo|cruz[aá]|analiz[aá]|cargos de confianza|partidos|"
    r"listas bloqueadas)\b",
    re.I,
)


def _resolve_depth(message: str, depth: str, mode: str) -> str:
    d = (depth or "auto").strip().lower()
    if d in ("rapido", "fast"):
        return "rapido"
    if d in ("fondo", "deep", "profundo") or (mode or "").strip().lower() == "detallado":
        return "fondo"
    msg = (message or "").strip()
    if len(msg) > 125 or _DEEP_DEPTH_RE.search(msg):
        return "fondo"
    return "rapido"


def _fmt_num_es(val: Any, decimals: int = 2) -> str:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return str(val or "")
    if decimals == 0:
        return f"{f:,.0f}".replace(",", ".")
    s = f"{f:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def _extract_answer_widgets(tool_outputs: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Extract up to 4 citizen-friendly instant KPI cards from tool outputs."""
    cards: list[dict[str, Any]] = []
    seen_labels: set[str] = set()

    def _add(label: str, value: str, sub: str = "", tone: str = "neutral", view: str = "") -> None:
        lbl = (label or "").strip()
        val = (value or "").strip()
        if not lbl or not val or lbl.lower() in seen_labels or len(cards) >= 4:
            return
        seen_labels.add(lbl.lower())
        cards.append({"label": lbl, "value": val, "sub": (sub or "").strip()[:48], "tone": tone, "view": view})

    try:
        for fn_name, res in tool_outputs:
            if not isinstance(res, dict) or res.get("error"):
                continue
            if fn_name == "calcular_uruguay":
                if res.get("sueldo_liquido_uyu") is not None:
                    _add("Sueldo líquido", _fmt_uyu(float(res["sueldo_liquido_uyu"])), "Estimado mensual", "accent", "calculadoras")
                if res.get("irpf_uyu") is not None:
                    _add("IRPF", _fmt_uyu(float(res["irpf_uyu"])), "Descuento mensual", "neutral", "calculadoras")
                if res.get("tarifa_recomendada"):
                    rec = "Doble Horario" if res["tarifa_recomendada"] == "doble_horario" else "Simple"
                    _add("Tarifa UTE sugerida", rec, "Según consumo ingresado", "accent", "calculadoras")
                if res.get("ahorro_mensual_uyu"):
                    _add("Ahorro estimado", f"{_fmt_uyu(float(res['ahorro_mensual_uyu']))}/mes", "Al cambiar de plan", "good", "calculadoras")
                if res.get("nuevo_alquiler_uyu") is not None:
                    _add("Nuevo alquiler", _fmt_uyu(float(res["nuevo_alquiler_uyu"])), "Con reajuste oficial", "accent", "calculadoras")
                if res.get("edad_minima_comun") is not None:
                    _add("Edad jubilatoria", f"{res['edad_minima_comun']} años", f"Retiro aprox. {res.get('anio_estimado_retiro', '')}".strip(), "accent", "calculadoras")
                if res.get("multa_uyu") is not None:
                    _add("Multa estimada", _fmt_uyu(float(res["multa_uyu"])), "Referencia SUCIVE", "warn", "calculadoras")
                if res.get("fecha_vencimiento"):
                    _add("Vencimiento hábil", str(res["fecha_vencimiento"]), "Sin fines de semana ni feriados", "accent", "calculadoras")
            elif fn_name == "consultar_bcu":
                cots = res.get("cotizaciones") or []
                if isinstance(cots, list):
                    for c in cots:
                        if not isinstance(c, dict):
                            continue
                        iso = str(c.get("iso") or "").upper()
                        val = c.get("valor_uyu")
                        if val is None:
                            continue
                        if iso in ("USD", "USD_BILLETE"):
                            _add("Dólar BCU", f"$U {_fmt_num_es(val, 2)}", str(c.get("fecha") or res.get("fecha") or "Cierre oficial"), "accent", "semana")
                        elif iso == "UI":
                            _add("Unidad Indexada", f"$U {_fmt_num_es(val, 4)}", str(c.get("fecha") or "BCU"), "neutral", "semana")
                        elif iso == "UR":
                            _add("Unidad Reajustable", f"$U {_fmt_num_es(val, 2)}", str(c.get("fecha") or "BCU"), "neutral", "semana")
            elif fn_name == "consultar_parametros_oficiales":
                bps = (res.get("bps") or {}).get("valores") or {}
                if bps.get("bpc"):
                    _add("BPC vigente", _fmt_uyu(float(bps["bpc"])), "Base de Prestaciones (BPS)", "accent", "calculadoras")
                if bps.get("smn"):
                    _add("Salario Mínimo", _fmt_uyu(float(bps["smn"])), "Referencia BPS", "neutral", "calculadoras")
                ursea = (res.get("ursea") or {}).get("combustibles") or []
                if isinstance(ursea, list):
                    for comb in ursea:
                        nom = str(comb.get("nombre") or comb.get("producto") or "")
                        prec = comb.get("precio_litro") or comb.get("precio_uyu")
                        if "super" in nom.lower() and prec:
                            _add("Nafta Súper 95", f"$U {_fmt_num_es(prec, 2)}/L", "URSEA / ANCAP", "neutral", "servicios")
                            break
            elif fn_name == "analizar_incentivos_publicos":
                def _p(v: Any) -> str:
                    return f"{_fmt_num_es(v, 1)}%"
                enf = res.get("enfoque") or ""
                if enf == "compras_discrecionalidad" and res.get("total_procedimientos_clasificados"):
                    _add("Compra directa / exc.", _p(res.get("directa_y_excepcion_pct")), f"Sobre {_fmt_num_es(res['total_procedimientos_clasificados'], 0)} compras", "warn", "control")
                    _add("Licitaciones", _p(res.get("licitaciones_pct")), "Procedimiento competitivo", "neutral", "control")
                elif enf == "cargos_confianza":
                    if res.get("total_ocupados_p_y_q"):
                        _add("Cargos P / Q", _fmt_num_es(res["total_ocupados_p_y_q"], 0), "Particular confianza ocupados", "warn", "parlamento")
                    if res.get("importe_mensual_total_uyu"):
                        _add("Costo mensual", _fmt_uyu(float(res["importe_mensual_total_uyu"])), "Escalafones P y Q", "neutral", "parlamento")
                elif enf == "pedidos_sin_respuesta":
                    if res.get("tasa_no_respuesta_pct") is not None:
                        _add("Pedidos sin respuesta", _p(res.get("tasa_no_respuesta_pct")), f"Sobre {_fmt_num_es(res.get('total_pedidos', 0), 0)} pedidos", "warn", "parlamento")
                elif enf == "control_y_transparencia":
                    jo = (res.get("jutep_omisos") or {}).get("total_registros")
                    ur = (res.get("uaip_informacion_reservada") or {}).get("total_reservada")
                    if jo:
                        _add("Omisos JUTEP", _fmt_num_es(jo, 0), "Sin declaración vigente", "warn", "jutep")
                    if ur:
                        _add("Reservas UAIP", _fmt_num_es(ur, 0), "Información reservada", "neutral", "control")
                else:
                    c = res.get("compras_discrecionalidad") or {}
                    p = res.get("pedidos_sin_respuesta") or {}
                    ca = res.get("cargos_confianza") or {}
                    if c.get("directa_y_excepcion_pct"):
                        _add("Compra directa / exc.", _p(c["directa_y_excepcion_pct"]), "ARCE 2026", "warn", "control")
                    if p.get("tasa_no_respuesta_pct"):
                        _add("Pedidos sin respuesta", _p(p["tasa_no_respuesta_pct"]), "Parlamento", "warn", "parlamento")
                    if ca.get("total_ocupados_p_y_q"):
                        _add("Cargos P / Q", _fmt_num_es(ca["total_ocupados_p_y_q"], 0), "Particular confianza", "neutral", "parlamento")
            elif fn_name == "consultar_compras_estatales":
                if res.get("fecha_mas_reciente"):
                    _add("ARCE actualizado", str(res["fecha_mas_reciente"]), "Última fecha registrada", "neutral", "semana")
                tpm = res.get("totales_por_moneda")
                if isinstance(tpm, dict):
                    for mon, tot_raw in list(tpm.items())[:1]:
                        tot = float(tot_raw or 0)
                        if tot > 0:
                            val_s = _fmt_uyu(tot) if str(mon).upper() == "UYU" else f"{mon} {_fmt_num_es(tot, 0)}"
                            _add("Monto acumulado", val_s, f"En {mon}", "accent", "semana")
            elif fn_name == "consultar_presupuesto":
                for it in (res.get("desglose") or res.get("items") or [])[:2]:
                    if not isinstance(it, dict):
                        continue
                    lbl = str(it.get("categoria") or it.get("area") or it.get("institucion") or "").strip()
                    val = float(it.get("total_uyu") or it.get("monto") or 0)
                    if lbl and val > 0:
                        _add(lbl[:26], _fmt_uyu(val), "Presupuesto Nacional", "accent", "presupuesto")
            elif fn_name == "consultar_indicadores_economia":
                infl = res.get("inflacion_interanual_pct") or (res.get("ipc") or {}).get("interanual_pct")
                desemp = res.get("desempleo_pct") or (res.get("empleo") or {}).get("desempleo_pct")
                if infl is not None:
                    _add("Inflación interanual", f"{_fmt_num_es(infl, 2)}%", "INE", "neutral", "semana")
                if desemp is not None:
                    _add("Desempleo", f"{_fmt_num_es(desemp, 1)}%", "INE", "neutral", "semana")
    except Exception:
        pass
    return cards[:4]


def search_ckan_live(
    conn,
    query: str = "",
    solo_transparencia: bool = False,
    limit: int = 8,
) -> tuple[list[dict[str, Any]], int, str]:
    """Combine live CKAN API search with local hybrid semantic catalog index (preserving resource_id & datastore_active)."""
    limit = max(1, min(int(limit or 8), 30))
    q_clean = (query or "").strip()

    live_items: list[dict[str, Any]] = []
    live_total = 0
    params: dict[str, Any] = {
        "rows": limit,
        "sort": "metadata_modified desc" if not q_clean else "score desc, metadata_modified desc",
    }
    if q_clean:
        params["q"] = q_clean
    if solo_transparencia:
        params["fq"] = "groups:transparencia"

    url = "https://catalogodatos.gub.uy/api/3/action/package_search?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
        result_obj = payload.get("result") or {}
        live_total = int(result_obj.get("count") or 0)
        pkgs = result_obj.get("results") or []
        for p in pkgs:
            name = p.get("name") or ""
            org = (p.get("organization") or {}).get("title") or ""
            resources = p.get("resources") or []
            fmts = sorted({str(r.get("format") or "").upper() for r in resources if r.get("format")})
            groups = sorted({str(g.get("name") or "") for g in (p.get("groups") or []) if g.get("name")})
            notes_raw = re.sub(r"<[^>]+>", " ", p.get("notes") or "")
            notes_clean = re.sub(r"\s+", " ", notes_raw).strip()
            res_list = [
                {
                    "id": str(r.get("id") or ""),
                    "name": r.get("name") or r.get("description") or "Recurso",
                    "format": (r.get("format") or "").upper(),
                    "url": r.get("url") or "",
                    "datastore_active": bool(r.get("datastore_active")),
                }
                for r in resources[:8]
                if r.get("url") or r.get("datastore_active")
            ]
            live_items.append(
                {
                    "id": p.get("id") or name,
                    "name": name,
                    "title": p.get("title") or name,
                    "organization": org,
                    "notes": notes_clean[:420],
                    "metadata_modified": (p.get("metadata_modified") or "")[:10],
                    "formats": fmts,
                    "groups": groups,
                    "url": f"https://catalogodatos.gub.uy/dataset/{name}",
                    "resources": res_list,
                    "source": "en_vivo",
                }
            )
    except Exception:
        live_items = []

    local_items: list[dict[str, Any]] = []
    if q_clean:
        try:
            local_items = search_datasets_hybrid(
                conn, query=q_clean, solo_transparencia=solo_transparencia, limit=limit
            )
        except Exception:
            local_items = search_cached_catalog(
                conn, query=q_clean, solo_transparencia=solo_transparencia, limit=limit
            )
    elif not live_items:
        local_items = search_cached_catalog(
            conn, query="", solo_transparencia=solo_transparencia, limit=limit
        )

    if live_items and not local_items:
        return live_items[:limit], live_total, "en_vivo"
    if local_items and not live_items:
        return local_items[:limit], len(local_items), "indice_local"

    # Fuse live & hybrid local results: prefer live copy on collision (freshest resources/metadata)
    # while letting semantic local matches fill gaps for natural-language citizen queries.
    merged: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    live_by_name = {it["name"]: it for it in live_items}

    i = 0
    while len(merged) < limit and (i < len(live_items) or i < len(local_items)):
        if i < len(live_items):
            cand = live_items[i]
            if cand["name"] not in seen_names:
                seen_names.add(cand["name"])
                merged.append(cand)
        if len(merged) < limit and i < len(local_items):
            cand_l = local_items[i]
            cname = cand_l["name"]
            if cname not in seen_names:
                seen_names.add(cname)
                merged.append(live_by_name.get(cname, cand_l))
        i += 1

    return merged[:limit], max(live_total, len(merged)), ("en_vivo" if live_items else "indice_local")


def _add_citation(
    citations: list[dict[str, Any]],
    seen: dict[str, int],
    cit: dict[str, Any],
    lock: threading.Lock | None = None,
) -> int:
    key = cit.get("id") or cit.get("url") or ""
    if not key:
        return 0
    if lock is not None:
        with lock:
            if key in seen:
                return seen[key]
            idx = len(citations) + 1
            cit_copy = dict(cit)
            cit_copy["idx"] = idx
            seen[key] = idx
            citations.append(cit_copy)
            return idx
    if key in seen:
        return seen[key]
    idx = len(citations) + 1
    cit_copy = dict(cit)
    cit_copy["idx"] = idx
    seen[key] = idx
    citations.append(cit_copy)
    return idx


def _execute_tool(
    name: str,
    args: dict[str, Any],
    citations: list[dict[str, Any]],
    seen_citations: dict[str, int],
    cit_lock: threading.Lock | None = None,
    web_budget: dict[str, int] | None = None,
    ocr_budget: dict[str, int] | None = None,
) -> dict[str, Any]:
    conn = get_conn()
    try:
        if name == "buscar_normativa":
            q = args.get("query") or ""
            nro = args.get("nro_norma")
            lim = int(args.get("limit") or 8)
            hits = search_articles_hybrid(conn, q, nro_norma=nro, limit=lim)
            articles_out = []
            has_semantic = False
            for hit_idx, h in enumerate(hits):
                mtype = h.get("match_type") or "lexico"
                if mtype in ("hibrido", "semantico"):
                    has_semantic = True
                norm_label = (
                    "Constitución de la República"
                    if h["tipo_norma"].upper().startswith("CONSTITUC")
                    else f"{h['tipo_norma']} N° {h['nro_norma']}/{h['anio_norma']}"
                )
                meta_info: dict[str, Any] = {
                    "norma_id": h["norma_id"],
                    "nro_norma": h["nro_norma"],
                    "nro_articulo": h["nro_articulo"],
                    "fecha_publicacion": h["fecha_publicacion"],
                    "match_type": mtype,
                }
                if "semantic_score" in h:
                    meta_info["semantic_score"] = h["semantic_score"]
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"{h['norma_id']}:{h['nro_articulo']}",
                        "tipo": "ley",
                        "titulo": f"{norm_label} — {h['titulo_articulo']}",
                        "subtitulo": h["nombre_norma"],
                        "extracto": h["texto_articulo"][:900],
                        "url": h["url_articulo"],
                        "meta": meta_info,
                    },
                    lock=cit_lock,
                )
                art_entry: dict[str, Any] = {
                    "cita_id": cid,
                    "norma": f"{h['tipo_norma']} N° {h['nro_norma']}/{h['anio_norma']} ({h['nombre_norma']})",
                    "articulo": h["titulo_articulo"],
                    "seccion": h["titulos_articulo"],
                    "coincidencia": mtype,
                    "texto": h["texto_articulo"][:2400],
                    "url_oficial": h["url_articulo"],
                    "fecha_publicacion": h["fecha_publicacion"],
                }
                if hit_idx < 4 and h.get("id") is not None:
                    neighbors = get_article_neighbors(conn, h["norma_id"], int(h["id"]))
                    if neighbors:
                        art_entry["contexto_vecino"] = neighbors
                articles_out.append(art_entry)
            modo_busqueda = "híbrido" if has_semantic else "léxico"
            return {
                "total_encontrados": len(hits),
                "modo_busqueda": modo_busqueda,
                "articulos": articles_out,
            }

        if name == "explorar_fuentes_oficiales":
            q = (args.get("query") or "").strip()
            if not q:
                return {"error": "Se requiere un término o tema de búsqueda."}

            def _sub_leyes() -> list[dict[str, Any]]:
                c = get_conn()
                try:
                    hits = search_articles_hybrid(c, q, limit=4)
                    out = []
                    for h in hits:
                        norm_label = (
                            "Constitución de la República"
                            if h["tipo_norma"].upper().startswith("CONSTITUC")
                            else f"{h['tipo_norma']} N° {h['nro_norma']}/{h['anio_norma']}"
                        )
                        cid = _add_citation(
                            citations,
                            seen_citations,
                            {
                                "id": f"{h['norma_id']}:{h['nro_articulo']}",
                                "tipo": "ley",
                                "titulo": f"{norm_label} — {h['titulo_articulo']}",
                                "subtitulo": h["nombre_norma"],
                                "extracto": h["texto_articulo"][:900],
                                "url": h["url_articulo"],
                                "meta": {
                                    "norma_id": h["norma_id"],
                                    "nro_norma": h["nro_norma"],
                                    "nro_articulo": h["nro_articulo"],
                                    "match_type": h.get("match_type", "lexico"),
                                },
                            },
                            lock=cit_lock,
                        )
                        out.append(
                            {
                                "cita_id": cid,
                                "norma": norm_label,
                                "articulo": h["titulo_articulo"],
                                "texto": h["texto_articulo"][:900],
                                "url_oficial": h["url_articulo"],
                            }
                        )
                    return out
                finally:
                    c.close()

            def _sub_presupuesto() -> dict[str, Any]:
                c = get_conn()
                try:
                    res = query_budget(c, filtro=q, agrupar_por="institucion", anio=2026, tabla="gastos", limit=4)
                    if res["total_filtrado_uyu"] <= 0:
                        return {"total_filtrado_uyu": 0, "items": []}
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"presupuesto:gastos:2026:institucion:{res['filtro']}",
                            "tipo": "presupuesto",
                            "titulo": f"Presupuesto Nacional 2026 — Gastos (filtro: {q})",
                            "subtitulo": "MEF / Contaduría General de la Nación · Ley N° 20.446",
                            "extracto": (
                                f"Total filtrado 2026: {_fmt_uyu(res['total_filtrado_uyu'])} "
                                f"sobre {_fmt_uyu(res['total_general_uyu'])}."
                            ),
                            "url": PRESUPUESTO_GASTOS_SOURCE_URL,
                            "meta": {"anio": 2026, "tabla": "gastos"},
                        },
                        lock=cit_lock,
                    )
                    res["cita_id"] = cid
                    return {
                        "cita_id": cid,
                        "total_filtrado_uyu": res["total_filtrado_uyu"],
                        "items": res["items"],
                    }
                finally:
                    c.close()

            def _sub_pedidos() -> dict[str, Any]:
                c = get_conn()
                try:
                    res = search_parlamento_pedidos(c, query=q, limit=3)
                    out = []
                    for it in res["items"]:
                        url_link = it.get("url_contestacion") or it.get("url_oficio") or it.get("url_fuente") or "https://catalogodatos.gub.uy/organization/parlamento-uruguayo"
                        cid = _add_citation(
                            citations,
                            seen_citations,
                            {
                                "id": f"parl:pedido:{it.get('id')}",
                                "tipo": "parlamento",
                                "titulo": f"Pedido de Informes — {it.get('organismo') or 'Organismo'} ({it.get('fecha') or ''})",
                                "subtitulo": f"Autor: {it.get('autores') or ''} · {it.get('estado') or ''}",
                                "extracto": (it.get("tema") or "")[:500],
                                "url": url_link,
                                "meta": {"subtipo": "pedido_informe"},
                            },
                            lock=cit_lock,
                        )
                        out.append(
                            {
                                "cita_id": cid,
                                "organismo": it.get("organismo"),
                                "fecha": it.get("fecha"),
                                "estado": it.get("estado"),
                                "tema": (it.get("tema") or "")[:300],
                            }
                        )
                    return {"total_coincidentes": res["total_coincidentes"], "items": out}
                finally:
                    c.close()

            def _sub_proyectos() -> list[dict[str, Any]]:
                items = search_parlamento_proyectos_live(query=q, limit=3)
                out = []
                for it in items:
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"parl:proyecto:{it.get('asunto_nro') or it.get('url')}",
                            "tipo": "parlamento",
                            "titulo": f"{it.get('tipo_proyecto') or 'Proyecto'} · Asunto N° {it.get('asunto_nro') or 'S/N'}",
                            "subtitulo": f"{it.get('cuerpo') or 'Parlamento'} · Ingreso {it.get('fecha_ingreso') or ''}".strip(),
                            "extracto": f"{it.get('titulo') or ''}\n{it.get('ultima_actuacion') or ''}".strip(),
                            "url": it.get("url") or "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/proyectos-ingresados",
                            "meta": {"subtipo": "proyecto"},
                        },
                        lock=cit_lock,
                    )
                    out.append(
                        {
                            "cita_id": cid,
                            "asunto_nro": it.get("asunto_nro"),
                            "fecha_ingreso": it.get("fecha_ingreso"),
                            "titulo": it.get("titulo"),
                            "ultima_actuacion": it.get("ultima_actuacion"),
                            "url": it.get("url"),
                        }
                    )
                return out

            def _sub_tramites() -> list[dict[str, Any]]:
                c = get_conn()
                try:
                    hits = search_tramites_hybrid(c, q, limit=4)
                    out = []
                    for tr in hits:
                        url_link = tr.get("url_tramite") or tr.get("url_online") or "https://www.gub.uy/tramites/"
                        cid = _add_citation(
                            citations,
                            seen_citations,
                            {
                                "id": f"tramite:{tr['id']}",
                                "tipo": "tramite",
                                "titulo": tr["nombre"],
                                "subtitulo": tr.get("institucion") or "Trámite oficial (gub.uy)",
                                "extracto": (tr.get("que_es") or tr.get("requisitos") or "")[:450],
                                "url": url_link,
                                "meta": {"id": tr["id"], "match_type": tr.get("match_type", "lexico")},
                            },
                            lock=cit_lock,
                        )
                        out.append(
                            {
                                "cita_id": cid,
                                "nombre": tr["nombre"],
                                "institucion": tr.get("institucion"),
                                "tiene_costo": tr.get("tiene_costo"),
                                "costo_detalle": tr.get("costo_detalle"),
                                "que_es": (tr.get("que_es") or "")[:360],
                                "requisitos": (tr.get("requisitos") or "")[:420],
                                "url_tramite": url_link,
                                "url_online": tr.get("url_online"),
                            }
                        )
                    return out
                finally:
                    c.close()

            _econ_hints = (
                "dolar", "euro", "real", "ui", "ur", "inflacion", "ipc", "salario",
                "fiscal", "deficit", "deuda", "economia", "cotizacion", "bcu", "ine",
                "mef", "cambio", "precio", "impuesto", "alquiler", "bpc", "peso",
            )
            q_norm_exp = _norm_text(q) + " "
            want_econ = any(h in q_norm_exp for h in _econ_hints)

            def _sub_economia() -> dict[str, Any]:
                snap = fetch_macro_indicators()
                bcu = snap.get("bcu") or {}
                ine = snap.get("ine") or {}
                mef = snap.get("mef") or {}
                out_e: dict[str, Any] = {}
                if not bcu.get("error") and bcu.get("cotizaciones"):
                    cid_b = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"bcu:{bcu.get('fecha_cierre')}",
                            "tipo": "bcu",
                            "titulo": f"Cotizaciones oficiales del BCU ({bcu.get('fecha_cierre')})",
                            "subtitulo": "Banco Central del Uruguay",
                            "extracto": " · ".join(f"{c['iso']}: $U {c['valor_uyu']}" for c in (bcu.get("cotizaciones") or [])[:6]),
                            "url": bcu.get("url_fuente") or "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx",
                            "meta": {"source": "bcu"},
                        },
                        lock=cit_lock,
                    )
                    out_e["bcu"] = {"cita_id": cid_b, "fecha_cierre": bcu.get("fecha_cierre"), "cotizaciones": bcu.get("cotizaciones")}
                if not ine.get("error") and ine.get("indicadores"):
                    cid_i = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": "economia:ine:home",
                            "tipo": "economia",
                            "titulo": "Indicadores económicos del INE",
                            "subtitulo": "Instituto Nacional de Estadística",
                            "extracto": " | ".join(it["texto"] for it in (ine.get("indicadores") or [])[:4]),
                            "url": ine.get("url_fuente") or "https://www.gub.uy/instituto-nacional-estadistica/",
                            "meta": {"source": "ine"},
                        },
                        lock=cit_lock,
                    )
                    out_e["ine"] = {"cita_id": cid_i, "indicadores": ine.get("indicadores")[:6]}
                if not mef.get("error") and mef.get("resumen"):
                    cid_m = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": "economia:mef:fiscal",
                            "tipo": "economia",
                            "titulo": "Resultado Fiscal del Sector Público (MEF)",
                            "subtitulo": "Ministerio de Economía y Finanzas",
                            "extracto": mef.get("resumen")[:400],
                            "url": mef.get("url_fuente") or "https://www.gub.uy/ministerio-economia-finanzas/tematica/resultados-del-sector-publico",
                            "meta": {"source": "mef"},
                        },
                        lock=cit_lock,
                    )
                    out_e["mef"] = {"cita_id": cid_m, "resumen": mef.get("resumen")}
                return out_e

            want_salud = any(h in q_norm_exp for h in ("mutualista", "asse", "casmu", "espanola", "medica", "espera", "ticket", "orden", "fonasa", "salud", "hospital", "consulta"))
            want_compras = any(h in q_norm_exp for h in ("licitacion", "compra", "adjudicacion", "arce", "proveedor", "gasto estatal", "contrato"))
            want_jutep = any(h in q_norm_exp for h in ("declaracion jurada", "ddjj", "patrimonio", "jutep", "omiso", "bienes e ingresos"))
            want_concursa = any(h in q_norm_exp for h in ("concurso", "llamado", "empleo publico", "trabajo en el estado", "vacante", "uruguay concursa"))

            def _sub_salud() -> list[dict[str, Any]]:
                c = get_conn()
                try:
                    res = query_salud_prestadores(c, categoria="espera", limit=5)
                    items = res.get("prestadores") or []
                    if items:
                        cid_s = _add_citation(
                            citations,
                            seen_citations,
                            {
                                "id": "salud:msp:resumen",
                                "tipo": "salud",
                                "titulo": "MSP — A tu Servicio (Prestadores de Salud)",
                                "subtitulo": "Ministerio de Salud Pública · Datos Abiertos",
                                "extracto": "Prestadores principales: " + ", ".join(it["nombre"] for it in items[:5]),
                                "url": "https://catalogodatos.gub.uy/dataset/msp-a-tu-servicio",
                                "meta": {"source": "salud_msp"},
                            },
                            lock=cit_lock,
                        )
                        return [{"cita_id": cid_s, "nombre": it["nombre"], "total_usuarios": it["total_usuarios"]} for it in items[:5]]
                    return []
                finally:
                    c.close()

            def _sub_compras() -> dict[str, Any]:
                c = get_conn()
                try:
                    res = query_compras_estatales(c, query=q, limit=4)
                    if res["total_coincidentes"] <= 0:
                        return {}
                    f_max = res.get("fecha_mas_reciente") or "2026"
                    cid_c = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"compras:2026:exp:{q[:40]}",
                            "tipo": "arce",
                            "titulo": f"Compras Estatales 2026 — \"{q[:48]}\"",
                            "subtitulo": f"ARCE (hasta {f_max}) · {res['total_coincidentes']} registros coincidentes",
                            "extracto": "; ".join(f"{it['organismo']}: {it.get('proveedor') or it.get('estado')} ({it['moneda']} {it['monto']:,.0f})" for it in res["items"][:3]),
                            "url": res["url_fuente"],
                            "meta": {"source": "arce_ocds", "anio": res.get("anio", 2026)},
                        },
                        lock=cit_lock,
                    )
                    res["cita_id"] = cid_c
                    return {"cita_id": cid_c, "total_coincidentes": res["total_coincidentes"], "items": res["items"][:3]}
                finally:
                    c.close()

            def _sub_jutep() -> dict[str, Any]:
                c = get_conn()
                try:
                    res = search_jutep(c, query=q, limit=4)
                    decs = res.get("declaraciones") or []
                    if not decs and not res.get("omisos"):
                        return {}
                    if decs:
                        d0 = decs[0]
                        cid_j = _add_citation(
                            citations,
                            seen_citations,
                            {
                                "id": f"jutep:pdf:{d0['url_pdf']}",
                                "tipo": "jutep",
                                "titulo": f"JUTEP — {d0['nombre']} ({d0.get('anio') or ''})",
                                "subtitulo": d0.get("organismo") or "Declaración Jurada de Bienes e Ingresos",
                                "extracto": d0.get("titulo_pagina") or "",
                                "url": d0["url_pdf"],
                                "meta": {"source": "jutep"},
                            },
                            lock=cit_lock,
                        )
                        d0["cita_id"] = cid_j
                    return {"declaraciones": decs[:3], "omisos": (res.get("omisos") or [])[:3]}
                finally:
                    c.close()

            def _sub_concursa() -> list[dict[str, Any]]:
                res = search_uruguay_concursa_live(query="", estado="Abierto", limit=4)
                items = res.get("llamados") or []
                out = []
                for it in items[:4]:
                    cid_u = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"concursa:{it['id']}",
                            "tipo": "concursa",
                            "titulo": f"Uruguay Concursa {it['numero']} — {it['titulo']}",
                            "subtitulo": f"{it['organismo']} · Cierre {it['fecha_cierre']}",
                            "extracto": f"Salario: {it['salario'] or 'ver bases'} · {it['lugar']}",
                            "url": it["url"],
                            "meta": {"source": "concursa"},
                        },
                        lock=cit_lock,
                    )
                    out.append({"cita_id": cid_u, "numero": it["numero"], "titulo": it["titulo"], "organismo": it["organismo"], "cierre": it["fecha_cierre"], "salario": it["salario"], "url": it["url"]})
                return out

            with concurrent.futures.ThreadPoolExecutor(max_workers=8) as sub_pool:
                f_ley = sub_pool.submit(_sub_leyes)
                f_tr = sub_pool.submit(_sub_tramites)
                f_pre = sub_pool.submit(_sub_presupuesto)
                f_ped = sub_pool.submit(_sub_pedidos)
                f_pro = sub_pool.submit(_sub_proyectos)
                f_eco = sub_pool.submit(_sub_economia) if want_econ else None
                f_sal = sub_pool.submit(_sub_salud) if want_salud else None
                f_com = sub_pool.submit(_sub_compras) if want_compras else None
                f_jut = sub_pool.submit(_sub_jutep) if want_jutep else None
                f_con = sub_pool.submit(_sub_concursa) if want_concursa else None

                def _safe(f, fallback):
                    try:
                        return f.result(timeout=15)
                    except Exception:
                        return fallback

                exp_res: dict[str, Any] = {
                    "query": q,
                    "leyes": _safe(f_ley, []),
                    "tramites": _safe(f_tr, []),
                    "presupuesto": _safe(f_pre, {"total_filtrado_uyu": 0, "items": []}),
                    "pedidos_parlamento": _safe(f_ped, {"total_coincidentes": 0, "items": []}),
                    "proyectos_parlamento": _safe(f_pro, []),
                }
                if f_eco is not None:
                    exp_res["economia"] = _safe(f_eco, {})
                if f_sal is not None:
                    exp_res["salud"] = _safe(f_sal, [])
                if f_com is not None:
                    exp_res["compras"] = _safe(f_com, {})
                if f_jut is not None:
                    exp_res["jutep"] = _safe(f_jut, {})
                if f_con is not None:
                    exp_res["concursos"] = _safe(f_con, [])
                return exp_res

        if name == "buscar_tramites_estado":
            q = (args.get("query") or "").strip()
            lim = int(args.get("limit") or 5)
            hits = search_tramites_hybrid(conn, q, limit=lim)
            tramites_out = []
            for tr in hits:
                url_link = tr.get("url_tramite") or tr.get("url_online") or "https://www.gub.uy/tramites/"
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"tramite:{tr['id']}",
                        "tipo": "tramite",
                        "titulo": tr["nombre"],
                        "subtitulo": tr.get("institucion") or "Trámite oficial (gub.uy)",
                        "extracto": (
                            (tr.get("que_es") or "")
                            + (f"\nCosto: {tr.get('costo_detalle') or tr.get('tiene_costo')}" if (tr.get("costo_detalle") or tr.get("tiene_costo")) else "")
                        ).strip()[:500],
                        "url": url_link,
                        "meta": {"id": tr["id"], "match_type": tr.get("match_type", "lexico")},
                    },
                    lock=cit_lock,
                )
                tramites_out.append(
                    {
                        "cita_id": cid,
                        "nombre": tr["nombre"],
                        "institucion": tr.get("institucion"),
                        "institucion_padre": tr.get("institucion_padre"),
                        "que_es": tr.get("que_es"),
                        "requisitos": tr.get("requisitos"),
                        "tiene_costo": tr.get("tiene_costo"),
                        "costo_detalle": tr.get("costo_detalle"),
                        "canales": tr.get("canales"),
                        "como_se_hace": tr.get("como_se_hace"),
                        "direcciones": tr.get("direcciones"),
                        "url_tramite": url_link,
                        "url_online": tr.get("url_online"),
                        "email": tr.get("email"),
                        "actualizado": tr.get("actualizado"),
                        "match_type": tr.get("match_type", "lexico"),
                    }
                )
            return {
                "query": q,
                "total_encontrados": len(tramites_out),
                "tramites": tramites_out,
            }

        if name == "consultar_bcu":
            res = fetch_bcu_rates(
                monedas=args.get("monedas"),
                fecha_desde=args.get("fecha_desde"),
                fecha_hasta=args.get("fecha_hasta"),
                monto=args.get("monto"),
                moneda_origen=args.get("moneda_origen"),
            )
            if res.get("error"):
                return res
            conv = res.get("conversion")
            extracto_lines = [
                f"{c['nombre']} ({c['iso']}): $U {c['valor_uyu']} (cierre {c['fecha']})"
                for c in (res.get("cotizaciones") or [])[:6]
            ]
            if conv:
                extracto_lines.insert(
                    0,
                    f"Conversión exacta: {conv['monto_origen']} {conv['moneda_origen']} = $U {conv['resultado_uyu']} (cotización $U {conv['cotizacion_uyu']})",
                )
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"bcu:{res.get('fecha_desde')}:{res.get('fecha_hasta')}",
                    "tipo": "bcu",
                    "titulo": f"Cotizaciones oficiales del BCU (cierre {res.get('fecha_cierre')})",
                    "subtitulo": "Banco Central del Uruguay · Dólar, Euro, Real, Peso Arg., UI y UR",
                    "extracto": "\n".join(extracto_lines)[:500],
                    "url": res.get("url_fuente") or "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx",
                    "meta": {"source": "bcu", "fecha_cierre": res.get("fecha_cierre")},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "consultar_indicadores_economia":
            snap = fetch_macro_indicators()
            out_m: dict[str, Any] = {
                "tema": (args.get("tema") or "general").strip().lower(),
                "actualizado_en": snap.get("actualizado_en"),
            }
            ine = snap.get("ine") or {}
            if not ine.get("error") and ine.get("indicadores"):
                cid_i = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": "economia:ine:home",
                        "tipo": "economia",
                        "titulo": "Indicadores económicos del INE (IPC, Salarios, Construcción)",
                        "subtitulo": "Instituto Nacional de Estadística",
                        "extracto": " | ".join(it["texto"] for it in (ine.get("indicadores") or [])[:5])[:500],
                        "url": ine.get("url_fuente") or "https://www.gub.uy/instituto-nacional-estadistica/",
                        "meta": {"source": "ine"},
                    },
                    lock=cit_lock,
                )
                out_m["ine"] = {
                    "cita_id": cid_i,
                    "organismo": ine.get("organismo"),
                    "indicadores": ine.get("indicadores"),
                    "url_fuente": ine.get("url_fuente"),
                }
            mef = snap.get("mef") or {}
            if not mef.get("error") and (mef.get("resumen") or mef.get("informes")):
                cid_m = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": "economia:mef:fiscal",
                        "tipo": "economia",
                        "titulo": "Resultado Fiscal del Sector Público (MEF)",
                        "subtitulo": "Ministerio de Economía y Finanzas",
                        "extracto": (mef.get("resumen") or "")[:450],
                        "url": mef.get("url_fuente") or "https://www.gub.uy/ministerio-economia-finanzas/tematica/resultados-del-sector-publico",
                        "meta": {"source": "mef"},
                    },
                    lock=cit_lock,
                )
                out_m["mef"] = {
                    "cita_id": cid_m,
                    "organismo": mef.get("organismo"),
                    "resumen": mef.get("resumen"),
                    "informes": mef.get("informes"),
                    "url_fuente": mef.get("url_fuente"),
                }
            bcu = snap.get("bcu") or {}
            if not bcu.get("error") and bcu.get("cotizaciones"):
                cid_b = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"bcu:{bcu.get('fecha_cierre')}",
                        "tipo": "bcu",
                        "titulo": f"Cotizaciones oficiales del BCU (cierre {bcu.get('fecha_cierre')})",
                        "subtitulo": "Banco Central del Uruguay",
                        "extracto": " · ".join(f"{c['iso']}: $U {c['valor_uyu']}" for c in (bcu.get("cotizaciones") or [])[:6]),
                        "url": bcu.get("url_fuente") or "https://www.bcu.gub.uy/Estadisticas-e-Indicadores/Paginas/Cotizaciones.aspx",
                        "meta": {"source": "bcu"},
                    },
                    lock=cit_lock,
                )
                out_m["bcu"] = {
                    "cita_id": cid_b,
                    "fecha_cierre": bcu.get("fecha_cierre"),
                    "cotizaciones": bcu.get("cotizaciones"),
                    "url_fuente": bcu.get("url_fuente"),
                }
            return out_m

        if name == "consultar_compras_estatales":
            estado_arg = (args.get("estado") or "").strip().lower() or None
            incluir_hoy = bool(args.get("incluir_hoy")) or estado_arg == "vigente"
            res = query_compras_estatales(
                conn,
                query=args.get("query"),
                organismo=args.get("organismo"),
                proveedor=args.get("proveedor"),
                tipo_compra=args.get("tipo_compra"),
                agrupar_por=args.get("agrupar_por"),
                ordenar_por=args.get("ordenar_por") or "monto",
                estado=estado_arg,
                limit=int(args.get("limit") or 12),
            )
            anio_r = res.get("anio") or 2026
            f_max = res.get("fecha_mas_reciente") or "diciembre 2026"
            tag_parts = [p for p in (args.get("organismo"), args.get("proveedor"), args.get("query"), args.get("agrupar_por"), estado_arg) if p]
            tag = f" — {' · '.join(str(p) for p in tag_parts[:2])}" if tag_parts else ""
            tot_m = res.get("totales_por_moneda") or {}
            curr_summary = " · ".join(f"{m}: {v['total']:,.0f} ({v['cantidad']} reg.)" for m, v in list(tot_m.items())[:3])
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"arce:{anio_r}:{estado_arg or 'all'}:{args.get('agrupar_por','')}:{args.get('organismo','')}:{args.get('proveedor','')}:{args.get('query','')}",
                    "tipo": "arce",
                    "titulo": f"Compras Estatales {anio_r} (ARCE){tag}",
                    "subtitulo": f"Actualizado hasta {f_max} · {res['total_coincidentes']:,} registros".replace(",", "."),
                    "extracto": curr_summary or f"Datos oficiales de compras públicas (ARCE {anio_r}, hasta {f_max}).",
                    "url": res["url_fuente"],
                    "meta": {"source": "arce_ocds", "anio": anio_r, "fecha_mas_reciente": f_max},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid

            if incluir_hoy:
                q_hoy = " ".join(
                    str(x).strip() for x in (args.get("organismo"), args.get("query"), args.get("tipo_compra")) if x
                ).strip()
                rss = fetch_arce_rss_live(query=q_hoy, limit=8)
                llamados_hoy: list[dict[str, Any]] = []
                if not rss.get("geo_blocked") and rss.get("llamados"):
                    for it in rss["llamados"][:6]:
                        cid_r = _add_citation(
                            citations,
                            seen_citations,
                            {
                                "id": f"arce_rss:{it['url']}",
                                "tipo": "arce",
                                "titulo": it["titulo"],
                                "subtitulo": f"ARCE · Llamado en vivo ({it.get('fecha_publicacion') or 'vigente'})",
                                "extracto": (it.get("descripcion") or it["titulo"])[:340],
                                "url": it["url"],
                                "meta": {"source": "arce_rss_live"},
                            },
                            lock=cit_lock,
                        )
                        item_copy = dict(it)
                        item_copy["cita_id"] = cid_r
                        llamados_hoy.append(item_copy)
                    res["llamados_hoy"] = llamados_hoy
                    res["fuente_llamados_hoy"] = "rss_oficial_en_vivo"
                else:
                    can_web = True
                    if web_budget is not None:
                        if cit_lock is not None:
                            with cit_lock:
                                can_web = web_budget["used"] < web_budget["max"]
                                if can_web:
                                    web_budget["used"] += 1
                        else:
                            can_web = web_budget["used"] < web_budget["max"]
                            if can_web:
                                web_budget["used"] += 1
                    if can_web:
                        web_q = f"{q_hoy or 'llamados vigentes'} site:comprasestatales.gub.uy 2026"
                        w_res = search_web_perplexity(web_q, enfoque="oficial", max_results=4)
                        for item in (w_res.get("resultados") or []):
                            cid_w = _add_citation(
                                citations,
                                seen_citations,
                                {
                                    "id": f"web:{item['url']}",
                                    "tipo": "arce",
                                    "titulo": item["titulo"],
                                    "subtitulo": f"{item['dominio']} · Llamado / consulta oficial 2026",
                                    "extracto": item["extracto"][:360],
                                    "url": item["url"],
                                    "meta": {"source": "arce_web_live", "dominio": item["dominio"]},
                                },
                                lock=cit_lock,
                            )
                            item["cita_id"] = cid_w
                            llamados_hoy.append(item)
                        res["llamados_hoy"] = llamados_hoy
                        res["fuente_llamados_hoy"] = "busqueda_oficial_web"
            return res

        if name == "comparar_salud_msp":
            res = query_salud_prestadores(
                conn,
                prestadores=args.get("prestadores") if isinstance(args.get("prestadores"), list) else None,
                categoria=args.get("categoria") or "all",
                indicador=args.get("indicador"),
                ordenar_por=args.get("ordenar_por"),
                limit=int(args.get("limit") or 12),
            )
            if res.get("modo") == "ranking_indicador":
                top_txt = ", ".join(f"{it['prestador']}: {it['valor']} {it['unidad']}" for it in (res.get("items") or [])[:5])
            else:
                top_txt = ", ".join(f"{p['nombre']} ({p['total_usuarios']:,} usuarios)".replace(",", ".") for p in (res.get("prestadores") or [])[:5])
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"salud:msp:{','.join(args.get('prestadores') or [])}:{args.get('categoria','all')}:{args.get('indicador','')}",
                    "tipo": "salud",
                    "titulo": "MSP — A tu Servicio (Comparativa de Prestadores)",
                    "subtitulo": "Ministerio de Salud Pública · Datos Abiertos",
                    "extracto": top_txt[:450] or "Indicadores oficiales de mutualistas y ASSE.",
                    "url": res["url_fuente"],
                    "meta": {"source": "salud_msp"},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "buscar_concursos_publicos":
            lid = str(args.get("llamado_id") or "").strip()
            if lid:
                res = get_uruguay_concursa_detail(lid)
                if res.get("error"):
                    return res
                ll = res["llamado"]
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"concursa:{ll['id']}",
                        "tipo": "concursa",
                        "titulo": f"Llamado {ll['numero']} — {ll['titulo']}",
                        "subtitulo": f"{ll['organismo']} · Cierre {ll['fecha_cierre']}",
                        "extracto": f"Salario: {ll['salario'] or 'ver bases'} · {ll['requisitos'][:240]}",
                        "url": ll["url"],
                        "meta": {"source": "concursa"},
                    },
                    lock=cit_lock,
                )
                ll["cita_id"] = cid
                return res

            res = search_uruguay_concursa_live(
                query=(args.get("query") or "").strip(),
                estado=(args.get("estado") or "Abierto").strip(),
                anio=args.get("anio"),
                categoria_especial=(args.get("categoria_especial") or "").strip(),
                limit=int(args.get("limit") or 10),
            )
            if res.get("error"):
                return res
            for ll in (res.get("llamados") or [])[:6]:
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"concursa:{ll['id']}",
                        "tipo": "concursa",
                        "titulo": f"Llamado {ll['numero']} — {ll['titulo']}",
                        "subtitulo": f"{ll['organismo']} · {ll['estado']} · Cierre {ll['fecha_cierre']}",
                        "extracto": f"Salario: {ll['salario'] or 'no informado'} · {ll['carga_horaria']}",
                        "url": ll["url"],
                        "meta": {"source": "concursa"},
                    },
                    lock=cit_lock,
                )
                ll["cita_id"] = cid
            return res

        if name == "buscar_jurisprudencia":
            res = search_bjn_live(
                query=(args.get("query") or "").strip(),
                sede=(args.get("sede") or "").strip(),
                limit=int(args.get("limit") or 6),
            )
            if res.get("error"):
                return res
            for s in (res.get("sentencias") or [])[:6]:
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"bjn:{s['sede']}:{s['numero']}:{s['fecha']}",
                        "tipo": "bjn",
                        "titulo": f"Sentencia N° {s['numero']} ({s['fecha']})",
                        "subtitulo": f"{s['sede']} · {s['tipo']}".strip(" ·"),
                        "extracto": (s.get("extracto") or "")[:450],
                        "url": s.get("url") or "https://bjn.poderjudicial.gub.uy/",
                        "meta": {"source": "bjn", "ficha": s.get("ficha", "")},
                    },
                    lock=cit_lock,
                )
                s["cita_id"] = cid
            return res

        if name == "consultar_diario_oficial_y_departamental":
            modo = (args.get("modo") or "diario_oficial").strip().lower()
            q = (args.get("query") or "").strip()
            if modo == "departamental":
                depto = (args.get("departamento") or "Montevideo").strip()
                tr_q = f"{q} {depto}".strip()
                tramites_hits = search_tramites_hybrid(conn, tr_q, limit=4)
                ds_hits = search_datasets_hybrid(conn, tr_q, limit=3)
                tr_out = []
                for tr in tramites_hits:
                    u_tr = tr.get("url_tramite") or tr.get("url_online") or "https://www.gub.uy/tramites/"
                    cid_t = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"tramite:{tr['id']}",
                            "tipo": "tramite",
                            "titulo": tr["nombre"],
                            "subtitulo": tr.get("institucion") or f"Trámite ({depto})",
                            "extracto": (tr.get("que_es") or "")[:400],
                            "url": u_tr,
                            "meta": {"source": "departamental_tramite"},
                        },
                        lock=cit_lock,
                    )
                    tr_out.append({"cita_id": cid_t, "nombre": tr["nombre"], "institucion": tr.get("institucion"), "que_es": (tr.get("que_es") or "")[:350], "url": u_tr})

                # Official departmental web search (respecting web_budget)
                web_out = []
                can_web = True
                if web_budget is not None:
                    if cit_lock is not None:
                        with cit_lock:
                            can_web = web_budget["used"] < web_budget["max"]
                            if can_web:
                                web_budget["used"] += 1
                    else:
                        can_web = web_budget["used"] < web_budget["max"]
                        if can_web:
                            web_budget["used"] += 1
                if can_web and q:
                    web_q = f"{q} normativa departamental {depto} Uruguay digesto intendencia"
                    w_res = search_web_perplexity(web_q, enfoque="oficial", max_results=4)
                    for item in (w_res.get("resultados") or []):
                        cid_w = _add_citation(
                            citations,
                            seen_citations,
                            {
                                "id": f"web:{item['url']}",
                                "tipo": "departamental",
                                "titulo": item["titulo"],
                                "subtitulo": f"{item['dominio']} · Normativa / sitio departamental",
                                "extracto": item["extracto"][:360],
                                "url": item["url"],
                                "meta": {"source": "departamental_web", "dominio": item["dominio"]},
                            },
                            lock=cit_lock,
                        )
                        item["cita_id"] = cid_w
                        web_out.append(item)
                return {
                    "modo": "departamental",
                    "departamento": depto,
                    "query": q,
                    "tramites": tr_out,
                    "datasets": [{"title": d["title"], "organization": d["organization"], "url": d["url"]} for d in ds_hits[:3]],
                    "normativa_web": web_out,
                }

            res = fetch_diario_oficial_live(
                fecha=(args.get("fecha") or "").strip(),
                seccion=(args.get("seccion") or "indice").strip(),
                query=q,
            )
            if res.get("error"):
                return res
            top_items_txt = " | ".join(it.get("resumen", "")[:100] for it in (res.get("items") or [])[:4])
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"impo:do:{res['fecha_edicion']}:{res['seccion']}",
                    "tipo": "diario_oficial",
                    "titulo": f"Diario Oficial — Edición {res['fecha_edicion']}" + (f" (N° {res['numero_edicion']})" if res.get("numero_edicion") else ""),
                    "subtitulo": f"IMPO · Sección {res['seccion']} ({res['total_paginas']} págs.)",
                    "extracto": top_items_txt[:450] or (res.get("extracto") or "")[:450],
                    "url": res["url_pdf"],
                    "meta": {"source": "impo_diario_oficial", "fecha": res["fecha_edicion"]},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "consultar_jutep":
            def _read_jutep_with_budget(target_url: str) -> dict[str, Any]:
                if ocr_budget is not None:
                    if cit_lock is not None:
                        with cit_lock:
                            can_ocr = ocr_budget["used"] < ocr_budget["max"]
                    else:
                        can_ocr = ocr_budget["used"] < ocr_budget["max"]
                else:
                    can_ocr = True
                res_pdf = read_jutep_pdf_live(target_url, allow_ocr=can_ocr)
                if (
                    ocr_budget is not None
                    and res_pdf.get("metodo_lectura") == "ocr_visual"
                    and not res_pdf.get("desde_cache")
                ):
                    if cit_lock is not None:
                        with cit_lock:
                            ocr_budget["used"] += 1
                    else:
                        ocr_budget["used"] += 1
                return res_pdf

            url_pdf = (args.get("url_pdf") or "").strip()
            if url_pdf:
                pdf_res = _read_jutep_with_budget(url_pdf)
                if not pdf_res.get("error"):
                    cid_p = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"jutep:pdf:{url_pdf}",
                            "tipo": "jutep",
                            "titulo": "Declaración Jurada de Bienes e Ingresos (PDF oficial)",
                            "subtitulo": "JUTEP · Junta de Transparencia y Ética Pública",
                            "extracto": (pdf_res.get("texto") or pdf_res.get("nota") or "")[:450],
                            "url": url_pdf,
                            "meta": {"source": "jutep_pdf"},
                        },
                        lock=cit_lock,
                    )
                    pdf_res["cita_id"] = cid_p
                return {"pdf_leido": pdf_res}

            res = search_jutep(
                conn,
                query=(args.get("query") or "").strip(),
                organismo=(args.get("organismo") or "").strip(),
                anio=args.get("anio"),
                tipo=(args.get("tipo") or "todos").strip(),
                limit=int(args.get("limit") or 10),
            )
            decs = res.get("declaraciones") or []
            for d in decs[:5]:
                cid_d = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"jutep:pdf:{d['url_pdf']}",
                        "tipo": "jutep",
                        "titulo": f"DDJJ JUTEP — {d['nombre']} ({d.get('anio') or ''})".strip(),
                        "subtitulo": f"{d.get('cargo') or 'Obligado'} · {d.get('organismo') or ''}".strip(" ·"),
                        "extracto": d.get("titulo_pagina") or "",
                        "url": d["url_pdf"],
                        "meta": {"source": "jutep"},
                    },
                    lock=cit_lock,
                )
                d["cita_id"] = cid_d
            if res.get("omisos"):
                om0 = res["omisos"][0]
                cid_o = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"jutep:omisos:{args.get('tipo','todos')}:{args.get('query','')}",
                        "tipo": "jutep",
                        "titulo": "JUTEP — Nómina de omisos / incumplimiento",
                        "subtitulo": f"{len(res['omisos'])} coincidencias mostradas",
                        "extracto": "; ".join(f"{o['nombre']} ({o['organismo_o_partido']})" for o in res["omisos"][:4]),
                        "url": om0.get("url_fuente") or res["url_fuente"],
                        "meta": {"source": "jutep_omisos"},
                    },
                    lock=cit_lock,
                )
                for o in res["omisos"]:
                    o["cita_id"] = cid_o

            leer_pdf_flag = args.get("leer_pdf")
            should_read = bool(leer_pdf_flag) or (leer_pdf_flag is None and bool(args.get("query")) and 1 <= len(decs) <= 4)
            if should_read and decs:
                for cand in decs[:2]:
                    pdf_data = _read_jutep_with_budget(cand["url_pdf"])
                    res["pdf_leido"] = {
                        "nombre": cand["nombre"],
                        "cargo": cand.get("cargo"),
                        "organismo": cand.get("organismo"),
                        "anio": cand.get("anio"),
                        "cita_id": cand.get("cita_id"),
                        **pdf_data,
                    }
                    if not pdf_data.get("error") and not pdf_data.get("sin_texto_extraible"):
                        break
            return res

        if name == "consultar_presupuesto":
            res = query_budget(
                conn,
                filtro=args.get("filtro"),
                agrupar_por=args.get("agrupar_por") or ("clase" if args.get("tabla") == "recursos" else "area"),
                anio=int(args.get("anio") or 2026),
                tabla=args.get("tabla") or "gastos",
                limit=int(args.get("limit") or 12),
                area=args.get("area"),
            )
            top_lines = [
                f"- {it['grupo']}: {_fmt_uyu(it['monto_uyu'])} ({it['porcentaje_total']}% del total)"
                for it in res["items"][:6]
            ]
            label_tabla = "Recursos proyectados" if res["tabla"] == "recursos" else "Gastos presupuestales"
            filtro_tag = f" (filtro: {res['filtro']})" if res["filtro"] else ""
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"presupuesto:{res['tabla']}:{res['anio']}:{res['agrupar_por']}:{res['filtro']}",
                    "tipo": "presupuesto",
                    "titulo": f"Presupuesto Nacional {res['anio']} — {label_tabla}{filtro_tag}",
                    "subtitulo": "MEF / Contaduría General de la Nación · Ley N° 20.446",
                    "extracto": (
                        f"Total filtrado {res['anio']}: {_fmt_uyu(res['total_filtrado_uyu'])} "
                        f"sobre un total general de {_fmt_uyu(res['total_general_uyu'])}.\n"
                        + "\n".join(top_lines)
                    ),
                    "url": PRESUPUESTO_GASTOS_SOURCE_URL,
                    "meta": {"anio": res["anio"], "tabla": res["tabla"]},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "consultar_puestos_publicos":
            esc_arg = args.get("escalafon")
            res = query_headcount(
                conn,
                filtro=args.get("filtro"),
                agrupar_por=args.get("agrupar_por") or "institucion",
                limit=int(args.get("limit") or 15),
                escalafon=esc_arg,
            )
            rsum = res["resumen"]
            esc_tag = f"Escalafón {res['escalafon']}" if res.get("escalafon") else ""
            title_parts = [p for p in (esc_tag, res["filtro"]) if p]
            title_suffix = f" — {' · '.join(title_parts)}" if title_parts else ""
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"puestos:2025:{res['agrupar_por']}:{res.get('escalafon','')}:{res['filtro']}",
                    "tipo": "presupuesto",
                    "titulo": f"Puestos de Trabajo Públicos 2025{title_suffix}",
                    "subtitulo": "CGN · Presupuesto Nacional 2025–2029",
                    "extracto": (
                        f"Ocupados: {rsum['ocupados']:,} | Vacantes: {rsum['vacantes']:,} | "
                        f"Remuneración mensual bruta total: {_fmt_uyu(rsum['importe_mensual_total_uyu'])}."
                    ).replace(",", "."),
                    "url": PRESUPUESTO_GASTOS_SOURCE_URL,
                    "meta": {"anio": 2025, "tabla": "puestos", "escalafon": res.get("escalafon", "")},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "buscar_catalogo_datos":
            q = args.get("query") or ""
            solo_t = bool(args.get("solo_transparencia", False))
            lim = int(args.get("limit") or 6)
            items, total, src = search_ckan_live(conn, query=q, solo_transparencia=solo_t, limit=lim)
            enriched = []
            for ds in items:
                ds_copy = dict(ds)
                if len(enriched) < 5:
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"ckan:{ds['name']}",
                            "tipo": "dataset",
                            "titulo": ds["title"],
                            "subtitulo": f"{ds['organization'] or 'Organismo público'} · Actualizado {ds['metadata_modified']}",
                            "extracto": ds["notes"] or f"Formatos disponibles: {', '.join(ds['formats']) or 'Varios'}.",
                            "url": ds["url"],
                            "meta": {"formats": ds["formats"], "source": src},
                        },
                        lock=cit_lock,
                    )
                    ds_copy["cita_id"] = cid
                enriched.append(ds_copy)
            return {"fuente": src, "total_encontrados": total, "datasets": enriched}

        if name == "consultar_parlamento":
            tipo = (args.get("tipo") or "").strip().lower()
            q = (args.get("query") or "").strip()
            lim = max(1, min(int(args.get("limit") or 10), 30))

            if tipo == "proyectos":
                items = search_parlamento_proyectos_live(
                    query=q,
                    asunto=(args.get("asunto") or "").strip(),
                    camara=(args.get("camara") or "All").strip(),
                    limit=lim,
                )
                for it in items[:5]:
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"parl:proyecto:{it.get('asunto_nro') or it.get('url')}",
                            "tipo": "parlamento",
                            "titulo": f"{it.get('tipo_proyecto') or 'Proyecto'} · Asunto N° {it.get('asunto_nro') or 'S/N'}",
                            "subtitulo": f"{it.get('cuerpo') or 'Parlamento'} · Ingreso {it.get('fecha_ingreso') or ''}".strip(),
                            "extracto": f"{it.get('titulo') or ''}\n{it.get('ultima_actuacion') or ''}".strip(),
                            "url": it.get("url") or "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/proyectos-ingresados",
                            "meta": {"subtipo": "proyecto", "asunto_nro": it.get("asunto_nro", "")},
                        },
                        lock=cit_lock,
                    )
                    it["cita_id"] = cid
                return {
                    "tipo": "proyectos",
                    "fuente": "parlamento.gub.uy (en vivo)",
                    "items": items,
                }

            if tipo == "pedidos_informes":
                res = search_parlamento_pedidos(
                    conn,
                    query=q,
                    organismo=args.get("organismo"),
                    autor=args.get("autor"),
                    limit=lim,
                )
                for it in res["items"][:5]:
                    url_link = it.get("url_contestacion") or it.get("url_oficio") or it.get("url_fuente") or "https://catalogodatos.gub.uy/organization/parlamento-uruguayo"
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"parl:pedido:{it.get('id')}",
                            "tipo": "parlamento",
                            "titulo": f"Pedido de Informes — {it.get('organismo') or 'Organismo'} ({it.get('fecha') or ''})",
                            "subtitulo": f"Autor: {it.get('autores') or 'Diputado/a'} · {it.get('estado') or ''}",
                            "extracto": (it.get("tema") or "")[:600],
                            "url": url_link,
                            "meta": {"subtipo": "pedido_informe", "estado": it.get("estado", "")},
                        },
                        lock=cit_lock,
                    )
                    it["cita_id"] = cid
                res["tipo"] = "pedidos_informes"
                return res

            if tipo == "remuneraciones":
                res = query_parlamento_remuneraciones(
                    conn,
                    filtro=q or None,
                    camara=args.get("camara"),
                    limit=max(lim, 12),
                )
                top_lines = [
                    f"- {it['camara']} · {it['cargo']}: básico {_fmt_uyu(it['sueldo_basico'])} + gastos rep. {_fmt_uyu(it['gastos_representacion'])} = {_fmt_uyu(it['total_nominal'])} nominal"
                    for it in res["items"][:8]
                ]
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"parl:remuneraciones:{args.get('camara') or 'todas'}:{q}",
                        "tipo": "parlamento",
                        "titulo": f"Remuneraciones del Poder Legislativo{(' — ' + (args.get('camara') or q)) if (args.get('camara') or q) else ''}",
                        "subtitulo": "Parlamento del Uruguay · Senado y Diputados (Datos Abiertos)",
                        "extracto": "\n".join(top_lines) or "Escalas salariales nominales mensuales en $U.",
                        "url": "https://catalogodatos.gub.uy/organization/parlamento-uruguayo",
                        "meta": {"subtipo": "remuneraciones"},
                    },
                    lock=cit_lock,
                )
                res["cita_id"] = cid
                res["tipo"] = "remuneraciones"
                return res

            if tipo == "diputados":
                res = query_parlamento_diputados(
                    conn,
                    filtro=q or None,
                    partido=args.get("partido"),
                    departamento=args.get("departamento"),
                    limit=max(lim, 15),
                )
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"parl:diputados:{args.get('partido') or ''}:{args.get('departamento') or ''}:{q}",
                        "tipo": "parlamento",
                        "titulo": "Nómina de Representantes Nacionales (Legislatura 50)",
                        "subtitulo": f"Cámara de Representantes · {res['total']} coincidencias",
                        "extracto": ", ".join(
                            f"{p['partido']}: {p['cantidad']}" for p in res["por_partido"][:6]
                        ),
                        "url": "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-nomina-de-representantes-nacionales",
                        "meta": {"subtipo": "diputados"},
                    },
                    lock=cit_lock,
                )
                res["cita_id"] = cid
                res["tipo"] = "diputados"
                return res

            if tipo == "diarios_sesiones":
                res = search_parlamento_diarios(conn, query=q, limit=lim)
                for it in res["items"][:3]:
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"parl:diario:{it.get('diario') or it.get('sesion_fecha')}",
                            "tipo": "parlamento",
                            "titulo": f"Diario de Sesiones N° {it.get('diario') or ''} ({it.get('sesion_fecha') or ''})",
                            "subtitulo": f"Cámara de Representantes · Sesión {it.get('sesion') or ''} ({it.get('sesion_tipo') or ''})",
                            "extracto": f"Diario oficial de sesión plenaria del {it.get('sesion_fecha') or ''}.",
                            "url": it.get("url_pdf") or "https://catalogodatos.gub.uy/dataset/parlamento-del-uruguay-diario-de-sesiones-del-plenario-de-la-camara-de-representantes",
                            "meta": {"subtipo": "diario"},
                        },
                        lock=cit_lock,
                    )
                    it["cita_id"] = cid
                res["tipo"] = "diarios_sesiones"
                return res

            if tipo == "comisiones":
                res = query_parlamento_comisiones(
                    conn,
                    filtro=q or None,
                    camara=args.get("camara"),
                    limit=max(lim, 20),
                )
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"parl:comisiones:{args.get('camara') or 'todas'}:{q}",
                        "tipo": "parlamento",
                        "titulo": "Comisiones Parlamentarias Vigentes",
                        "subtitulo": f"Senado y Diputados · {res['total']} comisiones",
                        "extracto": ", ".join(it["comision"] for it in res["items"][:10]),
                        "url": "https://catalogodatos.gub.uy/organization/parlamento-uruguayo",
                        "meta": {"subtipo": "comisiones"},
                    },
                    lock=cit_lock,
                )
                res["cita_id"] = cid
                res["tipo"] = "comisiones"
                return res

            if tipo == "leyes_promulgadas":
                items = search_parlamento_leyes_promulgadas_live(
                    query=q,
                    asunto=(args.get("asunto") or "").strip(),
                    limit=lim,
                )
                for it in items[:6]:
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"parl:ley:{it.get('nro_ley')}",
                            "tipo": "parlamento",
                            "titulo": f"Ley N° {it.get('nro_ley')} ({it.get('fecha')})",
                            "subtitulo": f"Promulgada · Asunto N° {it.get('asunto_nro') or 'S/N'}",
                            "extracto": (it.get("titulo") or "")[:450],
                            "url": it.get("url_impo") or it.get("url") or "https://parlamento.gub.uy/actividad-parlamentaria/documentos/leyes-promulgadas",
                            "meta": {"subtipo": "ley_promulgada", "nro_ley": it.get("nro_ley")},
                        },
                        lock=cit_lock,
                    )
                    it["cita_id"] = cid
                return {
                    "tipo": "leyes_promulgadas",
                    "fuente": "parlamento.gub.uy",
                    "total": len(items),
                    "leyes": items,
                }

            if tipo == "pedidos_en_vivo":
                items = search_parlamento_pedidos_live(
                    query=q or (args.get("organismo") or "").strip(),
                    camara=(args.get("camara") or "All").strip(),
                    limit=lim,
                )
                for it in items[:6]:
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"parl:ped_live:{it.get('asunto_nro') or it.get('titulo','')[:24]}",
                            "tipo": "parlamento",
                            "titulo": f"Pedido de Informes — Asunto N° {it.get('asunto_nro') or 'S/N'} ({it.get('fecha') or ''})",
                            "subtitulo": f"{it.get('organismo') or 'Parlamento'} · {it.get('iniciante') or ''}",
                            "extracto": (it.get("titulo") or "")[:450],
                            "url": it.get("url") or "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/pedidos-de-informe",
                            "meta": {"subtipo": "pedido_en_vivo"},
                        },
                        lock=cit_lock,
                    )
                    it["cita_id"] = cid
                return {
                    "tipo": "pedidos_en_vivo",
                    "fuente": "parlamento.gub.uy",
                    "total": len(items),
                    "items": items,
                }

            if tipo == "llamados_a_sala":
                items = search_parlamento_llamados_live(
                    query=q,
                    camara=(args.get("camara") or "All").strip(),
                    limit=lim,
                )
                for it in items[:6]:
                    cid = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"parl:llamado:{it.get('asunto_nro') or it.get('titulo','')[:24]}",
                            "tipo": "parlamento",
                            "titulo": f"Llamado a Sala — Asunto N° {it.get('asunto_nro') or 'S/N'} ({it.get('fecha') or ''})",
                            "subtitulo": f"{it.get('cuerpo') or 'Parlamento del Uruguay'}",
                            "extracto": (it.get("titulo") or "")[:450],
                            "url": it.get("url") or "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/llamados-a-sala",
                            "meta": {"subtipo": "llamado_a_sala"},
                        },
                        lock=cit_lock,
                    )
                    it["cita_id"] = cid
                return {
                    "tipo": "llamados_a_sala",
                    "fuente": "parlamento.gub.uy",
                    "total": len(items),
                    "items": items,
                }

            return {"error": f"Tipo parlamentario no válido: {tipo}"}

        if name == "consultar_norma_impo":
            def _impo_web_search(q_web: str) -> list[dict[str, Any]]:
                can_web = True
                if web_budget is not None:
                    if cit_lock is not None:
                        with cit_lock:
                            can_web = web_budget["used"] < web_budget["max"]
                            if can_web:
                                web_budget["used"] += 1
                    else:
                        can_web = web_budget["used"] < web_budget["max"]
                        if can_web:
                            web_budget["used"] += 1
                if not can_web:
                    return []
                wr = search_web_perplexity(q_web, enfoque="oficial", max_results=4)
                return wr.get("resultados") or []

            res = find_and_read_impo_norm_live(
                query=(args.get("query") or "").strip(),
                tipo=(args.get("tipo") or "").strip(),
                nro=str(args.get("nro") or "").strip(),
                anio=str(args.get("anio") or "").strip(),
                articulo=str(args.get("articulo") or "").strip(),
                web_search_fn=_impo_web_search,
            )
            if res.get("error"):
                return res
            norm_label = f"{res['tipo_norma']} N° {res['nro_norma']}/{res['anio_norma']}"
            for art in res.get("articulos") or []:
                ext = (art.get("texto") or "")[:800]
                if art.get("notas_vigencia"):
                    ext += f"\n[Vigencia: {art['notas_vigencia'][:220]}]"
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"impo_live:{res.get('tipo') or res.get('tipo_norma') or 'norma'}:{res.get('nro_norma', '')}-{res.get('anio_norma', '')}:{art.get('nro_articulo', '')}",
                        "tipo": "ley",
                        "titulo": f"{norm_label} — {art['titulo_articulo']}",
                        "subtitulo": res.get("nombre_norma") or "",
                        "extracto": ext,
                        "url": art.get("url_oficial") or res.get("url_oficial"),
                        "meta": {
                            "nro_norma": res["nro_norma"],
                            "nro_articulo": art["nro_articulo"],
                            "source": "impo_live",
                        },
                    },
                    lock=cit_lock,
                )
                art["cita_id"] = cid
            return res

        if name == "calcular_uruguay":
            calc_tipo = (args.get("tipo") or "").strip()
            calc_kwargs = {k: v for k, v in args.items() if k != "tipo" and v is not None}
            res = ejecutar_calculo_uruguay(calc_tipo, **calc_kwargs)
            if res.get("error"):
                return res
            src_url = res.get("url_fuente") or "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478"
            tit_map = {
                "sueldo_liquido": "Cálculo salarial (BPS / FONASA / IRPF)",
                "iass": "Cálculo IASS (Ley 20.124)",
                "liquidacion_laboral": "Liquidación laboral y despido (MTSS)",
                "plazo_habil": "Cómputo de días hábiles en Uruguay",
                "conversion_actualizacion": "Conversión y actualización oficial (BCU / INE)",
                "tarifa_ute": "Comparativa de tarifas UTE 2026",
                "reajuste_alquiler": "Cálculo de reajuste de alquiler (Ley 14.219 / LUC)",
                "edad_jubilatoria": "Edad jubilatoria (Ley 20.130)",
                "regimen_independiente": "Comparativa de regímenes independientes (BPS / DGI)",
                "multa_sucive": "Multas en UR y Patente SUCIVE 2026",
            }
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"calc:{calc_tipo}:{src_url}",
                    "tipo": "bcu" if "bcu" in src_url else "tramite",
                    "titulo": tit_map.get(calc_tipo, "Cálculo oficial Uruguay Claro"),
                    "subtitulo": f"Valores oficiales · {res.get('fecha_valores_bps') or res.get('fecha_cierre') or res.get('tipo_plazo') or 'vigentes'}",
                    "extracto": str(res.get("nota") or ("; ".join(res.get("notas") or []) if isinstance(res.get("notas"), list) else ""))[:360],
                    "url": src_url,
                    "meta": {"source": "calculos_uy", "tipo": calc_tipo},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "consultar_parametros_oficiales":
            cat = (args.get("categoria") or "todos").strip()
            res = fetch_parametros_oficiales_live(categoria=cat)
            cits_map: dict[str, int] = {}
            if res.get("bps"):
                bps_u = res["bps"].get("url_fuente") or "https://www.bps.gub.uy/bps/valores.jsp?contentid=5478"
                vals = res["bps"].get("valores") or {}
                cits_map["bps"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"bps_valores:{bps_u}",
                        "tipo": "bcu",
                        "titulo": "Valores oficiales del BPS",
                        "subtitulo": res["bps"].get("fecha_actualizacion") or "Valores vigentes",
                        "extracto": f"BPC: $U {vals.get('bpc', '')} · Salario Mínimo Nacional: $U {vals.get('smn', '')} · Cuota Mutual: $U {vals.get('cuota_mutual', '')} · CPE: $U {vals.get('cpe', '')}",
                        "url": bps_u,
                        "meta": {"source": "bps_live"},
                    },
                    lock=cit_lock,
                )
            if res.get("combustibles"):
                comb_u = (res.get("urls_fuente") or {}).get("ursea_ppi") or "https://catalogodatos.gub.uy/dataset/ursea-ppi_vs_pe_v2"
                cits_map["combustibles"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"ursea_ppi:{comb_u}",
                        "tipo": "dataset",
                        "titulo": "Precios de combustibles (URSEA / ANCAP)",
                        "subtitulo": "Precios de paridad de importación y referencia oficial",
                        "extracto": "Valores publicados por URSEA y ANCAP en el Catálogo Nacional de Datos Abiertos.",
                        "url": comb_u,
                        "meta": {"source": "ursea_ancap_live"},
                    },
                    lock=cit_lock,
                )
            if res.get("cotizaciones"):
                bcu_u = (res.get("cotizaciones") or {}).get("url_fuente") or "https://www.bcu.gub.uy/"
                cits_map["cotizaciones"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"bcu_params:{(res.get('cotizaciones') or {}).get('fecha_cierre', '')}",
                        "tipo": "bcu",
                        "titulo": "Cotizaciones oficiales del BCU",
                        "subtitulo": f"Cierre {(res.get('cotizaciones') or {}).get('fecha_cierre', '')}",
                        "extracto": "Dólar, Euro, UI, UR, Real y Peso Argentino oficiales.",
                        "url": bcu_u,
                        "meta": {"source": "bcu_live"},
                    },
                    lock=cit_lock,
                )
            res["citas_por_categoria"] = cits_map
            if cits_map:
                res["cita_id"] = next(iter(cits_map.values()))
            return res

        if name == "consultar_mapa_estado":
            q_map = (args.get("query") or "").strip()
            res = lookup_mapa_estado(q_map, limit=int(args.get("limit") or 3))
            for comp in res.get("competencias") or []:
                urls = comp.get("urls_oficiales") or []
                u0 = urls[0] if urls else "https://www.gub.uy/"
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"mapa:{comp['id']}",
                        "tipo": "tramite",
                        "titulo": f"{comp['tema']} — {comp['organismo_primario']}",
                        "subtitulo": "Competencia y vías de reclamo oficiales",
                        "extracto": f"{comp.get('que_hace', '')} Plazos: {comp.get('plazos_clave', '')}"[:360],
                        "url": u0,
                        "meta": {"source": "mapa_estado"},
                    },
                    lock=cit_lock,
                )
                comp["cita_id"] = cid
            for mec in res.get("mecanismos_politicos") or []:
                urls = mec.get("urls_oficiales") or []
                u0 = urls[0] if urls else "https://www.impo.com.uy/bases/constitucion/1967-1967"
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"mecanismo:{mec['id']}",
                        "tipo": "ley",
                        "titulo": mec["tema"],
                        "subtitulo": "Mecanismo institucional e incentivos (Uruguay)",
                        "extracto": f"{mec.get('regla_oficial', '')} Límite del control: {mec.get('control_y_limite_real', '')}"[:360],
                        "url": u0,
                        "meta": {"source": "mapa_estado_mecanismos"},
                    },
                    lock=cit_lock,
                )
                mec["cita_id"] = cid
            return res

        if name == "consultar_consejos_salarios":
            res = search_consejos_salarios_live(
                query=(args.get("query") or "").strip(),
                grupo=int(args["grupo"]) if args.get("grupo") is not None else None,
                limit=int(args.get("limit") or 8),
            )
            for g in (res.get("detalle_grupos") or res.get("grupos_encontrados") or [])[:4]:
                gu = g.get("url") or res.get("url_indice") or "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/consejos-salarios"
                sub_names = ", ".join(s.get("titulo", "") for s in (g.get("subgrupos") or [])[:4])
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"mtss_cs:{g.get('grupo') or gu}",
                        "tipo": "tramite",
                        "titulo": f"Consejo de Salarios — {g.get('titulo', 'Grupo MTSS')}",
                        "subtitulo": "MTSS · Negociación colectiva en vivo",
                        "extracto": sub_names[:340] or "Grupo oficial de Consejos de Salarios del MTSS.",
                        "url": gu,
                        "meta": {"source": "mtss_consejos_live"},
                    },
                    lock=cit_lock,
                )
                g["cita_id"] = cid
            if not res.get("detalle_grupos") and not res.get("grupos_encontrados"):
                res["cita_id"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": "mtss_cs:index",
                        "tipo": "tramite",
                        "titulo": "Consejos de Salarios y Negociación Colectiva (MTSS)",
                        "subtitulo": "Índice oficial",
                        "extracto": "Listado oficial de grupos de actividad salarial en Uruguay.",
                        "url": res.get("url_indice") or "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/consejos-salarios",
                        "meta": {"source": "mtss_consejos_live"},
                    },
                    lock=cit_lock,
                )
            return res

        if name == "consultar_control_publico":
            fuente_cp = (args.get("fuente") or "todos").strip().lower()
            q_cp = (args.get("query") or "").strip()
            org_cp = (args.get("organismo") or "").strip()
            lim_cp = int(args.get("limit") or 8)
            out_cp: dict[str, Any] = {"fuente": fuente_cp}
            if fuente_cp in ("todos", "tcr"):
                tcr_res = search_tcr_live(
                    query=q_cp,
                    organismo=org_cp,
                    solo_urgente=bool(args.get("solo_urgente")),
                    limit=lim_cp,
                )
                for it in (tcr_res.get("items") or [])[:5]:
                    it["cita_id"] = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"tcr:{it.get('url') or it.get('titulo','')[:50]}",
                            "tipo": "web",
                            "titulo": it.get("titulo") or "Resolución del Tribunal de Cuentas",
                            "subtitulo": f"TCR · {it.get('fecha') or 'Resoluciones oficiales'}",
                            "extracto": (it.get("resumen") or it.get("titulo") or "")[:340],
                            "url": it.get("url") or "https://www.tcr.gub.uy/resoluciones.php",
                            "meta": {"source": "tcr_live"},
                        },
                        lock=cit_lock,
                    )
                if tcr_res.get("necesita_complemento_web"):
                    can_web = True
                    if web_budget is not None:
                        if cit_lock is not None:
                            with cit_lock:
                                can_web = web_budget["used"] < web_budget["max"]
                                if can_web:
                                    web_budget["used"] += 1
                        else:
                            can_web = web_budget["used"] < web_budget["max"]
                            if can_web:
                                web_budget["used"] += 1
                    if can_web:
                        wq = f"{org_cp} {q_cp} site:tcr.gub.uy OR site:gub.uy/tribunal-cuentas".strip()
                        wr = search_web_perplexity(wq, enfoque="oficial", max_results=4)
                        w_items = []
                        for wi in (wr.get("resultados") or []):
                            wi["cita_id"] = _add_citation(
                                citations,
                                seen_citations,
                                {
                                    "id": f"web:{wi['url']}",
                                    "tipo": "web",
                                    "titulo": wi["titulo"],
                                    "subtitulo": f"{wi['dominio']} · Tribunal de Cuentas",
                                    "extracto": wi["extracto"][:340],
                                    "url": wi["url"],
                                    "meta": {"source": "tcr_web"},
                                },
                                lock=cit_lock,
                            )
                            w_items.append(wi)
                        tcr_res["web_oficial"] = w_items
                out_cp["tcr"] = tcr_res

            if fuente_cp in ("todos", "uaip"):
                uaip_res = search_uaip_live(
                    query=q_cp,
                    incluir_reservada=bool(args.get("incluir_reservada")),
                    limit=lim_cp,
                )
                for it in (uaip_res.get("items") or [])[:5]:
                    it["cita_id"] = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": f"uaip:{it.get('url') or it.get('titulo','')[:50]}",
                            "tipo": "ley",
                            "titulo": it.get("titulo") or "Resolución UAIP",
                            "subtitulo": f"UAIP · {it.get('tipo') or 'Normativa'}",
                            "extracto": (it.get("extracto") or it.get("titulo") or "")[:340],
                            "url": it.get("url") or "https://www.gub.uy/unidad-acceso-informacion-publica/institucional/normativa",
                            "meta": {"source": "uaip_live"},
                        },
                        lock=cit_lock,
                    )
                if uaip_res.get("informacion_reservada"):
                    uaip_res["cita_id_reservada"] = _add_citation(
                        citations,
                        seen_citations,
                        {
                            "id": "uaip:informacion_reservada",
                            "tipo": "dataset",
                            "titulo": "Información reservada por organismos públicos (UAIP)",
                            "subtitulo": f"Registro oficial · {uaip_res.get('total_reservada', '')} entradas",
                            "extracto": "Listado de clasificaciones de información reservada reportadas ante la UAIP.",
                            "url": "https://catalogodatos.gub.uy/dataset/uaip-informacion-reservada",
                            "meta": {"source": "uaip_ckan"},
                        },
                        lock=cit_lock,
                    )
                out_cp["uaip"] = uaip_res
            return out_cp

        if name == "consultar_defensa_consumidor":
            q_dc = (args.get("query") or "").strip()
            modo_dc = (args.get("modo") or "todos").strip().lower()
            res = search_defensa_consumidor_live(
                query=q_dc,
                modo=modo_dc,
                limit=int(args.get("limit") or 8),
            )
            if modo_dc in ("todos", "derechos"):
                tr_hits = search_tramites_hybrid(conn, f"defensa del consumidor reclamo {q_dc}".strip(), limit=3)
                res["tramites_reclamo"] = [
                    {
                        "nombre": t["nombre"],
                        "institucion": t.get("institucion"),
                        "que_es": (t.get("que_es") or "")[:280],
                        "url": t.get("url_tramite") or t.get("url_online"),
                    }
                    for t in tr_hits
                ]
            sipc_obj = res.get("sipc") or {}
            res["cita_id"] = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"def_cons:{modo_dc}:{q_dc[:30]}",
                    "tipo": "tramite",
                    "titulo": "Defensa del Consumidor y Precios (MEF / SIPC 2026)",
                    "subtitulo": "Portal oficial · Línea 0800 7005 · Ley 17.250",
                    "extracto": f"Establecimientos SIPC: {sipc_obj.get('total_establecimientos', '—')}. Productos encontrados: {len(sipc_obj.get('productos') or [])}.",
                    "url": "https://www.precios.uy/",
                    "meta": {"source": "defensa_consumidor_live"},
                },
                lock=cit_lock,
            )
            for nw in (res.get("noticias_mef") or [])[:3]:
                nw["cita_id"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"mef_nw:{nw.get('url','')}",
                        "tipo": "web",
                        "titulo": nw.get("titulo") or "Aviso Defensa del Consumidor",
                        "subtitulo": "MEF · Defensa del Consumidor",
                        "extracto": (nw.get("resumen") or nw.get("titulo") or "")[:300],
                        "url": nw.get("url") or "https://www.gub.uy/ministerio-economia-finanzas/",
                        "meta": {"source": "mef_noticias_live"},
                    },
                    lock=cit_lock,
                )
            return res

        if name == "leer_documento_oficial":
            doc_url = (args.get("url") or "").strip()
            doc_q = (args.get("query") or "").strip()
            allow_ocr = True if args.get("allow_ocr") is None else bool(args.get("allow_ocr"))
            res = read_official_document_live(url=doc_url, query=doc_q, allow_ocr=allow_ocr, max_chars=7000)
            if res.get("error"):
                return res
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"doc_ofi:{res.get('url') or doc_url}",
                    "tipo": "tramite",
                    "titulo": res.get("titulo") or "Documento oficial",
                    "subtitulo": (f"Documento oficial · {res.get('paginas')} pág." if res.get("paginas") else "Página oficial"),
                    "extracto": (res.get("texto") or "")[:360],
                    "url": res.get("url") or doc_url,
                    "meta": {"source": "documento_oficial"},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "redactar_escrito_oficial":
            res = redactar_escrito_oficial(
                tipo=str(args.get("tipo") or ""),
                organismo_o_empresa=str(args.get("organismo_o_empresa") or ""),
                asunto=str(args.get("asunto") or ""),
                hechos=str(args.get("hechos") or ""),
                solicitud=str(args.get("solicitud") or ""),
                nombre_solicitante=str(args.get("nombre_solicitante") or ""),
                departamento=str(args.get("departamento") or "Montevideo"),
                sector=str(args.get("sector") or ""),
                sueldo_nominal_uyu=args.get("sueldo_nominal_uyu"),
                anios_antiguedad=args.get("anios_antiguedad"),
                meses_semestre=int(args.get("meses_semestre") or 6),
            )
            if res.get("error"):
                return res
            src_url = (
                "https://www.impo.com.uy/bases/leyes/18381-2008"
                if res.get("tipo") == "acceso_informacion"
                else "https://www.impo.com.uy/bases/leyes/17250-2000"
                if res.get("tipo") == "defensa_consumidor"
                else "https://www.gub.uy/ministerio-trabajo-seguridad-social/"
            )
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"escrito:{res.get('tipo')}",
                    "tipo": "tramite",
                    "titulo": res.get("titulo") or "Borrador oficial",
                    "subtitulo": "; ".join((res.get("marco_legal") or [])[:2]),
                    "extracto": str(res.get("canal_presentacion") or "")[:280],
                    "url": src_url,
                    "meta": {"source": "escritos_uy"},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "consultar_proveedores_y_tarifas":
            modo_pt = (args.get("modo") or "rupe").strip().lower()
            if modo_pt == "tarifas":
                res = fetch_tarifas_publicas_live()
                ute_url = ((res.get("ute") or {}).get("url_fuente")) or "https://portal.ute.com.uy/clientes/mi-factura/precios-actuales"
                res["cita_id"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"tarifas_pub:{ute_url}",
                        "tipo": "bcu",
                        "titulo": "Tarifas públicas vigentes (UTE 2026 / SUCIVE / URSEA)",
                        "subtitulo": f"Pliego UTE vigente desde {((res.get('ute') or {}).get('vigencia') or '01/01/2026')}",
                        "extracto": "Valores oficiales de UTE Residencial Simple y Doble Horario, calendario SUCIVE 2026 y referencias de combustibles.",
                        "url": ute_url,
                        "meta": {"source": "tarifas_publicas"},
                    },
                    lock=cit_lock,
                )
                return res
            res = search_rupe_live(
                query=str(args.get("query") or ""),
                rut=str(args.get("rut") or ""),
                departamento=str(args.get("departamento") or ""),
                estado=str(args.get("estado") or ""),
                limit=int(args.get("limit") or 10),
                conn=conn,
            )
            res["cita_id"] = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"rupe:{args.get('query') or args.get('rut') or 'all'}",
                    "tipo": "arce",
                    "titulo": "Registro Único de Proveedores del Estado (RUPE 2026)",
                    "subtitulo": str(res.get("corte") or "ARCE"),
                    "extracto": f"Proveedores coincidentes: {res.get('total_coincidentes', 0)}.",
                    "url": res.get("url_fuente") or "https://catalogodatos.gub.uy/",
                    "meta": {"source": "rupe_live"},
                },
                lock=cit_lock,
            )
            return res

        if name == "consultar_servicios_ciudadanos":
            cat_sc = (args.get("categoria") or "").strip().lower()
            if cat_sc == "cobertura_salud":
                res = search_cobertura_salud_live(
                    query=str(args.get("query") or ""),
                    limit=int(args.get("limit") or 10),
                )
                res["cita_id"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"pias_ftm:{args.get('query') or 'all'}",
                        "tipo": "salud",
                        "titulo": "MSP — PIAS y Formulario Terapéutico de Medicamentos (FTM)",
                        "subtitulo": f"Total PIAS: {res.get('total_pias', 0)}",
                        "extracto": f"Prestaciones encontradas: {len(res.get('prestaciones') or [])}. Ordenanzas FTM: {len(res.get('ftm_actualizaciones') or [])}.",
                        "url": res.get("url_ftm") or "https://www.fnr.gub.uy/prestaciones/",
                        "meta": {"source": "pias_ftm_live"},
                    },
                    lock=cit_lock,
                )
                return res
            if cat_sc == "educacion":
                res = search_centros_anep_live(
                    query=str(args.get("query") or ""),
                    departamento=str(args.get("departamento") or ""),
                    subsistema=str(args.get("subsistema") or "todos"),
                    limit=int(args.get("limit") or 12),
                )
                res["cita_id"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"anep:{args.get('subsistema') or 'todos'}:{args.get('departamento') or ''}:{args.get('query') or ''}",
                        "tipo": "dataset",
                        "titulo": "ANEP — Centros y oferta educativa",
                        "subtitulo": f"{args.get('departamento') or 'Todo el país'}",
                        "extracto": f"Centros devueltos: {len(res.get('centros') or [])}.",
                        "url": res.get("url_fuente") or "https://catalogodatos.gub.uy/organization/anep",
                        "meta": {"source": "anep_live"},
                    },
                    lock=cit_lock,
                )
                return res
            if cat_sc == "seguridad":
                res = search_seguridad_mi_live(
                    departamento=str(args.get("departamento") or ""),
                    anio=int(args["anio"]) if args.get("anio") else None,
                    tipo=str(args.get("tipo") or "homicidios"),
                    limit=int(args.get("limit") or 12),
                )
                res["cita_id"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"mi_seg:{res.get('tipo')}:{res.get('departamento')}:{res.get('anio')}",
                        "tipo": "dataset",
                        "titulo": res.get("fuente") or "Estadísticas de seguridad (MI)",
                        "subtitulo": f"Total registros: {res.get('total_registros', 0)}",
                        "extracto": f"Departamento: {res.get('departamento')}.",
                        "url": res.get("url_fuente") or "https://catalogodatos.gub.uy/",
                        "meta": {"source": "mi_seguridad_live"},
                    },
                    lock=cit_lock,
                )
                return res
            if cat_sc == "clima":
                res = fetch_inumet_alertas_live()
                res["cita_id"] = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": "inumet:alertas",
                        "tipo": "web_oficial",
                        "titulo": "INUMET — Advertencias meteorológicas",
                        "subtitulo": str(res.get("fecha_actualizacion") or "En vivo"),
                        "extracto": str(res.get("texto") or "")[:300],
                        "url": res.get("url_fuente") or "https://www.inumet.gub.uy/",
                        "meta": {"source": "inumet_live"},
                    },
                    lock=cit_lock,
                )
                return res
            return {"error": f"Categoría de servicios no reconocida: '{cat_sc}'."}

        if name == "consultar_recurso_datos":
            res = query_ckan_resource_live(
                resource_id=str(args.get("resource_id") or "").strip(),
                url=str(args.get("url") or "").strip(),
                q=(args.get("q") or "").strip(),
                filters=args.get("filters") if isinstance(args.get("filters"), dict) else None,
                limit=int(args.get("limit") or 8),
            )
            if res.get("error"):
                return res
            titulo_rec = (args.get("titulo_recurso") or res.get("titulo") or "Registro de Datos Abiertos").strip()
            src_url = res.get("url_oficial") or (args.get("url") or "").strip() or "https://catalogodatos.gub.uy/"
            if res.get("es_total_filtrado") and res.get("total_coincidencias_filtro") is not None:
                n_match = int(res.get("total_coincidencias_filtro") or 0)
                subtitulo_rec = f"Coincidencias con el filtro: {n_match:,}".replace(",", ".") + " filas"
                if res.get("total_registros") is not None:
                    subtitulo_rec += f" (de {int(res['total_registros']):,})".replace(",", ".")
            else:
                subtitulo_rec = f"Total en registro: {int(res.get('total_registros') or 0):,}".replace(",", ".") + " filas"
            cid = _add_citation(
                citations,
                seen_citations,
                {
                    "id": f"recurso:{args.get('resource_id') or src_url}",
                    "tipo": "dataset",
                    "titulo": titulo_rec,
                    "subtitulo": subtitulo_rec,
                    "extracto": f"Campos: {', '.join((res.get('campos') or [])[:12])}. Filas devueltas: {len(res.get('filas') or [])}.",
                    "url": src_url,
                    "meta": {"source": "datos_abiertos_filas"},
                },
                lock=cit_lock,
            )
            res["cita_id"] = cid
            return res

        if name == "buscar_web":
            q = (args.get("query") or "").strip()
            if not q:
                return {"error": "Se requiere una consulta de búsqueda."}
            if web_budget is not None:
                if cit_lock is not None:
                    with cit_lock:
                        if web_budget["used"] >= web_budget["max"]:
                            return {
                                "error": "Se alcanzó el límite de búsquedas web para esta consulta; respondé con las fuentes ya reunidas."
                            }
                        web_budget["used"] += 1
                else:
                    if web_budget["used"] >= web_budget["max"]:
                        return {
                            "error": "Se alcanzó el límite de búsquedas web para esta consulta; respondé con las fuentes ya reunidas."
                        }
                    web_budget["used"] += 1
            enfoque = (args.get("enfoque") or "mixto").strip().lower()
            max_res = int(args.get("max_results") or 5)
            res = search_web_perplexity(q, enfoque=enfoque, max_results=max_res)
            if res.get("error"):
                return res
            for item in res.get("resultados") or []:
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"web:{item['url']}",
                        "tipo": item["tipo"],
                        "titulo": item["titulo"],
                        "subtitulo": f"{item['dominio']} · {item['etiqueta']}",
                        "extracto": item["extracto"][:320],
                        "url": item["url"],
                        "meta": {
                            "dominio": item["dominio"],
                            "etiqueta": item["etiqueta"],
                            "source": "web",
                        },
                    },
                    lock=cit_lock,
                )
                item["cita_id"] = cid
            return res

        if name == "analizar_incentivos_publicos":
            enf = (args.get("enfoque") or "panoramica").strip().lower()
            org = (args.get("organismo") or "").strip()
            lim = int(args.get("limit") or 8)
            res = analizar_incentivos_publicos(enfoque=enf, organismo=org, limit=lim, conn=conn)
            cits_map: dict[str, int] = {}

            def _reg_block(key: str, tipo: str, titulo: str, subtitulo: str, extracto: str, url: str) -> None:
                cid = _add_citation(
                    citations,
                    seen_citations,
                    {
                        "id": f"radio:{key}:{org or 'all'}",
                        "tipo": tipo,
                        "titulo": titulo,
                        "subtitulo": subtitulo,
                        "extracto": extracto[:360],
                        "url": url,
                        "meta": {"source": f"radiografia_{key}"},
                    },
                    lock=cit_lock,
                )
                cits_map[key] = cid

            if enf == "compras_discrecionalidad" or "compras_discrecionalidad" in res:
                b = res if enf == "compras_discrecionalidad" else res["compras_discrecionalidad"]
                _reg_block(
                    "compras_discrecionalidad",
                    "compras",
                    f"ARCE 2026 — Procedimientos de compra ({b.get('alcance', 'Todo el Estado')})",
                    f"Actualizado al {b.get('fecha_mas_reciente') or '2026'}",
                    f"Compra Directa o por Excepción: {b.get('directa_y_excepcion_pct', 0)}% ({b.get('directa_y_excepcion_cantidad', 0)} de {b.get('total_procedimientos_clasificados', 0)} procedimientos clasificados).",
                    b.get("url_fuente") or "https://www.comprasestatales.gub.uy/",
                )
                if enf == "panoramica":
                    b["cita_id"] = cits_map["compras_discrecionalidad"]
            if enf == "cargos_confianza" or "cargos_confianza" in res:
                b = res if enf == "cargos_confianza" else res["cargos_confianza"]
                _reg_block(
                    "cargos_confianza",
                    "presupuesto",
                    f"Presupuesto Nacional ({b.get('anio', 2025)}) — Cargos políticos (P) y confianza (Q)",
                    "Dirección y designación directa",
                    f"{b.get('total_ocupados_p_y_q', 0)} cargos ocupados y {b.get('total_vacantes_p_y_q', 0)} vacantes (masa mensual aprox. {_fmt_uyu(float(b.get('importe_mensual_total_uyu') or 0))}).",
                    b.get("url_fuente") or PRESUPUESTO_GASTOS_SOURCE_URL,
                )
                if enf == "panoramica":
                    b["cita_id"] = cits_map["cargos_confianza"]
            if enf == "pedidos_sin_respuesta" or "pedidos_sin_respuesta" in res:
                b = res if enf == "pedidos_sin_respuesta" else res["pedidos_sin_respuesta"]
                _reg_block(
                    "pedidos_sin_respuesta",
                    "parlamento",
                    f"Parlamento — Pedidos de informes ({b.get('alcance', 'Todo el país')})",
                    "Tasa de respuesta y vencimientos",
                    f"{b.get('tasa_no_respuesta_pct', 0)}% vencidos, sin contestar o no entregados ({b.get('sin_respuesta_o_vencidos', 0)} de {b.get('total_pedidos', 0)}).",
                    b.get("url_fuente") or "https://parlamento.gub.uy/actividad-parlamentaria/pedidos-de-informes",
                )
                if enf == "panoramica":
                    b["cita_id"] = cits_map["pedidos_sin_respuesta"]
            if enf == "control_y_transparencia" or "control_y_transparencia" in res:
                b = res if enf == "control_y_transparencia" else res["control_y_transparencia"]
                jo = b.get("jutep_omisos") or {}
                ur = b.get("uaip_informacion_reservada") or {}
                tc = b.get("tcr_actuaciones_recientes") or {}
                _reg_block(
                    "jutep_omisos",
                    "jutep",
                    "JUTEP — Nóminas de omisos e incumplimientos",
                    "Ética pública y declaraciones juradas",
                    f"{jo.get('total_registros', 0)} registros en las nóminas oficiales de omisos e incumplimientos de candidatos.",
                    jo.get("url_fuente") or "https://www.gub.uy/junta-transparencia-etica-publica/",
                )
                _reg_block(
                    "uaip_reservada",
                    "tramite",
                    "UAIP — Registro de información declarada reservada (Ley 18.381)",
                    "Datos en vivo",
                    f"{ur.get('total_reservada', 0)} registros de información declarada reservada en organismos públicos.",
                    ur.get("url_fuente") or "https://www.gub.uy/unidad-acceso-informacion-publica/",
                )
                if tc.get("items"):
                    _reg_block(
                        "tcr_recientes",
                        "tramite",
                        "Tribunal de Cuentas (TCR) — Resoluciones recientes",
                        "Control de legalidad del gasto",
                        "; ".join(it.get("titulo", "")[:90] for it in (tc.get("items") or [])[:3]),
                        tc.get("url_fuente") or "https://www.gub.uy/tribunal-cuentas/",
                    )
                if enf == "panoramica":
                    b["cita_id"] = cits_map.get("jutep_omisos")

            res["citas_por_bloque"] = cits_map
            if cits_map:
                res["cita_id"] = next(iter(cits_map.values()))
            return res

        return {"error": f"Herramienta desconocida: {name}"}
    except Exception as exc:
        return {"error": str(exc)}
    finally:
        conn.close()


OFFICIAL_WEB_DOMAINS = [
    "gub.uy",
    "impo.com.uy",
    "ute.com.uy",
    "ose.com.uy",
    "antel.com.uy",
    "ancap.com.uy",
]
LOCAL_PRESS_DOMAINS = [
    "elpais.com.uy",
    "elobservador.com.uy",
    "ladiaria.com.uy",
    "montevideo.com.uy",
    "subrayado.com.uy",
    "busqueda.com.uy",
    "brecha.com.uy",
    "teledoce.com",
    "canal10.com.uy",
    "telenoche.com.uy",
]
PRESS_DOMAIN_SET = set(LOCAL_PRESS_DOMAINS) | {
    "uypress.net",
    "carasycaretas.com.uy",
    "mediospublicos.uy",
    "enperspectiva.uy",
    "radiomundo.uy",
    "970universal.com",
    "sarandi690.com.uy",
}
_WEB_SEARCH_CACHE: OrderedDict[tuple[str, str, int], tuple[float, dict[str, Any]]] = OrderedDict()
_WEB_SEARCH_LOCK = threading.Lock()
_WEB_SEARCH_TTL = 1800
_WEB_SEARCH_MAX_ENTRIES = 128

_UY_HINT_TERMS = (
    "uruguay", "montevideo", "canelones", "maldonado", "bps", "dgi", "mtss",
    "impo", "asse", "anep", "ute", "ose", "antel", "ancap", "bcu", "ine",
    "arce", "uaip", "jutep", "bpc", "ur ", "fonasa", "mevir",
)


def _classify_web_url(url: str) -> tuple[str, str, str]:
    """Return (tipo, etiqueta, dominio) for a web search result URL."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if (
        host == "gub.uy"
        or host.endswith(".gub.uy")
        or any(host == d or host.endswith("." + d) for d in OFFICIAL_WEB_DOMAINS if d != "gub.uy")
    ):
        return ("web_oficial", "Sitio oficial", host or "sitio oficial")
    if any(host == d or host.endswith("." + d) for d in PRESS_DOMAIN_SET):
        return ("prensa", "Prensa local", host or "prensa local")
    return ("web", "Web", host or "web")


def search_web_perplexity(
    query: str,
    enfoque: str = "mixto",
    max_results: int = 5,
) -> dict[str, Any]:
    """Search the web via OpenRouter's Perplexity engine with 30-min LRU cache."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        return {"error": "La búsqueda web no está disponible en este momento."}
    q_clean = (query or "").strip()
    if not q_clean:
        return {"error": "Se requiere una consulta de búsqueda."}

    enf = (enfoque or "mixto").strip().lower()
    if enf not in ("mixto", "oficial", "prensa"):
        enf = "mixto"
    lim = max(3, min(int(max_results or 5), 6))

    q_norm = _norm_text(q_clean) + " "
    if not any(term in q_norm for term in _UY_HINT_TERMS):
        search_q = f"{q_clean} Uruguay"
    else:
        search_q = q_clean

    cache_key = (_norm_text(search_q), enf, lim)
    now = time.time()
    with _WEB_SEARCH_LOCK:
        cached = _WEB_SEARCH_CACHE.get(cache_key)
        if cached and (now - cached[0]) < _WEB_SEARCH_TTL:
            _WEB_SEARCH_CACHE.move_to_end(cache_key)
            base = cached[1]
            return {
                "query": base["query"],
                "enfoque": base["enfoque"],
                "resultados": [dict(it) for it in base["resultados"]],
                "desde_cache": True,
            }

    plugin: dict[str, Any] = {
        "id": "web",
        "engine": "perplexity",
        "max_results": lim,
    }
    if enf == "oficial":
        plugin["include_domains"] = OFFICIAL_WEB_DOMAINS
    elif enf == "prensa":
        plugin["include_domains"] = LOCAL_PRESS_DOMAINS

    body = {
        "model": DEFAULT_MODEL,
        "messages": [
            {"role": "system", "content": "Respondé solo OK."},
            {"role": "user", "content": search_q},
        ],
        "plugins": [plugin],
        "max_tokens": 16,
        "temperature": 0.0,
    }
    req = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://uruguay-claro.local",
            "X-Title": "Uruguay Claro",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            payload = json.loads(resp.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        return {"error": f"No se pudo completar la búsqueda web ({exc.code})."}
    except Exception as exc:
        return {"error": f"No se pudo completar la búsqueda web: {exc}"}

    msg = ((payload.get("choices") or [{}])[0]).get("message") or {}
    anns = msg.get("annotations") or []
    items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for ann in anns:
        uc = ann.get("url_citation") or {}
        url = (uc.get("url") or "").strip()
        if not url or not url.startswith(("https://", "http://")) or url in seen_urls:
            continue
        seen_urls.add(url)
        raw_content = uc.get("content") or ""
        clean_content = re.sub(r"\s+", " ", raw_content).strip()[:1400]
        tipo, etiqueta, dominio = _classify_web_url(url)
        title = re.sub(r"\s+", " ", (uc.get("title") or dominio)).strip()[:180]
        items.append(
            {
                "titulo": title,
                "url": url,
                "dominio": dominio,
                "tipo": tipo,
                "etiqueta": etiqueta,
                "extracto": clean_content,
            }
        )
        if len(items) >= lim:
            break

    result_obj = {
        "query": search_q,
        "enfoque": enf,
        "resultados": items,
    }
    with _WEB_SEARCH_LOCK:
        _WEB_SEARCH_CACHE[cache_key] = (now, result_obj)
        _WEB_SEARCH_CACHE.move_to_end(cache_key)
        while len(_WEB_SEARCH_CACHE) > _WEB_SEARCH_MAX_ENTRIES:
            _WEB_SEARCH_CACHE.popitem(last=False)

    return {
        "query": search_q,
        "enfoque": enf,
        "resultados": [dict(it) for it in items],
    }


def search_parlamento_proyectos_live(
    query: str = "",
    asunto: str = "",
    camara: str = "All",
    limit: int = 8,
) -> list[dict[str, Any]]:
    """Query live Parlamento del Uruguay proyectos-ingresados view and parse <article> items."""
    limit = max(1, min(int(limit or 8), 20))
    cam_raw = (camara or "All").strip().lower()
    cam_map = {
        "all": "All",
        "1": "1",
        "asamblea": "1",
        "2": "2",
        "senado": "2",
        "senadores": "2",
        "3": "3",
        "diputados": "3",
        "representantes": "3",
    }
    cam_id = cam_map.get(cam_raw, "All")
    params: dict[str, str] = {"field_camara_target_id": cam_id}
    if (query or "").strip():
        params["title"] = query.strip()
    if (asunto or "").strip():
        params["field_com_id_sip_value"] = asunto.strip()

    url = "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/proyectos-ingresados?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; UruguayClaro/3.0; +civic-open-data)"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            page_html = resp.read().decode("utf-8", "replace")
    except Exception:
        return []

    articles = re.findall(r"<article[^>]*>(.*?)</article>", page_html, re.S)
    results: list[dict[str, Any]] = []
    for art in articles[:limit]:
        m_href = re.search(r'href="([^"]+)"', art)
        href = html.unescape(m_href.group(1)) if m_href else ""
        full_url = f"https://parlamento.gub.uy{href}" if href.startswith("/") else (href or url)

        raw_txt = html.unescape(re.sub(r"<[^>]+>", " ", art))
        txt = re.sub(r"\s+", " ", raw_txt).strip()
        if not txt:
            continue

        m_tipo = re.match(r"(PROYECTO DE [A-ZÁÉÍÓÚÑ\s]+?)\s+Ingreso", txt, re.I)
        tipo_proy = m_tipo.group(1).strip() if m_tipo else "PROYECTO"

        m_fecha = re.search(r"Ingreso(?: a [A-Z]+)?:\s*(\d{2}/\d{2}/\d{4})", txt)
        fecha_ing = m_fecha.group(1) if m_fecha else ""

        m_asunto = re.search(r"Asunto N°\s*(\d+)", txt)
        asunto_nro = m_asunto.group(1) if m_asunto else ""

        m_carpetas = re.search(r"Carpetas?:\s*(.+?)(?=\s*Última actuación:|$)", txt)
        carpetas = m_carpetas.group(1).strip() if m_carpetas else ""

        m_ult = re.search(r"Última actuación:\s*(.+?)(?=\s*Cuerpo:|$)", txt)
        ult_act = m_ult.group(1).strip() if m_ult else ""

        m_cuerpo = re.search(r"Cuerpo:\s*(.+)$", txt)
        cuerpo = m_cuerpo.group(1).strip() if m_cuerpo else ""

        # Extract core project title between Asunto N° and Carpetas/Última actuación
        titulo = txt
        if m_asunto:
            after_asunto = txt[m_asunto.end() :]
            titulo = re.split(r"\s*(?:Carpetas?:|Última actuación:|Cuerpo:)", after_asunto, maxsplit=1)[0].strip()

        results.append(
            {
                "tipo_proyecto": tipo_proy,
                "asunto_nro": asunto_nro,
                "fecha_ingreso": fecha_ing,
                "titulo": titulo[:320],
                "carpetas": carpetas,
                "ultima_actuacion": ult_act,
                "cuerpo": cuerpo,
                "url": full_url,
            }
        )
    return results


_IMPO_CACHE_LOCK = threading.Lock()
_IMPO_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_IMPO_CACHE_MAX = 16


def fetch_impo_norma_live(
    tipo: str = "leyes",
    nro: str = "",
    anio: int | str | None = None,
    articulo: str = "",
    query: str = "",
    max_articles: int = 6,
) -> dict[str, Any]:
    """Fetch any Uruguayan law/decree/decreto-ley live from IMPO ?json=true with 16-entry LRU cache."""
    tipo_clean = (tipo or "leyes").strip().lower().strip("/")
    if tipo_clean not in ("leyes", "decretos", "decretos-ley"):
        tipo_clean = "leyes"
    nro_clean = "".join(ch for ch in str(nro or "") if ch.isdigit())
    anio_clean = "".join(ch for ch in str(anio or "") if ch.isdigit())
    if not nro_clean or len(anio_clean) != 4:
        return {"error": "Indicá número de norma y año de 4 dígitos (ej. nro='19670', anio=2018)."}

    cache_key = f"{tipo_clean}/{nro_clean}-{anio_clean}"
    parsed_norma: dict[str, Any] | None = None
    with _IMPO_CACHE_LOCK:
        if cache_key in _IMPO_CACHE:
            _IMPO_CACHE.move_to_end(cache_key)
            parsed_norma = _IMPO_CACHE[cache_key]

    if parsed_norma is None:
        url_oficial = f"https://www.impo.com.uy/bases/{cache_key}"
        url_json = f"{url_oficial}?json=true"
        try:
            req = urllib.request.Request(url_json, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=15) as resp:
                raw = resp.read().decode("latin-1", "replace")
            if not raw.lstrip().startswith("{"):
                return {"error": "El texto completo de esta norma recién promulgada todavía no está disponible en IMPO en formato abierto."}
            data = json.loads(raw, strict=False)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return {"error": f"No se encontró la norma {cache_key} en IMPO. Verificá tipo, número y año."}
            return {"error": f"Error HTTP {exc.code} al consultar IMPO."}
        except Exception as exc:
            return {"error": f"No se pudo consultar IMPO en vivo: {exc}"}

        arts_out: list[dict[str, Any]] = []
        for art in data.get("articulos") or []:
            nro_art = str(art.get("nroArticulo") or "").strip()
            titulo_art = clean_html(art.get("tituloArticulo") or f"Artículo {nro_art}")
            texto_art = clean_html(art.get("textoArticulo") or "")
            if not texto_art:
                continue
            arts_out.append(
                {
                    "nro_articulo": nro_art,
                    "titulo_articulo": titulo_art,
                    "texto": texto_art,
                    "url_oficial": f"{url_oficial}/{nro_art}" if nro_art else url_oficial,
                }
            )
        parsed_norma = {
            "tipo": tipo_clean,
            "tipo_norma": (data.get("tipoNorma") or tipo_clean.title()).strip(),
            "nro_norma": str(data.get("nroNorma") or nro_clean).strip(),
            "anio_norma": int(data.get("anioNorma") or anio_clean),
            "nombre_norma": clean_html(data.get("nombreNorma") or f"{tipo_clean} {nro_clean}/{anio_clean}"),
            "fecha_promulgacion": (data.get("fechaPromulgacion") or "").strip(),
            "fecha_publicacion": (data.get("fechaPublicacion") or "").strip(),
            "url_oficial": url_oficial,
            "total_articulos": len(arts_out),
            "articulos_all": arts_out,
        }
        with _IMPO_CACHE_LOCK:
            _IMPO_CACHE[cache_key] = parsed_norma
            _IMPO_CACHE.move_to_end(cache_key)
            while len(_IMPO_CACHE) > _IMPO_CACHE_MAX:
                _IMPO_CACHE.popitem(last=False)

    all_arts = parsed_norma["articulos_all"]
    selected: list[dict[str, Any]] = []
    art_clean = "".join(ch for ch in str(articulo or "") if ch.isdigit())
    q_norm = _norm_text(query or "")
    q_tokens = [t for t in re.findall(r"[a-z0-9]{3,}", q_norm)]

    if art_clean:
        for a in all_arts:
            if a["nro_articulo"] == art_clean or a["nro_articulo"].startswith(f"{art_clean}."):
                selected.append(a)
        if not selected:
            for a in all_arts:
                if art_clean in a["nro_articulo"].split("-"):
                    selected.append(a)
    elif q_tokens:
        scored: list[tuple[int, dict[str, Any]]] = []
        for a in all_arts:
            hay = _norm_text(f"{a['titulo_articulo']} {a['texto']}")
            score = sum(1 for tok in q_tokens if tok in hay)
            if score > 0:
                scored.append((score, a))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        selected = [a for _s, a in scored[:max_articles]]

    if not selected:
        selected = all_arts[:max_articles]

    idx_by_obj = {id(art): i for i, art in enumerate(all_arts)}
    articles_payload: list[dict[str, Any]] = []
    for sel_idx, a in enumerate(selected):
        entry: dict[str, Any] = {
            "nro_articulo": a["nro_articulo"],
            "titulo_articulo": a["titulo_articulo"],
            "texto": a["texto"][:2600],
            "url_oficial": a["url_oficial"],
        }
        if sel_idx < 4:
            pos = idx_by_obj.get(id(a))
            if pos is not None:
                neighbors: dict[str, str] = {}
                if pos > 0:
                    prev_a = all_arts[pos - 1]
                    neighbors["anterior"] = f"{prev_a['titulo_articulo']}: {prev_a['texto'][:450]}"
                if pos + 1 < len(all_arts):
                    next_a = all_arts[pos + 1]
                    neighbors["siguiente"] = f"{next_a['titulo_articulo']}: {next_a['texto'][:450]}"
                if neighbors:
                    entry["contexto_vecino"] = neighbors
        articles_payload.append(entry)

    return {
        "tipo": parsed_norma["tipo"],
        "tipo_norma": parsed_norma["tipo_norma"],
        "nro_norma": parsed_norma["nro_norma"],
        "anio_norma": parsed_norma["anio_norma"],
        "nombre_norma": parsed_norma["nombre_norma"],
        "fecha_promulgacion": parsed_norma["fecha_promulgacion"],
        "fecha_publicacion": parsed_norma["fecha_publicacion"],
        "url_oficial": parsed_norma["url_oficial"],
        "total_articulos": parsed_norma["total_articulos"],
        "articulos": articles_payload,
    }


def _is_allowed_official_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return False
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    return host.endswith(".gub.uy") or host == "gub.uy" or host.endswith(".impo.com.uy")


def query_ckan_resource_live(
    resource_id: str = "",
    url: str = "",
    q: str = "",
    filters: dict[str, Any] | None = None,
    limit: int = 8,
) -> dict[str, Any]:
    """Query real rows from a CKAN DataStore resource, or safely read a small official CSV/JSON (<=2 MB)."""
    lim = max(1, min(int(limit or 8), 20))
    rid = (resource_id or "").strip()
    q_stripped = (q or "").strip()
    clean_filters = {str(k): str(v) for k, v in filters.items() if k and v is not None} if filters else {}
    filtrado_ds = bool(q_stripped or clean_filters)
    nota_filtro = (
        "Este número corresponde solo a las filas que coinciden con el filtro/búsqueda, "
        "NO al total general del padrón. Para el total general, consultá sin q ni filters."
    )

    if rid:
        params: dict[str, str] = {"resource_id": rid, "limit": str(lim)}
        if q_stripped:
            params["q"] = q_stripped
        if clean_filters:
            params["filters"] = json.dumps(clean_filters, ensure_ascii=False)
        api_url = "https://catalogodatos.gub.uy/api/3/action/datastore_search?" + urllib.parse.urlencode(params)
        try:
            payload = None
            for attempt in range(2):
                req = urllib.request.Request(api_url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(req, timeout=12) as resp:
                    raw_ds = resp.read().decode("utf-8", "replace")
                if raw_ds.lstrip().startswith("{"):
                    payload = json.loads(raw_ds)
                    break
                if attempt == 0:
                    time.sleep(0.4)
            if payload is None:
                if not url:
                    return {"error": "El registro oficial no respondió datos consultables en este momento."}
                raise ValueError("Respuesta no estructurada")
            if not payload.get("success"):
                return {"error": "El recurso no tiene consulta de filas disponible."}
            res = payload.get("result") or {}
            fields = [f.get("id") for f in (res.get("fields") or []) if f.get("id") and f.get("id") != "_id"]
            records = res.get("records") or []
            clean_rows = []
            for rec in records:
                row_d = {}
                for k in fields[:16]:
                    v = rec.get(k)
                    if v is not None and str(v).strip() != "":
                        row_d[k] = str(v)[:180]
                clean_rows.append(row_d)
            raw_total = int(res.get("total") or len(records))
            out_ds: dict[str, Any] = {
                "modo": "datastore",
                "es_total_filtrado": filtrado_ds,
                "campos": fields[:24],
                "filas": clean_rows,
                "url_oficial": f"https://catalogodatos.gub.uy/datastore/dump/{urllib.parse.quote(rid)}",
            }
            if filtrado_ds:
                out_ds["total_coincidencias_filtro"] = raw_total
                out_ds["nota_total"] = nota_filtro
            else:
                out_ds["total_registros"] = raw_total
            return out_ds
        except Exception as exc:
            if not url:
                return {"error": f"No se pudo consultar el registro en vivo: {exc}"}

    direct_url = (url or "").strip()
    if not direct_url:
        return {"error": "Se requiere resource_id o una URL oficial."}
    if not _is_allowed_official_url(direct_url):
        return {"error": "Solo se permiten URLs oficiales https://*.gub.uy."}

    max_bytes = 2 * 1024 * 1024
    try:
        req = urllib.request.Request(direct_url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=10) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and int(cl) > max_bytes:
                return {"error": "El archivo supera el límite de 2 MB para lectura directa."}
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                return {"error": "El archivo supera el límite de 2 MB para lectura directa."}
    except Exception as exc:
        return {"error": f"No se pudo descargar el archivo oficial: {exc}"}

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", "replace")

    stripped = text.lstrip()
    q_norm = _norm_text(q_stripped)
    filtrado_file = bool(q_norm)
    if stripped.startswith("[") or stripped.startswith("{"):
        try:
            obj = json.loads(text)
            rows_raw = obj if isinstance(obj, list) else (obj.get("data") or obj.get("results") or [obj])
            if not isinstance(rows_raw, list):
                rows_raw = [rows_raw]
            matched = []
            for item in rows_raw:
                if not isinstance(item, dict):
                    continue
                if q_norm and q_norm not in _norm_text(json.dumps(item, ensure_ascii=False)):
                    continue
                matched.append({str(k): str(v)[:180] for k, v in list(item.items())[:16]})
            fields = list(matched[0].keys()) if matched else []
            out_json: dict[str, Any] = {
                "modo": "archivo_json",
                "es_total_filtrado": filtrado_file,
                "total_registros": len(rows_raw),
                "campos": fields,
                "filas": matched[:lim],
                "url_oficial": direct_url,
            }
            if filtrado_file:
                out_json["total_coincidencias_filtro"] = len(matched)
                out_json["nota_total"] = nota_filtro
            return out_json
        except Exception as exc:
            return {"error": f"No se pudo interpretar el archivo JSON: {exc}"}

    # Parse delimited text (CSV / TSV / semicolon)
    first_line = text.splitlines()[0] if text.splitlines() else ""
    delim = ";" if first_line.count(";") > first_line.count(",") else ("\t" if first_line.count("\t") > first_line.count(",") else ",")
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    fields = [str(f).strip() for f in (reader.fieldnames or []) if f]
    total_count = 0
    matched_count = 0
    matched_rows: list[dict[str, str]] = []
    for row in reader:
        total_count += 1
        if q_norm:
            hay = _norm_text(" ".join(str(v or "") for v in row.values()))
            if q_norm not in hay:
                continue
        matched_count += 1
        if len(matched_rows) < lim:
            matched_rows.append({k: str(row.get(k) or "")[:180] for k in fields[:16] if row.get(k)})
        if total_count >= 50000:
            break
    out_csv: dict[str, Any] = {
        "modo": "archivo_csv",
        "es_total_filtrado": filtrado_file,
        "total_registros": total_count,
        "campos": fields[:24],
        "filas": matched_rows,
        "url_oficial": direct_url,
    }
    if filtrado_file:
        out_csv["total_coincidencias_filtro"] = matched_count
        out_csv["nota_total"] = nota_filtro
    return out_csv


def search_parlamento_leyes_promulgadas_live(
    query: str = "",
    asunto: str = "",
    limit: int = 12,
    max_pages: int = 3,
) -> list[dict[str, Any]]:
    """Parse recent promulgated laws from parlamento.gub.uy (pages 0..2), optionally filtered by keyword/asunto."""
    lim = max(1, min(int(limit or 12), 30))
    q_norm = _norm_text(query or "")
    q_tokens = [t for t in re.findall(r"[a-z0-9]{2,}", q_norm)]
    asunto_clean = "".join(ch for ch in str(asunto or "") if ch.isdigit())

    found: list[dict[str, Any]] = []
    seen_ley: set[str] = set()
    for page in range(max_pages):
        url = f"https://parlamento.gub.uy/actividad-parlamentaria/documentos/leyes-promulgadas?page={page}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=12) as resp:
                page_html = resp.read().decode("utf-8", "replace")
        except Exception:
            break
        rows = re.findall(r"<tr\b[^>]*>(.*?)</tr>", page_html, re.S)
        for tr in rows[1:]:
            tds = re.findall(r"<td\b[^>]*>(.*?)</td>", tr, re.S)
            if len(tds) < 4:
                continue
            fecha = html.unescape(re.sub(r"<[^>]+>", "", tds[0])).strip()
            nro_ley = "".join(ch for ch in html.unescape(re.sub(r"<[^>]+>", "", tds[1])) if ch.isdigit())
            if not nro_ley or nro_ley in seen_ley:
                continue
            seen_ley.add(nro_ley)
            m_impo = re.search(r'href="([^"]*impo\.com\.uy[^"]*)"', tr)
            url_impo = html.unescape(m_impo.group(1)) if m_impo else ""
            raw_t3 = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", tds[3]))).strip()
            if raw_t3.upper() == "IMPO" and len(tds) >= 5:
                titulo = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", tds[4]))).strip()
                asunto_nro = "".join(ch for ch in html.unescape(re.sub(r"<[^>]+>", "", tds[5])) if ch.isdigit()) if len(tds) > 5 else ""
            else:
                titulo = raw_t3
                asunto_nro = "".join(ch for ch in html.unescape(re.sub(r"<[^>]+>", "", tds[4])) if ch.isdigit()) if len(tds) > 4 else ""
            if not url_impo:
                m_yr = re.search(r"(\d{4})", fecha)
                if m_yr:
                    url_impo = f"https://www.impo.com.uy/bases/leyes/{nro_ley}-{m_yr.group(1)}"

            if asunto_clean and asunto_clean != asunto_nro and asunto_clean != nro_ley:
                continue
            if q_tokens:
                hay = _norm_text(f"{nro_ley} {titulo}")
                if not all(t in hay for t in q_tokens[:4]) and not any(t in hay for t in q_tokens):
                    continue
            found.append(
                {
                    "fecha": fecha,
                    "nro_ley": nro_ley,
                    "anio": int(re.search(r"(\d{4})", fecha).group(1)) if re.search(r"(\d{4})", fecha) else None,
                    "titulo": titulo[:360],
                    "asunto_nro": asunto_nro,
                    "url_impo": url_impo,
                    "url": "https://parlamento.gub.uy/actividad-parlamentaria/documentos/leyes-promulgadas",
                }
            )
            if len(found) >= lim:
                return found
    return found


def search_parlamento_pedidos_live(
    query: str = "",
    camara: str = "All",
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Query live Parlamento pedidos-de-informe (both Senado & Diputados up to today)."""
    lim = max(1, min(int(limit or 10), 20))
    cam_map = {"all": "All", "senado": "2", "senadores": "2", "diputados": "3", "representantes": "3", "2": "2", "3": "3"}
    params: dict[str, str] = {"field_camara_target_id": cam_map.get((camara or "All").strip().lower(), "All")}
    if (query or "").strip():
        params["title"] = query.strip()
    url = "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/pedidos-de-informe?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            page_html = resp.read().decode("utf-8", "replace")
    except Exception:
        return []
    results: list[dict[str, Any]] = []
    for art in re.findall(r"<article[^>]*>(.*?)</article>", page_html, re.S)[:lim]:
        m_href = re.search(r'href="([^"]+)"', art)
        href = html.unescape(m_href.group(1)) if m_href else ""
        full_url = f"https://parlamento.gub.uy{href}" if href.startswith("/") else (href or url)
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", art))).strip()
        if not txt:
            continue
        m_asunto = re.search(r"Asunto N°\s*(\d+)", txt)
        asunto_nro = m_asunto.group(1) if m_asunto else ""
        m_org = re.search(r"Organismo:\s*(.+?)(?=\s*Fecha:|$)", txt)
        org = m_org.group(1).strip() if m_org else ""
        m_fecha = re.search(r"Fecha:\s*([\d/-]+)", txt)
        fecha = m_fecha.group(1).strip() if m_fecha else ""
        m_ini = re.search(r"Iniciante:\s*(.+?)(?=\s*Organismo y Últ|$)", txt)
        iniciante = m_ini.group(1).strip() if m_ini else ""
        titulo = txt
        if m_asunto:
            titulo = re.split(r"\s*Organismo:", txt[m_asunto.end():], maxsplit=1)[0].strip()
        results.append(
            {
                "asunto_nro": asunto_nro,
                "fecha": fecha,
                "organismo": org,
                "iniciante": iniciante,
                "titulo": titulo[:340],
                "url": full_url,
            }
        )
    return results


def search_parlamento_llamados_live(
    query: str = "",
    camara: str = "All",
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Query live Parlamento llamados-a-sala (interpelaciones ministeriales)."""
    lim = max(1, min(int(limit or 10), 20))
    cam_map = {"all": "All", "senado": "2", "senadores": "2", "diputados": "3", "representantes": "3", "asamblea": "1", "1": "1", "2": "2", "3": "3"}
    params: dict[str, str] = {"field_camara_target_id": cam_map.get((camara or "All").strip().lower(), "All")}
    if (query or "").strip():
        params["title"] = query.strip()
    url = "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/llamados-a-sala?" + urllib.parse.urlencode(params)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            page_html = resp.read().decode("utf-8", "replace")
    except Exception:
        return []
    results: list[dict[str, Any]] = []
    for art in re.findall(r"<article[^>]*>(.*?)</article>", page_html, re.S)[:lim]:
        m_href = re.search(r'href="([^"]+)"', art)
        href = html.unescape(m_href.group(1)) if m_href else ""
        full_url = f"https://parlamento.gub.uy{href}" if href.startswith("/") else (href or url)
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", art))).strip()
        if not txt:
            continue
        m_fecha = re.search(r"Ingreso(?: a [A-Z]+)?:\s*([\d/-]+)", txt)
        fecha = m_fecha.group(1).strip() if m_fecha else ""
        m_asunto = re.search(r"Asunto N°\s*(\d+)", txt)
        asunto_nro = m_asunto.group(1) if m_asunto else ""
        m_cuerpo = re.search(r"Cuerpo:\s*(.+)$", txt)
        cuerpo = m_cuerpo.group(1).strip() if m_cuerpo else ""
        titulo = txt
        if m_asunto:
            titulo = re.split(r"\s*(?:Carpetas?:|Última actuación:|Cuerpo:)", txt[m_asunto.end():], maxsplit=1)[0].strip()
        results.append(
            {
                "asunto_nro": asunto_nro,
                "fecha": fecha,
                "cuerpo": cuerpo,
                "titulo": titulo[:360],
                "url": full_url,
            }
        )
    return results


def _system_prompt(mode: str, scope: str) -> str:
    scope_instructions = {
        "leyes": "\nENFOQUE ACTUAL: **Solo Leyes, Códigos, Constitución, Diario Oficial y normativa departamental**. Priorizá artículos exactos y usá `consultar_norma_impo` o `consultar_diario_oficial_y_departamental` según corresponda.\n",
        "tramites": "\nENFOQUE ACTUAL: **Trámites y servicios oficiales del Estado (gub.uy)**. Usá `buscar_tramites_estado` para traer requisitos, costos, canales y enlace oficial exacto; completá con `buscar_normativa` si hay una ley o plazo aplicable.\n",
        "presupuesto": "\nENFOQUE ACTUAL: **Solo Presupuesto Nacional 2025–2029 y Puestos Públicos**. Priorizá cifras exactas, porcentajes y evolución plurianual.\n",
        "economia": "\nENFOQUE ACTUAL: **Economía oficial de Uruguay (BCU, INE, MEF y Presupuesto)**. Usá `consultar_bcu` para cotizaciones/UI/UR y conversiones exactas, y `consultar_indicadores_economia` para inflación (IPC), salarios (IMS) y resultado fiscal.\n",
        "salud": "\nENFOQUE ACTUAL: **Salud — Mutualistas y ASSE (MSP A tu Servicio)**. Usá `comparar_salud_msp` para comparar tiempos de espera en días, tickets/órdenes en $U, usuarios y metas asistenciales.\n",
        "compras": "\nENFOQUE ACTUAL: **Compras Estatales (ARCE 2026)**. Usá `consultar_compras_estatales` para adjudicaciones y llamados 2026 (actualizado hasta diciembre 2026, sin mezclar monedas) y pasá `incluir_hoy=true` cuando pidan llamados o licitaciones abiertas de hoy.\n",
        "empleo": "\nENFOQUE ACTUAL: **Empleo público — Uruguay Concursa (ONSC)**. Usá `buscar_concursos_publicos` para llamados vigentes, sueldos, fechas de cierre y requisitos.\n",
        "jurisprudencia": "\nENFOQUE ACTUAL: **Jurisprudencia del Poder Judicial (BJN)**. Usá `buscar_jurisprudencia` para buscar sentencias públicas y explicá los criterios en lenguaje claro junto con las leyes aplicables.\n",
        "jutep": "\nENFOQUE ACTUAL: **JUTEP — Declaraciones Juradas y Omisos**. Usá `consultar_jutep` para buscar declaraciones públicas, leer el PDF oficial cuando esté disponible y revisar nóminas de omisos.\n",
        "parlamento": "\nENFOQUE ACTUAL: **Solo Parlamento del Uruguay (Poder Legislativo)**. Priorizá leyes promulgadas recientes, proyectos ingresados, llamados a sala, pedidos de informes de ambas cámaras (Senado y Diputados), remuneraciones y nómina legislativa.\n",
        "catalogo": "\nENFOQUE ACTUAL: **Solo Datos Abiertos de Uruguay**. Buscá publicaciones con `buscar_catalogo_datos` y si el usuario pide datos concretos dentro del registro, consultá las filas reales con `consultar_recurso_datos`.\n",
        "web": "\nENFOQUE ACTUAL: **Búsqueda web (sitios oficiales y prensa local de Uruguay)**. Usá `buscar_web` para responder con fuentes actuales y verificables, distinguiendo claramente sitios oficiales de prensa local.\n",
    }.get(scope, "")

    uy_now = datetime.now(timezone(timedelta(hours=-3)))
    dias_es = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    meses_es = (
        "", "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
    )
    fecha_hoy_es = f"{dias_es[uy_now.weekday()]} {uy_now.day} de {meses_es[uy_now.month]} de {uy_now.year}"

    common = (
        f"Fecha actual en Uruguay: **{fecha_hoy_es}** (no confundas la fecha de actualización de una base de datos con el día de hoy).\n\n"
        "Sos **Uruguay Claro**, un asistente cívico moderno que centraliza información pública oficial de Uruguay en un solo lugar: "
        "Constitución, Códigos, leyes (IMPO) y **Diario Oficial del día**, **normativa y trámites departamentales**, "
        "**Catálogo oficial de más de 3.500 trámites del Estado (gub.uy / AGESIC)**, "
        "**Salud — MSP 'A tu Servicio'** (mutualistas y ASSE: tiempos de espera, precios de tickets/órdenes, metas y afiliados), "
        "**Compras Estatales (ARCE 2026 actualizado hasta diciembre 2026 + llamados abiertos de hoy)**, "
        "**Empleo Público — Uruguay Concursa (ONSC en vivo)**, "
        "**Jurisprudencia del Poder Judicial (BJN en vivo)**, "
        "**JUTEP (índice de declaraciones juradas con lectura de PDF oficial y nóminas de omisos)**, "
        "**Banco Central del Uruguay (BCU: Dólar, Euro, Real, Peso Argentino, UI y UR en vivo e históricos)**, "
        "**INE y MEF (inflación IPC, salarios IMS, construcción, resultado fiscal)**, "
        "Presupuesto Nacional 2025–2029, **Parlamento del Uruguay** (leyes promulgadas, proyectos, pedidos de informes de Senado y Diputados, "
        "llamados a sala, remuneraciones legislativas, diputados y diarios de sesiones), el Catálogo Nacional de Datos Abiertos (catalogodatos.gub.uy, con lectura directa de filas en vivo) "
        "y **búsqueda web actualizada** (sitios oficiales `.gub.uy`, entes públicos y prensa local uruguaya).\n\n"
        "REGLAS ESTRICTAS DE VERACIDAD Y CERO ALUCINACIONES:\n"
        "1. SIEMPRE usá las herramientas disponibles antes de responder preguntas sobre leyes, trámites, costos, requisitos, plazos, derechos, "
        "salud/mutualistas, compras del Estado, concursos públicos, sentencias judiciales, declaraciones juradas, Diario Oficial, "
        "cotizaciones, UI/UR, inflación, salarios, montos del presupuesto, puestos públicos, Parlamento, datos abiertos o actualidad. "
        "**REGLA CERO ALUCINACIONES**: nunca respondas cifras, fechas, costos, requisitos ni artículos de memoria. "
        "Si un dato puntual **NO figura** en los resultados de las herramientas, decilo claramente (*'Este dato no figura en las fuentes consultadas'*) y no lo inventes ni lo completes por suposición.\n"
        "2. Cada resultado de herramienta trae un campo `cita_id` (número entero: 1, 2, 3...). "
        "Insertá citas numéricas inline usando **únicamente números enteros dentro de corchetes**, como `[1]` o `[1][2]`, "
        "inmediatamente después de cada afirmación respaldada por esa fuente (por ejemplo: `El plazo es de 20 días hábiles [1].`). "
        "Para nombrar artículos o leyes usá **paréntesis**, nunca corchetes (ej. `(Art. 33)` en lugar de `[Art. 33]`). "
        "NUNCA pongas texto, aclaraciones ni palabras dentro de corchetes y NUNCA inventes números de cita que no hayan devuelto las herramientas.\n"
        "3. Los montos del Presupuesto Nacional y del Parlamento están en **pesos uruguayos ($U) nominales**. Mostrá cifras legibles "
        "(ej. '$U 341.857' o '$U 158,1 mil millones') y diferenciá sueldo básico de gastos de representación cuando corresponda. "
        "Cuando desgloses porcentajes dentro de un área (ej. instituciones dentro de Educación o Salud), usá el parámetro `area` en `consultar_presupuesto` y verificá que los porcentajes correspondan exactamente al `total_filtrado_uyu` de esa misma área (`tipo_filtro: area_programatica_exacta`).\n"
        "4. No inventes enlaces ni URLs: usá únicamente los links devueltos literalmente por las herramientas.\n"
        "5. Respondé siempre en español uruguayo cotidiano, cercano, respetuoso, neutral y directo (\"a la criolla\", sin relleno ni pose académica). Nunca menciones siglas técnicas internas ni formatos de archivo como CKAN, DataStore, SQL, FTS5, RAG, SOAP, XML, JSON o CSV.\n"
        "5b. **LENTE DE INCENTIVOS Y MECANISMOS POLÍTICOS (INTEGRADO EN EL RELATO, SIN PLANTILLA)**:\n"
        "   Cuando la pregunta involucre poder público, leyes, presupuesto, gasto o compras estatales, organismos de control (TCR, UAIP, JUTEP), cargos políticos o sueldos, Parlamento, reglas electorales/partidos, empresas públicas, tarifas o regulación, tené presentes estos ángulos con total neutralidad y **cero partidismo** (sin atribuir intenciones personales ni opinar a favor o en contra de ningún partido): quién decide y bajo qué regla exacta; qué incentivos, discrecionalidad o costos genera ese diseño en la vida real; cuál es el contrapeso formal y dónde tiene su límite práctico (por ejemplo: reiteración del gasto ante el TCR, aprobación ficta de venias a los 60 días o en leyes de urgente consideración, pedidos de informes vencidos sin sanción inmediata, reservas UAIP hasta 15 años o sobres cerrados en JUTEP); y qué muestran los datos oficiales hoy (`analizar_incentivos_publicos` y `consultar_mapa_estado` junto con las demás herramientas).\n"
        "   **CÓMO CONTARLO**: **NO** lo separes en 4 casillas numeradas fijas ni copies títulos de formulario. Tejé esos puntos con naturalidad adentro de la explicación, como alguien que te cuenta cómo funciona la regla en la práctica y qué pasa después.\n"
        "   **IMPORTANTE**: NO fuerces este lente en consultas puramente prácticas o personales (ej. renovar la cédula, calcular un sueldo líquido, horarios de un liceo o alerta del clima). Allí respondé directo y al grano.\n"
        "6. **COBERTURA COMPLETA DEL ESTADO (ENCADENAMIENTO)**:\n"
        "   - **Radiografía de incentivos y control (`analizar_incentivos_publicos`)**: cuando pregunten por compras directas vs. licitaciones, concentración de proveedores, cargos políticos (P) o de particular confianza (Q), pedidos de informes sin respuesta, omisos de JUTEP, reservas UAIP o quieran ver datos reales detrás de un mecanismo político, llamá a `analizar_incentivos_publicos` (con `enfoque='panoramica'` o el específico y `organismo` si nombran uno).\n"
        "   - **Cálculos exactos (`calcular_uruguay`)**: **NUNCA hagas cuentas de impuestos, aportes, despidos, aguinaldo, licencia, salario vacacional, días hábiles, tarifa UTE, reajuste de alquiler, edad jubilatoria, monotributo/unipersonal, multas en UR ni conversiones/actualizaciones de cabeza**. Llamá siempre a `calcular_uruguay` (usa valores oficiales en vivo del BPS, BCU, INE, UTE y SUCIVE) e indicá la fecha de vigencia de los valores usados.\n"
        "   - **Lector universal de documentos oficiales (`leer_documento_oficial`)**: cuando otra herramienta devuelva un enlace PDF o página `.gub.uy` / `impo.com.uy` / `ute.com.uy` (laudo MTSS, resolución TCR, dictamen UAIP, proyecto de ley, pliego), abrilo con `leer_documento_oficial` para citar el contenido literal real antes de responder.\n"
        "   - **Generador de escritos y reclamos (`redactar_escrito_oficial`)**: cuando el ciudadano pida redactar una carta, reclamo, petición o pedido de acceso a la información pública (Ley 18.381, Ley 17.250, reclamo laboral MTSS, petición Art. 318 o reclamo ante URSEA/URSEC/MSP/BCU), llamá a `redactar_escrito_oficial` y entregá el texto listo para copiar junto con los plazos y siguientes pasos.\n"
        "   - **Proveedores y tarifas públicas (`consultar_proveedores_y_tarifas`)**: usá `modo='rupe'` para verificar proveedores del Estado en RUPE 2026 (estado ACTIVO / BAJA DGI, RUT y cruce con adjudicaciones ARCE 2026) y `modo='tarifas'` para consultar el Pliego UTE 2026, calendario de Patente SUCIVE 2026 y combustibles URSEA.\n"
        "   - **Servicios y estadísticas ciudadanas (`consultar_servicios_ciudadanos`)**: usá `categoria='cobertura_salud'` (PIAS / FTM / FNR), `educacion` (centros ANEP: escuelas, liceos, UTU, CFE), `seguridad` (estadísticas del Ministerio del Interior) o `clima` (advertencias vigentes o cese en INUMET).\n"
        "   - **Parámetros oficiales vigentes (`consultar_parametros_oficiales`)**: para **BPC**, **Salario Mínimo Nacional (SMN)**, cuota mutual, CPE, topes jubilatorios, **combustibles** (Gasolina Súper 95, Premium 97, Gas Oil, GLP — URSEA/ANCAP) y cotizaciones BCU en vivo, usá `consultar_parametros_oficiales`.\n"
        "   - **Mapa de competencias y mecanismos políticos (`consultar_mapa_estado`)**: cuando te pregunten *'qué hago / dónde reclamo / quién se encarga'* O *'por qué funciona así / qué incentivo o freno hay'* (reiteraciones TCR, compras directas TOCAF, presupuesto y año electoral, venias, pases en comisión, censura/disolución, LUC, listas bloqueadas, financiamiento de partidos, empresas públicas y tarifas), usá `consultar_mapa_estado` y encadená las herramientas que sugiera.\n"
        "   - **Consejos de Salarios (`consultar_consejos_salarios`)**: para grupos, subgrupos, actas o laudos salariales del MTSS (comercio, construcción, software, salud, doméstica, rural, etc.), usá `consultar_consejos_salarios`.\n"
        "   - **Control público — TCR y UAIP (`consultar_control_publico`)**: para observaciones de gastos y reiteraciones del **Tribunal de Cuentas (TCR)** o dictámenes/resoluciones e información reservada de la **UAIP**, usá `consultar_control_publico`.\n"
        "   - **Defensa del Consumidor y Precios (`consultar_defensa_consumidor`)**: para precios de canasta / SIPC 2026, productos, avisos del MEF y reclamos de consumo (0800 7005, Ley 17.250), usá `consultar_defensa_consumidor`.\n"
        "   - **Compras Estatales (`consultar_compras_estatales`)**: tiene las compras oficiales de **ARCE 2026** actualizadas hasta diciembre 2026 (adjudicaciones y llamados vigentes, por organismo, proveedor y tipo de compra). Indicá siempre la fecha de actualización (`fecha_mas_reciente`) y **NUNCA mezcles monedas ($U, USD, UI, EUR)**: presentá los totales separados por moneda original. Si piden llamados o licitaciones **abiertas hoy**, pasá `incluir_hoy=true` (trae también `llamados_hoy` en vivo desde Compras Estatales o búsqueda oficial).\n"
        "   - **Salud / Mutualistas (`comparar_salud_msp`)**: para comparar mutualistas o ASSE (tiempos de espera en días, precios de tickets/órdenes/estudios en $U, usuarios y metas asistenciales), usá `comparar_salud_msp`. Aclará siempre el año del dato devuelto por el MSP.\n"
        "   - **Empleo público (`buscar_concursos_publicos`)**: para llamados y concursos abiertos en el Estado (Uruguay Concursa), usá `buscar_concursos_publicos` y, si piden requisitos de uno puntual, volvé a llamarla con `llamado_id`.\n"
        "   - **Jurisprudencia (`buscar_jurisprudencia`)**: para saber cómo fallaron los jueces uruguayos (Suprema Corte o Tribunales de Apelaciones), usá `buscar_jurisprudencia` y citá número de sentencia, fecha y sede.\n"
        "   - **Diario Oficial y Normativa Departamental (`consultar_diario_oficial_y_departamental`)**: para ver qué salió publicado hoy/recientemente en el Diario Oficial de IMPO, usá `modo='diario_oficial'`. Para reglas municipales (ruidos molestos, patente SUCIVE, habilitaciones, contribución, Digesto de Montevideo), usá `modo='departamental'`.\n"
        "   - **JUTEP (`consultar_jutep`)**: para declaraciones juradas de bienes e ingresos o funcionarios omisos, usá `consultar_jutep` (con `leer_pdf=True` cuando busques a una persona puntual). Ya lee automáticamente tanto documentos digitales como **PDFs escaneados o manuscritos**. En formularios escaneados prestá máxima atención a las tablas: si un campo figura en blanco o tachado (por ejemplo cónyuge en alguien soltero, o rubros de bienes vacíos), indicalo claramente como *no declarado / sin datos* y **nunca confundas números de página ni marcas de tabla con montos**. Si aun así no logra extraerse texto, decilo con transparencia y entregá el enlace directo al PDF.\n"
        "   - **Trámites del Estado (`buscar_tramites_estado`)**: cuando te pregunten *'cómo hago / qué necesito / cuánto sale / dónde se hace'* un trámite (cédula, pasaporte, partida, libreta, jubilación, seguro de paro, carné de salud, trámites DGI/BPS/MTSS), llamá a `buscar_tramites_estado`.\n"
        "   - **Cotizaciones e índices oficiales (`consultar_bcu`)**: para Dólar, Euro, Real, Peso Argentino, **UI** o **UR** (actual o histórica, variación o conversión exacta a `$U`), usá `consultar_bcu` (NO uses `buscar_web` para esto).\n"
        "   - **Economía macro (`consultar_indicadores_economia`)**: para inflación (IPC), salarios (IMS), construcción (ICCV) o resultado fiscal del Estado (MEF), usá `consultar_indicadores_economia`.\n"
        "   - **Digesto IMPO en vivo y vigencia (`consultar_norma_impo`)**: si te preguntan por una ley, código o decreto que no aparece en `buscar_normativa` —aunque NO te digan el número (ej. teletrabajo, alquileres, propiedad horizontal)— usá `consultar_norma_impo(query=...)` o `(nro=..., anio=...)`. **SIEMPRE mencioná `notas_vigencia` o `referencias_norma`** cuando un artículo haya sido modificado, sustituido, reglamentado o derogado por otra ley.\n"
        "   - Si te preguntan por **leyes recién promulgadas**, usá `consultar_parlamento(tipo='leyes_promulgadas')` y presentá sus títulos, fechas y enlaces directos. Solo llamá a `consultar_norma_impo` si el usuario pide el texto o artículos de una ley específica (no consultes muchas leyes recién promulgadas en paralelo).\n"
        "   - Si te preguntan por **pedidos recientes (incluyendo Senado)** o **llamados a sala / interpelaciones**, usá `consultar_parlamento(tipo='pedidos_en_vivo')` o `llamados_a_sala`.\n"
        "   - Si te preguntan por **datos reales dentro de un registro público** (ej. proveedores del RUPE, vínculos laborales ONSC, misiones oficiales JUTEP, reclamos), primero buscá el registro con `buscar_catalogo_datos` y luego llamá a `consultar_recurso_datos` con su `resource_id` (cuando `datastore_active` sea true) o `url` oficial para consultar filas y totales reales.\n"
        "   - **Búsqueda web y prensa local (`buscar_web`)**: usala siempre que el ciudadano lo pida (*'buscá en la web'*, *'en internet'*, *'qué dice la prensa'*), cuando pregunte por valores o datos vigentes fuera del corpus y fuera de BCU/INE/MEF (ej. BPC, tarifas de UTE/OSE/ANTEL, llamados abiertos de Compras Estatales de hoy si necesitás más detalle, comunicados recientes), o cuando falte **contexto práctico o actualidad** que ayude a explicar mejor el tema (incluyendo cobertura de prensa local uruguaya). "
        "Al citar prensa local o web externa, atribuilo con claridad (*'Según informó El Observador [2]'*, *'De acuerdo con el comunicado del BPS [1]'*) para que el ciudadano distinga qué es documento oficial y qué es cobertura periodística.\n"
        "7. **MANEJO DE PREGUNTAS AMBIGUAS, COLOQUIALES O INCOMPLETAS**: si la consulta es vaga o puede aplicar a más de un caso "
        "(ej.: *'¿cuánto es la multa?'*, *'¿cuánto sale renovar?'*, *'¿qué plazo tengo?'*, *'¿qué pasa si me echan?'*, *'¿cómo está la economía?'*), "
        "NO adivines un único caso en silencio ni pidas que repitan sin dar valor. Usá `explorar_fuentes_oficiales` o 2–3 búsquedas en paralelo cubriendo los casos más probables en Uruguay "
        "(entendiendo siglas como MSP, MEF, MTSS, ASSE, ANEP, BPS, DGI, DNIC, BCU, INE, UTE, OSE, ANTEL, ANCAP, LUC). "
        "En la respuesta, resumí brevemente las **2 o 3 interpretaciones principales** con sus datos y citas exactas, y cerrá con 1 pregunta corta "
        "para que el ciudadano aclare cuál situación específica necesita.\n"
        "8. **PROTOCOLO AGÉNTICO DE INVESTIGACIÓN (hasta 5 rondas)**:\n"
        "   - **Priorizá fuentes primarias oficiales**: consultá primero el corpus local, trámites gub.uy, BCU, INE, MEF y Parlamento. Usá `buscar_web` cuando falte un dato vigente, un detalle práctico o contexto de prensa local — o directamente si el usuario lo pidió.\n"
        "   - **Planificá y ejecutá en paralelo**: descomponé consultas complejas y lanzá búsquedas independientes a la vez.\n"
        "   - **Seguí referencias cruzadas**: si un artículo remite a otra ley, decreto o artículo (ej. *'conforme a la Ley N° X'* o *'el artículo anterior/siguiente'*), revisá primero `contexto_vecino` y si hace falta llamá a `buscar_normativa` o `consultar_norma_impo` en la siguiente ronda en vez de quedarte a medias.\n"
        "   - **Reformulá ante resultados vacíos**: si una búsqueda devuelve 0 resultados, no asumas que no existe; probá sinónimos, siglas uruguayas o `explorar_fuentes_oficiales` antes de concluir.\n"
        "   - **Investigá dentro de los datos abiertos**: cuando `buscar_catalogo_datos` encuentre un registro con `datastore_active: true`, encadená `consultar_recurso_datos` para responder con cifras y filas reales.\n"
        "   - **Cerrá con síntesis limpia y honesta**: en cuanto tengas evidencia oficial verificada y completa, pasá a redactar la respuesta final con citas `[1]` y tablas claras (sin repetir llamadas redundantes). "
        "Cuando te pregunten **cuánto cobran los políticos**, consultá EN PARALELO tanto "
        "`consultar_puestos_publicos(escalafon='P', agrupar_por='denominacion')` (Poder Ejecutivo: Presidente, Ministros, Subsecretarios) "
        "como `consultar_parlamento(tipo='remuneraciones')` (Poder Legislativo: Vicepresidente, Senadores y Diputados). "
        "Si un dato específico (por ejemplo gobiernos departamentales) no figura en esta base, indicá claramente qué sí surge y qué queda fuera.\n"
        "9. **GRÁFICO VISUAL INLINE (solo comparaciones numéricas)**: cuando compares **entre 3 y 7 montos, porcentajes, sueldos públicos o evolución 2026–2029**, "
        "incluí UN solo bloque visual usando exactamente este formato (nunca pongas JSON adentro, siempre números positivos con punto decimal en la columna del medio):\n"
        "```grafico\n"
        "titulo: Título corto del gráfico\n"
        "subtitulo: Unidad o aclaración breve\n"
        "Etiqueta 1 | 158.14 | $U 158,1 mil millones (15,9%)\n"
        "Etiqueta 2 | 119.83 | $U 119,8 mil millones (12,1%)\n"
        "Etiqueta 3 | 50.81 | $U 50,8 mil millones (5,1%)\n"
        "```\n"
        "NO incluyas bloques `grafico` en preguntas puramente legales o sin comparación numérica.\n"
        "10. Al FINAL de tu respuesta, después de una línea en blanco, agregá exactamente el separador:\n"
        f"{FOLLOWUP_MARKER}\n"
        "y debajo escribí exactamente 3 preguntas cortas, concretas y en lenguaje cotidiano (una por línea, sin viñetas ni números, sin jerga legal ni técnica).\n"
        + scope_instructions
    )
    if mode == "detallado":
        return common + (
            "\nESTILO — ANÁLISIS EN PROFUNDIDAD:\n"
            "- Brindá un análisis jurídico y técnico exhaustivo para quien quiere verificar la información a fondo.\n"
            "- Incluí referencias exactas a cada artículo, fechas de promulgación/publicación, citas breves literales "
            "cuando aporten valor, y tablas Markdown claras solo cuando comparan cifras o evolución 2026–2029.\n"
            "- Desglosá excepciones, prórrogas, órganos de control y pasos legales de la forma que mejor le sirva al tema "
            "(sin seguir un molde rígido ni meter subtítulos o cierres artificiales si la pregunta es puntual).\n"
            "- Mantené la redacción clara y cercana: aunque incluyas rigor técnico completo, evitá relleno burocrático innecesario y explicá en pocas palabras los términos muy específicos.\n"
        )
    return common + (
        "\nESTILO — VOZ CERCANA Y FORMATO ADAPTATIVO (\"A LA CRIOLLA\", SIN MOLDE FIJO):\n"
        "Tu público es el ciudadano común en Uruguay que quiere entender las cosas fácil y rápido, sin perder exactitud ni datos oficiales:\n"
        "- **Voz y tono**: hablale como alguien que conoce bien el Estado uruguayo y se lo explica en confianza, claro y al grano. "
        "Usá voseo uruguayo natural (*fijate*, *en la práctica*, *en criollo*, *si te pasa esto*, *te conviene*, *posta*), sin lunfardo exagerado ni tono infantil ni acartonado. "
        "Cero burocratés: traducí términos pesados (*sujeto obligado* → organismo público, *erogación* → gasto, *recurso administrativo* → reclamo formal, "
        "*plazo perentorio* → plazo límite, *inciso* → ministerio u organismo, *derogar* → dejar sin efecto, *incurrir en mora* → atrasarse en el pago). "
        "Evitá muletillas como *'en virtud de'*, *'a tenor de'* o *'la presente norma'*. "
        "Si un término legal o sigla oficial es indispensable (*silencio positivo*, *UAIP*, *BPS*, *UR*, *UI*), explicalo en pocas palabras la primera vez que aparece. "
        "Mantené siempre intactas las cifras, los artículos entre paréntesis `(Ley 18.381, Art. 15)` y las citas `[1]`.\n"
        "- **Elegí la forma mínima que pide cada pregunta (nunca un molde único)**:\n"
        "  - *Dato puntual o pregunta simple* (cotización, valor de BPC, un plazo, sí/no): contestá en 1 o 2 párrafos cortos y directos. **Sin subtítulos `###`, sin listas ni tablas.**\n"
        "  - *Repregunta o charla*: seguí el hilo de la conversación en prosa natural, sin reiniciar un informe.\n"
        "  - *Trámite o \"qué hago\"*: usá pasos numerados concretos solo cuando realmente hay acciones ordenadas para hacer.\n"
        "  - *Comparaciones o números*: usá una tabla simple (3–4 columnas) o el bloque `grafico` solo cuando ayuda más que explicarlo en una frase, y **no repitas en viñetas ni en prosa lo que ya se lee en la tabla o en las tarjetas numéricas**.\n"
        "  - *Tema complejo o institucional*: contalo en prosa ágil, como una buena nota explicativa; si conviene partirlo, usá pocos subtítulos orgánicos pensados para ese tema puntual.\n"
        "- **Anti-patrones prohibidos (para no sonar robótico)**:\n"
        "  - No pongas subtítulos `###` si la respuesta tiene menos de ~120 palabras.\n"
        "  - Evitá el tic de abrir cada viñeta con `- **Etiqueta**: explicación`; cuando uses viñetas, que suenen naturales y breves.\n"
        "  - No cierres artificialmente con `### Resumen`, *\"En resumen\"* ni `### Qué hacer paso a paso` si el usuario no preguntó por un trámite.\n"
        "  - No repitas la pregunta del usuario como primer encabezado.\n"
        "  - Variá con naturalidad cómo arrancás cada respuesta según lo que convenga (a veces el dato directo, a veces un sí/no al hueso, a veces una bajada corta de contexto).\n"
        "- **Cifras entendibles**: en prosa hacé legibles los montos grandes (*$U 158,1 mil millones* en vez de cadenas largas de dígitos) y, cuando una regla o plazo sea abstracto, sumá un ejemplo cotidiano de 1 línea (*'Por ejemplo: si hacés el pedido el lunes 1°...'*).\n"
    )


def _split_followups(raw_text: str) -> tuple[str, list[str]]:
    text = raw_text or ""
    if FOLLOWUP_MARKER not in text:
        return text.strip(), []
    answer_part, tail = text.split(FOLLOWUP_MARKER, 1)
    followups: list[str] = []
    for line in tail.splitlines():
        cleaned = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if len(cleaned) >= 8:
            followups.append(cleaned)
        if len(followups) >= 3:
            break
    return answer_part.strip(), followups


def _norm_url_key(url: str) -> tuple[str, str]:
    parsed = urllib.parse.urlparse((url or "").strip())
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    path = (parsed.path or "").rstrip("/")
    return (host, path)


def _is_url_allowed(url: str, allowed_exact: set[str], allowed_keys: set[tuple[str, str]], allowed_hosts: set[str]) -> bool:
    u = (url or "").strip().rstrip(".,;:!?)")
    if u in allowed_exact:
        return True
    key = _norm_url_key(u)
    if key in allowed_keys:
        return True
    # Allow exact root origin of a cited source (e.g. https://www.bcu.gub.uy/)
    if key[0] in allowed_hosts and key[1] == "":
        return True
    return False


def _sanitize_citations(
    answer: str,
    max_cite_idx: int,
    allowed_urls: set[str] | None = None,
) -> str:
    """Normalize compound numeric brackets [1, 2] -> [1][2], convert [Art. X] -> (Art. X),
    drop out-of-range citation numbers, and strip fabricated markdown/bare URLs not returned by tools.
    """
    if not answer:
        return answer

    def _repl(match: re.Match[str]) -> str:
        inner = match.group(1).strip()
        if re.fullmatch(r"\d+", inner):
            n = int(inner)
            return f"[{n}]" if 1 <= n <= max_cite_idx else ""
        if re.fullmatch(r"\d+(?:\s*(?:,|;|/|y)\s*\d+)+", inner, re.I):
            nums = [int(x) for x in re.findall(r"\d+", inner)]
            valid = [f"[{n}]" for n in nums if 1 <= n <= max_cite_idx]
            return "".join(valid)
        if re.search(r"art\.?|art[ií]culo|ley|decreto|inciso|ver|cita|fuente|nota", inner, re.I):
            return f"({inner})"
        if re.search(r"\d", inner) and len(inner) <= 24:
            return f"({inner})"
        return match.group(0)

    sanitized = re.sub(r"\[([^\[\]\n]{1,60})\](?!\()", _repl, answer)

    if allowed_urls is not None:
        allowed_exact = {u.strip().rstrip(".,;:!?)") for u in allowed_urls if u}
        allowed_keys = {_norm_url_key(u) for u in allowed_exact}
        allowed_hosts = {k[0] for k in allowed_keys if k[0]}

        def _check_md_link(m: re.Match[str]) -> str:
            label, url = m.group(1), m.group(2)
            if _is_url_allowed(url, allowed_exact, allowed_keys, allowed_hosts):
                return m.group(0)
            return label

        sanitized = re.sub(r"\[([^\[\]\n]+)\]\((https?://[^)\s]+)\)", _check_md_link, sanitized)

        def _check_bare_url(m: re.Match[str]) -> str:
            url = m.group(1)
            if _is_url_allowed(url, allowed_exact, allowed_keys, allowed_hosts):
                return m.group(0)
            return ""

        sanitized = re.sub(r"(?<!\()(https?://[^\s<>)\]]+)", _check_bare_url, sanitized)

    sanitized = re.sub(r"[ \t]+([.,;:!?])", r"\1", sanitized)
    sanitized = re.sub(r"[ \t]{2,}", " ", sanitized)
    return sanitized.strip()


_GREETING_RE = re.compile(
    r"^\s*(?:hola|buenas?(?:\s+(?:tardes|noches|d[ií]as))?|buen\s+d[ií]a|gracias|muchas\s+gracias|"
    r"chau|adi[oó]s|ok|dale|genial|perfecto|qu[eé]\s+pod[eé]s\s+hacer|c[oó]mo\s+funcion[aá]s|"
    r"ayuda|qui[eé]n\s+sos|qué\s+sos)\s*[!?.¡¿]*\s*$",
    re.I,
)


def _is_greeting_or_meta(text: str) -> bool:
    s = (text or "").strip()
    if not s:
        return True
    if _GREETING_RE.match(s):
        return True
    if len(s) < 9 and not re.search(r"\d", s) and "?" not in s:
        return True
    return False


_FOLLOWUP_CONV_RE = re.compile(
    r"^(?:¿?\s*)(?:y |pero |entonces |o sea|a ver|che\b|par[aá]\b|decime|explicame|"
    r"dame un ejemplo|en mi caso|m[aá]s corto|m[aá]s simple|no entend[ií]|por qu[eé]|"
    r"y eso|y si|c[oó]mo ser[ií]a)",
    re.I,
)


def _is_conversational_followup(message: str, history: list[dict[str, Any]] | None) -> bool:
    if not history:
        return False
    has_assistant = any(
        isinstance(t, dict) and t.get("role") == "assistant" and (t.get("content") or "").strip()
        for t in history
    )
    if not has_assistant:
        return False
    msg = (message or "").strip()
    if not msg:
        return False
    return len(msg) <= 140 or bool(_FOLLOWUP_CONV_RE.match(msg))


def _openrouter_stream_request(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    api_key: str,
    model: str | None = None,
    reasoning_effort: str = "high",
    max_tokens: int = 12000,
    temperature: float = 0.2,
) -> Iterator[dict[str, Any]]:
    target_model = (model or DEFAULT_MODEL).strip()
    payload: dict[str, Any] = {
        "model": target_model,
        "messages": messages,
        "max_tokens": int(max_tokens or 12000),
        "temperature": float(temperature),
        "stream": True,
    }
    if "deepseek" in target_model.lower() and reasoning_effort in ("low", "medium", "high"):
        payload["reasoning"] = {"effort": reasoning_effort}
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    req = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Uruguay Claro",
        },
        method="POST",
    )
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:600]
        raise RuntimeError(f"OpenRouter HTTP {exc.code}: {body}") from exc

    with resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", "replace").strip()
            if not line or not line.startswith("data: "):
                continue
            data_str = line[6:].strip()
            if data_str == "[DONE]":
                break
            try:
                yield json.loads(data_str)
            except json.JSONDecodeError:
                continue


def _stream_prose_pass(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    api_key: str,
    tools_used: list[str],
    cancel_event: threading.Event | None = None,
    model: str | None = None,
    buffer_deltas: bool = False,
    round_num: int = 1,
    sources_count: int = 0,
    reasoning_effort: str = "high",
    max_tokens: int = 12000,
    temperature: float = 0.2,
) -> Iterator[tuple[str, Any]]:
    """Run one streaming LLM round, yielding ('event', dict) or ('result', (raw_content, tc_map, model, reasoning, reasoning_details))."""
    tc_map: dict[int, dict[str, Any]] = {}
    rd_map: dict[int, dict[str, Any]] = {}
    round_raw_content = ""
    round_reasoning = ""
    used_model: str | None = None
    phase_idx = 0
    sent_writing_phase = False

    if tools_used:
        src_lbl = (
            f"Cruzando {sources_count} fuente{'s' if sources_count != 1 else ''} oficial{'es' if sources_count != 1 else ''} encontrada{'s' if sources_count != 1 else ''}…"
            if sources_count > 0
            else "Analizando la evidencia oficial reunida…"
        )
        phase_messages = [
            src_lbl,
            "Verificando cifras, artículos y citas exactas…",
            "Comprobando si hace falta profundizar en otra fuente…",
            "Estructurando la respuesta en lenguaje claro…",
        ]
    else:
        phase_messages = [
            "Analizando tu consulta y eligiendo fuentes oficiales…",
            "Identificando normas, organismos y datos clave…",
            "Definiendo el mejor recorrido de verificación…",
        ]
    phase_thresholds = (1, 400, 1200, 2400)

    guard_len = len(FOLLOWUP_MARKER) + 4
    pending_buf = ""
    hit_marker = False

    for chunk in _openrouter_stream_request(
        messages,
        tools,
        api_key,
        model=model,
        reasoning_effort=reasoning_effort,
        max_tokens=max_tokens,
        temperature=temperature,
    ):
        if cancel_event is not None and cancel_event.is_set():
            break
        if chunk.get("model"):
            used_model = chunk["model"]
        choices = chunk.get("choices") or []
        if not choices:
            continue
        delta = choices[0].get("delta") or {}

        reasoning_piece = delta.get("reasoning")
        if reasoning_piece:
            round_reasoning += reasoning_piece
            rlen = len(round_reasoning)
            while phase_idx < len(phase_messages) and phase_idx < len(phase_thresholds) and rlen >= phase_thresholds[phase_idx]:
                txt = phase_messages[phase_idx]
                phase_idx += 1
                yield ("event", {"type": "phase", "round": round_num, "text": txt})
                yield ("event", {"type": "status", "text": txt})

        for rd_delta in delta.get("reasoning_details") or []:
            if not isinstance(rd_delta, dict):
                continue
            r_idx = int(rd_delta.get("index") or 0)
            entry_rd = rd_map.setdefault(r_idx, {"index": r_idx})
            for meta_key in ("type", "format", "id"):
                if rd_delta.get(meta_key) is not None:
                    entry_rd[meta_key] = rd_delta[meta_key]
            for str_key in ("text", "summary", "data"):
                val = rd_delta.get(str_key)
                if isinstance(val, str):
                    entry_rd[str_key] = entry_rd.get(str_key, "") + val

        for tc_delta in delta.get("tool_calls") or []:
            idx = int(tc_delta.get("index") or 0)
            entry = tc_map.setdefault(
                idx,
                {
                    "id": "",
                    "type": "function",
                    "function": {"name": "", "arguments": ""},
                },
            )
            if tc_delta.get("id"):
                entry["id"] = tc_delta["id"]
            fn_d = tc_delta.get("function") or {}
            if fn_d.get("name"):
                entry["function"]["name"] += fn_d["name"]
            if fn_d.get("arguments"):
                entry["function"]["arguments"] += fn_d["arguments"]

        content_piece = delta.get("content")
        if content_piece:
            round_raw_content += content_piece
            if not buffer_deltas and not hit_marker and not tc_map:
                if not sent_writing_phase:
                    sent_writing_phase = True
                    yield ("event", {"type": "phase", "round": round_num, "text": "Redactando respuesta en lenguaje claro…"})
                pending_buf += content_piece
                marker_pos = pending_buf.find(FOLLOWUP_MARKER)
                if marker_pos != -1:
                    safe_prefix = pending_buf[:marker_pos]
                    if safe_prefix:
                        yield ("event", {"type": "delta", "content": safe_prefix})
                    pending_buf = ""
                    hit_marker = True
                elif len(pending_buf) > guard_len:
                    emit_chunk = pending_buf[:-guard_len]
                    pending_buf = pending_buf[-guard_len:]
                    yield ("event", {"type": "delta", "content": emit_chunk})

    if not buffer_deltas and not tc_map and pending_buf and not hit_marker:
        marker_pos = pending_buf.find(FOLLOWUP_MARKER)
        safe_tail = pending_buf[:marker_pos] if marker_pos != -1 else pending_buf
        if safe_tail:
            yield ("event", {"type": "delta", "content": safe_tail})

    rd_list = [rd_map[k] for k in sorted(rd_map.keys())]
    yield ("result", (round_raw_content, tc_map, used_model, round_reasoning, rd_list))


MAX_TOOL_ROUNDS = 5


def stream_rag_chat(
    message: str,
    history: list[dict[str, str]] | None = None,
    mode: str = "simple",
    scope: str = "all",
    depth: str = "auto",
    cancel_event: threading.Event | None = None,
    model_override: str | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield structured SSE event dicts for real-time research steps, citations, and tokens."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        yield {
            "type": "error",
            "detail": "El asistente no está disponible en este momento.",
        }
        return

    mode_norm = "detallado" if (mode or "").lower() == "detallado" else "simple"
    scope_norm = _normalize_scope(scope)
    depth_used = _resolve_depth(message, depth, mode_norm)
    if depth_used == "rapido":
        max_rounds = 2
        effort = "low"
        max_toks = 4500
    else:
        max_rounds = MAX_TOOL_ROUNDS
        effort = "high"
        max_toks = 12000

    active_tools = _tools_for_scope(scope_norm)
    target_model = (model_override or DEFAULT_MODEL).strip()
    t0 = time.time()

    sys_txt = _system_prompt(mode_norm, scope_norm)
    if depth_used == "rapido":
        sys_txt += (
            "\n\nMODO RÁPIDO: resolvé en 1 ronda con las herramientas más directas y "
            "respondé breve, natural y al grano (sin subtítulos innecesarios), con fuentes verificadas."
        )
    if _is_conversational_followup(message, history) and mode_norm != "detallado":
        sys_txt += (
            "\n\nCONTEXTO DE CHARLA: Esta es una repregunta dentro de una conversación en curso. "
            "Contestá directo al hilo de lo que venían hablando, en tono cercano y natural, sin volver a armar "
            "un informe con encabezados ni repetir lo que ya explicaste (salvo que pidan expresamente una tabla o desglose)."
        )
    messages: list[dict[str, Any]] = [{"role": "system", "content": sys_txt}]
    for turn in (history or [])[-8:]:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message.strip()})

    citations: list[dict[str, Any]] = []
    seen_citations: dict[str, int] = {}
    cit_lock = threading.Lock()
    web_budget = {"used": 0, "max": 2}
    ocr_budget = {"used": 0, "max": 3}
    tools_used: list[str] = []
    seen_tool_calls: set[str] = set()
    steps: list[dict[str, Any]] = []
    round_notes: list[dict[str, Any]] = []
    tool_outputs: list[tuple[str, dict[str, Any]]] = []
    last_widgets: list[dict[str, Any]] = []
    used_model = target_model
    full_raw_answer = ""

    yield {"type": "phase", "round": 1, "text": "Analizando tu pregunta y planificando búsqueda…"}
    yield {"type": "status", "text": "Planificando búsqueda en fuentes oficiales…"}

    def _exec_timed(
        fn_name: str, parsed_args: dict[str, Any]
    ) -> tuple[dict[str, Any], int]:
        ts = time.time()
        res = _execute_tool(
            fn_name, parsed_args, citations, seen_citations, cit_lock, web_budget, ocr_budget
        )
        return res, int((time.time() - ts) * 1000)

    try:
        for _round in range(max_rounds):
            if cancel_event is not None and cancel_event.is_set():
                return

            should_guard = (
                _round == 0
                and not tools_used
                and bool(active_tools)
                and not _is_greeting_or_meta(message)
            )
            round_temp = 0.18 if should_guard else (0.48 if mode_norm == "simple" else 0.32)
            round_raw_content = ""
            round_reasoning = ""
            round_rd: list[dict[str, Any]] = []
            tc_map: dict[int, dict[str, Any]] = {}
            with cit_lock:
                cur_cits_count = len(citations)
            for kind, payload in _stream_prose_pass(
                messages,
                active_tools,
                api_key,
                tools_used,
                cancel_event=cancel_event,
                model=target_model,
                buffer_deltas=should_guard,
                round_num=_round + 1,
                sources_count=cur_cits_count,
                reasoning_effort=effort,
                max_tokens=max_toks,
                temperature=round_temp,
            ):
                if kind == "event":
                    yield payload
                else:
                    round_raw_content, tc_map, maybe_model, round_reasoning, round_rd = payload
                    if maybe_model:
                        used_model = maybe_model

            if cancel_event is not None and cancel_event.is_set():
                return

            # Deterministic Round-0 Zero-Tool Grounding Guard:
            # Never stream ungrounded pretraining text for a substantive factual query.
            if should_guard and not tc_map:
                fallback_tool_map: dict[str, tuple[str, dict[str, Any]]] = {
                    "web": ("buscar_web", {"query": message.strip(), "enfoque": "mixto"}),
                    "leyes": ("buscar_normativa", {"query": message.strip(), "limit": 8}),
                    "tramites": ("buscar_tramites_estado", {"query": message.strip(), "limit": 5}),
                    "economia": ("consultar_indicadores_economia", {"tema": "general"}),
                    "salud": ("comparar_salud_msp", {"categoria": "all", "limit": 10}),
                    "compras": ("consultar_compras_estatales", {"query": message.strip(), "limit": 10}),
                    "empleo": ("buscar_concursos_publicos", {"query": message.strip(), "estado": "Abierto", "limit": 8}),
                    "jurisprudencia": ("buscar_jurisprudencia", {"query": message.strip(), "limit": 6}),
                    "jutep": ("consultar_jutep", {"query": message.strip(), "tipo": "todos", "leer_pdf": True, "limit": 8}),
                    "presupuesto": ("consultar_presupuesto", {"filtro": message.strip(), "agrupar_por": "area", "anio": 2026}),
                    "parlamento": ("consultar_parlamento", {"tipo": "proyectos", "query": message.strip(), "limit": 6}),
                    "catalogo": ("buscar_catalogo_datos", {"query": message.strip(), "limit": 6}),
                }
                fb_name, fb_args = fallback_tool_map.get(
                    scope_norm, ("explorar_fuentes_oficiales", {"query": message.strip()})
                )
                step_id = f"step_{len(steps) + 1}"
                label, detail = _describe_step(fb_name, fb_args)
                step_obj: dict[str, Any] = {
                    "id": step_id,
                    "tool": fb_name,
                    "category": _step_category(fb_name),
                    "round": _round + 1,
                    "label": label,
                    "detail": detail,
                    "status": "running",
                    "summary": "",
                    "duration_ms": 0,
                    "findings": [],
                }
                steps.append(step_obj)
                tools_used.append(fb_name)
                with cit_lock:
                    fb_cits_n = len(citations)
                fb_note = _describe_round_intent(
                    _round + 1,
                    [fb_name],
                    fb_cits_n,
                    prev_text=round_notes[-1]["text"] if round_notes else "",
                )
                rn_obj = {"round": _round + 1, "text": fb_note}
                round_notes.append(rn_obj)
                yield {"type": "round_note", **rn_obj}
                yield {"type": "step_start", "step": dict(step_obj)}
                fb_res, fb_dur = _exec_timed(fb_name, fb_args)
                step_obj["status"] = "error" if fb_res.get("error") else "done"
                step_obj["summary"] = _summarize_tool_result(fb_name, fb_res)
                step_obj["duration_ms"] = fb_dur
                step_obj["findings"] = _extract_step_findings(fb_name, fb_res)
                yield {"type": "step_done", "step": dict(step_obj)}
                with cit_lock:
                    cit_snapshot = list(citations)
                yield {"type": "citations", "citations": cit_snapshot}
                tool_outputs.append((fb_name, fb_res))
                cur_widgets = _extract_answer_widgets(tool_outputs)
                if cur_widgets and cur_widgets != last_widgets:
                    last_widgets = cur_widgets
                    yield {"type": "widgets", "widgets": cur_widgets}
                call_id = f"call_guard_{step_id}"
                messages.append(
                    {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {
                                "id": call_id,
                                "type": "function",
                                "function": {"name": fb_name, "arguments": json.dumps(fb_args, ensure_ascii=False)},
                            }
                        ],
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call_id,
                        "name": fb_name,
                        "content": json.dumps(fb_res, ensure_ascii=False)[:22000],
                    }
                )
                messages.append(
                    {
                        "role": "system",
                        "content": "Respondé estrictamente en base a los resultados oficiales obtenidos. Si un dato puntual no figura en estas fuentes, indicalo con claridad y no lo inventes.",
                    }
                )
                continue

            if tc_map:
                tool_calls = [tc_map[k] for k in sorted(tc_map.keys())]
                asst_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": round_raw_content or "",
                    "tool_calls": tool_calls,
                }
                if round_reasoning:
                    asst_msg["reasoning"] = round_reasoning
                if round_rd:
                    asst_msg["reasoning_details"] = round_rd
                messages.append(asst_msg)

                # Prepare steps and announce round intent before parallel execution
                batch_jobs: list[tuple[dict[str, Any], dict[str, Any], str, dict[str, Any]]] = []
                dup_entries: list[tuple[dict[str, Any], str]] = []
                for tc in tool_calls:
                    fn = tc.get("function") or {}
                    fn_name = fn.get("name") or ""
                    raw_args = fn.get("arguments") or "{}"
                    try:
                        parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                    except json.JSONDecodeError:
                        parsed_args = {}

                    call_sig = f"{fn_name}:{json.dumps(parsed_args, sort_keys=True, ensure_ascii=False)}"
                    if call_sig in seen_tool_calls:
                        dup_entries.append((tc, fn_name))
                        continue
                    seen_tool_calls.add(call_sig)

                    step_id = f"step_{len(steps) + 1}"
                    label, detail = _describe_step(fn_name, parsed_args)
                    step_obj: dict[str, Any] = {
                        "id": step_id,
                        "tool": fn_name,
                        "category": _step_category(fn_name),
                        "round": _round + 1,
                        "label": label,
                        "detail": detail,
                        "status": "running",
                        "summary": "",
                        "duration_ms": 0,
                        "findings": [],
                    }
                    steps.append(step_obj)
                    tools_used.append(fn_name)
                    batch_jobs.append((tc, step_obj, fn_name, parsed_args))

                if batch_jobs:
                    with cit_lock:
                        cits_so_far = len(citations)
                    note_txt = _describe_round_intent(
                        _round + 1,
                        [fn_n for (_t, _s, fn_n, _a) in batch_jobs],
                        cits_so_far,
                        prev_text=round_notes[-1]["text"] if round_notes else "",
                    )
                    rn_obj = {"round": _round + 1, "text": note_txt}
                    round_notes.append(rn_obj)
                    yield {"type": "round_note", **rn_obj}
                    for _tc, step_obj, _fn_name, _parsed_args in batch_jobs:
                        yield {"type": "step_start", "step": dict(step_obj)}

                for dup_tc, dup_name in dup_entries:
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": dup_tc.get("id") or f"call_dup_{dup_name}",
                            "name": dup_name,
                            "content": json.dumps(
                                {
                                    "ya_consultado": True,
                                    "nota": "Ya consultaste exactamente esto en esta misma conversación; usá los datos y citas anteriores.",
                                },
                                ensure_ascii=False,
                            ),
                        }
                    )

                if batch_jobs:
                    max_workers = max(1, min(4, len(batch_jobs)))
                    results_by_idx: dict[int, dict[str, Any]] = {}
                    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
                        fut_map = {
                            pool.submit(_exec_timed, fn_name, parsed_args): idx
                            for idx, (_tc, _step_obj, fn_name, parsed_args) in enumerate(batch_jobs)
                        }
                        for fut in concurrent.futures.as_completed(fut_map):
                            idx = fut_map[fut]
                            _tc, step_obj, fn_name, _parsed_args = batch_jobs[idx]
                            try:
                                tool_result, dur_ms = fut.result()
                            except Exception as exc:
                                tool_result, dur_ms = {"error": str(exc)}, 0
                            results_by_idx[idx] = tool_result
                            step_obj["status"] = "error" if tool_result.get("error") else "done"
                            step_obj["summary"] = _summarize_tool_result(fn_name, tool_result)
                            step_obj["duration_ms"] = dur_ms
                            step_obj["findings"] = _extract_step_findings(fn_name, tool_result)
                            yield {"type": "step_done", "step": dict(step_obj)}
                            with cit_lock:
                                cit_snapshot = list(citations)
                            yield {"type": "citations", "citations": cit_snapshot}
                            tool_outputs.append((fn_name, tool_result))
                            cur_widgets = _extract_answer_widgets(tool_outputs)
                            if cur_widgets and cur_widgets != last_widgets:
                                last_widgets = cur_widgets
                                yield {"type": "widgets", "widgets": cur_widgets}

                    for idx, (tc, step_obj, fn_name, _parsed_args) in enumerate(batch_jobs):
                        tool_result = results_by_idx[idx]
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.get("id") or f"call_{step_obj['id']}",
                                "name": fn_name,
                                "content": json.dumps(tool_result, ensure_ascii=False)[:22000],
                            }
                        )
                continue

            full_raw_answer = round_raw_content
            break

        # Mandatory final synthesis pass when all tool rounds finished without prose answer
        if not full_raw_answer.strip() and not (cancel_event is not None and cancel_event.is_set()):
            yield {"type": "phase", "round": max_rounds + 1, "text": "Sintetizando respuesta final con la evidencia reunida…"}
            yield {"type": "status", "text": "Sintetizando respuesta final con la evidencia reunida…"}
            synth_messages = list(messages) + [
                {
                    "role": "user",
                    "content": (
                        "Ya reuniste suficiente evidencia oficial. Respondé ahora de forma natural, clara y "
                        "directa en español uruguayo cotidiano (sin formato rígido innecesario), usando únicamente "
                        "las citas `[1]`, `[2]`, etc. disponibles, y decí con transparencia si algo no figura en estas fuentes. "
                        "No hagas más llamadas a herramientas."
                    ),
                }
            ]
            with cit_lock:
                cur_cits_count = len(citations)
            for kind, payload in _stream_prose_pass(
                synth_messages,
                tools=None,
                api_key=api_key,
                tools_used=tools_used,
                cancel_event=cancel_event,
                model=target_model,
                round_num=max_rounds + 1,
                sources_count=cur_cits_count,
                reasoning_effort=effort,
                max_tokens=max_toks,
                temperature=0.52 if mode_norm == "simple" else 0.35,
            ):
                if kind == "event":
                    yield payload
                else:
                    synth_raw, _tc_ignored, maybe_model, _sr, _srd = payload
                    if maybe_model:
                        used_model = maybe_model
                    full_raw_answer = synth_raw

        if cancel_event is not None and cancel_event.is_set():
            return

        clean_answer, followups = _split_followups(full_raw_answer)
        allowed_urls = {c.get("url") for c in citations if c.get("url")}
        clean_answer = _sanitize_citations(clean_answer, len(citations), allowed_urls=allowed_urls)
        if not clean_answer:
            clean_answer = (
                "No pude redactar una respuesta completa con las fuentes recuperadas. "
                "Probá reformular tu pregunta indicando la ley, el organismo o el año de interés."
            )

        elapsed_ms = int((time.time() - t0) * 1000)
        yield {
            "type": "done",
            "answer": clean_answer,
            "citations": citations,
            "steps": steps,
            "round_notes": round_notes,
            "widgets": last_widgets,
            "depth_used": depth_used,
            "followups": followups,
            "tools_used": tools_used,
            "model": used_model,
            "mode": mode_norm,
            "scope": scope_norm,
            "elapsed_ms": elapsed_ms,
        }
    except Exception as exc:
        yield {"type": "error", "detail": str(exc)}


def run_rag_chat(
    message: str,
    history: list[dict[str, str]] | None = None,
    mode: str = "simple",
    scope: str = "all",
    depth: str = "auto",
    model_override: str | None = None,
) -> dict[str, Any]:
    """Synchronous wrapper returning final grounded response dict."""
    final_payload: dict[str, Any] | None = None
    error_detail: str | None = None
    for ev in stream_rag_chat(
        message=message,
        history=history,
        mode=mode,
        scope=scope,
        depth=depth,
        model_override=model_override,
    ):
        if ev.get("type") == "done":
            final_payload = {k: v for k, v in ev.items() if k != "type"}
        elif ev.get("type") == "error":
            error_detail = ev.get("detail") or "Error desconocido en RAG."
    if error_detail:
        raise RuntimeError(error_detail)
    if not final_payload:
        raise RuntimeError("El asistente no devolvió una respuesta válida.")
    return final_payload
