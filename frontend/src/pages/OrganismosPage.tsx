import { useEffect, useState } from "react";
import { hubApi } from "../api/client";
import type { OrganismoListItem, OrganismosListResponse } from "../api/types";
import { HubLink } from "../components/HubLink";
import { Badge, Breadcrumb, DataTableRegion, Notice } from "../components/ui";
import { fmtInt, fmtMoney } from "../lib/format";
import { useDebouncedValue } from "../lib/useDebouncedValue";

interface FetchState {
  key: string;
  data?: OrganismosListResponse;
  error?: string;
}

function OrganismoRow({
  item,
  onNavigate,
}: {
  item: OrganismoListItem;
  onNavigate: (to: string) => void;
}) {
  return (
    <tr className="border-t border-slate-100 hover:bg-slate-50">
      <td className="px-4 py-3 text-sm">
        <div className="flex flex-wrap items-center gap-1.5">
          <HubLink
            href={`/organismo/${item.slug}`}
            onNavigate={onNavigate}
            className="font-medium text-cyan-800 hover:underline"
          >
            {item.canonical_name}
          </HubLink>
          {item.short_name ? <Badge tone="accent">{item.short_name}</Badge> : null}
          {item.entity_type === "ue" ? <Badge>UE</Badge> : null}
        </div>
      </td>
      <td className="px-4 py-3 text-sm text-slate-600">{item.clasificacion ?? ""}</td>
      <td className="px-4 py-3 text-right text-sm text-slate-900 tabular-nums">
        {item.presupuesto_2026_uyu != null ? (
          fmtMoney(item.presupuesto_2026_uyu, "UYU", true)
        ) : (
          <Badge>No aplica</Badge>
        )}
      </td>
      <td className="px-4 py-3 text-right text-sm text-slate-900 tabular-nums">
        {fmtInt(item.compras_count)}
      </td>
      <td className="px-4 py-3 text-right text-sm text-slate-900 tabular-nums">
        {item.pedidos_count > 0 ? fmtInt(item.pedidos_count) : "—"}
      </td>
    </tr>
  );
}

function OrganismosResults({
  loading,
  fetched,
  onNavigate,
}: {
  loading: boolean;
  fetched: FetchState | null;
  onNavigate: (to: string) => void;
}) {
  if (loading) {
    return <p className="py-4 text-sm text-slate-500">Consultando organismos…</p>;
  }
  if (fetched?.error) {
    return <Notice tone="warn">{fetched.error}</Notice>;
  }
  const data = fetched?.data;
  if (!data || data.items.length === 0) {
    return <Notice>No se encontraron organismos con esos filtros.</Notice>;
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-500">{fmtInt(data.total)} resultados</p>
      <DataTableRegion label="Directorio de organismos públicos">
        <table className="w-full min-w-[680px] border-collapse text-left">
          <thead className="bg-slate-50 text-xs font-semibold tracking-wide text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Organismo</th>
              <th className="px-4 py-2.5">Clasificación</th>
              <th className="px-4 py-2.5 text-right">Presup. 2026 (UYU)</th>
              <th className="px-4 py-2.5 text-right">Adjudicaciones</th>
              <th className="px-4 py-2.5 text-right">Pedidos inf.</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((item) => (
              <OrganismoRow key={item.slug} item={item} onNavigate={onNavigate} />
            ))}
          </tbody>
        </table>
      </DataTableRegion>
    </div>
  );
}

export function OrganismosPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [q, setQ] = useState("");
  const [clasificacion, setClasificacion] = useState("");
  const [sort, setSort] = useState("compras");
  const [includeUes, setIncludeUes] = useState(false);
  const debouncedQ = useDebouncedValue(q.trim(), 180);

  const queryKey = `${debouncedQ}|${clasificacion}|${sort}|${String(includeUes)}`;
  const [fetched, setFetched] = useState<FetchState | null>(null);
  const loading = fetched?.key !== queryKey;

  useEffect(() => {
    let active = true;
    hubApi
      .organismos({
        q: debouncedQ,
        clasificacion,
        sort,
        include_ues: includeUes ? "true" : "false",
        limit: 120,
      })
      .then((data) => {
        if (active) {
          setFetched({ key: queryKey, data });
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setFetched({
            key: queryKey,
            error: err instanceof Error ? err.message : "No se pudieron consultar los organismos.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [debouncedQ, clasificacion, sort, includeUes, queryKey]);

  return (
    <div className="space-y-5">
      <Breadcrumb items={[{ label: "Inicio", href: "/" }, { label: "Organismos" }]} onNavigate={onNavigate} />
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Organismos públicos de Uruguay
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Administración Central, Art. 220, Entes Autónomos y Servicios Descentralizados (Art.
          221), Gobiernos Departamentales y Unidades Ejecutoras.
        </p>
      </header>

      <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:grid-cols-2 lg:grid-cols-4">
        <input
          type="search"
          aria-label="Filtrar organismos"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Filtrar por nombre o sigla (ej: MSP, ASSE, UTE, Canelones)…"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100 focus:outline-none"
        />
        <select
          aria-label="Clasificación"
          value={clasificacion}
          onChange={(e) => setClasificacion(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
          <option value="">Todas las clasificaciones</option>
          <option value="Administración Central">Administración Central</option>
          <option value="Art. 220">Organismos del Art. 220</option>
          <option value="Art. 221">Entes y Serv. Descentralizados (Art. 221)</option>
          <option value="Gobiernos Departamentales">Intendencias y Juntas</option>
        </select>
        <select
          aria-label="Ordenar organismos"
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
          <option value="compras">Ordenar por cantidad de compras</option>
          <option value="presupuesto">Ordenar por presupuesto 2026</option>
          <option value="pedidos">Ordenar por pedidos de informes</option>
          <option value="nombre">Ordenar A–Z</option>
        </select>
        <label className="flex items-center gap-2 px-1 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={includeUes}
            onChange={(e) => setIncludeUes(e.target.checked)}
            className="h-4 w-4 rounded border-slate-300 text-cyan-700"
          />
          Incluir Unidades Ejecutoras
        </label>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <OrganismosResults loading={loading} fetched={fetched} onNavigate={onNavigate} />
      </section>
    </div>
  );
}
