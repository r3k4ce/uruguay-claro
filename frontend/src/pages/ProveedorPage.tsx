import { useEffect, useState } from "react";
import { ApiError, hubApi } from "../api/client";
import type { AdjudicacionItem, ProveedorProfileResponse } from "../api/types";
import { HubLink } from "../components/HubLink";
import { AnnualEvolutionTable, ProcurementControls } from "../components/ProcurementControls";
import {
  Badge,
  Breadcrumb,
  CurrencyKpiGrid,
  DataTableRegion,
  GapNotice,
  KpiCard,
  Notice,
  SectionCard,
  TraceFooter,
} from "../components/ui";
import { cleanText, fmtDate, fmtInt, fmtMoney, safeUrl, statusBadgeTone } from "../lib/format";
import { buildAssistantHref } from "../router";

interface FetchState {
  key: string;
  data?: ProveedorProfileResponse;
  error?: string;
  status?: number;
}

function parseYear(search: string): number | null {
  const raw = new URLSearchParams(search).get("anio") ?? "";
  return /^\d{4}$/.test(raw) ? Number(raw) : null;
}

function formatRange(selectedYear: number | null, years?: number[]): string {
  if (selectedYear !== null) {
    return String(selectedYear);
  }
  const list = years ?? [];
  const newest = list[0];
  const oldest = list[list.length - 1];
  if (list.length > 1 && newest !== undefined && oldest !== undefined) {
    return `${oldest}–${newest}`;
  }
  return String(newest ?? "2026");
}

function RupeSection({ rupe }: { rupe: ProveedorProfileResponse["rupe"] }) {
  return (
    <SectionCard title="Datos registrales RUPE">
      {rupe.disponible ? (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard label="Estado" value={rupe.estado || "—"} sub={rupe.corte_periodo} />
          <KpiCard
            label="Departamento"
            value={rupe.departamento || "—"}
            sub={
              rupe.localidad &&
              rupe.localidad.toLowerCase() !== (rupe.departamento ?? "").toLowerCase()
                ? rupe.localidad
                : rupe.pais
            }
          />
          <KpiCard
            label="Domicilio fiscal"
            value={rupe.domicilio || "No informado"}
            className="sm:col-span-2"
          />
        </div>
      ) : (
        <GapNotice message={rupe.motivo_brecha} />
      )}
      <TraceFooter trace={rupe} />
    </SectionCard>
  );
}

