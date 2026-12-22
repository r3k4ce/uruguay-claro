# Hito 2 — Migración del Hub Determinista a React 19 + TypeScript 5.9 + Tailwind v4

**Fecha:** 2026-12-21  
**Rama objetivo:** `dev`  
**Prerrequisito completado:** Hito 1 (`a40bee1`, backend modular y shell base `frontend/` con `uv run scripts/check.py` 8/8 en verde).

## 1. Intención y contexto

Las 8 vistas del Hub Determinista y el modal *Resumir PDF con IA* hoy viven como ~3.367 líneas de JS/CSS vanilla en `static/hub/` (sin montar por FastAPI en `dev`). El Hito 2 las migra al frontend modular en `frontend/src/` sobre React 19, TypeScript 5.9 estricto y Tailwind CSS v4, consumiendo los 12 endpoints `/api/hub/*` del backend refactorizado.

## 2. Metas, No-Metas y Anti-Metas

- **Metas:**
  - Portar las **8 vistas exactas** montadas en `main.py`: `/`, `/organismos`, `/organismo/{slug}`, `/proveedores`, `/proveedor/{rut}`, `/personas`, `/persona/{slug}`, `/jutep` (con soporte de query params `?anio=` y `?tab=`).
  - Portar el **modal *Resumir PDF con IA*** conectado a `POST /api/hub/pdf/resumir` con `<dialog>` nativo (`closedby="any"` + fallback click-outside + contención de scroll).
  - Preservar privacidad Ley 18.331 (bloqueo HTTP `400` de C.I. en búsqueda y ficha de proveedor, enmascaramiento de C.I. en JUTEP/PDFs) y separación estricta por moneda (`UYU`, `USD`, `UI`, `EUR`, etc.) sin mezclar.
  - Mantener **0 dependencias nuevas** en `frontend/package.json` y todos los gates estrictos: `eslint . --max-warnings=0` (`complexity <= 10`, `no-explicit-any`), `tsc -b` (`strict`, `noUncheckedIndexedAccess`), `vitest run --coverage` (`>= 80%` stmts/branch/funcs/lines), `vite build`.
- **Decisión de alcance (Opción A aprobada por el usuario):**
  - Se omiten los botones *"Explicar / Seguir en Asistente IA"* en Hito 2 para no dejar accesos muertos; el Asistente IA completo se incorpora en el Hito 3. El modal *Resumir PDF con IA* sí queda 100% operativo en Hito 2.
- **No-Metas:** portar las 16 vistas ciudadanas legacy o el chat (Hito 3), eliminar `static/` (Hito 3), agregar `react-router-dom` u otras librerías.
- **Anti-Metas:** relajar ESLint/TypeScript/cobertura, mezclar monedas o usar `dangerouslySetInnerHTML`.

## 3. Enfoques considerados y elección

1. **Modular por dominio sin dependencias nuevas (Elegido):** router SPA liviano sobre History API (`router.ts`), cliente API tipado (`api/types.ts` + `api/client.ts`), helpers de formato (`lib/format.ts`), primitivos cívicos accesibles (`components/ui.tsx`), `<dialog>` nativo (`components/PdfSummaryModal.tsx`) y vistas/secciones pequeñas que respetan `complexity <= 10`.
2. **Agregar `react-router-dom` + TanStack Query:** descartado por sumar dependencias para 8 rutas y 12 endpoints deterministas.
3. **Portado 1:1 en componentes grandes:** descartado por romper `complexity <= 10` y dificultar cobertura de ramas >= 80%.

## 4. Arquitectura y patrones clave (`frontend/src/`)

- `router.ts`: `HubRoute`, `parseHubRoute`, `routeToNavHref`, `useHubRouter` (History API + `popstate`).
- `lib/format.ts`: `safeUrl`, `fmtInt`, `fmtMoney`, `fmtDate`, `cleanText`, `fmtPartido`, `pluralAdj`, `statusBadgeTone`.
- `api/types.ts` y `api/client.ts`: interfaces estrictas para `/api/health` y los 12 endpoints `/api/hub/*`, `ApiError` preservando status HTTP.
- `components/`: `AppShell.tsx` (`aria-current="page"` con indicador visual no solo por color), `HubLink.tsx`, `ui.tsx` (`DataTableRegion` con `role="region"` y `tabIndex={0}`, `TraceFooter`, `CurrencyKpiGrid`, `Badge`, `Notice`, `GapNotice`, `Breadcrumb`, `SectionCard`), `pdfModalContext.ts`, `PdfSummaryModal.tsx` (`<dialog>` nativo), `GlobalSearch.tsx`, `SpotlightsGrid.tsx`.
- `pages/`: `HomePage.tsx` (2a), `OrganismosPage.tsx`, `ProveedoresPage.tsx`, `PersonasPage.tsx`, `JutepPage.tsx` (2b), `organismo/`, `ProveedorPage.tsx`, `PersonaPage.tsx` (2c).
- `style.css`: `dialog:modal { overscroll-behavior: contain; }`, `dialog::backdrop { overflow: hidden; overscroll-behavior: contain; }`, estilos activos de `[aria-current="page"]` y `[aria-selected="true"]`.

## 5. Desglose en 3 oleadas verificables

- **Oleada 2a:** Spec + plan, `router.ts`, `lib/format.ts`, `api/types.ts`, `api/client.ts`, `AppShell` + `HubLink` + `ui.tsx`, `PdfSummaryModal`, `GlobalSearch` + `SpotlightsGrid` + `HomePage` y routing SPA en `App.tsx`.
- **Oleada 2b:** Directorios `Organismos`, `Proveedores` (con bloqueo C.I.), `Personas` y explorador `JUTEP` (tabs `declaraciones`/`omisos` + modal *Resumir PDF con IA*).
- **Oleada 2c:** Fichas `Organismo` (filtro año, toggle FX BCU, cuarentena, presupuesto ejecutado 2025 vs. proyectado, puestos P/Q, pedidos con *Resumir IA*, UAIP, JUTEP y TCR en vivo diferido), `Proveedor` (pantalla HTTP 400 privacidad, RUPE, concentración por moneda, evolución anual, historial) y `Persona` (asistencias Leg. 50, DDJJ con *Resumir IA*, pedidos, escala salarial y brechas) + verificación visual contra `data/uruguay_claro.db`.
