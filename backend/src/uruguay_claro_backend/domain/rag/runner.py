"""Streaming hybrid agentic RAG runner using OpenRouter."""

from __future__ import annotations

import concurrent.futures
import json
import os
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from typing import cast

from uruguay_claro_backend.domain.rag.citations import (
    is_conversational_followup,
    is_greeting_or_meta,
    sanitize_citations,
    split_followups,
)
from uruguay_claro_backend.domain.rag.schemas import (
    DEFAULT_MODEL,
    FOLLOWUP_MARKER,
    OPENROUTER_URL,
    build_system_prompt,
    normalize_scope,
    tools_for_scope,
)
from uruguay_claro_backend.domain.rag.step_formatter import (
    describe_round_intent,
    describe_step,
    extract_step_findings,
    resolve_depth,
    step_category,
    summarize_tool_result,
)
from uruguay_claro_backend.domain.rag.tool_executor import ToolContext, execute_tool
from uruguay_claro_backend.domain.rag.widgets import extract_answer_widgets

MAX_TOOL_ROUNDS = 5

_FALLBACK_TOOL_MAP: dict[str, str] = {
    "web": "buscar_web",
    "leyes": "buscar_normativa",
    "tramites": "buscar_tramites_estado",
    "economia": "consultar_indicadores_economia",
    "salud": "comparar_salud_msp",
    "compras": "consultar_compras_estatales",
    "empleo": "buscar_concursos_publicos",
    "jurisprudencia": "buscar_jurisprudencia",
    "jutep": "consultar_jutep",
    "presupuesto": "consultar_presupuesto",
    "parlamento": "consultar_parlamento",
    "catalogo": "buscar_catalogo_datos",
}


@dataclass(frozen=True)
class ChatOptions:
    """Optional settings for ``stream_rag_chat`` and ``run_rag_chat``."""

    history: list[dict[str, str]] | None = None
    mode: str = "simple"
    scope: str = "all"
    depth: str = "auto"
    cancel_event: threading.Event | None = None
    model_override: str | None = None


@dataclass(frozen=True)
class _StreamPassConfig:
    tools: list[dict[str, object]] | None
    api_key: str
    model: str
    buffer_deltas: bool
    round_num: int
    reasoning_effort: str
    max_tokens: int
    temperature: float
    cancel_event: threading.Event | None = None


@dataclass
class _SessionState:
    ctx: ToolContext
    tools_used: list[str]
    seen_calls: set[str]
    steps: list[dict[str, object]]
    round_notes: list[dict[str, object]]
    tool_outputs: list[tuple[str, dict[str, object]]]
    last_widgets: list[dict[str, str]]
    messages: list[dict[str, object]]


def _openrouter_stream_request(
    messages: list[dict[str, object]],
    cfg: _StreamPassConfig,
) -> Iterator[dict[str, object]]:
    payload: dict[str, object] = {
        "model": cfg.model,
        "messages": messages,
        "max_tokens": cfg.max_tokens,
        "temperature": cfg.temperature,
        "stream": True,
    }
    if "deepseek" in cfg.model.lower() and cfg.reasoning_effort in ("low", "medium", "high"):
        payload["reasoning"] = {"effort": cfg.reasoning_effort}
    if cfg.tools:
        payload["tools"] = cfg.tools
        payload["tool_choice"] = "auto"

    req = urllib.request.Request(
        OPENROUTER_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {cfg.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Uruguay Claro",
        },
        method="POST",
    )
    try:
        resp = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")[:600]
        msg = f"OpenRouter HTTP {exc.code}: {body}"
        raise RuntimeError(msg) from exc

    with resp:
        for raw_line in resp:
            line = cast("bytes", raw_line).decode("utf-8", "replace").strip()
            if not line.startswith("data: "):
                continue
            data_str = line[6:].strip()
            if data_str == "[DONE]":
                break
            try:
                parsed = cast("object", json.loads(data_str))
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                yield cast("dict[str, object]", parsed)


