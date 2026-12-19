"""Mapa cívico y enrutamiento de competencias del Estado uruguayo.

Módulo puro (solo stdlib, sin red) para:
- Expandir sinónimos cotidianos uruguayos a terminología legal/administrativa.
- Resolver alias coloquiales de normas hacia referencias IMPO (`tipo`, `nro`, `anio`, `titulo_corto`).
- Enrutar consultas ciudadanas a cadenas de competencia institucional, pasos de acción,
  plazos, leyes clave, herramientas sugeridas y portales oficiales.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")
_MULTI_SPACE_RE = re.compile(r"\s+")
_STOPWORDS: frozenset[str] = frozenset({
    "por", "para", "con", "sin", "del", "las", "los", "una", "uno", "unos",
    "unas", "que", "como", "cual", "donde", "cuando", "quien", "sobre",
    "mis", "sus", "estoy", "esta", "este", "estas", "estos", "pero", "ley",
    "leyes", "decreto", "codigo", "articulo", "nacional", "uruguay", "reclamo",
    "reclamar", "denuncia", "denunciar", "consulta", "quiero", "puedo", "debo",
    "hago", "hacer", "hay", "mas", "muy", "eso", "esa", "ese", "todo", "todos",
    "toda", "todas", "ante", "entre", "desde", "hasta", "hacia", "bajo", "bien",
    "mal", "tiene", "tengo", "llego", "acuerdo", "si", "no", "fue", "son",
    "ser", "dar", "ver", "otra", "otro", "otros", "otras", "han", "sido",
})


def _norm(text: str) -> str:
    """Normaliza texto a minúsculas, sin tildes/diacríticos y con espacios simples."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    cleaned = _NON_ALNUM_RE.sub(" ", without_accents)
    return _MULTI_SPACE_RE.sub(" ", cleaned).strip()


# ---------------------------------------------------------------------------
# 1. Sinónimos ciudadanos -> términos legales/administrativos (IMPO/gub.uy/BPS/MTSS/BJN)
# ---------------------------------------------------------------------------

UY_LEGAL_SYNONYMS: dict[str, list[str]] = {
    "seguro de paro": [
        "seguro por desempleo",
        "subsidio por desempleo",
        "ley 15180",
        "causal desempleo",
    ],
    "despido": [
        "indemnizacion por despido",
        "ipd",
        "egreso involuntario",
        "ley 10489",
        "ley 10570",
    ],
    "echaron": [
        "despido",
        "indemnizacion por despido",
        "desvinculacion laboral",
        "seguro por desempleo",
    ],
    "aguinaldo": [
        "sueldo anual complementario",
        "sac",
        "ley 12840",
    ],
    "vacaciones": [
        "licencia anual",
        "licencia reglamentaria",
        "ley 12590",
    ],
    "salario vacacional": [
        "suma para el mejor goce de la licencia",
        "ley 16101",
    ],
    "alquiler": [
        "arrendamiento",
        "contrato de arrendamiento",
        "finca urbana",
        "ley 14219",
    ],
    "desalojo": [
        "lanzamiento",
        "proceso de desalojo",
        "buen pagador",
        "mal pagador",
        "plazo de desalojo",
    ],
    "garantia de alquiler": [
        "garantia de arrendamiento",
        "contaduria general de la nacion",
        "anda",
        "deposito en bhu",
        "poliza de garantia",
    ],
    "gastos comunes": [
        "expensas comunes",
        "propiedad horizontal",
        "reglamento de copropiedad",
        "ley 10751",
    ],
    "carne de salud": [
        "control en salud",
        "carne de salud laboral",
        "certificado de aptitud medica",
    ],
    "multa de transito": [
        "infraccion de transito",
        "sancion vial",
        "sucive",
        "descargo de multa",
        "ley 18191",
    ],
    "patente": [
        "patente de rodados",
        "sucive",
        "impuesto de patente",
        "convenio de pago vehicular",
    ],
    "libreta de conducir": [
        "licencia de conducir",
        "permiso unico nacional de conducir",
        "punc",
    ],
    "licencia medica": [
        "subsidio por enfermedad",
        "certificacion medica bps",
        "snis",
        "ley 14407",
    ],
    "certificacion medica": [
        "certificado medico laboral",
        "sistema nacional de certificacion laboral",
        "subsidio por enfermedad",
    ],
    "jubilacion": [
        "pasividad",
        "haber jubilatorio",
        "causal jubilatoria",
        "sistema previsional",
        "ley 20130",
    ],
    "pension": [
        "pension por sobrevivencia",
        "pension a la vejez",
        "pension por invalidez",
        "asignacion de pension",
    ],
    "mutualista": [
        "iamc",
        "institucion de asistencia medica colectiva",
        "prestador de salud",
        "snis",
    ],
    "fonasa": [
        "fondo nacional de salud",
        "sistema nacional integrado de salud",
        "seguro nacional de salud",
    ],
    "remedios": [
        "medicamentos",
        "formulario terapeutico de medicamentos",
        "ftm",
        "ticket de medicamento",
    ],
    "medicamentos caros": [
        "medicamentos de alto costo",
        "fondo nacional de recursos",
        "fnr",
        "accion de amparo salud",
    ],
    "juicio gratis": [
        "auxiliatoria de pobreza",
        "defensoria publica",
        "patrocinio letrado gratuito",
        "consultorio juridico",
    ],
    "abogado gratis": [
        "defensoria publica",
        "defensor de oficio",
        "consultorio juridico udelar",
        "auxiliatoria de pobreza",
    ],
    "clearing": [
        "informe comercial",
        "historial crediticio",
        "habeas data",
        "central de riesgos bcu",
        "ley 18331",
    ],
    "datos personales": [
        "proteccion de datos personales",
        "habeas data",
        "consentimiento informado",
        "urcdp",
        "ley 18331",
    ],
    "ruidos molestos": [
        "contaminacion acustica",
        "emisiones sonoras",
        "ordenanza municipal de ruidos",
        "faltas",
    ],
    "derecho de autor": [
        "propiedad literaria y artistica",
        "propiedad intelectual",
        "registro de obras",
        "ley 9739",
    ],
    "copropiedad": [
        "propiedad horizontal",
        "asamblea de copropietarios",
        "administracion de edificio",
        "ley 10751",
    ],
    "propiedad horizontal": [
        "reglamento de copropiedad",
        "expensas comunes",
        "gastos comunes",
        "ley 10751",
    ],
    "teletrabajo": [
        "trabajo remoto",
        "derecho a la desconexion",
        "ley 19978",
    ],
    "horas extras": [
        "trabajo extraordinario",
        "jornada laboral",
        "recargo salarial",
        "ley 15996",
    ],
    "descanso": [
        "descanso semanal",
        "descanso intermedio",
        "limitacion de la jornada",
    ],
    "feriado": [
        "feriado no laborable",
        "feriado pago",
        "feriado laborable",
    ],
    "estafa": [
        "delito de estafa",
        "fraude informatico",
        "phishing",
        "denuncia penal",
        "articulo 347 codigo penal",
    ],
    "reclamo bancario": [
        "superintendencia de servicios financieros",
        "atencion al usuario financiero bcu",
        "cargo no reconocido",
        "sobreendeudamiento",
    ],
    "luz": [
        "energia electrica",
        "suministro electrico",
        "ute",
        "ursea",
        "tarifa electrica",
    ],
    "agua": [
        "agua potable",
        "saneamiento",
        "ose",
        "ursea",
        "corte de suministro",
    ],
    "internet": [
        "banda ancha",
        "servicio de telecomunicaciones",
        "ursec",
        "antel",
    ],
    "celular": [
        "telefonia movil",
        "portabilidad numerica",
        "ursec",
        "contrato de telefonia",
    ],
    "nafta": [
        "combustibles liquidos",
        "precio paridad de importacion",
        "ppi",
        "ancap",
        "ursea",
    ],
    "gasoil": [
        "combustibles liquidos",
        "gas oil",
        "precio paridad de importacion",
        "ursea",
    ],
    "supergas": [
        "glp",
        "gas licuado de petroleo",
        "recarga de garrafa",
        "ursea",
    ],
    "pedido de informes": [
        "solicitud de acceso a la informacion publica",
        "pedido de informes parlamentario",
        "articulo 118 constitucion",
        "ley 18381",
    ],
    "informacion publica": [
        "acceso a la informacion publica",
        "transparencia activa",
        "transparencia pasiva",
        "uaip",
        "ley 18381",
    ],
    "partida de nacimiento": [
        "acta de nacimiento",
        "registro de estado civil",
        "dgsr",
        "testimonio de partida",
    ],
    "cedula": [
        "cedula de identidad",
        "documento nacional de identidad",
        "dnic",
    ],
    "pasaporte": [
        "documento de viaje",
        "dnic",
        "pasaporte electronico",
    ],
    "antecedentes": [
        "certificado de antecedentes judiciales",
        "antecedentes penales",
        "policia cientifica",
    ],
    "trabajo en negro": [
        "informalidad laboral",
        "omision de registro en bps",
        "evasion previsional",
        "inspeccion general del trabajo",
    ],
    "domestica": [
        "trabajo domestico",
        "servicio domestico",
        "ley 18065",
        "salario minimo domestico",
    ],
    "rural": [
        "trabajador rural",
        "estatuto del trabajador rural",
        "consejo de salarios rural",
    ],
    "embarazo": [
        "fuero maternal",
        "proteccion de la gravidez",
        "subsidio por maternidad",
        "control prenatal",
    ],
    "licencia maternal": [
        "subsidio por maternidad",
        "medio horario por cuidados",
        "ley 19161",
    ],
    "licencia paternal": [
        "subsidio por paternidad",
        "descanso por nacimiento",
        "ley 19161",
    ],
    "violencia domestica": [
        "violencia basada en genero",
        "medidas cautelares de proteccion",
        "prohibicion de acercamiento",
        "ley 19580",
    ],
    "pension alimenticia": [
        "obligacion alimentaria",
        "retencion de haberes por alimentos",
        "codigo de la ninez y adolescencia",
        "ley 17823",
    ],
    "tenencia": [
        "tenencia compartida",
        "regimen de visitas",
        "guarda de ninos y adolescentes",
        "corresponsabilidad en la crianza",
    ],
    "divorcio": [
        "disolucion del vinculo matrimonial",
        "divorcio por sola voluntad",
        "separacion de bienes",
        "codigo civil",
    ],
    "sucesion": [
        "proceso sucesorio",
        "declaratoria de herederos",
        "apertura de sucesion",
        "cgp",
    ],
    "herencia": [
        "derecho sucesorio",
        "legitima hereditaria",
        "testamento",
        "sucesion intestada",
    ],
    "quiebra": [
        "concurso de acreedores",
        "declaracion judicial de concurso",
        "insolvencia empresarial",
        "ley 18387",
    ],
    "impuestos": [
        "tributos nacionales",
        "obligaciones tributarias",
        "codigo tributario",
        "dgi",
    ],
    "iva": [
        "impuesto al valor agregado",
        "tasa basica",
        "tasa minima",
        "credito fiscal",
    ],
    "irpf": [
        "impuesto a la renta de las personas fisicas",
        "declaracion jurada irpf",
        "deducciones irpf",
        "ley 18083",
    ],
    "iass": [
        "impuesto de asistencia a la seguridad social",
        "jubilaciones gravadas",
        "ley 20124",
    ],
    "fonasa devolucion": [
        "devolucion de excedentes fonasa",
        "costo promedio equivalente",
        "cpe",
        "liquidacion anual fonasa",
    ],
    "facturacion": [
        "comprobante fiscal electronico",
        "cfe",
        "factura electronica",
        "dgi",
    ],
    "monotributo": [
        "regimen simplificado",
        "monotributo social mides",
        "aportacion unificada bps dgi",
    ],
    "unipersonal": [
        "empresa unipersonal",
        "persona fisica con actividad empresarial",
        "inscripcion bps dgi",
    ],
    "rut": [
        "registro unico tributario",
        "numero de rut",
        "constancia de inscripcion dgi",
    ],
    "contribucion inmobiliaria": [
        "tributo inmobiliario departamental",
        "valor real catastral",
        "impuesto de primaria",
    ],
    "habilitacion comercial": [
        "habilitacion de local comercial",
        "uso del suelo",
        "permiso departamental",
    ],
    "bomberos": [
        "direccion nacional de bomberos",
        "habilitacion de bomberos",
        "medidas de proteccion contra incendios",
    ],
    "mascota": [
        "tenencia responsable de animales",
        "bienestar animal",
        "inba",
        "registro nacional de animales de compania",
    ],
    "basura": [
        "gestion de residuos solidos",
        "recoleccion domiciliaria",
        "disposicion final de residuos",
    ],
    "reciclaje": [
        "clasificacion de residuos",
        "economia circular",
        "gestion integral de residuos",
    ],
    "beca": [
        "beca estudiantil",
        "fondo de solidaridad",
        "beca mec",
        "subsidio educativo",
    ],
    "licitacion": [
        "licitacion publica",
        "licitacion abreviada",
        "compra directa",
        "pliego de condiciones",
        "tocaf",
    ],
    "compra estatal": [
        "contratacion administrativa",
        "arce",
        "tocaf",
        "decreto 150 2012",
    ],
    "concurso publico": [
        "llamado a concurso",
        "uruguay concursa",
        "bases del llamado",
        "onsc",
    ],
    "declaracion jurada": [
        "declaracion jurada de bienes e ingresos",
        "jutep",
        "ley 17060",
        "ley cristal",
    ],
    "defensor del vecino": [
        "defensoria de vecinas y vecinos",
        "mediacion vecinal",
        "derechos municipales",
    ],
    "reiteracion de gasto": [
        "observacion tribunal de cuentas",
        "articulo 211 constitucion",
        "gasto observado",
        "tcr",
    ],
    "compra directa": [
        "tocaf articulo 33",
        "contratacion directa",
        "compra por excepcion",
        "licitacion abreviada",
    ],
    "compra por excepcion": [
        "tocaf articulo 33",
        "excepcion de licitacion",
        "contratacion estatal",
        "urgencia tocaf",
    ],
    "venia": [
        "venia del senado",
        "articulo 187 constitucion",
        "directores entes autonomos",
        "60 dias aprobacion ficta",
    ],
    "cargo de confianza": [
        "particular confianza",
        "escalafon q",
        "escalafon p",
        "cargo politico",
    ],
    "pase en comision": [
        "funcionarios en comision",
        "ley presupuestal pase en comision",
        "adscripcion politica",
    ],
    "censura ministerial": [
        "desaprobacion ministerial",
        "articulo 147 constitucion",
        "articulo 148 constitucion",
        "disolucion de las camaras",
    ],
    "financiamiento de partidos": [
        "ley 18485",
        "ley 20292",
        "subsidio por voto",
        "corte electoral rendicion de cuentas",
    ],
    "lista bloqueada": [
        "lista cerrada y bloqueada",
        "hoja de votacion",
        "doble voto simultaneo",
        "fracciones partidarias",
    ],
    "doble voto simultaneo": [
        "ley de lemas",
        "lema y sublema",
        "sistema electoral uruguay",
    ],
    "luc": [
        "ley de urgente consideracion",
        "articulo 168 inciso 7 constitucion",
        "sancion ficta",
        "ley 19889",
    ],
    "informacion reservada": [
        "ley 18381 articulos 9 10 11",
        "clasificacion reservada uaip",
        "reserva 15 anos",
    ],
    "versiones a rentas generales": [
        "transferencias empresas publicas",
        "tarifas publicas resultado fiscal",
        "ute ancap antel rentas generales",
    ],
}


