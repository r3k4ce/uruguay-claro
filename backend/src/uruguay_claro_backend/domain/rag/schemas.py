"""RAG tool schemas, scope filters, and system prompt builder."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import cast

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = os.environ.get("OPENROUTER_MODEL", "deepseek/deepseek-v4.1-flash-1214")
USER_AGENT = "Mozilla/5.0 (compatible; UruguayClaro/4.0; +civic-open-data)"
FOLLOWUP_MARKER = "---PREGUNTAS---"

TOOLS_SCHEMA: list[dict[str, object]] = [
    {
        "type": "function",
        "function": {
            "name": "explorar_fuentes_oficiales",
            "description": (
                "Búsqueda panorámica en paralelo sobre TODAS las fuentes oficiales a la vez "
                "(leyes IMPO híbrido, presupuesto 2026, pedidos de informes y proyectos del"
                " Parlamento). "
                "Usala como primer paso cuando la pregunta ciudadana sea ambigua, amplia o "
                "pueda tocar "
                "más de un área (ej.: '¿cuánto es la multa?', '¿qué pasa con la "
                "seguridad?', '¿qué plazo tengo?')."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Tema o pregunta corta en español (acepta siglas uruguayas como "
                            "MSP, MEF, ASSE, BPS, LUC)."
                        ),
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
                "Usa búsqueda híbrida (palabras clave BM25 + embeddings semánticos "
                "vectoriales) para encontrar "
                "artículos exactos dentro de la Constitución de la República y las leyes uruguayas "
                "ya indexadas desde IMPO — funciona tanto con términos jurídicos exactos "
                "como con descripciones "
                "cotidianas del ciudadano (por ejemplo: 18381 Acceso a la Información "
                "Pública, 18331 Datos Personales, "
                "17250 Defensa del Consumidor, 19823 Ética Pública, 17060 JUTEP, 19580 "
                "Violencia de Género, "
                "18191 Tránsito, 14219 Alquileres, 19210 Inclusión Financiera, 18566 "
                "Negociación Colectiva, "
                "19889 LUC, 20446 Presupuesto Nacional 2025-2029, 20130 Reforma Previsional, "
                "y leyes laborales clave: 12590 Licencia Anual, 12840 Aguinaldo, "
                "10489/10570 Despido, "
                "15996 Horas Extras, 16101 Salario Vacacional, 18345 Licencias Especiales, "
                "18065 Trabajo Doméstico, 18561 Acoso Sexual Laboral, 5350 8 Horas, 18091 "
                "Prescripción Laboral)."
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
                "Ejecuta consultas SQL exactas sobre el Presupuesto Nacional de Uruguay "
                "2025-2029 (MEF/CGN). "
                "Permite consultar gastos (2026-2029) o recursos/ingresos proyectados "
                "(2025-2029), agrupando "
                "por área programática, institución, tipo de gasto, programa o clase de ingreso."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "area": {
                        "type": "string",
                        "description": (
                            "Área programática exacta para desglosar por institución o "
                            "programa sin mezclar otras áreas (ej: 'Educación', 'Salud', "
                            "'Vivienda', 'Seguridad Pública')."
                        ),
                    },
                    "filtro": {
                        "type": "string",
                        "description": (
                            "Texto para filtrar (ej: 'Educación', 'Salud', 'ASSE', 'ANEP', "
                            "'Interior', 'IVA'). Vacío para ver todo."
                        ),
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
                        "description": (
                            "Año a consultar: 2026, 2027, 2028 o 2029 (y 2025 para recursos)."
                        ),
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
                "Consulta exacta sobre puestos de trabajo y salarios mensuales brutos en $U"
                " de la Administración Central "
                "y organismos del Presupuesto Nacional 2025 (`importe_mensual_uyu` y "
                "`promedio_por_puesto_uyu`). "
                "Incluye cargos políticos (Escalafón 'P': Presidente de la República, "
                "Ministros de Estado, Subsecretarios, "
                "Director de OPP) y de particular confianza (Escalafón 'Q'). "
                "Tip: para saber cuánto cobran cargos políticos, usá escalafon='P' o 'Q' "
                "con agrupar_por='denominacion'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filtro": {
                        "type": "string",
                        "description": (
                            "Texto opcional para filtrar por organismo, unidad ejecutora, "
                            "programa o cargo."
                        ),
                    },
                    "escalafon": {
                        "type": "string",
                        "description": (
                            "Código exacto de escalafón opcional: 'P' (políticos), 'Q' "
                            "(particular confianza), 'A' (profesional), 'L' (policial), 'K' "
                            "(militar), etc."
                        ),
                    },
                    "agrupar_por": {
                        "type": "string",
                        "enum": [
                            "institucion",
                            "ue",
                            "programa",
                            "escalafon",
                            "regimen",
                            "denominacion",
                        ],
                        "description": (
                            "Campo para agrupar los puestos (por defecto 'institucion'; usá "
                            "'denominacion' para ver sueldos por cargo)."
                        ),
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
                "Busca en vivo en el Catálogo Nacional de Datos Abiertos de Uruguay "
                "(catalogodatos.gub.uy) "
                "más de 2.700 conjuntos de datos publicados por organismos públicos (ARCE, "
                "UAIP, JUTEP, OSE, "
                "Intendencia de Montevideo, SENACLAFT, BCU, INE, etc.)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Tema o institución a buscar (ej: 'proveedores RUPE', "
                            "'declaraciones juradas', 'reclamos')."
                        ),
                    },
                    "solo_transparencia": {
                        "type": "boolean",
                        "description": (
                            "Si es true, restringe la búsqueda a la categoría Transparencia."
                        ),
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
                "Busca y consulta EN VIVO cualquier ley, código, decreto o la Constitución "
                "de Uruguay directamente en IMPO "
                "(impo.com.uy) aunque NO esté en las 36 normas locales. Acepta número y año"
                " (`nro`, `anio`) o simplemente el "
                "tema/nombre (`query`, ej: 'teletrabajo', 'alquileres', 'defensa del "
                "consumidor', 'propiedad horizontal'). "
                "Siempre devuelve las **notas de vigencia, reformas y derogaciones** "
                "(`notas_vigencia` y `referencias_norma`)."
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
                        "description": (
                            "Opcional: número de la norma sin puntos (ej: '19978', '17250', '150')."
                        ),
                    },
                    "anio": {
                        "type": "integer",
                        "description": (
                            "Opcional: año de la norma de 4 dígitos (ej: 2021, 2000, 2012)."
                        ),
                    },
                    "articulo": {
                        "type": "string",
                        "description": (
                            "Opcional: número de artículo exacto a leer (ej: '5', '15')."
                        ),
                    },
                    "query": {
                        "type": "string",
                        "description": (
                            "Tema o nombre de la ley si no conocés el número, o término para "
                            "filtrar los artículos más relevantes."
                        ),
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
                "(por ejemplo RUPE proveedores del Estado, vínculos laborales ONSC, "
                "misiones oficiales JUTEP, "
                "asistencias del Senado o reclamos). Usala después de "
                "`buscar_catalogo_datos` pasando el "
                "`resource_id` de un recurso con `datastore_active: true` (o `url` oficial "
                "para archivos chicos)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "resource_id": {
                        "type": "string",
                        "description": (
                            "ID del recurso devuelto por `buscar_catalogo_datos` cuando "
                            "`datastore_active` es true."
                        ),
                    },
                    "url": {
                        "type": "string",
                        "description": (
                            "Opcional: URL oficial directa (.gub.uy o catalogodatos.gub.uy) "
                            "para leer archivos CSV/JSON chicos (<= 2 MB) si no tiene "
                            "datastore_active."
                        ),
                    },
                    "q": {
                        "type": "string",
                        "description": (
                            "Texto a buscar dentro de las filas (ej: nombre de empresa, "
                            "departamento, organismo)."
                        ),
                    },
                    "filters": {
                        "type": "object",
                        "description": (
                            "Opcional: diccionario columna -> valor exacto (ej: "
                            "{'departamento_prov': 'MONTEVIDEO'})."
                        ),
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
                "Consulta datos abiertos oficiales del **Parlamento del Uruguay** (Poder "
                "Legislativo): "
                "remuneraciones nominales de Vicepresidente, Senadores, Diputados y "
                "funcionarios (`tipo='remuneraciones'`), "
                "proyectos de ley y resolución ingresados recientes (`tipo='proyectos'`, "
                "Legislatura 50), "
                "leyes promulgadas recientes con enlace directo a IMPO "
                "(`tipo='leyes_promulgadas'`), "
                "pedidos de informes recientes en vivo de AMBAS cámaras Senado y Diputados "
                "(`tipo='pedidos_en_vivo'`), "
                "llamados a sala / interpelaciones ministeriales recientes "
                "(`tipo='llamados_a_sala'`), "
                "búsqueda histórica sobre 2.858 pedidos de informes de Diputados con PDFs "
                "(`tipo='pedidos_informes'`), "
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
                        "description": (
                            "Texto o palabras clave para buscar (ej: 'salud', 'licencias', "
                            "'Senador')."
                        ),
                    },
                    "organismo": {
                        "type": "string",
                        "description": (
                            "Para pedidos_informes: organismo destinatario (ej: 'MSP', 'MEF',"
                            " 'ASSE')."
                        ),
                    },
                    "autor": {
                        "type": "string",
                        "description": (
                            "Para pedidos_informes: nombre o apellido del legislador autor."
                        ),
                    },
                    "camara": {
                        "type": "string",
                        "description": "Opcional: 'senado', 'diputados', 'asamblea' o 'All'.",
                    },
                    "partido": {
                        "type": "string",
                        "description": (
                            "Para diputados: partido político (ej: 'Frente Amplio', "
                            "'Nacional', 'Colorado')."
                        ),
                    },
                    "departamento": {
                        "type": "string",
                        "description": (
                            "Para diputados: departamento (ej: 'Montevideo', 'Canelones', "
                            "'Maldonado')."
                        ),
                    },
                    "asunto": {
                        "type": "string",
                        "description": (
                            "Para proyectos: número de asunto parlamentario opcional (ej: "
                            "'176494')."
                        ),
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
                "Busca información actualizada en la web de Uruguay (sitios oficiales "
                ".gub.uy, entes públicos y prensa local). "
                "Usala cuando el ciudadano lo pida explícitamente (ej. 'buscá en la web', "
                "'qué dice la prensa'), "
                "o cuando falte un dato vigente o contexto práctico que no esté en el "
                "corpus oficial "
                "(ej. valor actual de BPC/UR/UI, tarifas de UTE/OSE/ANTEL, trámites "
                "departamentales, comunicados recientes "
                "de BPS/DGI/MTSS, o cobertura de prensa local que aclare el estado real de "
                "una ley o noticia)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Consulta corta y clara en español (ej: 'valor BPC 2026 Uruguay "
                            "BPS', 'Parlamento cierre año legislativo diciembre 2026')."
                        ),
                    },
                    "enfoque": {
                        "type": "string",
                        "enum": ["mixto", "oficial", "prensa"],
                        "description": (
                            "'mixto' (por defecto: combina sitios oficiales y prensa local), "
                            "'oficial' (solo Estado y entes públicos) o 'prensa' (solo medios"
                            " de prensa local uruguaya)."
                        ),
                    },
                    "max_results": {
                        "type": "integer",
                        "description": (
                            "Cantidad máxima de resultados (entre 3 y 6, por defecto 5)."
                        ),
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
                "Búsqueda híbrida (palabras clave + semántica) sobre los ~2.000 trámites y "
                "servicios oficiales "
                "del Estado uruguayo (gub.uy / AGESIC). Devuelve qué es el trámite, "
                "requisitos exactos, "
                "costos, canales de atención, enlace directo para hacerlo en línea y "
                "organismo responsable "
                "(ej.: renovar cédula, pasaporte, partidas, jubilación BPS, carné de salud,"
                " libreta, trámites DGI/MTSS)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Nombre o descripción del trámite en español (ej: 'renovar cédula"
                            " de identidad', 'partida de nacimiento', 'seguro de paro')."
                        ),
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
                "Consulta cotizaciones OFICIALES en vivo e históricas directamente en el "
                "Banco Central del Uruguay (BCU): "
                "Dólar USA (billete e interbancario), Euro, Real brasileño, Peso argentino, "
                "Unidad Indexada (UI) y Unidad Reajustable (UR). "
                "Calcula variación porcentual entre dos fechas y conversión exacta a pesos "
                "uruguayos ($U) si indicás monto y moneda_origen."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "monedas": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Lista opcional de monedas/índices: 'USD', 'EUR', 'BRL', 'ARS', "
                            "'UI', 'UR', 'USD_INTERBANCARIO' o 'todas'."
                        ),
                    },
                    "fecha_desde": {
                        "type": "string",
                        "description": (
                            "Opcional: fecha inicial YYYY-MM-DD (vacío = último cierre oficial)."
                        ),
                    },
                    "fecha_hasta": {
                        "type": "string",
                        "description": "Opcional: fecha final YYYY-MM-DD.",
                    },
                    "monto": {
                        "type": "number",
                        "description": (
                            "Opcional: monto numérico a convertir a pesos uruguayos ($U) con "
                            "exactitud."
                        ),
                    },
                    "moneda_origen": {
                        "type": "string",
                        "description": (
                            "Opcional: moneda o unidad del monto ('UI', 'UR', 'USD', 'EUR', "
                            "'BRL', 'ARS')."
                        ),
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
                "(inflación / IPC 12 meses, Índice Medio de Salarios IMS, costo de la "
                "construcción ICCV, etc.), "
                "el MEF (resultado fiscal del sector público en % del PIB) y el cierre "
                "diario del BCU."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tema": {
                        "type": "string",
                        "enum": ["general", "inflacion", "salarios", "fiscal", "cotizaciones"],
                        "description": (
                            "Enfoque del indicador económico solicitado (por defecto 'general')."
                        ),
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
                "Consulta las compras oficiales del Estado uruguayo 2026 (ARCE, actualizado"
                " hasta diciembre 2026): "
                "adjudicaciones (qué compró cada organismo, qué empresa ganó, monto y "
                "moneda original: $U, USD, UI, etc., "
                "nunca mezclando monedas) y llamados vigentes. Usala para rankings por "
                "organismo, proveedor o tipo de compra, "
                "compras recientes o búsquedas puntuales. Si piden llamados o licitaciones "
                "ABIERTAS de hoy, pasá `incluir_hoy=true`."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Texto o producto/servicio a buscar (ej: 'ambulancias', "
                            "'medicamentos', 'software')."
                        ),
                    },
                    "organismo": {
                        "type": "string",
                        "description": (
                            "Organismo comprador (acepta siglas: ASSE, MTOP, UTE, ANEP, MSP, "
                            "Interior, BSE)."
                        ),
                    },
                    "proveedor": {
                        "type": "string",
                        "description": "Nombre o RUT de empresa proveedora.",
                    },
                    "tipo_compra": {
                        "type": "string",
                        "description": (
                            "Tipo de procedimiento (ej: 'Licitación Pública', 'Licitación "
                            "Abreviada', 'Compra Directa')."
                        ),
                    },
                    "estado": {
                        "type": "string",
                        "enum": ["adjudicada", "vigente"],
                        "description": (
                            "Filtrar por 'adjudicada' (compras cerradas con proveedor/monto) "
                            "o 'vigente' (llamados abiertos recientes)."
                        ),
                    },
                    "incluir_hoy": {
                        "type": "boolean",
                        "description": (
                            "Si es true, además busca llamados y licitaciones abiertas de hoy"
                            " directamente en Compras Estatales."
                        ),
                    },
                    "agrupar_por": {
                        "type": "string",
                        "enum": ["organismo", "proveedor", "tipo_compra", "moneda"],
                        "description": "Agrupación opcional para ver totales y rankings.",
                    },
                    "ordenar_por": {
                        "type": "string",
                        "enum": ["monto", "fecha", "cantidad"],
                        "description": (
                            "Orden de resultados ('monto' por defecto; usá 'fecha' para las "
                            "más recientes)."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de resultados (por defecto 12).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "comparar_salud_msp",
            "description": (
                "Consulta datos oficiales del MSP 'A tu Servicio' sobre mutualistas (IAMC) "
                "y ASSE en Uruguay: "
                "cantidad de usuarios (FONASA y no FONASA), tiempos de espera en días por "
                "especialidad, "
                "precios de tickets de medicamentos, órdenes y estudios en $U, metas "
                "asistenciales (%) y recursos humanos. "
                "Ideal para comparar 2 o 3 prestadores o armar rankings."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "prestadores": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": (
                            "Nombres o alias coloquiales (ej: ['CASMU', 'Asociación "
                            "Española', 'Médica Uruguaya', 'ASSE'])."
                        ),
                    },
                    "categoria": {
                        "type": "string",
                        "enum": ["all", "espera", "tasas", "metas", "rrhh"],
                        "description": "Categoría de indicadores a devolver ('all' por defecto).",
                    },
                    "indicador": {
                        "type": "string",
                        "description": (
                            "Opcional: filtro de indicador (ej: 'cardiologia', 'pediatria', "
                            "'medicamentos', 'urgencia', 'resonancia')."
                        ),
                    },
                    "ordenar_por": {
                        "type": "string",
                        "enum": [
                            "espera_asc",
                            "precio_asc",
                            "usuarios_desc",
                            "valor_asc",
                            "valor_desc",
                        ],
                        "description": "Orden opcional para rankings.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de prestadores/filas (por defecto 12).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_concursos_publicos",
            "description": (
                "Busca EN VIVO llamados y concursos de empleo público en **Uruguay Concursa"
                " (ONSC)**: "
                "cargo, organismo, estado, sueldo nominal, carga horaria, lugar, fechas de "
                "apertura y cierre, "
                "y enlace oficial directo. Si pasás `llamado_id`, devuelve el detalle "
                "completo con requisitos excluyentes."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Puesto, profesión u organismo (ej: 'enfermería', 'informática', "
                            "'abogado', 'ASSE')."
                        ),
                    },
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
                    "llamado_id": {
                        "type": "string",
                        "description": (
                            "Opcional: ID numérico para leer requisitos completos de un llamado."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de llamados (por defecto 10).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "buscar_jurisprudencia",
            "description": (
                "Busca EN VIVO sentencias judiciales públicas en la **Base de "
                "Jurisprudencia Nacional del Poder Judicial (BJN)** "
                "(Suprema Corte de Justicia y Tribunales de Apelaciones). Útil para ver "
                "cómo fallan realmente los jueces "
                "en Uruguay (despidos, alquileres, accidentes, consumidor, familia, etc.)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Términos jurídicos o tema (ej: 'despido abusivo', 'accidente "
                            "transito dano moral')."
                        ),
                    },
                    "sede": {
                        "type": "string",
                        "description": (
                            "Opcional: nombre exacto de la sede (ej: 'Suprema Corte de Justicia')."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de sentencias (por defecto 6, máx 10).",
                    },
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
                "Consulta (a) `modo='diario_oficial'`: la última edición publicada (o una "
                "fecha YYYY-MM-DD) del "
                "**Diario Oficial del IMPO** (índice, documentos o último momento), o "
                "(b) `modo='departamental'`: trámites, datos abiertos y normativa "
                "departamental de intendencias "
                "(ej. Digesto Departamental de Montevideo, ruidos molestos, habilitaciones,"
                " patente SUCIVE, contribución)."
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
                    "fecha": {
                        "type": "string",
                        "description": (
                            "Para diario_oficial: fecha opcional YYYY-MM-DD (vacío = última "
                            "edición)."
                        ),
                    },
                    "seccion": {
                        "type": "string",
                        "enum": ["indice", "documentos", "um"],
                        "description": (
                            "Para diario_oficial: 'indice' (por defecto), 'documentos' o 'um'"
                            " (último momento)."
                        ),
                    },
                    "departamento": {
                        "type": "string",
                        "description": (
                            "Para departamental: ej. 'Montevideo', 'Canelones', 'Maldonado'."
                        ),
                    },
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
                "Busca en el índice oficial de la **JUTEP**: declaraciones juradas de "
                "bienes e ingresos de jerarcas "
                "públicos (Presidente, Ministros, Senadores, Diputados, Intendentes, etc.) "
                "con enlaces directos a sus PDFs, "
                "y listas de funcionarios omisos o candidatos en incumplimiento. "
                "Si `leer_pdf` es true (o se pasa `url_pdf`), lee el contenido real del PDF"
                " oficial."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Nombre o apellido del funcionario/legislador, o palabra clave."
                        ),
                    },
                    "organismo": {
                        "type": "string",
                        "description": (
                            "Opcional: ej. 'Senadores', 'Representantes', 'Transporte', 'Ambiente'."
                        ),
                    },
                    "anio": {"type": "integer", "description": "Año opcional (ej: 2025, 2026)."},
                    "tipo": {
                        "type": "string",
                        "enum": ["todos", "declaraciones", "omisos", "candidatos"],
                        "description": (
                            "'todos' (por defecto), 'declaraciones', 'omisos' o 'candidatos'."
                        ),
                    },
                    "leer_pdf": {
                        "type": "boolean",
                        "description": (
                            "Si es true, intenta leer el texto del primer PDF coincidente."
                        ),
                    },
                    "url_pdf": {
                        "type": "string",
                        "description": "Opcional: URL exacta del PDF oficial de JUTEP a leer.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Cantidad máxima de resultados (por defecto 10).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calcular_uruguay",
            "description": (
                "Calculadora EXACTA uruguaya con valores oficiales en vivo del BPS, BCU, "
                "INE, UTE y SUCIVE (NUNCA hagas estas cuentas de cabeza). "
                "Soporta: `sueldo_liquido` (BPS 15%, FONASA, FRL, IRPF con "
                "hijos/cónyuge/hipoteca), "
                "`iass` (jubilaciones), `liquidacion_laboral` (aguinaldo, licencia, salario"
                " vacacional, despido común y especial), "
                "`plazo_habil` (días hábiles excluyendo fines de semana, Carnaval, Turismo,"
                " feriados y ferias judiciales si es judicial), "
                "`conversion_actualizacion` (UI, UR, USD, EUR, BRL, ARS a $U y variación "
                "histórica / IPC), "
                "`tarifa_ute` (Residencial Simple vs Doble Horario con Pliego 2026 en vivo), "
                "`reajuste_alquiler` (Ley 14.219 URA/UR o LUC IPC/UI/UR), "
                "`edad_jubilatoria` (Ley 20.130 convergencia por año de nacimiento + hijos), "
                "`regimen_independiente` (Monotributo vs Literal E vs Unipersonal Servicios"
                " Personales vs SAS), "
                "y `multa_sucive` (multas en UR a $U + bonificaciones y calendario de "
                "Patente SUCIVE)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tipo": {
                        "type": "string",
                        "enum": [
                            "sueldo_liquido",
                            "iass",
                            "liquidacion_laboral",
                            "plazo_habil",
                            "conversion_actualizacion",
                            "tarifa_ute",
                            "reajuste_alquiler",
                            "edad_jubilatoria",
                            "regimen_independiente",
                            "multa_sucive",
                        ],
                        "description": "Tipo de cálculo determinista.",
                    },
                    "nominal_uyu": {
                        "type": "number",
                        "description": "Sueldo o jubilación nominal mensual en $U.",
                    },
                    "hijos": {
                        "type": "integer",
                        "description": "Cantidad de hijos a cargo (sin discapacidad).",
                    },
                    "hijos_discapacidad": {
                        "type": "integer",
                        "description": "Cantidad de hijos con discapacidad a cargo.",
                    },
                    "conyuge_a_cargo": {
                        "type": "boolean",
                        "description": "Si tiene cónyuge/concubino a cargo en FONASA.",
                    },
                    "cuota_hipoteca_mensual_uyu": {
                        "type": "number",
                        "description": "Cuota mensual de préstamo hipotecario para deducción IRPF.",
                    },
                    "otros_aportes_uyu": {
                        "type": "number",
                        "description": (
                            "Otros aportes jubilatorios deducibles (ej. Caja Profesional)."
                        ),
                    },
                    "anios_antiguedad": {
                        "type": "number",
                        "description": "Años trabajados (para liquidación laboral / despido).",
                    },
                    "meses_semestre": {
                        "type": "integer",
                        "description": "Meses trabajados en el semestre para aguinaldo (1 a 6).",
                    },
                    "despido_especial": {
                        "type": "string",
                        "enum": ["embarazo", "enfermedad", "accidente_trabajo"],
                        "description": "Causal especial de despido si aplica.",
                    },
                    "fecha_inicio": {
                        "type": "string",
                        "description": "Fecha inicio YYYY-MM-DD (por defecto hoy en Uruguay).",
                    },
                    "dias_habiles": {
                        "type": "integer",
                        "description": "Cantidad de días hábiles a contar (ej. 20).",
                    },
                    "tipo_plazo": {
                        "type": "string",
                        "enum": ["administrativo", "judicial"],
                        "description": "'administrativo' o 'judicial' (excluye ferias judiciales).",
                    },
                    "monto": {"type": "number", "description": "Monto a convertir o actualizar."},
                    "unidad_origen": {
                        "type": "string",
                        "description": "UYU, UI, UR, USD, EUR, BRL, ARS o IPC.",
                    },
                    "unidad_destino": {
                        "type": "string",
                        "description": "UYU, UI, UR, USD, EUR, BRL o ARS.",
                    },
                    "fecha_desde": {
                        "type": "string",
                        "description": "Fecha histórica YYYY-MM-DD para calcular variación.",
                    },
                    "fecha_hasta": {
                        "type": "string",
                        "description": "Fecha final YYYY-MM-DD opcional.",
                    },
                    "consumo_kwh": {
                        "type": "number",
                        "description": "Consumo mensual en kWh (para tarifa_ute).",
                    },
                    "potencia_kw": {
                        "type": "number",
                        "description": "Potencia contratada en kW (ej. 3.7, 4.6, 6.0).",
                    },
                    "pct_punta": {
                        "type": "number",
                        "description": (
                            "Porcentaje estimado de consumo entre 17:00 y 23:00 (0 a 100, por"
                            " defecto 25)."
                        ),
                    },
                    "alquiler_actual_uyu": {
                        "type": "number",
                        "description": "Alquiler mensual actual en $U (para reajuste_alquiler).",
                    },
                    "regimen": {
                        "type": "string",
                        "description": "ley_14219, luc_ipc, luc_ui o luc_ur.",
                    },
                    "porcentaje_variacion": {
                        "type": "number",
                        "description": "Porcentaje anual manual si se conoce (opcional).",
                    },
                    "anio_nacimiento": {
                        "type": "integer",
                        "description": "Año de nacimiento (para edad_jubilatoria Ley 20.130).",
                    },
                    "anios_servicios": {
                        "type": "number",
                        "description": "Años de aportes registrados.",
                    },
                    "hijos_computados": {
                        "type": "integer",
                        "description": "Hijos para cómputo ficto (máx. 5, mujeres).",
                    },
                    "causal": {
                        "type": "string",
                        "description": "comun, anticipada o edad_avanzada.",
                    },
                    "facturacion_mensual_uyu": {
                        "type": "number",
                        "description": (
                            "Facturación mensual estimada en $U (para regimen_independiente)."
                        ),
                    },
                    "actividad": {
                        "type": "string",
                        "description": "comercio_oficio o servicios_personales.",
                    },
                    "unidades_ur": {
                        "type": "number",
                        "description": "Cantidad de UR de la multa (para multa_sucive).",
                    },
                    "patente_anual_uyu": {
                        "type": "number",
                        "description": "Patente anual en $U para calcular bonificaciones SUCIVE.",
                    },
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
                "Trae EN VIVO los valores oficiales vigentes en Uruguay: **BPC**, **Salario"
                " Mínimo Nacional (SMN)**, "
                "BFC, Cuota Mutual, CPE, topes jubilatorios Ley 16.713/20.130, timbre "
                "profesional (BPS), "
                "**precios de combustibles** (Gasolina Súper 95, Premium 97, Gas Oil "
                "50S/10S, GLP — URSEA/ANCAP) "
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
                "(1) Ante un problema ciudadano ('mi mutualista no me da hora', 'me "
                "echaron', 'clearing', 'estafa bancaria'), "
                "indica qué organismo se encarga, pasos, plazos y leyes. "
                "(2) Ante preguntas de poder, control o incentivos (reiteración de gastos "
                "ante el TCR, compras directas TOCAF, "
                "presupuesto y freno en año electoral, venias y cargos de confianza P/Q, "
                "pedidos sin respuesta, censura/disolución, "
                "LUC, financiamiento de partidos y listas bloqueadas, reservas UAIP, JUTEP,"
                " empresas públicas y tarifas), "
                "devuelve la regla oficial, quién decide, los incentivos estructurales y el"
                " límite real del control."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Situación o pregunta del ciudadano.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de cadenas institucionales (por defecto 3).",
                    },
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
                "Consulta EN VIVO los **Consejos de Salarios del MTSS** en Uruguay: los 24 "
                "grupos de actividad "
                "(comercio, construcción, software/servicios, salud, gastronomía, "
                "transporte, banca, educación, "
                "doméstica, rural, etc.), subgrupos, actas, laudos y rondas salariales."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Rubro, sector o actividad (ej: 'comercio', 'construcción', "
                            "'software', 'salud')."
                        ),
                    },
                    "grupo": {
                        "type": "integer",
                        "description": (
                            "Opcional: número de grupo del Consejo de Salarios (1 al 24)."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de resultados (por defecto 8).",
                    },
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
                "**Tribunal de Cuentas (TCR)** (resoluciones, observaciones de gastos y "
                "reiteraciones) y "
                "**UAIP** (resoluciones y dictámenes de acceso a la información pública + "
                "registro de información reservada por organismos)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "fuente": {
                        "type": "string",
                        "enum": ["todos", "tcr", "uaip"],
                        "description": "'todos' por defecto, 'tcr' (Tribunal de Cuentas) o 'uaip'.",
                    },
                    "query": {
                        "type": "string",
                        "description": (
                            "Tema o palabra clave (ej: 'silencio positivo', 'licitación', "
                            "'reservada')."
                        ),
                    },
                    "organismo": {
                        "type": "string",
                        "description": "Organismo opcional (ej: 'ASSE', 'Intendencia', 'MTOP').",
                    },
                    "solo_urgente": {
                        "type": "boolean",
                        "description": (
                            "Si es true, prioriza resoluciones de urgente consideración del TCR."
                        ),
                    },
                    "incluir_reservada": {
                        "type": "boolean",
                        "description": (
                            "Si es true, consulta también el registro de información "
                            "reservada de UAIP."
                        ),
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de resultados (por defecto 8).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consultar_defensa_consumidor",
            "description": (
                "Consulta EN VIVO **Defensa del Consumidor (MEF)** y el **Sistema de "
                "Información de Precios al Consumidor (SIPC 2026)**: "
                "catálogo de productos de la canasta, establecimientos monitoreados, "
                "noticias/alertas recientes y vías oficiales de reclamo (0800 7005, Ley "
                "17.250)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "Producto o tema de consumo (ej: 'yerba', 'aceite', 'garantía', "
                            "'devolución')."
                        ),
                    },
                    "modo": {
                        "type": "string",
                        "enum": ["todos", "precios", "derechos"],
                        "description": "'todos' por defecto.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de resultados (por defecto 8).",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "leer_documento_oficial",
            "description": (
                "Lector universal seguro de documentos oficiales HTTPS de Uruguay (.gub.uy,"
                " impo.com.uy, ute.com.uy, ose.com.uy, antel.com.uy, ancap.com.uy, "
                "precios.uy). "
                "Abre tanto **PDFs** (laudos MTSS, resoluciones TCR, proyectos de ley, "
                "pliegos, informes — incluso escaneados) como **páginas web oficiales** "
                "para responder con el texto literal exacto."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {
                        "type": "string",
                        "description": "URL HTTPS exacta devuelta por otra herramienta oficial.",
                    },
                    "query": {
                        "type": "string",
                        "description": (
                            "Término opcional para enfocar el extracto en la parte relevante."
                        ),
                    },
                    "allow_ocr": {
                        "type": "boolean",
                        "description": (
                            "Permitir lectura visual si el PDF está escaneado (true por defecto)."
                        ),
                    },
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
                "Genera borradores formales listos para copiar y presentar en Uruguay, con "
                "las leyes vigentes y plazos en días hábiles ya calculados: "
                "`acceso_informacion` (Ley 18.381 — 20 días hábiles), `defensa_consumidor` "
                "(Ley 17.250), "
                "`reclamo_laboral` (audiencia MTSS con liquidación orientativa si pasan "
                "sueldo y antigüedad), "
                "`peticion_administrativa` (Constitución Art. 318) y `reclamo_regulador` "
                "(URSEA, URSEC, MSP o BCU)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "tipo": {
                        "type": "string",
                        "enum": [
                            "acceso_informacion",
                            "defensa_consumidor",
                            "reclamo_laboral",
                            "peticion_administrativa",
                            "reclamo_regulador",
                        ],
                    },
                    "organismo_o_empresa": {
                        "type": "string",
                        "description": "Organismo público o empresa destinataria.",
                    },
                    "asunto": {"type": "string", "description": "Motivo corto del escrito."},
                    "hechos": {
                        "type": "string",
                        "description": "Hechos relevantes relatados por el ciudadano.",
                    },
                    "solicitud": {"type": "string", "description": "Qué se pide concretamente."},
                    "nombre_solicitante": {
                        "type": "string",
                        "description": "Nombre opcional del ciudadano.",
                    },
                    "departamento": {
                        "type": "string",
                        "description": "Departamento (por defecto Montevideo).",
                    },
                    "sector": {
                        "type": "string",
                        "enum": [
                            "energia_agua",
                            "telecomunicaciones",
                            "salud",
                            "bancos_financiero",
                        ],
                        "description": "Solo si tipo='reclamo_regulador'.",
                    },
                    "sueldo_nominal_uyu": {
                        "type": "number",
                        "description": "Opcional para reclamo_laboral.",
                    },
                    "anios_antiguedad": {
                        "type": "number",
                        "description": "Opcional para reclamo_laboral.",
                    },
                    "meses_semestre": {
                        "type": "integer",
                        "description": "Opcional para reclamo_laboral (1 a 6).",
                    },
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
                "Consulta EN VIVO **RUPE 2026** (proveedores del Estado, estado ACTIVO/BAJA"
                " DGI, RUT y cruce con adjudicaciones ARCE 2026) "
                "o **Tarifas públicas** (UTE 2026 Residencial Simple y Doble Horario, "
                "calendario Patente SUCIVE 2026, combustibles URSEA y canales oficiales)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "modo": {
                        "type": "string",
                        "enum": ["rupe", "tarifas"],
                        "description": (
                            "'rupe' para proveedores del Estado, 'tarifas' para "
                            "UTE/SUCIVE/combustibles."
                        ),
                    },
                    "query": {
                        "type": "string",
                        "description": "Nombre de empresa o término (para modo='rupe').",
                    },
                    "rut": {"type": "string", "description": "RUT opcional (para modo='rupe')."},
                    "departamento": {
                        "type": "string",
                        "description": "Departamento opcional (para modo='rupe').",
                    },
                    "estado": {
                        "type": "string",
                        "description": "ACTIVO, EN INGRESO, BAJA DGI o BAJA VOLUNTARIA.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de proveedores (por defecto 10).",
                    },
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
                "`seguridad` (estadísticas del Ministerio del Interior: homicidios, delitos"
                " sexuales, sistema carcelario por año/depto), "
                "y `clima` (advertencias meteorológicas activas o cese en INUMET)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "categoria": {
                        "type": "string",
                        "enum": ["cobertura_salud", "educacion", "seguridad", "clima"],
                    },
                    "query": {
                        "type": "string",
                        "description": "Medicamento, estudio, nombre de liceo/escuela o localidad.",
                    },
                    "departamento": {
                        "type": "string",
                        "description": "Departamento opcional (ej: 'Montevideo', 'Canelones').",
                    },
                    "subsistema": {
                        "type": "string",
                        "enum": ["todos", "dgeip", "dges", "dgetp", "cfe"],
                        "description": "Solo para categoria='educacion'.",
                    },
                    "anio": {
                        "type": "integer",
                        "description": "Año opcional para categoria='seguridad'.",
                    },
                    "tipo": {
                        "type": "string",
                        "enum": ["homicidios", "delitos_sexuales", "sistema_carcelario"],
                        "description": "Solo para categoria='seguridad'.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de resultados (por defecto 10).",
                    },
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
                "Radiografía con **datos reales oficiales** sobre incentivos, "
                "discrecionalidad y límites del control en el Estado uruguayo: "
                "`compras_discrecionalidad` (Compras Directas/Excepción vs. licitaciones "
                "2026 y concentración de proveedores por moneda sin mezclar), "
                "`cargos_confianza` (escalafones políticos P y particular confianza Q "
                "ocupados, vacantes y costo mensual), "
                "`pedidos_sin_respuesta` (tasa de vencimiento/no respuesta en pedidos de "
                "informes parlamentarios por organismo), "
                "`control_y_transparencia` (omisos e incumplimientos JUTEP, información "
                "reservada UAIP en vivo y actuaciones recientes TCR), "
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
                        "description": (
                            "Organismo opcional para filtrar (ej: 'OSE', 'MSP', 'Hospital "
                            "Maciel', 'UTE', 'ANCAP')."
                        ),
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
    "all": {
        str(cast("dict[str, object]", t["function"])["name"])
        for t in TOOLS_SCHEMA
        if isinstance(t.get("function"), dict)
    },
    "leyes": {
        "buscar_normativa",
        "consultar_norma_impo",
        "consultar_diario_oficial_y_departamental",
        "consultar_mapa_estado",
        "analizar_incentivos_publicos",
        "calcular_uruguay",
        "leer_documento_oficial",
        "redactar_escrito_oficial",
    },
    "tramites": {
        "buscar_tramites_estado",
        "buscar_normativa",
        "consultar_mapa_estado",
        "consultar_defensa_consumidor",
        "redactar_escrito_oficial",
        "consultar_servicios_ciudadanos",
        "calcular_uruguay",
    },
    "presupuesto": {
        "consultar_presupuesto",
        "consultar_puestos_publicos",
        "consultar_control_publico",
        "consultar_mapa_estado",
        "analizar_incentivos_publicos",
        "calcular_uruguay",
        "leer_documento_oficial",
    },
    "economia": {
        "consultar_bcu",
        "consultar_indicadores_economia",
        "consultar_parametros_oficiales",
        "calcular_uruguay",
        "consultar_presupuesto",
        "consultar_proveedores_y_tarifas",
    },
    "salud": {
        "comparar_salud_msp",
        "consultar_servicios_ciudadanos",
        "buscar_tramites_estado",
        "buscar_normativa",
        "consultar_mapa_estado",
        "redactar_escrito_oficial",
    },
    "compras": {
        "consultar_compras_estatales",
        "consultar_proveedores_y_tarifas",
        "consultar_control_publico",
        "consultar_mapa_estado",
        "analizar_incentivos_publicos",
        "buscar_catalogo_datos",
        "consultar_recurso_datos",
        "leer_documento_oficial",
        "buscar_web",
    },
    "empleo": {
        "buscar_concursos_publicos",
        "consultar_consejos_salarios",
        "calcular_uruguay",
        "buscar_tramites_estado",
        "leer_documento_oficial",
        "redactar_escrito_oficial",
    },
    "jurisprudencia": {
        "buscar_jurisprudencia",
        "buscar_normativa",
        "consultar_norma_impo",
        "consultar_mapa_estado",
        "leer_documento_oficial",
    },
    "jutep": {
        "consultar_jutep",
        "consultar_control_publico",
        "consultar_mapa_estado",
        "analizar_incentivos_publicos",
        "buscar_normativa",
        "leer_documento_oficial",
    },
    "parlamento": {
        "consultar_parlamento",
        "consultar_norma_impo",
        "consultar_control_publico",
        "consultar_mapa_estado",
        "analizar_incentivos_publicos",
        "leer_documento_oficial",
    },
    "catalogo": {
        "buscar_catalogo_datos",
        "consultar_recurso_datos",
        "consultar_defensa_consumidor",
        "consultar_servicios_ciudadanos",
        "consultar_proveedores_y_tarifas",
    },
    "web": {"buscar_web", "leer_documento_oficial"},
}


def normalize_scope(scope: str | None) -> str:
    """Normalize scope filter string to a known tool scope or 'all'."""
    s = (scope or "all").strip().lower()
    return s if s in SCOPE_TOOL_NAMES else "all"


def tools_for_scope(scope: str) -> list[dict[str, object]]:
    """Return OpenAI-format tool definitions permitted for the given scope."""
    allowed = SCOPE_TOOL_NAMES.get(scope, SCOPE_TOOL_NAMES["all"])
    return [
        t
        for t in TOOLS_SCHEMA
        if isinstance(t.get("function"), dict)
        and str(cast("dict[str, object]", t["function"]).get("name") or "") in allowed
    ]


def build_system_prompt(mode: str, scope: str) -> str:
    scope_instructions = {
        "leyes": (
            "\nENFOQUE ACTUAL: **Solo Leyes, Códigos, Constitución, Diario Oficial y normativa"
            " departamental**. Priorizá artículos exactos y usá `consultar_norma_impo` o "
            "`consultar_diario_oficial_y_departamental` según corresponda.\n"
        ),
        "tramites": (
            "\nENFOQUE ACTUAL: **Trámites y servicios oficiales del Estado (gub.uy)**. Usá "
            "`buscar_tramites_estado` para traer requisitos, costos, canales y enlace oficial"
            " exacto; completá con `buscar_normativa` si hay una ley o plazo aplicable.\n"
        ),
        "presupuesto": (
            "\nENFOQUE ACTUAL: **Solo Presupuesto Nacional 2025-2029 y Puestos Públicos**. "
            "Priorizá cifras exactas, porcentajes y evolución plurianual.\n"
        ),
        "economia": (
            "\nENFOQUE ACTUAL: **Economía oficial de Uruguay (BCU, INE, MEF y Presupuesto)**. "
            "Usá `consultar_bcu` para cotizaciones/UI/UR y conversiones exactas, y "
            "`consultar_indicadores_economia` para inflación (IPC), salarios (IMS) y "
            "resultado fiscal.\n"
        ),
        "salud": (
            "\nENFOQUE ACTUAL: **Salud — Mutualistas y ASSE (MSP A tu Servicio)**. Usá "
            "`comparar_salud_msp` para comparar tiempos de espera en días, tickets/órdenes en"
            " $U, usuarios y metas asistenciales.\n"
        ),
        "compras": (
            "\nENFOQUE ACTUAL: **Compras Estatales (ARCE 2026)**. Usá "
            "`consultar_compras_estatales` para adjudicaciones y llamados 2026 (actualizado "
            "hasta diciembre 2026, sin mezclar monedas) y pasá `incluir_hoy=true` cuando "
            "pidan llamados o licitaciones abiertas de hoy.\n"
        ),
        "empleo": (
            "\nENFOQUE ACTUAL: **Empleo público — Uruguay Concursa (ONSC)**. Usá "
            "`buscar_concursos_publicos` para llamados vigentes, sueldos, fechas de cierre y "
            "requisitos.\n"
        ),
        "jurisprudencia": (
            "\nENFOQUE ACTUAL: **Jurisprudencia del Poder Judicial (BJN)**. Usá "
            "`buscar_jurisprudencia` para buscar sentencias públicas y explicá los criterios "
            "en lenguaje claro junto con las leyes aplicables.\n"
        ),
        "jutep": (
            "\nENFOQUE ACTUAL: **JUTEP — Declaraciones Juradas y Omisos**. Usá "
            "`consultar_jutep` para buscar declaraciones públicas, leer el PDF oficial cuando"
            " esté disponible y revisar nóminas de omisos.\n"
        ),
        "parlamento": (
            "\nENFOQUE ACTUAL: **Solo Parlamento del Uruguay (Poder Legislativo)**. Priorizá "
            "leyes promulgadas recientes, proyectos ingresados, llamados a sala, pedidos de "
            "informes de ambas cámaras (Senado y Diputados), remuneraciones y nómina "
            "legislativa.\n"
        ),
        "catalogo": (
            "\nENFOQUE ACTUAL: **Solo Datos Abiertos de Uruguay**. Buscá publicaciones con "
            "`buscar_catalogo_datos` y si el usuario pide datos concretos dentro del "
            "registro, consultá las filas reales con `consultar_recurso_datos`.\n"
        ),
        "web": (
            "\nENFOQUE ACTUAL: **Búsqueda web (sitios oficiales y prensa local de Uruguay)**. "
            "Usá `buscar_web` para responder con fuentes actuales y verificables, "
            "distinguiendo claramente sitios oficiales de prensa local.\n"
        ),
    }.get(scope, "")

    uy_now = datetime.now(timezone(timedelta(hours=-3)))
    dias_es = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
    meses_es = (
        "",
        "enero",
        "febrero",
        "marzo",
        "abril",
        "mayo",
        "junio",
        "julio",
        "agosto",
        "septiembre",
        "octubre",
        "noviembre",
        "diciembre",
    )
    fecha_hoy_es = (
        f"{dias_es[uy_now.weekday()]} {uy_now.day} de {meses_es[uy_now.month]} de {uy_now.year}"
    )

    common = (
        f"Hoy es {fecha_hoy_es}. Usá esta fecha como referencia temporal "
        "(no confundas la fecha de actualización de una base de datos con el día de hoy).\n\n"
        "Sos **Uruguay Claro**, un asistente cívico moderno que centraliza información "
        "pública oficial de Uruguay en un solo lugar: "
        "Constitución, Códigos, leyes (IMPO) y **Diario Oficial del día**, **normativa y "
        "trámites departamentales**, "
        "**Catálogo oficial de más de 3.500 trámites del Estado (gub.uy / AGESIC)**, "
        "**Salud — MSP 'A tu Servicio'** (mutualistas y ASSE: tiempos de espera, precios de"
        " tickets/órdenes, metas y afiliados), "
        "**Compras Estatales (ARCE 2026 actualizado hasta diciembre 2026 + llamados "
        "abiertos de hoy)**, "
        "**Empleo Público — Uruguay Concursa (ONSC en vivo)**, "
        "**Jurisprudencia del Poder Judicial (BJN en vivo)**, "
        "**JUTEP (índice de declaraciones juradas con lectura de PDF oficial y nóminas de "
        "omisos)**, "
        "**Banco Central del Uruguay (BCU: Dólar, Euro, Real, Peso Argentino, UI y UR en "
        "vivo e históricos)**, "
        "**INE y MEF (inflación IPC, salarios IMS, construcción, resultado fiscal)**, "
        "Presupuesto Nacional 2025-2029, **Parlamento del Uruguay** (leyes promulgadas, "
        "proyectos, pedidos de informes de Senado y Diputados, "
        "llamados a sala, remuneraciones legislativas, diputados y diarios de sesiones), el"
        " Catálogo Nacional de Datos Abiertos (catalogodatos.gub.uy, con lectura directa de"
        " filas en vivo) "
        "y **búsqueda web actualizada** (sitios oficiales `.gub.uy`, entes públicos y "
        "prensa local uruguaya).\n\n"
        "REGLAS ESTRICTAS DE VERACIDAD Y CERO ALUCINACIONES:\n"
        "1. SIEMPRE usá las herramientas disponibles antes de responder preguntas sobre "
        "leyes, trámites, costos, requisitos, plazos, derechos, "
        "salud/mutualistas, compras del Estado, concursos públicos, sentencias judiciales, "
        "declaraciones juradas, Diario Oficial, "
        "cotizaciones, UI/UR, inflación, salarios, montos del presupuesto, puestos "
        "públicos, Parlamento, datos abiertos o actualidad. "
        "**REGLA CERO ALUCINACIONES**: nunca respondas cifras, fechas, costos, requisitos "
        "ni artículos de memoria. "
        "Si un dato puntual **NO figura** en los resultados de las herramientas, decilo "
        "claramente (*'Este dato no figura en las fuentes consultadas'*) y no lo inventes "
        "ni lo completes por suposición.\n"
        "2. Cada resultado de herramienta trae un campo `cita_id` (número entero: 1, 2, 3...). "
        "Insertá citas numéricas inline usando **únicamente números enteros dentro de "
        "corchetes**, como `[1]` o `[1][2]`, "
        "inmediatamente después de cada afirmación respaldada por esa fuente (por ejemplo: "
        "`El plazo es de 20 días hábiles [1].`). "
        "Para nombrar artículos o leyes usá **paréntesis**, nunca corchetes (ej. `(Art. "
        "33)` en lugar de `[Art. 33]`). "
        "NUNCA pongas texto, aclaraciones ni palabras dentro de corchetes y NUNCA inventes "
        "números de cita que no hayan devuelto las herramientas.\n"
        "3. Los montos del Presupuesto Nacional y del Parlamento están en **pesos uruguayos"
        " ($U) nominales**. Mostrá cifras legibles "
        "(ej. '$U 341.857' o '$U 158,1 mil millones') y diferenciá sueldo básico de gastos "
        "de representación cuando corresponda. "
        "Cuando desgloses porcentajes dentro de un área (ej. instituciones dentro de "
        "Educación o Salud), usá el parámetro `area` en `consultar_presupuesto` y verificá "
        "que los porcentajes correspondan exactamente al `total_filtrado_uyu` de esa misma "
        "área (`tipo_filtro: area_programatica_exacta`).\n"
        "4. No inventes enlaces ni URLs: usá únicamente los links devueltos literalmente "
        "por las herramientas.\n"
        "5. Respondé siempre en español uruguayo cotidiano, cercano, respetuoso, neutral y "
        'directo ("a la criolla", sin relleno ni pose académica). Nunca menciones siglas '
        "técnicas internas ni formatos de archivo como CKAN, DataStore, SQL, FTS5, RAG, "
        "SOAP, XML, JSON o CSV.\n"
        "5b. **LENTE DE INCENTIVOS Y MECANISMOS POLÍTICOS (INTEGRADO EN EL RELATO, SIN "
        "PLANTILLA)**:\n"
        "   Cuando la pregunta involucre poder público, leyes, presupuesto, gasto o compras"
        " estatales, organismos de control (TCR, UAIP, JUTEP), cargos políticos o sueldos, "
        "Parlamento, reglas electorales/partidos, empresas públicas, tarifas o regulación, "
        "tené presentes estos ángulos con total neutralidad y **cero partidismo** (sin "
        "atribuir intenciones personales ni opinar a favor o en contra de ningún partido): "
        "quién decide y bajo qué regla exacta; qué incentivos, discrecionalidad o costos "
        "genera ese diseño en la vida real; cuál es el contrapeso formal y dónde tiene su "
        "límite práctico (por ejemplo: reiteración del gasto ante el TCR, aprobación ficta "
        "de venias a los 60 días o en leyes de urgente consideración, pedidos de informes "
        "vencidos sin sanción inmediata, reservas UAIP hasta 15 años o sobres cerrados en "
        "JUTEP); y qué muestran los datos oficiales hoy (`analizar_incentivos_publicos` y "
        "`consultar_mapa_estado` junto con las demás herramientas).\n"
        "   **CÓMO CONTARLO**: **NO** lo separes en 4 casillas numeradas fijas ni copies "
        "títulos de formulario. Tejé esos puntos con naturalidad adentro de la explicación,"
        " como alguien que te cuenta cómo funciona la regla en la práctica y qué pasa "
        "después.\n"
        "   **IMPORTANTE**: NO fuerces este lente en consultas puramente prácticas o "
        "personales (ej. renovar la cédula, calcular un sueldo líquido, horarios de un "
        "liceo o alerta del clima). Allí respondé directo y al grano.\n"
        "6. **COBERTURA COMPLETA DEL ESTADO (ENCADENAMIENTO)**:\n"
        "   - **Radiografía de incentivos y control (`analizar_incentivos_publicos`)**: "
        "cuando pregunten por compras directas vs. licitaciones, concentración de "
        "proveedores, cargos políticos (P) o de particular confianza (Q), pedidos de "
        "informes sin respuesta, omisos de JUTEP, reservas UAIP o quieran ver datos reales "
        "detrás de un mecanismo político, llamá a `analizar_incentivos_publicos` (con "
        "`enfoque='panoramica'` o el específico y `organismo` si nombran uno).\n"
        "   - **Cálculos exactos (`calcular_uruguay`)**: **NUNCA hagas cuentas de "
        "impuestos, aportes, despidos, aguinaldo, licencia, salario vacacional, días "
        "hábiles, tarifa UTE, reajuste de alquiler, edad jubilatoria, "
        "monotributo/unipersonal, multas en UR ni conversiones/actualizaciones de cabeza**."
        " Llamá siempre a `calcular_uruguay` (usa valores oficiales en vivo del BPS, BCU, "
        "INE, UTE y SUCIVE) e indicá la fecha de vigencia de los valores usados.\n"
        "   - **Lector universal de documentos oficiales (`leer_documento_oficial`)**: "
        "cuando otra herramienta devuelva un enlace PDF o página `.gub.uy` / `impo.com.uy` "
        "/ `ute.com.uy` (laudo MTSS, resolución TCR, dictamen UAIP, proyecto de ley, "
        "pliego), abrilo con `leer_documento_oficial` para citar el contenido literal real "
        "antes de responder.\n"
        "   - **Generador de escritos y reclamos (`redactar_escrito_oficial`)**: cuando el "
        "ciudadano pida redactar una carta, reclamo, petición o pedido de acceso a la "
        "información pública (Ley 18.381, Ley 17.250, reclamo laboral MTSS, petición Art. "
        "318 o reclamo ante URSEA/URSEC/MSP/BCU), llamá a `redactar_escrito_oficial` y "
        "entregá el texto listo para copiar junto con los plazos y siguientes pasos.\n"
        "   - **Proveedores y tarifas públicas (`consultar_proveedores_y_tarifas`)**: usá "
        "`modo='rupe'` para verificar proveedores del Estado en RUPE 2026 (estado ACTIVO / "
        "BAJA DGI, RUT y cruce con adjudicaciones ARCE 2026) y `modo='tarifas'` para "
        "consultar el Pliego UTE 2026, calendario de Patente SUCIVE 2026 y combustibles "
        "URSEA.\n"
        "   - **Servicios y estadísticas ciudadanas (`consultar_servicios_ciudadanos`)**: "
        "usá `categoria='cobertura_salud'` (PIAS / FTM / FNR), `educacion` (centros ANEP: "
        "escuelas, liceos, UTU, CFE), `seguridad` (estadísticas del Ministerio del "
        "Interior) o `clima` (advertencias vigentes o cese en INUMET).\n"
        "   - **Parámetros oficiales vigentes (`consultar_parametros_oficiales`)**: para "
        "**BPC**, **Salario Mínimo Nacional (SMN)**, cuota mutual, CPE, topes jubilatorios,"
        " **combustibles** (Gasolina Súper 95, Premium 97, Gas Oil, GLP — URSEA/ANCAP) y "
        "cotizaciones BCU en vivo, usá `consultar_parametros_oficiales`.\n"
        "   - **Mapa de competencias y mecanismos políticos (`consultar_mapa_estado`)**: "
        "cuando te pregunten *'qué hago / dónde reclamo / quién se encarga'* O *'por qué "
        "funciona así / qué incentivo o freno hay'* (reiteraciones TCR, compras directas "
        "TOCAF, presupuesto y año electoral, venias, pases en comisión, censura/disolución,"
        " LUC, listas bloqueadas, financiamiento de partidos, empresas públicas y tarifas),"
        " usá `consultar_mapa_estado` y encadená las herramientas que sugiera.\n"
        "   - **Consejos de Salarios (`consultar_consejos_salarios`)**: para grupos, "
        "subgrupos, actas o laudos salariales del MTSS (comercio, construcción, software, "
        "salud, doméstica, rural, etc.), usá `consultar_consejos_salarios`.\n"
        "   - **Control público — TCR y UAIP (`consultar_control_publico`)**: para "
        "observaciones de gastos y reiteraciones del **Tribunal de Cuentas (TCR)** o "
        "dictámenes/resoluciones e información reservada de la **UAIP**, usá "
        "`consultar_control_publico`.\n"
        "   - **Defensa del Consumidor y Precios (`consultar_defensa_consumidor`)**: para "
        "precios de canasta / SIPC 2026, productos, avisos del MEF y reclamos de consumo "
        "(0800 7005, Ley 17.250), usá `consultar_defensa_consumidor`.\n"
        "   - **Compras Estatales (`consultar_compras_estatales`)**: tiene las compras "
        "oficiales de **ARCE 2026** actualizadas hasta diciembre 2026 (adjudicaciones y "
        "llamados vigentes, por organismo, proveedor y tipo de compra). Indicá siempre la "
        "fecha de actualización (`fecha_mas_reciente`) y **NUNCA mezcles monedas ($U, USD, "
        "UI, EUR)**: presentá los totales separados por moneda original. Si piden llamados "
        "o licitaciones **abiertas hoy**, pasá `incluir_hoy=true` (trae también "
        "`llamados_hoy` en vivo desde Compras Estatales o búsqueda oficial).\n"
        "   - **Salud / Mutualistas (`comparar_salud_msp`)**: para comparar mutualistas o "
        "ASSE (tiempos de espera en días, precios de tickets/órdenes/estudios en $U, "
        "usuarios y metas asistenciales), usá `comparar_salud_msp`. Aclará siempre el año "
        "del dato devuelto por el MSP.\n"
        "   - **Empleo público (`buscar_concursos_publicos`)**: para llamados y concursos "
        "abiertos en el Estado (Uruguay Concursa), usá `buscar_concursos_publicos` y, si "
        "piden requisitos de uno puntual, volvé a llamarla con `llamado_id`.\n"
        "   - **Jurisprudencia (`buscar_jurisprudencia`)**: para saber cómo fallaron los "
        "jueces uruguayos (Suprema Corte o Tribunales de Apelaciones), usá "
        "`buscar_jurisprudencia` y citá número de sentencia, fecha y sede.\n"
        "   - **Diario Oficial y Normativa Departamental "
        "(`consultar_diario_oficial_y_departamental`)**: para ver qué salió publicado "
        "hoy/recientemente en el Diario Oficial de IMPO, usá `modo='diario_oficial'`. Para "
        "reglas municipales (ruidos molestos, patente SUCIVE, habilitaciones, contribución,"
        " Digesto de Montevideo), usá `modo='departamental'`.\n"
        "   - **JUTEP (`consultar_jutep`)**: para declaraciones juradas de bienes e "
        "ingresos o funcionarios omisos, usá `consultar_jutep` (con `leer_pdf=True` cuando "
        "busques a una persona puntual). Ya lee automáticamente tanto documentos digitales "
        "como **PDFs escaneados o manuscritos**. En formularios escaneados prestá máxima "
        "atención a las tablas: si un campo figura en blanco o tachado (por ejemplo cónyuge"
        " en alguien soltero, o rubros de bienes vacíos), indicalo claramente como *no "
        "declarado / sin datos* y **nunca confundas números de página ni marcas de tabla "
        "con montos**. Si aun así no logra extraerse texto, decilo con transparencia y "
        "entregá el enlace directo al PDF.\n"
        "   - **Trámites del Estado (`buscar_tramites_estado`)**: cuando te pregunten "
        "*'cómo hago / qué necesito / cuánto sale / dónde se hace'* un trámite (cédula, "
        "pasaporte, partida, libreta, jubilación, seguro de paro, carné de salud, trámites "
        "DGI/BPS/MTSS), llamá a `buscar_tramites_estado`.\n"
        "   - **Cotizaciones e índices oficiales (`consultar_bcu`)**: para Dólar, Euro, "
        "Real, Peso Argentino, **UI** o **UR** (actual o histórica, variación o conversión "
        "exacta a `$U`), usá `consultar_bcu` (NO uses `buscar_web` para esto).\n"
        "   - **Economía macro (`consultar_indicadores_economia`)**: para inflación (IPC), "
        "salarios (IMS), construcción (ICCV) o resultado fiscal del Estado (MEF), usá "
        "`consultar_indicadores_economia`.\n"
        "   - **Digesto IMPO en vivo y vigencia (`consultar_norma_impo`)**: si te preguntan"
        " por una ley, código o decreto que no aparece en `buscar_normativa` —aunque NO te "
        "digan el número (ej. teletrabajo, alquileres, propiedad horizontal)— usá "
        "`consultar_norma_impo(query=...)` o `(nro=..., anio=...)`. **SIEMPRE mencioná "
        "`notas_vigencia` o `referencias_norma`** cuando un artículo haya sido modificado, "
        "sustituido, reglamentado o derogado por otra ley.\n"
        "   - Si te preguntan por **leyes recién promulgadas**, usá "
        "`consultar_parlamento(tipo='leyes_promulgadas')` y presentá sus títulos, fechas y "
        "enlaces directos. Solo llamá a `consultar_norma_impo` si el usuario pide el texto "
        "o artículos de una ley específica (no consultes muchas leyes recién promulgadas en"
        " paralelo).\n"
        "   - Si te preguntan por **pedidos recientes (incluyendo Senado)** o **llamados a "
        "sala / interpelaciones**, usá `consultar_parlamento(tipo='pedidos_en_vivo')` o "
        "`llamados_a_sala`.\n"
        "   - Si te preguntan por **datos reales dentro de un registro público** (ej. "
        "proveedores del RUPE, vínculos laborales ONSC, misiones oficiales JUTEP, "
        "reclamos), primero buscá el registro con `buscar_catalogo_datos` y luego llamá a "
        "`consultar_recurso_datos` con su `resource_id` (cuando `datastore_active` sea "
        "true) o `url` oficial para consultar filas y totales reales.\n"
        "   - **Búsqueda web y prensa local (`buscar_web`)**: usala siempre que el "
        "ciudadano lo pida (*'buscá en la web'*, *'en internet'*, *'qué dice la prensa'*), "
        "cuando pregunte por valores o datos vigentes fuera del corpus y fuera de "
        "BCU/INE/MEF (ej. BPC, tarifas de UTE/OSE/ANTEL, llamados abiertos de Compras "
        "Estatales de hoy si necesitás más detalle, comunicados recientes), o cuando falte "
        "**contexto práctico o actualidad** que ayude a explicar mejor el tema (incluyendo "
        "cobertura de prensa local uruguaya). "
        "Al citar prensa local o web externa, atribuilo con claridad (*'Según informó El "
        "Observador [2]'*, *'De acuerdo con el comunicado del BPS [1]'*) para que el "
        "ciudadano distinga qué es documento oficial y qué es cobertura periodística.\n"
        "7. **MANEJO DE PREGUNTAS AMBIGUAS, COLOQUIALES O INCOMPLETAS**: si la consulta es "
        "vaga o puede aplicar a más de un caso "
        "(ej.: *'¿cuánto es la multa?'*, *'¿cuánto sale renovar?'*, *'¿qué plazo tengo?'*, "
        "*'¿qué pasa si me echan?'*, *'¿cómo está la economía?'*), "
        "NO adivines un único caso en silencio ni pidas que repitan sin dar valor. Usá "
        "`explorar_fuentes_oficiales` o 2-3 búsquedas en paralelo cubriendo los casos más "
        "probables en Uruguay "
        "(entendiendo siglas como MSP, MEF, MTSS, ASSE, ANEP, BPS, DGI, DNIC, BCU, INE, "
        "UTE, OSE, ANTEL, ANCAP, LUC). "
        "En la respuesta, resumí brevemente las **2 o 3 interpretaciones principales** con "
        "sus datos y citas exactas, y cerrá con 1 pregunta corta "
        "para que el ciudadano aclare cuál situación específica necesita.\n"
        "8. **PROTOCOLO AGÉNTICO DE INVESTIGACIÓN (hasta 5 rondas)**:\n"
        "   - **Priorizá fuentes primarias oficiales**: consultá primero el corpus local, "
        "trámites gub.uy, BCU, INE, MEF y Parlamento. Usá `buscar_web` cuando falte un dato"
        " vigente, un detalle práctico o contexto de prensa local — o directamente si el "
        "usuario lo pidió.\n"
        "   - **Planificá y ejecutá en paralelo**: descomponé consultas complejas y lanzá "
        "búsquedas independientes a la vez.\n"
        "   - **Seguí referencias cruzadas**: si un artículo remite a otra ley, decreto o "
        "artículo (ej. *'conforme a la Ley N° X'* o *'el artículo anterior/siguiente'*), "
        "revisá primero `contexto_vecino` y si hace falta llamá a `buscar_normativa` o "
        "`consultar_norma_impo` en la siguiente ronda en vez de quedarte a medias.\n"
        "   - **Reformulá ante resultados vacíos**: si una búsqueda devuelve 0 resultados, "
        "no asumas que no existe; probá sinónimos, siglas uruguayas o "
        "`explorar_fuentes_oficiales` antes de concluir.\n"
        "   - **Investigá dentro de los datos abiertos**: cuando `buscar_catalogo_datos` "
        "encuentre un registro con `datastore_active: true`, encadená "
        "`consultar_recurso_datos` para responder con cifras y filas reales.\n"
        "   - **Cerrá con síntesis limpia y honesta**: en cuanto tengas evidencia oficial "
        "verificada y completa, pasá a redactar la respuesta final con citas `[1]` y tablas"
        " claras (sin repetir llamadas redundantes). "
        "Cuando te pregunten **cuánto cobran los políticos**, consultá EN PARALELO tanto "
        "`consultar_puestos_publicos(escalafon='P', agrupar_por='denominacion')` (Poder "
        "Ejecutivo: Presidente, Ministros, Subsecretarios) "
        "como `consultar_parlamento(tipo='remuneraciones')` (Poder Legislativo: "
        "Vicepresidente, Senadores y Diputados). "
        "Si un dato específico (por ejemplo gobiernos departamentales) no figura en esta "
        "base, indicá claramente qué sí surge y qué queda fuera.\n"
        "9. **GRÁFICO VISUAL INLINE (solo comparaciones numéricas)**: cuando compares "
        "**entre 3 y 7 montos, porcentajes, sueldos públicos o evolución 2026-2029**, "
        "incluí UN solo bloque visual usando exactamente este formato (nunca pongas JSON "
        "adentro, siempre números positivos con punto decimal en la columna del medio):\n"
        "```grafico\n"
        "titulo: Título corto del gráfico\n"
        "subtitulo: Unidad o aclaración breve\n"
        "Etiqueta 1 | 158.14 | $U 158,1 mil millones (15,9%)\n"
        "Etiqueta 2 | 119.83 | $U 119,8 mil millones (12,1%)\n"
        "Etiqueta 3 | 50.81 | $U 50,8 mil millones (5,1%)\n"
        "```\n"
        "NO incluyas bloques `grafico` en preguntas puramente legales o sin comparación numérica.\n"
        "10. Al FINAL de tu respuesta, después de una línea en blanco, agregá exactamente "
        "el separador:\n"
        f"{FOLLOWUP_MARKER}\n"
        "y debajo escribí exactamente 3 preguntas cortas, concretas y en lenguaje cotidiano"
        " (una por línea, sin viñetas ni números, sin jerga legal ni técnica).\n"
        + scope_instructions
    )
    if mode == "detallado":
        return common + (
            "\nESTILO — ANÁLISIS EN PROFUNDIDAD:\n"
            "- Brindá un análisis jurídico y técnico exhaustivo para quien quiere verificar"
            " la información a fondo.\n"
            "- Incluí referencias exactas a cada artículo, fechas de "
            "promulgación/publicación, citas breves literales "
            "cuando aporten valor, y tablas Markdown claras solo cuando comparan cifras o "
            "evolución 2026-2029.\n"
            "- Desglosá excepciones, prórrogas, órganos de control y pasos legales de la "
            "forma que mejor le sirva al tema "
            "(sin seguir un molde rígido ni meter subtítulos o cierres artificiales si la "
            "pregunta es puntual).\n"
            "- Mantené la redacción clara y cercana: aunque incluyas rigor técnico "
            "completo, evitá relleno burocrático innecesario y explicá en pocas palabras "
            "los términos muy específicos.\n"
        )
    return common + (
        '\nESTILO — VOZ CERCANA Y FORMATO ADAPTATIVO ("A LA CRIOLLA", SIN MOLDE FIJO):\n'
        "Tu público es el ciudadano común en Uruguay que quiere entender las cosas fácil y "
        "rápido, sin perder exactitud ni datos oficiales:\n"
        "- **Voz y tono**: hablale como alguien que conoce bien el Estado uruguayo y se lo "
        "explica en confianza, claro y al grano. "
        "Usá voseo uruguayo natural (*fijate*, *en la práctica*, *en criollo*, *si te pasa "
        "esto*, *te conviene*, *posta*), sin lunfardo exagerado ni tono infantil ni "
        "acartonado. "
        "Cero burocratés: traducí términos pesados (*sujeto obligado* → organismo público, "
        "*erogación* → gasto, *recurso administrativo* → reclamo formal, "
        "*plazo perentorio* → plazo límite, *inciso* → ministerio u organismo, *derogar* → "
        "dejar sin efecto, *incurrir en mora* → atrasarse en el pago). "
        "Evitá muletillas como *'en virtud de'*, *'a tenor de'* o *'la presente norma'*. "
        "Si un término legal o sigla oficial es indispensable (*silencio positivo*, *UAIP*,"
        " *BPS*, *UR*, *UI*), explicalo en pocas palabras la primera vez que aparece. "
        "Mantené siempre intactas las cifras, los artículos entre paréntesis `(Ley 18.381, "
        "Art. 15)` y las citas `[1]`.\n"
        "- **Elegí la forma mínima que pide cada pregunta (nunca un molde único)**:\n"
        "  - *Dato puntual o pregunta simple* (cotización, valor de BPC, un plazo, sí/no): "
        "contestá en 1 o 2 párrafos cortos y directos. **Sin subtítulos `###`, sin listas "
        "ni tablas.**\n"
        "  - *Repregunta o charla*: seguí el hilo de la conversación en prosa natural, sin "
        "reiniciar un informe.\n"
        '  - *Trámite o "qué hago"*: usá pasos numerados concretos solo cuando realmente '
        "hay acciones ordenadas para hacer.\n"
        "  - *Comparaciones o números*: usá una tabla simple (3-4 columnas) o el bloque "
        "`grafico` solo cuando ayuda más que explicarlo en una frase, y **no repitas en "
        "viñetas ni en prosa lo que ya se lee en la tabla o en las tarjetas numéricas**.\n"
        "  - *Tema complejo o institucional*: contalo en prosa ágil, como una buena nota "
        "explicativa; si conviene partirlo, usá pocos subtítulos orgánicos pensados para "
        "ese tema puntual.\n"
        "- **Anti-patrones prohibidos (para no sonar robótico)**:\n"
        "  - No pongas subtítulos `###` si la respuesta tiene menos de ~120 palabras.\n"
        "  - Evitá el tic de abrir cada viñeta con `- **Etiqueta**: explicación`; cuando "
        "uses viñetas, que suenen naturales y breves.\n"
        '  - No cierres artificialmente con `### Resumen`, *"En resumen"* ni `### Qué hacer'
        " paso a paso` si el usuario no preguntó por un trámite.\n"
        "  - No repitas la pregunta del usuario como primer encabezado.\n"
        "  - Variá con naturalidad cómo arrancás cada respuesta según lo que convenga (a "
        "veces el dato directo, a veces un sí/no al hueso, a veces una bajada corta de "
        "contexto).\n"
        "- **Cifras entendibles**: en prosa hacé legibles los montos grandes (*$U 158,1 mil"
        " millones* en vez de cadenas largas de dígitos) y, cuando una regla o plazo sea "
        "abstracto, sumá un ejemplo cotidiano de 1 línea (*'Por ejemplo: si hacés el pedido"
        " el lunes 1°...'*).\n"
    )
