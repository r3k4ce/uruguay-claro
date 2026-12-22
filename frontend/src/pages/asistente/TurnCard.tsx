import { useEffect, useRef, useState } from "react";
import {
  fetchTtsAudio,
  widgetViewToHref,
  type ChatCitation,
  type ChatMode,
} from "../../api/chat";
import { HubLink } from "../../components/HubLink";
import {
  BookmarkIcon,
  CopyIcon,
  DownloadIcon,
  PencilIcon,
  PrintIcon,
  RegenIcon,
  RewriteIcon,
  ShareIcon,
  SpeakerIcon,
  ThumbDownIcon,
  ThumbUpIcon,
  TraceCheckIcon,
  TraceChevronIcon,
  WhatsAppIcon,
} from "../../components/NavIcons";
import { SafeMarkdown } from "../../components/SafeMarkdown";
import { Notice } from "../../components/ui";
import {
  extractTopicFromQuestion,
  isTopicWatched,
  loadWatchedTopics,
  showToast,
  subscribeWatchedTopics,
  toggleWatchedTopic,
} from "../../lib/assistantStorage";
import type { ChatTurn } from "./chatState";
import { TtsPlayerBar } from "./TtsPlayerBar";

const FEEDBACK_UP_REASONS = ["Buenas fuentes", "Muy claro", "Cifras exactas"] as const;
const FEEDBACK_DOWN_REASONS = ["Fuente incorrecta", "Incompleto", "Muy largo", "Confuso"] as const;

function shortDomain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "oficial";
  }
}

function WidgetsRow({
  widgets,
  onNavigate,
}: {
  widgets: ChatTurn["widgets"];
  onNavigate: (to: string) => void;
}) {
  if (widgets.length === 0) {
    return null;
  }
  return (
    <div className="answer-widgets-grid">
      {widgets.map((widget, idx) => {
        const href = widgetViewToHref(widget.view);
        const body = (
          <>
            <span className="widget-label">{widget.label}</span>
            <span className="widget-value">{widget.value}</span>
            {widget.sub ? <span className="widget-sub">{widget.sub}</span> : null}
          </>
        );
        return href ? (
          <HubLink
            key={`${widget.label}-${idx}`}
            href={href}
            onNavigate={onNavigate}
            className="answer-widget-card"
          >
            {body}
          </HubLink>
        ) : (
          <div key={`${widget.label}-${idx}`} className="answer-widget-card">
            {body}
          </div>
        );
      })}
    </div>
  );
}

function TraceStepsList({
  turn,
  onOpenInspector,
}: {
  turn: ChatTurn;
  onOpenInspector: (turnId: string, focusIdx: number | null) => void;
}) {
  return (
    <div className="trace-accordion is-open">
      <div className="trace-accordion-inner">
        <div className="trace-timeline">
          {turn.steps.map((step, idx) => {
            const st = step.status === "error" ? "error" : step.status === "running" ? "running" : "done";
            return (
              <div key={`${step.id ?? step.label ?? idx}-${idx}`} className={`trace-step is-${st}`}>
                <span className={`trace-rail-icon is-${st}`} aria-hidden="true">
                  {st === "running" ? <span className="trace-rail-spinner" /> : st === "error" ? "!" : "·"}
                </span>
                <div className="trace-step-body">
                  <div className="trace-step-top">
                    <span className="trace-step-label">
                      {step.label || step.tool || "Consulta oficial"}
                    </span>
                    {step.summary ? <span className="trace-step-meta">{step.summary}</span> : null}
                  </div>
                </div>
              </div>
            );
          })}
          {turn.roundNotes.map((rn, idx) => {
            const text = rn.text || rn.note || "";
            return text ? (
              <div key={`note-${idx}`} className="trace-round-note">
                <span>{text}</span>
              </div>
            ) : null;
          })}
        </div>
        {turn.citations.length > 0 ? (
          <div className="trace-sources-strip" aria-label="Fuentes descubiertas">
            {turn.citations.slice(0, 12).map((cit) => (
              <button
                key={`${cit.index}-${cit.url}`}
                type="button"
                className="trace-source-chip"
                title={cit.title || ""}
                onClick={() => onOpenInspector(turn.id, cit.index)}
              >
                <span className="trace-source-dom">{shortDomain(cit.url)}</span>
                <span className="trace-source-title">
                  {(cit.title || "Fuente oficial").slice(0, 32)}
                </span>
              </button>
            ))}
          </div>
        ) : null}
      </div>
    </div>
  );
}