def _merge_tool_call_delta(
    tc_map: dict[int, dict[str, object]], tc_delta: dict[str, object]
) -> None:
    raw_idx = tc_delta.get("index")
    idx = int(raw_idx) if isinstance(raw_idx, (int, float)) else 0
    entry = tc_map.setdefault(
        idx, {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}
    )
    if tc_delta.get("id"):
        entry["id"] = str(tc_delta["id"])
    fn_raw = tc_delta.get("function")
    if isinstance(fn_raw, dict):
        fn_d = cast("dict[str, object]", fn_raw)
        fn_e = cast("dict[str, str]", entry["function"])
        if fn_d.get("name"):
            fn_e["name"] += str(fn_d["name"])
        if fn_d.get("arguments"):
            fn_e["arguments"] += str(fn_d["arguments"])


def _flush_pending_content(
    piece: str, pending_buf: str, guard_len: int
) -> tuple[list[dict[str, object]], str, bool]:
    buf = pending_buf + piece
    pos = buf.find(FOLLOWUP_MARKER)
    if pos != -1:
        ev: list[dict[str, object]] = [{"type": "delta", "content": buf[:pos]}] if pos > 0 else []
        return ev, "", True
    if len(buf) > guard_len:
        return [{"type": "delta", "content": buf[:-guard_len]}], buf[-guard_len:], False
    return [], buf, False


def _extract_chunk_delta(
    chunk: dict[str, object],
    tc_map: dict[int, dict[str, object]],
) -> tuple[str | None, str]:
    used_model = str(chunk["model"]) if chunk.get("model") else None
    choices_raw = chunk.get("choices")
    if not isinstance(choices_raw, list) or not choices_raw:
        return used_model, ""
    delta_raw = cast("dict[str, object]", cast("list[object]", choices_raw)[0]).get("delta")
    delta = cast("dict[str, object]", delta_raw) if isinstance(delta_raw, dict) else {}
    tcs_raw = delta.get("tool_calls")
    if isinstance(tcs_raw, list):
        for tc_obj in cast("list[object]", tcs_raw):
            if isinstance(tc_obj, dict):
                _merge_tool_call_delta(tc_map, cast("dict[str, object]", tc_obj))
    piece = delta.get("content")
    return used_model, (piece if isinstance(piece, str) else "")


def _stream_prose_pass(
    messages: list[dict[str, object]],
    cfg: _StreamPassConfig,
) -> Iterator[tuple[str, object]]:
    tc_map: dict[int, dict[str, object]] = {}
    round_content = ""
    used_model: str | None = None
    guard_len = len(FOLLOWUP_MARKER) + 4
    pending_buf = ""
    hit_marker = False

    for chunk in _openrouter_stream_request(messages, cfg):
        if cfg.cancel_event is not None and cfg.cancel_event.is_set():
            break
        maybe_model, piece = _extract_chunk_delta(chunk, tc_map)
        if maybe_model:
            used_model = maybe_model
        if not piece:
            continue
        round_content += piece
        if not cfg.buffer_deltas and not hit_marker and not tc_map:
            events, pending_buf, hit_marker = _flush_pending_content(piece, pending_buf, guard_len)
            for ev in events:
                yield ("event", ev)

    if not cfg.buffer_deltas and not tc_map and pending_buf and not hit_marker:
        pos = pending_buf.find(FOLLOWUP_MARKER)
        tail = pending_buf[:pos] if pos != -1 else pending_buf
        if tail:
            yield ("event", {"type": "delta", "content": tail})

    yield ("result", (round_content, tc_map, used_model))


def _exec_timed(
    fn_name: str, parsed_args: dict[str, object], ctx: ToolContext
) -> tuple[dict[str, object], int]:
    ts = time.time()
    res = execute_tool(fn_name, parsed_args, ctx)
    return res, int((time.time() - ts) * 1000)


