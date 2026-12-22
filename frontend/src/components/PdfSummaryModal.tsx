import { useEffect, useRef, useState } from "react";
import { hubApi } from "../api/client";
import type { PdfSummaryResponse } from "../api/types";
import { safeUrl } from "../lib/format";
import {
  isOutsideDialogRect,
  parseSummaryBlocks,
  type PdfSummaryRequest,
} from "./pdfModalContext";
import { Badge, Notice } from "./ui";

type ModalState =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "success"; data: PdfSummaryResponse }
  | { kind: "error"; message: string };

function ModeBadge({ modo }: { modo: PdfSummaryResponse["modo"] }) {
  if (modo === "ia") {
    return <Badge tone="ok">Resumen IA</Badge>;
  }
  if (modo === "extracto_sin_ia") {
    return <Badge tone="warn">Extracto literal sin IA</Badge>;
  }
  return <Badge tone="warn">PDF escaneado</Badge>;
}

function ModalMeta({ state }: { state: ModalState }) {
  if (state.kind === "loading") {
    return <Badge>Leyendo documento oficial…</Badge>;
  }
  if (state.kind === "error") {
    return <Badge tone="warn">No disponible</Badge>;
  }
  if (state.kind === "success") {
    const { modo, paginas, modelo } = state.data;
    return (
      <>
        <ModeBadge modo={modo} />
        {paginas > 0 ? <Badge>{paginas} pág.</Badge> : null}
        {modelo ? <Badge>{modelo}</Badge> : null}
      </>
    );
  }
  return null;
}

function SummaryContent({ text }: { text: string }) {
  const blocks = parseSummaryBlocks(text);
  return (
    <div className="hub-dialog-summary">
      {blocks.map((block, idx) =>
        block.kind === "list" ? (
          <ul key={`list-${idx}`} className="hub-dialog-list">
            {block.items.map((item, itemIdx) => (
              <li key={`item-${itemIdx}`}>{item}</li>
            ))}
          </ul>
        ) : (
          <p key={`p-${idx}`} className="hub-dialog-p">
            {block.text}
          </p>
        ),
      )}
    </div>
  );
}

function LiteralExtractDetails({
  extracto,
  defaultOpen,
}: {
  extracto: string;
  defaultOpen: boolean;
}) {
  if (!extracto) {
    return null;
  }
  return (
    <details open={defaultOpen} className="hub-dialog-details">
      <summary>Ver texto literal extraído (C.I. enmascarada)</summary>
      <pre className="hub-dialog-pre">{extracto}</pre>
    </details>
  );
}

function SuccessBody({ data }: { data: PdfSummaryResponse }) {
  const { aviso, resumen, extracto_literal: extracto, modo } = data;
  if (!aviso && !resumen && !extracto) {
    return <Notice>No se obtuvo texto legible del documento.</Notice>;
  }
  return (
    <div>
      {aviso ? <Notice tone={modo === "ia" ? "info" : "warn"}>{aviso}</Notice> : null}
      {resumen ? <SummaryContent text={resumen} /> : null}
      <LiteralExtractDetails extracto={extracto} defaultOpen={!resumen} />
    </div>
  );
}

function ModalBody({ state }: { state: ModalState }) {
  if (state.kind === "loading" || state.kind === "idle") {
    return (
      <div className="hub-loading">Descargando texto del PDF oficial (cédulas enmascaradas)…</div>
    );
  }
  if (state.kind === "error") {
    return (
      <Notice tone="warn">
        {state.message} Podés abrir el documento directamente con el botón{" "}
        <strong>Abrir PDF oficial ↗</strong>.
      </Notice>
    );
  }
  return <SuccessBody data={state.data} />;
}

function ModalFooter({
  href,
  title,
  requestUrl,
  isSuccess,
  onClose,
  onAskAssistant,
}: {
  href: string;
  title: string;
  requestUrl?: string;
  isSuccess: boolean;
  onClose: () => void;
  onAskAssistant?: (question: string) => void;
}) {
  const showAsk = Boolean(isSuccess && requestUrl && onAskAssistant);
  return (
    <div className="hub-dialog-foot">
      <a href={href} target="_blank" rel="noopener noreferrer" className="hub-chip">
        Abrir PDF oficial ↗
      </a>
      <div className="hub-inline-links">
        {showAsk ? (
          <button
            type="button"
            className="hub-ai-btn"
            onClick={() => {
              onClose();
              onAskAssistant?.(`Analizá este documento oficial (${title}): ${requestUrl}`);
            }}
          >
            Seguir en Asistente IA
          </button>
        ) : null}
        <button type="button" autoFocus onClick={onClose} className="hub-chip">
          Cerrar
        </button>
      </div>
    </div>
  );
}

