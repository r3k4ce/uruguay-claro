import { useEffect, useRef, useState, type ReactNode } from "react";
import type { HealthResponse } from "../api/client";
import {
  deleteThread,
  loadThreads,
  subscribeThreads,
  type StoredThread,
} from "../lib/assistantStorage";
import {
  applyTheme,
  readInitialTheme,
  subscribeTheme,
  type ThemeMode,
} from "../lib/theme";
import { TOOLS_CATALOG } from "../lib/toolsCatalog";
import {
  BrandMark,
  ChevronDownIcon,
  CloseIcon,
  DrawerToggleIcon,
  NewThreadIcon,
  ThemeIcons,
} from "./BrandMark";
import { CommandPalette } from "./CommandPalette";
import { HubLink } from "./HubLink";
import { NavIcon } from "./NavIcons";
import { ToastHost } from "./ToastHost";

export type ShellPaneKind = "hub" | "asistente" | "explorer";

const HUB_NAV_ITEMS = [
  { href: "/", label: "Buscar", sidebarLabel: "Buscar", icon: "home" },
  { href: "/organismos", label: "Organismos", sidebarLabel: "Organismos", icon: "organismos" },
  { href: "/proveedores", label: "Proveedores", sidebarLabel: "Proveedores", icon: "proveedores" },
  { href: "/personas", label: "Legisladores", sidebarLabel: "Legisladores", icon: "personas" },
  { href: "/jutep", label: "JUTEP", sidebarLabel: "JUTEP (DDJJ)", icon: "jutep" },
] as const;

const SIDEBAR_MORE_ROUTES = new Set(["semana", "calculadoras"]);

interface AppShellProps {
  health: HealthResponse | null;
  activeNavHref?: string;
  activeToolHref?: string;
  paneKind?: ShellPaneKind;
  onNavigate?: (to: string) => void;
  children: ReactNode;
}

function formatBackendStatus(health: HealthResponse | null): string {
  if (!health) {
    return "Backend: verificando...";
  }
  return `Backend: ${health.project} ${health.status}`;
}

function newThreadHref(): string {
  return `/asistente?new=${Date.now()}`;
}

