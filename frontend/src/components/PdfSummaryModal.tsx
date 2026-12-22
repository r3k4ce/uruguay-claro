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
    <div className="space-y-3 text-sm leading-6 text-slate-800">
      {blocks.map((block, idx) =>
        block.kind === "list" ? (
          <ul key={`list-${idx}`} className="list-disc space-y-1.5 pl-5">
            {block.items.map((item, itemIdx) => (
              <li key={`item-${itemIdx}`}>{item}</li>
            ))}
          </ul>
        ) : (
          <p key={`p-${idx}`}>{block.text}</p>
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
    <details
      open={defaultOpen}
      className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm"
    >
      <summary className="cursor-pointer font-medium text-slate-800">
        Ver texto literal extraído (C.I. enmascarada)
      </summary>
      <pre className="mt-3 max-h-72 overflow-auto font-mono text-xs leading-5 whitespace-pre-wrap text-slate-700">
        {extracto}
      </pre>
    </details>
  );
}

function SuccessBody({ data }: { data: PdfSummaryResponse }) {
  const { aviso, resumen, extracto_literal: extracto, modo } = data;
  if (!aviso && !resumen && !extracto) {
    return <Notice>No se obtuvo texto legible del documento.</Notice>;
  }
  return (
    <div className="space-y-4">
      {aviso ? <Notice tone={modo === "ia" ? "info" : "warn"}>{aviso}</Notice> : null}
      {resumen ? <SummaryContent text={resumen} /> : null}
      <LiteralExtractDetails extracto={extracto} defaultOpen={!resumen} />
    </div>
  );
}

function ModalBody({ state }: { state: ModalState }) {
  if (state.kind === "loading" || state.kind === "idle") {
    return (
      <p className="py-6 text-sm text-slate-600">
        Descargando texto del PDF oficial (cédulas enmascaradas)…
      </p>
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
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 bg-slate-50 px-6 py-4">
      <a
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center rounded-full border border-slate-300 bg-white px-3.5 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
      >
        Abrir PDF oficial ↗
      </a>
      <div className="flex flex-wrap items-center gap-2">
        {showAsk ? (
          <button
            type="button"
            onClick={() => {
              onClose();
              onAskAssistant?.(`Analizá este documento oficial (${title}): ${requestUrl}`);
            }}
            className="inline-flex items-center rounded-full border border-cyan-300 bg-cyan-50 px-4 py-1.5 text-sm font-medium text-cyan-900 hover:bg-cyan-100"
          >
            Seguir en Asistente IA
          </button>
        ) : null}
        <button
          type="button"
          autoFocus
          onClick={onClose}
          className="inline-flex items-center rounded-full border border-slate-300 bg-white px-4 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100"
        >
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
    <dialog
      ref={dialogRef}
      aria-labelledby="hub-pdf-dialog-title"
      className="m-auto w-[min(92vw,44rem)] max-w-none rounded-2xl border border-slate-200 bg-white p-0 text-slate-900 shadow-2xl"
    >
      <div className="flex max-h-[85dvh] flex-col">
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-4">
          <div className="min-w-0">
            <h1 id="hub-pdf-dialog-title" className="text-lg font-semibold text-slate-900">
              {title}
            </h1>
            <div className="mt-2 flex flex-wrap gap-1.5">
              <ModalMeta state={state} />
            </div>
          </div>
          <button
            type="button"
            onClick={() => dialogRef.current?.close()}
            aria-label="Cerrar ventana"
            className="rounded-lg px-2.5 py-1 text-xl leading-none text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            ×
          </button>
        </div>

        <div className="overflow-y-auto px-6 py-5">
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
