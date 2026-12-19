"""Deterministic official citizen filing / claim drafter for Uruguay Claro.

Generates ready-to-copy, plain-language-grounded Spanish drafts citing exact
Uruguayan legislation, live computed business-day deadlines, and optional
labor liquidation figures via calculos_uy.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

_UY_TZ = timezone(timedelta(hours=-3))

_MESES_ES = [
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
]

_REGULADORES = {
    "energia_agua": {
        "nombre": "URSEA — Unidad Reguladora de Servicios de Energía y Agua",
        "canal": "Trámite en línea en gub.uy/ursea o reclamo previo ante UTE / OSE / ANCAP.",
        "leyes": ["Ley 17.598 (Competencias de URSEA)", "Ley 17.250 (Relaciones de Consumo)"],
    },
    "telecomunicaciones": {
        "nombre": "URSEC — Unidad Reguladora de Servicios de Comunicaciones",
        "canal": "Trámite en línea en gub.uy/ursec (luego de haber reclamado ante el operador y guardado el número de gestión).",
        "leyes": ["Ley 17.296 (Creación de URSEC)", "Ley 19.889 (Portabilidad numérica)", "Ley 17.250 (Relaciones de Consumo)"],
    },
    "salud": {
        "nombre": "Ministerio de Salud Pública (MSP) — Atención al Usuario",
        "canal": "Portal gub.uy/msp o reclamo previo ante la Dirección Técnica de la mutualista / ASSE.",
        "leyes": ["Ley 18.211 (Sistema Nacional Integrado de Salud)", "Ley 18.335 (Derechos y Obligaciones de Pacientes)"],
    },
    "bancos_financiero": {
        "nombre": "Banco Central del Uruguay (BCU) — Superintendencia de Servicios Financieros / Usuario Financiero",
        "canal": "Formulario oficial en bcu.gub.uy (requiere reclamo previo por escrito ante el banco o entidad financiera).",
        "leyes": ["Ley 16.696 (Carta Orgánica BCU)", "Ley 18.507 (Defensa del Usuario Financiero)", "Ley 17.250 (Relaciones de Consumo)"],
    },
}


def _fmt_uyu(val: float) -> str:
    return f"$U {val:,.0f}".replace(",", ".")


def _today_uy_text() -> tuple[str, str]:
    d = datetime.now(_UY_TZ).date()
    return d.isoformat(), f"{d.day} de {_MESES_ES[d.month]} de {d.year}"


def redactar_escrito_oficial(
    tipo: str,
    organismo_o_empresa: str = "",
    asunto: str = "",
    hechos: str = "",
    solicitud: str = "",
    nombre_solicitante: str = "",
    departamento: str = "Montevideo",
    sector: str = "",
    sueldo_nominal_uyu: float | None = None,
    anios_antiguedad: float | None = None,
    meses_semestre: int = 6,
) -> dict[str, Any]:
    """Generate a ready-to-copy official citizen draft grounded in Uruguayan law."""
    t = (tipo or "").strip().lower()
    valid = (
        "acceso_informacion",
        "defensa_consumidor",
        "reclamo_laboral",
        "peticion_administrativa",
        "reclamo_regulador",
    )
    if t not in valid:
        return {"error": f"Tipo de escrito no reconocido: '{tipo}'. Opciones válidas: {', '.join(valid)}."}

    import calculos_uy  # lazy import

    iso_hoy, fecha_txt = _today_uy_text()
    depto = (departamento or "Montevideo").strip() or "Montevideo"
    nombre = (nombre_solicitante or "").strip()
    destino_raw = (organismo_o_empresa or "").strip()
    asunto_clean = (asunto or "").strip()
    hechos_clean = (hechos or "").strip()
    sol_clean = (solicitud or "").strip()

    campos_faltantes: list[str] = []
    if not nombre:
        nombre = "[NOMBRE COMPLETO]"
        campos_faltantes.append("Nombre completo")
    campos_faltantes.extend(["Cédula de identidad", "Domicilio / correo electrónico / teléfono de contacto"])

    if not destino_raw:
        campos_faltantes.insert(0, "Organismo o empresa destinataria")

    plazos: dict[str, Any] = {}
    marco_legal: list[str] = []
    pasos: list[str] = []
    canal = ""
    titulo = ""
    organismo_destino = destino_raw or "[ORGANISMO O EMPRESA]"
    texto = ""

    if t == "acceso_informacion":
        p20 = calculos_uy.calc_plazo_habil(iso_hoy, dias_habiles=20, tipo_plazo="administrativo")
        p40 = calculos_uy.calc_plazo_habil(iso_hoy, dias_habiles=40, tipo_plazo="administrativo")
        plazos = {
            "plazo_base_habiles": 20,
            "vencimiento_base": p20.get("fecha_vencimiento"),
            "vencimiento_base_texto": p20.get("fecha_vencimiento_texto"),
            "plazo_prorroga_habiles": 40,
            "vencimiento_prorroga": p40.get("fecha_vencimiento"),
            "vencimiento_prorroga_texto": p40.get("fecha_vencimiento_texto"),
        }
        titulo = "Pedido de Acceso a la Información Pública (Ley 18.381)"
        organismo_destino = destino_raw or "[ORGANISMO PÚBLICO DESTINATARIO]"
        marco_legal = [
            "Ley 18.381 (Derecho de Acceso a la Información Pública, Arts. 13 a 18)",
            "Decreto 232/010 (Reglamentación)",
        ]
        canal = "Mesa de entrada del organismo, correo institucional de transparencia o trámite en línea en gub.uy."
        detalle_pedido = sol_clean or hechos_clean or asunto_clean or "[DESCRIBIR CON PRECISIÓN LA INFORMACIÓN O DOCUMENTOS SOLICITADOS]"
        texto = f"""{depto}, {fecha_txt}

