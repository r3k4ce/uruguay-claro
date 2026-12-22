# Hito 1 — Wave 1b: Pipelines, Embeddings, Legacy DB Queries, and External Connectors

**Goal:** Migrate and modularize `core/db/legacy/*`, `core/embeddings.py`, `core/pdf_ocr.py`, `connectors/*`, `pipelines/ingest/*`, and `pipelines/updater.py` into `backend/src/uruguay_claro_backend/`, wire live TCR into `/api/hub/organismo/{slug}/tcr` and visual OCR fallback into `hub/pdf_summary.py`, register `uruguay-claro-ingest` and `uruguay-claro-update` CLI scripts, and keep `uv run scripts/check.py` 100% green.

**Spec:** `docs/superpowers/specs/2026-12-21-reposeed-web-architecture-design.md`

## Tasks

- [ ] **Task 1:** `core/db/text_utils.py`, remaining FTS rebuilders, unified `core/embeddings.py` (TDD).
- [ ] **Task 2:** `core/db/legacy/*` (normas, presupuesto, parlamento, transparencia) (TDD).
- [ ] **Task 3:** `core/pdf_ocr.py`, `connectors/http_client.py`, `connectors/economia.py`, `connectors/documentos_oficiales.py` (TDD).
- [ ] **Task 4:** `connectors/fuentes_servicios.py`, `connectors/fuentes_estado.py` (TDD).
- [ ] **Task 5:** `connectors/fuentes_institucionales.py`, wire live TCR into `api/hub.py`, wire OCR fallback into `hub/pdf_summary.py` (TDD).
- [ ] **Task 6:** `pipelines/ingest/{http_utils,arce,bcu_fx,presupuesto,parlamento}.py` (TDD).
- [ ] **Task 7:** `pipelines/ingest/{jutep,impo,ckan_tramites,runner}.py` (TDD).
- [ ] **Task 8:** `pipelines/updater.py`, CLI scripts in `backend/pyproject.toml`, full verification (`uv run scripts/check.py`, live `READONLY_DB=1` smoke check, CLI `--help`, repo hygiene).
