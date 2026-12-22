import type { ReactNode } from "react";
import type { HealthResponse } from "../api/client";

const NAV_ITEMS = [
  { href: "/", label: "Inicio" },
  { href: "/organismos", label: "Organismos" },
  { href: "/proveedores", label: "Proveedores" },
  { href: "/personas", label: "Personas" },
  { href: "/jutep", label: "JUTEP" },
] as const;

interface AppShellProps {
  health: HealthResponse | null;
  children: ReactNode;
}

function formatBackendStatus(health: HealthResponse | null): string {
  if (!health) {
    return "Backend: verificando...";
  }
  return `Backend: ${health.project} ${health.status}`;
}

export default function AppShell({ health, children }: AppShellProps) {
  const isOk = health?.status === "ok";
  const badgeClass = isOk
    ? "border-emerald-200 bg-emerald-50 text-emerald-800"
    : "border-slate-200 bg-slate-100 text-slate-700";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-6">
            <a href="/" className="text-lg font-semibold tracking-tight text-slate-900">
              Uruguay Claro
            </a>
            <nav aria-label="Navegación principal" className="flex flex-wrap gap-4 text-sm">
              {NAV_ITEMS.map((item) => (
                <a
                  key={item.href}
                  href={item.href}
                  className="font-medium text-slate-600 transition-colors hover:text-slate-900"
                >
                  {item.label}
                </a>
              ))}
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
      <main className="mx-auto max-w-6xl px-6 py-10">{children}</main>
    </div>
  );
}
