import { afterEach, expect, test, vi } from "vitest";
import { ApiError } from "./client";
import {
  cancelChatJob,
  createChatJob,
  fetchTtsAudio,
  pollChatJob,
  widgetViewToHref,
} from "./chat";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("createChatJob, pollChatJob, and cancelChatJob call expected endpoints and propagate errors", async () => {
  const calls: Array<{ url: string; method: string }> = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, method: init?.method ?? "GET" });
      if (url === "/api/chat/jobs") {
        return { ok: true, status: 200, json: async () => ({ job_id: "job/1" }) };
      }
      if (url.startsWith("/api/chat/jobs/job%2F1?cursor=2")) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            job_id: "job/1",
            events: [{ type: "delta", content: "Hola" }],
            next_cursor: 3,
            done: false,
            cancelled: false,
          }),
        };
      }
      if (url === "/api/chat/jobs/job%2F1/cancel") {
        return { ok: true, status: 200, json: async () => ({ status: "ok" }) };
      }
      return { ok: false, status: 404, json: async () => ({ detail: "Consulta expirada" }) };
    }) as unknown as typeof fetch,
  );

  const created = await createChatJob({
    message: "Hola",
    history: [],
    mode: "simple",
    scope: "all",
    depth: "auto",
  });
  expect(created.job_id).toBe("job/1");

  const polled = await pollChatJob("job/1", 2);
  expect(polled.next_cursor).toBe(3);

  const cancelled = await cancelChatJob("job/1");
  expect(cancelled.status).toBe("ok");

  await expect(pollChatJob("missing", 0)).rejects.toMatchObject({
    name: "ApiError",
    status: 404,
    message: "Consulta expirada",
  });
  expect(calls).toEqual([
    { url: "/api/chat/jobs", method: "POST" },
    { url: "/api/chat/jobs/job%2F1?cursor=2", method: "GET" },
    { url: "/api/chat/jobs/job%2F1/cancel", method: "POST" },
    { url: "/api/chat/jobs/missing?cursor=0", method: "GET" },
  ]);
});

test("fetchTtsAudio returns WAV blob and raises ApiError on 503", async () => {
  const wavBlob = new Blob(["RIFF"], { type: "audio/wav" });
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: true,
      status: 200,
      blob: async () => wavBlob,
    })) as unknown as typeof fetch,
  );
  const blob = await fetchTtsAudio("Hola Uruguay", "Charon");
  expect(blob).toBe(wavBlob);

  vi.stubGlobal(
    "fetch",
    vi.fn(async () => ({
      ok: false,
      status: 503,
      json: async () => ({ detail: "Audio no disponible" }),
    })) as unknown as typeof fetch,
  );
  await expect(fetchTtsAudio("Hola")).rejects.toBeInstanceOf(ApiError);
  await expect(fetchTtsAudio("Hola")).rejects.toMatchObject({
    status: 503,
    message: "Audio no disponible",
  });
});

test("widgetViewToHref maps known view slugs and rejects unknown ones", () => {
  expect(widgetViewToHref("calculadoras")).toBe("/calculadoras");
  expect(widgetViewToHref("economia")).toBe("/semana");
  expect(widgetViewToHref("jutep")).toBe("/jutep");
  expect(widgetViewToHref("organismos")).toBe("/organismos");
  expect(widgetViewToHref("desconocida")).toBeNull();
  expect(widgetViewToHref(undefined)).toBeNull();
});
