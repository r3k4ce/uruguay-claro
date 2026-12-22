"""Deterministic official citizen filing / claim drafter for Uruguay Claro."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import cast

from uruguay_claro_backend.domain.calculos import calc_liquidacion_laboral, calc_plazo_habil

_UY_TZ = timezone(timedelta(hours=-3))

_MESES_ES = (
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

_REGULADORES: dict[str, dict[str, object]] = {
    "energia_agua": {
        "nombre": "URSEA - Unidad Reguladora de Servicios de Energía y Agua",
        "canal": "Trámite en línea en gub.uy/ursea o reclamo previo ante UTE / OSE / ANCAP.",
        "leyes": ["Ley 17.598 (Competencias de URSEA)", "Ley 17.250 (Relaciones de Consumo)"],
    },
    "telecomunicaciones": {
        "nombre": "URSEC - Unidad Reguladora de Servicios de Comunicaciones",
        "canal": (
            "Trámite en línea en gub.uy/ursec (luego de haber reclamado ante el operador "
            "y guardado el número de gestión)."
        ),
        "leyes": [
            "Ley 17.296 (Creación de URSEC)",
            "Ley 19.889 (Portabilidad numérica)",
            "Ley 17.250 (Relaciones de Consumo)",
        ],
    },
    "salud": {
        "nombre": "Ministerio de Salud Pública (MSP) - Atención al Usuario",
        "canal": (
            "Portal gub.uy/msp o reclamo previo ante la Dirección Técnica de la mutualista / ASSE."
        ),
        "leyes": [
            "Ley 18.211 (Sistema Nacional Integrado de Salud)",
            "Ley 18.335 (Derechos y Obligaciones de Pacientes)",
        ],
    },
    "bancos_financiero": {
        "nombre": (
            "Banco Central del Uruguay (BCU) - Superintendencia de Servicios Financieros / "
            "Usuario Financiero"
        ),
        "canal": (
            "Formulario oficial en bcu.gub.uy (requiere reclamo previo por escrito ante "
            "el banco o entidad financiera)."
        ),
        "leyes": [
            "Ley 16.696 (Carta Orgánica BCU)",
            "Ley 18.507 (Defensa del Usuario Financiero)",
            "Ley 17.250 (Relaciones de Consumo)",
        ],
    },
}

_VALID_TIPOS = (
    "acceso_informacion",
    "defensa_consumidor",
    "reclamo_laboral",
    "peticion_administrativa",
    "reclamo_regulador",
)


@dataclass(frozen=True)
class EscritoParams:
    """Optional parameters for ``redactar_escrito_oficial``."""

    organismo_o_empresa: str = ""
    asunto: str = ""
    hechos: str = ""
    solicitud: str = ""
    nombre_solicitante: str = ""
    departamento: str = "Montevideo"
    sector: str = ""
    sueldo_nominal_uyu: float | None = None
    anios_antiguedad: float | None = None
    meses_semestre: int = 6


@dataclass(frozen=True)
class _Ctx:
    iso_hoy: str
    fecha_txt: str
    depto: str
    nombre: str
    destino_raw: str
    asunto: str
    hechos: str
    solicitud: str
    sector: str
    sueldo_nominal_uyu: float | None
    anios_antiguedad: float | None
    meses_semestre: int


@dataclass(frozen=True)
class _DraftBody:
    titulo: str
    organismo_destino: str
    marco_legal: list[str]
    canal: str
    plazos: dict[str, object]
    texto: str
    pasos: list[str]


def _fmt_uyu(val: float) -> str:
    return f"$U {val:,.0f}".replace(",", ".")


def _today_uy_text() -> tuple[str, str]:
    d = datetime.now(_UY_TZ).date()
    return d.isoformat(), f"{d.day} de {_MESES_ES[d.month]} de {d.year}"


def _build_acceso_informacion(ctx: _Ctx) -> _DraftBody:
    p20 = calc_plazo_habil(ctx.iso_hoy, dias_habiles=20, tipo_plazo="administrativo")
    p40 = calc_plazo_habil(ctx.iso_hoy, dias_habiles=40, tipo_plazo="administrativo")
    org = ctx.destino_raw or "[ORGANISMO PÚBLICO DESTINATARIO]"
    detalle = (
        ctx.solicitud
        or ctx.hechos
        or ctx.asunto
        or "[DESCRIBIR CON PRECISIÓN LA INFORMACIÓN O DOCUMENTOS SOLICITADOS]"
    )
    asunto_line = (
        f"Asunto: {ctx.asunto}" if ctx.asunto else "Asunto: Solicitud de información pública"
    )
    extra = f"Contexto adicional: {ctx.hechos}\n" if (ctx.hechos and ctx.solicitud) else ""
    texto = (
        f"{ctx.depto}, {ctx.fecha_txt}\n\n"
        "Sr./Sra. Jerarca / Responsable de Acceso a la Información Pública\n"
        f"{org}\nPresente.\n\n"
        "Referencia: Solicitud de Acceso a la Información Pública (Ley N° 18.381)\n"
        f"{asunto_line}\n\nDe mi mayor consideración:\n\n"
        f"Quien suscribe, {ctx.nombre}, titular de la cédula de identidad N° "
        "[CÉDULA DE IDENTIDAD], con domicilio constituido a estos efectos en [DOMICILIO], "
        "correo electrónico [CORREO ELECTRÓNICO] y teléfono [TELÉFONO], comparece al amparo "
        "de lo dispuesto por la Ley N° 18.381 de Derecho de Acceso a la Información Pública "
        "y su Decreto reglamentario N° 232/010, a fin de solicitar el acceso a la siguiente "
        f"información pública:\n\n{detalle}\n\n{extra}"
        "Solicito que la respuesta y la documentación correspondiente sean remitidas "
        "preferentemente en formato digital al correo electrónico indicado "
        "([CORREO ELECTRÓNICO]).\n\n"
        "Se deja constancia de que, conforme al artículo 15 de la Ley N° 18.381, el plazo "
        "legal para responder es de 20 días hábiles contados a partir de la presentación "
        f"(vencimiento estimado si se presenta hoy: {p20.get('fecha_vencimiento_texto')}), "
        "prorrogable por única vez y de forma fundada por otros 20 días hábiles "
        f"(hasta {p40.get('fecha_vencimiento_texto')}). Asimismo, vencido dicho plazo sin "
        "respuesta expresa, opera lo dispuesto en el artículo 18 de la misma ley (silencio "
        "positivo), habilitando además la vía correspondiente ante la Unidad de Acceso a la "
        "Información Pública (UAIP).\n\n"
        f"Sin otro particular, saluda atentamente,\n\n{ctx.nombre}\n"
        "C.I.: [CÉDULA DE IDENTIDAD]\nFirma: ______________________________"
    )
    return _DraftBody(
        titulo="Pedido de Acceso a la Información Pública (Ley 18.381)",
        organismo_destino=org,
        marco_legal=[
            "Ley 18.381 (Derecho de Acceso a la Información Pública, Arts. 13 a 18)",
            "Decreto 232/010 (Reglamentación)",
        ],
        canal=(
            "Mesa de entrada del organismo, correo institucional de transparencia "
            "o trámite en línea en gub.uy."
        ),
        plazos={
            "plazo_base_habiles": 20,
            "vencimiento_base": p20.get("fecha_vencimiento"),
            "vencimiento_base_texto": p20.get("fecha_vencimiento_texto"),
            "plazo_prorroga_habiles": 40,
            "vencimiento_prorroga": p40.get("fecha_vencimiento"),
            "vencimiento_prorroga_texto": p40.get("fecha_vencimiento_texto"),
        },
        texto=texto,
        pasos=[
            (
                "Completá los datos entre corchetes (cédula, correo y teléfono) y revisá "
                "que el pedido sea claro y específico."
            ),
            (
                "Presentalo por correo oficial, mesa de entrada o trámite en línea en gub.uy "
                "y guardá el número de expediente o acuse de recibo."
            ),
            (
                "Controlá el vencimiento de 20 días hábiles "
                f"(si lo presentás hoy, vence el {p20.get('fecha_vencimiento_texto')})."
            ),
            (
                "Si no responden o niegan la información sin fundamento legal, podés presentar "
                "denuncia ante la UAIP."
            ),
        ],
    )


def _build_defensa_consumidor(ctx: _Ctx) -> _DraftBody:
    org = ctx.destino_raw or "[EMPRESA / PROVEEDOR]"
    asunto_txt = ctx.asunto or "[MOTIVO DEL RECLAMO: EJ. INCUMPLIMIENTO DE GARANTÍA]"
    hechos_txt = (
        ctx.hechos
        or "[DESCRIBIR QUÉ SE COMPRÓ O CONTRATÓ, FECHA, MONTO, FACTURA Y PROBLEMA OCURRIDO]"
    )
    sol_txt = (
        ctx.solicitud
        or "[INDICAR SOLUCIÓN ESPERADA: REPARACIÓN, CAMBIO, DEVOLUCIÓN O ANULACIÓN DEL CARGO]"
    )
    texto = (
        f"{ctx.depto}, {ctx.fecha_txt}\n\n"
        f"A la Empresa / Atención al Cliente: {org}\n"
        "Con copia eventual a: Área de Defensa del Consumidor (MEF)\n\n"
        f"Referencia: Reclamo formal al amparo de la Ley N° 17.250\nAsunto: {asunto_txt}\n\n"
        f"De mi mayor consideración:\n\nQuien suscribe, {ctx.nombre}, cédula de identidad N° "
        "[CÉDULA DE IDENTIDAD], correo electrónico [CORREO ELECTRÓNICO], teléfono [TELÉFONO] "
        "y domicilio en [DOMICILIO], presenta reclamo formal en mi calidad de consumidor "
        f"conforme a la Ley N° 17.250 de Relaciones de Consumo.\n\n1. HECHOS\n{hechos_txt}\n\n"
        "2. FUNDAMENTO\nDe acuerdo con la Ley N° 17.250, todo proveedor debe garantizar "
        "información clara, veraz y suficiente, así como cumplir las condiciones ofrecidas, "
        "la garantía legal o contractual y la correcta prestación del servicio.\n\n"
        f"3. SOLICITUD CONCRETA\nPor lo expuesto, solicito:\n{sol_txt}\n\n"
        "Agradezco recibir respuesta escrita y solución en el plazo más breve posible al "
        "correo electrónico indicado. En caso de no obtener respuesta satisfactoria, me "
        "reservo el derecho de iniciar el reclamo administrativo ante el Área de Defensa "
        "del Consumidor del Ministerio de Economía y Finanzas (línea gratuita 0800 7005).\n\n"
        "Se adjunta copia de comprobantes: [FACTURA / TICKET / CAPTURAS / RECLAMOS PREVIOS].\n\n"
        f"Sin otro particular, saluda atentamente,\n\n{ctx.nombre}\n"
        "C.I.: [CÉDULA DE IDENTIDAD]\nFirma: ______________________________"
    )
    return _DraftBody(
        titulo="Reclamo por Relaciones de Consumo (Ley 17.250)",
        organismo_destino=org,
        marco_legal=[
            "Ley 17.250 (Defensa del Consumidor / Relaciones de Consumo)",
            "Decreto 244/000 (Reglamentación)",
        ],
        canal=(
            "Primero ante la empresa (guardando constancia); si no hay solución, Área de "
            "Defensa del Consumidor del MEF (gub.uy o 0800 7005)."
        ),
        plazos={},
        texto=texto,
        pasos=[
            "Adjuntá siempre factura, ticket, contrato o capturas de pantalla del problema.",
            (
                "Enviá el reclamo por un canal que deje constancia escrita "
                "(correo, formulario web con número de trámite o carta)."
            ),
            (
                "Si la empresa no resuelve o no responde, ingresá el caso gratis ante Defensa "
                "del Consumidor (MEF) en gub.uy o llamando al 0800 7005."
            ),
        ],
    )


def _build_reclamo_laboral(ctx: _Ctx) -> _DraftBody:
    org = f"MTSS - Centro de Negociación / Empleador: {ctx.destino_raw or '[RAZÓN SOCIAL]'}"
    liq_bloque = ""
    if ctx.sueldo_nominal_uyu and ctx.anios_antiguedad is not None:
        liq = calc_liquidacion_laboral(
            sueldo_nominal_uyu=float(ctx.sueldo_nominal_uyu),
            anios_antiguedad=float(ctx.anios_antiguedad),
            meses_semestre=int(ctx.meses_semestre or 6),
        )
        agui = float(cast("float", liq.get("aguinaldo_nominal") or 0.0))
        sal_vac = float(cast("float", liq.get("salario_vacacional") or 0.0))
        ipd_base = float(cast("float", liq.get("ipd_base") or 0.0))
        ipd_inc = float(cast("float", liq.get("ipd_con_incidencias_est") or 0.0))
        liq_bloque = (
            "\nEstimación orientativa de rubros (calculada sobre sueldo nominal de "
            f"{_fmt_uyu(float(ctx.sueldo_nominal_uyu))} y {ctx.anios_antiguedad:g} años de "
            "antigüedad):\n"
            f"- Aguinaldo proporcional del semestre ({ctx.meses_semestre} meses): "
            f"{_fmt_uyu(agui)}\n"
            f"- Licencia anual estimada: {liq.get('dias_licencia')} días\n"
            f"- Salario vacacional estimado: {_fmt_uyu(sal_vac)}\n"
            f"- Despido común base ({liq.get('mensualidades_ipd')} mensualidades): "
            f"{_fmt_uyu(ipd_base)}\n"
            f"- Total despido con incidencias aprox.: {_fmt_uyu(ipd_inc)}\n"
            "(Cifras meramente orientativas; los montos definitivos dependen de recibos, "
            "horas extras, partidas variables y fechas exactas.)\n"
        )
    sueldo_str = (
        _fmt_uyu(float(ctx.sueldo_nominal_uyu))
        if ctx.sueldo_nominal_uyu
        else "[SUELDO NOMINAL EN $U]"
    )
    asunto_txt = ctx.asunto or "Reclamo de rubros salariales y/o indemnización por despido"
    hechos_txt = (
        ctx.hechos or "[DESCRIBIR LA SITUACIÓN LABORAL: DESPIDO, ADEUDO, LICENCIA, AGUINALDO, ETC.]"
    )
    sol_txt = (
        ctx.solicitud
        or "Solicito se fije fecha de audiencia de conciliación a efectos de procurar el pago "
        "de los rubros salariales y/o indemnizatorios que correspondan."
    )
    texto = (
        f"{ctx.depto}, {ctx.fecha_txt}\n\n"
        "Ministerio de Trabajo y Seguridad Social (MTSS)\n"
        "División Consultas y Audiencias / Conciliación Laboral\nPresente.\n\n"
        "Referencia: Solicitud de audiencia de conciliación laboral (Ley N° 18.572)\n"
        f"Asunto: {asunto_txt}\n"
        f"Empleador citado: {ctx.destino_raw or '[RAZÓN SOCIAL]'} - RUT/Domicilio: [DATOS]\n\n"
        f"De mi mayor consideración:\n\nQuien suscribe, {ctx.nombre}, cédula de identidad N° "
        "[CÉDULA DE IDENTIDAD], domicilio en [DOMICILIO], teléfono [TELÉFONO] y correo "
        "electrónico [CORREO ELECTRÓNICO], solicita se cite a audiencia de conciliación "
        "laboral previa al empleador indicado.\n\n"
        "1. DATOS DE LA RELACIÓN LABORAL\n"
        "- Fecha de ingreso: [FECHA DE INGRESO]\n"
        "- Fecha de egreso (si corresponde): [FECHA DE EGRESO]\n"
        f"- Cargo / categoría: [CARGO O TAREA]\n- Sueldo mensual nominal: {sueldo_str}\n\n"
        f"2. HECHOS Y RUBROS RECLAMADOS\n{hechos_txt}\n{liq_bloque}\n"
        f"3. PETICIÓN\n{sol_txt}\n\n"
        "Se sugiere llevar a la audiencia: recibos de sueldo, historia laboral del BPS, "
        "constancias de horarios y comunicaciones con el empleador.\n\n"
        f"Sin otro particular, saluda atentamente,\n\n{ctx.nombre}\n"
        "C.I.: [CÉDULA DE IDENTIDAD]\nFirma: ______________________________"
    )
    return _DraftBody(
        titulo="Borrador de reclamo laboral y audiencia de conciliación (MTSS)",
        organismo_destino=org,
        marco_legal=[
            "Ley 10.489 y Ley 10.570 (Indemnización por despido común)",
            "Ley 12.590 (Licencia anual)",
            "Ley 12.840 (Aguinaldo)",
            "Ley 16.101 (Salario vacacional)",
            "Ley 18.572 (Proceso laboral y conciliación administrativa previa)",
        ],
        canal=(
            "Solicitud de audiencia de conciliación previa ante el MTSS "
            "(en Montevideo o en la oficina departamental más cercana)."
        ),
        plazos={},
        texto=texto,
        pasos=[
            (
                "Pedí hora o presentate en el MTSS con tu cédula, recibos de sueldo y "
                "tu historia laboral de BPS."
            ),
            (
                "Recordá que para iniciar un juicio laboral en Uruguay la audiencia previa "
                "en el MTSS es obligatoria (Ley 18.572)."
            ),
            (
                "Consultá asesoramiento gratuito en Consultorio Jurídico (UdelaR), defensoría "
                "laboral o sindicato antes de firmar un acuerdo definitivo."
            ),
        ],
    )


def _build_peticion_administrativa(ctx: _Ctx) -> _DraftBody:
    p150 = calc_plazo_habil(ctx.iso_hoy, dias_habiles=105, tipo_plazo="administrativo")
    org = ctx.destino_raw or "[ORGANISMO PÚBLICO]"
    asunto_txt = ctx.asunto or "[OBJETO DE LA PETICIÓN]"
    hechos_txt = ctx.hechos or "[EXPONER DE MANERA CLARA Y CRONOLÓGICA LOS HECHOS Y ANTECEDENTES]"
    sol_txt = (
        ctx.solicitud
        or "[INDICAR CON PRECISIÓN QUÉ SE SOLICITA QUE RESUELVA O REALICE EL ORGANISMO]"
    )
    texto = (
        f"{ctx.depto}, {ctx.fecha_txt}\n\n"
        f"Sr./Sra. Jerarca / Autoridad Competente\n{org}\nPresente.\n\n"
        "Referencia: Petición administrativa (Art. 318 de la Constitución)\n"
        f"Asunto: {asunto_txt}\n\nDe mi mayor consideración:\n\n"
        f"Quien suscribe, {ctx.nombre}, titular de la cédula de identidad N° "
        "[CÉDULA DE IDENTIDAD], con domicilio constituido en [DOMICILIO], correo electrónico "
        "[CORREO ELECTRÓNICO] y teléfono [TELÉFONO], comparece en ejercicio del derecho de "
        "petición consagrado en el artículo 318 de la Constitución de la República y al "
        "amparo del Decreto 500/991, exponiendo y solicitando lo siguiente:\n\n"
        f"1. HECHOS\n{hechos_txt}\n\n2. PETICIÓN\n{sol_txt}\n\n"
        "3. DOCUMENTACIÓN ADJUNTA\n[LISTAR COMPROBANTES, NOTAS PREVIAS, EXPEDIENTES O FOTOS]\n\n"
        "Se solicita se acuse recibo formal y se notifique oportunamente la resolución que "
        "recaiga en las presentes actuaciones dentro de los plazos constitucionales y "
        f"reglamentarios vigentes.\n\nSaluda atentamente,\n\n{ctx.nombre}\n"
        "C.I.: [CÉDULA DE IDENTIDAD]\nFirma: ______________________________"
    )
    return _DraftBody(
        titulo="Petición administrativa (Constitución Art. 318)",
        organismo_destino=org,
        marco_legal=[
            "Constitución de la República, Art. 318 (Derecho de petición)",
            "Decreto 500/991 (Procedimiento administrativo)",
        ],
        canal=(
            "Mesa de entrada del organismo público o expediente electrónico "
            "(con constancia de fecha y número de trámite)."
        ),
        plazos={
            "nota_plazo": (
                "La autoridad tiene 150 días corridos desde la petición para resolver "
                "(Art. 318 Constitución)."
            ),
            "referencia_aprox": p150.get("fecha_vencimiento_texto"),
        },
        texto=texto,
        pasos=[
            (
                "Imprimí dos copias o presentala en mesa de entrada digital para quedarte "
                "con sello/número de expediente y fecha."
            ),
            "El organismo tiene un plazo constitucional de 150 días corridos para responder.",
            (
                "Si la respuesta es negativa o vence el plazo, consultá con un abogado sobre "
                "los recursos administrativos (revocación/jerárquico)."
            ),
        ],
    )


def _build_reclamo_regulador(ctx: _Ctx) -> _DraftBody:
    sec_key = (ctx.sector or "energia_agua").strip().lower()
    reg = _REGULADORES.get(sec_key) or _REGULADORES["energia_agua"]
    reg_nombre = str(reg["nombre"])
    reg_canal = str(reg["canal"])
    reg_leyes = list(cast("list[str]", reg["leyes"]))
    prestador_line = (
        f"Empresa / Prestador involucrado: {ctx.destino_raw}"
        if ctx.destino_raw
        else "Empresa / Prestador involucrado: [EMPRESA O PRESTADOR]"
    )
    hechos_txt = ctx.hechos or "[DESCRIBIR QUÉ OCURRIÓ, FECHAS, FACTURAS Y RESPUESTA DEL PRESTADOR]"
    sol_txt = (
        ctx.solicitud
        or "[INDICAR INTERVENCIÓN O SOLUCIÓN SOLICITADA: REVISIÓN, REINTEGRO O SANCIÓN]"
    )
    texto = (
        f"{ctx.depto}, {ctx.fecha_txt}\n\n{reg_nombre}\n{prestador_line}\n\n"
        "Referencia: Reclamo formal de usuario / consumidor\n"
        f"Asunto: {ctx.asunto or '[MOTIVO DEL RECLAMO]'}\n"
        "Número de reclamo previo ante el prestador: [N° DE RECLAMO PREVIO Y FECHA]\n\n"
        f"De mi mayor consideración:\n\nQuien suscribe, {ctx.nombre}, cédula de identidad N° "
        "[CÉDULA DE IDENTIDAD], domicilio en [DOMICILIO], correo electrónico "
        "[CORREO ELECTRÓNICO] y teléfono [TELÉFONO], presenta reclamo formal respecto al "
        f"servicio brindado por {ctx.destino_raw or '[EMPRESA O PRESTADOR]'}.\n\n"
        f"1. HECHOS Y ANTECEDENTES\n{hechos_txt}\n\n2. SOLICITUD\n{sol_txt}\n\n"
        "Adjunto copias de facturas, comprobantes y constancias del reclamo previo realizado "
        f"ante la empresa.\n\nSaluda atentamente,\n\n{ctx.nombre}\n"
        "C.I.: [CÉDULA DE IDENTIDAD]\nFirma: ______________________________"
    )
    return _DraftBody(
        titulo=f"Reclamo formal ante {reg_nombre.split(' - ')[0]}",
        organismo_destino=ctx.destino_raw or reg_nombre,
        marco_legal=reg_leyes,
        canal=reg_canal,
        plazos={},
        texto=texto,
        pasos=[
            (
                "Reclamá primero ante la empresa o prestador y guardá siempre el número "
                "de gestión o correo de respuesta."
            ),
            reg_canal,
            "Adjuntá factura, contrato y capturas o comprobantes que respalden el reclamo.",
        ],
    )


_BUILDERS = {
    "acceso_informacion": _build_acceso_informacion,
    "defensa_consumidor": _build_defensa_consumidor,
    "reclamo_laboral": _build_reclamo_laboral,
    "peticion_administrativa": _build_peticion_administrativa,
    "reclamo_regulador": _build_reclamo_regulador,
}


def redactar_escrito_oficial(
    tipo: str,
    params: EscritoParams | None = None,
) -> dict[str, object]:
    """Generate a ready-to-copy official citizen draft grounded in Uruguayan law."""
    t = (tipo or "").strip().lower()
    if t not in _VALID_TIPOS:
        return {
            "error": (
                f"Tipo de escrito no reconocido: '{tipo}'. "
                f"Opciones válidas: {', '.join(_VALID_TIPOS)}."
            )
        }

    cfg = params or EscritoParams()
    iso_hoy, fecha_txt = _today_uy_text()
    nombre_raw = cfg.nombre_solicitante.strip()
    destino_raw = cfg.organismo_o_empresa.strip()

    campos_faltantes: list[str] = []
    if not destino_raw:
        campos_faltantes.append("Organismo o empresa destinataria")
    if not nombre_raw:
        campos_faltantes.append("Nombre completo")
    campos_faltantes.extend(
        ["Cédula de identidad", "Domicilio / correo electrónico / teléfono de contacto"]
    )

    ctx = _Ctx(
        iso_hoy=iso_hoy,
        fecha_txt=fecha_txt,
        depto=cfg.departamento.strip() or "Montevideo",
        nombre=nombre_raw or "[NOMBRE COMPLETO]",
        destino_raw=destino_raw,
        asunto=cfg.asunto.strip(),
        hechos=cfg.hechos.strip(),
        solicitud=cfg.solicitud.strip(),
        sector=cfg.sector,
        sueldo_nominal_uyu=cfg.sueldo_nominal_uyu,
        anios_antiguedad=cfg.anios_antiguedad,
        meses_semestre=cfg.meses_semestre,
    )
    body = _BUILDERS[t](ctx)
    return {
        "tipo": t,
        "titulo": body.titulo,
        "organismo_destino": body.organismo_destino,
        "marco_legal": body.marco_legal,
        "canal_presentacion": body.canal,
        "fecha_emision": iso_hoy,
        "plazos": body.plazos,
        "campos_a_completar": campos_faltantes,
        "texto_escrito": body.texto.strip(),
        "siguientes_pasos": body.pasos,
        "aviso": (
            "Este borrador es orientativo y no sustituye el asesoramiento jurídico profesional."
        ),
    }
