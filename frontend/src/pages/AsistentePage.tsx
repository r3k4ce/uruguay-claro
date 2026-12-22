import { useCallback, useEffect, useRef, useState } from "react";
import {
  cancelChatJob,
  createChatJob,
  pollChatJob,
  type ChatDepth,
  type ChatMode,
  type ChatScope,
} from "../api/chat";
import { HubLink } from "../components/HubLink";
import type { PdfSummaryRequest } from "../components/pdfModalContext";
import { Breadcrumb, Notice, SectionCard } from "../components/ui";
import {
  applyChatEvent,
  createInitialTurn,
  parseAssistantSearch,
  sleepAbortable,
  STARTER_PROMPTS,
  type ChatTurn,
} from "./asistente/chatState";
import { ComposerForm } from "./asistente/ComposerForm";
import { TurnCard } from "./asistente/TurnCard";

const POLL_INTERVAL_MS = 350;

export function AsistentePage({
  search,
  onNavigate,
  onReplaceUrl,
  onOpenPdfSummary,
}: {
  search: string;
  onNavigate: (to: string) => void;
  onReplaceUrl: (to: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [input, setInput] = useState("");
  const [scope, setScope] = useState<ChatScope>("all");
  const [mode, setMode] = useState<ChatMode>("simple");
  const [depth, setDepth] = useState<ChatDepth>("auto");
  const [isStreaming, setIsStreaming] = useState(false);

  const turnsRef = useRef<ChatTurn[]>([]);
  const activeJobRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const consumedSearchRef = useRef<string>("");

  useEffect(() => {
    turnsRef.current = turns;
  }, [turns]);

  const updateTurn = useCallback((turnId: string, updater: (t: ChatTurn) => ChatTurn): void => {
    setTurns((prev) => prev.map((t) => (t.id === turnId ? updater(t) : t)));
  }, []);

  const stopActiveJob = useCallback((): void => {
    const jid = activeJobRef.current;
    activeJobRef.current = null;
    if (jid) {
      void cancelChatJob(jid).catch(() => {});
    }
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
  }, []);

  useEffect(() => {
    return () => {
      abortRef.current?.abort();
    };
  }, []);

  const runPolling = useCallback(
    async (turnId: string, jobId: string, signal: AbortSignal): Promise<void> => {
      let cursor = 0;
      while (!signal.aborted) {
        const polled = await pollChatJob(jobId, cursor, signal);
        cursor = polled.next_cursor;
        if (polled.events.length > 0) {
          updateTurn(turnId, (t) => polled.events.reduce(applyChatEvent, t));
        }
        if (polled.done || polled.cancelled) {
          updateTurn(turnId, (t) => ({ ...t, streaming: false, statusText: "" }));
          return;
        }
        await sleepAbortable(POLL_INTERVAL_MS, signal);
      }
    },
    [updateTurn],
  );

  const handleJobError = useCallback(
    (turnId: string, err: unknown, signal: AbortSignal): void => {
      if (signal.aborted) {
        return;
      }
      const message =
        err instanceof Error && err.message ? err.message : "No se pudo consultar al asistente.";
      updateTurn(turnId, (t) => ({ ...t, error: message, streaming: false, statusText: "" }));
    },
    [updateTurn],
  );

  const submitQuery = useCallback(
    async (rawQuestion: string, overrides?: { scope?: ChatScope; mode?: ChatMode }) => {
      const question = rawQuestion.trim();
      if (!question || activeJobRef.current) {
        return;
      }
      const nextScope = overrides?.scope ?? scope;
      const nextMode = overrides?.mode ?? mode;
      const history = turnsRef.current.slice(-4).flatMap((t) => [
        { role: "user" as const, content: t.question },
        { role: "assistant" as const, content: t.answer },
      ]);
      const turnId = `q_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      setTurns((prev) => [
        ...prev,
        createInitialTurn({ id: turnId, question, mode: nextMode, scope: nextScope, depth }),
      ]);
      setInput("");
      setIsStreaming(true);

      const controller = new AbortController();
      abortRef.current = controller;
      try {
        const { job_id: jobId } = await createChatJob({
          message: question,
          history,
          mode: nextMode,
          scope: nextScope,
          depth,
        });
        if (!controller.signal.aborted) {
          activeJobRef.current = jobId;
          await runPolling(turnId, jobId, controller.signal);
        }
      } catch (err: unknown) {
        handleJobError(turnId, err, controller.signal);
      } finally {
        if (abortRef.current === controller) {
          activeJobRef.current = null;
          abortRef.current = null;
          setIsStreaming(false);
        }
      }
    },
    [depth, handleJobError, mode, runPolling, scope],
  );

  useEffect(() => {
    if (!search || consumedSearchRef.current === search) {
      return;
    }
    const parsed = parseAssistantSearch(search);
    if (!parsed.q) {
      return;
    }
    consumedSearchRef.current = search;
    let active = true;
    void Promise.resolve().then(() => {
      if (!active) {
        return;
      }
      if (parsed.scope) {
        setScope(parsed.scope);
      }
      if (parsed.mode) {
        setMode(parsed.mode);
      }
      onReplaceUrl("/asistente");
      void submitQuery(parsed.q, { scope: parsed.scope, mode: parsed.mode });
    });
    return () => {
      active = false;
    };
  }, [search, onReplaceUrl, submitQuery]);

  function handleClear(): void {
    stopActiveJob();
    setTurns([]);
  }

  return (
    <div className="space-y-6">
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Asistente IA" }]}
        onNavigate={onNavigate}
      />

      <header className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Asistente IA</h1>
          <p className="mt-1 max-w-3xl text-sm text-slate-600">
            Capa opcional para redactar explicaciones con citas oficiales sobre normativa, trámites
            o fichas del Hub. Para cifras exactas y cruces verificables, usá siempre el{" "}
            <HubLink href="/" onNavigate={onNavigate} className="text-cyan-800 hover:underline">
              Hub Determinista
            </HubLink>
            .
          </p>
        </div>
        {turns.length > 0 ? (
          <button
            type="button"
            onClick={handleClear}
            className="rounded-full border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Nueva conversación
          </button>
        ) : null}
      </header>

      <ComposerForm
        input={input}
        scope={scope}
        mode={mode}
        depth={depth}
        isStreaming={isStreaming}
        onInputChange={setInput}
        onScopeChange={setScope}
        onModeChange={setMode}
        onDepthChange={setDepth}
        onSubmit={() => void submitQuery(input)}
        onStop={stopActiveJob}
      />

      {turns.length === 0 ? (
        <SectionCard title="Preguntas sugeridas">
          <div className="grid gap-2 sm:grid-cols-2">
            {STARTER_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => void submitQuery(prompt)}
                className="rounded-xl border border-slate-200 bg-slate-50/70 p-3 text-left text-xs font-medium text-slate-800 transition-colors hover:border-cyan-300 hover:bg-cyan-50/50"
              >
                {prompt}
              </button>
            ))}
          </div>
          <div className="mt-4">
            <Notice>
              Las respuestas de IA pueden resumir documentos públicos, pero no reemplazan las
              fuentes oficiales ni los registros deterministas del Estado.
            </Notice>
          </div>
        </SectionCard>
      ) : (
        <div className="space-y-4">
          {turns.map((turn) => (
            <TurnCard
              key={turn.id}
              turn={turn}
              onNavigate={onNavigate}
              onFollowUp={(q) => void submitQuery(q)}
              onOpenPdfSummary={onOpenPdfSummary}
            />
          ))}
        </div>
      )}
    </div>
  );
}
