import { useCallback, useEffect, useState, type FormEvent } from "react";
import { fetchDigestoVivo, type DigestoArticle, type DigestoResponse } from "../api/legacy";
import { fmtInt, safeUrl } from "../lib/format";
import { buildAssistantHref } from "../router";

interface DigestoPreset {
  tipo: string;
  nro: string;
  anio: string;
  label: string;
}

const DIGESTO_PRESETS: ReadonlyArray<DigestoPreset> = [
  { tipo: "leyes", nro: "14219", anio: "1974", label: "Ley de Alquileres" },
  { tipo: "leyes", nro: "19889", anio: "2020", label: "LUC (19.889)" },
  { tipo: "leyes", nro: "17250", anio: "2000", label: "Relaciones de Consumo" },
  { tipo: "codigos", nro: "1", anio: "1995", label: "Código Civil" },
  { tipo: "leyes", nro: "18191", anio: "2007", label: "Tránsito" },
  { tipo: "leyes", nro: "19210", anio: "2014", label: "Inclusión Financiera" },
  { tipo: "leyes", nro: "17283", anio: "2000", label: "Medio Ambiente" },
];

function formatNormCode(data: DigestoResponse): string {
  const tipoNorma = data.tipo_norma ?? "";
  if (tipoNorma.toUpperCase().startsWith("CONSTITUC")) {
    return "Constitución de la República";
  }
  const anioSuffix = data.anio_norma ? `/${data.anio_norma}` : "";
  return `${tipoNorma || "Norma"} N° ${data.nro_norma ?? ""}${anioSuffix}`;
}

function DigestoArticleCard({
  article,
  code,
  normName,
  onNavigate,
}: {
  article: DigestoArticle;
  code: string;
  normName: string;
  onNavigate: (to: string) => void;
}) {
  const nro = article.nro_articulo ?? "";
  const title = article.titulo_articulo ?? `Artículo ${nro}`;
  const href = safeUrl(article.url_articulo);
  const prompt = `Explicame en lenguaje claro qué establece el Artículo ${nro} de ${code} (${normName})${article.notas_vigencia ? " y qué implican sus notas de vigencia" : ""}.`;
  return (
    <article className="article-card">
      {article.capitulo ? <div className="mono-meta">{article.capitulo}</div> : null}
      <div className="article-head">
        <h3 className="article-title" style={{ margin: 0 }}>
          {title}
        </h3>
        <div style={{ display: "flex", gap: 12, alignItems: "center", flexShrink: 0 }}>
          <button
            type="button"
            className="btn-text-accent"
            onClick={() => onNavigate(buildAssistantHref(prompt, "leyes"))}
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
      <p className="article-text">{article.texto ?? ""}</p>
      {article.notas_vigencia ? (
        <div className="vigencia-note">
          <strong>Vigencia y modificaciones:</strong> {article.notas_vigencia}
        </div>
      ) : null}
    </article>
  );
}

