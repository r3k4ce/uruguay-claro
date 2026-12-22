import { useEffect, useRef, useState, type ReactNode } from "react";
import type { HealthResponse } from "../api/client";
import { applyTheme, readInitialTheme, type ThemeMode } from "../lib/theme";
import { TOOLS_CATALOG } from "../lib/toolsCatalog";
import {
  BrandMark,
  ChevronDownIcon,
  CloseIcon,
  DrawerToggleIcon,
  NewThreadIcon,
  ThemeIcons,
} from "./BrandMark";
import { HubLink } from "./HubLink";

const HUB_NAV_ITEMS = [
  { href: "/", label: "Buscar" },
  { href: "/organismos", label: "Organismos" },
  { href: "/proveedores", label: "Proveedores" },
  { href: "/personas", label: "Legisladores" },
  { href: "/jutep", label: "JUTEP" },
] as const;

interface AppShellProps {
  health: HealthResponse | null;
  activeNavHref?: string;
  onNavigate?: (to: string) => void;
  children: ReactNode;
}

function formatBackendStatus(health: HealthResponse | null): string {
  if (!health) {
    return "Backend: verificando...";
  }
  return `Backend: ${health.project} ${health.status}`;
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
        <HubLink
          href="/herramientas"
          role="menuitem"
          onNavigate={handleSelect}
          className="topbar-menu-item"
        >
          <span className="topbar-menu-title">Ver todas las herramientas</span>
          <span className="topbar-menu-sub">Índice agrupado por categoría</span>
        </HubLink>
        {TOOLS_CATALOG.map((tool) => (
          <HubLink
            key={tool.routeName}
            href={tool.href}
            role="menuitem"
            onNavigate={handleSelect}
            className="topbar-menu-item"
          >
            <span className="topbar-menu-title">{tool.title}</span>
            <span className="topbar-menu-sub">{tool.subtitle.slice(0, 48)}</span>
          </HubLink>
        ))}
      </div>
    </div>
  );
}

function SidebarDrawer({
  open,
  activeNavHref,
  statusText,
  onClose,
  onNavigate,
  onToggleTheme,
}: {
  open: boolean;
  activeNavHref: string;
  statusText: string;
  onClose: () => void;
  onNavigate?: (to: string) => void;
  onToggleTheme: () => void;
}) {
  function go(to: string): void {
    onClose();
    onNavigate?.(to);
  }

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

        <HubLink href="/asistente" onNavigate={go} className="new-thread-btn">
          <NewThreadIcon />
          <span>Nueva consulta</span>
        </HubLink>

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
                <span>{item.label}</span>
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
              <span>Asistente IA</span>
            </HubLink>
            <HubLink
              href="/herramientas"
              onNavigate={go}
              className={`side-nav-item${activeNavHref === "/herramientas" ? " is-active" : ""}`}
            >
              <span>Herramientas</span>
            </HubLink>
            {TOOLS_CATALOG.map((tool) => (
              <HubLink
                key={tool.routeName}
                href={tool.href}
                onNavigate={go}
                className="side-nav-item"
              >
                <span>{tool.title}</span>
              </HubLink>
            ))}
          </nav>
        </div>

        <div className="sidebar-footer">
          <HubLink
            href="/fuentes"
            onNavigate={go}
            className="sidebar-trust-btn"
            title={statusText}
          >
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

export default function AppShell({
  health,
  activeNavHref = "/",
  onNavigate,
  children,
}: AppShellProps) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [theme, setTheme] = useState<ThemeMode>(readInitialTheme);
  const statusText = formatBackendStatus(health);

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
        statusText={statusText}
        onClose={() => setDrawerOpen(false)}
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
          </nav>

          <div className="topbar-right mobile-only-flex">
            <HubLink
              href="/asistente"
              onNavigate={onNavigate}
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

        <main className="hub-pane">
          <div className="hub-container">{children}</div>
        </main>
      </div>
    </div>
  );
}
