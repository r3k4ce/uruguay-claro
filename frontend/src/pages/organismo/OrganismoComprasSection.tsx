import { useState } from "react";
import type { OrganismoProfileResponse } from "../../api/types";
import { HubLink } from "../../components/HubLink";
import { AnnualEvolutionTable, ProcurementControls } from "../../components/ProcurementControls";
import {
  Badge,
  CurrencyKpiGrid,
  DataTableRegion,
  GapNotice,
  KpiCard,
  Notice,
  SectionCard,
  TraceFooter,
} from "../../components/ui";
import { cleanText, fmtDate, fmtInt, fmtMoney, safeUrl } from "../../lib/format";

function comprasRangeTitle(comp: OrganismoProfileResponse["compras"]): string {
  if (comp.anio_filtro) {
    return ` ${comp.anio_filtro}`;
  }
  const years = comp.anios_disponibles ?? [];
  const newest = years[0];
  const oldest = years[years.length - 1];
  if (years.length > 1 && newest !== undefined && oldest !== undefined) {
    return ` ${oldest}–${newest}`;
  }
  return "";
}

function TopProveedoresTables({
  data,
  onNavigate,
}: {
  data: OrganismoProfileResponse["compras"]["top_proveedores_por_moneda"];
  onNavigate: (to: string) => void;
}) {
  const entries = Object.entries(data ?? {});
  if (entries.length === 0) {
    return null;
  }
  return (
    <div className="uc-inline-stack" style={{ marginTop: 14 }}>
      {entries.map(([cur, list]) => (
        <div key={cur}>
          <div className="hub-inline-links" style={{ marginBottom: 6 }}>
            <h3 className="hub-section-title" style={{ fontSize: 14 }}>
              Principales proveedores en <strong>{cur}</strong>
            </h3>
            <Badge>excluye anomalías</Badge>
          </div>
          <DataTableRegion label={`Principales proveedores en ${cur}`}>
            <table className="hub-table">
              <thead>
                <tr>
                  <th>Proveedor</th>
                  <th>RUT / ID</th>
                  <th className="hub-num">Adjud.</th>
                  <th className="hub-num">Monto ({cur})</th>
                  <th className="hub-num">%</th>
                </tr>
              </thead>
              <tbody>
                {list.map((p, idx) => (
                  <tr key={`${p.nombre}-${idx}`}>
                    <td>
                      {p.slug ? (
                        <HubLink href={`/proveedor/${p.rut || p.slug}`} onNavigate={onNavigate}>
                          {p.nombre}
                        </HubLink>
                      ) : (
                        p.nombre
                      )}
                    </td>
                    <td>
                      <code>{p.id_display || "—"}</code>
                    </td>
                    <td className="hub-num">{fmtInt(p.adjudicaciones)}</td>
                    <td className="hub-num">{fmtMoney(p.monto, cur, false)}</td>
                    <td className="hub-num">
                      <strong>{p.pct_moneda}%</strong>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </DataTableRegion>
        </div>
      ))}
    </div>
  );
}

function RecientesTable({
  items,
  isParentOrg,
  onNavigate,
}: {
  items: NonNullable<OrganismoProfileResponse["compras"]["recientes"]>;
  isParentOrg: boolean;
  onNavigate: (to: string) => void;
}) {
  return (
    <div style={{ marginTop: 16 }}>
      <h3 className="hub-section-title" style={{ fontSize: 14, marginBottom: 6 }}>
        Adjudicaciones recientes y registros en cuarentena
      </h3>
      <DataTableRegion label="Adjudicaciones recientes">
        <table className="hub-table">
          <thead>
            <tr>
              <th>Fecha</th>
              <th>Objeto / Procedimiento</th>
              <th>Proveedor</th>
              <th className="hub-num">Monto</th>
              <th>Oficial</th>
            </tr>
          </thead>
          <tbody>
            {items.map((r, idx) => (
              <tr key={`${r.fecha ?? ""}-${idx}`}>
                <td style={{ whiteSpace: "nowrap" }}>{fmtDate(r.fecha)}</td>
                <td>
                  <div>{cleanText(r.titulo || "Sin título")}</div>
                  <div className="hub-section-sub">
                    {r.tipo_compra}
                    {isParentOrg && r.ue_nombre && r.ue_slug ? (
                      <>
                        {" · "}
                        <HubLink href={`/organismo/${r.ue_slug}`} onNavigate={onNavigate}>
                          {r.ue_nombre}
                        </HubLink>
                      </>
                    ) : null}
                  </div>
                  {r.is_amount_anomaly ? (
                    <div style={{ marginTop: 4 }}>
                      <Badge tone="warn">Monto atípico: {r.anomaly_reason}</Badge>
                    </div>
                  ) : null}
                </td>
                <td>
                  {r.proveedor_slug ? (
                    <HubLink href={`/proveedor/${r.proveedor_slug}`} onNavigate={onNavigate}>
                      {r.proveedor_nombre}
                    </HubLink>
                  ) : (
                    r.proveedor_nombre || "—"
                  )}
                  {r.proveedor_id_display ? (
                    <div className="hub-section-sub">
                      <code>{r.proveedor_id_display}</code>
                    </div>
                  ) : null}
                </td>
                <td className="hub-num">{fmtMoney(r.monto, r.moneda, false)}</td>
                <td>
                  <a href={safeUrl(r.url_oficial)} target="_blank" rel="noopener noreferrer">
                    ARCE ↗
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </DataTableRegion>
    </div>
  );
}

function ComprasDisponibleBody({
  compras,
  isParentOrg,
  showFx,
  onNavigate,
}: {
  compras: OrganismoProfileResponse["compras"];
  isParentOrg: boolean;
  showFx: boolean;
  onNavigate: (to: string) => void;
}) {
  return (
    <div className="uc-inline-stack">
      <CurrencyKpiGrid totales={compras.totales_por_moneda} />
      <div className="hub-kpi-grid" style={{ marginBottom: 0 }}>
        <KpiCard
          label="Compra directa / excepción"
          value={`${compras.directa_y_excepcion_pct}%`}
          sub={`${fmtInt(compras.directa_y_excepcion_cantidad)} de ${fmtInt(compras.total_clasificados)} clasificadas`}
        />
        <KpiCard
          label="Licitaciones (Púb. / Abr.)"
          value={`${compras.licitaciones_pct}%`}
          sub={`${fmtInt(compras.licitaciones_cantidad)} procedimientos`}
        />
      </div>
      <AnnualEvolutionTable rows={compras.evolucion_anual} showFx={showFx} />
      {compras.anomalias_excluidas_count > 0 ? (
        <Notice tone="warn">
          <strong>Cuarentena transparente:</strong> {fmtInt(compras.anomalias_excluidas_count)}{" "}
          adjudicación(es) con montos extremos en origen ARCE fueron excluidas de los totales y
          rankings, pero siguen visibles abajo para verificación.
        </Notice>
      ) : null}
      {compras.desglose_por_tipo && compras.desglose_por_tipo.length > 0 ? (
        <div className="hub-bar-list">
          {compras.desglose_por_tipo.slice(0, 6).map((t) => (
            <div key={t.tipo_compra} className="hub-bar-row">
              <span>{t.tipo_compra}</span>
              <div className="hub-bar-track">
                <div
                  className="hub-bar-fill"
                  style={{ width: `${Math.min(100, t.porcentaje)}%` }}
                />
              </div>
              <span className="hub-num">
                {fmtInt(t.cantidad)} ({t.porcentaje}%)
              </span>
            </div>
          ))}
        </div>
      ) : null}
      <TopProveedoresTables data={compras.top_proveedores_por_moneda} onNavigate={onNavigate} />
      {compras.recientes && compras.recientes.length > 0 ? (
        <RecientesTable items={compras.recientes} isParentOrg={isParentOrg} onNavigate={onNavigate} />
      ) : null}
    </div>
  );
}

export function OrganismoComprasSection({
  compras,
  isParentOrg,
  onSelectYear,
  onNavigate,
}: {
  compras: OrganismoProfileResponse["compras"];
  isParentOrg: boolean;
  onSelectYear: (year: number | null) => void;
  onNavigate: (to: string) => void;
}) {
  const [showFx, setShowFx] = useState(false);
  const subtitle = `Adjudicaciones desagregadas por proveedor y moneda original${
    compras.fecha_desde
      ? ` (${fmtDate(compras.fecha_desde)} al ${fmtDate(compras.fecha_hasta)})`
      : ""
  }.`;

  return (
    <SectionCard
      title={`Compras estatales (ARCE${comprasRangeTitle(compras)})`}
      subtitle={subtitle}
      badge={
        compras.anomalias_excluidas_count > 0 ? (
          <Badge tone="warn">
            {fmtInt(compras.anomalias_excluidas_count)} monto(s) atípico(s) en cuarentena
          </Badge>
        ) : undefined
      }
    >
      <ProcurementControls
        years={compras.anios_disponibles ?? []}
        selectedYear={compras.anio_filtro ?? null}
        onSelectYear={onSelectYear}
        fxInfo={compras.equivalente_uyu_bcu}
        showFx={showFx}
        onToggleFx={setShowFx}
        ariaLabel="Filtrar año de compras ARCE"
      />
      {compras.disponible ? (
        <ComprasDisponibleBody
          compras={compras}
          isParentOrg={isParentOrg}
          showFx={showFx}
          onNavigate={onNavigate}
        />
      ) : (
        <GapNotice message={compras.motivo_brecha} />
      )}
      <TraceFooter trace={compras} />
    </SectionCard>
  );
}
