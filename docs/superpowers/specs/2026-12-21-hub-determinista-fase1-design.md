# Diseño — Uruguay Claro: Hub Determinista de Datos Públicos (Fase 1)

**Fecha:** 2026-12-21  
**Estado:** Aprobado

## 1. Intención y propósito
Transformar `uruguay-claro` de una aplicación "chat-first" con 16 vistas aisladas por fuente en un **hub determinista de datos públicos del Estado uruguayo**, pensado para que cualquier ciudadano común o periodista pueda buscar, verificar y cruzar información oficial por entidad (**Organismo**, **Proveedor por RUT**, **Legislador**) sin saber en qué portal vive cada dato y sin depender de un chat de IA para obtener cifras ni cruces.

## 2. Objetivos, fuera de alcance y anti-objetivos

### Objetivos (Fase 1)
- **Portada = Buscador global unificado** (`Organismos`, `Proveedores`, `Legisladores` + resultados directos de leyes y trámites), con navegación principal limpia en **4 pilares** (`Buscar`, `Organismos`, `Proveedores`, `Legisladores`), un botón discreto `Asistente IA` y las utilidades ciudadanas actuales agrupadas bajo `"Más herramientas"`.
- **Triángulo navegable con URLs compartibles (deep links):**
  - `/organismo/<slug>` — Ficha de organismo público (e Incisos / Unidades Ejecutoras): presupuesto proyectado 2025–2029, puestos de trabajo y cargos políticos/confianza (P y Q), compras estatales ARCE separadas estrictamente por moneda y procedimiento, top proveedores clickeables, pedidos de informes parlamentarios recibidos y tasa de no respuesta con diputados autores clickeables, reservas UAIP, trámites `gub.uy`, datasets CKAN y bloque opcional en vivo de resoluciones TCR (cargado de forma diferida para no bloquear la ficha).
  - `/proveedor/<rut>` — Ficha de proveedor del Estado (RUT de 12 dígitos validado): perfil oficial RUPE (denominación, estado, departamento, domicilio), totales adjudicados en ARCE separados por moneda, desglose por organismo comprador clickeable, concentración y recurrencia, más listado de adjudicaciones con enlace directo a ARCE.
  - `/persona/<slug>` — Ficha de Diputados de Legislatura 50 (357 bancas titulares/suplentes): partido, departamento, hoja de votación, escala salarial oficial del cargo y todos sus pedidos de informes (separando coautores `+`) con enlaces a oficios/contestaciones y organismos consultados clickeables, más aviso transparente de brechas para Fase 2 (Senadores, proyectos de ley persistidos y DDJJ JUTEP).
- **Datos limpios e ingesta real actualizada:** ejecutar ingesta real contra ARCE 2026 OCDS, RUPE CKAN y UAIP reservas CKAN para regenerar `data/uruguay_claro.db` con adjudicaciones desagregadas por proveedor y moneda, `buyer.id` preservado y anomalías extremas en cuarentena transparente.
- **Trazabilidad total y cero falsos positivos:** cada bloque muestra fuente oficial, URL al documento/registro original, fecha de última sincronización (`sync_metadata`) y alcance/brechas explícitas.
- **Validación en navegador real por personas:** recorrer la app levantada actuando como ciudadano común, periodista de investigación y auditor escéptico para corregir fricciones antes de cerrar la Fase 1.

### Fuera de alcance en Fase 1 (reservado para Fases 2 y 3)
- **Fase 2:** corrección del scraper de JUTEP (`<h2>`/organismo) y CSV `jutep_omisos`, nómina de Senadores, proyectos de ley persistidos en SQLite, integración de comisiones y cruce estricto de JUTEP con personas (`curated_manual` + `entity_match_review`).
- **Fase 3:** histórico ARCE multi-año (2023–2025) + tabla `fx_oficial_bcu`, presupuesto *ejecutado* (Rendición de Cuentas), persistencia incremental de resoluciones TCR y enrutador/explicador IA opcional sobre el hub.
- **No se reescribe** el bloque legado de `static/app.js` ni se introduce bundler React/Vite.