def _new_step(
    state: _SessionState, round_num: int, fn_name: str, args: dict[str, object]
) -> dict[str, object]:
    label, detail = describe_step(fn_name, args)
    step: dict[str, object] = {
        "id": f"step_{len(state.steps) + 1}",
        "tool": fn_name,
        "category": step_category(fn_name),
        "round": round_num,
        "label": label,
        "detail": detail,
        "status": "running",
        "summary": "",
        "duration_ms": 0,
        "findings": [],
    }
    state.steps.append(step)
    state.tools_used.append(fn_name)
    return step


def _emit_step_completion(
    state: _SessionState,
    step: dict[str, object],
    fn_name: str,
    res: dict[str, object],
    dur_ms: int,
) -> Iterator[dict[str, object]]:
    step["status"] = "error" if res.get("error") else "done"
    step["summary"] = summarize_tool_result(fn_name, res)
    step["duration_ms"] = dur_ms
    step["findings"] = extract_step_findings(fn_name, res)
    yield {"type": "step_done", "step": dict(step)}
    with state.ctx.cit_lock:
        yield {"type": "citations", "citations": list(state.ctx.citations)}
    state.tool_outputs.append((fn_name, res))
    cur_widgets = extract_answer_widgets(state.tool_outputs)
    if cur_widgets and cur_widgets != state.last_widgets:
        state.last_widgets = cur_widgets
        yield {"type": "widgets", "widgets": cur_widgets}


def _run_grounding_guard(
    state: _SessionState, scope_norm: str, message: str, round_num: int
) -> Iterator[dict[str, object]]:
    fb_name = _FALLBACK_TOOL_MAP.get(scope_norm, "explorar_fuentes_oficiales")
    fb_args: dict[str, object] = {"query": message.strip()}
    step = _new_step(state, round_num, fb_name, fb_args)
    with state.ctx.cit_lock:
        cits_n = len(state.ctx.citations)
    rn_obj: dict[str, object] = {
        "round": round_num,
        "text": describe_round_intent(round_num, [fb_name], cits_n),
    }
    state.round_notes.append(rn_obj)
    yield {"type": "round_note", **rn_obj}
    yield {"type": "step_start", "step": dict(step)}
    fb_res, fb_dur = _exec_timed(fb_name, fb_args, state.ctx)
    yield from _emit_step_completion(state, step, fb_name, fb_res, fb_dur)
    call_id = f"call_guard_{step['id']}"
    state.messages.append(
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": call_id,
                    "type": "function",
                    "function": {
                        "name": fb_name,
                        "arguments": json.dumps(fb_args, ensure_ascii=False),
                    },
                }
            ],
        }
    )
    state.messages.append(
        {
            "role": "tool",
            "tool_call_id": call_id,
            "name": fb_name,
            "content": json.dumps(fb_res, ensure_ascii=False)[:22000],
        }
    )


