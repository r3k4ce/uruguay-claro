import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import {
  fetchNormaDetalle,
  fetchNormas,
  searchNormas,
  type NormaArticle,
  type NormaSummary,
} from "../api/legacy";
import { fmtInt, safeUrl } from "../lib/format";
import { buildAssistantHref } from "../router";

function normaCode(n: {
  tipo?: string;
  tipo_norma?: string;
  nro_norma?: string;
  anio_norma?: string | number;
}): string {
  const isConst =
    n.tipo === "constitucion" || (n.tipo_norma ?? "").toUpperCase().startsWith("CONSTITUC");
  if (isConst) {
    return "Constitución";
  }
  return `${n.tipo_norma ?? "Ley"} N° ${n.nro_norma ?? ""}/${n.anio_norma ?? ""}`;
}

function GlobalHitsBox({
  query,
  hits,
  loading,
  error,
  onClose,
  onOpenNorm,
  onNavigate,
}: {
  query: string;
  hits: NormaArticle[];
  loading: boolean;
  error: string;
  onClose: () => void;
  onOpenNorm: (normaId: string, q: string) => void;
  onNavigate: (to: string) => void;
}) {
  if (loading) {
    return (
      <div className="global-laws-results">
        <div className="skeleton skeleton-card" />
      </div>
    );
  }
  if (error) {
    return (
      <div className="global-laws-results">
        <p className="surface-muted">{error}</p>
      </div>
    );
  }
  if (hits.length === 0) {
    return (
      <div className="global-laws-results">
        <div className="global-results-head">
          <span>
            Sin coincidencias para &quot;<strong>{query}</strong>&quot;.
          </span>
          <button type="button" className="btn-text-modern" onClick={onClose}>
            Cerrar
          </button>
        </div>
      </div>
    );
  }
  return (
    <div className="global-laws-results">
      <div className="global-results-head">
        <span>
          <strong>{hits.length}</strong> artículo{hits.length === 1 ? "" : "s"} encontrados
        </span>
        <button type="button" className="btn-text-modern" onClick={onClose}>
          Cerrar ×
        </button>
      </div>
      <div className="global-results-list">
        {hits.map((h, idx) => {
          const code = normaCode(h);
          const href = safeUrl(h.url_articulo);
          return (
            <article key={`${h.norma_id}-${h.nro_articulo}-${idx}`} className="global-hit-card">
              <div className="mono-meta">
                {code} · {h.titulo_articulo || `Art. ${h.nro_articulo}`}
              </div>
              <p className="article-text" style={{ marginBottom: 8 }}>
                {(h.texto_articulo || "").slice(0, 280)}
              </p>
              <div style={{ display: "flex", gap: 14, alignItems: "center", fontSize: 13 }}>
                <button
                  type="button"
                  className="btn-text-accent"
                  onClick={() => h.norma_id && onOpenNorm(h.norma_id, query)}
                >
                  Ver norma
                </button>
                <button
                  type="button"
                  className="btn-text-accent"
                  onClick={() =>
                    onNavigate(
                      buildAssistantHref(
                        `Explicame en lenguaje claro qué dice el ${h.titulo_articulo || `Artículo ${h.nro_articulo}`} de ${code} (${h.nombre_norma ?? ""}) respecto a "${query}".`,
                        "leyes",
                      ),
                    )
                  }
                >
                  Explicar →
                </button>
                {href !== "#" ? (
                  <a href={href} target="_blank" rel="noopener noreferrer">
                    IMPO ↗
                  </a>
                ) : null}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}

function ArticleCard({
  article,
  code,
  normName,
  onNavigate,
}: {
  article: NormaArticle;
  code: string;
  normName: string;
  onNavigate: (to: string) => void;
}) {
  const title = article.titulo_articulo || `Artículo ${article.nro_articulo}`;
  const href = safeUrl(article.url_articulo);
  return (
    <article className="article-card">
      {article.titulos_articulo ? <div className="mono-meta">{article.titulos_articulo}</div> : null}
      <div className="article-head">
        <h3 className="article-title" style={{ margin: 0 }}>
          {title}
        </h3>
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexShrink: 0 }}>
          <button
            type="button"
            className="btn-text-accent"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Explicame en lenguaje claro qué dice el ${title} de ${code} (${normName}) y cómo aplica en la práctica.`,
                  "leyes",
                ),
              )
            }
          >
            Explicar →
          </button>
          {href !== "#" ? (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              style={{ fontSize: 12.5, fontWeight: 500 }}
            >
              IMPO ↗
            </a>
          ) : null}
        </div>
      </div>
      <p className="article-text">{article.texto_articulo}</p>
      {article.notas_articulo ? (
        <div className="vigencia-note">
          <strong>Vigencia y modificaciones:</strong> {article.notas_articulo}
        </div>
      ) : null}
    </article>
  );
}

function ReaderPane({
  norma,
  articles,
  loading,
  error,
  filterText,
  onFilterChange,
  onFilterSubmit,
  onResetFilter,
  onBack,
  onNavigate,
}: {
  norma: NormaSummary | null;
  articles: NormaArticle[];
  loading: boolean;
  error: string;
  filterText: string;
  onFilterChange: (v: string) => void;
  onFilterSubmit: () => void;
  onResetFilter: () => void;
  onBack: () => void;
  onNavigate: (to: string) => void;
}) {
  if (!norma) {
    return (
      <div className="surface-card laws-reader">
        <div className="reader-placeholder">Elegí una norma para leer sus artículos oficiales.</div>
      </div>
    );
  }
  const code = normaCode(norma);
  const fullCode =
    norma.tipo === "constitucion" ? "Constitución de la República" : code;
  const href = safeUrl(norma.url_oficial);

  return (
    <div className="surface-card laws-reader">
      <button type="button" className="laws-back-btn" onClick={onBack}>
        ← Todas las normas
      </button>
      <div className="reader-head">
        <div>
          <span className="mono-meta">
            {fullCode} · {fmtInt(norma.articulos_count)} artículos · {norma.fecha_publicacion || "s/f"}
          </span>
          <h2 className="reader-heading">{norma.nombre_norma}</h2>
        </div>
        {href !== "#" ? (
          <a href={href} target="_blank" rel="noopener noreferrer" className="btn-outline-modern">
            Ver en IMPO ↗
          </a>
        ) : null}
      </div>
      <form
        className="inline-bar"
        onSubmit={(e) => {
          e.preventDefault();
          onFilterSubmit();
        }}
      >
        <input
          type="search"
          className="input-modern"
          placeholder="Buscar dentro de esta norma…"
          value={filterText}
          onChange={(e) => onFilterChange(e.target.value)}
        />
        <button type="submit" className="btn-outline-modern">
          Filtrar
        </button>
        <button type="button" className="btn-text-modern" onClick={onResetFilter}>
          Todo
        </button>
      </form>
      <div className="articles-stack">
        {loading ? (
          <>
            <div className="skeleton skeleton-card" />
            <div className="skeleton skeleton-card" />
          </>
        ) : error ? (
          <p className="surface-muted">{error}</p>
        ) : articles.length === 0 ? (
          <p className="surface-muted">Sin coincidencias para &quot;{filterText}&quot;.</p>
        ) : (
          articles.map((art, idx) => (
            <ArticleCard
              key={`${art.id ?? art.nro_articulo}-${idx}`}
              article={art}
              code={fullCode}
              normName={norma.nombre_norma}
              onNavigate={onNavigate}
            />
          ))
        )}
      </div>
    </div>
  );
}

export function LeyesPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [normas, setNormas] = useState<NormaSummary[]>([]);
  const [normasError, setNormasError] = useState("");
  const [listFilter, setListFilter] = useState("");
  const [activeNorma, setActiveNorma] = useState<NormaSummary | null>(null);
  const [articles, setArticles] = useState<NormaArticle[]>([]);
  const [readerLoading, setReaderLoading] = useState(false);
  const [readerError, setReaderError] = useState("");
  const [readerFilter, setReaderFilter] = useState("");
  const [hasSelected, setHasSelected] = useState(false);

  const [globalQuery, setGlobalQuery] = useState("");
  const [globalOpen, setGlobalOpen] = useState(false);
  const [globalLoading, setGlobalLoading] = useState(false);
  const [globalError, setGlobalError] = useState("");
  const [globalHits, setGlobalHits] = useState<NormaArticle[]>([]);

  const selectNorma = useCallback((id: string, q = ""): void => {
    setHasSelected(true);
    setReaderLoading(true);
    setReaderError("");
    fetchNormaDetalle(id, q, 120)
      .then((res) => {
        setActiveNorma(res.norma);
        setArticles(res.articulos);
      })
      .catch(() => setReaderError("No se pudieron cargar los artículos."))
      .finally(() => setReaderLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    fetchNormas()
      .then((res) => {
        if (!active) {
          return;
        }
        setNormas(res.normas);
        const first = res.normas[0];
        if (first) {
          selectNorma(first.id);
        }
      })
      .catch(() => {
        if (active) {
          setNormasError("No se pudieron cargar las normas.");
        }
      });
    return () => {
      active = false;
    };
  }, [selectNorma]);

  const filteredNormas = useMemo(() => {
    const q = listFilter.trim().toLowerCase();
    if (!q) {
      return normas;
    }
    return normas.filter(
      (n) =>
        n.nombre_norma.toLowerCase().includes(q) ||
        String(n.nro_norma).includes(q) ||
        n.tipo_norma.toLowerCase().includes(q),
    );
  }, [listFilter, normas]);

  function handleGlobalSearch(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const q = globalQuery.trim();
    if (q.length < 2) {
      return;
    }
    setGlobalOpen(true);
    setGlobalLoading(true);
    setGlobalError("");
    searchNormas(q, 18)
      .then((res) => setGlobalHits(res.articulos))
      .catch(() => setGlobalError("Error al buscar en las normas."))
      .finally(() => setGlobalLoading(false));
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Leyes</h1>
          <p className="explorer-subtitle">
            Normativa oficial de IMPO. Tocá cualquier artículo para explicarlo en lenguaje claro.
          </p>
        </div>
        <button
          type="button"
          className="btn-outline-modern"
          onClick={() => onNavigate("/digesto")}
        >
          Buscar en todo el Digesto IMPO →
        </button>
      </header>

      <div className="surface-card global-search-card">
        <form className="inline-bar" onSubmit={handleGlobalSearch}>
          <input
            type="search"
            className="input-modern"
            placeholder="Buscar en todas las leyes (ej.: portabilidad, silencio positivo)…"
            minLength={2}
            required
            value={globalQuery}
            onChange={(e) => setGlobalQuery(e.target.value)}
          />
          <button type="submit" className="btn-primary-modern">
            Buscar
          </button>
        </form>
        {globalOpen ? (
          <GlobalHitsBox
            query={globalQuery.trim()}
            hits={globalHits}
            loading={globalLoading}
            error={globalError}
            onClose={() => setGlobalOpen(false)}
            onOpenNorm={(id, q) => {
              setReaderFilter(q);
              selectNorma(id, q);
            }}
            onNavigate={onNavigate}
          />
        ) : null}
      </div>

      <div className={`laws-split${hasSelected ? " has-selected" : ""}`}>
        <div className="surface-card laws-rail">
          <div className="surface-top-row">
            <span className="surface-label">Normas disponibles</span>
            <span className="mono-pill">{normas.length}</span>
          </div>
          <input
            type="search"
            className="input-modern"
            placeholder="Filtrar por nombre o número…"
            value={listFilter}
            onChange={(e) => setListFilter(e.target.value)}
          />
          <div className="laws-list">
            {normasError ? <p className="surface-muted">{normasError}</p> : null}
            {filteredNormas.map((n) => (
              <button
                key={n.id}
                type="button"
                className={`law-item-btn${activeNorma?.id === n.id ? " is-active" : ""}`}
                onClick={() => {
                  setReaderFilter("");
                  selectNorma(n.id);
                }}
              >
                <span className="law-item-title">{normaCode(n)}</span>
                <span className="law-item-sub">
                  {n.nombre_norma} · {fmtInt(n.articulos_count)} arts.
                </span>
              </button>
            ))}
          </div>
        </div>

        <ReaderPane
          norma={activeNorma}
          articles={articles}
          loading={readerLoading}
          error={readerError}
          filterText={readerFilter}
          onFilterChange={setReaderFilter}
          onFilterSubmit={() => activeNorma && selectNorma(activeNorma.id, readerFilter)}
          onResetFilter={() => {
            setReaderFilter("");
            if (activeNorma) {
              selectNorma(activeNorma.id);
            }
          }}
          onBack={() => setHasSelected(false)}
          onNavigate={onNavigate}
        />
      </div>
    </>
  );
}
