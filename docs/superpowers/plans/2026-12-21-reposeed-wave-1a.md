# Hito 1 — Wave 1a: `reposeed` (`web` profile) Implementation Plan

**Goal:** Create branch `dev` from `main` (`a826a9c`) with the `reposeed` (`dev` `8b35a6b`) `web` layout (no CI/CD, no pre-hooks), strictly typed modular Core + Hub backend, Vite + React 19 + TS 5.9 + Tailwind v4 frontend shell, `scripts/{dev,check,fix}.py`, and multi-stage `Dockerfile`, passing `uv run scripts/check.py` 100% green.

**Spec:** `docs/superpowers/specs/2026-12-21-reposeed-web-architecture-design.md`

## Tasks

- [x] **Task 1:** Create `dev` branch, copy catalogs, remove legacy root files and `.github/`, apply `reposeed` `web` scaffold, install deps (`uv` + `npm`), commit baseline.
- [x] **Task 2:** Backend `config.py`, `catalog/loader.py`, `core/entity_ids.py` (TDD).
- [x] **Task 3:** Core SQLite `connection.py`, `schema.py`, `fts.py`, `privacy.py` (TDD).
- [x] **Task 4:** `core/pdf_reader.py` (SSRF redirect guard + `pypdf`), `hub/pdf_summary.py`, `hub/router.py` (TDD).
- [x] **Task 5:** Hub entity resolver package `hub/resolver/*` + CLI `uruguay-claro-resolve` (TDD).
- [x] **Task 6:** Hub query package `hub/queries/*` (TDD).
- [x] **Task 7:** FastAPI `api/{deps, health, hub}.py`, `main.py`, multi-stage `Dockerfile` (TDD).
- [x] **Task 8:** Frontend `src/api/client.ts`, `src/components/AppShell.tsx`, `src/App.tsx`, Vitest >= 80%, full `uv run scripts/check.py`, live `READONLY_DB=1` smoke verification.
