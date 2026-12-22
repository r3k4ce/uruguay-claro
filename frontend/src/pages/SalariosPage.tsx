import { useCallback, useEffect, useState, type FormEvent } from "react";
import { fetchSalariosConsejos, type SalariosGrupo } from "../api/legacy";
import type { OfficialDocRequest } from "../components/OfficialDocModal";
import { safeUrl } from "../lib/format";
import { buildAssistantHref } from "../router";

function stripGroupPrefix(title: string, grupo: number): string {
  return title.replace(new RegExp(`^\\s*${grupo}\\s+`), "").trim() || title;
}

function SparkIcon() {
  return (
    <svg viewBox="0 0 20 20" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M10 2.5 11.9 8.1 17.5 10l-5.6 1.9L10 17.5l-1.9-5.6L2.5 10l5.6-1.9L10 2.5Z" />
    </svg>
  );
}

function ExtIcon() {
  return (
    <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M8 4H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1v-3M11 4h5v5M16 4 9 11" />
    </svg>
  );
}

function DocIcon() {
  return (
    <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5.5 3.5h6l3 3v10h-9v-13Z" />
      <path d="M11.5 3.5v3h3" />
    </svg>
  );
}

function ChevIcon() {
  return (
    <svg viewBox="0 0 20 20" width="15" height="15" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m7.5 5 5 5-5 5" />
    </svg>
  );
}

