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
    <tr>
      <td>
        <div className="hub-inline-links">
          <HubLink href={`/organismo/${item.slug}`} onNavigate={onNavigate}>
            {item.canonical_name}
          </HubLink>
          {item.short_name ? <Badge tone="accent">{item.short_name}</Badge> : null}
          {item.entity_type === "ue" ? <Badge>UE</Badge> : null}
        </div>
      </td>
      <td>{item.clasificacion ?? ""}</td>
      <td className="hub-num">
        {item.presupuesto_2026_uyu != null ? (
          fmtMoney(item.presupuesto_2026_uyu, "UYU", true)
        ) : (
          <Badge>No aplica</Badge>
        )}
      </td>
      <td className="hub-num">{fmtInt(item.compras_count)}</td>
      <td className="hub-num">{item.pedidos_count > 0 ? fmtInt(item.pedidos_count) : "—"}</td>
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
    return <div className="hub-loading">Consultando organismos…</div>;
  }
  if (fetched?.error) {
    return <Notice tone="warn">{fetched.error}</Notice>;
  }
  const data = fetched?.data;
  if (!data || data.items.length === 0) {
    return <Notice>No se encontraron organismos con esos filtros.</Notice>;
  }
  return (
    <>
      <p className="hub-section-sub" style={{ marginBottom: 8 }}>
        {fmtInt(data.total)} resultados
      </p>
      <DataTableRegion label="Directorio de organismos públicos">
        <table className="hub-table">
          <thead>
            <tr>
              <th>Organismo</th>
              <th>Clasificación</th>
              <th className="hub-num">Presup. 2026 (UYU)</th>
              <th className="hub-num">Adjudicaciones</th>
              <th className="hub-num">Pedidos inf.</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((item) => (
              <OrganismoRow key={item.slug} item={item} onNavigate={onNavigate} />
            ))}
          </tbody>
        </table>
      </DataTableRegion>
    </>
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
    <>
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Organismos" }]}
        onNavigate={onNavigate}
      />
      <div className="hub-profile-head">
        <div>
          <h1 className="hub-profile-title">Organismos públicos de Uruguay</h1>
          <p className="hub-profile-sub">
            Administración Central, Art. 220, Entes Autónomos y Servicios Descentralizados (Art.
            221), Gobiernos Departamentales y Unidades Ejecutoras.
          </p>
        </div>
      </div>

      <div className="hub-filters">
        <input
          type="search"
          aria-label="Filtrar organismos"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Filtrar por nombre o sigla (ej: MSP, ASSE, UTE, Canelones)…"
        />
        <select
          aria-label="Clasificación"
          value={clasificacion}
          onChange={(e) => setClasificacion(e.target.value)}
        >
          <option value="">Todas las clasificaciones</option>
          <option value="Administración Central">Administración Central</option>
          <option value="Art. 220">Organismos del Art. 220</option>
          <option value="Art. 221">Entes y Serv. Descentralizados (Art. 221)</option>
          <option value="Gobiernos Departamentales">Intendencias y Juntas</option>
        </select>
        <select aria-label="Ordenar organismos" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="compras">Ordenar por cantidad de compras</option>
          <option value="presupuesto">Ordenar por presupuesto 2026</option>
          <option value="pedidos">Ordenar por pedidos de informes</option>
          <option value="nombre">Ordenar A–Z</option>
        </select>
        <label className="hub-checkbox">
          <input
            type="checkbox"
            checked={includeUes}
            onChange={(e) => setIncludeUes(e.target.checked)}
          />
          Incluir Unidades Ejecutoras
        </label>
      </div>

      <section className="hub-section">
        <OrganismosResults loading={loading} fetched={fetched} onNavigate={onNavigate} />
      </section>
    </>
  );
}
