# Plan de Implementación — Hub Determinista (Fase 3 · Opción A)

**Diseño:** [2026-12-21-hub-determinista-fase3-design.md](../specs/2026-12-21-hub-determinista-fase3-design.md)  
**Reglas:** `test-driven-development`, `verification-before-completion`, sin nuevas dependencias Python, compatible con `READONLY_DB=1` y sin `OPENROUTER_API_KEY`.

## Tareas
1. **Tarea 1 — Esquema DB (`db.py`):** tablas `fx_oficial_bcu`, `presupuesto_ejecucion`, columnas FX en `compras_adjudicaciones` e índices por año.
2. **Tarea 2 — Ingestores (`ingest.py`, `updater.py`):** ARCE multi-año (2024–2026, saneo de años malformados, solo año corriente en tabla legada), `ingest_fx_oficial_bcu`, `apply_bcu_fx_to_adjudicaciones`, `parse_rc2025_bal_gastos_rows` e `ingest_presupuesto_ejecucion`.
3. **Tarea 3 — Resolución (`resolver.py`):** vincular `presupuesto_ejecucion` por `(inciso_2d, ue_3d)` e invocar `apply_bcu_fx_to_adjudicaciones(conn)`.
4. **Tarea 4 — Consultas, enrutador determinista y API (`hub_queries.py`, `hub_router.py`, `app.py`):** soporte `anio`, `evolucion_anual`, `equivalente_uyu_bcu`, `presupuesto_ejecutado`, `GET /api/hub/route`.
5. **Tarea 5 — Sincronización real y auditoría de unidades/privacidad:** `updater.py --sources fx_bcu,ejecucion,compras --force`, verificar escala monetaria RC2025 vs `presupuesto_gastos`, cobertura FX, 0 C.I. en 2024–2026 y tamaño de BD.
6. **Tarea 6 — Frontend modular (`static/hub/*`, `static/index.html`):** enrutador natural en `/`, panorama multi-año y FX BCU, selector de año + evolución anual + toggle equivalente UYU en Organismo/Proveedor, sección **Presupuesto ejecutado 2025** en Organismo.
7. **Tarea 7 — QA en navegador por personas y verificación final.**
