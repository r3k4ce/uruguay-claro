# Hito 1 — Wave 1c: Domain Logic, RAG Orchestrator, Legacy Routers & Deploy

**Goal:** Migrate and modularize `domain/calculos/*`, `domain/escritos.py`, `domain/radiografia.py`, `domain/mapa_estado/*`, `connectors/institucionales/mtss.py`, `domain/rag/*`, and legacy FastAPI routers (`api/legacy_data.py`, `api/legacy_live.py`, `api/chat.py`, `api/misc.py`), reconnect live BPS/UTE/SUCIVE/combustibles and `resolve_impo_alias` stubs, update `deploy/setup_cloud_sync.sh`, and keep `uv run scripts/check.py` 100% green with branch coverage >= 80%.

**Spec:** `docs/superpowers/specs/2026-12-21-reposeed-web-architecture-design.md`

## Tasks

- [x] **Task 1:** `domain/calculos/*` + reconnect live BPS/UTE/SUCIVE/combustibles (TDD).
- [x] **Task 2:** `domain/escritos.py` and `domain/radiografia.py` (TDD).
- [ ] **Task 3:** `domain/mapa_estado/*` + reconnect `resolve_impo_alias` and `connectors/institucionales/mtss.py` (TDD).
- [ ] **Task 4:** `domain/rag/{schemas,live_tools,step_formatter,widgets,citations}.py` (TDD).
- [ ] **Task 5:** `domain/rag/{tool_executor,runner,__init__}.py` (TDD).
- [ ] **Task 6:** Legacy FastAPI routers Part 1 (`api/legacy_data.py`, `api/legacy_live.py`) (TDD).
- [ ] **Task 7:** Legacy FastAPI routers Part 2 (`api/chat.py`, `api/misc.py`) + mount all in `main.py` (TDD).
- [ ] **Task 8:** `deploy/setup_cloud_sync.sh` + final Hito 1 verification (`uv run scripts/check.py`, `bash -n`, live `READONLY_DB=1` smoke check, repo hygiene).
