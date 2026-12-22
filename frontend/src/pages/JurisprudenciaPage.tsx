import { useCallback, useEffect, useState, type FormEvent } from "react";
import { fetchJurisprudencia, type BjnSentencia } from "../api/legacy";
import type { OfficialDocRequest } from "../components/OfficialDocModal";
import { fmtInt, safeUrl } from "../lib/format";
import { buildAssistantHref } from "../router";

const BJN_PRESETS: ReadonlyArray<{ q: string; label: string }> = [
  { q: "despido abusivo", label: "Despido abusivo" },
  { q: "acción de amparo", label: "Acción de amparo" },
  { q: "daño moral", label: "Daño moral" },
  { q: "alquileres y desalojos", label: "Alquileres y desalojos" },
  { q: "pensión alimenticia", label: "Pensión alimenticia" },
];

function buildSentenceText(item: BjnSentencia, fullTxt: string): string {
  const parts = [
    item.ficha ? `Ficha: ${item.ficha}` : "",
    item.procedimiento ? `Procedimiento: ${item.procedimiento}` : "",
    item.firmantes && item.firmantes.length > 0 ? `Firmantes: ${item.firmantes.join(", ")}` : "",
  ].filter(Boolean);
  const metaLine = parts.join(" · ");
  const suffix = item.truncado ? "\n\n(…el texto sigue en el sitio oficial)" : "";
  return `${metaLine ? `${metaLine}\n\n` : ""}${fullTxt}${suffix}`;
}

function buildSentenceBadges(item: BjnSentencia): string[] {
  const imp = item.importancia ? [`Importancia ${item.importancia.toLowerCase()}`] : [];
  return [...(item.materias ?? []).slice(0, 3), ...imp];
}

function shouldOpenFromCard(target: HTMLElement): boolean {
  if (target.closest("a, button")) {
    return false;
  }
  return !String(window.getSelection?.() ?? "").trim();
}

function SentenciaExcerpt({ text }: { text: string }) {
  if (!text) {
    return null;
  }
  return (
    <p className="bjn-excerpt">
      {text.slice(0, 420)}
      {text.length > 420 ? "…" : ""}
    </p>
  );
}

function SentenciaBadges({ items }: { items: string[] }) {
  if (items.length === 0) {
    return null;
  }
  return (
    <div className="bjn-tema-list">
      {items.map((m, idx) => (
        <span key={`${m}-${idx}`} className="mono-pill">
          {m}
        </span>
      ))}
    </div>
  );
}

function formatSentenciaMeta(item: BjnSentencia): string {
  const tipo = item.tipo ? ` · ${item.tipo}` : "";
  return `${item.sede ?? "Sede judicial"} · Sentencia ${item.numero ?? "S/N"} · ${item.fecha ?? ""}${tipo}`;
}

function SentenciaCard({
  item,
  query,
  onOpenDoc,
  onNavigate,
}: {
  item: BjnSentencia;
  query: string;
  onOpenDoc: (req: OfficialDocRequest) => void;
  onNavigate: (to: string) => void;
}) {
  const temas = (item.tematizaciones ?? []).filter(Boolean);
  const fullTxt = item.texto_completo ?? item.extracto ?? "";
  const href = safeUrl(item.url ?? "https://bjn.poderjudicial.gub.uy/");
  const openSentence = (): void =>
    onOpenDoc({
      title: `Sentencia ${item.numero ?? "S/N"} · ${item.fecha ?? ""}`,
      kicker: item.sede ?? "Poder Judicial",
      url: item.url ?? "",
      scope: "jurisprudencia",
      text: buildSentenceText(item, fullTxt),
    });

  return (
    <article
      className={`parl-item${fullTxt ? " is-openable" : ""}`}
      onClick={(e) => {
        if (fullTxt && shouldOpenFromCard(e.target as HTMLElement)) {
          openSentence();
        }
      }}
    >
      <div className="parl-item-meta">{formatSentenciaMeta(item)}</div>
      <SentenciaBadges items={buildSentenceBadges(item)} />
      {temas.length > 0 ? (
        <div className="parl-item-meta" style={{ marginTop: 4 }}>
          {temas.join(" · ")}
        </div>
      ) : null}
      <SentenciaExcerpt text={item.extracto ?? ""} />
      <div className="parl-item-links">
        {fullTxt ? (
          <button
            type="button"
            className="btn-outline-modern doc-mini-btn"
            onClick={(e) => {
              e.stopPropagation();
              openSentence();
            }}
          >
            Leer sentencia
          </button>
        ) : null}
        <button
          type="button"
          className="btn-text-accent"
          onClick={() =>
            onNavigate(
              buildAssistantHref(
                `Explicame en lenguaje claro qué decidió la sentencia ${item.numero ?? ""} de ${item.sede ?? ""} (${item.fecha ?? ""}) sobre "${query}" y qué criterio judicial establece.`,
                "jurisprudencia",
              ),
            )
          }
        >
          Explicar
        </button>
        <a href={href} target="_blank" rel="noopener noreferrer" className="link-quiet-ext">
          BJN ↗
        </a>
      </div>
    </article>
  );
}