function formatTraceLabel(turn: ChatTurn, thinking: boolean): string {
  if (thinking) {
    return turn.statusText || "Analizando tu pregunta…";
  }
  const count = turn.steps.length;
  const noun = count === 1 ? "paso consultado" : "pasos consultados";
  return `${count} ${noun}`;
}

function TraceSourcesTrigger({
  count,
  onClick,
}: {
  count: number;
  onClick: () => void;
}) {
  if (count === 0) {
    return null;
  }
  return (
    <button
      type="button"
      className="trace-sources-trigger"
      title="Ver fuentes consultadas"
      onClick={onClick}
    >
      <span className="trace-sources-count">
        {count} {count === 1 ? "fuente" : "fuentes"}
      </span>
      <span className="trace-sources-chev" aria-hidden="true">
        ›
      </span>
    </button>
  );
}

function hasTraceDetails(turn: ChatTurn): boolean {
  return turn.steps.length > 0 || turn.roundNotes.length > 0 || turn.citations.length > 0;
}

function TraceHeaderContent({ thinking, label }: { thinking: boolean; label: string }) {
  return (
    <>
      <span className="trace-icon-swap" aria-hidden="true">
        <span className="trace-icon-base">
          {thinking ? <span className="trace-orb" /> : <TraceCheckIcon />}
        </span>
        <TraceChevronIcon />
      </span>
      <span className={`trace-status-text${thinking ? " trace-shimmer-text" : ""}`}>{label}</span>
    </>
  );
}

function ResearchTrace({
  turn,
  onOpenInspector,
}: {
  turn: ChatTurn;
  onOpenInspector: (turnId: string, focusIdx: number | null) => void;
}) {
  const [userExpanded, setUserExpanded] = useState<boolean | null>(null);
  const hasDetails = hasTraceDetails(turn);
  if (!turn.streaming && !hasDetails) {
    return null;
  }
  const thinking = turn.streaming && !turn.answer;
  const open = userExpanded ?? thinking;

  return (
    <div className={`trace-block${thinking ? " is-active" : ""}`}>
      <div className="trace-bar">
        <button
          type="button"
          className={`trace-header${open ? " is-open" : ""}`}
          aria-expanded={open}
          onClick={() => setUserExpanded((prev) => !(prev ?? thinking))}
        >
          <TraceHeaderContent thinking={thinking} label={formatTraceLabel(turn, thinking)} />
        </button>
        <TraceSourcesTrigger
          count={turn.citations.length}
          onClick={() => onOpenInspector(turn.id, null)}
        />
      </div>
      {open && hasDetails ? (
        <TraceStepsList turn={turn} onOpenInspector={onOpenInspector} />
      ) : null}
    </div>
  );
}

function SourcesChip({
  turnId,
  citations,
  onOpenInspector,
}: {
  turnId: string;
  citations: ChatCitation[];
  onOpenInspector: (turnId: string, focusIdx: number | null) => void;
}) {
  if (citations.length === 0) {
    return null;
  }
  const hasWeb = citations.some((c) => c.tipo === "prensa" || c.tipo === "web");
  const noun = hasWeb
    ? `consultada${citations.length === 1 ? "" : "s"}`
    : `oficial${citations.length === 1 ? "" : "es"}`;

  return (
    <div className="turn-meta-row">
      <button
        type="button"
        className="sources-chip-btn"
        onClick={() => onOpenInspector(turnId, null)}
      >
        <span className="sources-dot" aria-hidden="true" />
        <span>
          {citations.length} fuente{citations.length === 1 ? "" : "s"} {noun}
        </span>
        <span className="sources-chevron" aria-hidden="true">
          ›
        </span>
      </button>
    </div>
  );
}

