# Plan de Implementación — Hub Determinista (Fase 2)

**Diseño:** [2026-12-21-hub-determinista-fase2-design.md](../specs/2026-12-21-hub-determinista-fase2-design.md)  
**Reglas:** Seguir `test-driven-development` (test fallando primero → implementación mínima → verde) y `verification-before-completion`. Sin nuevas dependencias Python.

## Tareas

1. **Tarea 1 — Esquema DB y privacidad JUTEP (`db.py`)**
   - Nuevas tablas: `parlamento_senadores`, `parlamento_asistencias`, `parlamento_proyectos`, `parlamento_proyectos_fts`, `jutep_pdf_meta`.
   - Migraciones `ALTER TABLE` seguras para `jutep_declaraciones` y `jutep_omisos`.
   - `rebuild_proyectos_fts(conn)` y extensión de `scrub_legacy_ci(conn)` para `jutep_omisos`.
   - Guardias de privacidad (`is_ci_query`) en `search_jutep()` legado y `/api/jutep`.
   - Test: `tests/test_phase2_schema_and_ingest.py`.

2. **Tarea 2 — Ingestores de Parlamento y JUTEP (`ingest.py`)**
   - Parsers puros testeables: `parse_parlamento_senadores_csv`, `parse_parlamento_asistencias_csv`, `parse_parlamento_proyectos_csv`, `extract_jutep_page_title`, `parse_jutep_pdf_header_text`, `parse_jutep_omisos_rows`.
   - Integrar `nomina_senadores`, `asistencias_diputados`, `asistencias_senadores`, `proyectos_l50` en `PARLAMENTO_CSVS` e `ingest_parlamento` con rollback por sub-feed y User-Agent completo.
   - Actualizar `ingest_jutep` con `<title>`, parser real de omisos y extracción incremental de página 1 con `pypdf` (límite 6 MB, máx 160 PDFs legislativos no cacheados por corrida, `ThreadPoolExecutor(max_workers=4)`), cacheada en `jutep_pdf_meta`.
   - Test: `tests/test_phase2_schema_and_ingest.py`.

3. **Tarea 3 — Resolución de entidades Fase 2 (`person_links_curated.json`, `resolver.py`)**
   - Crear `person_links_curated.json` (`[]` inicial).
   - Crear entidades `persona` para Senadores (+ Presidenta/Vicepresidenta), vincular `parlamento_asistencias` dentro de la misma cámara, vincular `jutep_declaraciones.organismo_entity_id` y `persona_entity_id` solo con reglas estrictas (nunca omisos por nombre).
   - Enviar PDFs escaneados/ambiguos a `entity_match_review`.
   - Test: `tests/test_phase2_resolver.py`.

4. **Tarea 4 — Consultas y API del Hub Fase 2 (`hub_queries.py`, `app.py`)**
   - Ampliar `get_hub_overview`, `search_hub` (`proyectos`), `list_personas` (`camara`, métricas), `get_persona_profile` (Senadores + escalas Vicepresidente/Senador + asistencias + DDJJ + brechas honestas), `get_organismo_profile` (`declaraciones_jutep`).
   - Agregar `search_jutep_hub()`, `GET /api/hub/jutep`, parámetro `camara` en `GET /api/hub/personas`, y ruta SPA `GET /jutep`.
   - Test: `tests/test_phase2_api.py`.

5. **Tarea 5 — Sincronización real y auditoría de calidad/privacidad**
   - Ejecutar `.venv/bin/python updater.py --sources parlamento,jutep --force`.
   - Auditar conteos, % de match de asistencias por cámara, digital vs escaneado en `jutep_pdf_meta`, 0 falsos positivos en vínculos DDJJ→persona y 0 C.I. en claro en toda la BD.

6. **Tarea 6 — Frontend modular Fase 2 (`static/hub/*`, `static/index.html`)**
   - Crear `static/hub/jutep.js` (`/jutep` con tabs Declaraciones Juradas y Omisos e incumplimientos).
   - Actualizar `api.js`, `router.js`, `main.js`, `home.js`, `directory.js`, `persona.js`, `organismo.js`, `index.html` (`?v=2.0`).
   - Validar con `node --check`.

7. **Tarea 7 — QA en navegador por personas y verificación final**
   - Levantar servidor local en `127.0.0.1:8012` con `READONLY_DB=1 AUTO_SYNC_ENABLED=0`.
   - Recorrer `/personas`, `/persona/{slug}` (Senador/a y Diputado/a), `/organismo/{slug}` (DDJJ autoridades), `/jutep` (tabs + bloqueo C.I.) y búsqueda global `/`.
   - Corregir hallazgos, re-verificar, apagar daemon, correr suite `unittest`, `node --check` y smoke check `READONLY_DB=1`.
