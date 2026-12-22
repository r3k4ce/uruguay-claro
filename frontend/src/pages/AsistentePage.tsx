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
import { StarterIcon } from "../components/NavIcons";
import type { PdfSummaryRequest } from "../components/pdfModalContext";
import {
  loadThreads,
  showToast,
  subscribeThreads,
  toggleWatchedTopic,
  upsertThread,
  type StoredThread,
} from "../lib/assistantStorage";
import { toggleThemeGlobal } from "../lib/theme";
import {
  applyChatEvent,
  createInitialTurn,
  LANDING_STARTERS,
  parseAssistantSearch,
  sleepAbortable,
  type ChatTurn,
} from "./asistente/chatState";
import { ComposerForm } from "./asistente/ComposerForm";
import type { SlashCommand } from "./asistente/slashCommands";
import { SourcesInspectorDrawer } from "./asistente/SourcesInspectorDrawer";
import { TurnCard } from "./asistente/TurnCard";
import { WatchedTopicsBox } from "./asistente/WatchedTopicsBox";

const POLL_INTERVAL_MS = 350;

function makeThreadId(): string {
  return `th_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
}

function makeTitle(question: string): string {
  const clean = question.replace(/\s+/g, " ").trim();
  return clean.length > 56 ? `${clean.slice(0, 56)}…` : clean;
}

function LandingStage({
  composer,
  lastThread,
  onSubmitQuery,
  onOpenThread,
  onNavigate,
}: {
  composer: React.ReactNode;
  lastThread: StoredThread | undefined;
  onSubmitQuery: (question: string) => void;
  onOpenThread: (id: string) => void;
  onNavigate: (to: string) => void;
}) {
  return (
    <div className="landing-stage">
      <div className="landing-header">
        <div className="hero-mark-mobile mobile-only-flex" aria-hidden="true">
          <BrandMark size={44} />
        </div>
        <h1 className="landing-title">¿Qué querés saber hoy?</h1>
      </div>

      <div className="desktop-composer-slot">{composer}</div>

      <div className="starter-rows desktop-only-flex">
        {LANDING_STARTERS.map((item) => (
          <button
            key={item.label}
            type="button"
            className="starter-row"
            onClick={() => onSubmitQuery(item.question)}
          >
            <StarterIcon kind={item.icon} />
            <span className="starter-row-text">{item.label}</span>
            <span className="starter-arrow" aria-hidden="true">
              →
            </span>
          </button>
        ))}
      </div>

      <div className="starter-chips mobile-only-flex">
        {LANDING_STARTERS.map((item) => (
          <button
            key={item.mobileLabel}
            type="button"
            className="starter-chip"
            onClick={() => onSubmitQuery(item.question)}
          >
            {item.mobileLabel}
          </button>
        ))}
      </div>

      {lastThread ? (
        <button
          type="button"
          className="continue-pill"
          id="continue-last-pill"
          onClick={() => onOpenThread(lastThread.id)}
        >
          <span>Retomar: {lastThread.title}</span>
          <span aria-hidden="true">→</span>
        </button>
      ) : null}

      <WatchedTopicsBox onAsk={onSubmitQuery} />

      <div className="landing-utility-links">
        <HubLink href="/semana" onNavigate={onNavigate} className="utility-link-btn">
          Esta semana en Uruguay
        </HubLink>
        <span className="utility-dot" aria-hidden="true">
          ·
        </span>
        <HubLink href="/calculadoras" onNavigate={onNavigate} className="utility-link-btn">
          Calculadoras ciudadanas
        </HubLink>
        <span className="utility-dot" aria-hidden="true">
          ·
        </span>
        <HubLink href="/fuentes" onNavigate={onNavigate} className="utility-link-btn">
          Fuentes al día
        </HubLink>
      </div>

      <p className="landing-footnote desktop-only-block">
        Información oficial verificable de Uruguay
      </p>
    </div>
  );
}

function makeHistoryPayload(turns: ChatTurn[]) {
  return turns.slice(-4).flatMap((t) => [
    { role: "user" as const, content: t.question },
    { role: "assistant" as const, content: t.answer },
  ]);
}

function ensureThreadId(ref: React.MutableRefObject<string | null>, setter: (id: string) => void): string {
  if (ref.current) {
    return ref.current;
  }
  const id = makeThreadId();
  ref.current = id;
  setter(id);
  return id;
}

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
  const [threadId, setThreadId] = useState<string | null>(null);
  const [threads, setThreads] = useState<StoredThread[]>(loadThreads);
  const [input, setInput] = useState("");
  const [scope, setScope] = useState<ChatScope>("all");
  const [depth, setDepth] = useState<ChatDepth>("auto");
  const [isStreaming, setIsStreaming] = useState(false);
  const [showScrollBottom, setShowScrollBottom] = useState(false);
  const [inspector, setInspector] = useState<{ turnId: string; focusIdx: number | null } | null>(
    null,
  );

  const turnsRef = useRef<ChatTurn[]>([]);
  const threadIdRef = useRef<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const activeJobRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const consumedSearchRef = useRef<string>("");

  useEffect(() => {
    turnsRef.current = turns;
  }, [turns]);
  useEffect(() => {
    threadIdRef.current = threadId;
  }, [threadId]);
  useEffect(() => subscribeThreads(() => setThreads(loadThreads())), []);

  const persistTurns = useCallback((id: string, nextTurns: ChatTurn[]): void => {
    const firstQ = nextTurns[0]?.question;
    if (!firstQ) {
      return;
    }
    upsertThread({
      id,
      title: makeTitle(firstQ),
      createdAt: Date.now(),
      updatedAt: Date.now(),
      turns: nextTurns,
    });
  }, []);

  const updateTurn = useCallback(
    (turnId: string, updater: (t: ChatTurn) => ChatTurn): void => {
      setTurns((prev) => {
        const next = prev.map((t) => (t.id === turnId ? updater(t) : t));
        const activeId = threadIdRef.current;
        if (activeId) {
          persistTurns(activeId, next);
        }
        return next;
      });
    },
    [persistTurns],
  );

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

  useEffect(() => () => abortRef.current?.abort(), []);

  const handleClear = useCallback((): void => {
    stopActiveJob();
    setTurns([]);
    setThreadId(null);
    setInspector(null);
  }, [stopActiveJob]);

  const openStoredThread = useCallback(
    (id: string): void => {
      const found = loadThreads().find((t) => t.id === id);
      if (!found) {
        return;
      }
      stopActiveJob();
      setThreadId(found.id);
      setTurns(found.turns);
      setInspector(null);
    },
    [stopActiveJob],
  );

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
      const nextMode: ChatMode = overrides?.mode ?? "simple";
      const history = makeHistoryPayload(turnsRef.current);
      const activeId = ensureThreadId(threadIdRef, setThreadId);
      const turnId = `q_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`;
      const initialTurn = createInitialTurn({
        id: turnId,
        question,
        mode: nextMode,
        scope: nextScope,
        depth,
      });
      setTurns((prev) => {
        const next = [...prev, initialTurn];
        persistTurns(activeId, next);
        return next;
      });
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
    [depth, handleJobError, persistTurns, runPolling, scope],
  );

  useEffect(() => {
    if (!search || consumedSearchRef.current === search) {
      return;
    }
    const params = new URLSearchParams(search);
    const thId = params.get("thread");
    const isNew = params.has("new");
    const parsed = parseAssistantSearch(search);
    if (!thId && !isNew && !parsed.q) {
      return;
    }
    consumedSearchRef.current = search;
    let active = true;
    void Promise.resolve().then(() => {
      if (!active) {
        return;
      }
      onReplaceUrl("/asistente");
      if (isNew) {
        handleClear();
        return;
      }
      if (thId) {
        openStoredThread(thId);
        return;
      }
      if (parsed.scope) {
        setScope(parsed.scope);
      }
      void submitQuery(parsed.q, { scope: parsed.scope, mode: parsed.mode });
    });
    return () => {
      active = false;
    };
  }, [search, handleClear, onReplaceUrl, openStoredThread, submitQuery]);

  function handleSlashCommand(cmd: SlashCommand, arg: string): void {
    const { action } = cmd;
    if (action.type === "scope") {
      setScope(action.scope);
      if (arg) {
        void submitQuery(arg, { scope: action.scope });
      }
      return;
    }
    if (action.type === "navigate") {
      onNavigate(action.href);
      return;
    }
    if (action.type === "new") {
      handleClear();
      return;
    }
    if (action.type === "theme") {
      toggleThemeGlobal();
      return;
    }
    if (arg) {
      const res = toggleWatchedTopic(arg);
      showToast(res.limitReached ? "Podés seguir hasta 6 temas a la vez" : `Siguiendo: ${arg}`);
    } else {
      showToast(`Escribí el tema después de /${cmd.cmd}`);
    }
  }

  function handleScroll(): void {
    const el = scrollRef.current;
    if (!el) {
      return;
    }
    setShowScrollBottom(el.scrollHeight - el.scrollTop - el.clientHeight > 180);
  }

  const lastThread = threads[0];
  const inspectorTurn = inspector ? turns.find((t) => t.id === inspector.turnId) ?? null : null;

  const composer = (
    <ComposerForm
      input={input}
      scope={scope}
      depth={depth}
      isLanding={turns.length === 0}
      isStreaming={isStreaming}
      onInputChange={setInput}
      onScopeChange={setScope}
      onDepthChange={setDepth}
      onSlashCommand={handleSlashCommand}
      onSubmit={() => void submitQuery(input)}
      onStop={stopActiveJob}
    />
  );

  return (
    <>
      <div className="assistant-scroll" ref={scrollRef} onScroll={handleScroll}>
        {turns.length === 0 ? (
          <LandingStage
            composer={composer}
            lastThread={lastThread}
            onSubmitQuery={(q) => void submitQuery(q)}
            onOpenThread={openStoredThread}
            onNavigate={onNavigate}
          />
        ) : (
          <div className="thread-stream">
            {turns.map((turn) => (
              <TurnCard
                key={turn.id}
                turn={turn}
                onNavigate={onNavigate}
                onFollowUp={(q) => void submitQuery(q)}
                onRewrite={(q, nextMode) => void submitQuery(q, { mode: nextMode })}
                onOpenInspector={(turnId, focusIdx) => setInspector({ turnId, focusIdx })}
              />
            ))}
          </div>
        )}
      </div>

      {turns.length > 0 ? (
        <>
          <button
            type="button"
            className="scroll-bottom-btn"
            id="btn-scroll-bottom"
            hidden={!showScrollBottom}
            aria-label="Ir al final"
            onClick={() =>
              scrollRef.current?.scrollTo({
                top: scrollRef.current.scrollHeight,
                behavior: "smooth",
              })
            }
          >
            ↓
          </button>
          <div className="composer-dock">
            <div className="composer-dock-inner">{composer}</div>
            <p className="composer-footnote">Información oficial verificable de Uruguay</p>
          </div>
        </>
      ) : null}

      <SourcesInspectorDrawer
        open={inspector !== null && inspectorTurn !== null}
        citations={inspectorTurn?.citations ?? []}
        focusIdx={inspector?.focusIdx ?? null}
        onClose={() => setInspector(null)}
        onFocusChange={(focusIdx) =>
          setInspector((prev) => (prev ? { ...prev, focusIdx } : null))
        }
        onAsk={(q) => void submitQuery(q)}
        onOpenPdfSummary={onOpenPdfSummary}
      />
    </>
  );
}