export function PdfSummaryModal({
  request,
  onClose,
  onAskAssistant,
}: {
  request: PdfSummaryRequest | null;
  onClose: () => void;
  onAskAssistant?: (question: string) => void;
}) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const onCloseRef = useRef(onClose);
  const [fetched, setFetched] = useState<{ key: string; state: ModalState } | null>(null);
  const requestKey = request ? `${request.url}|${request.title}|${request.context ?? ""}` : "";
  const state: ModalState = !request
    ? { kind: "idle" }
    : fetched?.key === requestKey
      ? fetched.state
      : { kind: "loading" };

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }
    dialog.setAttribute("closedby", "any");

    const handleClose = (): void => {
      dialog.returnValue = "";
      onCloseRef.current();
    };
    dialog.addEventListener("close", handleClose);

    if ("closedBy" in HTMLDialogElement.prototype) {
      return () => {
        dialog.removeEventListener("close", handleClose);
      };
    }

    let pressedOutside = false;
    const onPointerDown = (event: PointerEvent): void => {
      pressedOutside = isOutsideDialogRect(
        event.clientX,
        event.clientY,
        dialog.getBoundingClientRect(),
      );
    };
    const onPointerUp = (event: PointerEvent): void => {
      if (
        pressedOutside &&
        isOutsideDialogRect(event.clientX, event.clientY, dialog.getBoundingClientRect())
      ) {
        dialog.close();
      }
      pressedOutside = false;
    };
    dialog.addEventListener("pointerdown", onPointerDown);
    dialog.addEventListener("pointerup", onPointerUp);

    return () => {
      dialog.removeEventListener("close", handleClose);
      dialog.removeEventListener("pointerdown", onPointerDown);
      dialog.removeEventListener("pointerup", onPointerUp);
    };
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) {
      return;
    }
    if (!request) {
      if (dialog.hasAttribute("open")) {
        dialog.close();
      }
      return;
    }
    if (!dialog.hasAttribute("open")) {
      dialog.showModal();
    }
    let active = true;
    const key = `${request.url}|${request.title}|${request.context ?? ""}`;
    hubApi
      .summarizePdf(request.url, request.title, request.context ?? "")
      .then((data) => {
        if (active) {
          setFetched({ key, state: { kind: "success", data } });
        }
      })
      .catch((err: unknown) => {
        if (active) {
          const message =
            err instanceof Error && err.message
              ? err.message
              : "No se pudo leer el PDF oficial en este momento.";
          setFetched({ key, state: { kind: "error", message } });
        }
      });
    return () => {
      active = false;
    };
  }, [request]);

  const title = request?.title || "Resumen de documento oficial";
  const href = safeUrl(request?.url);

  return (
    <dialog ref={dialogRef} aria-labelledby="hub-pdf-dialog-title" className="hub-dialog">
      <div className="hub-dialog-card">
        <div className="hub-dialog-head">
          <div className="hub-dialog-title-wrap">
            <h1 id="hub-pdf-dialog-title" className="hub-dialog-title">
              {title}
            </h1>
            <div className="hub-dialog-meta">
              <ModalMeta state={state} />
            </div>
          </div>
          <button
            type="button"
            onClick={() => dialogRef.current?.close()}
            aria-label="Cerrar ventana"
            className="hub-dialog-x"
          >
            ×
          </button>
        </div>

        <div className="hub-dialog-body">
          <ModalBody state={state} />
        </div>

        <ModalFooter
          href={href}
          title={title}
          requestUrl={request?.url}
          isSuccess={state.kind === "success"}
          onClose={() => dialogRef.current?.close()}
          onAskAssistant={onAskAssistant}
        />
      </div>
    </dialog>
  );
}
