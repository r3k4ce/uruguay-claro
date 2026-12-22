"""Institutional competency catalog for Uruguayan public bodies."""

from __future__ import annotations

MAPA_COMPETENCIAS_UY: list[dict[str, object]] = [
    {
        "id": "salud",
        "tema": "Salud, mutualistas, tiempos de espera y medicamentos de alto costo",
        "keywords": [
            "salud",
            "mutualista",
            "iamc",
            "asse",
            "msp",
            "junasa",
            "fnr",
            "fonasa",
            "remedios",
            "medicamentos caros",
            "alto costo",
            "tiempos de espera",
            "medico",
            "especialista",
            "hospital",
            "carne de salud",
            "salud mental",
            "derechos del paciente",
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
            "y articula la cobertura financiera de procedimientos y fármacos de alto costo "
            "mediante el FNR."
        ),
        "como_reclamar_o_actuar": [
            (
                "Presentar reclamo por escrito ante la Oficina de Atención al Usuario del "
                "prestador (IAMC o ASSE) guardando número de trámite."
            ),
            (
                "Si excede los tiempos máximos de espera o niega prestaciones incluidas en el "
                "PIAS/FTM, elevar denuncia ante el MSP / JUNASA."
            ),
            (
                "Para medicamentos o técnicas de alto costo, solicitar indicación médica "
                "fundada y tramitar cobertura ante el FNR (o evaluar acción de amparo con "
                "asesoría letrada)."
            ),
        ],
        "plazos_clave": (
            "Decreto 359/007 fija plazos máximos orientativos: hasta 24 h medicina "
            "general/pediatría/ginecología, "
            "30 días para especialidades médicas y hasta 180 días para cirugías coordinadas"
            " no urgentes."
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
            "trabajo",
            "mtss",
            "igtss",
            "despido",
            "echaron",
            "aguinaldo",
            "vacaciones",
            "salario vacacional",
            "horas extras",
            "descanso",
            "feriado",
            "teletrabajo",
            "trabajo en negro",
            "informal",
            "domestica",
            "rural",
            "consejos de salarios",
            "acoso sexual laboral",
            "sindical",
            "liquidacion",
            "sueldo",
        ],
        "organismo_primario": "Ministerio de Trabajo y Seguridad Social (MTSS) / IGTSS",
        "organismos_relacionados": [
            "Consejos de Salarios",
            "BPS (registro y aportes laborales)",
            "Banco de Seguros del Estado (BSE)",
            "Juzgados Letrados de Trabajo",
        ],
        "que_hace": (
            "Asesora en normativa laboral, realiza cálculos orientativos de liquidación por"
            " egreso, "
            "media conflictos individuales en audiencias de conciliación y fiscaliza "
            "condiciones de trabajo "
            "e informalidad mediante la Inspección General del Trabajo y la Seguridad "
            "Social (IGTSS)."
        ),
        "como_reclamar_o_actuar": [
            (
                "Agendar consulta salarial en el MTSS para verificar diferencias, aguinaldo, "
                "licencia, salario vacacional o IPD."
            ),
            (
                "Solicitar audiencia de conciliación laboral previa (obligatoria antes de "
                "iniciar juicio laboral)."
            ),
            (
                "Ante trabajo en negro, incumplimiento de seguridad, acoso o persecución "
                "sindical, presentar denuncia (presencial o confidencial según el caso) ante la"
                " IGTSS."
            ),
        ],
        "plazos_clave": (
            "Prescripción de créditos laborales: 1 año para exigir haberes tras el fin de "
            "la relación laboral "
            "(hasta 5 años hacia atrás desde la exigibilidad). Para seguro de paro ante "
            "BPS: hasta 30 días tras el cese."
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
            "alquiler",
            "arrendamiento",
            "desalojo",
            "garantia de alquiler",
            "gastos comunes",
            "copropiedad",
            "propiedad horizontal",
            "edificio",
            "inquilino",
            "propietario",
            "anda",
            "cgn",
            "bhu",
            "luc alquiler",
        ],
        "organismo_primario": (
            "Ministerio de Vivienda y Ordenamiento Territorial (MVOT) / Poder Judicial"
        ),
        "organismos_relacionados": [
            "Contaduría General de la Nación (CGN)",
            "ANDA",
            "BHU (depósitos en garantía)",
            "Juzgados de Paz",
        ],
        "que_hace": (
            "Regula contratos y garantías públicas de arrendamiento (CGN/MVOT), mientras "
            "que los conflictos "
            "por desalojos, rescisiones, cobros de alquileres o gastos comunes se dirimen "
            "ante los Juzgados de Paz "
            "según el régimen legal aplicable (Ley 14.219 o régimen sin garantía de la LUC)."
        ),
        "como_reclamar_o_actuar": [
            (
                "Verificar bajo qué régimen se firmó el contrato (Ley 14.219 con garantía o "
                "arrendamiento sin garantía Ley 19.889)."
            ),
            (
                "Ante conflictos con garantía CGN o ANDA (reclamos de pago, devolución o "
                "entrega de llaves), gestionar trámite en la entidad garante."
            ),
            (
                "Ante intimaciones de desalojo o problemas graves en propiedad horizontal, "
                "consultar inmediatamente a abogado o Defensoría Pública antes de que venzan "
                "los plazos judiciales."
            ),
        ],
        "plazos_clave": (
            "Bajo Ley 14.219: buen pagador con plazo vencido suele contar con 1 año de "
            "plazo de desalojo; "
            "mal pagador, 20 días. Bajo régimen sin garantía (LUC), los plazos son "
            "sustancialmente más breves."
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
            "consumidor",
            "defensa del consumidor",
            "compra",
            "garantia",
            "producto fallado",
            "devolucion",
            "publicidad enganosa",
            "precio",
            "precios uy",
            "comercio",
            "reclamo comercial",
            "contrato adhesion",
        ],
        "organismo_primario": "Unidad Defensa del Consumidor (MEF)",
        "organismos_relacionados": [
            "Sistema de Información de Precios al Consumidor (precios.uy)",
            "Poder Judicial (si no hay acuerdo en conciliación)",
            "Intendencias (bromatología e higiene comercial)",
        ],
        "que_hace": (
            "Asesora a consumidores, recibe reclamos por incumplimiento de garantías, "
            "cargos indebidos o "
            "publicidad engañosa, convoca audiencias administrativas de mediación y publica"
            " precios de referencia."
        ),
        "como_reclamar_o_actuar": [
            (
                "Reclamar primero ante el comercio o proveedor dejando constancia escrita "
                "(correo, formulario web o factura)."
            ),
            (
                "Reunir comprobantes (factura, contrato, capturas de publicidad y respuesta del"
                " proveedor)."
            ),
            (
                "Ingresar reclamo en línea ante la Unidad Defensa del Consumidor del MEF o "
                "solicitar audiencia conciliatoria."
            ),
        ],
        "plazos_clave": (
            "En compras fuera del local comercial (ej. por internet), derecho de retracto "
            "de 5 días hábiles desde la recepción "
            "o firma del contrato. Vicios ocultos en bienes no duraderos: 30 días "
            "(duraderos: 90 días, salvo garantía mayor)."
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
            "banco",
            "bcu",
            "estafa",
            "phishing",
            "reclamo bancario",
            "tarjeta",
            "prestamo",
            "credito",
            "usura",
            "poliza de seguro",
            "aseguradora",
            "cargo no reconocido",
            "sobreendeudamiento",
            "fraude",
            "transferencia",
            "dolar",
        ],
        "organismo_primario": (
            "Banco Central del Uruguay (BCU) — Superintendencia de Servicios Financieros"
        ),
        "organismos_relacionados": [
            "Bancos e instituciones de intermediación financiera",
            "Ministerio del Interior (Delitos Informáticos / Seccionales)",
            "Fiscalía General de la Nación",
        ],
        "que_hace": (
            "Supervisa bancos, financieras, emisores de dinero electrónico y aseguradoras; "
            "atiende reclamos de usuarios financieros cuando la entidad no responde "
            "satisfactoriamente "
            "y publica tasas, cotizaciones y Central de Riesgos. Las estafas penales "
            "corresponden a Policía y Fiscalía."
        ),
        "como_reclamar_o_actuar": [
            (
                "En caso de fraude o cargo no reconocido, bloquear de inmediato "
                "tarjetas/cuentas y presentar reclamo formal ante la entidad."
            ),
            (
                "Guardar número de gestión; si la entidad no resuelve o la respuesta es "
                "insatisfactoria, elevar reclamo ante Atención al Usuario Financiero del BCU."
            ),
            (
                "Si existió estafa o phishing, realizar además denuncia penal en seccional "
                "policial o ante Fiscalía aportando capturas, comprobantes y teléfonos."
            ),
        ],
        "plazos_clave": (
            "Las instituciones financieras supervisadas cuentan con hasta 15 días corridos "
            "para responder reclamos "
            "(prorrogables excepcionalmente por causa justificada). El BCU interviene tras "
            "esa instancia previa."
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
            "luz",
            "agua",
            "ute",
            "ose",
            "ancap",
            "ursea",
            "nafta",
            "gasoil",
            "supergas",
            "garrafa",
            "glp",
            "tarifa electrica",
            "saneamiento",
            "corte de luz",
            "corte de agua",
            "estacion de servicio",
            "combustible",
        ],
        "organismo_primario": "URSEA (Unidad Reguladora de Servicios de Energía y Agua)",
        "organismos_relacionados": [
            "UTE",
            "OSE",
            "ANCAP",
            "Ministerio de Industria, Energía y Minería (MIEM)",
        ],
        "que_hace": (
            "Regula y controla la calidad, seguridad y tarifas técnicas de energía "
            "eléctrica, agua potable, "
            "saneamiento, combustibles líquidos y supergás (GLP), y recibe denuncias de "
            "usuarios tras reclamo previo al prestador."
        ),
        "como_reclamar_o_actuar": [
            (
                "Ingresar reclamo comercial o técnico ante el prestador (UTE, OSE o "
                "distribuidora de supergás/estación) y guardar el número de expediente."
            ),
            (
                "Si no hay respuesta o el servicio incumple parámetros de calidad, seguridad o "
                "facturación, denunciar en URSEA adjuntando facturas y comprobantes."
            ),
            (
                "En daños a electrodomésticos por fallas de tensión, documentar el hecho y "
                "gestionar indemnización ante UTE antes de reparar si es posible."
            ),
        ],
        "plazos_clave": (
            "Los reclamos ante el prestador deben realizarse dentro del vencimiento de la "
            "factura en discusión "
            "o apenas ocurrido el incidente técnico; URSEA tramita el reclamo una vez "
            "acreditado el intento previo."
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
            "internet",
            "celular",
            "telefonia",
            "ursec",
            "antel",
            "banda ancha",
            "portabilidad",
            "tv cable",
            "linea fija",
            "roaming",
            "correo postal",
            "factura celular",
            "baja servicio",
        ],
        "organismo_primario": "URSEC (Unidad Reguladora de Servicios de Comunicaciones)",
        "organismos_relacionados": [
            "ANTEL",
            "Operadores privados de telefonía e internet",
            "Unidad Defensa del Consumidor (MEF)",
        ],
        "que_hace": (
            "Regula y fiscaliza telecomunicaciones, radiodifusión y servicios postales; "
            "interviene en reclamos de usuarios por cobros indebidos, dificultades para dar"
            " de baja contratos, "
            "calidad de conexión y portabilidad numérica."
        ),
        "como_reclamar_o_actuar": [
            (
                "Presentar reclamo ante el operador (ANTEL u otra compañía) conservando número "
                "de ticket o constancia escrita."
            ),
            (
                "Si el operador no responde en plazo o rechaza injustificadamente el reclamo, "
                "elevar denuncia formal ante URSEC."
            ),
            (
                "Para portabilidad numérica, verificar ausencia de deuda vencida o plazos "
                "mínimos contractuales vigentes."
            ),
        ],
        "plazos_clave": (
            "El prestador suele contar con 15 días hábiles para responder el reclamo previo"
            " antes de habilitar "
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
            "informacion publica",
            "pedido de informes",
            "uaip",
            "transparencia",
            "ley 18381",
            "solicitud de acceso",
            "organismo publico",
            "datos abiertos",
            "silencio positivo",
        ],
        "organismo_primario": "UAIP (Unidad de Acceso a la Información Pública)",
        "organismos_relacionados": [
            "Organismo público sujeto obligado",
            "Parlamento del Uruguay (pedidos de informes legislativos)",
            "Juzgados Letrados de lo Contencioso Administrativo",
        ],
        "que_hace": (
            "Garantiza el derecho ciudadano a solicitar y recibir información pública en "
            "poder del Estado "
            "(administración central, entes, intendencias y personas públicas no estatales), "
            "supervisa transparencia activa y asesora frente a negativas injustificadas."
        ),
        "como_reclamar_o_actuar": [
            (
                "Enviar solicitud escrita al sujeto obligado indicando datos de contacto e "
                "identificación precisa de la información (no requiere expresar motivo)."
            ),
            "Exigir constancia con fecha de ingreso para computar el plazo legal de respuesta.",
            (
                "Si el organismo niega la entrega o vence el plazo sin responder, presentar "
                "denuncia ante la UAIP o iniciar acción judicial de acceso a la información."
            ),
        ],
        "plazos_clave": (
            "20 días hábiles para responder (prorrogables una sola vez por otros 20 días "
            "hábiles por razones excepcionales fundadas). "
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
            "datos personales",
            "clearing",
            "urcdp",
            "agesic",
            "habeas data",
            "ley 18331",
            "informe comercial",
            "deuda antigua",
            "privacidad",
            "rectificacion",
            "supresion de datos",
        ],
        "organismo_primario": "URCDP (Unidad Reguladora y de Control de Datos Personales — AGESIC)",
        "organismos_relacionados": [
            "Central de Riesgos del BCU",
            "Equifax / Clearing de Informes",
            "Poder Judicial (acción de habeas data)",
        ],
        "que_hace": (
            "Fiscaliza el cumplimiento de la normativa de protección de datos personales, "
            "inscribe bases de datos y atiende denuncias por tratamiento ilícito, falta de "
            "consentimiento "
            "o permanencia indebida de deudas en registros comerciales."
        ),
        "como_reclamar_o_actuar": [
            (
                "Ejercer por escrito los derechos de acceso, rectificación, actualización o "
                "supresión directamente ante el responsable de la base de datos."
            ),
            (
                "Si no responde en plazo o mantiene información inexacta o vencida, denunciar "
                "ante la URCDP."
            ),
            "También puede interponerse acción judicial de hábeas data ante el Poder Judicial.",
        ],
        "plazos_clave": (
            "5 días hábiles para responder solicitudes de acceso, rectificación o supresión. "
            "Los datos de deudas impagas en bases comerciales pueden permanecer hasta 5 "
            "años (prorrogables hasta 10 años en casos con gestión judicial/comunicación); "
            "una vez cancelada la deuda, deben actualizarse o suprimirse según corresponda "
            "(máximo 3 años como antecedente)."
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
            "transito",
            "multa",
            "multa de transito",
            "patente",
            "sucive",
            "libreta de conducir",
            "punc",
            "alcoholemia",
            "alcohol cero",
            "unasev",
            "policia caminera",
            "intendencia",
            "radar",
            "infraccion",
        ],
        "organismo_primario": "SUCIVE / Intendencias Departamentales",
        "organismos_relacionados": [
            "UNASEV (Unidad Nacional de Seguridad Vial)",
            "Dirección Nacional de Policía Caminera (rutas nacionales)",
            "Tribunal de lo Contencioso Administrativo (TCA)",
        ],
        "que_hace": (
            "Administra el cobro unificado de patente de rodados e infracciones de tránsito"
            " (SUCIVE); "
            "las Intendencias emiten licencias de conducir y fiscalizan calles "
            "departamentales, mientras Policía Caminera "
            "fiscaliza rutas nacionales bajo normas de UNASEV."
        ),
        "como_reclamar_o_actuar": [
            "Consultar multas y patente en SUCIVE por padrón y matrícula.",
            (
                "Para impugnar una multa, presentar recurso o descargo escrito ante la "
                "Intendencia correspondiente o ante el Ministerio del Interior (si fue Policía "
                "Caminera), adjuntando pruebas."
            ),
            (
                "Por pagos atrasados de patente, verificar convenios vigentes en SUCIVE antes "
                "de efectuar la transferencia del vehículo."
            ),
        ],
        "plazos_clave": (
            "El plazo constitucional para recurrir actos administrativos (como multas "
            "notificadas) es de 10 días corridos "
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
            "bps",
            "jubilacion",
            "pension",
            "seguro de paro",
            "licencia medica",
            "certificacion medica",
            "afap",
            "reforma previsional",
            "embarazo",
            "licencia maternal",
            "licencia paternal",
            "accidente de trabajo",
            "bse",
            "asignacion familiar",
            "fonasa devolucion",
        ],
        "organismo_primario": "Banco de Previsión Social (BPS)",
        "organismos_relacionados": [
            "AFAP (Administradoras de Fondos de Ahorro Previsional)",
            "Banco de Seguros del Estado (BSE — accidentes laborales)",
            "Ministerio de Trabajo y Seguridad Social (MTSS)",
        ],
        "que_hace": (
            "Gestiona el régimen previsional y prestaciones activas: jubilaciones, pensiones, "
            "seguro de paro, subsidio por enfermedad, maternidad, paternidad, cuidados, "
            "asignaciones familiares "
            "y liquidación anual de devolución de excedentes FONASA."
        ),
        "como_reclamar_o_actuar": [
            (
                "Consultar historia laboral y estado de prestaciones en el portal de Usuario "
                "Personal BPS."
            ),
            (
                "En accidentes de trabajo o enfermedades profesionales, exigir atención e "
                "ingreso de denuncia ante el BSE."
            ),
            (
                "Si existe disconformidad con una resolución de BPS (ej. denegación de "
                "jubilación o error en historia laboral), interponer recursos administrativos "
                "de revocación y jerárquico en plazo."
            ),
        ],
        "plazos_clave": (
            "Solicitud de seguro de desempleo: 30 días desde la desvinculación. "
            "Recursos administrativos contra resoluciones de BPS: 10 días corridos desde la"
            " notificación."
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
            "impuestos",
            "dgi",
            "irpf",
            "iass",
            "iva",
            "facturacion",
            "cfe",
            "monotributo",
            "unipersonal",
            "rut",
            "declaracion jurada irpf",
            "alivio fiscal",
            "devolucion irpf",
            "tributos",
        ],
        "organismo_primario": "Dirección General Impositiva (DGI — MEF)",
        "organismos_relacionados": [
            "BPS (recaudación conjunta de monotributo y unipersonales)",
            "Ministerio de Economía y Finanzas (MEF)",
            "Tribunal de lo Contencioso Administrativo (TCA)",
        ],
        "que_hace": (
            "Recauda y fiscaliza los tributos nacionales internos (IRPF, IASS, IVA, IRAE, "
            "Patrimonio, IMESI), "
            "administra el Registro Único Tributario (RUT) y el régimen de Comprobantes "
            "Fiscales Electrónicos (CFE)."
        ),
        "como_reclamar_o_actuar": [
            (
                "Ingresar con identidad digital a Servicios en Línea de DGI para revisar "
                "declaraciones sugeridas, créditos o deudas."
            ),
            (
                "Para dudas de encuadre tributario, solicitar consulta vinculante o "
                "asesoramiento en DGI."
            ),
            (
                "Si recibe una determinación tributaria o multa que considera errónea, "
                "interponer recursos administrativos de revocación y jerárquico con "
                "asesoramiento contable o legal."
            ),
        ],
        "plazos_clave": (
            "Declaraciones juradas anuales de IRPF e IASS suelen presentarse entre junio y "
            "agosto según calendario DGI. "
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
            "compras estatales",
            "licitacion",
            "compra estatal",
            "arce",
            "tocaf",
            "tcr",
            "tribunal de cuentas",
            "jutep",
            "declaracion jurada",
            "etica publica",
            "corrupcion",
            "gasto publico",
            "presupuesto",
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
            "JUTEP recibe declaraciones juradas de autoridades y promueve la ética en la "
            "función pública."
        ),
        "como_reclamar_o_actuar": [
            (
                "Consultar pliegos, adjudicaciones y proveedores en el portal de Compras "
                "Estatales (ARCE)."
            ),
            (
                "Proveedores pueden observar o recurrir adjudicaciones ante el organismo "
                "licitante (con efecto suspensivo según TOCAF)."
            ),
            (
                "Ante presuntas irregularidades éticas o conflictos de interés de funcionarios "
                "públicos, presentar denuncia ante JUTEP (o penal en Fiscalía si constituye "
                "delito)."
            ),
        ],
        "plazos_clave": (
            "Recursos contra adjudicaciones en licitaciones: 10 días corridos desde "
            "notificación o publicación. "
            "Las declaraciones juradas públicas obligatorias se actualizan periódicamente "
            "según Ley 17.060."
        ),
        "leyes_clave": [
            "Decreto 150/2012 (TOCAF)",
            "Ley 17.060 (Ley Cristal / Declaraciones Juradas)",
            "Ley 19.823 (Código de Ética en la Función Pública)",
            "Ley 20.446 (Presupuesto Nacional 2025-2029)",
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
            "juicio gratis",
            "abogado gratis",
            "defensoria publica",
            "defensor de oficio",
            "poder judicial",
            "fiscalia",
            "denuncia penal",
            "bjn",
            "jurisprudencia",
            "divorcio",
            "sucesion",
            "herencia",
            "quiebra",
            "concurso de acreedores",
            "derecho de autor",
        ],
        "organismo_primario": "Poder Judicial / Defensoría Pública / Fiscalía General de la Nación",
        "organismos_relacionados": [
            "Consultorio Jurídico de la Facultad de Derecho (UdelaR)",
            "Ministerio del Interior (toma de denuncias)",
            "Base de Jurisprudencia Nacional (BJN)",
        ],
        "que_hace": (
            "El Poder Judicial resuelve litigios civiles, laborales, de familia, "
            "comerciales y penales; "
            "la Defensoría Pública provee patrocinio letrado gratuito a personas de escasos"
            " recursos; "
            "Fiscalía dirige la investigación penal pública."
        ),
        "como_reclamar_o_actuar": [
            (
                "Si no cuenta con ingresos suficientes para abogado particular, solicitar "
                "patrocinio en la Defensoría Pública correspondiente a su zona o en el "
                "Consultorio Jurídico de UdelaR."
            ),
            (
                "Para delitos (estafa, hurto, amenazas, violencia), denunciar en seccional "
                "policial o directamente ante Fiscalía General de la Nación."
            ),
            (
                "Para consultar sentencias y criterios judiciales vigentes en Uruguay, buscar "
                "en la Base de Jurisprudencia Nacional (BJN)."
            ),
        ],
        "plazos_clave": (
            "Los plazos procesales varían según materia (civil, laboral, familia o penal) y"
            " son perentorios; "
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
            "violencia domestica",
            "violencia de genero",
            "inmujeres",
            "inau",
            "pension alimenticia",
            "tenencia",
            "visitas",
            "ninez",
            "adolescencia",
            "medidas cautelares",
            "tobillera",
            "linea 0800 4141",
            "familia",
        ],
        "organismo_primario": "InMujeres (MIDES) / INAU / Juzgados Especializados de Familia",
        "organismos_relacionados": [
            "Ministerio del Interior (Comisarías Especializadas y 911)",
            "Fiscalía General de la Nación",
            "Defensoría Pública (área Familia)",
        ],
        "que_hace": (
            "Brinda asistencia psicosocial y jurídica en situaciones de violencia doméstica"
            " o basada en género "
            "(InMujeres/MIDES), protege derechos de niñas, niños y adolescentes (INAU) y "
            "decreta medidas "
            "de protección, pensiones alimenticias y regímenes de tenencia (Poder Judicial)."
        ),
        "como_reclamar_o_actuar": [
            (
                "Ante emergencia o riesgo inmediato, llamar al 911. Para orientación "
                "confidencial gratuita en violencia de género, comunicarse al 0800 4141 (o "
                "*4141 desde celular)."
            ),
            (
                "Ante vulneración de derechos de niños o adolescentes, comunicarse con la Línea"
                " Azul de INAU (0800 5050)."
            ),
            (
                "Para fijar pensión alimenticia, tenencia o visitas, concurrir con abogado "
                "particular, Defensoría Pública o Consultorio Jurídico de UdelaR ante Juzgado "
                "de Familia."
            ),
        ],
        "plazos_clave": (
            "Las medidas de protección urgentes en violencia doméstica o basada en género "
            "pueden adoptarse "
            "de forma inmediata en sede judicial (con audiencia posterior en plazos muy "
            "breves previstos por Ley 19.580)."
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
            "educacion",
            "anep",
            "mec",
            "udelar",
            "beca",
            "fondo de solidaridad",
            "liceo",
            "escuela",
            "utu",
            "universidad",
            "titulo",
            "revalida",
            "becas mec",
            "boleto estudiantil",
        ],
        "organismo_primario": (
            "ANEP / Ministerio de Educación y Cultura (MEC) / Universidad de la República"
        ),
        "organismos_relacionados": [
            "Fondo de Solidaridad (becas terciarias)",
            "Sistema Nacional de Educación Pública",
        ],
        "que_hace": (
            "ANEP gestiona educación inicial, primaria, secundaria y técnico-profesional (UTU); "
            "MEC coordina política educativa, becas de educación media y registro/reválida "
            "de títulos; "
            "UdelaR y Fondo de Solidaridad administran educación universitaria pública y "
            "becas económicas."
        ),
        "como_reclamar_o_actuar": [
            (
                "Para becas de educación media, postular en convocatorias anuales de Becas MEC;"
                " para terciaria pública, en Fondo de Solidaridad o Servicio Central de "
                "Bienestar Universitario."
            ),
            (
                "Para reválida o reconocimiento de títulos extranjeros, gestionar trámite en "
                "línea ante el MEC o la universidad competente."
            ),
            (
                "Ante problemas de inscripción, convivencia escolar o reclamos académicos, "
                "acudir primero a la dirección del centro educativo y luego a la inspección "
                "correspondiente."
            ),
        ],
        "plazos_clave": (
            "Las convocatorias de becas suelen abrir entre fines de año y los primeros "
            "meses del año lectivo "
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
            "vivienda",
            "mvot",
            "mevir",
            "anv",
            "bhu",
            "cooperativa de vivienda",
            "subsidio alquiler",
            "prestamo hipotecario",
            "compra vivienda",
            "vivienda promovida",
            "terreno",
        ],
        "organismo_primario": "Ministerio de Vivienda y Ordenamiento Territorial (MVOT)",
        "organismos_relacionados": [
            "Agencia Nacional de Vivienda (ANV)",
            "Banco Hipotecario del Uruguay (BHU)",
            "MEVIR (vivienda rural y pequeñas localidades)",
        ],
        "que_hace": (
            "Diseña y ejecuta planes de acceso a vivienda (compra, construcción, "
            "cooperativas, garantía y subsidio de alquiler); "
            "ANV gestiona carteras y comercializaciones; BHU otorga crédito hipotecario y "
            "ahorro previo; MEVIR actúa en el medio rural."
        ),
        "como_reclamar_o_actuar": [
            (
                "Revisar llamados abiertos y requisitos socioeconómicos en el portal del MVOT, "
                "ANV o MEVIR."
            ),
            (
                "Para ahorro previo o crédito hipotecario, simular condiciones y presentar "
                "documentación de ingresos en el BHU u otra institución financiera."
            ),
            (
                "En cooperativas de vivienda, verificar personería jurídica y registro vigente "
                "ante el MVOT."
            ),
        ],
        "plazos_clave": (
            "Los llamados públicos del MVOT, ANV y MEVIR cuentan con ventanas de "
            "inscripción específicas "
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
            "medio ambiente",
            "contaminacion",
            "basura",
            "reciclaje",
            "residuos",
            "arroyo",
            "agua contaminada",
            "tala",
            "monte nativo",
            "forestal",
            "ordenamiento territorial",
            "ministerio de ambiente",
            "fauna",
            "mascota",
        ],
        "organismo_primario": "Ministerio de Ambiente (MA) / Intendencias Departamentales",
        "organismos_relacionados": [
            "DINACEA (Calidad y Evaluación Ambiental)",
            "DINAGUA (Recursos Hídricos)",
            "INBA (Instituto Nacional de Bienestar Animal — MGAP)",
        ],
        "que_hace": (
            "El Ministerio de Ambiente evalúa impactos ambientales, fiscaliza contaminación"
            " industrial/hídrica "
            "y protege áreas naturales; las Intendencias gestionan recolección de residuos,"
            " limpieza urbana y "
            "ordenamiento territorial local; INBA atiende denuncias de maltrato animal."
        ),
        "como_reclamar_o_actuar": [
            (
                "Por basura acumulada, contenedores, reciclaje o podas en vía pública, reclamar"
                " ante la Intendencia local."
            ),
            (
                "Por vertidos contaminantes, afectación a cursos de agua o incumplimientos de "
                "autorización ambiental, denunciar ante el Ministerio de Ambiente adjuntando "
                "ubicación y evidencia."
            ),
            (
                "Por maltrato o abandono de mascotas/animales de compañía, ingresar denuncia "
                "formal ante el INBA (con evidencia fotográfica/testimonial)."
            ),
        ],
        "plazos_clave": (
            "Los proyectos con potencial impacto ambiental significativo requieren "
            "Autorización Ambiental Previa (AAP) "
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
            "ruidos molestos",
            "ruido",
            "musica alta",
            "convivencia",
            "vecino",
            "defensor del vecino",
            "defensoria vecinal",
            "vereda",
            "faltas",
            "espacio publico",
            "mediacion vecinal",
        ],
        "organismo_primario": "Intendencias Departamentales / Policía (faltas)",
        "organismos_relacionados": [
            "Defensoría de Vecinas y Vecinos (Montevideo)",
            "Institución Nacional de Derechos Humanos (INDDHH)",
            "Juzgados de Faltas",
        ],
        "que_hace": (
            "Las Intendencias controlan emisiones sonoras en comercios, eventos y vía "
            "pública mediante inspectores "
            "y mediciones acústicas; la Policía interviene en situaciones agudas o faltas "
            "de orden público; "
            "la Defensoría de Vecinas y Vecinos ofrece mediación y recibe quejas sobre "
            "servicios departamentales."
        ),
        "como_reclamar_o_actuar": [
            (
                "En locales comerciales o fiestas recurrentes, solicitar inspección acústica "
                "ante la Intendencia departamental dejando constancia de dirección y horarios."
            ),
            "Ante ruidos molestos en curso en horario nocturno o disturbios, llamar al 911.",
            (
                "Para conflictos recurrentes de convivencia en edificios o entre vecinos, "
                "evaluar mediación comunitaria, asamblea de copropiedad o denuncia ante Juzgado"
                " de Faltas si aplica."
            ),
        ],
        "plazos_clave": (
            "Los horarios de descanso y límites de decibeles están regulados por ordenanzas"
            " departamentales; "
            "las denuncias recurrentes se atienden con medición presencial en el domicilio "
            "afectado."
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
            "cedula",
            "pasaporte",
            "partida de nacimiento",
            "partida",
            "antecedentes",
            "dnic",
            "dgsr",
            "estado civil",
            "acta de matrimonio",
            "defuncion",
            "policia cientifica",
            "apostilla",
            "documento",
        ],
        "organismo_primario": "DNIC (Ministerio del Interior) / DGSR (MEC)",
        "organismos_relacionados": [
            "Dirección Nacional de Policía Científica (antecedentes)",
            "Ministerio de Relaciones Exteriores (apostilla/consulados)",
        ],
        "que_hace": (
            "La DNIC expide cédulas de identidad y pasaportes; la Dirección General del "
            "Registro de Estado Civil (DGSR) "
            "emite partidas de nacimiento, matrimonio y defunción; Policía Científica emite"
            " certificados de antecedentes judiciales."
        ),
        "como_reclamar_o_actuar": [
            (
                "Agendar día y hora en línea mediante gub.uy/tramites para cédula, pasaporte o "
                "antecedentes judiciales."
            ),
            (
                "Solicitar partidas digitales en el portal del Registro de Estado Civil (DGSR) "
                "indicando oficina, año y datos de inscripción."
            ),
            (
                "Si se requiere utilizar el documento en el exterior, gestionar apostilla de La"
                " Haya en Cancillería tras obtener el testimonio."
            ),
        ],
        "plazos_clave": (
            "Renovación estándar de cédula y pasaporte depende de disponibilidad de agenda;"
            " existen modalidades de trámite urgente "
            "con arancel diferencial. Partidas digitales suelen estar disponibles de forma "
            "inmediata o en pocos días hábiles."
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
            "emprendimiento",
            "empresa",
            "unipersonal",
            "monotributo",
            "rut",
            "habilitacion comercial",
            "bomberos",
            "local comercial",
            "abrir negocio",
            "contribucion inmobiliaria",
            "sas",
            "srl",
            "bromatologia",
            "inversiones",
        ],
        "organismo_primario": "BPS / DGI / Intendencias / Dirección Nacional de Bomberos",
        "organismos_relacionados": [
            "Ventanilla Única de Inversiones / Empresa en el Día",
            "Dirección General de Registros (MEC)",
            "Ministerio de Economía y Finanzas (COMAP — inversiones)",
        ],
        "que_hace": (
            "Permite formalizar la actividad económica ante BPS y DGI (RUT y aportes), "
            "registrar sociedades, obtener permisos de uso del suelo y bromatología ante la"
            " Intendencia "
            "y tramitar la habilitación contra incendios en la Dirección Nacional de Bomberos."
        ),
        "como_reclamar_o_actuar": [
            (
                "Inscribir la empresa (unipersonal, monotributo, SAS u otra forma societaria) "
                "mediante los trámites integrados BPS-DGI en gub.uy."
            ),
            (
                "Consultar viabilidad de uso del suelo y requisitos de habilitación "
                "comercial/bromatológica en la Intendencia correspondiente."
            ),
            (
                "Gestionar en línea la habilitación de Bomberos con técnico registrado según el"
                " tamaño, riesgo y destino del local."
            ),
        ],
        "plazos_clave": (
            "Las altas de unipersonales y monotributo en ventanilla unificada se completan "
            "en días; "
            "las habilitaciones comerciales y de Bomberos requieren mantener renovación "
            "periódica según vigencia otorgada."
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
            "concurso publico",
            "llamado",
            "uruguay concursa",
            "onsc",
            "empleo publico",
            "funcionario publico",
            "ingreso al estado",
            "bases del llamado",
            "sorteo publico",
            "tribunal de concurso",
        ],
        "organismo_primario": "ONSC (Oficina Nacional del Servicio Civil) / Uruguay Concursa",
        "organismos_relacionados": [
            "Organismos contratantes del Estado",
            "Tribunal de lo Contencioso Administrativo (TCA)",
        ],
        "que_hace": (
            "Centraliza los llamados a concurso y selección de personal de la "
            "administración pública "
            "en el portal Uruguay Concursa, y define políticas de carrera administrativa y "
            "vínculos laborales estatales."
        ),
        "como_reclamar_o_actuar": [
            (
                "Crear usuario y postularse en Uruguay Concursa revisando estrictamente bases, "
                "perfil exigido y documentación obligatoria."
            ),
            (
                "Hacer seguimiento de actas, resultados de pruebas, méritos y listas de "
                "prelación publicadas en el propio llamado."
            ),
            (
                "Si detecta un vicio formal o error de puntaje en la evaluación, presentar "
                "consulta o recurso administrativo ante el tribunal del concurso o el organismo"
                " convocante."
            ),
        ],
        "plazos_clave": (
            "Cada llamado fija fecha y hora límite estricta de inscripción sin prórroga "
            "automática. "
            "Para impugnar actos administrativos del concurso: 10 días corridos desde "
            "notificación o publicación."
        ),
        "leyes_clave": [
            "Decreto 500/991 (Procedimiento Administrativo)",
            "Constitución de la República (arts. 58-66 — Estatuto del Funcionario)",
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
