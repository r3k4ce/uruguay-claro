import { useEffect } from "react";
import type { ChatCitation } from "../../api/chat";
import { CloseIcon } from "../../components/BrandMark";
import type { PdfSummaryRequest } from "../../components/pdfModalContext";
import { showToast } from "../../lib/assistantStorage";
import { safeUrl } from "../../lib/format";

function isPdfCitation(cit: ChatCitation): boolean {
  return cit.tipo === "pdf" || /\.pdf(\?|$)/i.test(cit.url);
}

function sourceLabel(tipo?: string): string {
  if (!tipo) {
    return "Fuente oficial";
  }
  const map = new Map<string, string>([
    ["ley", "IMPO · Ley"],
    ["pdf", "Documento PDF"],
    ["tramite", "gub.uy · Trámite"],
    ["parlamento", "Parlamento"],
    ["prensa", "Prensa"],
    ["web", "Web"],
    ["economia", "BCU / INE"],
    ["compras", "ARCE"],
    ["jutep", "JUTEP"],
  ]);
  return map.get(tipo) ?? tipo;
}

function FocusedCitationView({
  cit,
  totalCount,
  onShowAll,
  onClose,
  onAsk,
  onOpenPdfSummary,
}: {
  cit: ChatCitation;
  totalCount: number;
  onShowAll: () => void;
  onClose: () => void;
  onAsk: (question: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  const href = safeUrl(cit.url);
  const title = cit.title || "Fuente oficial";

  async function handleCopyCite(): Promise<void> {
    const refText = `${title} (${sourceLabel(cit.tipo)}) — ${cit.url || ""}`.trim();
    try {
      await navigator.clipboard.writeText(refText);
      showToast("Cita copiada");
    } catch {
      showToast("No se pudo copiar");
    }
  }

  return (
    <>
      <button
        type="button"
        className="btn-text-accent"
        style={{ alignSelf: "flex-start" }}
        onClick={onShowAll}
      >
        ← Todas las fuentes ({totalCount})
      </button>
      <div className="inspector-source-card">
        <div className="inspector-source-top">
          <span className="cite-num-badge">{cit.index}</span>
          <span>{sourceLabel(cit.tipo)}</span>
        </div>
        <h3 className="inspector-source-title">{title}</h3>
        <p className="inspector-excerpt">
          {cit.extracto || cit.snippet || cit.subtitulo || "Documento oficial citado."}
        </p>
        <div className="inspector-actions">
          {href !== "#" ? (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-outline-modern"
            >
              Abrir fuente oficial ↗
            </a>
          ) : null}
          {isPdfCitation(cit) && href !== "#" ? (
            <button
              type="button"
              className="btn-outline-modern"
              onClick={() =>
                onOpenPdfSummary({
                  url: cit.url,
                  title,
                  context: "Fuente citada en Asistente IA",
                })
              }
            >
              Resumir IA
            </button>
          ) : null}
          <button type="button" className="btn-outline-modern" onClick={() => void handleCopyCite()}>
            Copiar cita
          </button>
          <button
            type="button"
            className="btn-primary-modern"
            onClick={() => {
              onClose();
              onAsk(`Explicame en lenguaje claro qué establece: ${title}`);
            }}
          >
            Preguntar sobre esto
          </button>
        </div>
      </div>
    </>
  );
}

function CitationListView({
  citations,
  onFocusChange,
  onOpenPdfSummary,
}: {
  citations: ChatCitation[];
  onFocusChange: (idx: number | null) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  if (citations.length === 0) {
    return <p className="surface-muted">Todavía no hay fuentes para esta respuesta.</p>;
  }
  return (
    <>
      {citations.map((cit) => {
        const href = safeUrl(cit.url);
        const title = cit.title || "Fuente oficial";
        return (
          <article key={`${cit.index}-${cit.url}`} className="inspector-source-card">
            <div className="inspector-source-top">
              <span className="cite-num-badge">{cit.index}</span>
              <span>{sourceLabel(cit.tipo)}</span>
            </div>
            <h3 className="inspector-source-title">{title}</h3>
            <p className="inspector-excerpt">
              {(cit.extracto || cit.snippet || cit.subtitulo || "").slice(0, 260)}
            </p>
            <div className="inspector-actions">
              <button
                type="button"
                className="btn-text-accent"
                onClick={() => onFocusChange(cit.index)}
              >
                Leer completo
              </button>
              {isPdfCitation(cit) && href !== "#" ? (
                <button
                  type="button"
                  className="hub-mini-btn"
                  onClick={() =>
                    onOpenPdfSummary({
                      url: cit.url,
                      title,
                      context: "Fuente citada en Asistente IA",
                    })
                  }
                >
                  Resumir IA
                </button>
              ) : null}
              {href !== "#" ? (
                <a
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  style={{ fontSize: 13, fontWeight: 500 }}
                >
                  Oficial ↗
                </a>
              ) : null}
            </div>
          </article>
        );
      })}
    </>
  );
}

export function SourcesInspectorDrawer({
  open,
  citations,
  focusIdx,
  onClose,
  onFocusChange,
  onAsk,
  onOpenPdfSummary,
}: {
  open: boolean;
  citations: ChatCitation[];
  focusIdx: number | null;
  onClose: () => void;
  onFocusChange: (idx: number | null) => void;
  onAsk: (question: string) => void;
  onOpenPdfSummary: (req: PdfSummaryRequest) => void;
}) {
  useEffect(() => {
    if (!open) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  const focusedCit =
    focusIdx !== null ? citations.find((c) => c.index === focusIdx) ?? null : null;
  const heading = focusedCit ? `Fuente [${focusedCit.index}]` : "Fuentes oficiales";
  const sub = focusedCit
    ? sourceLabel(focusedCit.tipo)
    : `${citations.length} documento${citations.length === 1 ? "" : "s"}`;

  return (
    <>
      <div className="backdrop" id="inspector-backdrop" hidden={!open} onClick={onClose} />
      <aside
        className="inspector-drawer"
        id="inspector-drawer"
        aria-label="Fuentes oficiales"
        hidden={!open}
      >
        <div className="sheet-handle mobile-only-flex" aria-hidden="true">
          <span />
        </div>
        <div className="inspector-head">
          <div>
            <h2 className="inspector-title">{heading}</h2>
            <span className="inspector-sub">{sub}</span>
          </div>
          <button
            type="button"
            className="icon-btn"
            aria-label="Cerrar fuentes"
            onClick={onClose}
          >
            <CloseIcon />
          </button>
        </div>
        <div className="inspector-body">
          {focusedCit ? (
            <FocusedCitationView
              cit={focusedCit}
              totalCount={citations.length}
              onShowAll={() => onFocusChange(null)}
              onClose={onClose}
              onAsk={onAsk}
              onOpenPdfSummary={onOpenPdfSummary}
            />
          ) : (
            <CitationListView
              citations={citations}
              onFocusChange={onFocusChange}
              onOpenPdfSummary={onOpenPdfSummary}
            />
          )}
        </div>
      </aside>
    </>
  );
}
