import { useEffect, useState } from "react";
import { hubApi } from "../api/client";
import type { PersonaListItem, PersonasListResponse } from "../api/types";
import { HubLink } from "../components/HubLink";
import { Badge, Breadcrumb, DataTableRegion, Notice } from "../components/ui";
import { fmtInt, fmtPartido } from "../lib/format";
import { useDebouncedValue } from "../lib/useDebouncedValue";

interface FetchState {
  key: string;
  data?: PersonasListResponse;
  error?: string;
}

function CargoBadges({ item }: { item: PersonaListItem }) {
  const isSenado = item.camara === "Cámara de Senadores";
  const hasSpecialCargo =
    Boolean(item.cargo) && item.cargo !== "Diputado/a" && item.cargo !== "Senador/a";
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Badge tone={isSenado ? "accent" : "neutral"}>{isSenado ? "Senado" : "Diputados"}</Badge>
      {hasSpecialCargo ? <Badge tone="ok">{item.cargo}</Badge> : null}
    </div>
  );
}

function PedidosCell({ item }: { item: PersonaListItem }) {
  if (item.camara === "Cámara de Senadores") {
    return <>—</>;
  }
  if (item.pedidos_count > 0) {
    return <strong>{fmtInt(item.pedidos_count)}</strong>;
  }
  return <>0</>;
}

function PersonaRow({
  item,
  onNavigate,
}: {
  item: PersonaListItem;
  onNavigate: (to: string) => void;
}) {
  return (
    <tr className="border-t border-slate-100 hover:bg-slate-50">
      <td className="px-4 py-3 text-sm">
        <HubLink
          href={`/persona/${item.slug}`}
          onNavigate={onNavigate}
          className="font-medium text-cyan-800 hover:underline"
        >
          {item.canonical_name}
        </HubLink>
      </td>
      <td className="px-4 py-3 text-sm">
        <CargoBadges item={item} />
      </td>
      <td className="px-4 py-3 text-sm text-slate-700">{fmtPartido(item.partido) || "—"}</td>
      <td className="px-4 py-3 text-sm text-slate-600">{item.departamento || "—"}</td>
      <td className="px-4 py-3 text-right text-sm text-slate-900 tabular-nums">
        {item.asistencia_pct != null ? `${item.asistencia_pct}%` : "—"}
      </td>
      <td className="px-4 py-3 text-right text-sm">
        {item.ddjj_count > 0 ? <Badge tone="ok">{fmtInt(item.ddjj_count)}</Badge> : "—"}
      </td>
      <td className="px-4 py-3 text-right text-sm text-slate-900 tabular-nums">
        <PedidosCell item={item} />
      </td>
    </tr>
  );
}

function PersonasResults({
  loading,
  fetched,
  onNavigate,
}: {
  loading: boolean;
  fetched: FetchState | null;
  onNavigate: (to: string) => void;
}) {
  if (loading) {
    return <p className="py-4 text-sm text-slate-500">Consultando legisladores…</p>;
  }
  if (fetched?.error) {
    return <Notice tone="warn">{fetched.error}</Notice>;
  }
  const data = fetched?.data;
  if (!data || data.items.length === 0) {
    return <Notice>No se encontraron legisladores con esos filtros.</Notice>;
  }
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-500">{fmtInt(data.total)} legisladores/suplentes</p>
      <DataTableRegion label="Nómina de legisladores">
        <table className="w-full min-w-[720px] border-collapse text-left">
          <thead className="bg-slate-50 text-xs font-semibold tracking-wide text-slate-600 uppercase">
            <tr>
              <th className="px-4 py-2.5">Legislador/a</th>
              <th className="px-4 py-2.5">Cámara / Cargo</th>
              <th className="px-4 py-2.5">Partido</th>
              <th className="px-4 py-2.5">Depto.</th>
              <th className="px-4 py-2.5 text-right">Asistencia</th>
              <th className="px-4 py-2.5 text-right">DDJJ</th>
              <th className="px-4 py-2.5 text-right">Pedidos</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((item) => (
              <PersonaRow key={item.slug} item={item} onNavigate={onNavigate} />
            ))}
          </tbody>
        </table>
      </DataTableRegion>
    </div>
  );
}

export function PersonasPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [q, setQ] = useState("");
  const [camara, setCamara] = useState("");
  const [partido, setPartido] = useState("");
  const debouncedQ = useDebouncedValue(q.trim(), 180);

  const queryKey = `${debouncedQ}|${camara}|${partido}`;
  const [fetched, setFetched] = useState<FetchState | null>(null);
  const loading = fetched?.key !== queryKey;

  useEffect(() => {
    let active = true;
    hubApi
      .personas({ q: debouncedQ, camara, partido, limit: 150 })
      .then((data) => {
        if (active) {
          setFetched({ key: queryKey, data });
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setFetched({
            key: queryKey,
            error: err instanceof Error ? err.message : "No se pudieron consultar los legisladores.",
          });
        }
      });
    return () => {
      active = false;
    };
  }, [debouncedQ, camara, partido, queryKey]);

  return (
    <div className="space-y-5">
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Legisladores" }]}
        onNavigate={onNavigate}
      />
      <header>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
          Legisladores — Parlamento (Leg. 50)
        </h1>
        <p className="mt-1.5 text-sm text-slate-600">
          Cámara de Senadores y Cámara de Representantes con asistencias a sesiones, pedidos de
          informes (Diputados) y declaraciones juradas digitales de JUTEP vinculadas sin falsos
          positivos.
        </p>
      </header>

      <div className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-xs sm:grid-cols-3">
        <input
          type="search"
          aria-label="Buscar legislador"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Buscar por nombre o apellido…"
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm text-slate-900 focus:border-cyan-700 focus:ring-2 focus:ring-cyan-100 focus:outline-none"
        />
        <select
          aria-label="Cámara"
          value={camara}
          onChange={(e) => setCamara(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
          <option value="">Todas las cámaras</option>
          <option value="senadores">Cámara de Senadores</option>
          <option value="diputados">Cámara de Representantes</option>
        </select>
        <select
          aria-label="Partido"
          value={partido}
          onChange={(e) => setPartido(e.target.value)}
          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
        >
          <option value="">Todos los partidos</option>
          <option value="Frente Amplio">Frente Amplio</option>
          <option value="Partido Nacional">Partido Nacional</option>
          <option value="Partido Colorado">Partido Colorado</option>
          <option value="Identidad Soberana">Identidad Soberana</option>
          <option value="Cabildo Abierto">Cabildo Abierto</option>
          <option value="Partido Independiente">Partido Independiente</option>
        </select>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <PersonasResults loading={loading} fetched={fetched} onNavigate={onNavigate} />
      </section>
    </div>
  );
}
