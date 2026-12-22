import type {
  ChatCitation,
  ChatDepth,
  ChatEvent,
  ChatMode,
  ChatRoundNote,
  ChatScope,
  ChatStep,
  ChatWidget,
} from "../../api/chat";

export const CHAT_SCOPES: ReadonlyArray<{ value: ChatScope; label: string }> = [
  { value: "all", label: "Todas las fuentes" },
  { value: "leyes", label: "Leyes" },
  { value: "tramites", label: "Trámites" },
  { value: "presupuesto", label: "Presupuesto" },
  { value: "economia", label: "Economía (BCU / INE)" },
  { value: "salud", label: "Salud (Mutualistas)" },
  { value: "compras", label: "Compras del Estado" },
  { value: "empleo", label: "Empleo público" },
  { value: "jurisprudencia", label: "Jurisprudencia" },
  { value: "jutep", label: "Declaraciones (JUTEP)" },
  { value: "parlamento", label: "Parlamento" },
  { value: "catalogo", label: "Datos abiertos" },
  { value: "web", label: "Búsqueda web" },
];

const SCOPE_SET: ReadonlySet<string> = new Set(CHAT_SCOPES.map((s) => s.value));

export const STARTER_PROMPTS: ReadonlyArray<string> = [
  "¿Cómo funciona el control del Tribunal de Cuentas cuando el Estado insiste en un gasto?",
  "Explicame cómo se calcula el IRPF sobre un sueldo nominal en Uruguay.",
  "¿Qué diferencias hay entre una licitación pública y una compra directa por excepción?",
  "¿Cómo presento un pedido de acceso a la información pública (Ley 18.381)?",
];

export interface ChatTurn {
  id: string;
  question: string;
  mode: ChatMode;
  scope: ChatScope;
  depth: ChatDepth;
  answer: string;
  statusText: string;
  steps: ChatStep[];
  roundNotes: ChatRoundNote[];
  citations: ChatCitation[];
  widgets: ChatWidget[];
  followups: string[];
  streaming: boolean;
  error: string;
  elapsedMs: number;
  model: string;
}

export function createInitialTurn(params: {
  id: string;
  question: string;
  mode: ChatMode;
  scope: ChatScope;
  depth: ChatDepth;
}): ChatTurn {
  return {
    id: params.id,
    question: params.question,
    mode: params.mode,
    scope: params.scope,
    depth: params.depth,
    answer: "",
    statusText: "Analizando tu pregunta y planificando búsqueda…",
    steps: [],
    roundNotes: [],
    citations: [],
    widgets: [],
    followups: [],
    streaming: true,
    error: "",
    elapsedMs: 0,
    model: "",
  };
}

function mergeStep(steps: ChatStep[], incoming: ChatStep, status: string): ChatStep[] {
  const key = incoming.id ?? incoming.label ?? "";
  if (!key) {
    return [...steps, { ...incoming, status }];
  }
  const idx = steps.findIndex((s) => (s.id ?? s.label ?? "") === key);
  if (idx === -1) {
    return [...steps, { ...incoming, status }];
  }
  const next = [...steps];
  next[idx] = { ...next[idx], ...incoming, status };
  return next;
}

function applyDoneEvent(turn: ChatTurn, ev: Extract<ChatEvent, { type: "done" }>): ChatTurn {
  return {
    ...turn,
    answer: ev.answer ?? turn.answer,
    citations: ev.citations ?? turn.citations,
    steps: ev.steps ?? turn.steps,
    roundNotes: ev.round_notes ?? turn.roundNotes,
    widgets: ev.widgets ?? turn.widgets,
    followups: ev.followups ?? turn.followups,
    elapsedMs: ev.elapsed_ms ?? turn.elapsedMs,
    model: ev.model ?? turn.model,
    statusText: "",
    streaming: false,
  };
}

function applyStreamEvent(turn: ChatTurn, ev: ChatEvent): ChatTurn {
  if (ev.type === "phase") {
    return { ...turn, statusText: ev.text ?? turn.statusText };
  }
  if (ev.type === "step_start") {
    return { ...turn, steps: mergeStep(turn.steps, ev.step, "running") };
  }
  if (ev.type === "step_done") {
    return { ...turn, steps: mergeStep(turn.steps, ev.step, "done") };
  }
  if (ev.type === "round_note") {
    return {
      ...turn,
      roundNotes: [...turn.roundNotes, { round: ev.round, text: ev.text, note: ev.note }],
    };
  }
  if (ev.type === "citations") {
    return { ...turn, citations: ev.citations };
  }
  if (ev.type === "widgets") {
    return { ...turn, widgets: ev.widgets };
  }
  return turn;
}

export function applyChatEvent(turn: ChatTurn, ev: ChatEvent): ChatTurn {
  if (ev.type === "delta") {
    return { ...turn, answer: `${turn.answer}${ev.content ?? ev.text ?? ""}` };
  }
  if (ev.type === "done") {
    return applyDoneEvent(turn, ev);
  }
  if (ev.type === "error") {
    return {
      ...turn,
      error: ev.detail ?? "No se pudo completar la consulta.",
      statusText: "",
      streaming: false,
    };
  }
  return applyStreamEvent(turn, ev);
}

export function parseAssistantSearch(search: string): {
  q: string;
  scope?: ChatScope;
  mode?: ChatMode;
} {
  const params = new URLSearchParams(search);
  const q = (params.get("q") ?? "").trim();
  const rawScope = (params.get("scope") ?? "").trim();
  const rawMode = (params.get("mode") ?? "").trim();
  return {
    q,
    scope: SCOPE_SET.has(rawScope) ? (rawScope as ChatScope) : undefined,
    mode: rawMode === "detallado" || rawMode === "simple" ? rawMode : undefined,
  };
}

export function sleepAbortable(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve) => {
    if (signal.aborted) {
      resolve();
      return;
    }
    const onAbort = (): void => {
      clearTimeout(tid);
      resolve();
    };
    const tid = setTimeout(() => {
      signal.removeEventListener("abort", onAbort);
      resolve();
    }, ms);
    signal.addEventListener("abort", onAbort, { once: true });
  });
}