function ConcentrationTables({
  data,
  onNavigate,
}: {
  data: ProveedorProfileResponse["concentracion_por_moneda"];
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
          <h3 className="mb-2 text-sm font-semibold text-slate-800">
            Concentración por organismo comprador en <strong>{cur}</strong>
          </h3>
          <DataTableRegion label={`Concentración por organismo en ${cur}`}>
            <table className="w-full min-w-[540px] border-collapse text-left">
              <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
                <tr>
                  <th className="px-4 py-2">Organismo comprador</th>
                  <th className="px-4 py-2 text-right">Adjud.</th>
                  <th className="px-4 py-2 text-right">Monto ({cur})</th>
                  <th className="px-4 py-2 text-right">% del total</th>
                </tr>
              </thead>
              <tbody>
                {list.map((o, idx) => (
                  <tr key={`${o.organismo_nombre}-${idx}`} className="border-t border-slate-100">
                    <td className="px-4 py-2.5 text-sm">
                      {o.organismo_slug ? (
                        <HubLink
                          href={`/organismo/${o.organismo_slug}`}
                          onNavigate={onNavigate}
                          className="font-medium text-cyan-800 hover:underline"
                        >
                          {o.organismo_nombre}
                        </HubLink>
                      ) : (
                        o.organismo_nombre
                      )}
                    </td>
                    <td className="px-4 py-2.5 text-right text-sm tabular-nums">
                      {fmtInt(o.adjudicaciones)}
                    </td>
                    <td className="px-4 py-2.5 text-right text-sm tabular-nums">
                      {fmtMoney(o.monto, cur, false)}
                    </td>
                    <td className="px-4 py-2.5 text-right text-sm font-semibold tabular-nums">
                      {o.pct_total}%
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

function AdjudicacionesTable({
  items,
  onNavigate,
}: {
  items: AdjudicacionItem[];
  onNavigate: (to: string) => void;
}) {
  return (
    <div className="mt-5">
      <h3 className="mb-2 text-sm font-semibold text-slate-800">
        Historial de adjudicaciones ({fmtInt(items.length)} mostradas)
      </h3>
      <DataTableRegion label="Historial de adjudicaciones del proveedor">
        <table className="w-full min-w-[700px] border-collapse text-left">
          <thead className="bg-slate-50 text-xs font-semibold text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2">Fecha</th>
              <th className="px-4 py-2">Organismo</th>
              <th className="px-4 py-2">Objeto / Procedimiento</th>
              <th className="px-4 py-2 text-right">Monto</th>
              <th className="px-4 py-2">Oficial</th>
            </tr>
          </thead>
          <tbody>
            {items.map((a, idx) => (
              <tr key={`${a.fecha ?? ""}-${idx}`} className="border-t border-slate-100">
                <td className="px-4 py-2.5 text-sm whitespace-nowrap text-slate-700">
                  {fmtDate(a.fecha)}
                </td>
                <td className="px-4 py-2.5 text-sm">
                  {a.organismo_slug ? (
                    <HubLink
                      href={`/organismo/${a.organismo_slug}`}
                      onNavigate={onNavigate}
                      className="font-medium text-cyan-800 hover:underline"
                    >
                      {a.organismo_nombre}
                    </HubLink>
                  ) : (
                    a.organismo_nombre
                  )}
                  {a.ue_nombre && a.ue_slug && a.ue_slug !== a.organismo_slug ? (
                    <div className="mt-0.5 text-xs text-slate-500">
                      <HubLink
                        href={`/organismo/${a.ue_slug}`}
                        onNavigate={onNavigate}
                        className="hover:underline"
                      >
                        {a.ue_nombre}
                      </HubLink>
                    </div>
                  ) : null}
                </td>
                <td className="px-4 py-2.5 text-sm">
                  <div>{cleanText(a.titulo || "Sin título")}</div>
                  <div className="text-xs text-slate-500">{a.tipo_compra}</div>
                  {a.is_amount_anomaly ? (
                    <div className="mt-1">
                      <Badge tone="warn">Monto atípico: {a.anomaly_reason}</Badge>
                    </div>
                  ) : null}
                </td>
                <td className="px-4 py-2.5 text-right text-sm whitespace-nowrap tabular-nums">
                  {fmtMoney(a.monto, a.moneda, false)}
                </td>
                <td className="px-4 py-2.5 text-sm">
                  <a
                    href={safeUrl(a.url_oficial)}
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

function ErrorView({
  status,
  message,
  onNavigate,
}: {
  status?: number;
  message: string;
  onNavigate: (to: string) => void;
}) {
  const isPrivacy = status === 400;
  return (
    <Notice tone={isPrivacy ? "privacy" : "danger"}>
      <h1 className="text-lg font-semibold">
        {isPrivacy ? "Consulta restringida por privacidad" : "Proveedor no encontrado"}
      </h1>
      <p className="mt-1">{message}</p>
      <HubLink
        href="/proveedores"
        onNavigate={onNavigate}
        className="mt-3 inline-flex rounded-full border border-current/25 bg-white px-3.5 py-1 text-xs font-medium hover:bg-slate-50"
      >
        Ver ranking de proveedores
      </HubLink>
    </Notice>
  );
}

function ProveedorHeader({
  d,
  rangeLabel,
  onNavigate,
}: {
  d: ProveedorProfileResponse;
  rangeLabel: string;
  onNavigate: (to: string) => void;
}) {
  const id = d.identidad;
  return (
    <>
      <Breadcrumb
        items={[
          { label: "Inicio", href: "/" },
          { label: "Proveedores", href: "/proveedores" },
          { label: id.rut || id.slug },
        ]}
        onNavigate={onNavigate}
      />
      <header>
        <div className="flex flex-wrap gap-2">
          <Badge tone="accent">
            {id.id_tipo === "EXTRANJERO" ? "Proveedor extranjero" : `RUT ${id.rut}`}
          </Badge>
          {d.rupe.disponible && d.rupe.estado ? (
            <Badge tone={statusBadgeTone(d.rupe.estado)}>RUPE: {d.rupe.estado}</Badge>
          ) : null}
        </div>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-slate-900">
          {id.canonical_name}
        </h1>
        <p className="mt-1 text-sm text-slate-600">
          Historial oficial de adjudicaciones ARCE {rangeLabel} desglosado por organismo y moneda
          original.
        </p>
        <div className="mt-3">
          <button
            type="button"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Resumí el perfil oficial del proveedor ${id.canonical_name} (RUT ${id.rut}) a partir de sus datos RUPE y adjudicaciones en ARCE.`,
                ),
              )
            }
            className="rounded-full border border-cyan-300 bg-cyan-50 px-3.5 py-1.5 text-xs font-medium text-cyan-900 hover:bg-cyan-100"
          >
            Explicar con Asistente IA
          </button>
        </div>
      </header>
    </>
  );
}

function ProveedorContent({
  d,
  rut,
  showFx,
  onToggleFx,
  onNavigate,
  onReplaceUrl,
}: {
  d: ProveedorProfileResponse;
  rut: string;
  showFx: boolean;
  onToggleFx: (next: boolean) => void;
  onNavigate: (to: string) => void;
  onReplaceUrl: (to: string) => void;
}) {
  const rangeLabel = formatRange(d.anio_filtro ?? null, d.anios_disponibles);

  function handleSelectYear(nextYear: number | null): void {
    const qs = nextYear !== null ? `?anio=${nextYear}` : "";
    onReplaceUrl(`/proveedor/${encodeURIComponent(rut)}${qs}`);
  }

  return (
    <div className="space-y-6">
      <ProveedorHeader d={d} rangeLabel={rangeLabel} onNavigate={onNavigate} />
      <RupeSection rupe={d.rupe} />
      <SectionCard
        title={`Adjudicaciones en ARCE ${rangeLabel}`}
        subtitle="Montos separados por moneda original sin convertir ni mezclar."
        badge={
          d.anomalias_excluidas_count > 0 ? (
            <Badge tone="warn">{fmtInt(d.anomalias_excluidas_count)} anomalía(s) excluida(s)</Badge>
          ) : undefined
        }
      >
        <ProcurementControls
          years={d.anios_disponibles ?? []}
          selectedYear={d.anio_filtro ?? null}
          onSelectYear={handleSelectYear}
          fxInfo={d.equivalente_uyu_bcu}
          showFx={showFx}
          onToggleFx={onToggleFx}
          ariaLabel="Filtrar año de adjudicaciones"
        />
        {d.anomalias_excluidas_count > 0 ? (
          <div className="mb-4">
            <Notice tone="warn">
              <strong>Cuarentena transparente:</strong> este proveedor tiene{" "}
              {fmtInt(d.anomalias_excluidas_count)} adjudicación(es) con monto atípico en origen
              ARCE, excluida(s) de los totales y porcentajes para evitar distorsiones.
            </Notice>
          </div>
        ) : null}
        <CurrencyKpiGrid totales={d.totales_por_moneda} />
        <AnnualEvolutionTable rows={d.evolucion_anual} showFx={showFx} />
        <ConcentrationTables data={d.concentracion_por_moneda} onNavigate={onNavigate} />
        {d.adjudicaciones && d.adjudicaciones.length > 0 ? (
          <AdjudicacionesTable items={d.adjudicaciones} onNavigate={onNavigate} />
        ) : (
          <div className="mt-4">
            <GapNotice message="Este proveedor figura en RUPE pero no tiene adjudicaciones registradas en ARCE." />
          </div>
        )}
        <TraceFooter trace={d.fuente_compras} />
      </SectionCard>
    </div>
  );
}

export function ProveedorPage({
  rut,
  search,
  onNavigate,
  onReplaceUrl,
}: {
  rut: string;
  search: string;
  onNavigate: (to: string) => void;
  onReplaceUrl: (to: string) => void;
}) {
  const selectedYear = parseYear(search);
  const [showFx, setShowFx] = useState(false);
  const queryKey = `${rut}|${selectedYear ?? "all"}`;
  const [fetched, setFetched] = useState<FetchState | null>(null);
  const loading = fetched?.key !== queryKey;

  useEffect(() => {
    let active = true;
    hubApi
      .proveedor(rut, selectedYear)
      .then((data) => {
        if (active) {
          setFetched({ key: queryKey, data });
        }
      })
      .catch((err: unknown) => {
        if (active) {
          const status = err instanceof ApiError ? err.status : 500;
          const message = err instanceof Error ? err.message : "No se pudo cargar el proveedor.";
          setFetched({ key: queryKey, error: message, status });
        }
      });
    return () => {
      active = false;
    };
  }, [rut, selectedYear, queryKey]);

  if (loading) {
    return <p className="py-6 text-sm text-slate-500">Cargando ficha oficial del proveedor…</p>;
  }
  if (!fetched?.data) {
    return (
      <ErrorView
        status={fetched?.status}
        message={fetched?.error ?? "Proveedor no encontrado."}
        onNavigate={onNavigate}
      />
    );
  }
  return (
    <ProveedorContent
      d={fetched.data}
      rut={rut}
      showFx={showFx}
      onToggleFx={setShowFx}
      onNavigate={onNavigate}
      onReplaceUrl={onReplaceUrl}
    />
  );
}
