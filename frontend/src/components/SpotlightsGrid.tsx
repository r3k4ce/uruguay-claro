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
    <div className="hub-spotlight-grid">
      <SectionCard
        title="Más compra directa"
        subtitle="% sobre procedimientos clasificados (mín. 25)"
      >
        {directas.length > 0 ? (
          <div className="hub-rank-list">
            {directas.map((r) => (
              <HubLink
                key={r.slug}
                href={`/organismo/${r.slug}`}
                onNavigate={onNavigate}
                title={r.canonical_name}
                className="hub-rank-row"
              >
                <div style={{ minWidth: 0 }}>
                  <div className="hub-rank-name">{r.canonical_name}</div>
                  <div className="hub-rank-meta">
                    {fmtInt(r.directas_y_excepciones)} de {fmtInt(r.total_clasificados)}
                    {r.short_name ? ` · ${r.short_name}` : ""}
                  </div>
                </div>
                <span className="hub-rank-val">{r.pct}%</span>
              </HubLink>
            ))}
          </div>
        ) : (
          <p className="hub-section-sub">Sin datos suficientes todavía.</p>
        )}
      </SectionCard>

      <SectionCard
        title="Pedidos sin respuesta"
        subtitle="Vencidos o sin contestar (mín. 10)"
      >
        {sinResp.length > 0 ? (
          <div className="hub-rank-list">
            {sinResp.map((r) => (
              <HubLink
                key={r.slug}
                href={`/organismo/${r.slug}`}
                onNavigate={onNavigate}
                title={r.canonical_name}
                className="hub-rank-row"
              >
                <div style={{ minWidth: 0 }}>
                  <div className="hub-rank-name">{r.canonical_name}</div>
                  <div className="hub-rank-meta">
                    {fmtInt(r.sin_respuesta)} de {fmtInt(r.total_pedidos)} pedidos
                    {r.short_name ? ` · ${r.short_name}` : ""}
                  </div>
                </div>
                <span className="hub-rank-val">{r.pct}%</span>
              </HubLink>
            ))}
          </div>
        ) : (
          <p className="hub-section-sub">Sin datos suficientes todavía.</p>
        )}
      </SectionCard>

      <SectionCard
        title="Top proveedores (UYU)"
        subtitle="Excluye montos atípicos en cuarentena"
      >
        {topProv.length > 0 ? (
          <div className="hub-rank-list">
            {topProv.map((r) => (
              <HubLink
                key={r.rut || r.slug}
                href={`/proveedor/${r.rut || r.slug}`}
                onNavigate={onNavigate}
                className="hub-rank-row"
              >
                <div style={{ minWidth: 0 }}>
                  <div className="hub-rank-name">{r.canonical_name}</div>
                  <div className="hub-rank-meta">
                    RUT {r.rut} · {fmtInt(r.organismos_distintos)} org.
                  </div>
                </div>
                <span className="hub-rank-val">{fmtMoney(r.total_uyu, "UYU", true)}</span>
              </HubLink>
            ))}
          </div>
        ) : (
          <p className="hub-section-sub">Sin datos suficientes todavía.</p>
        )}
      </SectionCard>
    </div>
  );
}
