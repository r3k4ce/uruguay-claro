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
    <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
      {widgets.map((widget, idx) => {
        const href = widgetViewToHref(widget.view);
        const body = (
          <>
            <span className="text-[11px] font-medium text-slate-500">{widget.label}</span>
            <span className="mt-0.5 text-base font-semibold text-slate-900 tabular-nums">
              {widget.value}
            </span>
            {widget.sub ? <span className="text-[11px] text-slate-500">{widget.sub}</span> : null}
          </>
        );
        const cls =
          "flex flex-col rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-left transition-colors hover:border-cyan-300 hover:bg-cyan-50/40";
        return href ? (
          <HubLink key={`${widget.label}-${idx}`} href={href} onNavigate={onNavigate} className={cls}>
            {body}
          </HubLink>
        ) : (
          <div key={`${widget.label}-${idx}`} className={cls}>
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
    <details
      open={turn.streaming}
      className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs"
    >
      <summary className="cursor-pointer font-medium text-slate-700">
        Traza de investigación ({turn.steps.length} paso{turn.steps.length === 1 ? "" : "s"})
      </summary>
      <ul className="mt-2 space-y-1 text-slate-600">
        {turn.steps.map((step, idx) => (
          <li key={`${step.id ?? step.label ?? idx}-${idx}`}>
            <span className="font-medium text-slate-800">
              {step.label || step.tool || "Consulta oficial"}
            </span>
            {step.summary ? ` — ${step.summary}` : ""}
          </li>
        ))}
        {turn.roundNotes.map((rn, idx) => {
          const text = rn.text || rn.note || "";
          return text ? (
            <li key={`note-${idx}`} className="italic text-slate-500">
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
    <div className="space-y-1.5 border-t border-slate-100 pt-3">
      <h3 className="text-xs font-semibold text-slate-600 uppercase">Fuentes citadas</h3>
      <ul className="space-y-1.5 text-xs">
        {citations.map((cit) => {
          const href = safeUrl(cit.url);
          const isPdf = cit.tipo === "pdf" || /\.pdf(\?|$)/i.test(cit.url);
          return (
            <li key={`${cit.index}-${cit.url}`} className="flex flex-wrap items-center gap-2">
              <Badge>[{cit.index}]</Badge>
              {href !== "#" ? (
                <a
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-cyan-800 hover:underline"
                >
                  {cit.title || cit.url} ↗
                </a>
              ) : (
                <span className="text-slate-700">{cit.title || "Fuente oficial"}</span>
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
                  className="rounded-full border border-cyan-200 bg-cyan-50 px-2 py-0.5 text-[11px] font-medium text-cyan-800 hover:bg-cyan-100"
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
    <div className="flex flex-wrap items-center gap-2">
      <button
        type="button"
        onClick={() => void handlePlay()}
        disabled={loading}
        className="rounded-full border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
      >
        {loading ? "Generando audio…" : "Escuchar"}
      </button>
      {audioUrl ? <audio controls src={audioUrl} className="h-8 max-w-full" /> : null}
      {error ? <span className="text-xs text-rose-700">{error}</span> : null}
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
    <article className="space-y-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
      <header className="flex flex-wrap items-start justify-between gap-2">
        <h2 className="text-base font-semibold text-slate-900">{turn.question}</h2>
        <div className="flex flex-wrap gap-1.5">
          <Badge>{turn.mode === "detallado" ? "Detallado" : "Simple"}</Badge>
          {turn.model ? <Badge tone="accent">{turn.model}</Badge> : null}
        </div>
      </header>

      {turn.streaming && turn.statusText ? (
        <p
          role="status"
          aria-live="polite"
          className="rounded-lg border border-cyan-200 bg-cyan-50 px-3 py-2 text-xs font-medium text-cyan-900"
        >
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
        <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
          {turn.followups.map((item) => (
            <button
              key={item}
              type="button"
              onClick={() => onFollowUp(item)}
              className="rounded-full border border-cyan-200 bg-cyan-50/60 px-3 py-1 text-xs font-medium text-cyan-900 hover:bg-cyan-100"
            >
              {item}
            </button>
          ))}
        </div>
      ) : null}
    </article>
  );
}