function UserBubbleRow({
  turn,
  onFollowUp,
}: {
  turn: ChatTurn;
  onFollowUp: (question: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(turn.question);

  if (editing) {
    return (
      <div className="user-bubble-row is-editing">
        <div className="user-edit-box">
          <textarea
            className="user-edit-input"
            rows={2}
            maxLength={2000}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
          />
          <div className="user-edit-actions">
            <button
              type="button"
              className="btn-outline-modern"
              onClick={() => {
                setDraft(turn.question);
                setEditing(false);
              }}
            >
              Cancelar
            </button>
            <button
              type="button"
              className="btn-primary-modern"
              onClick={() => {
                const next = draft.trim();
                setEditing(false);
                if (next) {
                  onFollowUp(next);
                }
              }}
            >
              Consultar
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="user-bubble-row">
      {!turn.streaming ? (
        <button
          type="button"
          className="user-edit-btn"
          aria-label="Editar pregunta"
          title="Editar pregunta"
          onClick={() => {
            setDraft(turn.question);
            setEditing(true);
          }}
        >
          <PencilIcon />
        </button>
      ) : null}
      <div className="user-bubble">{turn.question}</div>
    </div>
  );
}

function buildShareText(turn: ChatTurn): string {
  const refs = turn.citations
    .map((c) => `[${c.index}] ${c.title || c.url} — ${c.url}`)
    .join("\n");
  return `${turn.question}\n\n${turn.answer}${refs ? `\n\nFuentes:\n${refs}` : ""}`;
}

function ShareMenu({ turn }: { turn: ChatTurn }) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onDown = (e: MouseEvent): void => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  function handleWhatsApp(): void {
    const encoded = encodeURIComponent(buildShareText(turn));
    window.open(`https://wa.me/?text=${encoded}`, "_blank", "noopener,noreferrer");
    setOpen(false);
  }

  async function handleCopyWa(): Promise<void> {
    try {
      await navigator.clipboard.writeText(buildShareText(turn));
      showToast("Copiado para WhatsApp");
    } catch {
      showToast("No se pudo copiar");
    }
    setOpen(false);
  }

  return (
    <div className="share-wrap" ref={wrapRef}>
      <button
        type="button"
        className="action-btn action-icon-btn"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Compartir o guardar PDF"
        data-tip="Compartir o guardar PDF"
        onClick={() => setOpen((prev) => !prev)}
      >
        <ShareIcon />
      </button>
      <div className="share-popover" role="menu" hidden={!open}>
        <button type="button" className="share-option" role="menuitem" onClick={handleWhatsApp}>
          <WhatsAppIcon />
          <span>Enviar por WhatsApp</span>
        </button>
        <button
          type="button"
          className="share-option"
          role="menuitem"
          onClick={() => void handleCopyWa()}
        >
          <CopyIcon />
          <span>Copiar para WhatsApp</span>
        </button>
        <button
          type="button"
          className="share-option"
          role="menuitem"
          onClick={() => {
            setOpen(false);
            window.print?.();
          }}
        >
          <PrintIcon />
          <span>Imprimir / Guardar PDF</span>
        </button>
      </div>
    </div>
  );
}

function FeedbackChipsRow({
  feedback,
  fbReason,
  onSelect,
}: {
  feedback: "up" | "down";
  fbReason: string;
  onSelect: (reason: string) => void;
}) {
  const reasons = feedback === "up" ? FEEDBACK_UP_REASONS : FEEDBACK_DOWN_REASONS;
  return (
    <div className="feedback-chips">
      <span style={{ color: "var(--ink-muted)", fontWeight: 500 }}>
        {feedback === "up" ? "¿Qué te sirvió?" : "¿Qué mejorarías?"}
      </span>
      {reasons.map((lbl) => (
        <button
          key={lbl}
          type="button"
          className={`fb-chip${fbReason === lbl ? " is-selected" : ""}`}
          onClick={() => {
            onSelect(lbl);
            showToast("¡Gracias por tu comentario!");
          }}
        >
          {lbl}
        </button>
      ))}
    </div>
  );
}

function FeedbackButtonsGroup({
  feedback,
  onFeedback,
}: {
  feedback: "up" | "down" | null;
  onFeedback: (kind: "up" | "down") => void;
}) {
  return (
    <div className="action-group">
      <button
        type="button"
        className={`action-btn action-icon-btn${feedback === "up" ? " is-active" : ""}`}
        aria-label="Respuesta útil"
        data-tip="Respuesta útil"
        onClick={() => onFeedback("up")}
      >
        <ThumbUpIcon />
      </button>
      <button
        type="button"
        className={`action-btn action-icon-btn${feedback === "down" ? " is-active" : ""}`}
        aria-label="Se puede mejorar"
        data-tip="Se puede mejorar"
        onClick={() => onFeedback("down")}
      >
        <ThumbDownIcon />
      </button>
    </div>
  );
}

function ActionButtonsBar({
  turn,
  loading,
  ttsOpen,
  watched,
  feedback,
  onPlay,
  onCopy,
  onExport,
  onRewrite,
  onToggleWatch,
  onFeedback,
}: {
  turn: ChatTurn;
  loading: boolean;
  ttsOpen: boolean;
  watched: boolean;
  feedback: "up" | "down" | null;
  onPlay: () => void;
  onCopy: () => void;
  onExport: () => void;
  onRewrite: (question: string, mode: ChatMode) => void;
  onToggleWatch: () => void;
  onFeedback: (kind: "up" | "down") => void;
}) {
  const altMode: ChatMode = turn.mode === "detallado" ? "simple" : "detallado";
  const rewriteTip = altMode === "detallado" ? "Ver en detalle" : "Explicar más simple";
  const watchTip = watched ? "Siguiendo tema (tocar para quitar)" : "Seguir tema";
  const ttsActiveClass = loading || ttsOpen ? " is-active" : "";

  return (
    <div className="answer-actions is-icon-bar">
      <div className="action-group">
        <button
          type="button"
          className={`action-btn action-icon-btn${ttsActiveClass}`}
          disabled={loading}
          aria-label="Escuchar"
          data-tip={loading ? "Preparando audio…" : "Escuchar respuesta"}
          onClick={onPlay}
        >
          {loading ? <span className="trace-orb" aria-hidden="true" /> : <SpeakerIcon />}
        </button>
        <button
          type="button"
          className="action-btn action-icon-btn"
          aria-label="Copiar respuesta"
          data-tip="Copiar respuesta"
          onClick={onCopy}
        >
          <CopyIcon />
        </button>
        <ShareMenu turn={turn} />
        <button
          type="button"
          className="action-btn action-icon-btn"
          aria-label="Descargar texto"
          data-tip="Descargar texto"
          onClick={onExport}
        >
          <DownloadIcon />
        </button>
        <button
          type="button"
          className="action-btn action-icon-btn"
          aria-label={rewriteTip}
          data-tip={rewriteTip}
          onClick={() => onRewrite(turn.question, altMode)}
        >
          <RewriteIcon detailed={altMode === "detallado"} />
        </button>
        <button
          type="button"
          className={`action-btn action-icon-btn${watched ? " is-active" : ""}`}
          aria-label={watched ? "Siguiendo tema" : "Seguir tema"}
          data-tip={watchTip}
          onClick={onToggleWatch}
        >
          <BookmarkIcon filled={watched} />
        </button>
        <button
          type="button"
          className="action-btn action-icon-btn"
          aria-label="Volver a consultar"
          data-tip="Volver a consultar"
          onClick={() => onRewrite(turn.question, turn.mode)}
        >
          <RegenIcon />
        </button>
      </div>
      <span className="action-sep" aria-hidden="true" />
      <FeedbackButtonsGroup feedback={feedback} onFeedback={onFeedback} />
    </div>
  );
}

function downloadTurnText(turn: ChatTurn): void {
  const blob = new Blob([buildShareText(turn)], { type: "text/plain;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "uruguay-claro-respuesta.txt";
  a.click();
  URL.revokeObjectURL(url);
}

function TurnActions({
  turn,
  onRewrite,
}: {
  turn: ChatTurn;
  onRewrite: (question: string, mode: ChatMode) => void;
}) {
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [ttsOpen, setTtsOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [feedback, setFeedback] = useState<"up" | "down" | null>(null);
  const [fbReason, setFbReason] = useState("");
  const [watchedTopics, setWatchedTopics] = useState<string[]>(loadWatchedTopics);

  const watchTopic = extractTopicFromQuestion(turn.question);
  const watched = isTopicWatched(watchTopic, watchedTopics);

  useEffect(() => subscribeWatchedTopics(() => setWatchedTopics(loadWatchedTopics())), []);

  useEffect(() => {
    return () => {
      if (audioUrl && typeof URL.revokeObjectURL === "function") {
        URL.revokeObjectURL(audioUrl);
      }
    };
  }, [audioUrl]);

  async function handlePlay(): Promise<void> {
    if (!turn.answer.trim() || loading) {
      return;
    }
    setTtsOpen(true);
    setLoading(true);
    setError("");
    try {
      const blob = await fetchTtsAudio(turn.answer);
      setAudioUrl(URL.createObjectURL(blob));
    } catch (err: unknown) {
      setTtsOpen(false);
      setError(
        err instanceof Error && err.message
          ? err.message
          : "No se pudo generar el audio en este momento.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleCopy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(buildShareText(turn));
      showToast("Respuesta copiada");
    } catch {
      showToast("No se pudo copiar");
    }
  }

  function handleToggleWatch(): void {
    const res = toggleWatchedTopic(watchTopic);
    const msg = res.limitReached
      ? "Podés seguir hasta 6 temas a la vez"
      : res.added
        ? `Siguiendo: ${watchTopic}`
        : "Dejaste de seguir este tema";
    showToast(msg);
  }

  return (
    <div className="uc-inline-stack" style={{ gap: 8 }}>
      {ttsOpen ? (
        <TtsPlayerBar
          loading={loading}
          audioUrl={audioUrl}
          onClose={() => {
            setTtsOpen(false);
            setAudioUrl(null);
          }}
        />
      ) : null}
      <ActionButtonsBar
        turn={turn}
        loading={loading}
        ttsOpen={ttsOpen}
        watched={watched}
        feedback={feedback}
        onPlay={() => void handlePlay()}
        onCopy={() => void handleCopy()}
        onExport={() => downloadTurnText(turn)}
        onRewrite={onRewrite}
        onToggleWatch={handleToggleWatch}
        onFeedback={(kind) => setFeedback((prev) => (prev === kind ? null : kind))}
      />
      {feedback ? (
        <FeedbackChipsRow feedback={feedback} fbReason={fbReason} onSelect={setFbReason} />
      ) : null}
      {error ? <span style={{ fontSize: 12.5, color: "var(--danger)" }}>{error}</span> : null}
    </div>
  );
}

export function TurnCard({
  turn,
  onNavigate,
  onFollowUp,
  onRewrite,
  onOpenInspector,
}: {
  turn: ChatTurn;
  onNavigate: (to: string) => void;
  onFollowUp: (question: string) => void;
  onRewrite: (question: string, mode: ChatMode) => void;
  onOpenInspector: (turnId: string, focusIdx: number | null) => void;
}) {
  return (
    <article className="report-turn">
      <UserBubbleRow turn={turn} onFollowUp={onFollowUp} />

      <ResearchTrace turn={turn} onOpenInspector={onOpenInspector} />
      {!turn.streaming ? (
        <SourcesChip
          turnId={turn.id}
          citations={turn.citations}
          onOpenInspector={onOpenInspector}
        />
      ) : null}
      <WidgetsRow widgets={turn.widgets} onNavigate={onNavigate} />

      <div className="report-prose">
        {turn.answer ? (
          <SafeMarkdown
            text={turn.answer}
            citations={turn.citations}
            onCiteClick={(idx) => onOpenInspector(turn.id, idx)}
          />
        ) : null}
        {turn.streaming && turn.answer ? <span className="streaming-cursor" /> : null}
      </div>

      {turn.error ? <Notice tone="danger">{turn.error}</Notice> : null}

      {!turn.streaming && turn.answer ? <TurnActions turn={turn} onRewrite={onRewrite} /> : null}

      {turn.followups.length > 0 ? (
        <div className="followups-box">
          <p className="followups-title">Relacionadas</p>
          {turn.followups.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => onFollowUp(item)}
              className="followup-row"
            >
              <span>{item}</span>
              <span className="followup-plus" aria-hidden="true">
                +
              </span>
            </button>
          ))}
        </div>
      ) : null}
    </article>
  );
}
