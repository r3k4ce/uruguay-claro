# Hito 1 — Reorganización Arquitectónica con `reposeed` (`web` profile)

**Fecha:** 2026-12-21  
**Rama objetivo:** `dev` (creada desde `main` en `a826a9c`)  
**Plantilla base:** `r3k4ce/repo-seed` rama `dev` (`8b35a6b`), perfil `web` (`--no-git --no-install-hooks --no-github-actions --no-playwright`), sin CI/CD ni hooks.

## 1. Intención y contexto

`uruguay-claro` creció hasta acumular 22 módulos Python en la raíz (29.082 líneas), catálogos JSON sueltos, un `Dockerfile` desactualizado y ~16.500 líneas de HTML/CSS/JS vanilla en `static/`.

En `dev` establecemos una arquitectura limpia, modular, estrictamente tipada y con verificación mecánica basada en el perfil `web` de `reposeed` (`dev`), dividida en **3 hitos macro**:

1. **Hito 1 (este diseño):** Estructura `reposeed` (`web`), backend modular completo bajo reglas estrictas en 3 oleadas (`1a → 1b → 1c`), y base `frontend/` React + TS.
2. **Hito 2:** Portar las 8 vistas del Hub Determinista + modal *Resumir PDF con IA* a `frontend/`.
3. **Hito 3:** Portar las 16 vistas ciudadanas de `static/` a `frontend/` y eliminar `static/`.

## 2. Metas, No-Metas y Anti-Metas

- **Metas:**
  - Layout exacto `reposeed` (`web`): `backend/` (`uv` + FastAPI), `frontend/` (Vite 8 + React 19 + TS 5.9 + Tailwind v4 + ESLint + Vitest), `scripts/{dev,check,fix}.py`, `.editorconfig`, `.gitattributes`, `.gitignore`, `.env.example`, `.reposeed.json`, `README.md`, `Dockerfile` multi-stage.
  - **Cero CI/CD y cero pre-hooks:** sin `.github/` (se elimina también `sync-data.yml` en `dev`), sin `.pre-commit-config.yaml`, sin dependencia `pre-commit` y sin git hooks instalados.
  - **Estándar estricto sin excepciones en `backend/`:** `ruff` completo (`C90 max-complexity = 10`, `PLR0912/0913/0915`, `BLE`, `S110`, `S112`, etc.), `pyright` en `typeCheckingMode = "strict"` (`src`, `tests`, `../scripts`) y `pytest --cov` (`branch = true`, `fail_under = 80`).
  - **Estándar estricto en `frontend/`:** `eslint --max-warnings=0` (`complexity <= 10`, `no-explicit-any`), `tsc -b` (`strict`, `noUncheckedIndexedAccess`), `vitest --coverage` (`>= 80%`), `vite build`.
  - **`uv run scripts/check.py` 100% en verde al cierre de cada oleada (`1a`, `1b`, `1c`).**
  - Mantener intactos el esquema SQLite en `data/uruguay_claro.db`, `READONLY_DB=1`, contratos JSON de `/api/*` y privacidad Ley 18.331.
- **No-Metas:** portar vistas del Hub (Hito 2) o ciudadanas (Hito 3), cambiar tablas SQLite, agregar Playwright E2E.
- **Anti-Metas:** relajar `pyright`/`ruff`/cobertura, duplicar o commitear `data/uruguay_claro.db`, o dejar `.py` viejos en la raíz.

## 3. Enfoques considerados y elección

1. **Big-Bang modular strict** (29.082 líneas juntas): descartado por mantener `check.py` roto durante toda la migración y alto riesgo de regresiones cruzadas.
2. **Modular strict en 3 oleadas verificables (`1a → 1b → 1c`) — Elegido:** mismo resultado final, con raíz limpia desde el commit 1 y `uv run scripts/check.py` en verde en cada oleada.
3. **Reubicación plana** (1 archivo viejo = 1 módulo): descartado por conservar monolitos de 2.000–5.862 líneas incompatibles con `C90 <= 10`.

## 4. Estructura objetivo en `dev`

- `backend/src/uruguay_claro_backend/`: `main.py`, `config.py`, `catalog/`, `core/{entity_ids, pdf_reader, embeddings [1b], db/{connection, schema, fts, privacy, legacy_queries [1b]}}`, `hub/{router, pdf_summary, queries/*, resolver/*}`, `pipelines/ [1b]`, `connectors/ [1b]`, `domain/ [1c]`, `api/{deps, health, hub [1a], ... [1c]}`.
- `frontend/src/`: `api/client.ts`, `components/AppShell.tsx`, `App.tsx`, `style.css`, tests Vitest.
- `scripts/`: `check.py`, `dev.py`, `fix.py`.
- `static/`: permanece en disco sin montar hasta cerrar Hito 3.
- `data/`: base local SQLite gitignored.

## 5. Desglose por oleadas

- **Oleada 1a:** branch `dev`, scaffold `reposeed` `web` (sin CI/hooks), limpieza de raíz (el código original queda en `main` en `a826a9c`), `config`, `catalog/`, `core/{entity_ids, pdf_reader, db/{connection, schema, fts, privacy}}`, `hub/{router, pdf_summary, queries/*, resolver/*}`, `api/{deps, health, hub}`, `main.py`, CLI (`uruguay-claro-backend`, `uruguay-claro-resolve`), `frontend/` shell base, `Dockerfile` multi-stage. `GET /api/hub/organismo/{slug}/tcr` devuelve brecha determinista vacía hasta conectar scraper TCR en 1b; `POST /api/hub/pdf/resumir` funciona para PDFs digitales vía `core/pdf_reader.py`.
- **Oleada 1b:** `pipelines/{ingest/, updater}`, `core/embeddings`, `core/db/legacy_queries`, `connectors/*`, conexión real de `/api/hub/organismo/{slug}/tcr` y fallback OCR de PDFs.
- **Oleada 1c:** `domain/{calculos/, escritos, mapa_estado/, radiografia, rag/}`, routers `/api/*` restantes y actualización de `deploy/setup_cloud_sync.sh`.