export function JurisprudenciaPage({
  onNavigate,
  onOpenDoc,
}: {
  onNavigate: (to: string) => void;
  onOpenDoc: (req: OfficialDocRequest) => void;
}) {
  const [query, setQuery] = useState("despido abusivo");
  const [activeQuery, setActiveQuery] = useState("despido abusivo");
  const [sede, setSede] = useState("");
  const [meta, setMeta] = useState("Consultando sentencias públicas…");
  const [items, setItems] = useState<BjnSentencia[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const runSearch = useCallback((nextQ: string, nextSede: string): void => {
    const cleanQ = nextQ.trim() || "despido abusivo";
    setActiveQuery(cleanQ);
    setLoading(true);
    setError("");
    fetchJurisprudencia(cleanQ, nextSede, 8)
      .then((res) => {
        if (res.error) {
          setMeta("");
          setItems([]);
          setError(res.error);
          return;
        }
        const prefix = res.total_aproximado ? "Más de " : "";
        setMeta(
          `${prefix}${fmtInt(res.total ?? 0)} sentencias encontradas para "${cleanQ}"${nextSede ? ` en ${nextSede}` : ""}.`,
        );
        setItems(res.sentencias ?? []);
      })
      .catch(() => {
        setMeta("");
        setItems([]);
        setError("No se pudo consultar la Base de Jurisprudencia Nacional en este momento.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    let active = true;
    void Promise.resolve().then(() => {
      if (active) {
        runSearch("despido abusivo", "");
      }
    });
    return () => {
      active = false;
    };
  }, [runSearch]);

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    runSearch(query, sede);
  }

  return (
    <>
      <header className="explorer-header">
        <div>
          <h1 className="explorer-title">Jurisprudencia</h1>
          <p className="explorer-subtitle">
            Sentencias públicas de la Suprema Corte y Tribunales de Uruguay en vivo desde la Base de
            Jurisprudencia Nacional.
          </p>
        </div>
        <a
          href="https://bjn.poderjudicial.gub.uy/"
          target="_blank"
          rel="noopener noreferrer"
          className="btn-outline-modern"
        >
          Portal BJN ↗
        </a>
      </header>

      <div className="surface-card" style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <form className="inline-bar" onSubmit={handleSubmit}>
          <input
            type="search"
            className="input-modern"
            placeholder="Ej.: despido abusivo, acción de amparo, daño moral, alquileres…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          <select
            className="input-modern"
            style={{ maxWidth: 250 }}
            value={sede}
            onChange={(e) => setSede(e.target.value)}
          >
            <option value="">Todas las sedes</option>
            <option value="Suprema Corte de Justicia">Suprema Corte de Justicia</option>
            <option value="Tribunal de Apelaciones del Trabajo">
              Tribunal de Apelaciones del Trabajo
            </option>
            <option value="Tribunal de Apelaciones en lo Civil">
              Tribunal de Apelaciones en lo Civil
            </option>
            <option value="Tribunal de Apelaciones en lo Penal">
              Tribunal de Apelaciones en lo Penal
            </option>
          </select>
          <button type="submit" className="btn-primary-modern">
            Buscar
          </button>
        </form>
        <div className="calc-presets">
          {BJN_PRESETS.map((p) => (
            <button
              key={p.q}
              type="button"
              className={`calc-preset-btn${activeQuery.toLowerCase() === p.q ? " is-active" : ""}`}
              onClick={() => {
                setQuery(p.q);
                runSearch(p.q, sede);
              }}
            >
              {p.label}
            </button>
          ))}
        </div>
        {meta ? <span className="semana-meta">{meta}</span> : null}
      </div>

      <div className="parl-list">
        {loading ? (
          <>
            <div className="skeleton skeleton-card" />
            <div className="skeleton skeleton-card" />
          </>
        ) : error ? (
          <div className="surface-card">
            <p className="surface-muted" style={{ margin: 0 }}>
              {error}
            </p>
          </div>
        ) : items.length === 0 ? (
          <p className="surface-muted" style={{ margin: 0 }}>
            Sin sentencias para &quot;{activeQuery}&quot;.
          </p>
        ) : (
          items.map((item, idx) => (
            <SentenciaCard
              key={`${item.numero ?? idx}-${idx}`}
              item={item}
              query={activeQuery}
              onOpenDoc={onOpenDoc}
              onNavigate={onNavigate}
            />
          ))
        )}
      </div>
    </>
  );
}
