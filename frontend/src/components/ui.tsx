import { Fragment, type ReactNode } from "react";
import type { CurrencyTotal, TraceMeta } from "../api/types";
import { fmtDate, fmtInt, fmtMoney, pluralAdj, safeUrl, type BadgeTone } from "../lib/format";
import { HubLink } from "./HubLink";

const BADGE_CLASSES = new Map<BadgeTone, string>([
  ["neutral", "border-slate-200 bg-slate-100 text-slate-700"],
  ["accent", "border-cyan-200 bg-cyan-50 text-cyan-800"],
  ["ok", "border-emerald-200 bg-emerald-50 text-emerald-800"],
  ["warn", "border-amber-200 bg-amber-50 text-amber-800"],
  ["danger", "border-rose-200 bg-rose-50 text-rose-800"],
]);

type NoticeTone = "info" | "warn" | "privacy" | "danger";

const NOTICE_CLASSES = new Map<NoticeTone, string>([
  ["info", "border-slate-200 bg-slate-50 text-slate-700"],
  ["warn", "border-amber-200 bg-amber-50 text-amber-900"],
  ["privacy", "border-cyan-200 bg-cyan-50 text-cyan-900"],
  ["danger", "border-rose-200 bg-rose-50 text-rose-900"],
]);

export function Badge({
  tone = "neutral",
  title,
  children,
}: {
  tone?: BadgeTone;
  title?: string;
  children: ReactNode;
}) {
  const cls = BADGE_CLASSES.get(tone) ?? "border-slate-200 bg-slate-100 text-slate-700";
  return (
    <span
      title={title}
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${cls}`}
    >
      {children}
    </span>
  );
}

export function KpiCard({
  label,
  value,
  sub,
  className = "",
}: {
  label: string;
  value: string | number;
  sub?: string;
  className?: string;
}) {
  return (
    <div className={`rounded-xl border border-slate-200 bg-white p-4 shadow-xs ${className}`}>
      <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">{label}</p>
      <p className="mt-1.5 text-xl font-semibold text-slate-900 tabular-nums">{value}</p>
      {sub ? <p className="mt-1 text-xs text-slate-500">{sub}</p> : null}
    </div>
  );
}

function currencySubLabel(currency: string, info: CurrencyTotal): string {
  const zero = info.cantidad_sin_monto ?? 0;
  if (zero > 0) {
    const pos = info.cantidad_con_monto ?? info.cantidad;
    return `${fmtInt(pos)} con monto (+ ${fmtInt(zero)} sin monto)`;
  }
  return `${fmtInt(info.cantidad)} ${pluralAdj(info.cantidad)} en ${currency}`;
}

export function CurrencyKpiGrid({ totales }: { totales: Record<string, CurrencyTotal> }) {
  const entries = Object.entries(totales).filter(
    ([, info]) => info.cantidad > 0 || info.total > 0,
  );
  if (entries.length === 0) {
    return <Badge>Sin montos monetarios registrados</Badge>;
  }
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {entries.map(([currency, info]) => (
        <KpiCard
          key={currency}
          label={`Adjudicado (${currency})`}
          value={fmtMoney(info.total, currency, true)}
          sub={currencySubLabel(currency, info)}
        />
      ))}
    </div>
  );
}

export function Notice({ tone = "info", children }: { tone?: NoticeTone; children: ReactNode }) {
  const cls = NOTICE_CLASSES.get(tone) ?? "border-slate-200 bg-slate-50 text-slate-700";
  return <div className={`rounded-xl border px-4 py-3 text-sm leading-6 ${cls}`}>{children}</div>;
}

export function GapNotice({ message }: { message?: string }) {
  return (
    <Notice tone="info">
      {message || "Este dato no está disponible en formato abierto para esta entidad."}
    </Notice>
  );
}

export function TraceFooter({ trace }: { trace?: TraceMeta | null }) {
  const href = safeUrl(trace?.url_fuente);
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
      <span>
        <strong className="font-medium text-slate-700">Fuente:</strong>{" "}
        {trace?.fuente || "Fuente oficial"} ·{" "}
        <strong className="font-medium text-slate-700">Actualizado:</strong>{" "}
        {fmtDate(trace?.actualizado_at)}
      </span>
      {href !== "#" ? (
        <a
          href={href}
          target="_blank"
          rel="noopener noreferrer"
          className="font-medium text-cyan-800 hover:underline"
        >
          Ver registro oficial ↗
        </a>
      ) : null}
    </div>
  );
}

export function DataTableRegion({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div
      tabIndex={0}
      role="region"
      aria-label={label}
      className="overflow-x-auto rounded-lg border border-slate-200 focus:ring-2 focus:ring-cyan-600 focus:outline-none"
    >
      {children}
    </div>
  );
}

export function SectionCard({
  title,
  subtitle,
  badge,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  badge?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">{title}</h2>
          {subtitle ? <p className="mt-1 text-sm text-slate-600">{subtitle}</p> : null}
        </div>
        {badge || actions ? (
          <div className="flex flex-wrap items-center gap-2">
            {badge}
            {actions}
          </div>
        ) : null}
      </div>
      {children}
    </section>
  );
}

export function Breadcrumb({
  items,
  onNavigate,
}: {
  items: ReadonlyArray<{ label: string; href?: string }>;
  onNavigate: (to: string) => void;
}) {
  return (
    <nav aria-label="Ruta de navegación" className="mb-4 flex flex-wrap items-center gap-1.5 text-sm text-slate-500">
      {items.map((item, idx) => (
        <Fragment key={`${item.label}-${idx}`}>
          {idx > 0 ? <span aria-hidden="true">›</span> : null}
          {item.href ? (
            <HubLink href={item.href} onNavigate={onNavigate} className="hover:text-slate-900 hover:underline">
              {item.label}
            </HubLink>
          ) : (
            <span className="font-medium text-slate-800">{item.label}</span>
          )}
        </Fragment>
      ))}
    </nav>
  );
}
