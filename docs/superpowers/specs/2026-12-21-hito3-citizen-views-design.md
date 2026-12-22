# Hito 3 — Vistas Ciudadanas, Asistente IA y Retiro de `static/`

**Fecha:** 2026-12-21  
**Rama objetivo:** `dev`  
**Prerrequisito completado:** Hito 2 (`2ee5eac`, las 8 vistas del Hub Determinista + modal *Resumir PDF con IA* migradas a `frontend/` con `uv run scripts/check.py` 8/8 en verde).

## 1. Intención y alcance

Completar la migración de `static/` (`static/index.html` + `static/app.js`, 6.374 líneas) hacia `frontend/src/` en React 19 + TypeScript 5.9 estricto + Tailwind v4, manteniendo al **Hub Determinista** como producto principal, reincorporando el **Asistente IA** como capa opcional y eliminando `static/` al cierre sin agregar dependencias de runtime ni relajar ningún gate de `uv run scripts/check.py`.

## 2. Metas, No-Metas y Anti-Metas

- **Metas:**
  - **24 rutas SPA** (las 8 del Hub + `/herramientas` + `/asistente` + 14 herramientas ciudadanas), registradas en `frontend/src/router.ts` y en `_SPA_PATHS` de `backend/src/uruguay_claro_backend/main.py`.
  - **Navegación Hub-first en `AppShell.tsx`:** `Inicio`, `Organismos`, `Proveedores`, `Personas`, `JUTEP` + **`Herramientas`** (`/herramientas`, activo en cualquier vista ciudadana) + **`Asistente IA`** (`/asistente`). Cada herramienta incluye breadcrumb `Inicio / Herramientas / <Vista>`.
  - **Consolidación JUTEP:** el viejo `view-jutep` queda unificado en `/jutep` (Hito 2), evitando duplicación.
  - **Reconexión de CTAs de IA:** restaurar *"Explicar con Asistente IA"* en fichas de Organismo, Persona y Proveedor, y *"Seguir en Asistente IA"* en `PdfSummaryModal`, navegando a `/asistente?q=...` con prellenado y disparo automático una sola vez.
  - **Seguridad y privacidad:** renderizado de respuestas del asistente en React puro (`SafeMarkdown.tsx`) sin `dangerouslySetInnerHTML`; enlaces validados con `safeUrl`; protección Ley 18.331 intacta en RUPE/JUTEP/proveedores; separación estricta por moneda.
  - **Assets y limpieza final:** migrar `favicon.svg`, `logo.svg` y `manifest.json` a `frontend/public/` (y exponerlos desde `dist/` en `main.py`) y borrar completamente `static/`.
- **No-Metas:** agregar librerías npm (`react-router-dom`, `marked`, `dompurify`, etc.), cambiar contratos de los 55 endpoints backend ya probados, agregar CI/CD o pre-hooks.
- **Anti-Metas:** `any`, `# type: ignore`, `dangerouslySetInnerHTML`, `complexity > 10`, cobertura < 80% o dejar referencias huérfanas a `static/`.

## 3. Enfoques considerados y elección

1. **Opción A — Hub primario + `Herramientas` + `Asistente IA` (Elegida):** `AppShell` mantiene los 5 enlaces del Hub y suma solo `Herramientas` (`/herramientas`) y `Asistente IA` (`/asistente`). Conserva la identidad Hub-first sin saturar el header y mantiene el 100% de las funciones del backend en 4 oleadas verificables.
2. **Opción B — Sidebar lateral permanente:** descartada por recargar el layout y diluir el protagonismo del Hub determinista.
3. **Opción C — Port selectivo y retiro de vistas secundarias:** descartada por perder vistas cuyo backend ya está terminado y testeado.

## 4. Mapa de rutas y APIs