### Anti-objetivos
- Jamás mezclar monedas (`UYU`, `USD`, `UI`, `EUR`) en un mismo total ni presentar estimaciones sin explicitarlo.
- Jamás atribuir el monto completo de una compra multi-proveedor al primer adjudicatario.
- Jamás contaminar rankings nacionales con anomalías de codificación OCDS (ej. Licitaciones Abreviadas de $U 12.266 millones).
- Jamás asignar registros ambiguos (como `"Dirección General de Secretaría"` sin código de inciso) a un organismo al azar.
- Jamás exponer Cédulas de Identidad completas en UI ni en API pública (ni permitir búsquedas por C.I.).
- Jamás mostrar `0` donde el dato "no aplica / no existe abierto" (ej. puestos P/Q en un ente del Art. 221 o en una Intendencia).

## 3. Restricciones técnicas
- **Stack actual mantenido por una sola persona:** Python + FastAPI (`app.py`), SQLite (`db.py`), HTML/CSS/JS vanilla sin build step. Sin nuevas dependencias Python fuera de stdlib y `requirements.txt`.
- **Compatibilidad operativa:** todo el hub debe funcionar con `READONLY_DB=1`, sin `OPENROUTER_API_KEY`, dentro del presupuesto de memoria de Cloud Run (`--memory=1Gi`) y preservando el esquema de actualización atómica con rollback por fuente en `updater.py`.

## 4. Enfoques evaluados y decisiones cerradas

| Decisión | Alternativas evaluadas | Elección acordada | Motivo |
|---|---|---|---|
| **Corte Fase 1** | (A) Solo Organismos + Proveedores vs. (B) + Diputados Leg. 50 limpios | **Opción B** | Habilita desde el primer testeo el triángulo completo *Organismo ↔ Proveedor* y *Organismo ↔ Legislador* con 0 falsos positivos, sin esperar al saneamiento de JUTEP. |
| **16 vistas actuales** | (A) 4 pilares + `"Más herramientas"` vs. (B) Poda radical vs. (C) Solo buscador | **Opción A** | Limpia la portada y la navegación sin perder utilidades ciudadanas ya construidas mientras testeamos con usuarios. |
| **Privacidad C.I.** | (A) Enmascarar + link oficial + `ci_hash` interno vs. (B) Descartar vs. (C) Mostrar | **Opción A** | Cumple buenas prácticas bajo Ley 18.331, mantiene trazabilidad y conserva clave interna para evitar homónimos. |
| **Modelo de datos y RUPE/UAIP** | (A) Híbrido 3 capas + RUPE/UAIP locales en SQLite vs. (B) Live HTTP | **Opción A** | Fichas en <50 ms, resiliencia ante caídas de `gub.uy` y compatibilidad total con `updater.py`. |
| **Anomalías de montos ARCE** | (A) Cuarentena transparente fuera de totales/rankings vs. (B) Sumar todo | **Opción A** | Evita rankings rotos (>35% del total UYU hoy distorsionado por errores de unidad OCDS en UTE) sin ocultar ningún registro oficial. |
| **Ingesta en Fase 1** | (A) Ejecutar ingesta real ARCE/RUPE/UAIP vs. (B) Offline sobre snapshot viejo | **Opción A** | Permite validar en navegador datos realmente desagregados, con `buyer.id`, RUPE y UAIP poblados. |

## 5. Diseño técnico de Fase 1

### 5.1 Esquema SQLite híbrido en 3 capas (`db.py`)
- **Capa 1 (Fuentes):** se conservan las tablas existentes + `rupe_proveedores` (+ `rupe_fts`) y `uaip_reservas`.
- **Capa 2 (Núcleo canónico de entidades):** `entities`, `entity_aliases`, `entity_source_links`, `entity_match_review`, `entity_search_fts`.
- **Capa 3 (Hechos normalizados con FK):** `compras_adjudicaciones` (una fila por `(ocid, award/proveedor, moneda)`) y `pedido_autores`.

