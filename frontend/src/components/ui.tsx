import { Fragment, type ReactNode } from "react";
import type { CurrencyTotal, TraceMeta } from "../api/types";
import { fmtDate, fmtInt, fmtMoney, pluralAdj, safeUrl, type BadgeTone } from "../lib/format";
import { HubLink } from "./HubLink";

const BADGE_CLASSES = new Map<BadgeTone, string>([
  ["neutral", ""],
  ["accent", " hub-badge-accent"],
  ["ok", " hub-badge-ok"],
  ["warn", " hub-badge-warn"],
  ["danger", " hub-badge-danger"],
]);

type NoticeTone = "info" | "warn" | "privacy" | "danger";

const NOTICE_CLASSES = new Map<NoticeTone, string>([
  ["info", ""],
  ["warn", " hub-notice-warn"],
  ["privacy", " hub-notice-privacy"],
  ["danger", " hub-notice-danger"],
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
  const extra = BADGE_CLASSES.get(tone) ?? "";
  return (
    <span title={title} className={`hub-badge${extra}`}>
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
    <div className={`hub-kpi-card${className ? ` ${className}` : ""}`}>
      <div className="hub-kpi-label">{label}</div>
      <div className="hub-kpi-val">{value}</div>
      {sub ? <div className="hub-kpi-sub">{sub}</div> : null}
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
    <div className="hub-kpi-grid">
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
  if (tone === "danger") {
    return <div className="hub-error">{children}</div>;
  }
  const extra = NOTICE_CLASSES.get(tone) ?? "";
  return <div className={`hub-notice${extra}`}>{children}</div>;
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
    <div className="hub-trace">
      <span>
        <strong>Fuente:</strong> {trace?.fuente || "Fuente oficial"} ·{" "}
        <strong>Actualizado:</strong> {fmtDate(trace?.actualizado_at)}
      </span>
      {href !== "#" ? (
        <a href={href} target="_blank" rel="noopener noreferrer">
          Ver registro oficial ↗
        </a>
      ) : null}
    </div>
  );
}

export function DataTableRegion({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div tabIndex={0} role="region" aria-label={label} className="hub-table-wrap">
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
    <section className="hub-section">
      <div className="hub-section-head">
        <div>
          <h2 className="hub-section-title">{title}</h2>
          {subtitle ? <p className="hub-section-sub">{subtitle}</p> : null}
        </div>
        {badge || actions ? (
          <div className="hub-inline-links">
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
    <nav aria-label="Ruta de navegación" className="hub-breadcrumb">
      {items.map((item, idx) => (
        <Fragment key={`${item.label}-${idx}`}>
          {idx > 0 ? <span aria-hidden="true">›</span> : null}
          {item.href ? (
            <HubLink href={item.href} onNavigate={onNavigate}>
              {item.label}
            </HubLink>
          ) : (
            <span>{item.label}</span>
          )}
        </Fragment>
      ))}
    </nav>
  );
}