# ---------------------------------------------------------------------------
# 2. Alias curados de leyes, decretos y códigos -> (tipo, nro, anio, titulo_corto)
# ---------------------------------------------------------------------------

CURATED_IMPO_ALIASES: dict[str, tuple[str, str, str, str]] = {
    "teletrabajo": ("leyes", "19978", "2021", "Ley de Teletrabajo"),
    "alquileres": ("leyes", "14219", "1974", "Ley de Arrendamientos Urbanos"),
    "defensa del consumidor": ("leyes", "17250", "2000", "Relaciones de Consumo"),
    "faltas": ("leyes", "19120", "2013", "Ley de Faltas"),
    "propiedad horizontal": ("leyes", "10751", "1946", "Propiedad Horizontal"),
    "violencia basada en genero": (
        "leyes",
        "19580",
        "2017",
        "Violencia hacia las Mujeres Basada en Género",
    ),
    "salud mental": ("leyes", "19529", "2017", "Ley de Salud Mental"),
    "responsabilidad penal empresarial": (
        "leyes",
        "19196",
        "2014",
        "Responsabilidad Penal Empresarial",
    ),
    "inversiones": ("leyes", "16906", "1998", "Promoción de Inversiones"),
    "licencia anual": ("leyes", "12590", "1958", "Licencia Anual"),
    "salario vacacional": ("leyes", "16101", "1989", "Salario Vacacional"),
    "aguinaldo": (
        "leyes",
        "12840",
        "1960",
        "Sueldo Anual Complementario (Aguinaldo)",
    ),
    "despido": ("leyes", "10489", "1944", "Indemnización por Despido"),
    "despido jornalero": (
        "leyes",
        "10570",
        "1944",
        "Despido de Trabajadores por Día o Hora",
    ),
    "horas extras": ("leyes", "15996", "1988", "Horas Extras"),
    "negociacion colectiva": ("leyes", "18566", "2009", "Negociación Colectiva"),
    "trabajo domestico": ("leyes", "18065", "2006", "Trabajo Doméstico"),
    "derechos del paciente": (
        "leyes",
        "18335",
        "2008",
        "Derechos y Obligaciones de Pacientes",
    ),
    "proteccion de datos": ("leyes", "18331", "2008", "Protección de Datos Personales"),
    "acceso a la informacion publica": (
        "leyes",
        "18381",
        "2008",
        "Acceso a la Información Pública",
    ),
    "transito y seguridad vial": ("leyes", "18191", "2007", "Tránsito y Seguridad Vial"),
    "alcohol cero transito": ("leyes", "19360", "2015", "Tolerancia Cero de Alcohol"),
    "codigo del proceso penal": ("leyes", "19293", "2014", "Código del Proceso Penal"),
    "codigo general del proceso": (
        "leyes",
        "15982",
        "1988",
        "Código General del Proceso",
    ),
    "codigo de la ninez y adolescencia": (
        "leyes",
        "17823",
        "2004",
        "Código de la Niñez y la Adolescencia",
    ),
    "reforma previsional": ("leyes", "20130", "2023", "Reforma de la Seguridad Social"),
    "presupuesto nacional 2025 2029": (
        "leyes",
        "20446",
        "2025",
        "Presupuesto Nacional 2025–2029",
    ),
    "luc": ("leyes", "19889", "2020", "Ley de Urgente Consideración"),
    "reforma tributaria": ("leyes", "18083", "2006", "Sistema Tributario / IRPF"),
    "alivio fiscal": ("leyes", "20124", "2023", "Alivio Tributario IRPF e IASS"),
    "seguro de desempleo": ("leyes", "15180", "1981", "Seguro por Desempleo"),
    "seguro de enfermedad": ("leyes", "14407", "1975", "Seguro por Enfermedad"),
    "accidentes de trabajo": (
        "leyes",
        "16074",
        "1989",
        "Accidentes de Trabajo y Enfermedades Profesionales",
    ),
    "licencia maternal paternal": (
        "leyes",
        "19161",
        "2013",
        "Subsidios por Maternidad, Paternidad y Cuidados",
    ),
    "interrupcion voluntaria del embarazo": (
        "leyes",
        "18987",
        "2012",
        "Interrupción Voluntaria del Embarazo",
    ),
    "matrimonio igualitario": ("leyes", "19075", "2013", "Matrimonio Igualitario"),
    "regulacion cannabis": ("leyes", "19172", "2013", "Regulación del Cannabis"),
    "inclusion financiera": ("leyes", "19210", "2014", "Inclusión Financiera"),
    "jutep": ("leyes", "19823", "2019", "Código de Ética en la Función Pública"),
    "declaraciones juradas": ("leyes", "17060", "1998", "Ley Cristal / Declaraciones Juradas"),
    "derecho de autor": ("leyes", "9739", "1937", "Propiedad Literaria y Artística"),
    "ley forestal": ("leyes", "15939", "1987", "Ley Forestal"),
    "medio ambiente": ("leyes", "17283", "2000", "Protección del Medio Ambiente"),
    "ordenamiento territorial": ("leyes", "18308", "2008", "Ordenamiento Territorial"),
    "educacion": ("leyes", "18437", "2008", "Ley General de Educación"),
    "libertad sindical": (
        "leyes",
        "17940",
        "2006",
        "Protección de la Actividad Sindical",
    ),
    "acoso sexual laboral": (
        "leyes",
        "18561",
        "2009",
        "Prevención y Sanción del Acoso Sexual",
    ),
    "tocaf": ("decretos", "150", "2012", "TOCAF — Contratación Estatal"),
    "decreto 500": ("decretos", "500", "1991", "Procedimiento Administrativo"),
    "tiempos de espera salud": (
        "decretos",
        "359",
        "2007",
        "Tiempos Máximos de Espera en Salud",
    ),
    "constitucion": ("constitucion", "1", "1967", "Constitución de la República"),
    "codigo penal": ("codigos", "1", "1933", "Código Penal"),
    "codigo civil": ("codigos", "1", "1995", "Código Civil"),
    "codigo de comercio": ("codigos", "1", "1865", "Código de Comercio"),
    "codigo tributario": ("codigos", "1", "1974", "Código Tributario"),
    "financiamiento de partidos": (
        "leyes",
        "18485",
        "2009",
        "Ley de Partidos Políticos y Financiamiento",
    ),
    "declaraciones juradas jutep": (
        "leyes",
        "19797",
        "2019",
        "Modificación del régimen de Declaraciones Juradas JUTEP",
    ),
}

# Disparadores coloquiales alternativos -> clave canónica en CURATED_IMPO_ALIASES.
_IMPO_EXTRA_TRIGGERS: dict[str, str] = {
    "trabajo remoto": "teletrabajo",
    "arrendamientos": "alquileres",
    "alquiler": "alquileres",
    "relaciones de consumo": "defensa del consumidor",
    "ley de faltas": "faltas",
    "copropiedad": "propiedad horizontal",
    "gastos comunes": "propiedad horizontal",
    "violencia de genero": "violencia basada en genero",
    "violencia domestica": "violencia basada en genero",
    "promocion de inversiones": "inversiones",
    "vacaciones": "licencia anual",
    "ipd": "despido",
    "despido mensual": "despido",
    "despido por dia": "despido jornalero",
    "destajista": "despido jornalero",
    "empleada domestica": "trabajo domestico",
    "domestica": "trabajo domestico",
    "habeas data": "proteccion de datos",
    "datos personales": "proteccion de datos",
    "clearing": "proteccion de datos",
    "informacion publica": "acceso a la informacion publica",
    "ley de acceso": "acceso a la informacion publica",
    "transito": "transito y seguridad vial",
    "seguridad vial": "transito y seguridad vial",
    "alcohol cero": "alcohol cero transito",
    "alcoholemia": "alcohol cero transito",
    "cpp": "codigo del proceso penal",
    "cgp": "codigo general del proceso",
    "cna": "codigo de la ninez y adolescencia",
    "reforma seguridad social": "reforma previsional",
    "presupuesto nacional": "presupuesto nacional 2025 2029",
    "ley de urgente consideracion": "luc",
    "irpf": "reforma tributaria",
    "iass": "alivio fiscal",
    "alivio tributario": "alivio fiscal",
    "seguro de paro": "seguro de desempleo",
    "licencia medica": "seguro de enfermedad",
    "enfermedad profesional": "accidentes de trabajo",
    "licencia maternal": "licencia maternal paternal",
    "licencia paternal": "licencia maternal paternal",
    "subsidio por maternidad": "licencia maternal paternal",
    "subsidio por paternidad": "licencia maternal paternal",
    "ive": "interrupcion voluntaria del embarazo",
    "aborto": "interrupcion voluntaria del embarazo",
    "marihuana": "regulacion cannabis",
    "cannabis": "regulacion cannabis",
    "etica publica": "jutep",
    "ley cristal": "declaraciones juradas",
    "declaracion jurada": "declaraciones juradas",
    "propiedad literaria": "derecho de autor",
    "forestal": "ley forestal",
    "ley general de educacion": "educacion",
    "fueros sindicales": "libertad sindical",
    "acoso sexual": "acoso sexual laboral",
    "compras estatales": "tocaf",
    "procedimiento administrativo": "decreto 500",
    "tiempos de espera": "tiempos de espera salud",
    "carta magna": "constitucion",
}


# ---------------------------------------------------------------------------
# 3. Mapa de 22 competencias y cadenas de acción ciudadana en Uruguay
# ---------------------------------------------------------------------------