Sr./Sra. Jerarca / Responsable de Acceso a la Información Pública
{organismo_destino}
Presente.

Referencia: Solicitud de Acceso a la Información Pública (Ley N° 18.381)
{f'Asunto: {asunto_clean}' if asunto_clean else 'Asunto: Solicitud de información pública'}

De mi mayor consideración:

Quien suscribe, {nombre}, titular de la cédula de identidad N° [CÉDULA DE IDENTIDAD], con domicilio constituido a estos efectos en [DOMICILIO], correo electrónico [CORREO ELECTRÓNICO] y teléfono [TELÉFONO], comparece al amparo de lo dispuesto por la Ley N° 18.381 de Derecho de Acceso a la Información Pública y su Decreto reglamentario N° 232/010, a fin de solicitar el acceso a la siguiente información pública:

{detalle_pedido}

{f'Contexto adicional: {hechos_clean}' if (hechos_clean and sol_clean) else ''}
Solicito que la respuesta y la documentación correspondiente sean remitidas preferentemente en formato digital al correo electrónico indicado ([CORREO ELECTRÓNICO]).

Se deja constancia de que, conforme al artículo 15 de la Ley N° 18.381, el plazo legal para responder es de 20 días hábiles contados a partir de la presentación (vencimiento estimado si se presenta hoy: {p20.get('fecha_vencimiento_texto')}), prorrogable por única vez y de forma fundada por otros 20 días hábiles (hasta {p40.get('fecha_vencimiento_texto')}). Asimismo, vencido dicho plazo sin respuesta expresa, opera lo dispuesto en el artículo 18 de la misma ley (silencio positivo), habilitando además la vía correspondiente ante la Unidad de Acceso a la Información Pública (UAIP).

Sin otro particular, saluda atentamente,

{nombre}
C.I.: [CÉDULA DE IDENTIDAD]
Firma: ______________________________"""
        pasos = [
            "Completá los datos entre corchetes (cédula, correo y teléfono) y revisá que el pedido sea claro y específico.",
            "Presentalo por correo oficial, mesa de entrada o trámite en línea en gub.uy y guardá el número de expediente o acuse de recibo.",
            f"Controlá el vencimiento de 20 días hábiles (si lo presentás hoy, vence el {p20.get('fecha_vencimiento_texto')}).",
            "Si no responden o niegan la información sin fundamento legal, podés presentar denuncia ante la UAIP.",
        ]

    elif t == "defensa_consumidor":
        titulo = "Reclamo por Relaciones de Consumo (Ley 17.250)"
        organismo_destino = destino_raw or "[EMPRESA / PROVEEDOR]"
        marco_legal = [
            "Ley 17.250 (Defensa del Consumidor / Relaciones de Consumo)",
            "Decreto 244/000 (Reglamentación)",
        ]
        canal = "Primero ante la empresa (guardando constancia); si no hay solución, Área de Defensa del Consumidor del MEF (gub.uy o 0800 7005)."
        texto = f"""{depto}, {fecha_txt}

