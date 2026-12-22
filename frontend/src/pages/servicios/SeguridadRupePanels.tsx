import { useCallback, useEffect, useState } from "react";
import { fetchRupe, fetchServicios, type RupeProveedor } from "../../api/legacy";
import { fmtInt, fmtUyuShort } from "../../lib/format";
import { buildAssistantHref } from "../../router";

interface SeguridadResponse {
  error?: string;
  fuente?: string;
  total_registros?: number;
  departamento?: string;
  por_anio?: Array<{ anio: string | number; cantidad: number }>;
  por_departamento?: Array<{ departamento: string; cantidad: number }>;
  muestra?: Array<Record<string, unknown>>;
}

function MuestraCard({ tipo, row }: { tipo: string; row: Record<string, unknown> }) {
  if (tipo === "homicidios") {
    const meta = [row.fecha ?? row.anio, row.departamento, row.jurisdiccion]
      .filter(Boolean)
      .join(" · ");
    const title = String(row.lugar ?? row.motivo ?? "Registro oficial");
    const estado = row.estado ? ` · ${String(row.estado)}` : "";
    return (
      <article className="parl-item">
        <div className="parl-item-meta">{meta}</div>
        <div className="parl-item-title">
          {title}
          {estado}
        </div>
      </article>
    );
  }
  const txt = Object.entries(row)
    .slice(0, 5)
    .map(([k, v]) => `${k}: ${String(v ?? "")}`)
    .join(" · ");
  return (
    <article className="parl-item">
      <div className="parl-item-meta">{txt}</div>
    </article>
  );
}

function SeguridadBody({ data, tipo }: { data: SeguridadResponse; tipo: string }) {
  const anios = data.por_anio ?? [];
  const deptos = data.por_departamento ?? [];
  const muestra = data.muestra ?? [];
  return (
    <>
      <div className="calc-summary-banner">
        <span className="calc-summary-kicker">{data.fuente ?? "Ministerio del Interior"}</span>
        <span className="calc-summary-value">{fmtInt(data.total_registros ?? 0)} registros</span>
        <span className="calc-summary-sub">Alcance: {data.departamento ?? "Todo el país"}</span>
      </div>
      {anios.length > 0 ? (
        <div style={{ marginTop: 12 }}>
          <h3 className="surface-title" style={{ fontSize: 14.5, margin: "0 0 8px" }}>
            Por año
          </h3>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {anios.map((r, idx) => (
              <span key={idx} className="mono-pill">
                {r.anio}: {fmtInt(r.cantidad)}
              </span>
            ))}
          </div>
        </div>
      ) : null}
      {deptos.length > 0 ? (
        <div style={{ marginTop: 12 }}>
          <h3 className="surface-title" style={{ fontSize: 14.5, margin: "0 0 8px" }}>
            Departamentos con más registros
          </h3>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {deptos.map((r, idx) => (
              <span key={idx} className="mono-pill">
                {r.departamento}: {fmtInt(r.cantidad)}
              </span>
            ))}
          </div>
        </div>
      ) : null}
      {muestra.length > 0 ? (
        <div className="parl-list" style={{ marginTop: 12 }}>
          {muestra.slice(0, 6).map((row, idx) => (
            <MuestraCard key={idx} tipo={tipo} row={row} />
          ))}
        </div>
      ) : null}
    </>
  );
}

export function SeguridadPanel() {
  const [tipo, setTipo] = useState("homicidios");
  const [depto, setDepto] = useState("");
  const [data, setData] = useState<SeguridadResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const search = useCallback((nextTipo: string, nextDepto: string): void => {
    setLoading(true);
    setError("");
    fetchServicios<SeguridadResponse>({
      categoria: "seguridad",
      tipo: nextTipo,
      departamento: nextDepto || undefined,
      limit: 12,
    })
      .then((res) => {
        if (res.error) {
          setError(res.error);
          return;
        }
        setData(res);
      })
      .catch(() => setError("No se pudieron consultar los datos de seguridad."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        search("homicidios", "");
      }
    });
    return () => {
      active = false;
    };
  }, [search]);

  return (
    <div className="surface-card parl-panel">
      <div>
        <h2 className="surface-title">Estadísticas de seguridad (Ministerio del Interior)</h2>
        <p className="surface-muted">Registros oficiales por año y departamento.</p>
      </div>
      <form
        className="inline-bar"
        onSubmit={(e) => {
          e.preventDefault();
          search(tipo, depto.trim());
        }}
      >
        <select
          className="input-modern"
          style={{ maxWidth: 210 }}
          value={tipo}
          onChange={(e) => setTipo(e.target.value)}
        >
          <option value="homicidios">Homicidios dolosos</option>
          <option value="delitos_sexuales">Delitos sexuales</option>
          <option value="sistema_carcelario">Sistema carcelario</option>
        </select>
        <input
          type="text"
          className="input-modern"
          placeholder="Departamento (opcional, ej.: Montevideo)"
          value={depto}
          onChange={(e) => setDepto(e.target.value)}
        />
        <button type="submit" className="btn-primary-modern">
          Consultar
        </button>
      </form>
      {loading ? (
        <div className="skeleton skeleton-card" />
      ) : error ? (
        <p className="surface-muted" style={{ margin: 0 }}>
          {error}
        </p>
      ) : data ? (
        <SeguridadBody data={data} tipo={tipo} />
      ) : null}
    </div>
  );
}

