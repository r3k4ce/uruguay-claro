import { useEffect, useMemo, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import type { ChatDepth, ChatScope } from "../../api/chat";
import { ComposerPlusIcon, MicIcon, ScopeCheckIcon, SubmitGlyphs } from "../../components/NavIcons";
import { CHAT_SCOPES, DEPTH_OPTIONS, scopeLabel } from "./chatState";
import {
  filterSlashCommands,
  findSlashTrigger,
  matchSlashSubmit,
  type SlashCommand,
  type SlashMatch,
} from "./slashCommands";

interface SpeechRecResultLike {
  readonly 0?: { readonly transcript?: string };
}

interface SpeechRecEventLike {
  readonly results?: { readonly 0?: SpeechRecResultLike };
}

interface SpeechRecInstance {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  addEventListener: (type: string, cb: (event: SpeechRecEventLike) => void) => void;
}

type SpeechRecCtor = new () => SpeechRecInstance;

function getSpeechRecognitionCtor(): SpeechRecCtor | null {
  const win = window as unknown as {
    SpeechRecognition?: SpeechRecCtor;
    webkitSpeechRecognition?: SpeechRecCtor;
  };
  return win.SpeechRecognition ?? win.webkitSpeechRecognition ?? null;
}

interface ComposerFormProps {
  input: string;
  scope: ChatScope;
  depth: ChatDepth;
  isLanding: boolean;
  isStreaming: boolean;
  onInputChange: (next: string) => void;
  onScopeChange: (next: ChatScope) => void;
  onDepthChange: (next: ChatDepth) => void;
  onSlashCommand: (cmd: SlashCommand, arg: string) => void;
  onSubmit: () => void;
  onStop: () => void;
}

function ScopePopover({
  open,
  openDown,
  scope,
  depth,
  onScopeChange,
  onDepthChange,
  onClose,
}: {
  open: boolean;
  openDown: boolean;
  scope: ChatScope;
  depth: ChatDepth;
  onScopeChange: (next: ChatScope) => void;
  onDepthChange: (next: ChatDepth) => void;
  onClose: () => void;
}) {
  return (
    <div
      className={`scope-popover${openDown ? " open-down" : ""}`}
      role="menu"
      aria-label="Filtrar fuentes"
      hidden={!open}
    >
      <div className="depth-picker" role="group" aria-label="Profundidad de respuesta">
        <span className="depth-picker-label">Profundidad</span>
        <div className="depth-pills">
          {DEPTH_OPTIONS.map((opt) => (
            <button
              key={opt.value}
              type="button"
              className={`depth-pill${depth === opt.value ? " is-active" : ""}`}
              onClick={() => onDepthChange(opt.value)}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>
      <div className="scope-divider" aria-hidden="true" />
      {CHAT_SCOPES.map((item) => {
        const active = scope === item.value;
        return (
          <button
            key={item.value}
            type="button"
            className={`scope-option${active ? " is-active" : ""}`}
            role="menuitemradio"
            aria-checked={active}
            onClick={() => {
              onScopeChange(item.value);
              onClose();
            }}
          >
            <span>{item.label}</span>
            <ScopeCheckIcon />
          </button>
        );
      })}
    </div>
  );
}

function SlashPopover({
  open,
  openDown,
  query,
  matches,
  selectedIdx,
  activeScope,
  onHover,
  onSelect,
}: {
  open: boolean;
  openDown: boolean;
  query: string;
  matches: SlashMatch[];
  selectedIdx: number;
  activeScope: ChatScope;
  onHover: (idx: number) => void;
  onSelect: (match: SlashMatch) => void;
}) {
  return (
    <div
      className={`slash-popover${openDown ? " open-down" : ""}`}
      id="slash-popover"
      role="listbox"
      aria-label="Comandos rápidos"
      hidden={!open}
    >
      <div className="slash-popover-head">
        <span className="slash-popover-title">Comandos</span>
        <span className="slash-popover-hints desktop-only-inline" aria-hidden="true">
          ↑↓ navegar · Enter elegir · Esc cerrar
        </span>
      </div>
      <div className="slash-popover-list">
        {matches.length === 0 ? (
          <div className="slash-empty">Sin comandos para &quot;/{query}&quot;</div>
        ) : (
          matches.map((entry, idx) => {
            const isSel = idx === selectedIdx;
            const isActive =
              entry.item.action.type === "scope" && entry.item.action.scope === activeScope;
            return (
              <button
                key={entry.item.cmd}
                type="button"
                role="option"
                aria-selected={isSel}
                className={`slash-item${isSel ? " is-selected" : ""}`}
                onMouseEnter={() => onHover(idx)}
                onMouseDown={(e) => {
                  e.preventDefault();
                  onSelect(entry);
                }}
              >
                <span className="slash-item-left">
                  <span className="slash-cmd">/{entry.item.cmd}</span>
                  {entry.matchedAlias ? (
                    <span className="slash-alias-tag">alias: {entry.matchedAlias}</span>
                  ) : null}
                  <span className="slash-item-desc">{entry.item.desc}</span>
                </span>
                <span className="slash-item-right">
                  {isActive ? <ScopeCheckIcon /> : null}
                  <span className="slash-badge">{entry.item.badge}</span>
                </span>
              </button>
            );
          })
        )}
      </div>
    </div>
  );
}

function handleSlashKey(
  event: KeyboardEvent<HTMLTextAreaElement>,
  count: number,
  selectedIdx: number,
  onMove: (nextIdx: number) => void,
  onPick: (idx: number) => void,
  onDismiss: () => void,
): boolean {
  if (event.key === "ArrowDown") {
    event.preventDefault();
    onMove((selectedIdx + 1) % count);
    return true;
  }
  if (event.key === "ArrowUp") {
    event.preventDefault();
    onMove((selectedIdx - 1 + count) % count);
    return true;
  }
  if (event.key === "Escape") {
    event.preventDefault();
    onDismiss();
    return true;
  }
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    onPick(selectedIdx);
    return true;
  }
  return false;
}

function ComposerSubmitControls({
  voiceSupported,
  recording,
  isStreaming,
  canSubmit,
  onToggleVoice,
  onStop,
}: {
  voiceSupported: boolean;
  recording: boolean;
  isStreaming: boolean;
  canSubmit: boolean;
  onToggleVoice: () => void;
  onStop: () => void;
}) {
  return (
    <div className="composer-end">
      {voiceSupported ? (
        <button
          type="button"
          className={`voice-circle${recording ? " is-recording" : ""}`}
          aria-label="Dictar pregunta por voz"
          title="Dictar por voz"
          onClick={onToggleVoice}
        >
          <MicIcon />
        </button>
      ) : null}
      <button
        type={isStreaming ? "button" : "submit"}
        onClick={isStreaming ? onStop : undefined}
        disabled={!isStreaming && !canSubmit}
        className={`submit-circle${isStreaming ? " is-streaming" : ""}`}
        aria-label={isStreaming ? "Detener consulta" : "Enviar consulta"}
        title={isStreaming ? "Detener" : "Enviar"}
      >
        <SubmitGlyphs />
      </button>
    </div>
  );
}

export function ComposerForm({
  input,
  scope,
  depth,
  isLanding,
  isStreaming,
  onInputChange,
  onScopeChange,
  onDepthChange,
  onSlashCommand,
  onSubmit,
  onStop,
}: ComposerFormProps) {
  const [scopeOpen, setScopeOpen] = useState(false);
  const [dismissedVal, setDismissedVal] = useState<string | null>(null);
  const [slashSelected, setSlashSelected] = useState(0);
  const [recording, setRecording] = useState(false);
  const cardRef = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const recRef = useRef<SpeechRecInstance | null>(null);
  const voiceSupported = useMemo(() => getSpeechRecognitionCtor() !== null, []);

  const trigger = useMemo(
    () => (dismissedVal === input ? null : findSlashTrigger(input)),
    [dismissedVal, input],
  );
  const slashMatches = useMemo(
    () => (trigger ? filterSlashCommands(trigger.query) : []),
    [trigger],
  );
  const slashOpen = trigger !== null && !scopeOpen;
  const safeSlashIdx = slashSelected < slashMatches.length ? slashSelected : 0;

  useEffect(() => {
    const el = textareaRef.current;
    if (el) {
      el.style.height = "auto";
      el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
    }
  }, [input]);

  useEffect(() => {
    if (!scopeOpen) {
      return;
    }
    const onPointerDown = (event: MouseEvent): void => {
      if (cardRef.current && !cardRef.current.contains(event.target as Node)) {
        setScopeOpen(false);
      }
    };
    const onEsc = (event: globalThis.KeyboardEvent): void => {
      if (event.key === "Escape") {
        setScopeOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onEsc);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onEsc);
    };
  }, [scopeOpen]);

  function applySlash(entry: SlashMatch): void {
    const cmd = entry.item;
    if (cmd.kind === "arg") {
      onInputChange(`/${cmd.cmd} `);
      setDismissedVal(null);
      textareaRef.current?.focus();
      return;
    }
    onInputChange("");
    setDismissedVal(null);
    setSlashSelected(0);
    onSlashCommand(cmd, "");
  }

  function submitCurrent(): void {
    if (isStreaming) {
      return;
    }
    const direct = matchSlashSubmit(input);
    if (direct) {
      onInputChange(direct.cmd.kind === "arg" && !direct.rest ? `/${direct.cmd.cmd} ` : "");
      setDismissedVal(null);
      onSlashCommand(direct.cmd, direct.rest);
      return;
    }
    setScopeOpen(false);
    setDismissedVal(null);
    onSubmit();
  }

  function handleFormSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    submitCurrent();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>): void {
    if (slashOpen && slashMatches.length > 0) {
      const handled = handleSlashKey(
        event,
        slashMatches.length,
        safeSlashIdx,
        setSlashSelected,
        (idx) => {
          const picked = slashMatches[idx];
          if (picked) {
            applySlash(picked);
          }
        },
        () => setDismissedVal(input),
      );
      if (handled) {
        return;
      }
    }
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submitCurrent();
    }
  }

  function toggleVoice(): void {
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) {
      return;
    }
    if (recording && recRef.current) {
      recRef.current.stop();
      setRecording(false);
      return;
    }
    const rec = new Ctor();
    rec.lang = "es-UY";
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.addEventListener("result", (ev) => {
      const txt = ev.results?.[0]?.[0]?.transcript ?? "";
      if (txt) {
        onInputChange(input ? `${input} ${txt}` : txt);
      }
    });
    rec.addEventListener("end", () => setRecording(false));
    recRef.current = rec;
    setRecording(true);
    rec.start();
  }

  return (
    <div className="composer-card" ref={cardRef}>
      <ScopePopover
        open={scopeOpen}
        openDown={isLanding}
        scope={scope}
        depth={depth}
        onScopeChange={onScopeChange}
        onDepthChange={onDepthChange}
        onClose={() => setScopeOpen(false)}
      />

      <SlashPopover
        open={slashOpen}
        openDown={isLanding}
        query={trigger?.query ?? ""}
        matches={slashMatches}
        selectedIdx={safeSlashIdx}
        activeScope={scope}
        onHover={setSlashSelected}
        onSelect={applySlash}
      />

      <form className="composer-main-row" onSubmit={handleFormSubmit}>
        <button
          type="button"
          className="composer-plus-btn"
          aria-label="Filtrar fuentes"
          aria-haspopup="menu"
          aria-expanded={scopeOpen}
          title="Elegir fuentes"
          onClick={() => setScopeOpen((prev) => !prev)}
        >
          <ComposerPlusIcon />
        </button>

        <div className="composer-input-wrap">
          {scope !== "all" ? (
            <button
              type="button"
              className="active-scope-chip"
              title="Quitar filtro de fuente"
              onClick={() => onScopeChange("all")}
            >
              <span>{scopeLabel(scope)}</span>
              <span aria-hidden="true">×</span>
            </button>
          ) : null}
          <label htmlFor="prompt-input" className="sr-only">
            Escribí tu pregunta sobre Uruguay
          </label>
          <textarea
            ref={textareaRef}
            id="prompt-input"
            rows={1}
            placeholder="Escribí tu pregunta o /…"
            value={input}
            onChange={(event) => {
              setDismissedVal(null);
              setSlashSelected(0);
              onInputChange(event.target.value);
            }}
            onKeyDown={handleKeyDown}
          />
        </div>

        <ComposerSubmitControls
          voiceSupported={voiceSupported}
          recording={recording}
          isStreaming={isStreaming}
          canSubmit={Boolean(input.trim())}
          onToggleVoice={toggleVoice}
          onStop={onStop}
        />
      </form>
    </div>
  );
}
