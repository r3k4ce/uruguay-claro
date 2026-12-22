import { useEffect, useState } from "react";
import { hubApi } from "../api/client";
import type { ProveedoresListResponse, ProveedorListItem } from "../api/types";
import { HubLink } from "../components/HubLink";
import { Badge, Breadcrumb, DataTableRegion, Notice } from "../components/ui";
import { fmtInt, fmtMoney, statusBadgeTone } from "../lib/format";
import { useDebouncedValue } from "../lib/useDebouncedValue";

interface FetchState {
  key: string;
  data?: ProveedoresListResponse;
  error?: string;
}

function ProveedorRow({
  item,
  moneda,
  anio,
  onNavigate,
}: {
  item: ProveedorListItem;
  moneda: string;
  anio: string;
  onNavigate: (to: string) => void;
}) {
  const href = `/proveedor/${item.rut || item.slug}${anio ? `?anio=${anio}` : ""}`;
  return (
    <tr className="border-t border-slate-100 hover:bg-slate-50">
      <td className="px-4 py-3 text-sm">
        <HubLink
          href={href}
          onNavigate={onNavigate}
          className="font-medium text-cyan-800 hover:underline"
        >
          {item.canonical_name}
        </HubLink>
      </td>
      <td className="px-4 py-3 text-xs text-slate-700">
        <code className="rounded bg-slate-100 px-1.5 py-0.5">{item.rut}</code>
      </td>
      <td className="px-4 py-3 text-sm text-slate-600">
        <div className="flex flex-wrap items-center gap-1.5">
          <span>{item.departamento || "—"}</span>
          {item.rupe_estado ? (
            <Badge tone={statusBadgeTone(item.rupe_estado)}>{item.rupe_estado}</Badge>
          ) : null}
        </div>
      </td>
      <td className="px-4 py-3 text-right text-sm text-slate-900 tabular-nums">
        {fmtInt(item.adjudicaciones)}
      </td>
      <td className="px-4 py-3 text-right text-sm text-slate-900 tabular-nums">
        {fmtInt(item.organismos_distintos)}
      </td>
      <td className="px-4 py-3 text-right text-sm font-semibold text-slate-900 tabular-nums">
        {fmtMoney(item.total_monto, moneda, false)}
      </td>
    </tr>
  );
}

function ProveedoresResults({
  loading,
  fetched,
  moneda,
  anio,
  onNavigate,
}: {
  loading: boolean;
  fetched: FetchState | null;
  moneda: string;
  anio: string;
  onNavigate: (to: string) => void;
}) {
  if (loading) {
    return <p className="py-4 text-sm text-slate-500">Consultando proveedores…</p>;
  }
  if (fetched?.error) {
    return <Notice tone="warn">{fetched.error}</Notice>;
  }
  const data = fetched?.data;
  if (data?.blocked_privacy) {
    return <Notice tone="privacy">{data.aviso}</Notice>;
  }
  if (!data || data.items.length === 0) {
    return <Notice>Sin proveedores coincidentes en {moneda}.</Notice>;
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-500">
        {fmtInt(data.total)} proveedores con adjudicaciones válidas en{" "}
        <strong>{data.moneda}</strong> (mostrando top {data.items.length})
      </p>
      <DataTableRegion label="Ranking de proveedores del Estado">
        <table className="w-full min-w-[720px] border-collapse text-left">
          <thead className="bg-slate-50 text-xs font-semibold tracking-wide text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Proveedor</th>
              <th className="px-4 py-2.5">RUT / ID</th>
              <th className="px-4 py-2.5">Depto. / Estado RUPE</th>
              <th className="px-4 py-2.5 text-right">Adjud.</th>
              <th className="px-4 py-2.5 text-right">Org.</th>
              <th className="px-4 py-2.5 text-right">Total ({data.moneda})</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((item) => (
              <ProveedorRow
                key={`${item.slug}-${item.rut}`}
                item={item}
                moneda={data.moneda}
                anio={anio}
                onNavigate={onNavigate}
              />
            ))}
          </tbody>
        </table>
      </DataTableRegion>
    </div>
  );
}

export function ProveedoresPage({
  search,
  onNavigate,
}: {
  search: string;
  onNavigate: (to: string) => void;
}) {
  const initialAnio = new URLSearchParams(search).get("anio") ?? "";
  const [q, setQ] = useState("");
  const [anio, setAnio] = useState(initialAnio);
  const [moneda, setMoneda] = useState("UYU");
  const [estado, setEstado] = useState("");
  const [sort, setSort] = useState("monto");
  const debouncedQ = useDebouncedValue(q.trim(), 180);

  const queryKey = `${debouncedQ}|${anio}|${moneda}|${estado}|${sort}`;
  const [fetched, setFetched] = useState<FetchState | null>(null);
  const loading = fetched?.key !== queryKey;

  useEffect(() => {
    let active = true;
    hubApi
      .proveedores({ q: debouncedQ, anio, moneda, estado, sort, limit: 60 })
      .then((data) => {
        if (active) {
          setFetched({ key: queryKey, data });
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setFetched({
            key: queryKey,
            error: err instanceof Error ? err.message : "No se pudieron consultar los proveedores.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [debouncedQ, anio, moneda, estado, sort, queryKey]);

  return (
    <div className="space-y-5">
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Proveedores" }]}
        onNavigate={onNavigate}
      />
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Proveedores del Estado
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Ranking determinista por moneda original (sin mezclar UYU/USD/UI y excluyendo anomalías
          OCDS en cuarentena). Cruzado con RUPE.
        </p>
      </header>

      <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:grid-cols-2 lg:grid-cols-5">
        <input
          type="search"
          aria-label="Buscar proveedor"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Buscar razón social o RUT de 12 dígitos…"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100 focus:outline-none"
        />
        <select
          aria-label="Año"
          value={anio}
          onChange={(e) => setAnio(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
          <option value="">Todos los años (2024–2026)</option>
          <option value="2026">Año: 2026</option>
          <option value="2025">Año: 2025</option>
          <option value="2024">Año: 2024</option>
        </select>
        <select
          aria-label="Moneda"
          value={moneda}
          onChange={(e) => setMoneda(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
          <option value="UYU">Moneda: Pesos (UYU)</option>
          <option value="USD">Moneda: Dólares (USD)</option>
          <option value="UI">Moneda: Unidades Indexadas (UI)</option>
          <option value="EUR">Moneda: Euros (EUR)</option>
        </select>
        <select
          aria-label="Estado RUPE"
          value={estado}
          onChange={(e) => setEstado(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
          <option value="">Cualquier estado RUPE</option>
          <option value="ACTIVO">ACTIVO</option>
          <option value="EN INGRESO">EN INGRESO</option>
          <option value="SUSPENDIDO">SUSPENDIDO</option>
        </select>
        <select
          aria-label="Ordenar proveedores"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
          <option value="monto">Mayor monto adjudicado</option>
          <option value="adjudicaciones">Más adjudicaciones</option>
        </select>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <ProveedoresResults
          loading={loading}
          fetched={fetched}
          moneda={moneda}
          anio={anio}
          onNavigate={onNavigate}
        />
      </section>
    </div>
  );
}
