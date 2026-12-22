import type { HubOverviewResponse } from "../api/types";
import { fmtInt, fmtMoney } from "../lib/format";
import { HubLink } from "./HubLink";
import { SectionCard } from "./ui";

export function SpotlightsGrid({
  spotlights,
  onNavigate,
}: {
  spotlights: HubOverviewResponse["spotlights"];
  onNavigate: (to: string) => void;
}) {
  const directas = spotlights?.organismos_compra_directa ?? [];
  const sinResp = spotlights?.organismos_pedidos_sin_respuesta ?? [];
  const topProv = spotlights?.top_proveedores_uyu ?? [];

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <SectionCard
        title="Más compra directa"
        subtitle="% sobre procedimientos clasificados (mín. 25)"
      >
        {directas.length > 0 ? (
          <div className="divide-y divide-slate-100">
            {directas.map((r) => (
              <HubLink
                key={r.slug}
                href={`/organismo/${r.slug}`}
                onNavigate={onNavigate}
                title={r.canonical_name}
                className="flex items-center justify-between gap-3 py-2.5 text-sm hover:bg-slate-50"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-900">{r.canonical_name}</p>
                  <p className="text-xs text-slate-500">
                    {fmtInt(r.directas_y_excepciones)} de {fmtInt(r.total_clasificados)}
                    {r.short_name ? ` · ${r.short_name}` : ""}
                  </p>
                </div>
                <span className="shrink-0 font-semibold text-slate-900 tabular-nums">
                  {r.pct}%
                </span>
              </HubLink>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-500">Sin datos suficientes todavía.</p>
        )}
      </SectionCard>

      <SectionCard
        title="Pedidos sin respuesta"
        subtitle="Vencidos o sin contestar (mín. 10)"
      >
        {sinResp.length > 0 ? (
          <div className="divide-y divide-slate-100">
            {sinResp.map((r) => (
              <HubLink
                key={r.slug}
                href={`/organismo/${r.slug}`}
                onNavigate={onNavigate}
                title={r.canonical_name}
                className="flex items-center justify-between gap-3 py-2.5 text-sm hover:bg-slate-50"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-900">{r.canonical_name}</p>
                  <p className="text-xs text-slate-500">
                    {fmtInt(r.sin_respuesta)} de {fmtInt(r.total_pedidos)} pedidos
                    {r.short_name ? ` · ${r.short_name}` : ""}
                  </p>
                </div>
                <span className="shrink-0 font-semibold text-slate-900 tabular-nums">
                  {r.pct}%
                </span>
              </HubLink>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-500">Sin datos suficientes todavía.</p>
        )}
      </SectionCard>

      <SectionCard
        title="Top proveedores (UYU)"
        subtitle="Excluye montos atípicos en cuarentena"
      >
        {topProv.length > 0 ? (
          <div className="divide-y divide-slate-100">
            {topProv.map((r) => (
              <HubLink
                key={r.rut || r.slug}
                href={`/proveedor/${r.rut || r.slug}`}
                onNavigate={onNavigate}
                className="flex items-center justify-between gap-3 py-2.5 text-sm hover:bg-slate-50"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-slate-900">{r.canonical_name}</p>
                  <p className="text-xs text-slate-500">
                    RUT {r.rut} · {fmtInt(r.organismos_distintos)} org.
                  </p>
                </div>
                <span className="shrink-0 font-semibold text-slate-900 tabular-nums">
                  {fmtMoney(r.total_uyu, "UYU", true)}
                </span>
              </HubLink>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-500">Sin datos suficientes todavía.</p>
        )}
      </SectionCard>
    </div>
  );
}