| Ruta SPA | Vista | Endpoints consumidos |
|---|---|---|
| `/asistente` | Asistente IA (jobs con polling incremental, cancelación, pasos, citas, widgets, TTS) | `POST /api/chat/jobs`, `GET /api/chat/jobs/{id}`, `POST /api/chat/jobs/{id}/cancel`, `POST /api/tts` |
| `/herramientas` | Directorio agrupado (*Actualidad y Trámites*, *Leyes y Estado*, *Economía y Servicios*) | — (navegación local) |
| `/semana` | Esta semana + indicadores macro + temas seguidos (`localStorage`) | `GET /api/semana`, `GET /api/economia`, `POST /api/temas/novedades` |
| `/calculadoras` | 8 pestañas (Impuestos, Sueldo/IASS, Días hábiles, Laboral, Hogar UTE/Alquiler/SUCIVE, Jubilación/Independientes, Cotizaciones, Mutualistas) | `POST /api/calcular`, `GET /api/parametros`, `GET /api/presupuesto/resumen`, `GET /api/salud/prestadores` |
| `/escritos` | Generador de 5 escritos oficiales (copiar y descargar `.txt`) | `POST /api/escritos/generar` |
| `/leyes` | Normas IMPO indexadas + buscador híbrido + lector de artículos | `GET /api/normas`, `GET /api/normas/buscar`, `GET /api/normas/detalle` |
| `/digesto` | Digesto IMPO en vivo + visor de documento oficial / enlace PDF | `GET /api/impo/vivo`, `POST /api/documento/leer`, `GET /api/documento/vista`, `GET /api/documento/pdf` |
| `/presupuesto` | Presupuesto Nacional 2026–2029 (áreas, organismos, recursos y puestos) | `GET /api/presupuesto/resumen`, `GET /api/presupuesto/buscar` |
| `/parlamento` | Resumen legislativo, proyectos en vivo, pedidos de informes y diputados | `GET /api/parlamento/resumen`, `/proyectos`, `/pedidos`, `/diputados` |
| `/salarios` | Consejos de Salarios MTSS + llamados abiertos de Uruguay Concursa | `GET /api/mtss/consejos`, `GET /api/concursos`, `GET /api/concursos/{id}` |
| `/consumidor` | Precios SIPC 2026, alertas MEF y establecimientos registrados | `GET /api/consumidor`, `GET /api/consumidor/establecimientos` |
| `/control` | 3 pestañas: Tribunal de Cuentas (TCR), UAIP y Proveedores RUPE | `GET /api/tcr`, `GET /api/uaip`, `GET /api/rupe` |
| `/jurisprudencia` | Buscador en Base de Jurisprudencia Nacional (BJN) | `GET /api/jurisprudencia` |
| `/servicios` | 6 pestañas: Clima INUMET, Tarifas UTE/SUCIVE, Salud PIAS/FTM, Centros ANEP, Seguridad MI y RUPE | `GET /api/servicios`, `GET /api/rupe` |
| `/catalogo` | Catálogo Nacional de Datos Abiertos (CKAN) + visor tabular de recursos | `GET /api/catalogo/buscar`, `GET /api/catalogo/recurso` |
| `/fuentes` | Estado y frescura de fuentes sincronizadas y conectores en vivo | `GET /api/freshness` |

## 5. Desglose en 4 oleadas verificables

- **Oleada 3a:** `_SPA_PATHS` (24 rutas), `router.ts`, `AppShell.tsx`, `toolsCatalog.ts`, `HerramientasPage`, `ToolPlaceholderPage`, `api/chat.ts`, `lib/markdown.ts`, `SafeMarkdown.tsx`, `AsistentePage` (polling `/api/chat/jobs`, cancelación, citas, widgets y TTS `/api/tts`) y reconexión de CTAs IA en `OrganismoPage`, `PersonaPage`, `ProveedorPage` y `PdfSummaryModal`.
- **Oleada 3b:** `SemanaPage`, `CalculadorasPage`, `EscritosPage`, `LeyesPage`, `PresupuestoPage`, `ParlamentoPage`, `CatalogoPage`.
- **Oleada 3c:** `DigestoPage`, `SalariosPage`, `ConsumidorPage`, `ControlPage`, `JurisprudenciaPage`, `ServiciosPage`, `FuentesPage`.
- **Oleada 3d:** Migrar `favicon.svg`, `logo.svg` y `manifest.json` a `frontend/public/`, exponerlos en `main.py`, eliminar `static/`, confirmar cero referencias residuales y correr `uv run scripts/check.py` + smoke check vivo con `READONLY_DB=1`.