### 5.2 Ingesta, saneamiento y privacidad (`ingest.py`, `updater.py`, `fuentes_servicios.py`)
- `ingest_compras_estatales` preserva `buyer.id` / `procuringEntity.id`, desagrega cada `award` por `(proveedor, moneda)`, aplica cuarentena `is_amount_anomaly`, reemplaza `lstrip("RU/")` por regex de prefijo explícita, valida RUT uruguayo de 12 dígitos (módulo 11 DGI) y clasifica `RUT_UY`, `CI_UY`, `EXTRANJERO`, `OTRO`, `SIN_ID`.
- `ingest_rupe` y `ingest_uaip_reservas` descargan recursos CKAN oficiales, aplican privacidad de C.I. y se registran en `SYNC_SOURCES` de `updater.py` (tier `weekly`).
- Política de C.I. extendida a toda la plataforma (tablas/endpoints legados `compras_estatales`, `compras_fts`, `/api/semana`, `/api/rupe`, además de `/api/hub/*`).
- Corrección del cruce roto en `fuentes_servicios.py:search_rupe_live()`.

### 5.3 Catálogo canónico y motor de resolución (`organismos_uy.json` + `resolver.py`)
- `organismos_uy.json`: Incisos 02–36 (excluyendo incisos contables 20–24 como padre de UEs), Entes Art. 221, 19 Intendencias + 19 Juntas Departamentales, Poder Legislativo y reguladores/extrapresupuestales.
- `resolver.py` (`resolve_entities(conn)`): idempotente, integrado en `updater.run_sync()` antes de `_finalize_and_swap()`. Unidades Ejecutoras son fichas navegables propias (`/organismo/<ue-slug>`) y además se consolidan en su Inciso padre sin doble conteo.

### 5.4 API determinista (`hub_queries.py` + `app.py`)
- `/api/hub/overview`, `/api/hub/search`, `/api/hub/organismos`, `/api/hub/organismo/{slug}`, `/api/hub/organismo/{slug}/tcr`, `/api/hub/proveedores`, `/api/hub/proveedor/{rut}`, `/api/hub/personas`, `/api/hub/persona/{slug}`.
- Rutas SPA HTML en FastAPI: `/organismos`, `/organismo/{slug}`, `/proveedores`, `/proveedor/{rut}`, `/personas`, `/persona/{slug}`.

### 5.5 Frontend modular (`static/hub/*` + puente mínimo en `static/index.html` y `static/app.js`)
- Módulos ES vanilla sin bundler; `#view-hub` pasa a ser la vista inicial por defecto; topbar limpia con 4 pilares + `Asistente IA` + `Más herramientas`.

### 5.6 Verificación: TDD + Testeo exploratorio por personas en navegador
1. Suite automatizada en `tests/` (`unittest`).
2. Recorrido real en navegador como: (a) **Ciudadano común**, (b) **Periodista de investigación**, (c) **Auditor escéptico**. Corregir fricciones encontradas antes de cerrar la Fase 1.

## 6. Decisiones técnicas menores tomadas por implementación
1. **Unidades Ejecutoras (`ue`):** fichas navegables propias (`/organismo/<ue-slug>`) con breadcrumb al padre **y** consolidadas en el total del Inciso padre sin doble conteo.
2. **Alcance del índice RUPE:** guardar todo RUPE en `rupe_proveedores` + `rupe_fts`, materializar en `entities` solo proveedores con adjudicaciones ARCE (los demás RUPE se resuelven al vuelo por RUT o vía `rupe_fts`).
3. **Privacidad de C.I. global:** enmascarar y bloquear búsqueda por C.I. también en rutas/tablas legadas (`compras_estatales`, `compras_fts`, `/api/semana`, `/api/rupe`).
