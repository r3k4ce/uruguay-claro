"""FastAPI router for synchronous, SSE-streaming, and pollable RAG chat jobs."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.error
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from uruguay_claro_backend.domain.rag import ChatOptions, run_rag_chat, stream_rag_chat

router = APIRouter()

_JOB_TTL_SECONDS = 1800
_CHAT_JOBS_LOCK = threading.Lock()
_chat_jobs: dict[str, _ChatJob] = {}


def _empty_events() -> list[dict[str, object]]:
    return []


def _empty_history() -> list[dict[str, str]]:
    return []


@dataclass
class _ChatJob:
    events: list[dict[str, object]] = field(default_factory=_empty_events)
    done: bool = False
    cancelled: bool = False
    created_at: float = field(default_factory=time.time)
    cancel_event: threading.Event = field(default_factory=threading.Event)


class ChatRequest(BaseModel):
    """Payload for RAG chat endpoints."""

    message: str = Field(..., min_length=1, max_length=2000)
    history: list[dict[str, str]] = Field(default_factory=_empty_history)
    mode: str = Field(default="simple")
    scope: str = Field(default="all")
    depth: str = Field(default="auto")


def _prune_old_jobs() -> None:
    cutoff = time.time() - _JOB_TTL_SECONDS
    stale = [jid for jid, job in _chat_jobs.items() if job.done and job.created_at < cutoff]
    for jid in stale:
        _chat_jobs.pop(jid, None)


def _options_from_request(
    req: ChatRequest,
    cancel_event: threading.Event | None = None,
) -> ChatOptions:
    return ChatOptions(
        history=req.history,
        mode=req.mode,
        scope=req.scope,
        depth=req.depth,
        cancel_event=cancel_event,
    )


@router.post("/api/chat")
def chat_endpoint(req: ChatRequest) -> dict[str, object]:
    """Run a grounded RAG chat turn synchronously."""
    try:
        return run_rag_chat(req.message, _options_from_request(req))
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except (ValueError, OSError, sqlite3.Error, urllib.error.URLError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Error interno en el asistente: {exc}",
        ) from exc


@router.post("/api/chat/stream")
def chat_stream_endpoint(req: ChatRequest) -> StreamingResponse:
    """Stream structured RAG research steps and response deltas via SSE."""
    opts = _options_from_request(req)

    def _event_gen() -> Iterator[str]:
        for ev in stream_rag_chat(req.message, opts):
            yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        _event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/api/chat/jobs")
def create_chat_job(req: ChatRequest) -> dict[str, str]:
    """Start a background RAG chat job that clients can poll via cursor."""
    job_id = uuid.uuid4().hex[:16]
    job = _ChatJob()
    with _CHAT_JOBS_LOCK:
        _prune_old_jobs()
        _chat_jobs[job_id] = job

    opts = _options_from_request(req, cancel_event=job.cancel_event)

    def _runner() -> None:
        try:
            for ev in stream_rag_chat(req.message, opts):
                if job.cancel_event.is_set():
                    break
                with _CHAT_JOBS_LOCK:
                    job.events.append(ev)
        except (RuntimeError, ValueError, OSError, sqlite3.Error, urllib.error.URLError) as exc:
            with _CHAT_JOBS_LOCK:
                job.events.append({"type": "error", "detail": str(exc)})
        finally:
            with _CHAT_JOBS_LOCK:
                job.done = True

    threading.Thread(target=_runner, name=f"chat-job-{job_id}", daemon=True).start()
    return {"job_id": job_id}


@router.get("/api/chat/jobs/{job_id}")
def poll_chat_job(
    job_id: str,
    cursor: int = Query(default=0, ge=0),
) -> dict[str, object]:
    """Poll incremental events for an existing background RAG chat job."""
    with _CHAT_JOBS_LOCK:
        job = _chat_jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Consulta no encontrada o expirada.")
        events = list(job.events[cursor:])
        next_cursor = cursor + len(events)
        done = job.done
        cancelled = job.cancelled
    return {
        "job_id": job_id,
        "events": events,
        "next_cursor": next_cursor,
        "done": done,
        "cancelled": cancelled,
    }


@router.post("/api/chat/jobs/{job_id}/cancel")
def cancel_chat_job(job_id: str) -> dict[str, str]:
    """Request cancellation of a running background RAG chat job."""
    with _CHAT_JOBS_LOCK:
        job = _chat_jobs.get(job_id)
        if job is None:
            return {"status": "missing"}
        job.cancelled = True
        job.cancel_event.set()
    return {"status": "ok"}