function SalariosGroupBody({
  info,
  onOpenDoc,
  onNavigate,
}: {
  info: SalariosGrupo;
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  const subs = info.subgrupos ?? [];
  const docs = info.documentos ?? [];
  const cleanTitle = stripGroupPrefix(info.titulo, info.grupo) || `Grupo ${info.grupo}`;
  const kicker = `Grupo ${info.grupo} · ${cleanTitle}`;
  const href = safeUrl(info.url);

  return (
    <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="reader-head" style={{ marginBottom: 0 }}>
        <div>
          <span className="mono-meta">MTSS · Consejo de Salarios Grupo {info.grupo}</span>
          <h2 className="reader-heading">{cleanTitle}</h2>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <button
            type="button"
            className="dv-icon"
            data-tip="Explicar en simple"
            aria-label="Explicar en simple"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  `Explicame en lenguaje claro qué actividades entran en el Grupo ${info.grupo} de los Consejos de Salarios (${cleanTitle}) y cuáles son los últimos ajustes, salarios mínimos y convenios vigentes.`,
                  "all",
                ),
              )
            }
          >
            <SparkIcon />
          </button>
          {href !== "#" ? (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="dv-icon"
              data-tip="Ver en el sitio oficial"
              aria-label="Ver en el sitio oficial"
            >
              <ExtIcon />
            </a>
          ) : null}
        </div>
      </div>
      {info.error ? (
        <p className="surface-muted" style={{ margin: 0 }}>
          {info.error}
        </p>
      ) : null}
      <div>
        <h3 className="surface-title" style={{ fontSize: 15, margin: "0 0 8px" }}>
          Elegí tu subgrupo
        </h3>
        {subs.length > 0 ? (
          <div className="dv-list salarios-sub-list">
            {subs.map((sg, idx) => (
              <button
                key={`${sg.titulo}-${idx}`}
                type="button"
                className="dv-row"
                disabled={!sg.url}
                onClick={() =>
                  sg.url && onOpenDoc({ url: sg.url, title: sg.titulo, kicker, scope: "empleo" })
                }
              >
                <span className="dv-row-main">
                  <span className="dv-row-title">{sg.titulo}</span>
                </span>
                <span className="dv-row-chev">
                  <ChevIcon />
                </span>
              </button>
            ))}
          </div>
        ) : (
          <p className="surface-muted" style={{ margin: 0 }}>
            Este grupo no lista subgrupos separados en la página principal del MTSS.
          </p>
        )}
      </div>
      {docs.length > 0 ? (
        <div>
          <h3 className="surface-title" style={{ fontSize: 15, margin: "0 0 8px" }}>
            Documentos del grupo
          </h3>
          <div className="dv-list">
            {docs.map((doc, idx) => (
              <button
                key={`${doc.titulo}-${idx}`}
                type="button"
                className="dv-row"
                onClick={() =>
                  doc.url && onOpenDoc({ url: doc.url, title: doc.titulo, kicker, scope: "empleo" })
                }
              >
                <span className="dv-row-icon">
                  <DocIcon />
                </span>
                <span className="dv-row-main">
                  <span className="dv-row-title">{doc.titulo}</span>
                </span>
                <span className="dv-row-chev">
                  <ChevIcon />
                </span>
              </button>
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

function SalariosDetailCard({
  loading,
  error,
  emptyQuery,
  info,
  onOpenDoc,
  onNavigate,
}: {
  loading: boolean;
  error: string;
  emptyQuery: string | null;
  info: SalariosGrupo | null;
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  if (loading) {
    return (
      <div className="surface-card">
        <div className="skeleton skeleton-card" />
        <div className="skeleton skeleton-card" />
      </div>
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
  if (emptyQuery !== null) {
    return (
      <div className="surface-card">
        <div className="reader-placeholder">
          Sin grupos para &quot;{emptyQuery}&quot;. Probá con otro rubro o consultá al Asistente.
        </div>
      </div>
    );
  }
  if (!info) {
    return (
      <div className="surface-card">
        <div className="reader-placeholder">
          Elegí un grupo para ver sus subgrupos y documentos oficiales.
        </div>
      </div>
    );
  }
  return <SalariosGroupBody info={info} onOpenDoc={onOpenDoc} onNavigate={onNavigate} />;
}

export function SalariosPage({
  onNavigate,
  onOpenDoc,
}: {
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const [query, setQuery] = useState("");
  const [catalog, setCatalog] = useState<SalariosGrupo[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState("");
  const [activeGrupo, setActiveGrupo] = useState<number | null>(null);
  const [detail, setDetail] = useState<SalariosGrupo | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [emptyQuery, setEmptyQuery] = useState<string | null>(null);

  const selectGrupo = useCallback((grupoNum: number): void => {
    setActiveGrupo(grupoNum);
    setDetailLoading(true);
    setDetailError("");
    setEmptyQuery(null);
    fetchSalariosConsejos({ grupo: grupoNum, limit: 1 })
      .then((res) => {
        const info = res.detalle_grupos?.[0] ?? res.grupos_encontrados?.[0];
        if (!info) {
          throw new Error("missing");
        }
        setDetail(info);
      })
      .catch(() =>
        setDetailError(`No se pudo abrir el detalle del Grupo ${grupoNum} en este momento.`),
      )
      .finally(() => setDetailLoading(false));
  }, []);

  const loadCatalog = useCallback(
    (q: string): void => {
      setListLoading(true);
      setListError("");
      setEmptyQuery(null);
      fetchSalariosConsejos({ q, limit: 24 })
        .then((res) => {
          const grupos = res.grupos_encontrados ?? [];
          setCatalog(grupos);
          const first = grupos[0];
          if (!first) {
            setDetail(null);
            setActiveGrupo(null);
            setEmptyQuery(q);
            return;
          }
          const firstDetail = res.detalle_grupos?.[0];
          if (firstDetail && Number(firstDetail.grupo) === Number(first.grupo)) {
            setActiveGrupo(firstDetail.grupo);
            setDetail(firstDetail);
          } else {
            selectGrupo(first.grupo);
          }
        })
        .catch(() => setListError("No se pudieron cargar los grupos del MTSS en este momento."))
        .finally(() => setListLoading(false));
    },
    [selectGrupo],
  );

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        loadCatalog("");
      }
    });
    return () => {
      active = false;
    };
  }, [loadCatalog]);

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    loadCatalog(query.trim());
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Consejos de Salarios</h1>
          <p className="explorer-subtitle">
            Los 24 grupos de actividad del MTSS en vivo, con subgrupos, laudos, convenios y actas
            vigentes.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn-outline-modern"
            onClick={() =>
              onNavigate(
                buildAssistantHref(
                  "Ayudame a identificar qué grupo y subgrupo de los Consejos de Salarios (MTSS) me corresponde según mi trabajo.",
                  "all",
                ),
              )
            }
          >
            ¿Qué grupo me corresponde? →
          </button>
          <a
            href="https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/consejos-salarios"
            target="_blank"
            rel="noopener noreferrer"
            className="btn-outline-modern"
          >
            Portal MTSS ↗
          </a>
        </div>
      </header>

      <div className="surface-card">
        <form className="inline-bar" onSubmit={handleSubmit}>
          <input
            type="search"
            className="input-modern"
            placeholder="Ej.: comercio, software, salud, construcción, doméstico, grupo 19…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <button type="submit" className="btn-primary-modern">
            Buscar
          </button>
          <button
            type="button"
            className="btn-text-modern"
            onClick={() => {
              setQuery("");
              loadCatalog("");
            }}
          >
            Ver todos
          </button>
        </form>
      </div>

      <div className="salarios-split">
        <div className="surface-card laws-rail">
          <div className="surface-top-row">
            <span className="surface-label">Grupos de actividad</span>
            <span className="mono-pill">{catalog.length}</span>
          </div>
          <div className="laws-list">
            {listLoading ? (
              <>
                <div className="skeleton skeleton-card" />
                <div className="skeleton skeleton-card" />
              </>
            ) : listError ? (
              <p className="surface-muted">{listError}</p>
            ) : (
              catalog.map((g) => (
                <button
                  key={g.grupo}
                  type="button"
                  className={`law-item-btn${Number(g.grupo) === Number(activeGrupo) ? " is-active" : ""}`}
                  onClick={() => selectGrupo(g.grupo)}
                >
                  <span className="law-item-title">Grupo {g.grupo}</span>
                  <span className="law-item-sub">{stripGroupPrefix(g.titulo, g.grupo)}</span>
                </button>
              ))
            )}
          </div>
        </div>

        <SalariosDetailCard
          loading={detailLoading}
          error={detailError}
          emptyQuery={emptyQuery}
          info={detail}
          onOpenDoc={onOpenDoc}
          onNavigate={onNavigate}
        />
      </div>
    </>
  );
}