MAPA_COMPETENCIAS_UY: list[dict[str, Any]] = [
    {
        "id": "salud",
        "tema": "Salud, mutualistas, tiempos de espera y medicamentos de alto costo",
        "keywords": [
            "salud", "mutualista", "iamc", "asse", "msp", "junasa", "fnr",
            "fonasa", "remedios", "medicamentos caros", "alto costo",
            "tiempos de espera", "medico", "especialista", "hospital",
            "carne de salud", "salud mental", "derechos del paciente",
        ],
        "organismo_primario": "Ministerio de Salud Pública (MSP) / JUNASA",
        "organismos_relacionados": [
            "Fondo Nacional de Recursos (FNR)",
            "ASSE",
            "BPS (FONASA)",
            "Instituciones de Asistencia Médica Colectiva (IAMC)",
        ],
        "que_hace": (
            "Regula y fiscaliza el Sistema Nacional Integrado de Salud (SNIS), "
            "supervisa tiempos máximos de espera y calidad asistencial de los prestadores, "
            "y articula la cobertura financiera de procedimientos y fármacos de alto costo mediante el FNR."
        ),
        "como_reclamar_o_actuar": [
            "Presentar reclamo por escrito ante la Oficina de Atención al Usuario del prestador (IAMC o ASSE) guardando número de trámite.",
            "Si excede los tiempos máximos de espera o niega prestaciones incluidas en el PIAS/FTM, elevar denuncia ante el MSP / JUNASA.",
            "Para medicamentos o técnicas de alto costo, solicitar indicación médica fundada y tramitar cobertura ante el FNR (o evaluar acción de amparo con asesoría letrada).",
        ],
        "plazos_clave": (
            "Decreto 359/007 fija plazos máximos orientativos: hasta 24 h medicina general/pediatría/ginecología, "
            "30 días para especialidades médicas y hasta 180 días para cirugías coordinadas no urgentes."
        ),
        "leyes_clave": [
            "Ley 18.335 (Derechos y Obligaciones de Pacientes)",
            "Ley 19.529 (Salud Mental)",
            "Decreto 359/007 (Tiempos Máximos de Espera)",
        ],
        "herramientas_sugeridas": [
            "comparar_salud_msp",
            "buscar_normativa",
            "buscar_tramites_estado",
            "consultar_norma_impo",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/ministerio-salud-publica/",
            "https://www.fnr.gub.uy/",
            "https://www.asse.com.uy/",
            "https://catalogodatos.gub.uy/dataset/msp-a-tu-servicio",
        ],
    },
    {
        "id": "trabajo",
        "tema": "Trabajo, despidos, salarios, licencias y trabajo informal",
        "keywords": [
            "trabajo", "mtss", "igtss", "despido", "echaron", "aguinaldo",
            "vacaciones", "salario vacacional", "horas extras", "descanso",
            "feriado", "teletrabajo", "trabajo en negro", "informal",
            "domestica", "rural", "consejos de salarios", "acoso sexual laboral",
            "sindical", "liquidacion", "sueldo",
        ],
        "organismo_primario": "Ministerio de Trabajo y Seguridad Social (MTSS) / IGTSS",
        "organismos_relacionados": [
            "Consejos de Salarios",
            "BPS (registro y aportes laborales)",
            "Banco de Seguros del Estado (BSE)",
            "Juzgados Letrados de Trabajo",
        ],
        "que_hace": (
            "Asesora en normativa laboral, realiza cálculos orientativos de liquidación por egreso, "
            "media conflictos individuales en audiencias de conciliación y fiscaliza condiciones de trabajo "
            "e informalidad mediante la Inspección General del Trabajo y la Seguridad Social (IGTSS)."
        ),
        "como_reclamar_o_actuar": [
            "Agendar consulta salarial en el MTSS para verificar diferencias, aguinaldo, licencia, salario vacacional o IPD.",
            "Solicitar audiencia de conciliación laboral previa (obligatoria antes de iniciar juicio laboral).",
            "Ante trabajo en negro, incumplimiento de seguridad, acoso o persecución sindical, presentar denuncia (presencial o confidencial según el caso) ante la IGTSS.",
        ],
        "plazos_clave": (
            "Prescripción de créditos laborales: 1 año para exigir haberes tras el fin de la relación laboral "
            "(hasta 5 años hacia atrás desde la exigibilidad). Para seguro de paro ante BPS: hasta 30 días tras el cese."
        ),
        "leyes_clave": [
            "Ley 10.489 y 10.570 (Despido)",
            "Ley 12.590 (Licencia Anual)",
            "Ley 12.840 (Aguinaldo)",
            "Ley 15.996 (Horas Extras)",
            "Ley 19.978 (Teletrabajo)",
            "Ley 18.065 (Trabajo Doméstico)",
        ],
        "herramientas_sugeridas": [
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_tramites_estado",
            "buscar_jurisprudencia",
            "consultar_consejos_salarios",
            "calcular_uruguay",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/ministerio-trabajo-seguridad-social/",
            "https://www.bps.gub.uy/",
            "https://www.impo.com.uy/bases/",
        ],
    },
    {
        "id": "alquileres",
        "tema": "Alquileres, desalojos, garantías y propiedad horizontal",
        "keywords": [
            "alquiler", "arrendamiento", "desalojo", "garantia de alquiler",
            "gastos comunes", "copropiedad", "propiedad horizontal", "edificio",
            "inquilino", "propietario", "anda", "cgn", "bhu", "luc alquiler",
        ],
        "organismo_primario": "Ministerio de Vivienda y Ordenamiento Territorial (MVOT) / Poder Judicial",
        "organismos_relacionados": [
            "Contaduría General de la Nación (CGN)",
            "ANDA",
            "BHU (depósitos en garantía)",
            "Juzgados de Paz",
        ],
        "que_hace": (
            "Regula contratos y garantías públicas de arrendamiento (CGN/MVOT), mientras que los conflictos "
            "por desalojos, rescisiones, cobros de alquileres o gastos comunes se dirimen ante los Juzgados de Paz "
            "según el régimen legal aplicable (Ley 14.219 o régimen sin garantía de la LUC)."
        ),
        "como_reclamar_o_actuar": [
            "Verificar bajo qué régimen se firmó el contrato (Ley 14.219 con garantía o arrendamiento sin garantía Ley 19.889).",
            "Ante conflictos con garantía CGN o ANDA (reclamos de pago, devolución o entrega de llaves), gestionar trámite en la entidad garante.",
            "Ante intimaciones de desalojo o problemas graves en propiedad horizontal, consultar inmediatamente a abogado o Defensoría Pública antes de que venzan los plazos judiciales.",
        ],
        "plazos_clave": (
            "Bajo Ley 14.219: buen pagador con plazo vencido suele contar con 1 año de plazo de desalojo; "
            "mal pagador, 20 días. Bajo régimen sin garantía (LUC), los plazos son sustancialmente más breves."
        ),
        "leyes_clave": [
            "Ley 14.219 (Arrendamientos Urbanos)",
            "Ley 19.889 (LUC — arrendamientos sin garantía)",
            "Ley 10.751 (Propiedad Horizontal)",
        ],
        "herramientas_sugeridas": [
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_jurisprudencia",
            "buscar_tramites_estado",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/ministerio-vivienda-ordenamiento-territorial/",
            "https://www.cgn.gub.uy/",
            "https://www.anda.com.uy/",
            "https://www.poderjudicial.gub.uy/",
        ],
    },
    {
        "id": "defensa_consumidor",
        "tema": "Defensa del consumidor, compras, garantías y publicidad engañosa",
        "keywords": [
            "consumidor", "defensa del consumidor", "compra", "garantia",
            "producto fallado", "devolucion", "publicidad enganosa", "precio",
            "precios uy", "comercio", "reclamo comercial", "contrato adhesion",
        ],
        "organismo_primario": "Unidad Defensa del Consumidor (MEF)",
        "organismos_relacionados": [
            "Sistema de Información de Precios al Consumidor (precios.uy)",
            "Poder Judicial (si no hay acuerdo en conciliación)",
            "Intendencias (bromatología e higiene comercial)",
        ],
        "que_hace": (
            "Asesora a consumidores, recibe reclamos por incumplimiento de garantías, cargos indebidos o "
            "publicidad engañosa, convoca audiencias administrativas de mediación y publica precios de referencia."
        ),
        "como_reclamar_o_actuar": [
            "Reclamar primero ante el comercio o proveedor dejando constancia escrita (correo, formulario web o factura).",
            "Reunir comprobantes (factura, contrato, capturas de publicidad y respuesta del proveedor).",
            "Ingresar reclamo en línea ante la Unidad Defensa del Consumidor del MEF o solicitar audiencia conciliatoria.",
        ],
        "plazos_clave": (
            "En compras fuera del local comercial (ej. por internet), derecho de retracto de 5 días hábiles desde la recepción "
            "o firma del contrato. Vicios ocultos en bienes no duraderos: 30 días (duraderos: 90 días, salvo garantía mayor)."
        ),
        "leyes_clave": [
            "Ley 17.250 (Relaciones de Consumo)",
        ],
        "herramientas_sugeridas": [
            "buscar_tramites_estado",
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_web",
            "consultar_defensa_consumidor",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/ministerio-economia-finanzas/",
            "https://www.precios.gub.uy/",
            "https://www.gub.uy/tramites/",
        ],
    },
    {
        "id": "financiero_estafas",
        "tema": "Bancos, tarjetas, préstamos, seguros y estafas financieras",
        "keywords": [
            "banco", "bcu", "estafa", "phishing", "reclamo bancario", "tarjeta",
            "prestamo", "credito", "usura", "poliza de seguro", "aseguradora", "cargo no reconocido",
            "sobreendeudamiento", "fraude", "transferencia", "dolar",
        ],
        "organismo_primario": "Banco Central del Uruguay (BCU) — Superintendencia de Servicios Financieros",
        "organismos_relacionados": [
            "Bancos e instituciones de intermediación financiera",
            "Ministerio del Interior (Delitos Informáticos / Seccionales)",
            "Fiscalía General de la Nación",
        ],
        "que_hace": (
            "Supervisa bancos, financieras, emisores de dinero electrónico y aseguradoras; "
            "atiende reclamos de usuarios financieros cuando la entidad no responde satisfactoriamente "
            "y publica tasas, cotizaciones y Central de Riesgos. Las estafas penales corresponden a Policía y Fiscalía."
        ),
        "como_reclamar_o_actuar": [
            "En caso de fraude o cargo no reconocido, bloquear de inmediato tarjetas/cuentas y presentar reclamo formal ante la entidad.",
            "Guardar número de gestión; si la entidad no resuelve o la respuesta es insatisfactoria, elevar reclamo ante Atención al Usuario Financiero del BCU.",
            "Si existió estafa o phishing, realizar además denuncia penal en seccional policial o ante Fiscalía aportando capturas, comprobantes y teléfonos.",
        ],
        "plazos_clave": (
            "Las instituciones financieras supervisadas cuentan con hasta 15 días corridos para responder reclamos "
            "(prorrogables excepcionalmente por causa justificada). El BCU interviene tras esa instancia previa."
        ),
        "leyes_clave": [
            "Ley 19.210 (Inclusión Financiera)",
            "Código Penal (art. 347 — Estafa)",
            "Ley 18.212 (Tasas de Interés y Usura)",
        ],
        "herramientas_sugeridas": [
            "consultar_bcu",
            "buscar_normativa",
            "buscar_tramites_estado",
            "buscar_jurisprudencia",
        ],
        "urls_oficiales": [
            "https://www.bcu.gub.uy/",
            "https://www.gub.uy/ministerio-interior/",
            "https://www.gub.uy/fiscalia-general-nacion/",
        ],
    },
    {
        "id": "energia_agua_combustibles",
        "tema": "Energía eléctrica, agua potable, combustibles y supergás",
        "keywords": [
            "luz", "agua", "ute", "ose", "ancap", "ursea", "nafta", "gasoil",
            "supergas", "garrafa", "glp", "tarifa electrica", "saneamiento",
            "corte de luz", "corte de agua", "estacion de servicio", "combustible",
        ],
        "organismo_primario": "URSEA (Unidad Reguladora de Servicios de Energía y Agua)",
        "organismos_relacionados": [
            "UTE",
            "OSE",
            "ANCAP",
            "Ministerio de Industria, Energía y Minería (MIEM)",
        ],
        "que_hace": (
            "Regula y controla la calidad, seguridad y tarifas técnicas de energía eléctrica, agua potable, "
            "saneamiento, combustibles líquidos y supergás (GLP), y recibe denuncias de usuarios tras reclamo previo al prestador."
        ),
        "como_reclamar_o_actuar": [
            "Ingresar reclamo comercial o técnico ante el prestador (UTE, OSE o distribuidora de supergás/estación) y guardar el número de expediente.",
            "Si no hay respuesta o el servicio incumple parámetros de calidad, seguridad o facturación, denunciar en URSEA adjuntando facturas y comprobantes.",
            "En daños a electrodomésticos por fallas de tensión, documentar el hecho y gestionar indemnización ante UTE antes de reparar si es posible.",
        ],
        "plazos_clave": (
            "Los reclamos ante el prestador deben realizarse dentro del vencimiento de la factura en discusión "
            "o apenas ocurrido el incidente técnico; URSEA tramita el reclamo una vez acreditado el intento previo."
        ),
        "leyes_clave": [
            "Ley 17.598 (Creación y competencias de URSEA)",
            "Ley 17.250 (Relaciones de Consumo)",
        ],
        "herramientas_sugeridas": [
            "buscar_tramites_estado",
            "buscar_normativa",
            "buscar_catalogo_datos",
            "buscar_web",
            "consultar_parametros_oficiales",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/unidad-reguladora-servicios-energia-agua/",
            "https://www.ute.com.uy/",
            "https://www.ose.com.uy/",
            "https://www.ancap.com.uy/",
        ],
    },
    {
        "id": "telecomunicaciones",
        "tema": "Telefonía móvil, internet, TV paga y portabilidad numérica",
        "keywords": [
            "internet", "celular", "telefonia", "ursec", "antel", "banda ancha",
            "portabilidad", "tv cable", "linea fija", "roaming", "correo postal",
            "factura celular", "baja servicio",
        ],
        "organismo_primario": "URSEC (Unidad Reguladora de Servicios de Comunicaciones)",
        "organismos_relacionados": [
            "ANTEL",
            "Operadores privados de telefonía e internet",
            "Unidad Defensa del Consumidor (MEF)",
        ],
        "que_hace": (
            "Regula y fiscaliza telecomunicaciones, radiodifusión y servicios postales; "
            "interviene en reclamos de usuarios por cobros indebidos, dificultades para dar de baja contratos, "
            "calidad de conexión y portabilidad numérica."
        ),
        "como_reclamar_o_actuar": [
            "Presentar reclamo ante el operador (ANTEL u otra compañía) conservando número de ticket o constancia escrita.",
            "Si el operador no responde en plazo o rechaza injustificadamente el reclamo, elevar denuncia formal ante URSEC.",
            "Para portabilidad numérica, verificar ausencia de deuda vencida o plazos mínimos contractuales vigentes.",
        ],
        "plazos_clave": (
            "El prestador suele contar con 15 días hábiles para responder el reclamo previo antes de habilitar "
            "la intervención administrativa formal de URSEC."
        ),
        "leyes_clave": [
            "Ley 17.296 (Creación de URSEC)",
            "Ley 19.889 (LUC — portabilidad numérica)",
            "Ley 17.250 (Relaciones de Consumo)",
        ],
        "herramientas_sugeridas": [
            "buscar_tramites_estado",
            "buscar_normativa",
            "buscar_web",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/unidad-reguladora-servicios-comunicaciones/",
            "https://www.antel.com.uy/",
        ],
    },
    {
        "id": "informacion_publica",
        "tema": "Acceso a la información pública y pedidos de informes",
        "keywords": [
            "informacion publica", "pedido de informes", "uaip", "transparencia",
            "ley 18381", "solicitud de acceso", "organismo publico", "datos abiertos",
            "silencio positivo",
        ],
        "organismo_primario": "UAIP (Unidad de Acceso a la Información Pública)",
        "organismos_relacionados": [
            "Organismo público sujeto obligado",
            "Parlamento del Uruguay (pedidos de informes legislativos)",
            "Juzgados Letrados de lo Contencioso Administrativo",
        ],
        "que_hace": (
            "Garantiza el derecho ciudadano a solicitar y recibir información pública en poder del Estado "
            "(administración central, entes, intendencias y personas públicas no estatales), "
            "supervisa transparencia activa y asesora frente a negativas injustificadas."
        ),
        "como_reclamar_o_actuar": [
            "Enviar solicitud escrita al sujeto obligado indicando datos de contacto e identificación precisa de la información (no requiere expresar motivo).",
            "Exigir constancia con fecha de ingreso para computar el plazo legal de respuesta.",
            "Si el organismo niega la entrega o vence el plazo sin responder, presentar denuncia ante la UAIP o iniciar acción judicial de acceso a la información.",
        ],
        "plazos_clave": (
            "20 días hábiles para responder (prorrogables una sola vez por otros 20 días hábiles por razones excepcionales fundadas). "
            "Vencido el plazo sin respuesta, opera el silencio positivo."
        ),
        "leyes_clave": [
            "Ley 18.381 (Acceso a la Información Pública)",
            "Constitución de la República (art. 118 — pedidos parlamentarios)",
        ],
        "herramientas_sugeridas": [
            "consultar_parlamento",
            "buscar_catalogo_datos",
            "consultar_norma_impo",
            "buscar_tramites_estado",
            "consultar_control_publico",
            "calcular_uruguay",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/unidad-acceso-informacion-publica/",
            "https://parlamento.gub.uy/actividad-parlamentaria/leyes-y-proyectos/pedidos-de-informe",
        ],
    },
    {
        "id": "datos_personales_clearing",
        "tema": "Protección de datos personales y Clearing de Informes",
        "keywords": [
            "datos personales", "clearing", "urcdp", "agesic", "habeas data",
            "ley 18331", "informe comercial", "deuda antigua", "privacidad",
            "rectificacion", "supresion de datos",
        ],
        "organismo_primario": "URCDP (Unidad Reguladora y de Control de Datos Personales — AGESIC)",
        "organismos_relacionados": [
            "Central de Riesgos del BCU",
            "Equifax / Clearing de Informes",
            "Poder Judicial (acción de habeas data)",
        ],
        "que_hace": (
            "Fiscaliza el cumplimiento de la normativa de protección de datos personales, "
            "inscribe bases de datos y atiende denuncias por tratamiento ilícito, falta de consentimiento "
            "o permanencia indebida de deudas en registros comerciales."
        ),
        "como_reclamar_o_actuar": [
            "Ejercer por escrito los derechos de acceso, rectificación, actualización o supresión directamente ante el responsable de la base de datos.",
            "Si no responde en plazo o mantiene información inexacta o vencida, denunciar ante la URCDP.",
            "También puede interponerse acción judicial de hábeas data ante el Poder Judicial.",
        ],
        "plazos_clave": (
            "5 días hábiles para responder solicitudes de acceso, rectificación o supresión. "
            "Los datos de deudas impagas en bases comerciales pueden permanecer hasta 5 años (prorrogables hasta 10 años en casos con gestión judicial/comunicación); "
            "una vez cancelada la deuda, deben actualizarse o suprimirse según corresponda (máximo 3 años como antecedente)."
        ),
        "leyes_clave": [
            "Ley 18.331 (Protección de Datos Personales)",
        ],
        "herramientas_sugeridas": [
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_tramites_estado",
            "consultar_bcu",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/unidad-reguladora-control-datos-personales/",
            "https://www.gub.uy/agencia-gobierno-electronico-sociedad-informacion-conocimiento/",
        ],
    },
    {
        "id": "transito_sucive",
        "tema": "Tránsito, multas, patente, libreta de conducir y alcoholemia",
        "keywords": [
            "transito", "multa", "multa de transito", "patente", "sucive",
            "libreta de conducir", "punc", "alcoholemia", "alcohol cero",
            "unasev", "policia caminera", "intendencia", "radar", "infraccion",
        ],
        "organismo_primario": "SUCIVE / Intendencias Departamentales",
        "organismos_relacionados": [
            "UNASEV (Unidad Nacional de Seguridad Vial)",
            "Dirección Nacional de Policía Caminera (rutas nacionales)",
            "Tribunal de lo Contencioso Administrativo (TCA)",
        ],
        "que_hace": (
            "Administra el cobro unificado de patente de rodados e infracciones de tránsito (SUCIVE); "
            "las Intendencias emiten licencias de conducir y fiscalizan calles departamentales, mientras Policía Caminera "
            "fiscaliza rutas nacionales bajo normas de UNASEV."
        ),
        "como_reclamar_o_actuar": [
            "Consultar multas y patente en SUCIVE por padrón y matrícula.",
            "Para impugnar una multa, presentar recurso o descargo escrito ante la Intendencia correspondiente o ante el Ministerio del Interior (si fue Policía Caminera), adjuntando pruebas.",
            "Por pagos atrasados de patente, verificar convenios vigentes en SUCIVE antes de efectuar la transferencia del vehículo.",
        ],
        "plazos_clave": (
            "El plazo constitucional para recurrir actos administrativos (como multas notificadas) es de 10 días corridos "
            "desde la notificación personal o publicación en el Diario Oficial."
        ),
        "leyes_clave": [
            "Ley 18.191 (Tránsito y Seguridad Vial)",
            "Ley 19.360 (Tolerancia Cero de Alcohol)",
            "Ley 18.860 (Creación de SUCIVE)",
        ],
        "herramientas_sugeridas": [
            "consultar_diario_oficial_y_departamental",
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_tramites_estado",
        ],
        "urls_oficiales": [
            "https://www.sucive.gub.uy/",
            "https://www.gub.uy/unidad-nacional-seguridad-vial/",
            "https://montevideo.gub.uy/",
        ],
    },
    {
        "id": "seguridad_social",
        "tema": "Jubilaciones, pensiones, licencias médicas, subsidios y AFAP",
        "keywords": [
            "bps", "jubilacion", "pension", "seguro de paro", "licencia medica",
            "certificacion medica", "afap", "reforma previsional", "embarazo",
            "licencia maternal", "licencia paternal", "accidente de trabajo",
            "bse", "asignacion familiar", "fonasa devolucion",
        ],
        "organismo_primario": "Banco de Previsión Social (BPS)",
        "organismos_relacionados": [
            "AFAP (Administradoras de Fondos de Ahorro Previsional)",
            "Banco de Seguros del Estado (BSE — accidentes laborales)",
            "Ministerio de Trabajo y Seguridad Social (MTSS)",
        ],
        "que_hace": (
            "Gestiona el régimen previsional y prestaciones activas: jubilaciones, pensiones, "
            "seguro de paro, subsidio por enfermedad, maternidad, paternidad, cuidados, asignaciones familiares "
            "y liquidación anual de devolución de excedentes FONASA."
        ),
        "como_reclamar_o_actuar": [
            "Consultar historia laboral y estado de prestaciones en el portal de Usuario Personal BPS.",
            "En accidentes de trabajo o enfermedades profesionales, exigir atención e ingreso de denuncia ante el BSE.",
            "Si existe disconformidad con una resolución de BPS (ej. denegación de jubilación o error en historia laboral), interponer recursos administrativos de revocación y jerárquico en plazo.",
        ],
        "plazos_clave": (
            "Solicitud de seguro de desempleo: 30 días desde la desvinculación. "
            "Recursos administrativos contra resoluciones de BPS: 10 días corridos desde la notificación."
        ),
        "leyes_clave": [
            "Ley 20.130 (Reforma de la Seguridad Social)",
            "Ley 15.180 (Seguro por Desempleo)",
            "Ley 14.407 (Seguro por Enfermedad)",
            "Ley 19.161 (Maternidad, Paternidad y Cuidados)",
            "Ley 16.074 (Accidentes de Trabajo)",
        ],
        "herramientas_sugeridas": [
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_tramites_estado",
            "buscar_jurisprudencia",
            "consultar_parametros_oficiales",
            "calcular_uruguay",
        ],
        "urls_oficiales": [
            "https://www.bps.gub.uy/",
            "https://www.bse.com.uy/",
            "https://www.bcu.gub.uy/",
        ],
    },
    {
        "id": "impuestos_dgi",
        "tema": "Impuestos nacionales, IRPF, IASS, IVA, facturación y monotributo",
        "keywords": [
            "impuestos", "dgi", "irpf", "iass", "iva", "facturacion", "cfe",
            "monotributo", "unipersonal", "rut", "declaracion jurada irpf",
            "alivio fiscal", "devolucion irpf", "tributos",
        ],
        "organismo_primario": "Dirección General Impositiva (DGI — MEF)",
        "organismos_relacionados": [
            "BPS (recaudación conjunta de monotributo y unipersonales)",
            "Ministerio de Economía y Finanzas (MEF)",
            "Tribunal de lo Contencioso Administrativo (TCA)",
        ],
        "que_hace": (
            "Recauda y fiscaliza los tributos nacionales internos (IRPF, IASS, IVA, IRAE, Patrimonio, IMESI), "
            "administra el Registro Único Tributario (RUT) y el régimen de Comprobantes Fiscales Electrónicos (CFE)."
        ),
        "como_reclamar_o_actuar": [
            "Ingresar con identidad digital a Servicios en Línea de DGI para revisar declaraciones sugeridas, créditos o deudas.",
            "Para dudas de encuadre tributario, solicitar consulta vinculante o asesoramiento en DGI.",
            "Si recibe una determinación tributaria o multa que considera errónea, interponer recursos administrativos de revocación y jerárquico con asesoramiento contable o legal.",
        ],
        "plazos_clave": (
            "Declaraciones juradas anuales de IRPF e IASS suelen presentarse entre junio y agosto según calendario DGI. "
            "Plazo para recurrir actos administrativos de DGI: 10 días corridos desde notificación."
        ),
        "leyes_clave": [
            "Código Tributario",
            "Ley 18.083 (Sistema Tributario / IRPF)",
            "Ley 20.124 (Alivio Tributario IRPF e IASS)",
        ],
        "herramientas_sugeridas": [
            "buscar_normativa",
            "consultar_norma_impo",
            "consultar_indicadores_economia",
            "buscar_tramites_estado",
            "consultar_parametros_oficiales",
            "calcular_uruguay",
        ],
        "urls_oficiales": [
            "https://www.dgi.gub.uy/",
            "https://www.bps.gub.uy/",
            "https://www.gub.uy/ministerio-economia-finanzas/",
        ],
    },
    {
        "id": "compras_estatales_control",
        "tema": "Compras estatales, licitaciones, control del gasto y ética pública",
        "keywords": [
            "compras estatales", "licitacion", "compra estatal", "arce", "tocaf",
            "tcr", "tribunal de cuentas", "jutep", "declaracion jurada",
            "etica publica", "corrupcion", "gasto publico", "presupuesto",
            "adjudicacion",
        ],
        "organismo_primario": "ARCE / Tribunal de Cuentas (TCR) / JUTEP",
        "organismos_relacionados": [
            "Oficina de Planeamiento y Presupuesto (OPP)",
            "Ministerio de Economía y Finanzas (MEF)",
            "Fiscalía Especializada en Delitos Económicos",
        ],
        "que_hace": (
            "ARCE publica llamados y regula procedimientos de contratación estatal (TOCAF); "
            "el Tribunal de Cuentas realiza el control de legalidad del gasto público; "
            "JUTEP recibe declaraciones juradas de autoridades y promueve la ética en la función pública."
        ),
        "como_reclamar_o_actuar": [
            "Consultar pliegos, adjudicaciones y proveedores en el portal de Compras Estatales (ARCE).",
            "Proveedores pueden observar o recurrir adjudicaciones ante el organismo licitante (con efecto suspensivo según TOCAF).",
            "Ante presuntas irregularidades éticas o conflictos de interés de funcionarios públicos, presentar denuncia ante JUTEP (o penal en Fiscalía si constituye delito).",
        ],
        "plazos_clave": (
            "Recursos contra adjudicaciones en licitaciones: 10 días corridos desde notificación o publicación. "
            "Las declaraciones juradas públicas obligatorias se actualizan periódicamente según Ley 17.060."
        ),
        "leyes_clave": [
            "Decreto 150/2012 (TOCAF)",
            "Ley 17.060 (Ley Cristal / Declaraciones Juradas)",
            "Ley 19.823 (Código de Ética en la Función Pública)",
            "Ley 20.446 (Presupuesto Nacional 2025–2029)",
        ],
        "herramientas_sugeridas": [
            "consultar_compras_estatales",
            "consultar_jutep",
            "consultar_presupuesto",
            "consultar_norma_impo",
            "consultar_control_publico",
        ],
        "urls_oficiales": [
            "https://www.comprasestatales.gub.uy/",
            "https://www.gub.uy/agencia-reguladora-compras-estatales/",
            "https://www.tcr.gub.uy/",
            "https://www.gub.uy/junta-transparencia-etica-publica/",
        ],
    },
    {
        "id": "acceso_justicia",
        "tema": "Acceso gratuito a la justicia, Defensoría Pública y denuncias penales",
        "keywords": [
            "juicio gratis", "abogado gratis", "defensoria publica", "defensor de oficio",
            "poder judicial", "fiscalia", "denuncia penal", "bjn", "jurisprudencia",
            "divorcio", "sucesion", "herencia", "quiebra", "concurso de acreedores",
            "derecho de autor",
        ],
        "organismo_primario": "Poder Judicial / Defensoría Pública / Fiscalía General de la Nación",
        "organismos_relacionados": [
            "Consultorio Jurídico de la Facultad de Derecho (UdelaR)",
            "Ministerio del Interior (toma de denuncias)",
            "Base de Jurisprudencia Nacional (BJN)",
        ],
        "que_hace": (
            "El Poder Judicial resuelve litigios civiles, laborales, de familia, comerciales y penales; "
            "la Defensoría Pública provee patrocinio letrado gratuito a personas de escasos recursos; "
            "Fiscalía dirige la investigación penal pública."
        ),
        "como_reclamar_o_actuar": [
            "Si no cuenta con ingresos suficientes para abogado particular, solicitar patrocinio en la Defensoría Pública correspondiente a su zona o en el Consultorio Jurídico de UdelaR.",
            "Para delitos (estafa, hurto, amenazas, violencia), denunciar en seccional policial o directamente ante Fiscalía General de la Nación.",
            "Para consultar sentencias y criterios judiciales vigentes en Uruguay, buscar en la Base de Jurisprudencia Nacional (BJN).",
        ],
        "plazos_clave": (
            "Los plazos procesales varían según materia (civil, laboral, familia o penal) y son perentorios; "
            "concurrir a asesoría letrada apenas se reciba una cédula de notificación judicial."
        ),
        "leyes_clave": [
            "Ley 15.982 (Código General del Proceso)",
            "Ley 19.293 (Código del Proceso Penal)",
            "Código Civil",
            "Código Penal",
        ],
        "herramientas_sugeridas": [
            "buscar_jurisprudencia",
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_tramites_estado",
        ],
        "urls_oficiales": [
            "https://www.poderjudicial.gub.uy/",
            "https://bjn.poderjudicial.gub.uy/",
            "https://www.gub.uy/fiscalia-general-nacion/",
        ],
    },
    {
        "id": "violencia_genero_familia",
        "tema": "Violencia de género y doméstica, pensión alimenticia, tenencia y niñez",
        "keywords": [
            "violencia domestica", "violencia de genero", "inmujeres", "inau",
            "pension alimenticia", "tenencia", "visitas", "ninez", "adolescencia",
            "medidas cautelares", "tobillera", "linea 0800 4141", "familia",
        ],
        "organismo_primario": "InMujeres (MIDES) / INAU / Juzgados Especializados de Familia",
        "organismos_relacionados": [
            "Ministerio del Interior (Comisarías Especializadas y 911)",
            "Fiscalía General de la Nación",
            "Defensoría Pública (área Familia)",
        ],
        "que_hace": (
            "Brinda asistencia psicosocial y jurídica en situaciones de violencia doméstica o basada en género "
            "(InMujeres/MIDES), protege derechos de niñas, niños y adolescentes (INAU) y decreta medidas "
            "de protección, pensiones alimenticias y regímenes de tenencia (Poder Judicial)."
        ),
        "como_reclamar_o_actuar": [
            "Ante emergencia o riesgo inmediato, llamar al 911. Para orientación confidencial gratuita en violencia de género, comunicarse al 0800 4141 (o *4141 desde celular).",
            "Ante vulneración de derechos de niños o adolescentes, comunicarse con la Línea Azul de INAU (0800 5050).",
            "Para fijar pensión alimenticia, tenencia o visitas, concurrir con abogado particular, Defensoría Pública o Consultorio Jurídico de UdelaR ante Juzgado de Familia.",
        ],
        "plazos_clave": (
            "Las medidas de protección urgentes en violencia doméstica o basada en género pueden adoptarse "
            "de forma inmediata en sede judicial (con audiencia posterior en plazos muy breves previstos por Ley 19.580)."
        ),
        "leyes_clave": [
            "Ley 19.580 (Violencia hacia las Mujeres Basada en Género)",
            "Ley 17.823 (Código de la Niñez y la Adolescencia)",
        ],
        "herramientas_sugeridas": [
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_jurisprudencia",
            "buscar_tramites_estado",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/ministerio-desarrollo-social/",
            "https://www.inau.gub.uy/",
            "https://www.gub.uy/ministerio-interior/",
            "https://www.poderjudicial.gub.uy/",
        ],
    },
    {
        "id": "educacion_becas",
        "tema": "Educación pública, títulos, reválidas y becas estudiantiles",
        "keywords": [
            "educacion", "anep", "mec", "udelar", "beca", "fondo de solidaridad",
            "liceo", "escuela", "utu", "universidad", "titulo", "revalida",
            "becas mec", "boleto estudiantil",
        ],
        "organismo_primario": "ANEP / Ministerio de Educación y Cultura (MEC) / Universidad de la República",
        "organismos_relacionados": [
            "Fondo de Solidaridad (becas terciarias)",
            "Sistema Nacional de Educación Pública",
        ],
        "que_hace": (
            "ANEP gestiona educación inicial, primaria, secundaria y técnico-profesional (UTU); "
            "MEC coordina política educativa, becas de educación media y registro/reválida de títulos; "
            "UdelaR y Fondo de Solidaridad administran educación universitaria pública y becas económicas."
        ),
        "como_reclamar_o_actuar": [
            "Para becas de educación media, postular en convocatorias anuales de Becas MEC; para terciaria pública, en Fondo de Solidaridad o Servicio Central de Bienestar Universitario.",
            "Para reválida o reconocimiento de títulos extranjeros, gestionar trámite en línea ante el MEC o la universidad competente.",
            "Ante problemas de inscripción, convivencia escolar o reclamos académicos, acudir primero a la dirección del centro educativo y luego a la inspección correspondiente.",
        ],
        "plazos_clave": (
            "Las convocatorias de becas suelen abrir entre fines de año y los primeros meses del año lectivo "
            "(diciembre a marzo aproximadamente, según programa)."
        ),
        "leyes_clave": [
            "Ley 18.437 (Ley General de Educación)",
        ],
        "herramientas_sugeridas": [
            "buscar_tramites_estado",
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_web",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/ministerio-educacion-cultura/",
            "https://www.anep.edu.uy/",
            "https://udelar.edu.uy/",
        ],
    },
    {
        "id": "vivienda",
        "tema": "Programas de vivienda, cooperativas, préstamos y ruralidad",
        "keywords": [
            "vivienda", "mvot", "mevir", "anv", "bhu", "cooperativa de vivienda",
            "subsidio alquiler", "prestamo hipotecario", "compra vivienda",
            "vivienda promovida", "terreno",
        ],
        "organismo_primario": "Ministerio de Vivienda y Ordenamiento Territorial (MVOT)",
        "organismos_relacionados": [
            "Agencia Nacional de Vivienda (ANV)",
            "Banco Hipotecario del Uruguay (BHU)",
            "MEVIR (vivienda rural y pequeñas localidades)",
        ],
        "que_hace": (
            "Diseña y ejecuta planes de acceso a vivienda (compra, construcción, cooperativas, garantía y subsidio de alquiler); "
            "ANV gestiona carteras y comercializaciones; BHU otorga crédito hipotecario y ahorro previo; MEVIR actúa en el medio rural."
        ),
        "como_reclamar_o_actuar": [
            "Revisar llamados abiertos y requisitos socioeconómicos en el portal del MVOT, ANV o MEVIR.",
            "Para ahorro previo o crédito hipotecario, simular condiciones y presentar documentación de ingresos en el BHU u otra institución financiera.",
            "En cooperativas de vivienda, verificar personería jurídica y registro vigente ante el MVOT.",
        ],
        "plazos_clave": (
            "Los llamados públicos del MVOT, ANV y MEVIR cuentan con ventanas de inscripción específicas "
            "y sorteos periódicos publicados oficialmente."
        ),
        "leyes_clave": [
            "Ley 13.728 (Plan Nacional de Vivienda)",
            "Ley 18.795 (Vivienda Promovida)",
            "Ley 18.308 (Ordenamiento Territorial)",
        ],
        "herramientas_sugeridas": [
            "buscar_tramites_estado",
            "buscar_normativa",
            "consultar_presupuesto",
            "buscar_web",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/ministerio-vivienda-ordenamiento-territorial/",
            "https://www.anv.gub.uy/",
            "https://www.bhu.com.uy/",
            "https://www.mevir.org.uy/",
        ],
    },
    {
        "id": "medio_ambiente",
        "tema": "Medio ambiente, contaminación, residuos, reciclaje y suelo",
        "keywords": [
            "medio ambiente", "contaminacion", "basura", "reciclaje", "residuos",
            "arroyo", "agua contaminada", "tala", "monte nativo", "forestal",
            "ordenamiento territorial", "ministerio de ambiente", "fauna", "mascota",
        ],
        "organismo_primario": "Ministerio de Ambiente (MA) / Intendencias Departamentales",
        "organismos_relacionados": [
            "DINACEA (Calidad y Evaluación Ambiental)",
            "DINAGUA (Recursos Hídricos)",
            "INBA (Instituto Nacional de Bienestar Animal — MGAP)",
        ],
        "que_hace": (
            "El Ministerio de Ambiente evalúa impactos ambientales, fiscaliza contaminación industrial/hídrica "
            "y protege áreas naturales; las Intendencias gestionan recolección de residuos, limpieza urbana y "
            "ordenamiento territorial local; INBA atiende denuncias de maltrato animal."
        ),
        "como_reclamar_o_actuar": [
            "Por basura acumulada, contenedores, reciclaje o podas en vía pública, reclamar ante la Intendencia local.",
            "Por vertidos contaminantes, afectación a cursos de agua o incumplimientos de autorización ambiental, denunciar ante el Ministerio de Ambiente adjuntando ubicación y evidencia.",
            "Por maltrato o abandono de mascotas/animales de compañía, ingresar denuncia formal ante el INBA (con evidencia fotográfica/testimonial).",
        ],
        "plazos_clave": (
            "Los proyectos con potencial impacto ambiental significativo requieren Autorización Ambiental Previa (AAP) "
            "y procesos de puesta de manifiesto o audiencia pública antes de ejecutarse."
        ),
        "leyes_clave": [
            "Ley 17.283 (Protección del Medio Ambiente)",
            "Ley 18.308 (Ordenamiento Territorial)",
            "Ley 15.939 (Ley Forestal)",
            "Ley 18.471 (Tenencia Responsable y Bienestar Animal)",
        ],
        "herramientas_sugeridas": [
            "buscar_normativa",
            "consultar_norma_impo",
            "consultar_diario_oficial_y_departamental",
            "buscar_catalogo_datos",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/ministerio-ambiente/",
            "https://montevideo.gub.uy/",
        ],
    },
    {
        "id": "convivencia_ruidos",
        "tema": "Ruidos molestos, convivencia vecinal y defensoría de vecinas y vecinos",
        "keywords": [
            "ruidos molestos", "ruido", "musica alta", "convivencia", "vecino",
            "defensor del vecino", "defensoria vecinal", "vereda", "faltas",
            "espacio publico", "mediacion vecinal",
        ],
        "organismo_primario": "Intendencias Departamentales / Policía (faltas)",
        "organismos_relacionados": [
            "Defensoría de Vecinas y Vecinos (Montevideo)",
            "Institución Nacional de Derechos Humanos (INDDHH)",
            "Juzgados de Faltas",
        ],
        "que_hace": (
            "Las Intendencias controlan emisiones sonoras en comercios, eventos y vía pública mediante inspectores "
            "y mediciones acústicas; la Policía interviene en situaciones agudas o faltas de orden público; "
            "la Defensoría de Vecinas y Vecinos ofrece mediación y recibe quejas sobre servicios departamentales."
        ),
        "como_reclamar_o_actuar": [
            "En locales comerciales o fiestas recurrentes, solicitar inspección acústica ante la Intendencia departamental dejando constancia de dirección y horarios.",
            "Ante ruidos molestos en curso en horario nocturno o disturbios, llamar al 911.",
            "Para conflictos recurrentes de convivencia en edificios o entre vecinos, evaluar mediación comunitaria, asamblea de copropiedad o denuncia ante Juzgado de Faltas si aplica.",
        ],
        "plazos_clave": (
            "Los horarios de descanso y límites de decibeles están regulados por ordenanzas departamentales; "
            "las denuncias recurrentes se atienden con medición presencial en el domicilio afectado."
        ),
        "leyes_clave": [
            "Ley 19.120 (Ley de Faltas)",
            "Ley 10.751 (Propiedad Horizontal)",
            "Ordenanzas departamentales de contaminación acústica",
        ],
        "herramientas_sugeridas": [
            "consultar_diario_oficial_y_departamental",
            "buscar_normativa",
            "consultar_norma_impo",
            "buscar_tramites_estado",
        ],
        "urls_oficiales": [
            "https://montevideo.gub.uy/",
            "https://www.gub.uy/ministerio-interior/",
            "https://www.gub.uy/institucion-nacional-derechos-humanos-uruguay/",
        ],
    },
    {
        "id": "documentacion_civil",
        "tema": "Cédula de identidad, pasaporte, partidas y antecedentes judiciales",
        "keywords": [
            "cedula", "pasaporte", "partida de nacimiento", "partida", "antecedentes",
            "dnic", "dgsr", "estado civil", "acta de matrimonio", "defuncion",
            "policia cientifica", "apostilla", "documento",
        ],
        "organismo_primario": "DNIC (Ministerio del Interior) / DGSR (MEC)",
        "organismos_relacionados": [
            "Dirección Nacional de Policía Científica (antecedentes)",
            "Ministerio de Relaciones Exteriores (apostilla/consulados)",
        ],
        "que_hace": (
            "La DNIC expide cédulas de identidad y pasaportes; la Dirección General del Registro de Estado Civil (DGSR) "
            "emite partidas de nacimiento, matrimonio y defunción; Policía Científica emite certificados de antecedentes judiciales."
        ),
        "como_reclamar_o_actuar": [
            "Agendar día y hora en línea mediante gub.uy/tramites para cédula, pasaporte o antecedentes judiciales.",
            "Solicitar partidas digitales en el portal del Registro de Estado Civil (DGSR) indicando oficina, año y datos de inscripción.",
            "Si se requiere utilizar el documento en el exterior, gestionar apostilla de La Haya en Cancillería tras obtener el testimonio.",
        ],
        "plazos_clave": (
            "Renovación estándar de cédula y pasaporte depende de disponibilidad de agenda; existen modalidades de trámite urgente "
            "con arancel diferencial. Partidas digitales suelen estar disponibles de forma inmediata o en pocos días hábiles."
        ),
        "leyes_clave": [
            "Ley 19.075 (Matrimonio Igualitario)",
            "Decreto 500/991 (Procedimiento Administrativo)",
        ],
        "herramientas_sugeridas": [
            "buscar_tramites_estado",
            "buscar_normativa",
            "buscar_web",
        ],
        "urls_oficiales": [
            "https://www.gub.uy/tramites/",
            "https://www.gub.uy/ministerio-interior/",
            "https://www.gub.uy/ministerio-educacion-cultura/",
        ],
    },
    {
        "id": "emprendimientos_habilitaciones",
        "tema": "Apertura de empresas, RUT, habilitación comercial y Bomberos",
        "keywords": [
            "emprendimiento", "empresa", "unipersonal", "monotributo", "rut",
            "habilitacion comercial", "bomberos", "local comercial", "abrir negocio",
            "contribucion inmobiliaria", "sas", "srl", "bromatologia", "inversiones",
        ],
        "organismo_primario": "BPS / DGI / Intendencias / Dirección Nacional de Bomberos",
        "organismos_relacionados": [
            "Ventanilla Única de Inversiones / Empresa en el Día",
            "Dirección General de Registros (MEC)",
            "Ministerio de Economía y Finanzas (COMAP — inversiones)",
        ],
        "que_hace": (
            "Permite formalizar la actividad económica ante BPS y DGI (RUT y aportes), "
            "registrar sociedades, obtener permisos de uso del suelo y bromatología ante la Intendencia "
            "y tramitar la habilitación contra incendios en la Dirección Nacional de Bomberos."
        ),
        "como_reclamar_o_actuar": [
            "Inscribir la empresa (unipersonal, monotributo, SAS u otra forma societaria) mediante los trámites integrados BPS-DGI en gub.uy.",
            "Consultar viabilidad de uso del suelo y requisitos de habilitación comercial/bromatológica en la Intendencia correspondiente.",
            "Gestionar en línea la habilitación de Bomberos con técnico registrado según el tamaño, riesgo y destino del local.",
        ],
        "plazos_clave": (
            "Las altas de unipersonales y monotributo en ventanilla unificada se completan en días; "
            "las habilitaciones comerciales y de Bomberos requieren mantener renovación periódica según vigencia otorgada."
        ),
        "leyes_clave": [
            "Ley 16.906 (Promoción de Inversiones)",
            "Ley 19.820 (Fomento del Emprendedurismo — SAS)",
            "Código de Comercio",
        ],
        "herramientas_sugeridas": [
            "buscar_tramites_estado",
            "buscar_normativa",
            "consultar_norma_impo",
            "consultar_indicadores_economia",
        ],
        "urls_oficiales": [
            "https://www.bps.gub.uy/",
            "https://www.dgi.gub.uy/",
            "https://www.gub.uy/tramites/",
            "https://www.gub.uy/ministerio-interior/",
        ],
    },
    {
        "id": "empleo_publico",
        "tema": "Concursos públicos, ingresos al Estado y carrera funcional",
        "keywords": [
            "concurso publico", "llamado", "uruguay concursa", "onsc",
            "empleo publico", "funcionario publico", "ingreso al estado",
            "bases del llamado", "sorteo publico", "tribunal de concurso",
        ],
        "organismo_primario": "ONSC (Oficina Nacional del Servicio Civil) / Uruguay Concursa",
        "organismos_relacionados": [
            "Organismos contratantes del Estado",
            "Tribunal de lo Contencioso Administrativo (TCA)",
        ],
        "que_hace": (
            "Centraliza los llamados a concurso y selección de personal de la administración pública "
            "en el portal Uruguay Concursa, y define políticas de carrera administrativa y vínculos laborales estatales."
        ),
        "como_reclamar_o_actuar": [
            "Crear usuario y postularse en Uruguay Concursa revisando estrictamente bases, perfil exigido y documentación obligatoria.",
            "Hacer seguimiento de actas, resultados de pruebas, méritos y listas de prelación publicadas en el propio llamado.",
            "Si detecta un vicio formal o error de puntaje en la evaluación, presentar consulta o recurso administrativo ante el tribunal del concurso o el organismo convocante.",
        ],
        "plazos_clave": (
            "Cada llamado fija fecha y hora límite estricta de inscripción sin prórroga automática. "
            "Para impugnar actos administrativos del concurso: 10 días corridos desde notificación o publicación."
        ),
        "leyes_clave": [
            "Decreto 500/991 (Procedimiento Administrativo)",
            "Constitución de la República (arts. 58–66 — Estatuto del Funcionario)",
            "Ley 19.121 (Estatuto del Funcionario Público)",
        ],
        "herramientas_sugeridas": [
            "buscar_concursos_publicos",
            "consultar_puestos_publicos",
            "buscar_tramites_estado",
            "consultar_norma_impo",
        ],
        "urls_oficiales": [
            "https://www.uruguayconcursa.gub.uy/",
            "https://www.gub.uy/oficina-nacional-servicio-civil/",
        ],
    },
]


