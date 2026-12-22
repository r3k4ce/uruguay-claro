import { Fragment, useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
import { loadThreads, subscribeThreads, type StoredThread } from "../lib/assistantStorage";
import { TOOLS_CATALOG } from "../lib/toolsCatalog";

interface CmdEntry {
  group: string;
  label: string;
  sub: string;
  run: () => void;
}

const HUB_CMD_LINKS = [
  { label: "Buscar en el Hub", sub: "Inicio", href: "/" },
  { label: "Organismos públicos", sub: "Directorio", href: "/organismos" },
  { label: "Proveedores del Estado", sub: "RUPE / ARCE", href: "/proveedores" },
  { label: "Legisladores", sub: "Senado y Diputados", href: "/personas" },
  { label: "Declaraciones JUTEP", sub: "Bienes y omisos", href: "/jutep" },
] as const;

function buildEntries(
  rawQuery: string,
  threads: StoredThread[],
  onNavigate: (to: string) => void,
  onToggleTheme: () => void,
): CmdEntry[] {
  const q = rawQuery.trim().toLowerCase();
  const hubItems: CmdEntry[] = HUB_CMD_LINKS.map((item) => ({
    group: "Hub del Estado",
    label: item.label,
    sub: item.sub,
    run: () => onNavigate(item.href),
  }));
  const actionItems: CmdEntry[] = [
    {
      group: "Acciones",
      label: "Nueva consulta",
      sub: "Asistente IA",
      run: () => onNavigate(`/asistente?new=${Date.now()}`),
    },
    {
      group: "Acciones",
      label: "Cambiar tema claro / oscuro",
      sub: "Apariencia",
      run: onToggleTheme,
    },
    ...TOOLS_CATALOG.map((tool) => ({
      group: "Acciones",
      label: `Ir a ${tool.shortTitle}`,
      sub: tool.shortSub,
      run: () => onNavigate(tool.href),
    })),
  ];
  const threadItems: CmdEntry[] = threads.slice(0, 10).map((t) => ({
    group: "Consultas recientes",
    label: t.title,
    sub: `${t.turns.length} preg.`,
    run: () => onNavigate(`/asistente?thread=${encodeURIComponent(t.id)}`),
  }));

  const all = [...hubItems, ...actionItems, ...threadItems];
  if (!q) {
    return all;
  }
  return all.filter(
    (it) =>
      it.label.toLowerCase().includes(q) ||
      it.sub.toLowerCase().includes(q) ||
      it.group.toLowerCase().includes(q),
  );
}

function CmdResultsList({
  entries,
  selectedIdx,
  onSelect,
}: {
  entries: CmdEntry[];
  selectedIdx: number;
  onSelect: (entry: CmdEntry) => void;
}) {
  if (entries.length === 0) {
    return (
      <p className="surface-muted" style={{ padding: 16, textAlign: "center" }}>
        Sin coincidencias.
      </p>
    );
  }
  return (
    <>
      {entries.map((entry, idx) => {
        const showGroup = idx === 0 || entries[idx - 1]?.group !== entry.group;
        return (
          <Fragment key={`${entry.group}-${entry.label}-${idx}`}>
            {showGroup ? <div className="cmd-group-label">{entry.group}</div> : null}
            <button
              type="button"
              role="option"
              aria-selected={idx === selectedIdx}
              className={`cmd-item${idx === selectedIdx ? " is-active" : ""}`}
              onClick={() => onSelect(entry)}
            >
              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                {entry.label}
              </span>
              <span className="cmd-item-sub">{entry.sub}</span>
            </button>
          </Fragment>
        );
      })}
    </>
  );
}

export function CommandPalette({
  open,
  onClose,
  onNavigate,
  onToggleTheme,
}: {
  open: boolean;
  onClose: () => void;
  onNavigate: (to: string) => void;
  onToggleTheme: () => void;
}) {
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(0);
  const [threads, setThreads] = useState<StoredThread[]>(loadThreads);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    return subscribeThreads(() => {
      setThreads(loadThreads());
    });
  }, []);

  useEffect(() => {
    if (!open) {
      return;
    }
    const raf = window.requestAnimationFrame(() => {
      inputRef.current?.focus();
    });
    return () => window.cancelAnimationFrame(raf);
  }, [open]);

  const entries = useMemo(
    () => buildEntries(query, threads, onNavigate, onToggleTheme),
    [onNavigate, onToggleTheme, query, threads],
  );
  const safeSelected = selected < entries.length ? selected : 0;

  function runEntry(entry: CmdEntry): void {
    setQuery("");
    setSelected(0);
    onClose();
    entry.run();
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key === "Escape") {
      event.preventDefault();
      onClose();
      return;
    }
    if (event.key === "ArrowDown" && entries.length > 0) {
      event.preventDefault();
      setSelected((safeSelected + 1) % entries.length);
      return;
    }
    if (event.key === "ArrowUp" && entries.length > 0) {
      event.preventDefault();
      setSelected((safeSelected - 1 + entries.length) % entries.length);
      return;
    }
    if (event.key === "Enter") {
      const target = entries[safeSelected];
      if (target) {
        event.preventDefault();
        runEntry(target);
      }
    }
  }

  return (
    <div
      className="modal-overlay cmd-overlay"
      id="cmd-palette"
      hidden={!open}
      role="dialog"
      aria-modal="true"
      aria-label="Búsqueda rápida"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div className="cmd-sheet">
        <div className="cmd-input-row">
          <svg
            viewBox="0 0 20 20"
            width="17"
            height="17"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            aria-hidden="true"
          >
            <circle cx="9" cy="9" r="5" />
            <path d="m13 13 3.2 3.2" />
          </svg>
          <input
            ref={inputRef}
            type="search"
            id="cmd-input"
            className="cmd-input"
            placeholder="Buscá una ley, una consulta reciente o una sección…"
            autoComplete="off"
            value={query}
            onChange={(event) => {
              setQuery(event.target.value);
              setSelected(0);
            }}
            onKeyDown={handleKeyDown}
          />
          <kbd className="kbd-hint">ESC</kbd>
        </div>
        <div className="cmd-results" id="cmd-results" role="listbox">
          <CmdResultsList entries={entries} selectedIdx={safeSelected} onSelect={runEntry} />
        </div>
      </div>
    </div>
  );
}