export function RupePanel({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [q, setQ] = useState("");
  const [estado, setEstado] = useState("");
  const [items, setItems] = useState<RupeProveedor[]>([]);
  const [total, setTotal] = useState(0);
  const [corte, setCorte] = useState("RUPE 2026");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const search = useCallback((nextQ: string, nextEstado: string): void => {
    setLoading(true);
    setError("");
    fetchRupe({ q: nextQ || undefined, estado: nextEstado || undefined, limit: 12 })
      .then((res) => {
        if (res.error) {
          setError(res.error);
          return;
        }
        setItems(res.proveedores ?? []);
        setTotal(res.total_coincidentes ?? 0);
        setCorte(res.corte ?? "RUPE 2026");
      })
      .catch(() => setError("No se pudo consultar el registro RUPE."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        search("", "");
      }
    });
    return () => {
      active = false;
    };
  }, [search]);

  return (
    <div className="surface-card parl-panel">
      <div>
        <h2 className="surface-title">Proveedores del Estado (RUPE 2026)</h2>
        <p className="surface-muted">
          Verificá el estado registral de empresas y su cruce con las adjudicaciones de Compras
          Estatales 2026.
        </p>
      </div>
      <form
        className="inline-bar"
        onSubmit={(e) => {
          e.preventDefault();
          search(q.trim(), estado);
        }}
      >
        <input
          type="search"
          className="input-modern"
          placeholder="Nombre o RUT (ej.: ANTEL, construcción, software)…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <select
          className="input-modern"
          style={{ maxWidth: 170 }}
          value={estado}
          onChange={(e) => setEstado(e.target.value)}
        >
          <option value="">Todos los estados</option>
          <option value="ACTIVO">Activo</option>
          <option value="EN INGRESO">En ingreso</option>
          <option value="BAJA DGI">Baja DGI</option>
          <option value="BAJA VOLUNTARIA">Baja voluntaria</option>
        </select>
        <button type="submit" className="btn-primary-modern">
          Buscar
        </button>
      </form>
      {loading ? (
        <div className="skeleton skeleton-card" />
      ) : error ? (
        <p className="surface-muted" style={{ margin: 0 }}>
          {error}
        </p>
      ) : (
        <>
          <p className="semana-meta" style={{ margin: "0 0 8px" }}>
            {fmtInt(total)} proveedores coincidentes · {corte}
          </p>
          <div className="parl-list">
            {items.length === 0 ? (
              <p className="surface-muted" style={{ margin: 0 }}>
                Sin proveedores encontrados para &quot;{q}&quot;.
              </p>
            ) : (
              items.map((p, idx) => (
                <article key={`${p.rut_o_id ?? p.nombre ?? idx}-${idx}`} className="parl-item">
                  <div className="parl-item-meta">
                    {[p.estado, p.rut_o_id ? `ID ${p.rut_o_id}` : "", p.departamento ?? p.pais]
                      .filter(Boolean)
                      .join(" · ")}
                  </div>
                  <div className="parl-item-title">{p.nombre ?? "Proveedor"}</div>
                  {p.domicilio ? (
                    <div className="parl-item-meta">
                      {[p.domicilio, p.localidad].filter(Boolean).join(" · ")}
                    </div>
                  ) : null}
                  {p.compras_2026_count ? (
                    <div className="parl-item-meta">
                      <strong>{fmtInt(p.compras_2026_count)}</strong> adjudicaciones 2026 ·{" "}
                      {fmtUyuShort(p.compras_2026_total_uyu ?? 0)}
                    </div>
                  ) : null}
                  <div className="parl-item-links">
                    <button
                      type="button"
                      className="btn-text-accent"
                      onClick={() =>
                        onNavigate(
                          buildAssistantHref(
                            `Buscá el estado en RUPE y las compras estatales adjudicadas a "${p.nombre ?? ""}"${p.rut_o_id ? ` (${p.rut_o_id})` : ""}.`,
                            "compras",
                          ),
                        )
                      }
                    >
                      Ver compras y perfil →
                    </button>
                  </div>
                </article>
              ))
            )}
          </div>
        </>
      )}
    </div>
  );
}