# ---------------------------------------------------------------------------
# 4. Índices precomputados (cero costo en runtime) y funciones auxiliares
# ---------------------------------------------------------------------------

_SYNONYMS_SORTED: list[tuple[str, str, list[str]]] = sorted(
    ((k, _norm(k), v) for k, v in UY_LEGAL_SYNONYMS.items()),
    key=lambda item: len(item[1]),
    reverse=True,
)

_IMPO_ALIAS_INDEX: list[tuple[str, tuple[str, str, str, str]]] = sorted(
    [
        *[( _norm(k), v) for k, v in CURATED_IMPO_ALIASES.items()],
        *[
            (_norm(trigger), CURATED_IMPO_ALIASES[canon])
            for trigger, canon in _IMPO_EXTRA_TRIGGERS.items()
            if canon in CURATED_IMPO_ALIASES
        ],
    ],
    key=lambda item: len(item[0]),
    reverse=True,
)


def _contains_phrase(norm_text: str, norm_phrase: str) -> bool:
    """Verifica coincidencia de frase respetando límites de palabra."""
    if not norm_text or not norm_phrase:
        return False
    padded_text = f" {norm_text} "
    padded_phrase = f" {norm_phrase} "
    return padded_phrase in padded_text


def expand_legal_synonyms(query: str, max_additions: int = 4) -> list[str]:
    """Devuelve hasta `max_additions` términos legales/administrativos equivalentes.

    Prioriza coincidencias de frases más largas y omite términos ya presentes
    en la consulta original normalizada.
    """
    q_norm = _norm(query)
    if not q_norm or max_additions <= 0:
        return []

    additions: list[str] = []
    seen: set[str] = set()
    for _orig_key, key_norm, expansions in _SYNONYMS_SORTED:
        if not _contains_phrase(q_norm, key_norm):
            continue
        for term in expansions:
            t_norm = _norm(term)
            if not t_norm or t_norm in seen or _contains_phrase(q_norm, t_norm):
                continue
            seen.add(t_norm)
            additions.append(term)
            if len(additions) >= max_additions:
                return additions
    return additions