A la Empresa / Atención al Cliente: {organismo_destino}
Con copia eventual a: Área de Defensa del Consumidor (MEF)

Referencia: Reclamo formal al amparo de la Ley N° 17.250
Asunto: {asunto_clean or '[MOTIVO DEL RECLAMO: EJ. INCUMPLIMIENTO DE GARANTÍA / COBRO INDEBIDO]'}

De mi mayor consideración:

Quien suscribe, {nombre}, cédula de identidad N° [CÉDULA DE IDENTIDAD], correo electrónico [CORREO ELECTRÓNICO], teléfono [TELÉFONO] y domicilio en [DOMICILIO], presenta reclamo formal en mi calidad de consumidor conforme a la Ley N° 17.250 de Relaciones de Consumo.

1. HECHOS
{hechos_clean or '[DESCRIBIR QUÉ SE COMPRÓ O CONTRATÓ, FECHA, MONTO, NÚMERO DE FACTURA O COMPROBANTE Y EL PROBLEMA OCURRIDO]'}

2. FUNDAMENTO
De acuerdo con la Ley N° 17.250, todo proveedor debe garantizar información clara, veraz y suficiente, así como cumplir las condiciones ofrecidas, la garantía legal o contractual y la correcta prestación del servicio.

3. SOLICITUD CONCRETA
Por lo expuesto, solicito:
{sol_clean or '[INDICAR SOLUCIÓN ESPERADA: REPARACIÓN, CAMBIO DEL PRODUCTO, DEVOLUCIÓN DEL DINERO O ANULACIÓN DEL CARGO]'}

Agradezco recibir respuesta escrita y solución en el plazo más breve posible al correo electrónico indicado. En caso de no obtener respuesta satisfactoria, me reservo el derecho de iniciar el reclamo administrativo ante el Área de Defensa del Consumidor del Ministerio de Economía y Finanzas (línea gratuita 0800 7005).

Se adjunta copia de comprobantes: [FACTURA / TICKET / CAPTURAS / NÚMEROS DE RECLAMO PREVIOS].

Sin otro particular, saluda atentamente,

{nombre}
C.I.: [CÉDULA DE IDENTIDAD]
Firma: ______________________________"""
        pasos = [
            "Adjuntá siempre factura, ticket, contrato o capturas de pantalla del problema.",
            "Enviá el reclamo por un canal que deje constancia escrita (correo, formulario web con número de trámite o carta).",
            "Si la empresa no resuelve o no responde, ingresá el caso gratis ante Defensa del Consumidor (MEF) en gub.uy o llamando al 0800 7005.",
        ]

    elif t == "reclamo_laboral":
        titulo = "Borrador de reclamo laboral y audiencia de conciliación (MTSS)"
        organismo_destino = f"MTSS — Centro de Negociación / Empleador: {destino_raw or '[RAZÓN SOCIAL DEL EMPLEADOR]'}"
        marco_legal = [
            "Ley 10.489 y Ley 10.570 (Indemnización por despido común)",
            "Ley 12.590 (Licencia anual)",
            "Ley 12.840 (Aguinaldo)",
            "Ley 16.101 (Salario vacacional)",
            "Ley 18.572 (Proceso laboral y conciliación administrativa previa)",
        ]
        canal = "Solicitud de audiencia de conciliación previa ante el MTSS (en Montevideo o en la oficina departamental más cercana)."
        liq_bloque = ""
        if sueldo_nominal_uyu and anios_antiguedad is not None:
            liq = calculos_uy.calc_liquidacion_laboral(
                sueldo_nominal_uyu=float(sueldo_nominal_uyu),
                anios_antiguedad=float(anios_antiguedad),
                meses_semestre=int(meses_semestre or 6),
            )
            liq_bloque = (
                "\nEstimación orientativa de rubros (calculada sobre sueldo nominal de "
                f"{_fmt_uyu(float(sueldo_nominal_uyu))} y {anios_antiguedad:g} años de antigüedad):\n"
                f"- Aguinaldo proporcional del semestre ({meses_semestre} meses): {_fmt_uyu(float(liq.get('aguinaldo_semestre') or 0))}\n"
                f"- Licencia anual estimada: {liq.get('dias_licencia_anual')} días\n"
                f"- Salario vacacional estimado: {_fmt_uyu(float(liq.get('salario_vacacional') or 0))}\n"
                f"- Despido común base ({liq.get('ipd_mensualidades')} mensualidades): {_fmt_uyu(float(liq.get('ipd_base') or 0))}\n"
                f"- Total despido con incidencias aprox.: {_fmt_uyu(float(liq.get('ipd_con_incidencias_aprox') or 0))}\n"
                "(Cifras meramente orientativas; los montos definitivos dependen de recibos, horas extras, partidas variables y fechas exactas.)\n"
            )
        texto = f"""{depto}, {fecha_txt}

