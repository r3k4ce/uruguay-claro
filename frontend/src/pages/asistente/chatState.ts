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

export interface LandingStarter {
  icon: "scales" | "bars" | "building";
  label: string;
  mobileLabel: string;
  question: string;
}

export const LANDING_STARTERS: ReadonlyArray<LandingStarter> = [
  {
    icon: "scales",
    label: "Por qué el Estado puede gastar igual ante observaciones del TCR",
    mobileLabel: "Límites del TCR",
    question:
      "¿Por qué un organismo público puede gastar igual si el Tribunal de Cuentas observa el gasto?",
  },
  {
    icon: "bars",
    label: "Radiografía de compras directas y pedidos sin respuesta",
    mobileLabel: "Compras y control",
    question:
      "Mostrame la radiografía de compras directas vs. licitaciones 2026 y qué organismos tienen más pedidos de informes sin responder",
  },
  {
    icon: "building",
    label: "Incentivos de partidos, listas y cargos de confianza",
    mobileLabel: "Incentivos políticos",
    question:
      "¿Cómo funcionan las listas bloqueadas, el financiamiento estatal de partidos y los cargos de particular confianza en Uruguay?",
  },
];

export const DEPTH_OPTIONS: ReadonlyArray<{ value: ChatDepth; label: string }> = [
  { value: "auto", label: "Auto" },
  { value: "rapido", label: "Rápido" },
  { value: "fondo", label: "A fondo" },
];

export function scopeLabel(scope: ChatScope): string {
  return CHAT_SCOPES.find((item) => item.value === scope)?.label ?? "Todas las fuentes";
}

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
