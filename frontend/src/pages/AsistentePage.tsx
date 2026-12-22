import { useCallback, useEffect, useRef, useState } from "react";
import {
  cancelChatJob,
  createChatJob,
  pollChatJob,
  type ChatDepth,
  type ChatMode,
  type ChatScope,
} from "../api/chat";
import { BrandMark } from "../components/BrandMark";
import { HubLink } from "../components/HubLink";
import type { PdfSummaryRequest } from "../components/pdfModalContext";
import { Breadcrumb, Notice } from "../components/ui";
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
    <>
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Asistente IA" }]}
        onNavigate={onNavigate}
      />

      {turns.length === 0 ? (
        <div className="landing-stage" style={{ minHeight: "auto", padding: "18px 0 36px" }}>
          <div className="landing-header" style={{ textAlign: "center", marginBottom: 20 }}>
            <div style={{ display: "inline-flex", color: "var(--accent)", marginBottom: 8 }}>
              <BrandMark size={38} />
            </div>
            <h1 className="landing-title">¿Qué querés saber hoy?</h1>
            <p className="hub-subtitle" style={{ marginBottom: 0 }}>
              Capa opcional de Asistente IA con citas oficiales. Para cifras exactas y cruces
              verificables, usá el{" "}
              <HubLink href="/" onNavigate={onNavigate}>
                Hub Determinista
              </HubLink>
              .
            </p>
          </div>

          <div className="uc-composer-wrap">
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
          </div>

          <div className="uc-composer-wrap" style={{ marginTop: 18 }}>
            <div className="hub-kpi-label" style={{ marginBottom: 6 }}>
              Preguntas sugeridas
            </div>
            <div className="starter-rows">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void submitQuery(prompt)}
                  className="starter-row"
                >
                  <span className="starter-row-text">{prompt}</span>
                  <span className="starter-arrow" aria-hidden="true">
                    →
                  </span>
                </button>
              ))}
            </div>
          </div>

          <div className="uc-composer-wrap" style={{ marginTop: 18 }}>
            <Notice>
              Las respuestas de IA pueden resumir documentos públicos, pero no reemplazan las
              fuentes oficiales ni los registros deterministas del Estado.
            </Notice>
          </div>
        </div>
      ) : (
        <div className="uc-thread-wrap uc-inline-stack">
          <div className="hub-profile-head" style={{ marginBottom: 0 }}>
            <div>
              <h1 className="hub-profile-title">Asistente IA</h1>
            </div>
            <button type="button" onClick={handleClear} className="hub-chip">
              Nueva conversación
            </button>
          </div>

          <div className="thread-stream uc-inline-stack">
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
        </div>
      )}
    </>
  );
}
