import type { OrganismoProfileResponse } from "../../api/types";
import {
  Badge,
  DataTableRegion,
  GapNotice,
  KpiCard,
  SectionCard,
  TraceFooter,
} from "../../components/ui";
import { fmtInt, fmtMoney } from "../../lib/format";

function EjecucionBody({
  ejec,
}: {
  ejec: NonNullable<OrganismoProfileResponse["presupuesto_ejecutado"]>;
}) {
  const variacion = ejec.variacion_obligado_pct;
  const varSub =
    variacion !== null && variacion !== undefined
      ? `Variación: ${variacion > 0 ? "+" : ""}${variacion}%`
      : "—";
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <KpiCard
          label="Crédito vigente 2025"
          value={fmtMoney(ejec.credito_vigente, "UYU", true)}
          sub={`Apertura: ${fmtMoney(ejec.credito_apertura, "UYU", true)}`}
        />
        <KpiCard
          label="Obligado (ejecutado) 2025"
          value={fmtMoney(ejec.obligado, "UYU", true)}
          sub={`${ejec.ejecucion_pct}% del crédito vigente`}
        />
        <KpiCard
          label="Obligado 2024"
          value={fmtMoney(ejec.obligado_2024, "UYU", true)}
          sub={varSub}
        />
      </div>
      {ejec.top_programas && ejec.top_programas.length > 0 ? (
        <DataTableRegion label="Principales programas ejecutados 2025">
          <table className="w-full min-w-[540px] border-collapse text-left">
            <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
              <tr>
                <th className="px-4 py-2">Programa</th>
                <th className="px-4 py-2 text-right">Crédito 2025</th>
                <th className="px-4 py-2 text-right">Ejecutado 2025</th>
                <th className="px-4 py-2 text-right">%</th>
              </tr>
            </thead>
            <tbody>
              {ejec.top_programas.map((p) => (
                <tr key={p.programa} className="border-t border-slate-100 text-sm">
                  <td className="px-4 py-2">{p.programa}</td>
                  <td className="px-4 py-2 text-right tabular-nums">
                    {fmtMoney(p.credito, "UYU", true)}
                  </td>
                  <td className="px-4 py-2 text-right tabular-nums">
                    {fmtMoney(p.obligado, "UYU", true)}
                  </td>
                  <td className="px-4 py-2 text-right font-semibold tabular-nums">
                    {p.ejecucion_pct}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </DataTableRegion>
      ) : null}
    </div>
  );
}

function EjecucionSection({
  ejec,
}: {
  ejec?: OrganismoProfileResponse["presupuesto_ejecutado"];
}) {
  const isAvailable = Boolean(ejec?.disponible);
  return (
    <SectionCard
      title="Presupuesto ejecutado 2025 (Rendición de Cuentas MEF)"
      subtitle="Ejecución real (crédito vigente vs. obligado), separada del presupuesto proyectado 2026–2029."
      badge={
        isAvailable ? (
          <Badge tone="ok">Ejecutado real · {ejec?.ejecucion_pct}%</Badge>
        ) : (
          <Badge>No aplica</Badge>
        )
      }
    >
      {isAvailable && ejec ? <EjecucionBody ejec={ejec} /> : <GapNotice message={ejec?.motivo_brecha} />}
      <TraceFooter trace={ejec} />
    </SectionCard>
  );
}

function PresupuestoProyectadoSection({
  pres,
}: {
  pres: OrganismoProfileResponse["presupuesto"];
}) {
  const years = pres.totales_por_anio ?? {};
  const titleRange = !pres.disponible || !("2025" in years) ? "2026–2029" : "2025–2029";
  return (
    <SectionCard
      title={`Presupuesto Nacional ${titleRange}`}
      subtitle={pres.tipo}
      badge={<Badge>Proyectado · no ejecutado</Badge>}
    >
      {pres.disponible ? (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(years).map(([yr, val]) => (
              <KpiCard key={yr} label={`${yr} (UYU)`} value={fmtMoney(val, "UYU", true)} />
            ))}
          </div>
          {pres.top_programas_2026 && pres.top_programas_2026.length > 0 ? (
            <DataTableRegion label="Programas proyectados 2026">
              <table className="w-full min-w-[460px] border-collapse text-left">
                <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
                  <tr>
                    <th className="px-4 py-2">Programa (2026)</th>
                    <th className="px-4 py-2 text-right">Crédito proyectado (UYU)</th>
                  </tr>
                </thead>
                <tbody>
                  {pres.top_programas_2026.map((pr) => (
                    <tr key={pr.programa} className="border-t border-slate-100 text-sm">
                      <td className="px-4 py-2">{pr.programa}</td>
                      <td className="px-4 py-2 text-right tabular-nums">
                        {fmtMoney(pr.monto_2026_uyu, "UYU", false)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </DataTableRegion>
          ) : null}
        </div>
      ) : (
        <GapNotice message={pres.motivo_brecha} />
      )}
      <TraceFooter trace={pres} />
    </SectionCard>
  );
}

export function OrganismoBudgetSections({
  data,
}: {
  data: OrganismoProfileResponse;
}) {
  const pue = data.puestos;
  return (
    <>
      <EjecucionSection ejec={data.presupuesto_ejecutado} />
      <PresupuestoProyectadoSection pres={data.presupuesto} />
      <SectionCard
        title="Puestos de trabajo y cargos políticos / confianza (P y Q)"
        subtitle="Nómina presupuestal de puestos ocupados y vacantes (no incluye contratos tercerizados)."
      >
        {pue.disponible ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard
              label={`Puestos ocupados (${pue.anio ?? ""})`}
              value={fmtInt(pue.total_ocupados)}
            />
            <KpiCard label="Vacantes" value={fmtInt(pue.total_vacantes)} />
            <KpiCard
              label="Políticos (P)"
              value={fmtInt(pue.escalafones_pq?.politicos_p_ocupados)}
            />
            <KpiCard
              label="Confianza (Q)"
              value={fmtInt(pue.escalafones_pq?.confianza_q_ocupados)}
            />
          </div>
        ) : (
          <GapNotice message={pue.motivo_brecha} />
        )}
        <TraceFooter trace={pue} />
      </SectionCard>
    </>
  );
}
