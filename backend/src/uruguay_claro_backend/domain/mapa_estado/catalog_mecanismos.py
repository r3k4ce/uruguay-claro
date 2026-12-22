"""Institutional oversight and political mechanisms catalog for Uruguay."""

from __future__ import annotations

MECANISMOS_POLITICOS_UY: list[dict[str, object]] = [
    {
        "id": "tcr_reiteracion_gastos",
        "tema": "Observaciones y reiteración del gasto ante el Tribunal de Cuentas (TCR)",
        "keywords": [
            "tribunal de cuentas",
            "tcr",
            "reiteracion",
            "reiterar gasto",
            "gasto observado",
            "observacion",
            "articulo 211",
            "control del gasto",
            "gastar igual",
            "ilegalidad gasto",
            "ordenador de gasto",
        ],
        "regla_oficial": (
            "Constitución de la República, Art. 211 literal B: el Tribunal de Cuentas (TCR)"
            " interviene "
            "preventivamente en gastos y pagos de todo el Estado para verificar legalidad. "
            "Si detecta un "
            "apartamiento de la norma, formula una observación."
        ),
        "quien_decide": (
            "El TCR observa, pero el ordenador del gasto (ministro, director de ente, "
            "intendente o jerarca "
            "habilitado) puede insistir y reiterar el gasto bajo su responsabilidad, "
            "remitiendo los "
            "antecedentes a la Asamblea General (o Junta Departamental en intendencias)."
        ),
        "incentivos_estructurales": [
            (
                "El jerarca tiene incentivos a priorizar continuidad o rapidez operativa, "
                "porque reiterar no frena la ejecución en el momento."
            ),
            (
                "El costo político de una observación depende de la visibilidad pública y de si"
                " la oposición controla o presiona en el órgano legislativo."
            ),
            (
                "Cuando la misma fuerza política que ordena el gasto tiene mayoría en la "
                "Asamblea General o Junta Departamental, la revisión posterior suele tener bajo"
                " impacto inmediato."
            ),
        ],
        "control_y_limite_real": (
            "El control es preventivo en la detección, pero NO es vinculante ni suspensivo "
            "frente a la reiteración: "
            "el Estado puede ejecutar igual el gasto observado y la consecuencia principal "
            "queda trasladada al terreno "
            "político o, en casos graves, a eventuales responsabilidades administrativas o "
            "penales posteriores."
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
            "compra directa",
            "compra por excepcion",
            "excepcion",
            "tocaf",
            "licitacion",
            "licitacion publica",
            "licitacion abreviada",
            "arce",
            "fraccionamiento",
            "convenio directo",
            "proveedor del estado",
            "concentracion de proveedores",
            "discrecionalidad compras",
        ],
        "regla_oficial": (
            "TOCAF (Decreto 150/012), Art. 33: la regla general para contratar con fondos "
            "públicos es la "
            "licitación pública (o abreviada según monto). El artículo 33 habilita compras "
            "directas hasta "
            "ciertos topes y compras por excepción por causales taxativas (urgencia, "
            "proveedor único, "
            "convenios entre organismos, entre otras)."
        ),
        "quien_decide": (
            "Cada unidad compradora y ordenador competente elige el procedimiento según "
            "monto y causal, "
            "bajo supervisión posterior de ARCE, el TCR y la auditoría pública."
        ),
        "incentivos_estructurales": [
            (
                "Las compras directas y excepciones reducen tiempos y trámites administrativos "
                "frente a una licitación completa, generando un incentivo práctico a usarlas "
                "ante urgencias o baja dotación técnica."
            ),
            (
                "Al reducir la competencia abierta entre oferentes, aumenta la discrecionalidad"
                " sobre a quién se invita o contrata y el riesgo de depender siempre de los "
                "mismos proveedores."
            ),
            (
                "Cuando las unidades ejecutoras operan con muchos pedidos pequeños y frecuentes"
                " (por ejemplo hospitales o áreas operativas), la compra directa tiende a "
                "concentrar la cantidad de trámites, aunque los montos grandes suelen "
                "concentrarse en licitaciones."
            ),
        ],
        "control_y_limite_real": (
            "El TOCAF prohíbe fraccionar gastos para eludir topes de licitación y exige "
            "publicar adjudicaciones en ARCE y RUPE. "
            "El límite real está en la calidad de la justificación caso a caso: auditar "
            "miles de compras directas o excepciones "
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
            "presupuesto",
            "presupuesto quinquenal",
            "rendicion de cuentas",
            "iniciativa privativa",
            "articulo 86",
            "articulo 214",
            "articulo 229",
            "ano electoral",
            "ciclo electoral",
            "aumentar gasto",
            "crear cargos",
        ],
        "regla_oficial": (
            "Constitución, Arts. 86, 214 a 222 y 229: solo el Poder Ejecutivo puede "
            "proponer la creación de empleos, "
            "sueldos, jubilaciones o aumento de gasto presupuestal (iniciativa privativa). "
            "Además, el Art. 229 prohíbe "
            "aprobar aumentos de retribuciones, crear cargos o generar gasto en los 12 "
            "meses previos a las elecciones ordinarias."
        ),
        "quien_decide": (
            "El Poder Ejecutivo fija el techo y la estructura del presupuesto quinquenal y "
            "cada Rendición de Cuentas; "
            "el Parlamento puede reducir, suprimir o reasignar partidas dentro del techo, "
            "pero no aumentarlo sin iniciativa del Ejecutivo."
        ),
        "incentivos_estructurales": [
            (
                "La iniciativa privativa concentra la negociación fiscal en Presidencia y el "
                "MEF, reduciendo la puja desordenada por gasto individual en el Parlamento."
            ),
            (
                "El freno de 12 meses antes de las elecciones empuja a concentrar decisiones "
                "presupuestales, obras o ajustes salariales en los primeros años y en la "
                "penúltima Rendición de Cuentas."
            ),
            (
                "Los legisladores y sectores buscan incidir mediante mensajes complementarios "
                "del Ejecutivo o reasignaciones entre incisos para mostrar resultados a sus "
                "bases."
            ),
        ],
        "control_y_limite_real": (
            "El Parlamento solo puede recortar o mover recursos ya propuestos, salvo que "
            "acuerde un mensaje adicional con el Ejecutivo. "
            "Además, el Art. 229 frena gastos nuevos en el último año, pero no impide "
            "ejecutar partidas aprobadas antes ni variar tarifas o ritmos de inversión ya "
            "autorizados."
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
            "cargo de confianza",
            "particular confianza",
            "escalafon p",
            "escalafon q",
            "venia",
            "venias",
            "senado",
            "articulo 187",
            "pase en comision",
            "directores entes",
            "designacion politica",
            "designacion directa",
        ],
        "regla_oficial": (
            "En el Presupuesto Nacional los escalafones P (políticos electivos o "
            "ministeriales) y Q (particular confianza) "
            "se designan y remueven sin concurso. Para los directorios de Entes Autónomos y"
            " Servicios Descentralizados "
            "(Constitución, Art. 187), el Ejecutivo requiere venia del Senado por 3/5; si "
            "no se resuelve en 60 días, "
            "puede reiterar la propuesta y basta mayoría absoluta de los presentes."
        ),
        "quien_decide": (
            "El Poder Ejecutivo propone y designa en P/Q y en entes; el Senado otorga o "
            "niega venias; "
            "y el Parlamento o jerarcas autorizan pases en comisión de funcionarios de "
            "carrera hacia despachos políticos."
        ),
        "incentivos_estructurales": [
            (
                "Los cargos P y Q permiten al gobierno de turno asegurar lealtad política y "
                "capacidad de dirección rápida en áreas clave."
            ),
            (
                "La regla de los 60 días del Art. 187 reduce el poder de bloqueo de la "
                "oposición en el Senado e incentiva negociar paquetes de cargos (participación "
                "opositora en directorios y organismos de control)."
            ),
            (
                "Los pases en comisión permiten reforzar equipos políticos sin crear plazas "
                "nuevas permanentes en el despacho, pero restan personal técnico en los "
                "organismos de origen."
            ),
        ],
        "control_y_limite_real": (
            "Los cargos P y Q deben estar previstos en la ley presupuestal y sus "
            "remuneraciones son públicas, pero no pasan por "
            "concurso abierto de méritos como los funcionarios de carrera (Uruguay "
            "Concursa). En las venias, el umbral de 3/5 "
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
        "tema": (
            "Pedidos de informes, interpelaciones, censura/disolución "
            "y leyes de urgente consideración"
        ),
        "keywords": [
            "pedido de informes",
            "pedidos sin respuesta",
            "articulo 118",
            "articulo 119",
            "llamado a sala",
            "interpelacion",
            "censura",
            "censura ministerial",
            "disolucion camaras",
            "articulo 147",
            "articulo 148",
            "luc",
            "urgente consideracion",
            "sancion ficta",
            "articulo 168",
        ],
        "regla_oficial": (
            "Constitución: Art. 118 habilita pedidos de informes (el ministerio debe "
            "responder en 45 días; si vence, la Cámara puede "
            "'hacer suyo' el pedido). Art. 119 regula llamados a sala (interpelaciones). "
            "Arts. 147 y 148 prevén censura ministerial "
            "por la Asamblea General y la facultad presidencial de disolver las Cámaras si "
            "la censura no alcanza 2/3. "
            "Art. 168 inc. 7 regula la Ley de Urgente Consideración (LUC): 45 días primera "
            "Cámara, 30 la segunda, 15 la primera si hay "
            "cambios y 10 Asamblea General; sin rechazo expreso, queda sancionada."
        ),
        "quien_decide": (
            "Cada legislador pide informes; las Cámaras votan llamados a sala y hacen suyos"
            " pedidos vencidos; "
            "la Asamblea General vota censuras; y el Poder Ejecutivo decide cuándo declarar"
            " una ley de urgente consideración."
        ),
        "incentivos_estructurales": [
            (
                "Como no hay sanción automática inmediata por demorar un pedido de informes, "
                "los organismos suelen priorizar urgencias políticas o responder tarde cuando "
                "el tema pierde foco."
            ),
            (
                "En Arts. 147-148 opera una disuasión mutua: la oposición evita censuras "
                "arriesgadas y el Ejecutivo evita disolver el Parlamento salvo crisis extremas."
            ),
            (
                "La LUC invierte el incentivo del tiempo: a quien impulsa la ley le basta "
                "sostener sus votos o impedir el rechazo en plazo, mientras la oposición debe "
                "coordinar rápido para revisar cientos de artículos."
            ),
        ],
        "control_y_limite_real": (
            "El control parlamentario existe formalmente, pero su eficacia depende de la "
            "aritmética de mayorías: "
            "sin mayoría en la Cámara para hacer suyo un pedido vencido o aprobar mociones "
            "de censura, "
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
            "sistema electoral",
            "doble voto simultaneo",
            "lista bloqueada",
            "lista cerrada",
            "hoja de votacion",
            "financiamiento de partidos",
            "financiamiento politico",
            "subsidio por voto",
            "corte electoral",
            "ley 18485",
            "ley 20292",
            "disciplina partidaria",
            "fracciones",
        ],
        "regla_oficial": (
            "Uruguay combina Doble Voto Simultáneo (se vota partido y fracción/lista a la "
            "vez) con hojas de votación "
            "cerradas y bloqueadas (el votante no cambia el orden de los nombres). El "
            "financiamiento combina subsidios "
            "públicos por voto válido y aportes privados sujetos a topes y rendición ante "
            "la Corte Electoral "
            "(Ley 18.485 y reforma Ley 20.292)."
        ),
        "quien_decide": (
            "Las cúpulas y líderes de sector definen el orden en cada lista; la Corte "
            "Electoral controla los padrones, "
            "las hojas de votación, el pago del subsidio por voto y la fiscalización de las"
            " rendiciones de campaña."
        ),
        "incentivos_estructurales": [
            (
                "Las listas cerradas y bloqueadas dan alto poder a quien arma el orden de la "
                "lista e incentivan disciplina interna hacia el sector."
            ),
            (
                "El Doble Voto Simultáneo permite que distintas corrientes compitan dentro de "
                "un mismo partido sumando votos para el lema, lo que favorece fracciones "
                "estables y coaliciones internas."
            ),
            (
                "El financiamiento público por voto reduce la dependencia exclusiva de grandes "
                "donantes, pero beneficia en proporción directa a los lemas y sectores que ya "
                "tienen mayor caudal electoral."
            ),
        ],
        "control_y_limite_real": (
            "La Ley 20.292 reforzó la publicidad y controles sobre aportes, pauta y "
            "rendiciones de campaña. "
            "El límite práctico suele estar en la fiscalización en tiempo real de gastos "
            "indirectos o aportes no monetarios "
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
            "informacion reservada",
            "reserva 15 anos",
            "ley 18381",
            "uaip",
            "jutep",
            "declaracion jurada",
            "omisos",
            "sobre cerrado",
            "ley cristal",
            "ley 17060",
            "ley 19797",
            "retencion sueldo omisos",
            "opacidad",
        ],
        "regla_oficial": (
            "La Ley 18.381 (Arts. 9 a 11) permite clasificar información como 'reservada' "
            "hasta por 15 años (seguridad, "
            "negociaciones, procesos deliberativos, entre otros) mediante resolución "
            "fundada; vencidos los 20 días hábiles "
            "de un pedido sin respuesta rige silencio positivo (Art. 18). En ética pública "
            "(Leyes 17.060 y 19.797), "
            "la JUTEP publica abiertas las declaraciones de máximas autoridades y mantiene "
            "en sobre cerrado las del resto "
            "de los obligados; para omisos se prevé retención de hasta 50% del sueldo."
        ),
        "quien_decide": (
            "Cada organismo clasifica sus reservas (bajo supervisión y criterios de la "
            "UAIP); la JUTEP recibe, custodia, "
            "verifica y publica el registro de omisos e incumplimientos de candidatos."
        ),
        "incentivos_estructurales": [
            (
                "Clasificar un documento como reservado ofrece al organismo un margen amplio de"
                " protección frente al escrutinio inmediato, porque impugnarlo requiere tiempo "
                "y trámite adicional."
            ),
            (
                "Aunque la Ley 18.381 prevé silencio positivo, en la práctica el ciudadano casi"
                " siempre debe acudir a la UAIP o a la Justicia si el organismo no entrega los "
                "datos."
            ),
            (
                "En JUTEP, el carácter reservado (sobre cerrado) para cargos intermedios reduce"
                " la exposición pública de posibles conflictos de interés salvo apertura "
                "judicial o administrativa."
            ),
        ],
        "control_y_limite_real": (
            "La UAIP y la JUTEP cumplen un rol clave de estándar y registro público, pero "
            "sus capacidades sancionatorias y "
            "recursos de fiscalización directa tienen límites: miles de omisos históricos "
            "siguen listados y las reservas "
            "suelen revisarse principalmente cuando un ciudadano reclama o cuando hay "
            "controversia pública."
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
            "empresas publicas",
            "entes autonomos",
            "ute",
            "ancap",
            "ose",
            "antel",
            "tarifas publicas",
            "rentas generales",
            "versiones a rentas generales",
            "monopolio legal",
            "referendum",
            "plebiscito",
            "veto presidencial",
            "democracia directa",
            "ursea",
            "ursec",
        ],
        "regla_oficial": (
            "Las empresas públicas (UTE, ANCAP, OSE, Antel) operan sectores estratégicos o "
            "monopolios legales, fijando tarifas "
            "con aprobación del Poder Ejecutivo y con reguladores técnicos (URSEA, URSEC). "
            "Parte de sus excedentes se vierte "
            "a Rentas Generales. En el plano político, el veto presidencial solo se levanta"
            " con 3/5 de presentes en la Asamblea "
            "General (Const. Art. 138), y la ciudadanía dispone de referéndum derogatorio "
            "(25% del padrón) y plebiscito "
            "constitucional (10% del padrón)."
        ),
        "quien_decide": (
            "El Poder Ejecutivo aprueba tarifas y transferencias fiscales junto con los "
            "directorios de los entes; "
            "el Parlamento y los reguladores fiscalizan; y la ciudadanía puede activar "
            "frenos directos mediante firmas y urnas."
        ),
        "incentivos_estructurales": [
            (
                "Las tarifas públicas funcionan a la vez como precio de un servicio y como "
                "variable fiscal: ajustar por encima o por debajo de costos impacta "
                "directamente en el déficit y en la inflación antes de elecciones."
            ),
            (
                "Al contar con monopolios legales o posición dominante, las empresas públicas "
                "no enfrentan la misma presión competitiva por costos que un mercado abierto, "
                "por lo que dependen del diseño regulatorio y el control político."
            ),
            (
                "El veto (3/5 para levantarlo) y los mecanismos de referéndum/plebiscito "
                "incentivan al gobierno a negociar cambios amplios antes de aprobar leyes "
                "polarizantes."
            ),
        ],
        "control_y_limite_real": (
            "Los reguladores (URSEA y URSEC) emiten informes técnicos (por ejemplo paridad "
            "de importación en combustibles), "
            "pero la decisión final tarifaria sigue en manos políticas del Poder Ejecutivo."
            " Por su parte, los referéndums y "
            "plebiscitos requieren una movilización masiva de firmas y recursos, por lo que"
            " operan solo en reformas de alto impacto."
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
