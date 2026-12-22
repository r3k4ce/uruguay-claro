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
    <form onSubmit={handleFormSubmit} className="composer-card uc-inline-stack" style={{ padding: "14px 16px" }}>
      <label className="uc-inline-stack" style={{ gap: 6, fontSize: 12.5, color: "var(--ink-muted)" }}>
        <span>Tu consulta</span>
        <textarea
          value={input}
          rows={3}
          placeholder="Preguntá sobre una norma, un organismo, un trámite o pedí que explique una ficha con citas oficiales…"
          onChange={(event) => onInputChange(event.target.value)}
          onKeyDown={handleKeyDown}
          className="uc-textarea"
        />
      </label>

      <div className="hub-section-head" style={{ marginBottom: 0, alignItems: "center" }}>
        <div className="uc-toolbar">
          <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "var(--ink-muted)" }}>
            Alcance de fuentes
            <select
              value={scope}
              onChange={(event) => onScopeChange(event.target.value as ChatScope)}
              className="uc-select"
            >
              {CHAT_SCOPES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>

          <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "var(--ink-muted)" }}>
            Modo
            <select
              value={mode}
              onChange={(event) => onModeChange(event.target.value as ChatMode)}
              className="uc-select"
            >
              <option value="simple">Simple</option>
              <option value="detallado">Detallado</option>
            </select>
          </label>

          <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12, color: "var(--ink-muted)" }}>
            Profundidad
            <select
              value={depth}
              onChange={(event) => onDepthChange(event.target.value as ChatDepth)}
              className="uc-select"
            >
              <option value="auto">Auto</option>
              <option value="rapido">Rápido</option>
              <option value="fondo">A fondo</option>
            </select>
          </label>
        </div>

        <div className="hub-inline-links">
          {isStreaming ? (
            <button type="button" onClick={onStop} className="uc-stop-btn">
              Detener
            </button>
          ) : null}
          <button
            type="submit"
            disabled={isStreaming || !input.trim()}
            className="uc-send-btn"
          >
            Consultar
          </button>
        </div>
      </div>
    </form>
  );
}
