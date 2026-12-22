import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  fetchConsumidor,
  fetchConsumidorEstablecimientos,
  type CatalogResourceRows,
  type ConsumidorNoticia,
  type ConsumidorProducto,
} from "../api/legacy";
import type { OfficialDocRequest } from "../components/OfficialDocModal";
import { fmtInt } from "../lib/format";
import { buildAssistantHref } from "../router";

const PROD_PRESETS = ["aceite", "arroz", "leche", "yerba"] as const;

function cellText(value: unknown): string {
  if (value === null || value === undefined) {
    return "";
  }
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

function EstabTable({ data }: { data: CatalogResourceRows }) {
  if (data.filas.length === 0) {
    return <p className="surface-muted">Sin filas coincidentes.</p>;
  }
  const cols = data.campos.slice(0, 8);
  return (
    <div className="table-scroll">
      <table className="result-table">
        <thead>
          <tr>
            {cols.map((col) => (
              <th key={col}>{col}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.filas.map((row, rIdx) => (
            <tr key={rIdx}>
              {cols.map((col) => (
                <td key={col}>{cellText(row[col])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ProductoCard({
  item,
  onNavigate,
}: {
  item: ConsumidorProducto;
  onNavigate: (to: string) => void;
}) {
  const title =
    item.nombre || [item.producto, item.marca].filter(Boolean).join(" · ") || "Producto SIPC";
  const meta = [item.producto, item.marca, item.especificacion].filter(Boolean).join(" · ");
  return (
    <article className="parl-item">
      <div className="parl-item-title">{title}</div>
      {meta ? <div className="parl-item-meta">{meta}</div> : null}
      <div className="parl-item-links">
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Buscá información oficial y referencias recientes de precios en Uruguay para "${title}" y decime si hubo alertas o variaciones recientes.`,
                "all",
              ),
            )
          }
        >
          Consultar precios →
        </button>
        <a
          href="https://www.precios.uy/"
          target="_blank"
          rel="noopener noreferrer"
          className="link-quiet-ext"
        >
          precios.uy ↗
        </a>
      </div>
    </article>
  );
}

function NoticiaCard({
  item,
  onOpenDoc,
  onNavigate,
}: {
  item: ConsumidorNoticia;
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  return (
    <article className="parl-item">
      <div className="parl-item-title">{item.titulo}</div>
      <div className="parl-item-links">
        {item.url ? (
          <button
            type="button"
            className="btn-outline-modern doc-mini-btn"
            onClick={() =>
              onOpenDoc({ url: item.url ?? "", title: item.titulo, kicker: "MEF", scope: "all" })
            }
          >
            Leer acá
          </button>
        ) : null}
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Resumí en lenguaje claro este comunicado del MEF / Defensa del Consumidor: "${item.titulo}".`,
                "all",
              ),
            )
          }
        >
          Resumir →
        </button>
        {item.url ? (
          <a href={item.url} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
            Original ↗
          </a>
        ) : null}
      </div>
    </article>
  );
}

export function ConsumidorPage({
  onNavigate,
  onOpenDoc,
}: {
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const [prodQ, setProdQ] = useState("");
  const [prods, setProds] = useState<ConsumidorProducto[]>([]);
  const [noticias, setNoticias] = useState<ConsumidorNoticia[]>([]);
  const [kpiProds, setKpiProds] = useState("—");
  const [kpiEstab, setKpiEstab] = useState("—");
  const [loading, setLoading] = useState(true);
  const [prodError, setProdError] = useState("");
  const [newsError, setNewsError] = useState("");

  const [estabQ, setEstabQ] = useState("");
  const [estabMeta, setEstabMeta] = useState("930 comercios");
  const [estabLoading, setEstabLoading] = useState(false);
  const [estabError, setEstabError] = useState("");
  const [estabData, setEstabData] = useState<CatalogResourceRows | null>(null);

  const runSearch = useCallback((q: string): void => {
    setLoading(true);
    setProdError("");
    setNewsError("");
    fetchConsumidor(q, 12)
      .then((res) => {
        const sipc = res.sipc;
        if (sipc?.total_productos_encontrados !== undefined) {
          setKpiProds(fmtInt(sipc.total_productos_encontrados));
        }
        if (sipc?.total_establecimientos_sipc) {
          setKpiEstab(fmtInt(sipc.total_establecimientos_sipc));
        }
        setProds(sipc?.productos ?? []);
        setNoticias(res.noticias_mef ?? []);
      })
      .catch(() => {
        setProdError("No se pudo consultar el catálogo SIPC en este momento.");
        setNewsError("No se pudieron cargar las novedades del MEF.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        runSearch("");
      }
    });
    return () => {
      active = false;
    };
  }, [runSearch]);

  function handleEstabSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    setEstabLoading(true);
    setEstabError("");
    fetchConsumidorEstablecimientos(estabQ.trim(), 20)
      .then((res) => {
        const total = res.es_total_filtrado ? res.total_coincidencias_filtro : res.total_registros;
        if (total !== undefined) {
          setEstabMeta(
            `${fmtInt(total)} comercio${total === 1 ? "" : "s"}${res.es_total_filtrado ? " (filtrados)" : ""}`,
          );
        }
        setEstabData(res);
      })
      .catch(() => setEstabError("No se pudieron cargar los comercios adheridos en este momento."))
      .finally(() => setEstabLoading(false));
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Precios y Consumidor</h1>
          <p className="explorer-subtitle">
            Catálogo oficial de precios al consumidor (SIPC 2026), novedades del MEF y canales de
            Defensa del Consumidor.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-outline-modern"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  "Explicame cómo hacer un reclamo ante Defensa del Consumidor (Ley 17.250) en Uruguay y qué plazos tengo.",
                  "leyes",
                ),
              )
            }
          >
            Cómo hacer un reclamo →
          </button>
          <a
            href="https://www.precios.uy/"
            target="_blank"
            rel="noopener noreferrer"
            className="btn-outline-modern"
          >
            precios.uy ↗
          </a>
        </div>
      </header>

      <div className="metrics-row">
        <div className="metric-tile">
          <span className="metric-lbl">Productos SIPC 2026</span>
          <span className="metric-val">{kpiProds}</span>
          <span className="metric-sub">Catálogo relevado</span>
        </div>
        <div className="metric-tile">
          <span className="metric-lbl">Establecimientos</span>
          <span className="metric-val">{kpiEstab}</span>
          <span className="metric-sub">Comercios adheridos</span>
        </div>
        <div className="metric-tile">
          <span className="metric-lbl">Atención gratuita</span>
          <span className="metric-val">0800 7005</span>
          <span className="metric-sub">Defensa del Consumidor</span>
        </div>
        <div className="metric-tile">
          <span className="metric-lbl">Marco legal</span>
          <span className="metric-val">Ley 17.250</span>
          <span className="metric-sub">Relaciones de consumo</span>
        </div>
      </div>

      <div className="parl-grid">
        <div className="surface-card parl-panel">
          <div className="surface-top-row">
            <div>
              <h2 className="surface-title">Catálogo de precios (SIPC 2026)</h2>
              <p className="surface-muted">
                Buscá productos relevados en supermercados y comercios de todo el país.
              </p>
            </div>
            <span className="status-pill-ok">En vivo</span>
          </div>
          <form
            className="inline-bar"
            onSubmit={(e) => {
              e.preventDefault();
              runSearch(prodQ.trim());
            }}
          >
            <input
              type="search"
              className="input-modern"
              placeholder="Ej.: aceite, arroz, leche, yerba, fideos…"
              value={prodQ}
              onChange={(e) => setProdQ(e.target.value)}
            />
            <button type="submit" className="btn-primary-modern">
              Buscar
            </button>
          </form>
          <div className="calc-presets">
            {PROD_PRESETS.map((term) => (
              <button
                key={term}
                type="button"
                className={`calc-preset-btn${prodQ.trim().toLowerCase() === term ? " is-active" : ""}`}
                onClick={() => {
                  setProdQ(term);
                  runSearch(term);
                }}
              >
                {term.charAt(0).toUpperCase() + term.slice(1)}
              </button>
            ))}
          </div>
          <div className="parl-list">
            {loading ? (
              <>
                <div className="skeleton skeleton-card" />
                <div className="skeleton skeleton-card" />
              </>
            ) : prodError ? (
              <p className="surface-muted" style={{ margin: 0 }}>
                {prodError}
              </p>
            ) : prods.length === 0 ? (
              <p className="surface-muted" style={{ margin: 0 }}>
                Sin productos encontrados para &quot;{prodQ}&quot;.
              </p>
            ) : (
              prods.map((p, idx) => (
                <ProductoCard key={`${p.nombre ?? p.producto ?? idx}-${idx}`} item={p} onNavigate={onNavigate} />
              ))
            )}
          </div>
        </div>

        <div className="surface-card parl-panel">
          <div className="surface-top-row">
            <div>
              <h2 className="surface-title">Novedades y alertas del MEF</h2>
              <p className="surface-muted">
                Comunicaciones oficiales recientes sobre derechos y precios.
              </p>
            </div>
          </div>
          <div className="parl-list">
            {loading ? (
              <div className="skeleton skeleton-card" />
            ) : newsError ? (
              <p className="surface-muted" style={{ margin: 0 }}>
                {newsError}
              </p>
            ) : noticias.length === 0 ? (
              <p className="surface-muted" style={{ margin: 0 }}>
                Sin comunicaciones recientes para mostrar.
              </p>
            ) : (
              noticias.map((n, idx) => (
                <NoticiaCard
                  key={`${n.titulo}-${idx}`}
                  item={n}
                  onOpenDoc={onOpenDoc}
                  onNavigate={onNavigate}
                />
              ))
            )}
          </div>
          <p className="surface-muted" style={{ margin: "10px 0 0", fontSize: 12.5 }}>
            El archivo completo de precios diarios 2026 pesa más de 1,5 GB; acá podés consultar el
            catálogo de productos, los comercios adheridos y leer las comunicaciones del MEF sin
            salir de la app.
          </p>
        </div>
      </div>

      <div className="surface-card parl-panel" style={{ marginTop: 14 }}>
        <div className="surface-top-row">
          <div>
            <h2 className="surface-title">Comercios adheridos (SIPC 2026)</h2>
            <p className="surface-muted">
              Buscá supermercados y locales relevados por nombre, cadena, dirección o departamento.
            </p>
          </div>
          <span className="mono-pill">{estabMeta}</span>
        </div>
        <form className="inline-bar" onSubmit={handleEstabSubmit}>
          <input
            type="search"
            className="input-modern"
            placeholder="Ej.: Montevideo, Canelones, Disco, Tienda Inglesa, Maldonado…"
            value={estabQ}
            onChange={(e) => setEstabQ(e.target.value)}
          />
          <button type="submit" className="btn-primary-modern">
            Buscar locales
          </button>
        </form>
        <div style={{ marginTop: 10 }}>
          {estabLoading ? (
            <span className="surface-muted">Cargando comercios adheridos…</span>
          ) : estabError ? (
            <p className="surface-muted" style={{ margin: 0 }}>
              {estabError}
            </p>
          ) : estabData ? (
            <EstabTable data={estabData} />
          ) : (
            <p className="surface-muted" style={{ margin: 0 }}>
              Tocá «Buscar locales» o filtrá por ciudad/cadena para ver el listado acá mismo.
            </p>
          )}
        </div>
      </div>
    </>
  );
}