function TopbarMoreMenu({
  isActive,
  onNavigate,
}: {
  isActive: boolean;
  onNavigate?: (to: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onPointerDown = (event: MouseEvent): void => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  function handleSelect(href: string): void {
    setOpen(false);
    onNavigate?.(href);
  }

  return (
    <div className="topbar-more-wrap" ref={wrapRef}>
      <button
        type="button"
        className={`topbar-link topbar-more-btn${isActive ? " is-active" : ""}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-current={isActive ? "page" : undefined}
        onClick={() => setOpen((prev) => !prev)}
      >
        <span>Más herramientas</span>
        <ChevronDownIcon />
      </button>
      <div className="topbar-more-menu" role="menu" aria-label="Más herramientas" hidden={!open}>
        {TOOLS_CATALOG.map((tool) => (
          <HubLink
            key={tool.routeName}
            href={tool.href}
            role="menuitem"
            onNavigate={handleSelect}
            className="topbar-menu-item"
          >
            <span className="topbar-menu-title">{tool.shortTitle}</span>
            <span className="topbar-menu-sub">{tool.shortSub}</span>
          </HubLink>
        ))}
        <HubLink
          href="/herramientas"
          role="menuitem"
          onNavigate={handleSelect}
          className="topbar-menu-item"
        >
          <span className="topbar-menu-title">Ver todas</span>
          <span className="topbar-menu-sub">Índice por categoría</span>
        </HubLink>
      </div>
    </div>
  );
}

function SidebarHistoryList({
  threads,
  onSelectThread,
  onDeleteThread,
}: {
  threads: StoredThread[];
  onSelectThread: (id: string) => void;
  onDeleteThread: (id: string) => void;
}) {
  return (
    <div className="sidebar-history">
      <div className="sidebar-section-title">Consultas recientes</div>
      <div className="history-list" id="history-list">
        {threads.length === 0 ? (
          <p className="history-empty">Tus consultas recientes aparecen acá.</p>
        ) : (
          threads.map((thread) => (
            <div key={thread.id} className="history-item">
              <button
                type="button"
                className="history-item-btn"
                title={thread.title}
                onClick={() => onSelectThread(thread.id)}
              >
                {thread.title}
              </button>
              <button
                type="button"
                className="history-del"
                title="Eliminar"
                aria-label={`Eliminar consulta ${thread.title}`}
                onClick={() => onDeleteThread(thread.id)}
              >
                ×
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

function SidebarDrawer({
  open,
  activeNavHref,
  activeToolHref,
  statusText,
  threads,
  onClose,
  onOpenCmd,
  onNavigate,
  onToggleTheme,
}: {
  open: boolean;
  activeNavHref: string;
  activeToolHref?: string;
  statusText: string;
  threads: StoredThread[];
  onClose: () => void;
  onOpenCmd: () => void;
  onNavigate?: (to: string) => void;
  onToggleTheme: () => void;
}) {
  function go(to: string): void {
    onClose();
    onNavigate?.(to);
  }

  const quickTools = TOOLS_CATALOG.filter((t) => SIDEBAR_MORE_ROUTES.has(t.routeName));
  const exploreTools = TOOLS_CATALOG.filter((t) => !SIDEBAR_MORE_ROUTES.has(t.routeName));

  return (
    <>
      <div className="backdrop" hidden={!open} onClick={onClose} />
      <aside className="sidebar" aria-label="Menú e historial de consultas">
        <div className="sidebar-top">
          <HubLink href="/" onNavigate={go} className="brand-btn" title="Uruguay Claro — Inicio">
            <BrandMark size={22} />
            <span className="brand-text">Uruguay Claro</span>
          </HubLink>
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Cerrar menú">
            <CloseIcon />
          </button>
        </div>

        <HubLink
          href={newThreadHref()}
          onNavigate={() => go(newThreadHref())}
          className="new-thread-btn"
        >
          <NewThreadIcon />
          <span>Nueva consulta</span>
        </HubLink>

        <button
          type="button"
          className="cmd-trigger-btn"
          title="Buscar (Ctrl/⌘ + K)"
          onClick={() => {
            onClose();
            onOpenCmd();
          }}
        >
          <NavIcon name="home" size={15} />
          <span>Buscar…</span>
          <kbd className="kbd-hint desktop-only-inline">⌘K</kbd>
        </button>

        <div className="sidebar-scroll">
          <nav className="sidebar-nav" aria-label="Menú lateral">
            <div className="sidebar-section-title">Hub del Estado</div>
            {HUB_NAV_ITEMS.map((item) => (
              <HubLink
                key={item.href}
                href={item.href}
                onNavigate={go}
                className={`side-nav-item${activeNavHref === item.href ? " is-active" : ""}`}
              >
                <NavIcon name={item.icon} />
                <span>{item.sidebarLabel}</span>
              </HubLink>
            ))}

            <div className="sidebar-section-title" style={{ marginTop: 10 }}>
              Más herramientas
            </div>
            <HubLink
              href="/asistente"
              onNavigate={go}
              className={`side-nav-item${activeNavHref === "/asistente" ? " is-active" : ""}`}
            >
              <NavIcon name="asistente" />
              <span>Asistente IA</span>
            </HubLink>
            {quickTools.map((tool) => (
              <HubLink
                key={tool.routeName}
                href={tool.href}
                onNavigate={go}
                className={`side-nav-item${activeToolHref === tool.href ? " is-active" : ""}`}
                aria-current={activeToolHref === tool.href ? "page" : undefined}
              >
                <NavIcon name={tool.routeName} />
                <span>{tool.shortTitle}</span>
              </HubLink>
            ))}

            <div className="sidebar-section-title" style={{ marginTop: 10 }}>
              Explorar el Estado
            </div>
            {exploreTools.map((tool) => (
              <HubLink
                key={tool.routeName}
                href={tool.href}
                onNavigate={go}
                className={`side-nav-item${activeToolHref === tool.href ? " is-active" : ""}`}
                aria-current={activeToolHref === tool.href ? "page" : undefined}
              >
                <NavIcon name={tool.routeName} />
                <span>{tool.shortTitle}</span>
              </HubLink>
            ))}
          </nav>

          <SidebarHistoryList
            threads={threads}
            onSelectThread={(id) => go(`/asistente?thread=${encodeURIComponent(id)}`)}
            onDeleteThread={(id) => deleteThread(id)}
          />
        </div>

        <div className="sidebar-footer">
          <HubLink href="/fuentes" onNavigate={go} className="sidebar-trust-btn" title={statusText}>
            <span className="live-dot" aria-hidden="true" />
            <span>Información oficial de Uruguay</span>
          </HubLink>
          <button
            type="button"
            className="icon-btn"
            onClick={onToggleTheme}
            title="Cambiar tema"
            aria-label="Cambiar tema claro/oscuro"
          >
            <ThemeIcons size={16} />
          </button>
        </div>
      </aside>
    </>
  );
}

function WorkspacePane({ paneKind, children }: { paneKind: ShellPaneKind; children: ReactNode }) {
  if (paneKind === "asistente") {
    return (
      <section className="view-pane is-active" id="view-asistente" aria-label="Asistente IA">
        {children}
      </section>
    );
  }
  if (paneKind === "explorer") {
    return (
      <section className="view-pane explorer-pane is-active">
        <div className="explorer-inner">{children}</div>
      </section>
    );
  }
  return (
    <main className="view-pane hub-pane is-active" id="view-hub">
      <div className="hub-container">{children}</div>
    </main>
  );
}

export default function AppShell({
  health,
  activeNavHref = "/",
  activeToolHref,
  paneKind = "hub",
  onNavigate,
  children,
}: AppShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [cmdOpen, setCmdOpen] = useState(false);
  const [theme, setTheme] = useState<ThemeMode>(readInitialTheme);
  const [threads, setThreads] = useState<StoredThread[]>(loadThreads);
  const statusText = formatBackendStatus(health);

  useEffect(() => subscribeTheme(setTheme), []);
  useEffect(() => subscribeThreads(() => setThreads(loadThreads())), []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent): void => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setDrawerOpen(false);
        setCmdOpen((prev) => !prev);
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, []);

  function toggleTheme(): void {
    const next: ThemeMode = theme === "dark" ? "light" : "dark";
    setTheme(next);
    applyTheme(next);
  }

  return (
    <div className={`app-shell${drawerOpen ? " drawer-open" : ""}`} id="app-shell">
      <SidebarDrawer
        open={drawerOpen}
        activeNavHref={activeNavHref}
        activeToolHref={activeToolHref}
        statusText={statusText}
        threads={threads}
        onClose={() => setDrawerOpen(false)}
        onOpenCmd={() => setCmdOpen(true)}
        onNavigate={onNavigate}
        onToggleTheme={toggleTheme}
      />

      <div className="workspace" id="workspace">
        <header className="topbar" id="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="icon-btn"
              onClick={() => setDrawerOpen(true)}
              aria-label="Abrir menú"
              title="Menú e historial"
            >
              <DrawerToggleIcon />
            </button>

            <button
              type="button"
              className="icon-btn desktop-only-flex"
              onClick={toggleTheme}
              title="Cambiar tema"
              aria-label="Cambiar tema claro/oscuro"
            >
              <ThemeIcons size={17} />
            </button>

            <span className="topbar-divider desktop-only-block" aria-hidden="true" />

            <HubLink
              href="/"
              onNavigate={onNavigate}
              className="topbar-brand desktop-only-flex"
              title="Uruguay Claro — Inicio"
            >
              <BrandMark size={20} />
              <span className="brand-text">Uruguay Claro</span>
            </HubLink>
          </div>

          <HubLink
            href="/"
            onNavigate={onNavigate}
            className="topbar-brand mobile-only-flex mobile-center-brand"
            aria-label="Uruguay Claro — Inicio"
          >
            <span className="brand-text">Uruguay Claro</span>
          </HubLink>

          <nav className="topbar-nav desktop-only-flex" aria-label="Navegación principal">
            {HUB_NAV_ITEMS.map((item) => {
              const isActive = activeNavHref === item.href;
              return (
                <HubLink
                  key={item.href}
                  href={item.href}
                  onNavigate={onNavigate}
                  aria-current={isActive ? "page" : undefined}
                  className={`topbar-link${isActive ? " is-active" : ""}`}
                >
                  {item.label}
                </HubLink>
              );
            })}
            <HubLink
              href="/asistente"
              onNavigate={onNavigate}
              aria-current={activeNavHref === "/asistente" ? "page" : undefined}
              className={`topbar-link topbar-ai-link${activeNavHref === "/asistente" ? " is-active" : ""}`}
            >
              Asistente IA
            </HubLink>
            <TopbarMoreMenu isActive={activeNavHref === "/herramientas"} onNavigate={onNavigate} />
            {paneKind === "asistente" ? (
              <HubLink
                href="/asistente?new=1"
                onNavigate={() => onNavigate?.(newThreadHref())}
                className="icon-btn topbar-new-btn"
                title="Nueva consulta"
                aria-label="Nueva consulta"
              >
                <NewThreadIcon />
              </HubLink>
            ) : null}
          </nav>

          <div className="topbar-right mobile-only-flex">
            <HubLink
              href="/asistente?new=1"
              onNavigate={() => onNavigate?.(newThreadHref())}
              className="icon-btn"
              aria-label="Nueva consulta"
              title="Nueva consulta"
            >
              <NewThreadIcon />
            </HubLink>
          </div>
        </header>

        <span className="sr-only" role="status" aria-live="polite" aria-atomic="true">
          {statusText}
        </span>

        <WorkspacePane paneKind={paneKind}>{children}</WorkspacePane>
      </div>

      <CommandPalette
        open={cmdOpen}
        onClose={() => setCmdOpen(false)}
        onNavigate={(to) => onNavigate?.(to)}
        onToggleTheme={toggleTheme}
      />
      <ToastHost />
    </div>
  );
}
