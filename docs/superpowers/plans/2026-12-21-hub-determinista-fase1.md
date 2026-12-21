# Uruguay Claro — Hub Determinista de Datos Públicos (Fase 1) Implementation Plan

**Goal:** Pivot `uruguay-claro` from a chat-first 16-tab app into a deterministic public-data hub with unified global search and navigable cross-linked entity pages for **Organismos (and Unidades Ejecutoras)**, **Proveedores (by 12-digit RUT)**, and **Diputados (Legislatura 50)**, backed by cleaned ARCE/RUPE/UAIP data and validated via persona-driven browser testing.

**Spec:** `docs/superpowers/specs/2026-12-21-hub-determinista-fase1-design.md`

## Tasks
- [x] **Task 0:** Persist approved spec and plan docs.
- [ ] **Task 1:** Entity IDs, privacy, slugify & OCDS anomaly module (`entity_ids.py` + `tests/test_entity_ids.py`).
- [ ] **Task 2:** SQLite canonical schema extensions & platform-wide C.I. privacy (`db.py`, `fuentes_servicios.py` + `tests/test_hub_schema_and_privacy.py`).
- [ ] **Task 3:** Canonical organism catalog (`organismos_uy.json`) & entity resolver (`resolver.py` + `tests/test_resolver.py`).
- [ ] **Task 4:** Fix ARCE OCDS ingestion, add RUPE & UAIP ingestors, wire `updater.py` (`ingest.py`, `updater.py` + `tests/test_ingest_hub.py`).
- [ ] **Task 5:** Deterministic hub query layer (`hub_queries.py`) & FastAPI endpoints + SPA routes (`app.py` + `tests/test_hub_api.py`).
- [ ] **Task 6:** Live data refresh (`updater.py --sources compras,rupe,uaip --force`) & DB quality/privacy audit.
- [ ] **Task 7:** Modular vanilla ES hub frontend (`static/hub/*`) + minimal wiring (`static/index.html`, `static/app.js`).
- [ ] **Task 8:** Persona-driven exploratory browser testing (ciudadano, periodista, auditor), fixes & final verification.

## Global Constraints
- Zero new runtime Python dependencies beyond `requirements.txt` + stdlib.
- Works deterministically with `READONLY_DB=1` and without `OPENROUTER_API_KEY`.
- Preserves `updater.py` atomic staging + per-source rollback + `os.replace`, staying within Cloud Run `--memory=1Gi`.
- Never mix currencies (`UYU`, `USD`, `UI`, `EUR`).
- Never expose or allow searching by full Cédula de Identidad (`CI_UY`) anywhere in UI or API.
- Never show misleading `0` where a dataset does not apply / is unavailable.
- Zero false positives: ambiguous UEs and unmatched/ambiguous persons go to `entity_match_review` and stay unlinked (`NULL`).