Ministerio de Trabajo y Seguridad Social (MTSS)
División Consultas y Audiencias / Conciliación Laboral
Presente.

Referencia: Solicitud de audiencia de conciliación laboral (Ley N° 18.572)
Asunto: {asunto_clean or 'Reclamo de rubros salariales y/o indemnización por despido'}
Empleador citado: {destino_raw or '[NOMBRE O RAZÓN SOCIAL DEL EMPLEADOR]'} — RUT/Domicilio: [DATOS DEL EMPLEADOR]

De mi mayor consideración:

Quien suscribe, {nombre}, cédula de identidad N° [CÉDULA DE IDENTIDAD], domicilio en [DOMICILIO], teléfono [TELÉFONO] y correo electrónico [CORREO ELECTRÓNICO], solicita se cite a audiencia de conciliación laboral previa al empleador indicado.

1. DATOS DE LA RELACIÓN LABORAL
- Fecha de ingreso: [FECHA DE INGRESO]
- Fecha de egreso (si corresponde): [FECHA DE EGRESO]
- Cargo / categoría: [CARGO O TAREA]
- Sueldo mensual nominal: {(_fmt_uyu(float(sueldo_nominal_uyu)) if sueldo_nominal_uyu else '[SUELDO NOMINAL EN $U]')}

2. HECHOS Y RUBROS RECLAMADOS
{hechos_clean or '[DESCRIBIR LA SITUACIÓN LABORAL: DESPIDO, ADEUDO DE SUELDO, LICENCIA, AGUINALDO, SALARIO VACACIONAL, HORAS EXTRAS, ETC.]'}
{liq_bloque}
3. PETICIÓN
{sol_clean or 'Solicito se fije fecha de audiencia de conciliación a efectos de procurar el pago de los rubros salariales y/o indemnizatorios que correspondan conforme a la normativa laboral vigente.'}

Se sugiere llevar a la audiencia: recibos de sueldo, historia laboral del BPS, constancias de horarios y comunicaciones con el empleador.

Sin otro particular, saluda atentamente,

{nombre}
C.I.: [CÉDULA DE IDENTIDAD]
Firma: ______________________________"""
        pasos = [
            "Pedí hora o presentate en el MTSS con tu cédula, recibos de sueldo y tu historia laboral de BPS.",
            "Recordá que para iniciar un juicio laboral en Uruguay la audiencia previa en el MTSS es obligatoria (Ley 18.572).",
            "Consultá asesoramiento gratuito en Consultorio Jurídico (UdelaR), defensoría laboral o sindicato antes de firmar un acuerdo definitivo.",
        ]

    elif t == "peticion_administrativa":
        p150 = calculos_uy.calc_plazo_habil(iso_hoy, dias_habiles=105, tipo_plazo="administrativo")
        titulo = "Petición administrativa (Constitución Art. 318)"
        organismo_destino = destino_raw or "[ORGANISMO PÚBLICO]"
        marco_legal = [
            "Constitución de la República, Art. 318 (Derecho de petición)",
            "Decreto 500/991 (Procedimiento administrativo)",
        ]
        canal = "Mesa de entrada del organismo público o expediente electrónico (con constancia de fecha y número de trámite)."
        texto = f"""{depto}, {fecha_txt}

Sr./Sra. Jerarca / Autoridad Competente
{organismo_destino}
Presente.

Referencia: Petición administrativa (Art. 318 de la Constitución)
Asunto: {asunto_clean or '[OBJETO DE LA PETICIÓN]'}

De mi mayor consideración:

Quien suscribe, {nombre}, titular de la cédula de identidad N° [CÉDULA DE IDENTIDAD], con domicilio constituido en [DOMICILIO], correo electrónico [CORREO ELECTRÓNICO] y teléfono [TELÉFONO], comparece en ejercicio del derecho de petición consagrado en el artículo 318 de la Constitución de la República y al amparo del Decreto 500/991, exponiendo y solicitando lo siguiente:

1. HECHOS
{hechos_clean or '[EXPONER DE MANERA CLARA Y CRONOLÓGICA LOS HECHOS Y ANTECEDENTES]'}

2. PETICIÓN
{sol_clean or '[INDICAR CON PRECISIÓN QUÉ SE SOLICITA QUE RESUELVA O REALICE EL ORGANISMO]'}

3. DOCUMENTACIÓN ADJUNTA
[LISTAR COMPROBANTES, NOTAS PREVIAS, EXPEDIENTES O FOTOS]

Se solicita se acuse recibo formal y se notifique oportunamente la resolución que recaiga en las presentes actuaciones dentro de los plazos constitucionales y reglamentarios vigentes.

Saluda atentamente,

{nombre}
C.I.: [CÉDULA DE IDENTIDAD]
Firma: ______________________________"""
        plazos = {
            "nota_plazo": "La autoridad tiene 150 días corridos desde la petición para resolver (Art. 318 Constitución).",
            "referencia_aprox": p150.get("fecha_vencimiento_texto"),
        }
        pasos = [
            "Imprimí dos copias o presentala en mesa de entrada digital para quedarte con sello/número de expediente y fecha.",
            "El organismo tiene un plazo constitucional de 150 días corridos para responder (art. 318).",
            "Si la respuesta es negativa o vence el plazo, consultá con un abogado sobre los recursos administrativos (revocación/jerárquico).",
        ]

    else:  # reclamo_regulador
        sec_key = (sector or "energia_agua").strip().lower()
        reg = _REGULADORES.get(sec_key) or _REGULADORES["energia_agua"]
        titulo = f"Reclamo formal ante {reg['nombre'].split(' — ')[0]}"
        organismo_destino = destino_raw or reg["nombre"]
        marco_legal = list(reg["leyes"])
        canal = reg["canal"]
        texto = f"""{depto}, {fecha_txt}

{reg['nombre']}
{f'Empresa / Prestador involucrado: {destino_raw}' if destino_raw else 'Empresa / Prestador involucrado: [EMPRESA O PRESTADOR]'}

Referencia: Reclamo formal de usuario / consumidor
Asunto: {asunto_clean or '[MOTIVO DEL RECLAMO]'}
Número de reclamo previo ante el prestador: [N° DE RECLAMO PREVIO Y FECHA]

De mi mayor consideración:

Quien suscribe, {nombre}, cédula de identidad N° [CÉDULA DE IDENTIDAD], domicilio en [DOMICILIO], correo electrónico [CORREO ELECTRÓNICO] y teléfono [TELÉFONO], presenta reclamo formal respecto al servicio brindado por {destino_raw or '[EMPRESA O PRESTADOR]'}.

1. HECHOS Y ANTECEDENTES
{hechos_clean or '[DESCRIBIR QUÉ OCURRIÓ, FECHAS, FACTURAS O CORTES, Y LA RESPUESTA DEL PRESTADOR]'}

2. SOLICITUD
{sol_clean or '[INDICAR QUÉ INTERVENCIÓN O SOLUCIÓN SE SOLICITA: REVISIÓN DE FACTURA, RESTABLECIMIENTO, REINTEGRO O SANCIÓN]'}

Adjunto copias de facturas, comprobantes y constancias del reclamo previo realizado ante la empresa.

Saluda atentamente,

{nombre}
C.I.: [CÉDULA DE IDENTIDAD]
Firma: ______________________________"""
        pasos = [
            "Reclamá primero ante la empresa o prestador y guardá siempre el número de gestión o correo de respuesta.",
            canal,
            "Adjuntá factura, contrato y capturas o comprobantes que respalden el reclamo.",
        ]

    return {
        "tipo": t,
        "titulo": titulo,
        "organismo_destino": organismo_destino,
        "marco_legal": marco_legal,
        "canal_presentacion": canal,
        "fecha_emision": iso_hoy,
        "plazos": plazos,
        "campos_a_completar": campos_faltantes,
        "texto_escrito": texto.strip(),
        "siguientes_pasos": pasos,
        "aviso": "Este borrador es orientativo y no sustituye el asesoramiento jurídico profesional.",
    }
