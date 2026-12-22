# Uruguay Claro

Hub determinista de datos públicos del Estado uruguayo.

La rama `dev` organiza el repositorio siguiendo el perfil `web` de `reposeed` (`backend/` con `uv` + FastAPI y `frontend/` con Vite + React 19 + TypeScript 5.9 + Tailwind v4), sin CI/CD ni pre-hooks configurados.

## Estructura

- `backend/src/uruguay_claro_backend/`: paquete Python estrictamente tipado (`pyright strict`, `ruff`, `pytest --cov >= 80%`).
- `frontend/src/`: aplicación web React + TypeScript + Tailwind v4 (`eslint`, `tsc -b`, `vitest`, `vite build`).
- `scripts/`: utilidades multiplataforma (`dev.py`, `check.py`, `fix.py`).
- `data/`: base SQLite local (`uruguay_claro.db`, excluida de Git).
- `static/`: copia de referencia de la UI anterior mientras se completan los Hitos 2 y 3 (sin montar por FastAPI).
- `docs/superpowers/`: especificaciones y planes de diseño.

> Nota sobre hooks: por decisión del proyecto, en `dev` no se incluyen `.github/workflows/`, `.pre-commit-config.yaml` ni la dependencia `pre-commit`.

## Setup

```bash
uv --directory backend sync --dev
npm --prefix frontend install
```

Copiá `.env.example` a `.env` solo cuando necesites `OPENROUTER_API_KEY` u overrides opcionales. Nunca commitees `.env`.

## Comandos

```bash
uv run scripts/dev.py
uv run scripts/check.py
uv run scripts/fix.py
uv --directory backend run uvicorn uruguay_claro_backend.main:app --reload
uv --directory backend run uruguay-claro-resolve
npm --prefix frontend run dev
```

Para ejecutar solo un lado:

```bash
uv run scripts/check.py --backend
uv run scripts/check.py --frontend
```