def resolve_impo_alias(query: str) -> tuple[str, str, str, str] | None:
    """Resuelve un tema o nombre coloquial a `(tipo, nro, anio, titulo_corto)` en IMPO."""
    q_norm = _norm(query)
    if not q_norm:
        return None

    for alias_norm, ref in _IMPO_ALIAS_INDEX:
        if _contains_phrase(q_norm, alias_norm):
            return ref
    return None


def _matched_synonyms_map(q_norm: str) -> dict[str, list[str]]:
    """Retorna `{clave_sinonimo: [expansiones]}` que aparecen en `q_norm`."""
    matched: dict[str, list[str]] = {}
    for orig_key, key_norm, expansions in _SYNONYMS_SORTED:
        if _contains_phrase(q_norm, key_norm):
            matched[orig_key] = list(expansions)
    return matched


def _score_competencia(
    entry: dict[str, Any],
    q_norm: str,
    q_tokens: set[str],
    expanded_norms: list[str],
) -> int:
    score = 0
    tema_norm = _norm(entry["tema"])
    org_norm = _norm(entry["organismo_primario"])
    org_rel_norm = _norm(" ".join(entry.get("organismos_relacionados") or []))
    leyes_norm = _norm(" ".join(entry.get("leyes_clave") or []))

    # Coincidencias exactas de keywords (las frases de varias palabras pesan más).
    for kw in entry.get("keywords") or []:
        kw_norm = _norm(kw)
        if not kw_norm:
            continue
        is_multi = " " in kw_norm
        if _contains_phrase(q_norm, kw_norm):
            score += 12 if is_multi else 7
        else:
            for exp_norm in expanded_norms:
                if _contains_phrase(exp_norm, kw_norm):
                    score += 5 if is_multi else 3
                    break

    # Coincidencias con organismo primario / relacionados / leyes / tema.
    if _contains_phrase(org_norm, q_norm) and len(q_norm) >= 3:
        score += 10
    for tok in q_tokens:
        if len(tok) < 3 or tok in _STOPWORDS:
            continue
        if _contains_phrase(org_norm, tok):
            score += 4
        elif _contains_phrase(org_rel_norm, tok):
            score += 2
        if _contains_phrase(tema_norm, tok):
            score += 2
        if _contains_phrase(leyes_norm, tok):
            score += 2

    # Coincidencias de términos expandidos en leyes clave / organismo.
    for exp_norm in expanded_norms:
        if len(exp_norm) >= 4 and _contains_phrase(leyes_norm, exp_norm):
            score += 4
        if len(exp_norm) >= 3 and _contains_phrase(org_norm, exp_norm):
            score += 3

    return score