function DigestoNotFound({
  data,
  lastQuery,
  onNavigate,
}: {
  data: DigestoResponse;
  lastQuery: { q: string; tipo: string; nro: string; anio: string; articulo: string };
  onNavigate: (to: string) => void;
}) {
  const fallbackTerm =
    lastQuery.q ||
    [lastQuery.tipo, lastQuery.nro, lastQuery.anio].filter(Boolean).join(" ") ||
    "normativa uruguaya";
  const artSuffix = lastQuery.articulo ? ` (artículo ${lastQuery.articulo})` : "";
  return (
    <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <p className="surface-muted" style={{ margin: 0 }}>
        {data.error}
      </p>
      <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
        <button
          type="button"
          className="btn-primary-modern"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Buscá en IMPO y explicame en lenguaje claro la norma sobre "${fallbackTerm}"${artSuffix}.`,
                "leyes",
              ),
            )
          }
        >
          Consultar con el Asistente →
        </button>
        <a
          href={safeUrl(data.url_portal ?? "https://www.impo.com.uy/bases")}
          target="_blank"
          rel="noopener noreferrer"
          className="btn-outline-modern"
        >
          Abrir IMPO ↗
        </a>
      </div>
    </div>
  );
}

function DigestoLoadedCard({
  data,
  onNavigate,
}: {
  data: DigestoResponse;
  onNavigate: (to: string) => void;
}) {
  const code = formatNormCode(data);
  const arts = data.articulos ?? [];
  const normName = data.nombre_norma ?? code;
  const officialHref = safeUrl(data.url_oficial);
  const pubTxt = data.fecha_publicacion ? ` · Pub. ${data.fecha_publicacion}` : "";
  return (
    <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="reader-head" style={{ marginBottom: 0 }}>
        <div>
          <span className="mono-meta">
            {code} · {fmtInt(data.total_articulos ?? arts.length)} artículos{pubTxt}
          </span>
          <h2 className="reader-heading">{normName}</h2>
          {data.leyenda ? (
            <p className="surface-muted" style={{ margin: "6px 0 0" }}>
              {data.leyenda}
            </p>
          ) : null}
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-primary-modern"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Explicame en lenguaje claro de qué trata ${code} (${normName}) y cuáles son sus puntos principales y vigencia actual.`,
                  "leyes",
                ),
              )
            }
          >
            Explicar en claro →
          </button>
          {officialHref !== "#" ? (
            <a
              href={officialHref}
              target="_blank"
              rel="noopener noreferrer"
              className="btn-outline-modern"
            >
              Ver en IMPO ↗
            </a>
          ) : null}
        </div>
      </div>
      {data.referencias_norma ? (
        <div className="vigencia-note">
          <strong>Referencias y vigencia general:</strong> {data.referencias_norma}
        </div>
      ) : null}
      {data.aviso ? (
        <p className="surface-muted" style={{ margin: 0 }}>
          {data.aviso}
        </p>
      ) : null}
      <div className="articles-stack">
        {arts.length === 0 ? (
          <p className="surface-muted">No se encontraron artículos para mostrar.</p>
        ) : (
          arts.map((art, idx) => (
            <DigestoArticleCard
              key={`${art.nro_articulo ?? idx}-${idx}`}
              article={art}
              code={code}
              normName={normName}
              onNavigate={onNavigate}
            />
          ))
        )}
      </div>
    </div>
  );
}

function DigestoResult({
  loading,
  error,
  data,
  lastQuery,
  onNavigate,
}: {
  loading: boolean;
  error: string;
  data: DigestoResponse | null;
  lastQuery: { q: string; tipo: string; nro: string; anio: string; articulo: string };
  onNavigate: (to: string) => void;
}) {
  if (loading) {
    return (
      <>
        <div className="skeleton skeleton-card" />
        <div className="skeleton skeleton-card" />
      </>
    );
  }
  if (error) {
    return (
      <div className="surface-card">
        <p className="surface-muted" style={{ margin: 0 }}>
          {error}
        </p>
      </div>
    );
  }
  if (!data) {
    return null;
  }
  if (data.error) {
    return <DigestoNotFound data={data} lastQuery={lastQuery} onNavigate={onNavigate} />;
  }
  return <DigestoLoadedCard data={data} onNavigate={onNavigate} />;
}

