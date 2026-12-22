import type { ReactNode } from "react";
import type { HealthResponse } from "../api/client";
import { HubLink } from "./HubLink";

const NAV_ITEMS = [
  { href: "/", label: "Inicio" },
  { href: "/organismos", label: "Organismos" },
  { href: "/proveedores", label: "Proveedores" },
  { href: "/personas", label: "Personas" },
  { href: "/jutep", label: "JUTEP" },
  { href: "/herramientas", label: "Herramientas" },
  { href: "/asistente", label: "Asistente IA" },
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

export default function AppShell({
  health,
  activeNavHref = "/",
  onNavigate,
  children,
}: AppShellProps) {
  const isOk = health?.status === "ok";
  const badgeClass = isOk
    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
    : "border-slate-200 bg-slate-100 text-slate-700";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex flex-wrap items-center gap-6">
            <HubLink
              href="/"
              onNavigate={onNavigate}
              className="text-lg font-semibold tracking-tight text-slate-900"
            >
              Uruguay Claro
            </HubLink>
            <nav aria-label="Navegación principal" className="flex flex-wrap gap-5 text-sm">
              {NAV_ITEMS.map((item) => {
                const isActive = activeNavHref === item.href;
                return (
                  <HubLink
                    key={item.href}
                    href={item.href}
                    onNavigate={onNavigate}
                    aria-current={isActive ? "page" : undefined}
                    className="hub-nav-link font-medium text-slate-600 transition-colors hover:text-slate-900"
                  >
                    {item.label}
                  </HubLink>
                );
              })}
            </nav>
          </div>
          <p
            role="status"
            aria-live="polite"
            aria-atomic="true"
            className={`rounded-full border px-3 py-1 text-xs font-medium ${badgeClass}`}
          >
            {formatBackendStatus(health)}
          </p>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-6 py-8">{children}</main>
    </div>
  );
}