def _run_tool_batch(
    state: _SessionState,
    tool_calls: list[dict[str, object]],
    round_num: int,
) -> Iterator[dict[str, object]]:
    batch: list[tuple[dict[str, object], dict[str, object], str, dict[str, object]]] = []
    for tc in tool_calls:
        fn = cast("dict[str, object]", tc.get("function") or {})
        fn_name = str(fn.get("name") or "")
        raw_args = fn.get("arguments") or "{}"
        try:
            parsed_raw = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            parsed = cast("dict[str, object]", parsed_raw) if isinstance(parsed_raw, dict) else {}
        except json.JSONDecodeError:
            parsed = {}
        sig = f"{fn_name}:{json.dumps(parsed, sort_keys=True, ensure_ascii=False)}"
        if sig in state.seen_calls:
            state.messages.append(
                {
                    "role": "tool",
                    "tool_call_id": str(tc.get("id") or f"call_dup_{fn_name}"),
                    "name": fn_name,
                    "content": json.dumps({"ya_consultado": True}, ensure_ascii=False),
                }
            )
            continue
        state.seen_calls.add(sig)
        batch.append((tc, _new_step(state, round_num, fn_name, parsed), fn_name, parsed))

    if not batch:
        return
    with state.ctx.cit_lock:
        cits_n = len(state.ctx.citations)
    rn_obj: dict[str, object] = {
        "round": round_num,
        "text": describe_round_intent(round_num, [b[2] for b in batch], cits_n),
    }
    state.round_notes.append(rn_obj)
    yield {"type": "round_note", **rn_obj}
    for _tc, step, _fn, _args in batch:
        yield {"type": "step_start", "step": dict(step)}

    results_by_idx: dict[int, dict[str, object]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(4, len(batch)))) as pool:
        futs = {
            pool.submit(_exec_timed, fn, args, state.ctx): i
            for i, (_, _, fn, args) in enumerate(batch)
        }
        for fut in concurrent.futures.as_completed(futs):
            idx = futs[fut]
            _tc, step, fn_name, _args = batch[idx]
            try:
                res, dur_ms = fut.result()
            except (RuntimeError, ValueError, OSError) as exc:
                res_err: dict[str, object] = {"error": str(exc)}
                res, dur_ms = res_err, 0
            results_by_idx[idx] = res
            yield from _emit_step_completion(state, step, fn_name, res, dur_ms)

    for idx, (tc, step, fn_name, _args) in enumerate(batch):
        state.messages.append(
            {
                "role": "tool",
                "tool_call_id": str(tc.get("id") or f"call_{step['id']}"),
                "name": fn_name,
                "content": json.dumps(results_by_idx[idx], ensure_ascii=False)[:22000],
            }
        )


def _init_messages(
    message: str,
    history: list[dict[str, str]] | None,
    mode_norm: str,
    scope_norm: str,
    depth_used: str,
) -> list[dict[str, object]]:
    sys_txt = build_system_prompt(mode_norm, scope_norm)
    if depth_used == "rapido":
        sys_txt += "\n\nMODO RÁPIDO: resolvé en 1 ronda y respondé breve y con fuentes verificadas."
    if (
        history
        and is_conversational_followup(message, [cast("dict[str, object]", h) for h in history])
        and mode_norm != "detallado"
    ):
        sys_txt += "\n\nCONTEXTO DE CHARLA: contestá directo al hilo de la conversación."
    messages: list[dict[str, object]] = [{"role": "system", "content": sys_txt}]
    for turn in (history or [])[-8:]:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            messages.append({"role": role, "content": content})
    messages.append({"role": "user", "content": message.strip()})
    return messages


def _is_cancelled(opts: ChatOptions) -> bool:
    return opts.cancel_event is not None and opts.cancel_event.is_set()


def _run_llm_round(
    messages: list[dict[str, object]],
    cfg: _StreamPassConfig,
    fallback_model: str,
) -> Iterator[tuple[str, object]]:
    round_raw = ""
    tc_map: dict[int, dict[str, object]] = {}
    used_model = fallback_model
    for kind, payload in _stream_prose_pass(messages, cfg):
        if kind == "event":
            yield ("event", payload)
        else:
            round_raw, tc_map, maybe_model = cast(
                "tuple[str, dict[int, dict[str, object]], str | None]", payload
            )
            if maybe_model:
                used_model = maybe_model
    yield ("round_result", (round_raw, tc_map, used_model))


def _build_done_event(
    state: _SessionState,
    full_raw: str,
    meta: dict[str, object],
) -> dict[str, object]:
    clean_answer, followups = split_followups(full_raw)
    allowed_urls = {str(c["url"]) for c in state.ctx.citations if c.get("url")}
    clean_answer = sanitize_citations(
        clean_answer, len(state.ctx.citations), allowed_urls=allowed_urls
    )
    fallback_msg = "No pude redactar una respuesta completa con las fuentes recuperadas."
    return {
        "type": "done",
        "answer": clean_answer or fallback_msg,
        "citations": state.ctx.citations,
        "steps": state.steps,
        "round_notes": state.round_notes,
        "widgets": state.last_widgets,
        "followups": followups,
        "tools_used": state.tools_used,
        **meta,
    }


