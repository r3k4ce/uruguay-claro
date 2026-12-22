import { afterEach, expect, test, vi } from "vitest";
import {
  deleteThread,
  extractTopicFromQuestion,
  loadThreads,
  loadWatchedTopics,
  saveWatchedTopics,
  showToast,
  subscribeThreads,
  subscribeToast,
  subscribeWatchedTopics,
  toggleWatchedTopic,
  upsertThread,
} from "./assistantStorage";
import { createInitialTurn } from "../pages/asistente/chatState";

afterEach(() => {
  window.localStorage.clear();
});

test("persists, sanitizes, reorders, caps, and deletes assistant threads", () => {
  const onChange = vi.fn();
  const unsub = subscribeThreads(onChange);

  const turn = createInitialTurn({
    id: "t1",
    question: "¿Qué es el IRPF?",
    mode: "simple",
    scope: "all",
    depth: "auto",
  });
  upsertThread({
    id: "th1",
    title: "IRPF",
    createdAt: 1,
    updatedAt: 10,
    turns: [turn],
  });
  expect(onChange).toHaveBeenCalledTimes(1);

  const loaded = loadThreads();
  expect(loaded).toHaveLength(1);
  expect(loaded[0]?.turns[0]?.streaming).toBe(false);

  for (let i = 2; i <= 27; i += 1) {
    upsertThread({
      id: `th${i}`,
      title: `Tema ${i}`,
      createdAt: i,
      updatedAt: i * 10,
      turns: [],
    });
  }
  expect(loadThreads()).toHaveLength(25);
  expect(loadThreads()[0]?.id).toBe("th27");

  deleteThread("th27");
  expect(loadThreads()[0]?.id).toBe("th26");
  unsub();
});

test("manages watched topics with accent-insensitive dedup and 6-topic limit", () => {
  const onChange = vi.fn();
  const unsub = subscribeWatchedTopics(onChange);

  expect(toggleWatchedTopic("a").added).toBe(false);
  expect(toggleWatchedTopic("Salud pública")).toEqual({
    topics: ["Salud pública"],
    added: true,
    limitReached: false,
  });
  expect(toggleWatchedTopic("salud publica")).toEqual({
    topics: [],
    added: false,
    limitReached: false,
  });

  saveWatchedTopics(["T1", "T2", "T3", "T4", "T5", "T6", "T7"]);
  expect(loadWatchedTopics()).toHaveLength(6);
  const blocked = toggleWatchedTopic("Nuevo tema");
  expect(blocked.limitReached).toBe(true);
  expect(blocked.added).toBe(false);
  expect(onChange).toHaveBeenCalled();

  expect(extractTopicFromQuestion("¿Cómo funciona el alquiler en Uruguay 2026?")).toBe("alquiler");
  unsub();
});

test("publishes toast messages to subscribers", () => {
  const listener = vi.fn();
  const unsub = subscribeToast(listener);
  showToast("Cita copiada");
  expect(listener).toHaveBeenCalledWith("Cita copiada");
  unsub();
});
