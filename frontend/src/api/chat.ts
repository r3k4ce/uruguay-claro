import { ApiError } from "./client";

export type ChatMode = "simple" | "detallado";
export type ChatDepth = "auto" | "rapido" | "fondo";
export type ChatScope =
  | "all"
  | "leyes"
  | "tramites"
  | "presupuesto"
  | "economia"
  | "salud"
  | "compras"
  | "empleo"
  | "jurisprudencia"
  | "jutep"
  | "parlamento"
  | "catalogo"
  | "web";

export interface ChatHistoryMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatJobRequest {
  message: string;
  history: ChatHistoryMessage[];
  mode: ChatMode;
  scope: ChatScope;
  depth: ChatDepth;
}

export interface ChatCitation {
  index: number;
  title: string;
  url: string;
  tipo?: string;
  snippet?: string;
  extracto?: string;
  subtitulo?: string;
}

export interface ChatStep {
  id?: string;
  tool?: string;
  label?: string;
  detail?: string;
  category?: string;
  status?: string;
  summary?: string;
}

export interface ChatWidget {
  label: string;
  value: string;
  sub?: string;
  tone?: string;
  view?: string;
}

export interface ChatRoundNote {
  round?: number;
  text?: string;
  note?: string;
}

export type ChatEvent =
  | { type: "phase"; round?: number; text?: string }
  | { type: "step_start"; step: ChatStep }
  | { type: "step_done"; step: ChatStep }
  | { type: "round_note"; round?: number; text?: string; note?: string }
  | { type: "citations"; citations: ChatCitation[] }
  | { type: "widgets"; widgets: ChatWidget[] }
  | { type: "delta"; content?: string; text?: string }
  | {
      type: "done";
      answer?: string;
      citations?: ChatCitation[];
      steps?: ChatStep[];
      round_notes?: ChatRoundNote[];
      widgets?: ChatWidget[];
      followups?: string[];
      elapsed_ms?: number;
      model?: string;
    }
  | { type: "error"; detail?: string };

export interface ChatPollResponse {
  job_id: string;
  events: ChatEvent[];
  next_cursor: number;
  done: boolean;
  cancelled: boolean;
}

const VIEW_TO_HREF: Readonly<Record<string, string>> = {
  calculadoras: "/calculadoras",
  presupuesto: "/presupuesto",
  parlamento: "/parlamento",
  semana: "/semana",
  economia: "/semana",
  leyes: "/leyes",
  digesto: "/digesto",
  servicios: "/servicios",
  jutep: "/jutep",
  organismos: "/organismos",
  proveedores: "/proveedores",
  personas: "/personas",
  control: "/control",
  consumidor: "/consumidor",
  salarios: "/salarios",
  jurisprudencia: "/jurisprudencia",
  catalogo: "/catalogo",
  escritos: "/escritos",
  fuentes: "/fuentes",
  asistente: "/asistente",
};

async function readErrorDetail(res: Response, fallback: string): Promise<string> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
  } catch {
    // Non-JSON error response falls through to generic fallback.
  }
  return `${fallback} (HTTP ${res.status})`;
}

async function fetchJsonStrict<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    throw new ApiError(await readErrorDetail(res, "Error en la consulta"), res.status);
  }
  return (await res.json()) as T;
}

export function createChatJob(req: ChatJobRequest): Promise<{ job_id: string }> {
  return fetchJsonStrict<{ job_id: string }>("/api/chat/jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
}

export function pollChatJob(
  jobId: string,
  cursor: number,
  signal?: AbortSignal,
): Promise<ChatPollResponse> {
  const url = `/api/chat/jobs/${encodeURIComponent(jobId)}?cursor=${cursor}`;
  return fetchJsonStrict<ChatPollResponse>(url, { signal });
}

export function cancelChatJob(jobId: string): Promise<{ status: string }> {
  const url = `/api/chat/jobs/${encodeURIComponent(jobId)}/cancel`;
  return fetchJsonStrict<{ status: string }>(url, { method: "POST" });
}

export async function fetchTtsAudio(text: string, voice = "Charon"): Promise<Blob> {
  const res = await fetch("/api/tts", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, voice }),
  });
  if (!res.ok) {
    throw new ApiError(
      await readErrorDetail(res, "El audio no está disponible en este momento"),
      res.status,
    );
  }
  return res.blob();
}

export function widgetViewToHref(view?: string): string | null {
  if (!view) {
    return null;
  }
  return VIEW_TO_HREF[view.trim().toLowerCase()] ?? null;
}