def lookup_mapa_estado(query: str, limit: int = 3) -> dict[str, Any]:
    """Enruta una consulta ciudadana a cadenas institucionales, sinónimos y herramientas.

    Retorna un diccionario con:
    - `query`: consulta original.
    - `competencias`: lista de hasta `limit` fichas ordenadas por relevancia.
    - `sinonimos_detectados`: mapa `{termino_cotidiano: [terminos_legales]}`.
    - `sinonimos_sugeridos`: hasta 6 expansiones planas deduplicadas.
    - `norma_impo_sugerida`: tupla `(tipo, nro, anio, titulo_corto)` o `None`.
    - `herramientas_sugeridas`: lista deduplicada preservando prioridad.
    """
    q_norm = _norm(query)
    if not q_norm:
        return {
            "query": query,
            "competencias": [],
            "sinonimos_detectados": {},
            "sinonimos_sugeridos": [],
            "norma_impo_sugerida": None,
            "herramientas_sugeridas": [],
        }

    matched_syns = _matched_synonyms_map(q_norm)
    syn_suggestions = expand_legal_synonyms(query, max_additions=6)
    expanded_norms = [_norm(t) for t in syn_suggestions]
    q_tokens = set(q_norm.split())
    impo_ref = resolve_impo_alias(query)

    scored: list[tuple[int, int, dict[str, Any]]] = []
    for idx, entry in enumerate(MAPA_COMPETENCIAS_UY):
        sc = _score_competencia(entry, q_norm, q_tokens, expanded_norms)
        if sc > 0:
            scored.append((sc, -idx, entry))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    top_entries = [item[2] for item in scored[: max(0, limit)]]

    tools: list[str] = []
    seen_tools: set[str] = set()
    for entry in top_entries:
        for tool in entry.get("herramientas_sugeridas") or []:
            if tool not in seen_tools:
                seen_tools.add(tool)
                tools.append(tool)
    top_mecs = lookup_mecanismo_politico(query, limit=limit)
    for mec in top_mecs:
        for tool in mec.get("herramientas_sugeridas") or []:
            if tool not in seen_tools:
                seen_tools.add(tool)
                tools.append(tool)
    if impo_ref is not None and "consultar_norma_impo" not in seen_tools:
        tools.append("consultar_norma_impo")

    return {
        "query": query,
        "competencias": [dict(e) for e in top_entries],
        "mecanismos_politicos": top_mecs,
        "sinonimos_detectados": matched_syns,
        "sinonimos_sugeridos": syn_suggestions,
        "norma_impo_sugerida": impo_ref,
        "herramientas_sugeridas": tools,
    }