def _run_synthesis_pass(
    state: _SessionState,
    cfg: _StreamPassConfig,
    fallback_model: str,
) -> Iterator[tuple[str, object]]:
    synth_msgs: list[dict[str, object]] = [
        *state.messages,
        {"role": "user", "content": "Respondé ahora usando solo las citas disponibles."},
    ]
    yield from _run_llm_round(synth_msgs, cfg, fallback_model)


@dataclass(frozen=True)
class _LoopSettings:
    mode_norm: str
    scope_norm: str
    depth_used: str
    max_rounds: int
    effort: str
    max_toks: int
    target_model: str
    active_tools: list[dict[str, object]]
    api_key: str
    cancel_event: threading.Event | None


def _build_round_cfg(
    settings: _LoopSettings, round_num: int, *, should_guard: bool, synthesis: bool = False
) -> _StreamPassConfig:
    if synthesis:
        temp = 0.52 if settings.mode_norm == "simple" else 0.35
    elif should_guard:
        temp = 0.18
    else:
        temp = 0.48 if settings.mode_norm == "simple" else 0.32
    return _StreamPassConfig(
        tools=None if synthesis else settings.active_tools,
        api_key=settings.api_key,
        model=settings.target_model,
        buffer_deltas=should_guard and not synthesis,
        round_num=round_num,
        reasoning_effort=settings.effort,
        max_tokens=settings.max_toks,
        temperature=temp,
        cancel_event=settings.cancel_event,
    )


def _run_synthesis_events(
    state: _SessionState,
    settings: _LoopSettings,
    used_model: str,
) -> Iterator[tuple[str, object]]:
    synth_cfg = _build_round_cfg(
        settings, settings.max_rounds + 1, should_guard=False, synthesis=True
    )
    full_raw = ""
    for kind, payload in _run_synthesis_pass(state, synth_cfg, used_model):
        if kind == "event":
            yield ("event", payload)
        else:
            full_raw, _, used_model = cast("tuple[str, dict[int, dict[str, object]], str]", payload)
    yield ("synth_done", (full_raw, used_model))


@dataclass(frozen=True)
class _RoundOutcome:
    round_num: int
    should_guard: bool
    round_raw: str
    tc_map: dict[int, dict[str, object]]


def _run_tool_or_guard(
    state: _SessionState,
    settings: _LoopSettings,
    message: str,
    outcome: _RoundOutcome,
) -> Iterator[dict[str, object]]:
    if outcome.should_guard and not outcome.tc_map:
        yield from _run_grounding_guard(state, settings.scope_norm, message, outcome.round_num)
        return
    tool_calls = [outcome.tc_map[k] for k in sorted(outcome.tc_map)]
    state.messages.append(
        {"role": "assistant", "content": outcome.round_raw, "tool_calls": tool_calls}
    )
    yield from _run_tool_batch(state, tool_calls, outcome.round_num)


def _finalize_chat(
    state: _SessionState,
    settings: _LoopSettings,
    full_raw: str,
    used_model: str,
    t0: float,
) -> Iterator[dict[str, object]]:
    if not full_raw.strip() and not (
        settings.cancel_event is not None and settings.cancel_event.is_set()
    ):
        for kind, payload in _run_synthesis_events(state, settings, used_model):
            if kind == "event":
                yield cast("dict[str, object]", payload)
            else:
                full_raw, used_model = cast("tuple[str, str]", payload)
    if settings.cancel_event is not None and settings.cancel_event.is_set():
        return
    yield _build_done_event(
        state,
        full_raw,
        {
            "depth_used": settings.depth_used,
            "model": used_model,
            "mode": settings.mode_norm,
            "scope": settings.scope_norm,
            "elapsed_ms": int((time.time() - t0) * 1000),
        },
    )


