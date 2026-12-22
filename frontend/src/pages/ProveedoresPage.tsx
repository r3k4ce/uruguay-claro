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
    <tr>
      <td>
        <HubLink href={href} onNavigate={onNavigate}>
          {item.canonical_name}
        </HubLink>
      </td>
      <td>
        <code>{item.rut}</code>
      </td>
      <td>
        <div className="hub-inline-links">
          <span>{item.departamento || "—"}</span>
          {item.rupe_estado ? (
            <Badge tone={statusBadgeTone(item.rupe_estado)}>{item.rupe_estado}</Badge>
          ) : null}
        </div>
      </td>
      <td className="hub-num">{fmtInt(item.adjudicaciones)}</td>
      <td className="hub-num">{fmtInt(item.organismos_distintos)}</td>
      <td className="hub-num">
        <strong>{fmtMoney(item.total_monto, moneda, false)}</strong>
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
    return <div className="hub-loading">Consultando proveedores…</div>;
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
    <>
      <p className="hub-section-sub" style={{ marginBottom: 8 }}>
        {fmtInt(data.total)} proveedores con adjudicaciones válidas en{" "}
        <strong>{data.moneda}</strong> (mostrando top {data.items.length})
      </p>
      <DataTableRegion label="Ranking de proveedores del Estado">
        <table className="hub-table">
          <thead>
            <tr>
              <th>Proveedor</th>
              <th>RUT / ID</th>
              <th>Depto. / Estado RUPE</th>
              <th className="hub-num">Adjud.</th>
              <th className="hub-num">Org.</th>
              <th className="hub-num">Total ({data.moneda})</th>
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
    </>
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
    <>
      <Breadcrumb
        items={[{ label: "Inicio", href: "/" }, { label: "Proveedores" }]}
        onNavigate={onNavigate}
      />
      <div className="hub-profile-head">
        <div>
          <h1 className="hub-profile-title">Proveedores del Estado</h1>
          <p className="hub-profile-sub">
            Ranking determinista por moneda original (sin mezclar UYU/USD/UI y excluyendo anomalías
            OCDS en cuarentena). Cruzado con RUPE.
          </p>
        </div>
      </div>

      <div className="hub-filters">
        <input
          type="search"
          aria-label="Buscar proveedor"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Buscar razón social o RUT de 12 dígitos…"
        />
        <select aria-label="Año" value={anio} onChange={(e) => setAnio(e.target.value)}>
          <option value="">Todos los años (2024–2026)</option>
          <option value="2026">Año: 2026</option>
          <option value="2025">Año: 2025</option>
          <option value="2024">Año: 2024</option>
        </select>
        <select aria-label="Moneda" value={moneda} onChange={(e) => setMoneda(e.target.value)}>
          <option value="UYU">Moneda: Pesos (UYU)</option>
          <option value="USD">Moneda: Dólares (USD)</option>
          <option value="UI">Moneda: Unidades Indexadas (UI)</option>
          <option value="EUR">Moneda: Euros (EUR)</option>
        </select>
        <select aria-label="Estado RUPE" value={estado} onChange={(e) => setEstado(e.target.value)}>
          <option value="">Cualquier estado RUPE</option>
          <option value="ACTIVO">ACTIVO</option>
          <option value="EN INGRESO">EN INGRESO</option>
          <option value="SUSPENDIDO">SUSPENDIDO</option>
        </select>
        <select aria-label="Ordenar proveedores" value={sort} onChange={(e) => setSort(e.target.value)}>
          <option value="monto">Mayor monto adjudicado</option>
          <option value="adjudicaciones">Más adjudicaciones</option>
        </select>
      </div>

      <section className="hub-section">
        <ProveedoresResults
          loading={loading}
          fetched={fetched}
          moneda={moneda}
          anio={anio}
          onNavigate={onNavigate}
        />
      </section>
    </>
  );
}