# ---------------------------------------------------------------------------
# 4. Mecanismos políticos e incentivos institucionales de Uruguay
# ---------------------------------------------------------------------------

MECANISMOS_POLITICOS_UY: list[dict[str, Any]] = [
    {
        "id": "tcr_reiteracion_gastos",
        "tema": "Observaciones y reiteración del gasto ante el Tribunal de Cuentas (TCR)",
        "keywords": [
            "tribunal de cuentas", "tcr", "reiteracion", "reiterar gasto",
            "gasto observado", "observacion", "articulo 211", "control del gasto",
            "gastar igual", "ilegalidad gasto", "ordenador de gasto",
        ],
        "regla_oficial": (
            "Constitución de la República, Art. 211 literal B: el Tribunal de Cuentas (TCR) interviene "
            "preventivamente en gastos y pagos de todo el Estado para verificar legalidad. Si detecta un "
            "apartamiento de la norma, formula una observación."
        ),
        "quien_decide": (
            "El TCR observa, pero el ordenador del gasto (ministro, director de ente, intendente o jerarca "
            "habilitado) puede insistir y reiterar el gasto bajo su responsabilidad, remitiendo los "
            "antecedentes a la Asamblea General (o Junta Departamental en intendencias)."
        ),
        "incentivos_estructurales": [
            "El jerarca tiene incentivos a priorizar continuidad o rapidez operativa, porque reiterar no frena la ejecución en el momento.",
            "El costo político de una observación depende de la visibilidad pública y de si la oposición controla o presiona en el órgano legislativo.",
            "Cuando la misma fuerza política que ordena el gasto tiene mayoría en la Asamblea General o Junta Departamental, la revisión posterior suele tener bajo impacto inmediato.",
        ],
        "control_y_limite_real": (
            "El control es preventivo en la detección, pero NO es vinculante ni suspensivo frente a la reiteración: "
            "el Estado puede ejecutar igual el gasto observado y la consecuencia principal queda trasladada al terreno "
            "político o, en casos graves, a eventuales responsabilidades administrativas o penales posteriores."
        ),
        "herramientas_sugeridas": [
            "consultar_control_publico",
            "analizar_incentivos_publicos",
            "consultar_norma_impo",
        ],
        "urls_oficiales": [
            "https://www.impo.com.uy/bases/constitucion/1967-1967/211",
            "https://www.gub.uy/tribunal-cuentas/",
        ],
    },
    {
        "id": "compras_directas_y_excepciones",
        "tema": "Compras directas, excepciones y licitaciones públicas (TOCAF Art. 33)",
        "keywords": [
            "compra directa", "compra por excepcion", "excepcion", "tocaf",
            "licitacion", "licitacion publica", "licitacion abreviada", "arce",
            "fraccionamiento", "convenio directo", "proveedor del estado",
            "concentracion de proveedores", "discrecionalidad compras",
        ],
        "regla_oficial": (
            "TOCAF (Decreto 150/012), Art. 33: la regla general para contratar con fondos públicos es la "
            "licitación pública (o abreviada según monto). El artículo 33 habilita compras directas hasta "
            "ciertos topes y compras por excepción por causales taxativas (urgencia, proveedor único, "
            "convenios entre organismos, entre otras)."
        ),
        "quien_decide": (
            "Cada unidad compradora y ordenador competente elige el procedimiento según monto y causal, "
            "bajo supervisión posterior de ARCE, el TCR y la auditoría pública."
        ),
        "incentivos_estructurales": [
            "Las compras directas y excepciones reducen tiempos y trámites administrativos frente a una licitación completa, generando un incentivo práctico a usarlas ante urgencias o baja dotación técnica.",
            "Al reducir la competencia abierta entre oferentes, aumenta la discrecionalidad sobre a quién se invita o contrata y el riesgo de depender siempre de los mismos proveedores.",
            "Cuando las unidades ejecutoras operan con muchos pedidos pequeños y frecuentes (por ejemplo hospitales o áreas operativas), la compra directa tiende a concentrar la cantidad de trámites, aunque los montos grandes suelen concentrarse en licitaciones.",
        ],
        "control_y_limite_real": (
            "El TOCAF prohíbe fraccionar gastos para eludir topes de licitación y exige publicar adjudicaciones en ARCE y RUPE. "
            "El límite real está en la calidad de la justificación caso a caso: auditar miles de compras directas o excepciones "
            "en tiempo real supera la capacidad de control habitual."
        ),
        "herramientas_sugeridas": [
            "analizar_incentivos_publicos",
            "consultar_compras_estatales",
            "consultar_proveedores_y_tarifas",
        ],
        "urls_oficiales": [
            "https://www.impo.com.uy/bases/decretos/150-2012/33",
            "https://www.comprasestatales.gub.uy/",
        ],
    },
    {
        "id": "presupuesto_y_ciclo_electoral",
        "tema": "Presupuesto quinquenal, iniciativa del Ejecutivo y freno en año electoral",
        "keywords": [
            "presupuesto", "presupuesto quinquenal", "rendicion de cuentas",
            "iniciativa privativa", "articulo 86", "articulo 214", "articulo 229",
            "ano electoral", "ciclo electoral", "aumentar gasto", "crear cargos",
        ],
        "regla_oficial": (
            "Constitución, Arts. 86, 214 a 222 y 229: solo el Poder Ejecutivo puede proponer la creación de empleos, "
            "sueldos, jubilaciones o aumento de gasto presupuestal (iniciativa privativa). Además, el Art. 229 prohíbe "
            "aprobar aumentos de retribuciones, crear cargos o generar gasto en los 12 meses previos a las elecciones ordinarias."
        ),
        "quien_decide": (
            "El Poder Ejecutivo fija el techo y la estructura del presupuesto quinquenal y cada Rendición de Cuentas; "
            "el Parlamento puede reducir, suprimir o reasignar partidas dentro del techo, pero no aumentarlo sin iniciativa del Ejecutivo."
        ),
        "incentivos_estructurales": [
            "La iniciativa privativa concentra la negociación fiscal en Presidencia y el MEF, reduciendo la puja desordenada por gasto individual en el Parlamento.",
            "El freno de 12 meses antes de las elecciones empuja a concentrar decisiones presupuestales, obras o ajustes salariales en los primeros años y en la penúltima Rendición de Cuentas.",
            "Los legisladores y sectores buscan incidir mediante mensajes complementarios del Ejecutivo o reasignaciones entre incisos para mostrar resultados a sus bases.",
        ],
        "control_y_limite_real": (
            "El Parlamento solo puede recortar o mover recursos ya propuestos, salvo que acuerde un mensaje adicional con el Ejecutivo. "
            "Además, el Art. 229 frena gastos nuevos en el último año, pero no impide ejecutar partidas aprobadas antes ni variar tarifas o ritmos de inversión ya autorizados."
        ),
        "herramientas_sugeridas": [
            "consultar_presupuesto",
            "consultar_indicadores_economia",
            "consultar_norma_impo",
        ],
        "urls_oficiales": [
            "https://www.impo.com.uy/bases/constitucion/1967-1967/214",
            "https://www.impo.com.uy/bases/constitucion/1967-1967/229",
        ],
    },
    {
        "id": "cargos_confianza_venias_y_pases",
        "tema": "Cargos políticos (P), particular confianza (Q), venias y pases en comisión",
        "keywords": [
            "cargo de confianza", "particular confianza", "escalafon p", "escalafon q",
            "venia", "venias", "senado", "articulo 187", "pase en comision",
            "directores entes", "designacion politica", "designacion directa",
        ],
        "regla_oficial": (
            "En el Presupuesto Nacional los escalafones P (políticos electivos o ministeriales) y Q (particular confianza) "
            "se designan y remueven sin concurso. Para los directorios de Entes Autónomos y Servicios Descentralizados "
            "(Constitución, Art. 187), el Ejecutivo requiere venia del Senado por 3/5; si no se resuelve en 60 días, "
            "puede reiterar la propuesta y basta mayoría absoluta de los presentes."
        ),
        "quien_decide": (
            "El Poder Ejecutivo propone y designa en P/Q y en entes; el Senado otorga o niega venias; "
            "y el Parlamento o jerarcas autorizan pases en comisión de funcionarios de carrera hacia despachos políticos."
        ),
        "incentivos_estructurales": [
            "Los cargos P y Q permiten al gobierno de turno asegurar lealtad política y capacidad de dirección rápida en áreas clave.",
            "La regla de los 60 días del Art. 187 reduce el poder de bloqueo de la oposición en el Senado e incentiva negociar paquetes de cargos (participación opositora en directorios y organismos de control).",
            "Los pases en comisión permiten reforzar equipos políticos sin crear plazas nuevas permanentes en el despacho, pero restan personal técnico en los organismos de origen.",
        ],
        "control_y_limite_real": (
            "Los cargos P y Q deben estar previstos en la ley presupuestal y sus remuneraciones son públicas, pero no pasan por "
            "concurso abierto de méritos como los funcionarios de carrera (Uruguay Concursa). En las venias, el umbral de 3/5 "
            "se transforma en mayoría simple tras 60 días si el oficialismo sostiene la propuesta."
        ),
        "herramientas_sugeridas": [
            "analizar_incentivos_publicos",
            "consultar_puestos_publicos",
            "consultar_parlamento",
        ],
        "urls_oficiales": [
            "https://www.impo.com.uy/bases/constitucion/1967-1967/187",
            "https://presupuestonacional.gub.uy/datos_abiertos_presupuesto_2025-2029",
        ],
    },
    {
        "id": "parlamento_control_censura_y_luc",
        "tema": "Pedidos de informes, interpelaciones, censura/disolución y leyes de urgente consideración",
        "keywords": [
            "pedido de informes", "pedidos sin respuesta", "articulo 118", "articulo 119",
            "llamado a sala", "interpelacion", "censura", "censura ministerial",
            "disolucion camaras", "articulo 147", "articulo 148", "luc",
            "urgente consideracion", "sancion ficta", "articulo 168",
        ],
        "regla_oficial": (
            "Constitución: Art. 118 habilita pedidos de informes (el ministerio debe responder en 45 días; si vence, la Cámara puede "
            "'hacer suyo' el pedido). Art. 119 regula llamados a sala (interpelaciones). Arts. 147 y 148 prevén censura ministerial "
            "por la Asamblea General y la facultad presidencial de disolver las Cámaras si la censura no alcanza 2/3. "
            "Art. 168 inc. 7 regula la Ley de Urgente Consideración (LUC): 45 días primera Cámara, 30 la segunda, 15 la primera si hay "
            "cambios y 10 Asamblea General; sin rechazo expreso, queda sancionada."
        ),
        "quien_decide": (
            "Cada legislador pide informes; las Cámaras votan llamados a sala y hacen suyos pedidos vencidos; "
            "la Asamblea General vota censuras; y el Poder Ejecutivo decide cuándo declarar una ley de urgente consideración."
        ),
        "incentivos_estructurales": [
            "Como no hay sanción automática inmediata por demorar un pedido de informes, los organismos suelen priorizar urgencias políticas o responder tarde cuando el tema pierde foco.",
            "En Arts. 147–148 opera una disuasión mutua: la oposición evita censuras arriesgadas y el Ejecutivo evita disolver el Parlamento salvo crisis extremas.",
            "La LUC invierte el incentivo del tiempo: a quien impulsa la ley le basta sostener sus votos o impedir el rechazo en plazo, mientras la oposición debe coordinar rápido para revisar cientos de artículos.",
        ],
        "control_y_limite_real": (
            "El control parlamentario existe formalmente, pero su eficacia depende de la aritmética de mayorías: "
            "sin mayoría en la Cámara para hacer suyo un pedido vencido o aprobar mociones de censura, "
            "la consecuencia principal es la exposición pública y el costo reputacional."
        ),
        "herramientas_sugeridas": [
            "analizar_incentivos_publicos",
            "consultar_parlamento",
            "consultar_norma_impo",
        ],
        "urls_oficiales": [
            "https://www.impo.com.uy/bases/constitucion/1967-1967/118",
            "https://www.impo.com.uy/bases/constitucion/1967-1967/147",
            "https://www.impo.com.uy/bases/constitucion/1967-1967/168",
        ],
    },
    {
        "id": "sistema_electoral_y_financiamiento",
        "tema": "Doble Voto Simultáneo, listas bloqueadas y financiamiento de partidos políticos",
        "keywords": [
            "sistema electoral", "doble voto simultaneo", "lista bloqueada",
            "lista cerrada", "hoja de votacion", "financiamiento de partidos",
            "financiamiento politico", "subsidio por voto", "corte electoral",
            "ley 18485", "ley 20292", "disciplina partidaria", "fracciones",
        ],
        "regla_oficial": (
            "Uruguay combina Doble Voto Simultáneo (se vota partido y fracción/lista a la vez) con hojas de votación "
            "cerradas y bloqueadas (el votante no cambia el orden de los nombres). El financiamiento combina subsidios "
            "públicos por voto válido y aportes privados sujetos a topes y rendición ante la Corte Electoral "
            "(Ley 18.485 y reforma Ley 20.292)."
        ),
        "quien_decide": (
            "Las cúpulas y líderes de sector definen el orden en cada lista; la Corte Electoral controla los padrones, "
            "las hojas de votación, el pago del subsidio por voto y la fiscalización de las rendiciones de campaña."
        ),
        "incentivos_estructurales": [
            "Las listas cerradas y bloqueadas dan alto poder a quien arma el orden de la lista e incentivan disciplina interna hacia el sector.",
            "El Doble Voto Simultáneo permite que distintas corrientes compitan dentro de un mismo partido sumando votos para el lema, lo que favorece fracciones estables y coaliciones internas.",
            "El financiamiento público por voto reduce la dependencia exclusiva de grandes donantes, pero beneficia en proporción directa a los lemas y sectores que ya tienen mayor caudal electoral.",
        ],
        "control_y_limite_real": (
            "La Ley 20.292 reforzó la publicidad y controles sobre aportes, pauta y rendiciones de campaña. "
            "El límite práctico suele estar en la fiscalización en tiempo real de gastos indirectos o aportes no monetarios "
            "y en que las sanciones suelen aplicarse después de ocurrida la elección."
        ),
        "herramientas_sugeridas": [
            "consultar_norma_impo",
            "buscar_web",
        ],
        "urls_oficiales": [
            "https://www.impo.com.uy/bases/leyes/18485-2009",
            "https://www.corteelectoral.gub.uy/",
        ],
    },
    {
        "id": "transparencia_reservas_y_jutep",
        "tema": "Información reservada (Ley 18.381) y declaraciones juradas / omisos (JUTEP)",
        "keywords": [
            "informacion reservada", "reserva 15 anos", "ley 18381", "uaip",
            "jutep", "declaracion jurada", "omisos", "sobre cerrado", "ley cristal",
            "ley 17060", "ley 19797", "retencion sueldo omisos", "opacidad",
        ],
        "regla_oficial": (
            "La Ley 18.381 (Arts. 9 a 11) permite clasificar información como 'reservada' hasta por 15 años (seguridad, "
            "negociaciones, procesos deliberativos, entre otros) mediante resolución fundada; vencidos los 20 días hábiles "
            "de un pedido sin respuesta rige silencio positivo (Art. 18). En ética pública (Leyes 17.060 y 19.797), "
            "la JUTEP publica abiertas las declaraciones de máximas autoridades y mantiene en sobre cerrado las del resto "
            "de los obligados; para omisos se prevé retención de hasta 50% del sueldo."
        ),
        "quien_decide": (
            "Cada organismo clasifica sus reservas (bajo supervisión y criterios de la UAIP); la JUTEP recibe, custodia, "
            "verifica y publica el registro de omisos e incumplimientos de candidatos."
        ),
        "incentivos_estructurales": [
            "Clasificar un documento como reservado ofrece al organismo un margen amplio de protección frente al escrutinio inmediato, porque impugnarlo requiere tiempo y trámite adicional.",
            "Aunque la Ley 18.381 prevé silencio positivo, en la práctica el ciudadano casi siempre debe acudir a la UAIP o a la Justicia si el organismo no entrega los datos.",
            "En JUTEP, el carácter reservado (sobre cerrado) para cargos intermedios reduce la exposición pública de posibles conflictos de interés salvo apertura judicial o administrativa.",
        ],
        "control_y_limite_real": (
            "La UAIP y la JUTEP cumplen un rol clave de estándar y registro público, pero sus capacidades sancionatorias y "
            "recursos de fiscalización directa tienen límites: miles de omisos históricos siguen listados y las reservas "
            "suelen revisarse principalmente cuando un ciudadano reclama o cuando hay controversia pública."
        ),
        "herramientas_sugeridas": [
            "analizar_incentivos_publicos",
            "consultar_control_publico",
            "consultar_jutep",
        ],
        "urls_oficiales": [
            "https://www.impo.com.uy/bases/leyes/18381-2008",
            "https://www.impo.com.uy/bases/leyes/17060-1998",
            "https://www.impo.com.uy/bases/leyes/19797-2019",
        ],
    },
    {
        "id": "empresas_publicas_tarifas_y_democracia_directa",
        "tema": "Empresas públicas, tarifas como herramienta fiscal y frenos de democracia directa",
        "keywords": [
            "empresas publicas", "entes autonomos", "ute", "ancap", "ose", "antel",
            "tarifas publicas", "rentas generales", "versiones a rentas generales",
            "monopolio legal", "referendum", "plebiscito", "veto presidencial",
            "democracia directa", "ursea", "ursec",
        ],
        "regla_oficial": (
            "Las empresas públicas (UTE, ANCAP, OSE, Antel) operan sectores estratégicos o monopolios legales, fijando tarifas "
            "con aprobación del Poder Ejecutivo y con reguladores técnicos (URSEA, URSEC). Parte de sus excedentes se vierte "
            "a Rentas Generales. En el plano político, el veto presidencial solo se levanta con 3/5 de presentes en la Asamblea "
            "General (Const. Art. 138), y la ciudadanía dispone de referéndum derogatorio (25% del padrón) y plebiscito "
            "constitucional (10% del padrón)."
        ),
        "quien_decide": (
            "El Poder Ejecutivo aprueba tarifas y transferencias fiscales junto con los directorios de los entes; "
            "el Parlamento y los reguladores fiscalizan; y la ciudadanía puede activar frenos directos mediante firmas y urnas."
        ),
        "incentivos_estructurales": [
            "Las tarifas públicas funcionan a la vez como precio de un servicio y como variable fiscal: ajustar por encima o por debajo de costos impacta directamente en el déficit y en la inflación antes de elecciones.",
            "Al contar con monopolios legales o posición dominante, las empresas públicas no enfrentan la misma presión competitiva por costos que un mercado abierto, por lo que dependen del diseño regulatorio y el control político.",
            "El veto (3/5 para levantarlo) y los mecanismos de referéndum/plebiscito incentivan al gobierno a negociar cambios amplios antes de aprobar leyes polarizantes.",
        ],
        "control_y_limite_real": (
            "Los reguladores (URSEA y URSEC) emiten informes técnicos (por ejemplo paridad de importación en combustibles), "
            "pero la decisión final tarifaria sigue en manos políticas del Poder Ejecutivo. Por su parte, los referéndums y "
            "plebiscitos requieren una movilización masiva de firmas y recursos, por lo que operan solo en reformas de alto impacto."
        ),
        "herramientas_sugeridas": [
            "consultar_proveedores_y_tarifas",
            "consultar_indicadores_economia",
            "consultar_norma_impo",
        ],
        "urls_oficiales": [
            "https://www.impo.com.uy/bases/constitucion/1967-1967/138",
            "https://www.gub.uy/unidad-reguladora-servicios-energia-agua/",
        ],
    },
]


