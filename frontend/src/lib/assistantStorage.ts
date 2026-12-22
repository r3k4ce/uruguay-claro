import type { ChatTurn } from "../pages/asistente/chatState";

export const STORAGE_THREADS_KEY = "uc_threads_v2";
export const STORAGE_WATCHED_KEY = "uc_watched_topics";
const MAX_THREADS = 25;
const MAX_WATCHED_TOPICS = 6;

export interface StoredThread {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  turns: ChatTurn[];
}

const ES_STOPWORDS = new Set([
  "para", "como", "esta", "este", "estos", "estas", "sobre", "entre", "desde", "hasta",
  "pero", "porque", "cuando", "donde", "quien", "cual", "tiene", "tienen", "puede",
  "pueden", "hacer", "hace", "todo", "toda", "todos", "todas", "solo", "también",
  "tambien", "según", "segun", "ante", "bajo", "contra", "hacia", "mediante",
  "durante", "sin", "con", "los", "las", "una", "uno", "unos", "unas", "del", "por",
  "que", "sus", "más", "mas", "muy", "cada", "otro", "otra", "otros", "otras",
  "son", "fue", "fueron", "era", "sean", "está", "están", "hay", "eso", "esa",
]);

const TOPIC_FILLER = new Set([
  "como", "cual", "cuanto", "cuales", "donde", "quiero", "saber", "explicame",
  "mostrame", "dame", "hola", "uruguay", "estado", "publico", "publica",
  "2025", "2026", "vale", "cuesta", "sale", "hoy", "ayer", "pasa", "paso",
  "puedo", "tengo", "sirve", "funciona", "esta", "estan", "que", "quien",
]);

const threadListeners = new Set<() => void>();
const watchedListeners = new Set<() => void>();
const toastListeners = new Set<(message: string) => void>();

export function stripAccents(value: string): string {
  return value.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function emit(listeners: Set<() => void>): void {
  for (const listener of listeners) {
    listener();
  }
}

export function subscribeThreads(listener: () => void): () => void {
  threadListeners.add(listener);
  return () => {
    threadListeners.delete(listener);
  };
}

export function subscribeWatchedTopics(listener: () => void): () => void {
  watchedListeners.add(listener);
  return () => {
    watchedListeners.delete(listener);
  };
}

export function subscribeToast(listener: (message: string) => void): () => void {
  toastListeners.add(listener);
  return () => {
    toastListeners.delete(listener);
  };
}

export function showToast(message: string): void {
  for (const listener of toastListeners) {
    listener(message);
  }
}

function sanitizeThread(raw: unknown): StoredThread | null {
  if (!raw || typeof raw !== "object") {
    return null;
  }
  const rec = raw as Partial<StoredThread>;
  if (typeof rec.id !== "string" || typeof rec.title !== "string") {
    return null;
  }
  const turns = Array.isArray(rec.turns)
    ? rec.turns.map((turn) => ({ ...turn, streaming: false }))
    : [];
  return {
    id: rec.id,
    title: rec.title,
    createdAt: typeof rec.createdAt === "number" ? rec.createdAt : Date.now(),
    updatedAt: typeof rec.updatedAt === "number" ? rec.updatedAt : Date.now(),
    turns,
  };
}

export function loadThreads(): StoredThread[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_THREADS_KEY);
    if (!raw) {
      return [];
    }
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .map(sanitizeThread)
      .filter((t): t is StoredThread => t !== null)
      .slice(0, MAX_THREADS);
  } catch {
    return [];
  }
}

function saveThreads(threads: StoredThread[]): void {
  try {
    window.localStorage.setItem(
      STORAGE_THREADS_KEY,
      JSON.stringify(threads.slice(0, MAX_THREADS)),
    );
  } catch {
    // Ignore storage quota/privacy restrictions.
  }
  emit(threadListeners);
}

export function upsertThread(thread: StoredThread): StoredThread[] {
  const sanitized: StoredThread = {
    ...thread,
    turns: thread.turns.map((turn) => ({ ...turn, streaming: false })),
  };
  const rest = loadThreads().filter((item) => item.id !== sanitized.id);
  const next = [sanitized, ...rest].slice(0, MAX_THREADS);
  saveThreads(next);
  return next;
}

export function deleteThread(id: string): StoredThread[] {
  const next = loadThreads().filter((item) => item.id !== id);
  saveThreads(next);
  return next;
}

export function loadWatchedTopics(): string[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_WATCHED_KEY);
    if (!raw) {
      return [];
    }
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .filter((t): t is string => typeof t === "string" && t.trim().length >= 2)
      .slice(0, MAX_WATCHED_TOPICS);
  } catch {
    return [];
  }
}

export function saveWatchedTopics(topics: string[]): void {
  const capped = topics
    .map((t) => t.trim().slice(0, 80))
    .filter((t) => t.length >= 2)
    .slice(0, MAX_WATCHED_TOPICS);
  try {
    window.localStorage.setItem(STORAGE_WATCHED_KEY, JSON.stringify(capped));
  } catch {
    // Ignore storage quota/privacy restrictions.
  }
  emit(watchedListeners);
}

export function extractTopicFromQuestion(question: string): string {
  const clean = question
    .replace(/[¿?¡!.,;:()"]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  const words = clean.split(" ").filter((word) => {
    const norm = stripAccents(word);
    return norm.length >= 3 && !ES_STOPWORDS.has(norm) && !TOPIC_FILLER.has(norm);
  });
  return words.slice(0, 3).join(" ") || clean.slice(0, 28);
}

export function isTopicWatched(topic: string, topics?: string[]): boolean {
  const norm = stripAccents(topic);
  const list = topics ?? loadWatchedTopics();
  return list.some((t) => stripAccents(t) === norm);
}

export function toggleWatchedTopic(topic: string): {
  topics: string[];
  added: boolean;
  limitReached: boolean;
} {
  const clean = topic.trim().slice(0, 80);
  const current = loadWatchedTopics();
  if (clean.length < 2) {
    return { topics: current, added: false, limitReached: false };
  }
  const norm = stripAccents(clean);
  const idx = current.findIndex((t) => stripAccents(t) === norm);
  if (idx !== -1) {
    const next = current.filter((_, i) => i !== idx);
    saveWatchedTopics(next);
    return { topics: next, added: false, limitReached: false };
  }
  if (current.length >= MAX_WATCHED_TOPICS) {
    return { topics: current, added: false, limitReached: true };
  }
  const next = [clean, ...current];
  saveWatchedTopics(next);
  return { topics: next, added: true, limitReached: false };
}