def _execute_chat_loop(
    message: str,
    opts: ChatOptions,
    state: _SessionState,
    api_key: str,
) -> Iterator[dict[str, object]]:
    mode_norm = "detallado" if opts.mode.lower() == "detallado" else "simple"
    scope_norm = normalize_scope(opts.scope)
    depth_used = resolve_depth(message, opts.depth, mode_norm)
    settings = _LoopSettings(
        mode_norm=mode_norm,
        scope_norm=scope_norm,
        depth_used=depth_used,
        max_rounds=2 if depth_used == "rapido" else MAX_TOOL_ROUNDS,
        effort="low" if depth_used == "rapido" else "high",
        max_toks=4500 if depth_used == "rapido" else 12000,
        target_model=(opts.model_override or DEFAULT_MODEL).strip(),
        active_tools=tools_for_scope(scope_norm),
        api_key=api_key,
        cancel_event=opts.cancel_event,
    )
    t0 = time.time()
    used_model = settings.target_model
    full_raw = ""
    for round_idx in range(settings.max_rounds):
        if _is_cancelled(opts):
            return
        should_guard = (
            round_idx == 0
            and not state.tools_used
            and bool(settings.active_tools)
            and not is_greeting_or_meta(message)
        )
        cfg = _build_round_cfg(settings, round_idx + 1, should_guard=should_guard)
        round_raw = ""
        tc_map: dict[int, dict[str, object]] = {}
        for kind, payload in _run_llm_round(state.messages, cfg, used_model):
            if kind == "event":
                yield cast("dict[str, object]", payload)
            else:
                round_raw, tc_map, used_model = cast(
                    "tuple[str, dict[int, dict[str, object]], str]", payload
                )
        if _is_cancelled(opts):
            return
        if not tc_map and not should_guard:
            full_raw = round_raw
            break
        yield from _run_tool_or_guard(
            state,
            settings,
            message,
            _RoundOutcome(round_idx + 1, should_guard, round_raw, tc_map),
        )
    yield from _finalize_chat(state, settings, full_raw, used_model, t0)


def stream_rag_chat(
    message: str,
    options: ChatOptions | None = None,
) -> Iterator[dict[str, object]]:
    """Yield structured SSE event dicts for research steps, citations, and tokens."""
    api_key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        yield {"type": "error", "detail": "El asistente no está disponible en este momento."}
        return

    opts = options or ChatOptions()
    mode_norm = "detallado" if opts.mode.lower() == "detallado" else "simple"
    scope_norm = normalize_scope(opts.scope)
    depth_used = resolve_depth(message, opts.depth, mode_norm)
    state = _SessionState(
        ctx=ToolContext(
            citations=[],
            seen_citations={},
            cit_lock=threading.Lock(),
            web_budget={"used": 0, "max": 2},
            ocr_budget={"used": 0, "max": 3},
        ),
        tools_used=[],
        seen_calls=set(),
        steps=[],
        round_notes=[],
        tool_outputs=[],
        last_widgets=[],
        messages=_init_messages(message, opts.history, mode_norm, scope_norm, depth_used),
    )

    yield {"type": "phase", "round": 1, "text": "Analizando tu pregunta y planificando búsqueda…"}
    try:
        yield from _execute_chat_loop(message, opts, state, api_key)
    except (RuntimeError, urllib.error.URLError, TimeoutError, OSError) as exc:
        yield {"type": "error", "detail": str(exc)}


def run_rag_chat(message: str, options: ChatOptions | None = None) -> dict[str, object]:
    """Synchronous wrapper returning final grounded response dict."""
    final_payload: dict[str, object] | None = None
    error_detail: str | None = None
    for ev in stream_rag_chat(message, options):
        if ev.get("type") == "done":
            final_payload = {k: v for k, v in ev.items() if k != "type"}
        elif ev.get("type") == "error":
            error_detail = str(ev.get("detail") or "Error desconocido en RAG.")
    if error_detail:
        raise RuntimeError(error_detail)
    if final_payload is None:
        msg = "El asistente no devolvió una respuesta válida."
        raise RuntimeError(msg)
    return final_payload
