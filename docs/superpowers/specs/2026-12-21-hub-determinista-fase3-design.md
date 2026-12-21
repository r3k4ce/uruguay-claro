# Diseño — Uruguay Claro: Hub Determinista de Datos Públicos (Fase 3)

**Fecha:** 2026-12-21  
**Estado:** Aprobado (Opción A)

## 1. Intención y propósito
Completar el salto hacia un hub financiero y multi-año del Estado uruguayo incorporando:
1. **ARCE histórico multi-año (2024–2026)** sin inflar el índice legado `compras_fts` ni mezclar monedas.
2. **Tipo de cambio oficial BCU (`fx_oficial_bcu`)** con conversión auditable opcional a UYU (siempre manteniendo las monedas originales como dato primario).
3. **Presupuesto *ejecutado* real 2025 (MEF Rendición de Cuentas `RC2025.zip`)**, claramente separado del presupuesto *proyectado* 2026–2029.
4. **Enrutador determinista de preguntas naturales (`/api/hub/route`)** que traduce consultas en lenguaje natural a filtros y fichas del Hub sin depender de LLM para cifras ni cruces (con acceso opcional al Asistente IA para explicaciones).

## 2. Decisiones cerradas
- **ARCE 2024–2026:** las descargas históricas (2024–2025) se cargan únicamente en `compras_adjudicaciones` (con `ocid` deduplicado entre años); `compras_estatales` + `compras_fts` conservan solo el año corriente para contener el tamaño de la BD.
- **Equivalente UYU (BCU):** `fx_oficial_bcu` almacena cotizaciones diarias oficiales (`USD`, `EUR`, `UI`, `UR`) vía SOAP BCU. Las adjudicaciones no anómalas calculan `monto_uyu_bcu`, `fx_fecha` y `fx_valor` usando la fecha exacta o el último día hábil previo disponible. El toggle en UI arranca **apagado por defecto**.
- **Presupuesto ejecutado 2025 (MEF RC2025):** streaming de `bal_gastos.csv` desde `Datos abiertos RC2025.zip`, agregado por `(anio, inciso_cod, ue_cod, programa_cod, prog_desc, tipo_gasto)`. Se audita la unidad monetaria contra `presupuesto_gastos` en la ingesta real. Entes del Art. 221 e Intendencias muestran honestamente `disponible=False` con `motivo_brecha`.
- **Tribunal de Cuentas (TCR):** se mantiene como consulta diferida en vivo (no persistida) hasta que publique datos abiertos estructurados con código de organismo.
- **Privacidad (Ley 18.331):** `/api/hub/route` y los flujos históricos 2024–2025 aplican estrictamente `is_ci_query()` y enmascaramiento `***NNNN-D`.

## 3. Fuentes oficiales verificadas
- ARCE OCDS: `https://data.open-contracting.org/en/publication/43/download?name={2024,2025,2026}.jsonl.gz`
- BCU SOAP (`awsbcucotizaciones`): `https://cotizaciones.bcu.gub.uy/wscotizaciones/servlet/awsbcucotizaciones`
- MEF Rendición de Cuentas 2025: `https://www.gub.uy/ministerio-economia-finanzas/sites/ministerio-economia-finanzas/files/2026-07/Datos%20abiertos%20RC2025.zip` (`bal_gastos.csv`)

## 4. Verificación
1. Tests TDD (`unittest`) en `tests/test_phase3_{schema_and_ingest,resolver,api}.py`.
2. Sincronización real `updater.py --sources fx_bcu,ejecucion,compras --force`, auditoría de unidades monetarias RC2025, cobertura FX/ARCE, 0 C.I. en claro en 2024–2026, `PRAGMA quick_check = ok` y tamaño de BD `< 450 MB`.
3. `node --check` sobre todos los JS del Hub y `static/app.js`.
4. QA real en navegador con personas (`Ciudadano`, `Periodista`, `Auditor`).
