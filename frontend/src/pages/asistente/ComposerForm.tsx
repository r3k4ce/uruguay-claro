import type { FormEvent, KeyboardEvent } from "react";
import type { ChatDepth, ChatMode, ChatScope } from "../../api/chat";
import { CHAT_SCOPES } from "./chatState";

interface ComposerFormProps {
  input: string;
  scope: ChatScope;
  mode: ChatMode;
  depth: ChatDepth;
  isStreaming: boolean;
  onInputChange: (next: string) => void;
  onScopeChange: (next: ChatScope) => void;
  onModeChange: (next: ChatMode) => void;
  onDepthChange: (next: ChatDepth) => void;
  onSubmit: () => void;
  onStop: () => void;
}

export function ComposerForm({
  input,
  scope,
  mode,
  depth,
  isStreaming,
  onInputChange,
  onScopeChange,
  onModeChange,
  onDepthChange,
  onSubmit,
  onStop,
}: ComposerFormProps) {
  function handleFormSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (!isStreaming) {
      onSubmit();
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>): void {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (!isStreaming) {
        onSubmit();
      }
    }
  }

  return (
    <form
      onSubmit={handleFormSubmit}
      className="space-y-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs"
    >
      <div className="flex flex-wrap items-end gap-3 text-xs">
        <label className="flex flex-col gap-1 font-medium text-slate-700">
          Alcance de fuentes
          <select
            value={scope}
            onChange={(event) => onScopeChange(event.target.value as ChatScope)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
          >
            {CHAT_SCOPES.map((item) => (
              <option key={item.value} value={item.value}>
                {item.label}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 font-medium text-slate-700">
          Modo
          <select
            value={mode}
            onChange={(event) => onModeChange(event.target.value as ChatMode)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
          >
            <option value="simple">Simple</option>
            <option value="detallado">Detallado</option>
          </select>
        </label>

        <label className="flex flex-col gap-1 font-medium text-slate-700">
          Profundidad
          <select
            value={depth}
            onChange={(event) => onDepthChange(event.target.value as ChatDepth)}
            className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800"
          >
            <option value="auto">Auto</option>
            <option value="rapido">Rápido</option>
            <option value="fondo">A fondo</option>
          </select>
        </label>
      </div>

      <label className="block text-xs font-medium text-slate-700">
        Tu consulta
        <textarea
          value={input}
          rows={3}
          placeholder="Preguntá sobre una norma, un organismo, un trámite o pedí que explique una ficha con citas oficiales…"
          onChange={(event) => onInputChange(event.target.value)}
          onKeyDown={handleKeyDown}
          className="mt-1 w-full resize-y rounded-xl border border-slate-300 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:border-cyan-600 focus:outline-none"
        />
      </label>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-slate-500">
          Enter envía · Shift+Enter agrega línea. Verificá siempre las citas oficiales.
        </p>
        <div className="flex items-center gap-2">
          {isStreaming ? (
            <button
              type="button"
              onClick={onStop}
              className="rounded-full border border-rose-300 bg-rose-50 px-4 py-1.5 text-xs font-semibold text-rose-800 hover:bg-rose-100"
            >
              Detener
            </button>
          ) : null}
          <button
            type="submit"
            disabled={isStreaming || !input.trim()}
            className="rounded-full bg-cyan-800 px-4 py-1.5 text-xs font-semibold text-white hover:bg-cyan-900 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            Consultar
          </button>
        </div>
      </div>
    </form>
  );
}
