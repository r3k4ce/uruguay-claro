import { useEffect, useState } from "react";
import { fetchOfficialDocView, readOfficialDocText } from "../api/legacy";
import { CloseIcon } from "./BrandMark";
import { safeUrl } from "../lib/format";

export interface OfficialDocRequest {
  url: string;
  title: string;
  kicker?: string;
  scope?: string;
  text?: string;
}

function isPdfUrl(url: string): boolean {
  return /\.pdf(\?|$)/i.test(url) || url.includes("/api/documento/pdf");
}

function DocParagraphs({ text }: { text: string }) {
  const blocks = text
    .split(/\n{2,}/)
    .map((b) => b.trim())
    .filter(Boolean);
  if (blocks.length === 0) {
    return <p className="surface-muted">Sin contenido de texto extraíble para este documento.</p>;
  }
  return (
    <div className="dv-page">
      {blocks.map((block, idx) => (
        <p key={`${idx}-${block.slice(0, 12)}`} style={{ whiteSpace: "pre-line" }}>
          {block}
        </p>
      ))}
    </div>
  );
}

function DocBody({
  mode,
  url,
  loading,
  error,
  text,
}: {
  mode: "pdf" | "text" | "page";
  url: string;
  loading: boolean;
  error: string;
  text: string;
}) {
  if (mode === "pdf") {
    const pdfSrc = `/api/documento/pdf?url=${encodeURIComponent(url)}`;
    return (
      <div className="dv-body is-pdf">
        <iframe className="dv-pdf-frame" src={pdfSrc} title="Documento oficial PDF" />
      </div>
    );
  }
  const href = safeUrl(url);
  if (loading) {
    return (
      <div className="dv-body">
        <div className="dv-loading">
          <span className="dv-spinner" aria-hidden="true" />
          <span>Cargando documento oficial…</span>
        </div>
      </div>
    );
  }
  if (error) {
    return (
      <div className="dv-body">
        <div className="dv-empty">
          <p>{error}</p>
          {href !== "#" ? (
            <a className="dv-link" href={href} target="_blank" rel="noopener noreferrer">
              Abrir en el sitio oficial ↗
            </a>
          ) : null}
        </div>
      </div>
    );
  }
  return (
    <div className="dv-body">
      <DocParagraphs text={text} />
    </div>
  );
}

export function OfficialDocModal({
  request,
  onClose,
  onAskAssistant,
}: {
  request: OfficialDocRequest | null;
  onClose: () => void;
  onAskAssistant: (question: string, scope?: string) => void;
}) {
  const [mode, setMode] = useState<"pdf" | "text" | "page">("page");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [text, setText] = useState("");

  useEffect(() => {
    if (!request) {
      return;
    }
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [request, onClose]);

  useEffect(() => {
    if (!request) {
      return;
    }
    const inlineText = request.text;
    const pdf = inlineText === undefined && isPdfUrl(request.url);
    let active = true;
    void Promise.resolve().then(() => {
      if (!active) {
        return;
      }
      setError("");
      if (inlineText !== undefined) {
        setMode("page");
        setText(inlineText);
        setLoading(false);
        return;
      }
      setText("");
      if (pdf) {
        setMode("pdf");
        setLoading(false);
        return;
      }
      setMode("page");
      setLoading(true);
      fetchOfficialDocView(request.url)
        .then((res) => {
          if (!active) {
            return;
          }
          if (res.error) {
            setError(res.error);
          } else {
            const joined = res.parrafos?.length ? res.parrafos.join("\n\n") : res.texto ?? "";
            setText(joined);
          }
        })
        .catch((err: unknown) => {
          if (active) {
            setError(
              err instanceof Error ? err.message : "No se pudo abrir el documento oficial.",
            );
          }
        })
        .finally(() => {
          if (active) {
            setLoading(false);
          }
        });
    });
    return () => {
      active = false;
    };
  }, [request]);

  if (!request) {
    return null;
  }

  const pdf = request.text === undefined && isPdfUrl(request.url);
  const href = safeUrl(request.url);

  function togglePdfText(): void {
    if (!request) {
      return;
    }
    if (mode === "text") {
      setMode("pdf");
      return;
    }
    setMode("text");
    setLoading(true);
    setError("");
    readOfficialDocText(request.url)
      .then((res) => {
        if (res.error) {
          setError(res.error);
        } else {
          setText(res.texto ?? "");
        }
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "No se pudo extraer texto del PDF.");
      })
      .finally(() => setLoading(false));
  }

  return (
    <div
      className="dv-overlay is-open"
      role="dialog"
      aria-modal="true"
      aria-label={request.title || "Documento oficial"}
      onClick={(e) => {
        if (e.target === e.currentTarget) {
          onClose();
        }
      }}
    >
      <div className="dv-panel">
        <header className="dv-head">
          <div className="dv-titles">
            {request.kicker ? <span className="dv-kicker">{request.kicker}</span> : null}
            <h2 className="dv-title">{request.title || "Documento oficial"}</h2>
          </div>
          <div className="dv-actions" style={{ gap: 10, flexShrink: 0, flexWrap: "nowrap" }}>
            {pdf ? (
              <button
                type="button"
                className="btn-outline-modern doc-mini-btn"
                onClick={togglePdfText}
              >
                {mode === "text" ? "Ver el PDF" : "Ver como texto"}
              </button>
            ) : null}
            <button
              type="button"
              className="btn-text-accent"
              onClick={() => {
                onClose();
                onAskAssistant(
                  `Explicame en lenguaje claro el documento oficial "${request.title}".`,
                  request.scope,
                );
              }}
            >
              Explicar →
            </button>
            {href !== "#" ? (
              <a
                href={href}
                target="_blank"
                rel="noopener noreferrer"
                className="btn-outline-modern doc-mini-btn"
              >
                Oficial ↗
              </a>
            ) : null}
            <button type="button" className="icon-btn" aria-label="Cerrar visor" onClick={onClose}>
              <CloseIcon />
            </button>
          </div>
        </header>
        <DocBody mode={mode} url={request.url} loading={loading} error={error} text={text} />
      </div>
    </div>
  );
}
