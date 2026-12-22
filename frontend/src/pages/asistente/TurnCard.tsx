import { useEffect, useState } from "react";
import { fetchTtsAudio, widgetViewToHref, type ChatCitation, type ChatWidget } from "../../api/chat";
import { HubLink } from "../../components/HubLink";
import type { PdfSummaryRequest } from "../../components/pdfModalContext";
import { SafeMarkdown } from "../../components/SafeMarkdown";
import { Badge, Notice } from "../../components/ui";
import { safeUrl } from "../../lib/format";
import type { ChatTurn } from "./chatState";

function WidgetsRow({
  widgets,
  onNavigate,
}: {
  widgets: ChatWidget[];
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

function ResearchTrace({ turn }: { turn: ChatTurn }) {
  if (turn.steps.length === 0 && turn.roundNotes.length === 0) {
    return null;
  }
  return (
    <details open={turn.streaming} className="hub-dialog-details">
      <summary>
        Traza de investigación ({turn.steps.length} paso{turn.steps.length === 1 ? "" : "s"})
      </summary>
      <ul className="hub-dialog-list" style={{ marginTop: 8, marginBottom: 0 }}>
        {turn.steps.map((step, idx) => (
          <li key={`${step.id ?? step.label ?? idx}-${idx}`}>
            <strong>{step.label || step.tool || "Consulta oficial"}</strong>
            {step.summary ? ` — ${step.summary}` : ""}
          </li>
        ))}
        {turn.roundNotes.map((rn, idx) => {
          const text = rn.text || rn.note || "";
          return text ? (
            <li key={`note-${idx}`} style={{ fontStyle: "italic", color: "var(--ink-muted)" }}>
              {text}
            </li>
          ) : null;
        })}
      </ul>
    </details>
  );
}

function CitationsList({
  citations,
  onOpenPdfSummary,
}: {
  citations: ChatCitation[];
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  if (citations.length === 0) {
    return null;
  }
  return (
    <div style={{ borderTop: "1px solid var(--border)", paddingTop: 10 }}>
      <div className="hub-kpi-label">Fuentes citadas</div>
      <ul className="uc-cite-list">
        {citations.map((cit) => {
          const href = safeUrl(cit.url);
          const isPdf = cit.tipo === "pdf" || /\.pdf(\?|$)/i.test(cit.url);
          return (
            <li key={`${cit.index}-${cit.url}`} className="uc-cite-item">
              <Badge>[{cit.index}]</Badge>
              {href !== "#" ? (
                <a href={href} target="_blank" rel="noopener noreferrer">
                  {cit.title || cit.url} ↗
                </a>
              ) : (
                <span>{cit.title || "Fuente oficial"}</span>
              )}
              {isPdf && href !== "#" ? (
                <button
                  type="button"
                  onClick={() =>
                    onOpenPdfSummary({
                      url: cit.url,
                      title: cit.title || "Documento oficial PDF",
                      context: "Fuente citada en Asistente IA",
                    })
                  }
                  className="hub-mini-btn"
                >
                  Resumir IA
                </button>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}

function TtsControl({ text }: { text: string }) {
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    return () => {
      if (audioUrl && typeof URL.revokeObjectURL === "function") {
        URL.revokeObjectURL(audioUrl);
      }
    };
  }, [audioUrl]);

  async function handlePlay(): Promise<void> {
    if (!text.trim() || loading) {
      return;
    }
    setLoading(true);
    setError("");
    try {
      const blob = await fetchTtsAudio(text);
      const nextUrl = URL.createObjectURL(blob);
      setAudioUrl(nextUrl);
    } catch (err: unknown) {
      setError(
        err instanceof Error && err.message
          ? err.message
          : "No se pudo generar el audio en este momento.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="hub-inline-links">
      <button type="button" onClick={() => void handlePlay()} disabled={loading} className="hub-chip">
        {loading ? "Generando audio…" : "Escuchar"}
      </button>
      {audioUrl ? <audio controls src={audioUrl} style={{ height: 32, maxWidth: "100%" }} /> : null}
      {error ? <span style={{ fontSize: 12, color: "var(--danger)" }}>{error}</span> : null}
    </div>
  );
}

export function TurnCard({
  turn,
  onNavigate,
  onFollowUp,
  onOpenPdfSummary,
}: {
  turn: ChatTurn;
  onNavigate: (to: string) => void;
  onFollowUp: (question: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  return (
    <article className="hub-section uc-inline-stack">
      <div className="hub-section-head" style={{ marginBottom: 0 }}>
        <h2 className="hub-section-title">{turn.question}</h2>
        <div className="hub-inline-links">
          <Badge>{turn.mode === "detallado" ? "Detallado" : "Simple"}</Badge>
          {turn.model ? <Badge tone="accent">{turn.model}</Badge> : null}
        </div>
      </div>

      {turn.streaming && turn.statusText ? (
        <p role="status" aria-live="polite" className="hub-notice hub-notice-privacy">
          {turn.statusText}
        </p>
      ) : null}

      <ResearchTrace turn={turn} />
      <WidgetsRow widgets={turn.widgets} onNavigate={onNavigate} />

      {turn.answer ? <SafeMarkdown text={turn.answer} citations={turn.citations} /> : null}
      {turn.error ? <Notice tone="danger">{turn.error}</Notice> : null}

      <CitationsList citations={turn.citations} onOpenPdfSummary={onOpenPdfSummary} />

      {!turn.streaming && turn.answer ? <TtsControl text={turn.answer} /> : null}

      {turn.followups.length > 0 ? (
        <div className="followups-box">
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