export function DigestoPage({ onNavigate }: { onNavigate: (to: string) => void }) {
  const [query, setQuery] = useState("");
  const [tipo, setTipo] = useState("leyes");
  const [nro, setNro] = useState("17250");
  const [anio, setAnio] = useState("2000");
  const [articulo, setArticulo] = useState("");
  const [activePreset, setActivePreset] = useState("leyes|17250|2000");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [data, setData] = useState<DigestoResponse | null>(null);
  const [lastQuery, setLastQuery] = useState({
    q: "",
    tipo: "leyes",
    nro: "17250",
    anio: "2000",
    articulo: "",
  });

  const runLookup = useCallback(
    (opts: { q: string; tipo: string; nro: string; anio: string; articulo: string }): void => {
      setLoading(true);
      setError("");
      setLastQuery(opts);
      fetchDigestoVivo(opts)
        .then(setData)
        .catch(() => setError("No se pudo consultar IMPO en este momento. Probá nuevamente en unos segundos."))
        .finally(() => setLoading(false));
    },
    [],
  );

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        runLookup({ q: "", tipo: "leyes", nro: "17250", anio: "2000", articulo: "" });
      }
    });
    return () => {
      active = false;
    };
  }, [runLookup]);

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const q = query.trim();
    const cleanNro = nro.trim();
    const cleanAnio = anio.trim();
    const cleanArt = articulo.trim();
    setActivePreset(cleanNro ? `${tipo}|${cleanNro}|${cleanAnio}` : "");
    runLookup({ q, tipo: cleanNro || tipo === "constitucion" ? tipo : "", nro: cleanNro, anio: cleanAnio, articulo: cleanArt });
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Digesto IMPO en vivo</h1>
          <p className="explorer-subtitle">
            Consultá cualquier ley, decreto, código o la Constitución directamente desde IMPO, con
            notas de vigencia por artículo.
          </p>
        </div>
        <a
          href="https://www.impo.com.uy/bases"
          target="_blank"
          rel="noopener noreferrer"
          className="btn-outline-modern"
        >
          Ir a IMPO ↗
        </a>
      </header>

      <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="inline-bar">
            <input
              type="search"
              className="input-modern"
              placeholder="Ej.: alquileres, LUC, tránsito, inclusión financiera, medio ambiente…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <button type="submit" className="btn-primary-modern">
              Buscar en vivo
            </button>
          </div>
          <div className="digesto-exact-grid">
            <label className="calc-field">
              <span className="calc-label">Tipo de norma (opcional)</span>
              <select className="input-modern" value={tipo} onChange={(e) => setTipo(e.target.value)}>
                <option value="leyes">Ley</option>
                <option value="decretos">Decreto</option>
                <option value="codigos">Código</option>
                <option value="constitucion">Constitución</option>
              </select>
            </label>
            <label className="calc-field">
              <span className="calc-label">Número</span>
              <input
                type="text"
                className="input-modern"
                inputMode="numeric"
                placeholder="Ej.: 18381"
                value={nro}
                onChange={(e) => setNro(e.target.value)}
              />
            </label>
            <label className="calc-field">
              <span className="calc-label">Año</span>
              <input
                type="text"
                className="input-modern"
                inputMode="numeric"
                placeholder="Ej.: 2008"
                value={anio}
                onChange={(e) => setAnio(e.target.value)}
              />
            </label>
            <label className="calc-field">
              <span className="calc-label">Artículo puntual</span>
              <input
                type="text"
                className="input-modern"
                placeholder="Ej.: 5"
                value={articulo}
                onChange={(e) => setArticulo(e.target.value)}
              />
            </label>
          </div>
        </form>
        <div className="calc-presets">
          {DIGESTO_PRESETS.map((p) => {
            const key = `${p.tipo}|${p.nro}|${p.anio}`;
            return (
              <button
                key={key}
                type="button"
                className={`calc-preset-btn${activePreset === key ? " is-active" : ""}`}
                onClick={() => {
                  setQuery("");
                  setTipo(p.tipo);
                  setNro(p.nro);
                  setAnio(p.anio);
                  setArticulo("");
                  setActivePreset(key);
                  runLookup({ q: "", tipo: p.tipo, nro: p.nro, anio: p.anio, articulo: "" });
                }}
              >
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      <DigestoResult
        loading={loading}
        error={error}
        data={data}
        lastQuery={lastQuery}
        onNavigate={onNavigate}
      />
    </>
  );
}