def lookup_mecanismo_politico(query: str, limit: int = 3) -> list[dict[str, Any]]:
    """Puntúa y devuelve hasta `limit` mecanismos políticos/institucionales de Uruguay."""
    q_norm = _norm(query)
    if not q_norm or limit <= 0:
        return []

    syn_suggestions = expand_legal_synonyms(query, max_additions=6)
    expanded_norms = [_norm(t) for t in syn_suggestions]
    q_tokens = set(q_norm.split())

    scored: list[tuple[int, int, dict[str, Any]]] = []
    for idx, entry in enumerate(MECANISMOS_POLITICOS_UY):
        score = 0
        tema_norm = _norm(entry["tema"])
        regla_norm = _norm(entry["regla_oficial"])
        decide_norm = _norm(entry["quien_decide"])

        for kw in entry.get("keywords") or []:
            kw_norm = _norm(kw)
            if not kw_norm:
                continue
            is_multi = " " in kw_norm
            if _contains_phrase(q_norm, kw_norm):
                score += 14 if is_multi else 8
            else:
                for exp_norm in expanded_norms:
                    if _contains_phrase(exp_norm, kw_norm):
                        score += 6 if is_multi else 3
                        break

        for tok in q_tokens:
            if len(tok) < 4 or tok in _STOPWORDS:
                continue
            if _contains_phrase(tema_norm, tok):
                score += 3
            elif _contains_phrase(decide_norm, tok):
                score += 2
            elif _contains_phrase(regla_norm, tok):
                score += 1

        if score >= 5:
            scored.append((score, -idx, entry))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [dict(item[2]) for item in scored[:limit]]


__all__ = [
    "UY_LEGAL_SYNONYMS",
    "CURATED_IMPO_ALIASES",
    "MAPA_COMPETENCIAS_UY",
    "MECANISMOS_POLITICOS_UY",
    "_norm",
    "expand_legal_synonyms",
    "resolve_impo_alias",
    "lookup_mecanismo_politico",
    "lookup_mapa_estado",
]
