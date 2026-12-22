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
    <div className="mt-5 space-y-4">
      {entries.map(([cur, list]) => (
        <div key={cur}>
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <h3 className="text-sm font-semibold text-slate-800">
              Principales proveedores en <strong>{cur}</strong>
            </h3>
            <Badge>excluye anomalías</Badge>
          </div>
          <DataTableRegion label={`Principales proveedores en ${cur}`}>
            <table className="w-full min-w-[580px] border-collapse text-left">
              <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-2">Proveedor</th>
                  <th className="px-4 py-2">RUT / ID</th>
                  <th className="px-4 py-2 text-right">Adjud.</th>
                  <th className="px-4 py-2 text-right">Monto ({cur})</th>
                  <th className="px-4 py-2 text-right">%</th>
                </tr>
              </thead>
              <tbody>
                {list.map((p, idx) => (
                  <tr key={`${p.nombre}-${idx}`} className="border-t border-slate-100 text-sm">
                    <td className="px-4 py-2">
                      {p.slug ? (
                        <HubLink
                          href={`/proveedor/${p.rut || p.slug}`}
                          onNavigate={onNavigate}
                          className="font-medium text-cyan-800 hover:underline"
                        >
                          {p.nombre}
                        </HubLink>
                      ) : (
                        p.nombre
                      )}
                    </td>
                    <td className="px-4 py-2 text-xs">
                      <code className="rounded bg-slate-100 px-1.5 py-0.5">
                        {p.id_display || "—"}
                      </code>
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {fmtInt(p.adjudicaciones)}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {fmtMoney(p.monto, cur, false)}
                    </td>
                    <td className="px-4 py-2 text-right font-semibold tabular-nums">
                      {p.pct_moneda}%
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
    <div className="mt-5">
      <h3 className="mb-2 text-sm font-semibold text-slate-800">
        Adjudicaciones recientes y registros en cuarentena
      </h3>
      <DataTableRegion label="Adjudicaciones recientes">
        <table className="w-full min-w-[720px] border-collapse text-left">
          <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2">Fecha</th>
              <th className="px-4 py-2">Objeto / Procedimiento</th>
              <th className="px-4 py-2">Proveedor</th>
              <th className="px-4 py-2 text-right">Monto</th>
              <th className="px-4 py-2">Oficial</th>
            </tr>
          </thead>
          <tbody>
            {items.map((r, idx) => (
              <tr key={`${r.fecha ?? ""}-${idx}`} className="border-t border-slate-100 text-sm">
                <td className="px-4 py-2.5 whitespace-nowrap">{fmtDate(r.fecha)}</td>
                <td className="px-4 py-2.5">
                  <div>{cleanText(r.titulo || "Sin título")}</div>
                  <div className="text-xs text-slate-500">
                    {r.tipo_compra}
                    {isParentOrg && r.ue_nombre && r.ue_slug ? (
                      <>
                        {" · "}
                        <HubLink
                          href={`/organismo/${r.ue_slug}`}
                          onNavigate={onNavigate}
                          className="text-cyan-800 hover:underline"
                        >
                          {r.ue_nombre}
                        </HubLink>
                      </>
                    ) : null}
                  </div>
                  {r.is_amount_anomaly ? (
                    <div className="mt-1">
                      <Badge tone="warn">Monto atípico: {r.anomaly_reason}</Badge>
                    </div>
                  ) : null}
                </td>
                <td className="px-4 py-2.5">
                  {r.proveedor_slug ? (
                    <HubLink
                      href={`/proveedor/${r.proveedor_slug}`}
                      onNavigate={onNavigate}
                      className="text-cyan-800 hover:underline"
                    >
                      {r.proveedor_nombre}
                    </HubLink>
                  ) : (
                    r.proveedor_nombre || "—"
                  )}
                  {r.proveedor_id_display ? (
                    <div className="mt-0.5 text-xs text-slate-500">
                      <code>{r.proveedor_id_display}</code>
                    </div>
                  ) : null}
                </td>
                <td className="px-4 py-2.5 text-right whitespace-nowrap tabular-nums">
                  {fmtMoney(r.monto, r.moneda, false)}
                </td>
                <td className="px-4 py-2.5">
                  <a
                    href={safeUrl(r.url_oficial)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-cyan-800 hover:underline"
                  >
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
    <div className="space-y-4">
      <CurrencyKpiGrid totales={compras.totales_por_moneda} />
      <div className="grid gap-3 sm:grid-cols-2">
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
        <div className="space-y-2">
          {compras.desglose_por_tipo.slice(0, 6).map((t) => (
            <div
              key={t.tipo_compra}
              className="grid grid-cols-[minmax(140px,1fr)_2fr_auto] items-center gap-3 text-xs"
            >
              <span className="truncate font-medium text-slate-700">{t.tipo_compra}</span>
              <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full rounded-full bg-cyan-700"
                  style={{ width: `${Math.min(100, t.porcentaje)}%` }}
                />
              </div>
              <span className="text-right text-slate-600 tabular-nums">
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
