# Diseño — Uruguay Claro: Hub Determinista de Datos Públicos (Fase 2)

**Fecha:** 2026-12-21  
**Estado:** Aprobado

## 1. Intención y propósito
Extender el hub determinista de la Fase 1 incorporando la **Cámara de Senadores (Legislatura 50)**, **asistencias a sesiones** y **proyectos entrados al Parlamento**, y saneando por completo **JUTEP (Declaraciones Juradas y Omisos)** bajo la regla estricta de **cero falsos positivos** y **privacidad de C.I. (Ley 18.331)**.

## 2. Objetivos, fuera de alcance y anti-objetivos

### Objetivos (Fase 2)
- **Parlamento completo (Leg. 50):**
  - Incorporar la nómina de **Cámara de Senadores** (incluyendo Presidenta/Vicepresidenta del Senado con su escala salarial correspondiente) junto con Diputados en `/personas` (filtro por cámara).
  - Persistir en SQLite las **asistencias a sesiones** de Diputados y Senadores (Leg. 50) respetando exactamente las categorías oficiales del CSV.
  - Persistir en SQLite los **proyectos/asuntos entrados** (Leg. 50) con índice FTS5 para búsqueda global en `/` (explicitando que el CSV oficial no incluye columna `Autores`).
  - Documentar con honestidad la brecha de pedidos de informes del Senado (`parlamento.gub.uy` devuelve timeout en el CSV de pedidos del Senado).
- **JUTEP saneado con trazabilidad y privacidad:**
  - Corregir extracción de organismo en `jutep_declaraciones` leyendo `<title>` en lugar de `<h1>`.
  - Extracción incremental y cacheada en SQLite (`jutep_pdf_meta`) de la cabecera digital de página 1 de los PDFs legislativos (2025+) usando `pypdf` (**sin OCR y sin LLM**), sobreviviendo a recargas de `jutep_declaraciones`.
  - Corregir columnas desplazadas en `jutep_omisos` (encabezados reales en mayúsculas del CSV oficial de JUTEP), enmascarar C.I. (`***NNNN-D`) y almacenar `ci_hash` con sal sin exponer jamás C.I. en claro.
- **Resolución estricta de personas (0 falsos positivos):**
  - Asistencias vinculadas estrictamente dentro de la misma cámara.
  - DDJJ vinculadas únicamente por `person_links_curated.json` (`curated_manual`) o coincidencia única de nombre y apellidos digitales + cámara + período compatible (`verified_rule`). PDFs escaneados o solo con apellido van a `entity_match_review`.
  - `jutep_omisos` **nunca** se vincula automáticamente por nombre a `/persona/{slug}`.
- **Producto / UX:**
  - Bloque **DDJJ de autoridades** dentro de `/organismo/{slug}`.
  - Nuevo explorador determinista **`/jutep`** en el Hub con pestañas *Declaraciones Juradas* y *Omisos e incumplimientos*, filtros, bloqueo de búsqueda por C.I. y enlaces a PDFs/CSVs oficiales, `/organismo/{slug}` y `/persona/{slug}`.

### Fuera de alcance (Fase 3)
- OCR o extracción patrimonial de PDFs escaneados de JUTEP.
- Pedidos de informes del Senado (endpoint oficial inestable / timeout).
- Histórico ARCE multi-año (2023–2025), tabla `fx_oficial_bcu`, Rendición de Cuentas ejecutada y capa opcional de enrutamiento IA.

### Anti-objetivos
- Jamás vincular `jutep_omisos` a legisladores por nombre.
- Jamás exponer ni indexar C.I. en texto plano (ni permitir búsqueda por C.I. en `/api/jutep`, `/api/hub/jutep` ni en el frontend).
- Jamás inferir vínculos persona↔DDJJ desde apellidos aislados o PDFs escaneados sin revisión curada.
- Jamás agregar nuevas dependencias Python fuera de stdlib y `requirements.txt` (`pypdf` ya está instalado).

## 3. Decisiones cerradas

| Decisión | Elección acordada | Motivo |
|---|---|---|
| Vinculación JUTEP ↔ Legisladores | **Opción A:** `pypdf` digital página 1 cacheado + `person_links_curated.json` + `entity_match_review` | Aprovecha texto digital real sin costo ni alucinaciones de OCR/LLM y garantiza 0 falsos positivos en PDFs escaneados. |
| Actividad parlamentaria en `/persona/{slug}` | **Opción A:** Senadores + Proyectos Leg. 50 + Asistencias Leg. 50 | Completa ambas cámaras con fuentes HTTP 200 verificadas y categorías oficiales exactas. |
| JUTEP Omisos y DDJJ por organismo | **Opción A:** DDJJ de autoridades en `/organismo/{slug}` + explorador `/jutep` | Visibiliza transparencia activa por organismo y mantiene omisos consultables sin riesgo de falsos positivos. |

## 4. Fuentes oficiales verificadas
- Nómina Senadores: `https://parlamento.gub.uy/camarasycomisiones/senadores/plenario/integracion/csv`
- Asistencias Diputados (Leg. 50): `https://parlamento.gub.uy/camarasycomisiones/representantes/transparencia/datos-abiertos/asistencia-a-sesiones/csv?Fecha_desde=2025-02-15&Fecha_hasta=2030-02-14&page&_format=csv`
- Asistencias Senadores (Leg. 50): `https://parlamento.gub.uy/camarasycomisiones/senadores/transparencia/datos-abiertos/asistencia-a-sesiones/csv?Fecha_desde=2025-02-15&Fecha_hasta=2030-02-14&page&_format=csv`
- Asuntos entrados / Proyectos (Leg. 50): `https://parlamento.gub.uy/camarasycomisiones/senadores/transparencia/datos-abiertos/asuntos-entrados/csv?Cpo_Codigo=All&Fechadesde=2025-02-15&Fechahasta=2030-02-14&page&_format=csv`
- JUTEP DDJJ Hub: `https://www.gub.uy/junta-transparencia-etica-publica/politicas-y-gestion/publicacion-declaraciones-juradas-bienes-ingresos`
- JUTEP Omisos / Candidatos CKAN CSVs: `catalogodatos.gub.uy` (`jutep-funcionarios_declarados_omisos`, `jutep-candidatos_a_elecciones_departamentales_2025_en_incumplimiento`)

## 5. Verificación
1. Tests TDD (`unittest`) en `tests/test_phase2_schema_and_ingest.py`, `tests/test_phase2_resolver.py`, `tests/test_phase2_api.py`.
2. Ingesta real `updater.py --sources parlamento,jutep --force` y auditoría de cobertura, cero falsos positivos y cero C.I. en claro.
3. `node --check` sobre todos los JS del Hub y `static/app.js`.
4. QA real en navegador con personas (`Ciudadano`, `Periodista`, `Auditor`).
