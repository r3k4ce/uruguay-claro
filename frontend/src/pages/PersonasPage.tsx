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
    <div className="hub-inline-links">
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
    <tr>
      <td>
        <HubLink href={`/persona/${item.slug}`} onNavigate={onNavigate}>
          {item.canonical_name}
        </HubLink>
      </td>
      <td>
        <CargoBadges item={item} />
      </td>
      <td>{fmtPartido(item.partido) || "—"}</td>
      <td>{item.departamento || "—"}</td>
      <td className="hub-num">{item.asistencia_pct != null ? `${item.asistencia_pct}%` : "—"}</td>
      <td className="hub-num">
        {item.ddjj_count > 0 ? <Badge tone="ok">{fmtInt(item.ddjj_count)}</Badge> : "—"}
      </td>
      <td className="hub-num">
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
    return <div className="hub-loading">Consultando legisladores…</div>;
  }
  if (fetched?.error) {
    return <Notice tone="warn">{fetched.error}</Notice>;
  }
  const data = fetched?.data;
  if (!data || data.items.length === 0) {
    return <Notice>No se encontraron legisladores con esos filtros.</Notice>;
  }
  return (
    <>
      <p className="hub-section-sub" style={{ marginBottom: 8 }}>
        {fmtInt(data.total)} legisladores/suplentes
      </p>
      <DataTableRegion label="Nómina de legisladores">
        <table className="hub-table">
          <thead>
            <tr>
              <th>Legislador/a</th>
              <th>Cámara / Cargo</th>
              <th>Partido</th>
              <th>Depto.</th>
              <th className="hub-num">Asistencia</th>
              <th className="hub-num">DDJJ</th>
              <th className="hub-num">Pedidos</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((item) => (
              <PersonaRow key={item.slug} item={item} onNavigate={onNavigate} />
            ))}
          </tbody>
        </table>
      </DataTableRegion>
    </>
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
    <>
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Legisladores" }]}
        onNavigate={onNavigate}
      />
      <div className="hub-profile-head">
        <div>
          <h1 className="hub-profile-title">Legisladores — Parlamento (Leg. 50)</h1>
          <p className="hub-profile-sub">
            Cámara de Senadores y Cámara de Representantes con asistencias a sesiones, pedidos de
            informes (Diputados) y declaraciones juradas digitales de JUTEP vinculadas sin falsos
            positivos.
          </p>
        </div>
      </div>

      <div className="hub-filters">
        <input
          type="search"
          aria-label="Buscar legislador"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Buscar por nombre o apellido…"
        />
        <select aria-label="Cámara" value={camara} onChange={(e) => setCamara(e.target.value)}>
          <option value="">Todas las cámaras</option>
          <option value="senadores">Cámara de Senadores</option>
          <option value="diputados">Cámara de Representantes</option>
        </select>
        <select aria-label="Partido" value={partido} onChange={(e) => setPartido(e.target.value)}>
          <option value="">Todos los partidos</option>
          <option value="Frente Amplio">Frente Amplio</option>
          <option value="Partido Nacional">Partido Nacional</option>
          <option value="Partido Colorado">Partido Colorado</option>
          <option value="Identidad Soberana">Identidad Soberana</option>
          <option value="Cabildo Abierto">Cabildo Abierto</option>
          <option value="Partido Independiente">Partido Independiente</option>
        </select>
      </div>

      <section className="hub-section">
        <PersonasResults loading={loading} fetched={fetched} onNavigate={onNavigate} />
      </section>
    </>
  );
}
