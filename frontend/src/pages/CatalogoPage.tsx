import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  fetchCatalogoRecurso,
  searchCatalogo,
  type CatalogDataset,
  type CatalogResource,
  type CatalogResourceRows,
} from "../api/legacy";
import { fmtInt, safeUrl } from "../lib/format";
import { buildAssistantHref } from "../router";

function cellText(value: unknown): string {
  if (value === null || value === undefined) {
    return "";
  }
  if (typeof value === "object") {
    return JSON.stringify(value);
  }
  return String(value);
}

function ResourcePreviewTable({ data }: { data: CatalogResourceRows }) {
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

function PreviewBody({
  loading,
  error,
  tableData,
  queryable,
  resIdx,
  filterText,
  fallbackUrl,
  onSelectRes,
  onFilterTextChange,
  onFilterSubmit,
}: {
  loading: boolean;
  error: string;
  tableData: CatalogResourceRows | null;
  queryable: CatalogResource[];
  resIdx: number;
  filterText: string;
  fallbackUrl: string;
  onSelectRes: (idx: number) => void;
  onFilterTextChange: (val: string) => void;
  onFilterSubmit: () => void;
}) {
  if (loading) {
    return <span className="surface-muted">Cargando filas reales desde el registro oficial…</span>;
  }
  if (error) {
    return (
      <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
        <p className="surface-muted" style={{ margin: 0 }}>
          {error}
        </p>
        <a
          href={safeUrl(fallbackUrl)}
          target="_blank"
          rel="noopener noreferrer"
          className="link-quiet-ext"
          style={{ whiteSpace: "nowrap", flexShrink: 0 }}
        >
          Original ↗
        </a>
      </div>
    );
  }
  if (!tableData) {
    return null;
  }
  const totalNum = tableData.es_total_filtrado
    ? tableData.total_coincidencias_filtro
    : tableData.total_registros;
  const totalTxt =
    totalNum !== undefined
      ? `${fmtInt(totalNum)} filas${tableData.es_total_filtrado ? " (filtradas)" : ""}`
      : `${tableData.filas.length} filas`;
  return (
    <>
      <div className="doc-preview-toolbar">
        <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
          <span className="mono-pill">{totalTxt}</span>
          {queryable.length > 1 ? (
            <select
              className="select-modern"
              style={{ height: 28, fontSize: 12, padding: "0 6px" }}
              value={resIdx}
              onChange={(e) => onSelectRes(Number(e.target.value))}
            >
              {queryable.map((r, i) => (
                <option key={`${r.id ?? r.url}-${i}`} value={i}>
                  {r.name || r.format || `Archivo ${i + 1}`}
                </option>
              ))}
            </select>
          ) : null}
        </div>
        <a
          href={safeUrl(tableData.url_oficial ?? fallbackUrl)}
          target="_blank"
          rel="noopener noreferrer"
          className="link-quiet-ext"
        >
          Archivo ↗
        </a>
      </div>
      <form
        className="inline-bar"
        style={{ gap: 6 }}
        onSubmit={(e) => {
          e.preventDefault();
          onFilterSubmit();
        }}
      >
        <input
          type="search"
          className="input-modern"
          style={{ height: 30, fontSize: 12.5 }}
          placeholder="Filtrar filas dentro de este archivo…"
          value={filterText}
          onChange={(e) => onFilterTextChange(e.target.value)}
        />
        <button type="submit" className="btn-outline-modern doc-mini-btn">
          Filtrar
        </button>
      </form>
      <ResourcePreviewTable data={tableData} />
    </>
  );
}

function cardToggleLabel(loading: boolean, open: boolean, loaded: boolean): string {
  if (loading) {
    return "Cargando…";
  }
  return open && loaded ? "Ocultar datos" : "Ver datos acá";
}

function filterQueryableResources(resources: CatalogResource[] | undefined) {
  const list = (resources ?? []).filter(
    (r) => r.datastore_active || /csv|json|txt/i.test(r.format ?? ""),
  );
  const defaultRes = list.find((r) => r.datastore_active) ?? list[0] ?? null;
  return { queryable: list, defaultRes };
}

function DatasetCard({
  ds,
  onNavigate,
}: {
  ds: CatalogDataset;
  onNavigate: (to: string) => void;
}) {
  const { queryable, defaultRes } = filterQueryableResources(ds.resources);

  const [open, setOpen] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [resIdx, setResIdx] = useState(() => (defaultRes ? queryable.indexOf(defaultRes) : 0));
  const [filterText, setFilterText] = useState("");
  const [tableData, setTableData] = useState<CatalogResourceRows | null>(null);

  const loadResource = useCallback(
    (idx: number, qFilter: string): void => {
      const target = queryable[idx] ?? defaultRes;
      if (!target) {
        return;
      }
      setOpen(true);
      setLoading(true);
      setError("");
      fetchCatalogoRecurso({
        resourceId: target.datastore_active ? target.id : undefined,
        url: target.datastore_active ? undefined : target.url,
        q: qFilter,
        limit: 20,
      })
        .then((res) => {
          setTableData(res);
          setLoaded(true);
        })
        .catch((err: unknown) => {
          setError(
            err instanceof Error ? err.message : "Este archivo no permite vista previa directa.",
          );
        })
        .finally(() => setLoading(false));
    },
    [defaultRes, queryable],
  );

  function handleToggle(): void {
    if (loaded) {
      setOpen((prev) => !prev);
      return;
    }
    loadResource(resIdx, "");
  }

  const orgName = ds.organization ?? "Organismo público";
  const portalHref = safeUrl(ds.url);

  return (
    <article className="dataset-card">
      <span className="dataset-org">{orgName}</span>
      <h3 className="dataset-title">{ds.title}</h3>
      <p className="dataset-desc">{ds.notes ?? "Publicación oficial de datos abiertos."}</p>
      <div className="dataset-foot">
        <span>Act. {ds.metadata_modified ?? "s/f"}</span>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          {defaultRes ? (
            <button
              type="button"
              className="btn-outline-modern doc-mini-btn"
              disabled={loading}
              onClick={handleToggle}
            >
              {cardToggleLabel(loading, open, loaded)}
            </button>
          ) : null}
          <button
            type="button"
            className="btn-text-accent"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Explicame para qué sirve la publicación oficial "${ds.title}" de ${orgName} y qué información contiene.`,
                  "catalogo",
                ),
              )
            }
          >
            Explicar
          </button>
          {portalHref !== "#" ? (
            <a
              href={portalHref}
              target="_blank"
              rel="noopener noreferrer"
              className="link-quiet-ext"
            >
              Portal ↗
            </a>
          ) : null}
        </div>
      </div>
      {open ? (
        <div className="doc-preview-box">
          <PreviewBody
            loading={loading}
            error={error}
            tableData={tableData}
            queryable={queryable}
            resIdx={resIdx}
            filterText={filterText}
            fallbackUrl={queryable[resIdx]?.url ?? ds.url}
            onSelectRes={(nextIdx) => {
              setResIdx(nextIdx);
              setFilterText("");
              loadResource(nextIdx, "");
            }}
            onFilterTextChange={setFilterText}
            onFilterSubmit={() => loadResource(resIdx, filterText.trim())}
          />
        </div>
      ) : null}
    </article>
  );
}

export function CatalogoPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [query, setQuery] = useState("");
  const [soloTransp, setSoloTransp] = useState(true);
  const [datasets, setDatasets] = useState<CatalogDataset[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [source, setSource] = useState("Oficial");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const runSearch = useCallback((q: string, transp: boolean): void => {
    setLoading(true);
    setError("");
    searchCatalogo(q, transp, 12)
      .then((res) => {
        setDatasets(res.datasets);
        setTotal(res.total);
        setSource(res.source === "en_vivo" ? "Actualizado" : "Oficial");
      })
      .catch(() => {
        setDatasets([]);
        setError("No se pudieron cargar las publicaciones.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        runSearch("", true);
      }
    });
    return () => {
      active = false;
    };
  }, [runSearch]);

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    runSearch(query.trim(), soloTransp);
  }

  const statusText = loading
    ? "Cargando publicaciones…"
    : error || `${fmtInt(total)} publicaciones${query.trim() ? ` para "${query.trim()}"` : ""}`;

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Datos abiertos</h1>
          <p className="explorer-subtitle">
            Publicaciones oficiales de organismos públicos en <strong>catalogodatos.gub.uy</strong>.
          </p>
        </div>
        <a
          href="https://catalogodatos.gub.uy/"
          target="_blank"
          rel="noopener noreferrer"
          className="btn-outline-modern"
        >
          Ir al portal ↗
        </a>
      </header>

      <div className="surface-card catalog-bar">
        <form className="inline-bar" onSubmit={handleSubmit}>
          <input
            type="search"
            className="input-modern"
            placeholder="Ej.: RUPE, declaraciones juradas, BCU…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <label className="checkbox-pill">
            <input
              type="checkbox"
              checked={soloTransp}
              onChange={(e) => {
                setSoloTransp(e.target.checked);
                runSearch(query.trim(), e.target.checked);
              }}
            />
            <span>Solo Transparencia</span>
          </label>
          <button type="submit" className="btn-primary-modern">
            Buscar
          </button>
        </form>
        <div className="catalog-status-row">
          <span>{statusText}</span>
          <span className="mono-pill">{source}</span>
        </div>
      </div>

      <div className="catalog-grid">
        {loading ? (
          <>
            <div className="skeleton skeleton-card" />
            <div className="skeleton skeleton-card" />
            <div className="skeleton skeleton-card" />
          </>
        ) : datasets.length === 0 ? (
          <div
            className="surface-card"
            style={{ gridColumn: "1 / -1", textAlign: "center", color: "var(--ink-muted)" }}
          >
            Sin publicaciones con ese criterio.
          </div>
        ) : (
          datasets.map((ds, idx) => (
            <DatasetCard key={`${ds.url}-${idx}`} ds={ds} onNavigate={onNavigate} />
          ))
        )}
      </div>
    </>
  );
}
